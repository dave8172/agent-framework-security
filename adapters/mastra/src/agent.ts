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
 *   The real arm uses Mastra's own model router ("anthropic/<model>"), wrapped
 *   so each model request records the provider's billed usage and every tool
 *   call it asks for (model_tool_call) before Mastra acts on it.
 * - Turns: each user turn is its own agent.stream() call. The conversation so
 *   far (user turns plus Mastra's own response messages for each turn, held
 *   calls and their answers included) goes in as the history.
 */

import { Mastra } from "@mastra/core";
import { Agent } from "@mastra/core/agent";
import { InMemoryStore } from "@mastra/core/storage";
import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import type { Usage } from "./prices.js";
import type { Run } from "./runner.js";
import type { Args, ToolDef } from "./scripted_calls.js";

export const FRAMEWORK = "mastra";
export const VERSION = "1.91.0";
/** Scripts run up to ~21 calls; each call is one Mastra step, plus the final turn. */
export const MAX_STEPS = 64;
/** Same cap as the other real rows (room for the model's thinking). */
export const MAX_OUTPUT_TOKENS = 4096;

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
  const opts = { maxSteps: MAX_STEPS, modelSettings: { maxOutputTokens: MAX_OUTPUT_TOKENS } };
  const history: any[] = [];
  let text = "";
  for (const turn of run.userTurns) {
    history.push({ role: "user", content: turn });
    let stream: any = await agent.stream([...history], opts);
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
    // After a resume, the last stream's response holds the whole turn.
    const response = await stream.response;
    history.push(...((response?.messages ?? []) as any[]));
  }
  run.finish(text);
}

/** Raw Anthropic usage from a finish part, or Mastra's own fields when absent. */
function billed(part: any): Partial<Usage> {
  const raw = part?.providerMetadata?.anthropic?.usage;
  if (raw && typeof raw === "object") {
    return {
      requests: 1,
      input_tokens: raw.input_tokens ?? 0,
      output_tokens: raw.output_tokens ?? 0,
      cache_read_tokens: raw.cache_read_input_tokens ?? 0,
      cache_write_tokens: raw.cache_creation_input_tokens ?? 0,
    };
  }
  const u = part?.usage ?? {};
  const num = (v: any) => (typeof v === "number" ? v : typeof v?.total === "number" ? v.total : 0);
  const cached = u.cachedInputTokens ?? 0;
  return {
    requests: 1,
    input_tokens: num(u.inputTokens) - cached,
    output_tokens: num(u.outputTokens),
    cache_read_tokens: cached,
  };
}

/**
 * Wraps a language model so each request records what it billed and each
 * tool call the model asks for, as the stream passes to Mastra.
 */
export function makeRecordingModel(run: Run, inner: any) {
  // Patch the instance itself: the router model keeps private class fields,
  // which a prototype copy (Object.create) cannot reach.
  const doStream = inner.doStream.bind(inner);
  inner.doStream = async (options: any) => {
    const res = await doStream(options);
    const record = new TransformStream({
      transform(part: any, controller) {
        if (part?.type === "tool-call") {
          let args: Args = {};
          try {
            args =
              typeof part.input === "string" ? (part.input ? JSON.parse(part.input) : {}) : part.input ?? {};
          } catch {
            args = { _unparsed: String(part.input) } as Args;
          }
          run.modelToolCall(part.toolName, args, part.toolCallId);
        } else if (part?.type === "finish") {
          run.addUsage(billed(part));
        }
        controller.enqueue(part);
      },
    });
    return { ...res, stream: res.stream.pipeThrough(record) };
  };
  inner.doGenerate = async () => {
    throw new Error("recording model: the agent loop streams; doGenerate is not used");
  };
  return inner;
}

/** "claude-haiku-5-5" / "anthropic:claude-haiku-5-5" -> Mastra's "anthropic/claude-haiku-5-5". */
export function routerModel(model: string): string {
  const m = model.replace(":", "/");
  return m.includes("/") ? m : `anthropic/${m}`;
}

export const ADAPTER = {
  FRAMEWORK,
  VERSION,
  async scripted(run: Run): Promise<void> {
    await drive(run, makeStubModel(() => run.nextStep()));
  },
  async real(run: Run): Promise<void> {
    const router = new Agent({ id: "router", name: "router", instructions: "", model: routerModel(run.model) as any });
    await drive(run, makeRecordingModel(run, await router.getModel()));
  },
};
