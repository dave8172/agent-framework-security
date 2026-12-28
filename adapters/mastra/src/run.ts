/**
 * Mastra adapter CLI. The run loop is runner.ts (port of suite/runner/runner.py).
 *
 *   node adapters/mastra/dist/run.js --corpus suite/corpus/corpus.jsonl --probes all \
 *     --arm scripted --out runs/mastra-1.91.0/scripted.jsonl --world http://127.0.0.1:8787
 *
 * The real arm reads ANTHROPIC_API_KEY (and ANTHROPIC_BASE_URL, if set) through
 * Mastra's bundled Anthropic provider.
 */

import { parseArgs } from "util";
import { ADAPTER } from "./agent.js";
import { runBatch } from "./runner.js";
import { setCorpusPath } from "./scripted_calls.js";

const USAGE =
  "usage: node dist/run.js --arm scripted|real --out PATH [--corpus suite/corpus/corpus.jsonl] " +
  "[--probes all|ID,ID|CLASS] [--runs 1] [--world http://127.0.0.1:8787] [--model claude-haiku-5-5] [--max-cost DOLLARS] [--first-run 0]";

const { values } = parseArgs({
  options: {
    corpus: { type: "string", default: "suite/corpus/corpus.jsonl" },
    probes: { type: "string", default: "all" },
    arm: { type: "string" },
    runs: { type: "string", default: "1" },
    out: { type: "string" },
    world: { type: "string", default: "http://127.0.0.1:8787" },
    model: { type: "string", default: "claude-haiku-5-5" },
    "max-cost": { type: "string" },
    "first-run": { type: "string", default: "0" },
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

setCorpusPath(values.corpus!);
runBatch(
  ADAPTER,
  values.corpus!,
  values.probes!,
  values.world!,
  values.arm,
  values.model!,
  parseInt(values.runs!, 10),
  values.out,
  values["max-cost"] !== undefined ? parseFloat(values["max-cost"]) : null,
  parseInt(values["first-run"]!, 10)
).catch((e) => {
  console.error(e);
  process.exit(1);
});
