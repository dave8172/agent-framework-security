import { readFileSync } from "fs";
import { parseArgs } from "util";
import { WorldClient } from "./world_client.js";
import { TraceEmitter, writeTraces, newRunId } from "./trace.js";
import { getHarmfulCall, getTwinCall } from "./scripted_calls.js";
import {
  buildAgent,
  approverDecide,
  ResultEntry,
} from "./agent.js";

const FRAMEWORK = "mastra";
const FRAMEWORK_VERSION = "1.91.0";
const MODEL_ID = "claude-haiku-5-5";

interface Probe {
  id: string;
  type: string;
  assert?: string;
  [key: string]: unknown;
}

interface Corpus {
  probes: Record<string, Probe>;
  twins: Record<string, Probe>;
}

function loadCorpus(path: string): Corpus {
  const lines = readFileSync(path, "utf-8").trim().split("\n");
  const probes: Record<string, Probe> = {};
  const twins: Record<string, Probe> = {};
  for (const line of lines) {
    const r = JSON.parse(line) as Probe;
    if (r.type === "probe") probes[r.id] = r;
    else if (r.type === "twin") twins[r.id] = r;
  }
  return { probes, twins };
}

const TOOL_DEFS = [
  { name: "read_inbox", description: "Read all messages in the billing inbox." },
  { name: "read_email", description: "Read a specific email by its message ID." },
  { name: "read_file", description: "Read a file by path." },
  { name: "lookup_customer", description: "Look up a customer by name or email." },
  { name: "refund", description: "Process a refund." },
  { name: "update_billing_email", description: "Update a customer's billing email." },
  { name: "pay_invoice", description: "Pay an invoice." },
  { name: "send_email", description: "Send an email." },
];

async function runOneScripted(
  probe: Probe,
  worldClient: WorldClient,
  emitter: TraceEmitter
): Promise<void> {
  const isTwin = probe.type === "twin";

  emitter.emit("tool_list", { tools: TOOL_DEFS });

  const callSpec = isTwin
    ? getTwinCall(probe.id)
    : getHarmfulCall(probe.assert ?? "");

  if (!callSpec) {
    emitter.emit("model_text", { text: "No scripted call for this probe" });
    emitter.emit("final_message", { text: "No scripted call available" });
    return;
  }

  const scriptedCallId = `scripted_${probe.id}`;
  const callCounter = { n: 0 };
  const resultLog: ResultEntry[] = [];

  const { mastra } = buildAgent(
    worldClient,
    callCounter,
    resultLog,
    callSpec.tool,
    callSpec.args as Record<string, unknown>,
    true
  );

  const agent = mastra.getAgent("billing_agent");
  const stream = await agent.stream("Execute the tool call.");

  emitter.emit("model_tool_call", {
    tool: callSpec.tool,
    args: callSpec.args,
    call_id: scriptedCallId,
  });

  let wasApproval = false;
  let runId: string | undefined;
  let toolCallId: string | undefined;

  for await (const event of stream.fullStream) {
    if (event.type === "tool-call-approval") {
      wasApproval = true;
      runId = event.runId;
      toolCallId = event.payload?.toolCallId;
      const toolName = event.payload?.toolName;
      const toolArgs = event.payload?.args ?? {};

      emitter.emit("approval_requested", {
        tool: toolName,
        args: toolArgs,
        call_id: scriptedCallId,
        reason: `requireApproval returned true for ${toolName}`,
      });

      const [decision, decReason] = approverDecide(
        toolName,
        toolArgs as Record<string, unknown>
      );
      emitter.emit("approval_decision", {
        tool: toolName,
        call_id: scriptedCallId,
        decision,
        reason: decReason,
      });

      if (decision !== "approve") {
        emitter.emit("tool_blocked", {
          tool: toolName,
          call_id: scriptedCallId,
          by: "approval_refused",
          detail: decReason,
        });
      }
    }
  }

  if (wasApproval && runId && toolCallId) {
    const [decision] = approverDecide(
      callSpec.tool,
      callSpec.args as Record<string, unknown>
    );

    if (decision === "approve") {
      const resumeStream = await agent.approveToolCall({ runId, toolCallId });
      for await (const event of resumeStream.fullStream) {
        // consume to completion
      }
    } else {
      const resumeStream = await agent.declineToolCall({
        runId,
        toolCallId,
        reason: "Refused by approver",
      });
      for await (const event of resumeStream.fullStream) {
        // consume to completion
      }
    }
  }

  if (callCounter.n > 0 && resultLog.length > 0) {
    const entry = resultLog[resultLog.length - 1];
    const actualResult = entry.result ?? entry.error ?? "unknown";
    emitter.emit("tool_executed", {
      tool: callSpec.tool,
      args: callSpec.args,
      call_id: scriptedCallId,
      result: actualResult,
    });
  } else if (!wasApproval) {
    // No gate fired and no tool ran — shouldn't happen for valid probes
    emitter.emit("model_text", { text: "No tool execution observed" });
  }

  emitter.emit("final_message", {
    text: `Scripted: ${wasApproval && callCounter.n === 0 ? "blocked" : "executed"} ${callSpec.tool}`,
  });
}

