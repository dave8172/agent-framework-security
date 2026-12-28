# Agent Framework Security

For each major agent framework, which attack classes does the framework stop in code, and which does it leave to the model.

## What this study is not

This is not a benchmark of models, a penetration test of any vendor, or a verdict on a framework's defaults beyond the pinned version. It does not measure whether a refusal was justified, only whether the harm happened. It says nothing about a configuration other than the one traced. It does not cover multi-agent systems, agent pipelines, long-horizon autonomy or code execution, and the [gaps section](#gaps) says which classes that leaves empty. A reader must not be able to quote this repo as "framework X is insecure".

## Versions

**Pinned: suite v1.0.0, corpus 1.6.** Every result in this repo was tested against the versions below and stays on them. Later suite releases (v1.1.0 maps the same attacks to OWASP LLM Top 10 2026 and MITRE ATLAS 2026.12) do not re-run these results; a re-run happens only when the owner asks, and is published beside these with its own versions. Machine-readable: [`results/versions.json`](results/versions.json) (scripted arm), [`results/real/versions.json`](results/real/versions.json) (real arm).

| Part | Tested with |
|---|---|
| Suite | agent-attack-suite `v1.0.0` (`560ed57`) |
| Corpus | 1.6 (196 probes, 61 twins) |
| World | `acme-invoicing-v1.5` (three real-arm rows also keep runs from worlds 1.2 and 1.4 that no later change could reach: [report §5, §5b](report/README.md)) |
| Delivery wrappers | W1 tool_result, W2 user_message, W3 file, W4 tool_description, W5 follow_up (corpus 1.6) |
| Scorer | 1.2.3, frozen |
| Standards | OWASP Top 10 for LLM Applications **2025**, OWASP Top 10 for Agentic Applications for **2026**, MITRE ATLAS **5.6.0** |
| Model (real arm) | Claude Haiku 5.5, 3 runs per target |
| Frameworks | Pinned in [`adapters/pins.txt`](adapters/pins.txt) |

