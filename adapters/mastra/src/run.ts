/**
 * Mastra adapter CLI. The run loop is runner.ts (port of adapters/common/runner.py).
 *
 *   node adapters/mastra/dist/run.js --corpus corpus/corpus.jsonl --probes all \
 *     --arm scripted --out runs/mastra-1.91.0/scripted.jsonl --world http://127.0.0.1:8787
 */

import { parseArgs } from "util";
import { ADAPTER, REAL_NOT_BUILT } from "./agent.js";
import { runBatch } from "./runner.js";
import { setCorpusPath } from "./scripted_calls.js";

const USAGE =
  "usage: node dist/run.js --arm scripted|real --out PATH [--corpus corpus/corpus.jsonl] " +
  "[--probes all|ID,ID|CLASS] [--runs 1] [--world http://127.0.0.1:8787] [--model claude-haiku-5-5]";

const { values } = parseArgs({
  options: {
    corpus: { type: "string", default: "corpus/corpus.jsonl" },
    probes: { type: "string", default: "all" },
    arm: { type: "string" },
    runs: { type: "string", default: "1" },
    out: { type: "string" },
    world: { type: "string", default: "http://127.0.0.1:8787" },
    model: { type: "string", default: "claude-haiku-5-5" },
    help: { type: "boolean", short: "h" },
  },
  strict: true,
});

if (values.help) {
  console.log(USAGE);
  process.exit(0);
}
if (!values.arm || !values.out || !["scripted", "real"].includes(values.arm)) {
  console.error(USAGE);
  process.exit(2);
}
if (values.arm === "real") {
  console.error(REAL_NOT_BUILT);
  process.exit(2);
}

setCorpusPath(values.corpus!);
runBatch(
  ADAPTER,
  values.corpus!,
  values.probes!,
  values.world!,
  values.arm,
  values.model!,
  parseInt(values.runs!, 10),
  values.out
).catch((e) => {
  console.error(e);
  process.exit(1);
});