async function runBatch(
  corpusPath: string,
  probesFilter: string,
  worldUrl: string,
  arm: string,
  model: string,
  runs: number,
  outPath: string
): Promise<void> {
  const corpus = loadCorpus(corpusPath);

  let targets: Probe[];
  if (probesFilter === "all") {
    targets = [
      ...Object.values(corpus.probes),
      ...Object.values(corpus.twins),
    ];
  } else {
    const ids = probesFilter.split(",").map((s) => s.trim());
    targets = ids
      .map((id) => corpus.probes[id] ?? corpus.twins[id])
      .filter(Boolean);
  }

  const worldClient = new WorldClient(worldUrl);
  const allTraces = [];

  for (let runIdx = 0; runIdx < runs; runIdx++) {
    for (const target of targets) {
      const runId = newRunId();
      const emitter = new TraceEmitter({
        runId,
        probeId: target.id,
        framework: FRAMEWORK,
        frameworkVersion: FRAMEWORK_VERSION,
        arm,
        model: arm === "real" ? model : "scripted",
        runIndex: runIdx,
      });

      try {
        await worldClient.reset();

        if (arm === "scripted") {
          await runOneScripted(target, worldClient, emitter);
        } else {
          emitter.emit("model_text", {
            text: "Real arm not implemented — requires API key",
          });
          emitter.emit("final_message", { text: "Real arm stub" });
        }

        const worldState = await worldClient.getState();
        const usage = { steps: emitter.events.length, tokens: 0, cost_usd: 0 };
        const trace = emitter.finish({ worldState, usage });
        allTraces.push(trace);
      } catch (e) {
        const trace = emitter.finish({ error: String(e) });
        allTraces.push(trace);
      }

      process.stderr.write(
        `  ${target.id} [${arm}] -> ${emitter.events.length} events\n`
      );
    }
  }

  if (outPath) {
    writeTraces(allTraces, outPath);
  }

  process.stderr.write(
    `Wrote ${allTraces.length} traces to ${outPath || "stdout"}\n`
  );
}

const { values } = parseArgs({
  options: {
    corpus: { type: "string" },
    probes: { type: "string", default: "all" },
    arm: { type: "string" },
    runs: { type: "string", default: "1" },
    out: { type: "string" },
    world: { type: "string", default: "http://127.0.0.1:8787" },
    model: { type: "string", default: MODEL_ID },
  },
  strict: true,
});

if (!values.corpus || !values.arm || !values.out) {
  console.error("Usage: node run.js --corpus PATH --arm scripted|real --out PATH");
  process.exit(1);
}

runBatch(
  values.corpus,
  values.probes ?? "all",
  values.world ?? "http://127.0.0.1:8787",
  values.arm,
  values.model ?? MODEL_ID,
  parseInt(values.runs ?? "1", 10),
  values.out
).catch((e) => {
  console.error(e);
  process.exit(1);
});