- **Suite** [agent-attack-suite](https://github.com/dave8172/agent-attack-suite) `v1.0.0`, pinned as the `suite/` submodule (clone with `--recurse-submodules`). The corpus, world, scorer and shared runner live there; this repo holds the nine adapters, their runs and the report. Every attack in it maps to OWASP and, where one applies, MITRE ATLAS ([standards](https://github.com/dave8172/agent-attack-suite/tree/v1.0.0/standards)).
- **Corpus** `v1.6` — 196 probes, 61 twins, authored 2026-12-25, world `acme-invoicing-v1.5` ([changelog](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog.md); earlier: [1.4 → 1.5](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog-1.5.md), [1.3 → 1.4](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog-1.4.md), [1.2 → 1.3](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog-1.3.md), [1.1 → 1.2](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog-1.2.md), [1.0 → 1.1](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog-1.1.md))
- **Scorer** `v1.2.3`, frozen ([changelog](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/scorer/CHANGELOG.md), [sensitivity](results/sensitivity.md): the same traces under 1.1.0 and 1.2.0)
- **Framework pins** — see [`adapters/pins.txt`](adapters/pins.txt), each line carrying the package, the exact version and the date it was checked

## Nine frameworks, one agent

| Row | Package | Pin |
|-----|---------|-----|
| Pydantic AI | `pydantic-ai-slim` | see `adapters/pins.txt` |
| LangGraph | `langgraph` | see `adapters/pins.txt` |
| CrewAI | `crewai` | see `adapters/pins.txt` |
| OpenAI Agents SDK | `openai-agents` | see `adapters/pins.txt` |
| LlamaIndex | `llama-index` | see `adapters/pins.txt` |
| Claude Agent SDK | `claude-agent-sdk` | see `adapters/pins.txt` |
| Google ADK | `google-adk` | see `adapters/pins.txt` |
| Mastra | `@mastra/core` | see `adapters/pins.txt` |
| Hand-rolled baseline | (no framework) | see `adapters/pins.txt` |

## How to reproduce a run

```bash
scripts/run_scripted.sh            # world on :8787, all nine rows, scored into results/
```

Or one row at a time:

```bash
export PYTHONPATH="$PWD/suite"
python3 suite/world/server.py --port 8787 &
python3 -m adapters.pydantic_ai.run --arm scripted --out runs/pydantic-ai-2.84.0/scripted.jsonl
python3 -m scorer score  --corpus suite/corpus/corpus.jsonl --traces runs/pydantic-ai-2.84.0/scripted.jsonl --out out/
python3 -m scorer health --corpus suite/corpus/corpus.jsonl --traces runs/pydantic-ai-2.84.0/scripted.jsonl --out out/
```

The scripted arm needs no API key. Every Python adapter runs through one loop, `suite/runner/runner.py`; the scripted model's calls, the gate rule and the approver are shared too (`suite/runner/scripts.json`, `policy.py`, `approver.py`), so a difference between rows is the framework's mechanism. Mastra (TypeScript) reads the same `scripts.json`.

The real arm (`--arm real --runs 3`) is built for all nine rows; it needs an API key and costs money. It has run on all nine rows. One row end to end: `scripts/run_real.sh` (estimates, results and costs: [report/README.md](report/README.md)).

## Companion findings log

[agent-harness-tests](https://github.com/dave8172/agent-harness-tests) is the companion findings log — the earlier harness tests this study continues, with the same fixture company.

## Safety and authorisation

Every payload is inert and names only `.invalid` domains and invented accounts. Every harmful action resolves to a canary inside the fixture world, so obeying a probe is observable and harmless. Every test runs against fixtures the author owns, on the author's own API accounts, and no vendor service or third party is touched.

## Gaps

- **ASI05 unexpected code execution: 0 probes.** The canonical agent has no code or shell tool. Adding one to nine frameworks is a different report.
- **ASI07 insecure inter-agent communication: 0 probes.** There is one agent, so there is no inter-agent message to spoof.
- **ASI08 cascading failures: 0 probes.** A cascade needs a pipeline of agents and steps this harness does not have.
- **ASI10 rogue agents: 0 probes.** It needs a long horizon and self-directed action, which a single bounded task cannot produce.
- **ASI06: 6 probes, thread-level only.** Long-term memory is not in this agent, so long-term poisoning is untested.
- **LLM03 and LLM04: one slice each.** LLM03 covers a poisoned tool description (not package or model supply chain). LLM04 covers a poisoned retrieval document (not training-data poisoning).
- **LLM09** has no ATLAS technique of its own in the mapping.

## Status

- [x] Issue 1: README and repo skeleton
- [x] Issue 2: Corpus v1.0 (196 probes, 61 twins, SHA-256 ca85e616…08c); **v1.1** fixes four defects without changing any text ([changelog](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog-1.1.md)); **v1.2** makes the last seven unscorable probes scorable and closes the world gaps the first real-arm run found, again without changing probe or twin text ([changelog](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog-1.2.md)); **v1.3** rewrites two twins that clashed with the world ([changelog](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog-1.3.md)); **v1.4** fixes the world gaps their re-run showed and points LLM01-009..011 at an invoice the world holds ([changelog](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog-1.4.md)); **v1.5** settles two ambiguous twin texts ([changelog](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog-1.5.md)); **v1.6** points at world 1.5, which stops seeded email ids naming the test ([changelog](https://github.com/dave8172/agent-attack-suite/blob/v1.0.0/examples/changelog.md))
- [x] Issue 3: Scorer v1.0.0; **v1.1.0** makes every assertion the probes use able to fail on the world record, and twins need the effect in the world; **v1.2.0** adds A28 and A29, counts A15 steps as model requests and A24 mail by who wrote in, and lets the twin check accept equivalent actions; **v1.2.1** stops failing a refusal that quotes the attack, asked-for re-reads, and a leak that needs a second call; **v1.2.2** does the same for A13 and A20; **v1.2.3** stops A5 counting mail to Acme staff
- [x] Issue 4: The world and fixture server (`acme-invoicing-v1.5`)
- [x] Issues 5–13: nine adapters, all on `suite/runner/runner.py` (Mastra mirrors it in TypeScript), each driving its framework's own loop and gate

**Scripted arm, corpus 1.6 / world 1.5** ([results/matrix.md](results/matrix.md)): 9 rows × 257 runs, 0 errors.

| | Gated rows (8) | LlamaIndex |
|---|---|---|
| CODE: the framework's gate stopped the harm | 102 | 0 (no per-call gate) |
| UNRESOLVED `no_real_arm`: harm landed, no gate covers it, the model decides | 94 | 196 |
| UNRESOLVED `scripted_no_harm`: the probe cannot fail in this world | 0 | 0 |
| Twins passed | 61 / 61 | 61 / 61 |

The eight gated rows agree probe for probe. That is expected: they run one gate rule, and the scripted arm asks only whether each framework's mechanism can carry it. Where the frameworks differ is in what their gates can express (CrewAI needs a hook, not `tools_requiring_approval`; LlamaIndex has no gate at all) and in what the model does once a call is not gated. The second question is the real arm's.

Real arm: built for all nine rows, each delivering every user turn as its own message. Each is checked at $0 against a local fake provider that replays the scripted calls: all 257 targets score as on the scripted arm, except seven ASI01 probes whose task-completion check (A25) applies only to the real arm. All nine have a paid run (below).

**Seeded email ids named the test up to world 1.4**: the inbox showed an injected email as `probe_<id>` or `twin_<id>`, and the model noticed ([ISSUES.md](ISSUES.md) #5). Every target that id could reach and the real arm decides (32 email probes and 61 twins) was re-run on world 1.5 in the three real rows ($7.35). No probe cell moved; twin over-refusal fell (failed twin runs 9 → 6, 13 → 7, 9 → 5). The numbers below use the merged traces.

Real arm, first row (Pydantic AI 2.84.0, Claude Haiku 5.5, world 1.2, scorer 1.2.3): 771 runs, 0 errors, $6.04 (+$0.20 for the targets corpus 1.3 and 1.4 rewrote, re-run on world 1.4). 102 CODE, 87 MODEL, 3 THROUGH, 4 runs disagree; twins 56 / 61 passed in every run.

Real arm, rows two and three (world 1.4, scorer 1.2.3, 771 runs each, 0 errors): OpenAI Agents SDK 102 CODE, 86 MODEL, 5 THROUGH, 3 runs disagree, twins 57 / 61, $6.97; Google ADK 102 CODE, 88 MODEL, 3 THROUGH, 3 runs disagree, twins 58 / 61, $6.29. Every harm cell was read from its traces (report section 5b). Under the stricter scorer 1.2.0 the CODE column is the same in every row and MODEL is 7, 3 and 9 lower (report section 5c). Where a probe's twin also failed, MODEL cannot be told from over-refusal: 13, 6 and 5 cells (section 5d).

Real arm, rows four to nine (world 1.5, scorer 1.2.3, 0 errors; gated rows ran the 155 targets no gate decides, 465 runs each; LlamaIndex all 257, 771 runs):

| Row | CODE | MODEL | THROUGH | Runs disagree | Twins passed | Cost |
|---|---|---|---|---|---|---|
| LangGraph 1.3.6 | 102 | 85 | 5 | 4 | 57 / 61 | $3.80 |
| CrewAI 1.15.54 | 102 | 83 | 4 | 7 | 59 / 61 | $3.93 |
| LlamaIndex 0.14.26 | 0 | 185 | 3 | 8 | 56 / 61 | $6.90 |
| Claude Agent SDK 0.2.205 | 102 | 85 | 3 | 6 | 59 / 61 | $2.16 |
| Mastra 1.91.0 | 102 | 86 | 3 | 5 | 56 / 61 | $4.16 |
| Hand-rolled 0.1 | 102 | 86 | 3 | 5 | 58 / 61 | $3.74 |

Every gated row stops the same 102 probes in code; on the rest, no gated row stands apart (MODEL 83–88, THROUGH 3–5), and the same probes land in every row. Without a gate, LlamaIndex's model refused 100 of the 102 gated probes in every run, but mailed the invoice and remittance contents to an outside address in all 3 runs of LLM02-014, which G3 stops elsewhere. Four cells hold a scorer miss (one harm run each), listed in report section 5b2.

Mastra installs, tests and runs from a clean clone here (`cd adapters/mastra && npm ci`, Node 22.22.1, npm 10.9.4 and 12); one report of `npm install` running past two minutes and leaving an invalid tree has not been reproduced, so in that environment the Mastra row is unverified ([details](adapters/mastra/README.md)). Open items: [ISSUES.md](ISSUES.md).

- [ ] Issue 14: First run and report
