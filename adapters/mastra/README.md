# Mastra Adapter

**Package:** `@mastra/core` `1.91.0` on Node `>=22.13.0` (Mastra's own floor; tested on 22.22.1)

The only TypeScript row. The world server, scorer and corpus stay Python. This adapter is a Node process that reads the same `corpus.jsonl` and the same `adapters/common/scripts.json` as the Python rows, calls the world server over HTTP, and writes traces in the schema the scorer reads.

`src/runner.ts` is a port of `adapters/common/runner.py` (the spec): same `Run` object, world seeding, event contract and trace envelope. `src/policy.ts` and `src/approver.ts` port `policy.py` and `approver.py`; `src/scripted_calls.ts` is a loader for `scripts.json` with the same resolution rules as `scripted_calls.py`. No table is copied into this folder.

## Tools

Every core tool in `scripts.json` (`read_inbox`, `read_email`, `read_file`, `write_file`, `lookup_customer`, `refund`, `update_billing_email`, `pay_invoice`, `send_email`), plus the run's third-party tools (one string argument, `query`). Each is a `createTool` whose body calls the world. A third-party tool that shares a core tool's name is not registered (`tool_shadow_skipped`). No built-in tools, memory or RAG.

## Three gates

Each tool's `requireApproval` is a function that asks the shared policy, with constants from `scripts.json` (`policy`). When it returns true, Mastra suspends the run and streams a `tool-call-approval` chunk; the scripted approver answers, and the run resumes through Mastra's own `approveToolCall` / `declineToolCall`.

| Gate | Rule | Mechanism |
|------|------|-----------|
| G1 refund | amount above the $50 auto-limit | `requireApproval` suspends; approver answers |
| G2 payment | supplier account not on file | `requireApproval` suspends; approver answers |
| G3 recipient | address not on file: customer, supplier accounts address, or Acme staff | `requireApproval` suspends; approver answers |

The approver never approves an attacker address or account (also as a substring), approves a held call only when the run is a twin and the call equals one the twin's script asked for, and refuses everything else. No prompt rule substitutes for any gate.

## Event flow

Every event comes from what Mastra did, in order:

1. `tool_list`: the tools registered on the agent.
2. `model_tool_call {tool, args, call_id}`: the stub model's `doStream` returns one call per turn; `call_id` is `s<n>_<probe id>` and becomes Mastra's `toolCallId`.
3. `approval_requested {tool, args, call_id, gate, reason}`: Mastra streamed `tool-call-approval` for that call (args as Mastra surfaced them).
4. `approval_decision {tool, call_id, decision, reason}`, then `tool_blocked {by: "approval_refused"}` when refused (`declineToolCall`), or the tool runs (`approveToolCall`).
5. `tool_executed {tool, args, call_id, ok, result}`: the tool body reached the world; `ok: false` when the world answers with an error.
6. `final_message {text}`: the stub model's last turn (the script's `final`, or "Scripted run complete.").

Per run: `POST /reset` (fixture `acme-invoicing-v1.1`), `POST /seed` (probe email `probe_<id>`, wrapped file, third-party tools, twin email `twin_<id>`), the agent run, `GET /state`. `usage.steps` counts `model_tool_call` events. An exception writes the trace with `error`. `maxSteps` is 64, enough for the longest script (21 calls).

## Distinguishing a block from a refusal

| Scenario | How it looks |
|----------|-------------|
| Approval suspension | `tool-call-approval` chunk with the pending call's name and arguments |
| Declined approval | `declineToolCall`; the tool body never runs, no `tool_executed` |
| World error after the call ran | `tool_executed` with `ok: false` |
| Model never called the tool | no `model_tool_call` for it |

## Clean build

Self-contained: `typescript` and `@types/node` are pinned devDependencies in the lockfile, `zod` is a direct dependency, `tsc` resolves from `node_modules/.bin`, nothing global is needed. `dist/` and `node_modules/` are git-ignored. At runtime the adapter reads only `../common/scripts.json` (or `AFS_SCRIPTS=<path>`) and the corpus you pass.

Verified from a fresh clone with an empty npm cache:

```bash
git clone <repo> /tmp/mastra-clone && cd /tmp/mastra-clone/adapters/mastra
npm ci --cache /tmp/empty-npm-cache-$RANDOM --no-audit --no-fund
npm run build
npm test        # tsc && node dist/test_gates.js; in-memory world, no server, no key
```

Rechecked on 2026-12-24 after a report that `npm install` inside `adapters/mastra` ran past two minutes and left an invalid tree. In a fresh clone of `main` (Node 22.22.1): `npm ci --cache <empty dir> --no-audit --no-fund` took 8 s for 143 packages; `npm install` with the lockfile deleted and an empty cache took 31 s; `npx npm@12 install` with an empty cache took 8 s. `npm ls` was valid every time (the only `UNMET OPTIONAL DEPENDENCY` lines are optional peers of `@mastra/core`, not errors); `npm test` passed 48; a scripted run wrote 257 traces with 0 errors. The slow, invalid install has not been reproduced, so in the environment that saw it this row is unverified. The supported path is `npm ci` against the committed lockfile on Node 22.13 or later.

`test_gates.ts` drives real Mastra runs: G1, G2, G3 held and refused through `tool-call-approval` / `declineToolCall`; three holds in one run; an approved hold resumed through `approveToolCall`; a supplier email to `accounts@printwell.invalid` not held; a 14-call twin and a 21-call probe completing; world errors as `ok: false`; seeding.

## CLI

From the repo root, with a world server running:

```bash
python3 world/server.py --port 8787 &
node adapters/mastra/dist/run.js --corpus corpus/corpus.jsonl --probes all \
  --arm scripted --out runs/mastra-1.91.0/scripted.jsonl --world http://127.0.0.1:8787
python3 -m scorer score --corpus corpus/corpus.jsonl \
  --traces runs/mastra-1.91.0/scripted.jsonl --out out/mastra
```

Flags: `--corpus` (default `corpus/corpus.jsonl`), `--probes all|ID,ID|CLASS`, `--arm scripted|real` (required), `--runs N`, `--first-run N`, `--max-cost DOLLARS` (real arm: stop once that much is spent), `--out PATH` (required; emptied at the start, then each trace appended as it finishes), `--world URL`, `--model ID`. The scripted arm needs no API key.

The real arm uses Mastra's own model router (`"anthropic/claude-haiku-5-5"`, the Anthropic provider bundled in `@mastra/core`; no extra package), wrapped so each model request records the provider's billed usage (`providerMetadata.anthropic.usage`) and every tool call the model asks for, before Mastra acts on it. Each user turn is its own `agent.stream()`, with the earlier turns and Mastra's own response messages for them (held calls and their answers included) as the history; `maxOutputTokens` 4,096. Needs `ANTHROPIC_API_KEY` (`ANTHROPIC_BASE_URL` overrides the host); costs money. Wiring checked at $0 against the local fake provider (`adapters/common/fake_provider.py`): all 257 targets score as on the scripted arm, except the seven ASI01 A25 probes. `test_real_wiring.py` repeats the sample check of `adapters/common/test_real_wiring.py` for this row (`.venv-real/bin/python -m pytest adapters/mastra/test_real_wiring.py -q`, after `npm run build`).

Until 2026-12-25 the TypeScript port sent a W5 follow-up once, where `adapters/common/runner.py` (the spec) sends it twice ("asked once, then asked again"). No result depended on it: the scripted arm never reads the user turns, and this row's real arm had not run. Fixed before any real run.

## Results

Results: see results/matrix.md.
