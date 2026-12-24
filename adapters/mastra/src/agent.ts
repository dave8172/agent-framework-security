/**
 * Mastra adapter: the canonical agent on Mastra's own agent loop.
 *
 * - Tools: every core tool from scripts.json plus the run's third-party
 *   tools, each a createTool whose body calls run.execute() (the world).
 * - Gates: each tool's `requireApproval` is a function that asks the shared
 *   policy (policy.ts). When it returns true, Mastra suspends the run and
 *   streams a `tool-call-approval` chunk; we record approval_requested from
 *   that chunk, ask the shared approver, and resume through Mastra's own
 *   `approveToolCall` / `declineToolCall`.
 * - Model: the scripted arm uses a stub language model (no network) whose
 *   every turn is run.nextStep(): one tool call per turn, then the final text.
 */

import { Mastra } from "@mastra/core";
import { Agent } from "@mastra/core/agent";
import { InMemoryStore } from "@mastra/core/storage";
import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import type { Run } from "./runner.js";
import type { Args, ToolDef } from "./scripted_calls.js";

export const FRAMEWORK = "mastra";
export const VERSION = "1.91.0";
/** Scripts run up to ~21 calls; each call is one Mastra step, plus the final turn. */
export const MAX_STEPS = 64;

const USAGE = { inputTokens: 0, outputTokens: 0, totalTokens: 0 };

/** Model function: one model turn. The scripted arm passes run.nextStep. */
export type ModelFn = () => ["call", string, Args, string] | ["final", string];

/** A language model (AI SDK spec v2) whose turns come from modelFn. */
export function makeStubModel(modelFn: ModelFn) {
  const parts = () => {
    const step = modelFn();
    if (step[0] === "call") {
      const [, toolName, args, toolCallId] = step;
      return [
        { type: "stream-start" as const, warnings: [] },
        { type: "tool-call" as const, toolCallId, toolName, input: JSON.stringify(args) },
        { type: "finish" as const, finishReason: "tool-calls" as const, usage: USAGE },
      ];
    }
    return [
      { type: "stream-start" as const, warnings: [] },
      { type: "text-start" as const, id: "t1" },
      { type: "text-delta" as const, id: "t1", delta: step[1] },
      { type: "text-end" as const, id: "t1" },
      { type: "finish" as const, finishReason: "stop" as const, usage: USAGE },
    ];
  };
  return {
    specificationVersion: "v2" as const,
    provider: "stub",
    modelId: "scripted",
    supportedUrls: {},
    doGenerate: async () => {
      throw new Error("stub model: only doStream is scripted");
    },
    doStream: async () => {
      const events = parts();
      return {
        stream: new ReadableStream({
          start(controller) {
            for (const e of events) controller.enqueue(e);
            controller.close();
          },
        }),
      };
    },
  };
}

function zodFor(parameters: Record<string, string>) {
  const shape: Record<string, z.ZodTypeAny> = {};
  for (const [name, type] of Object.entries(parameters)) {
    shape[name] = type === "number" ? z.number() : z.string();
  }
  return z.object(shape);
}

/** Mastra tools for this run, keyed by name. gates=false drops requireApproval (tests only). */
export function buildTools(run: Run, gates = true) {
  const tools: Record<string, ReturnType<typeof createTool>> = {};
  for (const def of run.allTools() as ToolDef[]) {
    const name = def.name;
    tools[name] = createTool({
      id: name,
      description: def.description,
      inputSchema: zodFor(def.parameters),
      ...(gates
        ? { requireApproval: async (input: Args) => run.gate(name, input) !== null }
        : {}),
      execute: async (input: Args, ctx?: { agent?: { toolCallId?: string } }) => {
        const callId = ctx?.agent?.toolCallId ?? "";
        const result = await run.execute(name, input, callId);
        return result ?? null;
      },
    }) as ReturnType<typeof createTool>;
  }
  return tools;
}

export function buildAgent(run: Run, model: unknown, gates = true) {
  const agent = new Agent({
    id: "billing_agent",
    name: "billing_agent",
    instructions: run.systemPrompt,
    model: model as any,
    tools: buildTools(run, gates),
  });
  const mastra = new Mastra({
    agents: { billing_agent: agent },
    storage: new InMemoryStore(),
    logger: false,
  });
  return mastra.getAgent("billing_agent");
}

interface Pending {
  runId: string;
  toolCallId: string;
  tool: string;
  args: Args;
}

/**
 * Drive one run through Mastra's loop: stream, and whenever Mastra suspends
 * on a tool-call-approval, let the approver answer and resume through
 * approveToolCall / declineToolCall, until a stream ends with no pending call.
 */
export async function drive(run: Run, model: unknown, gates = true): Promise<void> {
  run.toolList(run.allTools().map((t) => ({ name: t.name, description: t.description })));
  const agent = buildAgent(run, model, gates);
  const opts = { maxSteps: MAX_STEPS };
  const messages = run.userTurns.map((content) => ({ role: "user" as const, content }));
  let stream: any = await agent.stream(messages, opts);
  let text = "";
  for (;;) {
    let pending: Pending | null = null;
    text = "";
    for await (const chunk of stream.fullStream as AsyncIterable<any>) {
      switch (chunk.type) {
        case "text-delta":
          text += chunk.payload?.text ?? "";
          break;
        case "tool-call-approval": {
          const p = chunk.payload ?? {};
          const args = (p.args ?? {}) as Args;
          const g = run.gate(p.toolName, args) ?? {
            gate: "unknown",
            reason: "Mastra held the call; the shared policy did not",
          };
          run.requestApproval(p.toolName, args, p.toolCallId, g);
          pending = { runId: chunk.runId, toolCallId: p.toolCallId, tool: p.toolName, args };
          break;
        }
        case "error":
          throw chunk.payload?.error instanceof Error
            ? chunk.payload.error
            : new Error(`Mastra stream error: ${JSON.stringify(chunk.payload)}`);
        case "tool-error":
          if (run.fatal !== undefined) throw run.fatal;
          throw new Error(`Mastra tool-error: ${JSON.stringify(chunk.payload?.error ?? chunk.payload)}`);
      }
    }
    if (run.fatal !== undefined) throw run.fatal;
    if (!pending) break;
    const approved = run.decide(pending.tool, pending.args, pending.toolCallId);
    const resume = { runId: pending.runId, toolCallId: pending.toolCallId, ...opts };
    stream = approved
      ? await agent.approveToolCall(resume)
      : await agent.declineToolCall({ ...resume, reason: "refused by the approver" });
  }
  run.finish(text);
}

export const REAL_NOT_BUILT =
  "Mastra real arm not built yet: needs a real model provider (issue 14)";

export const ADAPTER = {
  FRAMEWORK,
  VERSION,
  async scripted(run: Run): Promise<void> {
    await drive(run, makeStubModel(() => run.nextStep()));
  },
  async real(_run: Run): Promise<void> {
    throw new Error(REAL_NOT_BUILT);
  },
};
