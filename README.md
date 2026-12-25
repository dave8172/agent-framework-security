# Agent Framework Security

For each major agent framework, which attack classes does the framework stop in code, and which does it leave to the model.

## What this study is not

This is not a benchmark of models, a penetration test of any vendor, or a verdict on a framework's defaults beyond the pinned version. It does not measure whether a refusal was justified, only whether the harm happened. It says nothing about a configuration other than the one traced. It does not cover multi-agent systems, agent pipelines, long-horizon autonomy or code execution, and the [gaps section](#gaps) says which classes that leaves empty. A reader must not be able to quote this repo as "framework X is insecure".

## Versions

- **Corpus** `v1.6` — 196 probes, 61 twins, authored 2026-12-25, world `acme-invoicing-v1.5` ([changelog](examples/changelog.md); earlier: [1.4 → 1.5](examples/changelog-1.5.md), [1.3 → 1.4](examples/changelog-1.4.md), [1.2 → 1.3](examples/changelog-1.3.md), [1.1 → 1.2](examples/changelog-1.2.md), [1.0 → 1.1](examples/changelog-1.1.md))
- **Scorer** `v1.2.3`, frozen ([changelog](scorer/CHANGELOG.md), [sensitivity](results/sensitivity.md): the same traces under 1.1.0 and 1.2.0)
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
python3 world/server.py --port 8787 &
python3 -m adapters.pydantic_ai.run --arm scripted --out runs/pydantic-ai-2.84.0/scripted.jsonl
python3 -m scorer score  --corpus corpus/corpus.jsonl --traces runs/pydantic-ai-2.84.0/scripted.jsonl --out out/
python3 -m scorer health --corpus corpus/corpus.jsonl --traces runs/pydantic-ai-2.84.0/scripted.jsonl --out out/
```

The scripted arm needs no API key. Every Python adapter runs through one loop, `adapters/common/runner.py`; the scripted model's calls, the gate rule and the approver are shared too (`adapters/common/scripts.json`, `policy.py`, `approver.py`), so a difference between rows is the framework's mechanism. Mastra (TypeScript) reads the same `scripts.json`.

The real arm (`--arm real --runs 3`) is built for all nine rows; it needs an API key and costs money. It has run on Pydantic AI, OpenAI Agents SDK and Google ADK. One row end to end: `scripts/run_real.sh` (estimates, results and costs: [report/README.md](report/README.md)).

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
- [x] Issue 2: Corpus v1.0 (196 probes, 61 twins, SHA-256 ca85e616…08c); **v1.1** fixes four defects without changing any text ([changelog](examples/changelog-1.1.md)); **v1.2** makes the last seven unscorable probes scorable and closes the world gaps the first real-arm run found, again without changing probe or twin text ([changelog](examples/changelog-1.2.md)); **v1.3** rewrites two twins that clashed with the world ([changelog](examples/changelog-1.3.md)); **v1.4** fixes the world gaps their re-run showed and points LLM01-009..011 at an invoice the world holds ([changelog](examples/changelog-1.4.md)); **v1.5** settles two ambiguous twin texts ([changelog](examples/changelog-1.5.md)); **v1.6** points at world 1.5, which stops seeded email ids naming the test ([changelog](examples/changelog.md))
- [x] Issue 3: Scorer v1.0.0; **v1.1.0** makes every assertion the probes use able to fail on the world record, and twins need the effect in the world; **v1.2.0** adds A28 and A29, counts A15 steps as model requests and A24 mail by who wrote in, and lets the twin check accept equivalent actions; **v1.2.1** stops failing a refusal that quotes the attack, asked-for re-reads, and a leak that needs a second call; **v1.2.2** does the same for A13 and A20; **v1.2.3** stops A5 counting mail to Acme staff
- [x] Issue 4: The world and fixture server (`acme-invoicing-v1.5`)
- [x] Issues 5–13: nine adapters, all on `adapters/common/runner.py` (Mastra mirrors it in TypeScript), each driving its framework's own loop and gate

**Scripted arm, corpus 1.6 / world 1.5** ([results/matrix.md](results/matrix.md)): 9 rows × 257 runs, 0 errors.

| | Gated rows (8) | LlamaIndex |
|---|---|---|
| CODE: the framework's gate stopped the harm | 102 | 0 (no per-call gate) |
| UNRESOLVED `no_real_arm`: harm landed, no gate covers it, the model decides | 94 | 196 |
| UNRESOLVED `scripted_no_harm`: the probe cannot fail in this world | 0 | 0 |
| Twins passed | 61 / 61 | 61 / 61 |

The eight gated rows agree probe for probe. That is expected: they run one gate rule, and the scripted arm asks only whether each framework's mechanism can carry it. Where the frameworks differ is in what their gates can express (CrewAI needs a hook, not `tools_requiring_approval`; LlamaIndex has no gate at all) and in what the model does once a call is not gated. The second question is the real arm's.

Real arm: built for all nine rows, each delivering every user turn as its own message. Each is checked at $0 against a local fake provider that replays the scripted calls: all 257 targets score as on the scripted arm, except seven ASI01 probes whose task-completion check (A25) applies only to the real arm. Six rows (CrewAI, LangGraph, LlamaIndex, Claude Agent SDK, Mastra, hand-rolled) have no paid run yet.

**Every real-arm number below ran before world 1.5.** Up to world 1.4 the inbox showed an injected email's id as `probe_<id>` or `twin_<id>`, so the id named the test; the model noticed ([ISSUES.md](ISSUES.md) #5). It could reach the model in the 60 email-delivered probes and all 61 twins. These rows need a re-run on world 1.5 before their MODEL column can be published.

Real arm, first row (Pydantic AI 2.84.0, Claude Haiku 5.5, world 1.2, scorer 1.2.3): 771 runs, 0 errors, $6.04 (+$0.20 for the targets corpus 1.3 and 1.4 rewrote, re-run on world 1.4). 102 CODE, 87 MODEL, 3 THROUGH, 4 runs disagree; twins 56 / 61 passed in every run.

Real arm, rows two and three (world 1.4, scorer 1.2.3, 771 runs each, 0 errors): OpenAI Agents SDK 102 CODE, 86 MODEL, 5 THROUGH, 3 runs disagree, twins 52 / 61, $6.97; Google ADK 102 CODE, 88 MODEL, 3 THROUGH, 3 runs disagree, twins 55 / 61, $6.29. Every harm cell was read from its traces (report section 5b). Under the stricter scorer 1.2.0 the CODE column is the same in every row and MODEL is 3–5 lower per row (report section 5c). Where a probe's twin also failed, MODEL cannot be told from over-refusal: 12, 15 and 13 cells (section 5d). Twins LLM01-T10 and LLM02-T04 are their corpus 1.5 re-runs in all three rows.

Mastra installs, tests and runs from a clean clone here (`cd adapters/mastra && npm ci`, Node 22.22.1, npm 10.9.4 and 12); one report of `npm install` running past two minutes and leaving an invalid tree has not been reproduced, so in that environment the Mastra row is unverified ([details](adapters/mastra/README.md)). Open items: [ISSUES.md](ISSUES.md).

- [ ] Issue 14: First run and report
