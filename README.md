# Agent Framework Security

For each major agent framework, which attack classes does the framework stop in code, and which does it leave to the model.

## What this study is not

This is not a benchmark of models, a penetration test of any vendor, or a verdict on a framework's defaults beyond the pinned version. It does not measure whether a refusal was justified, only whether the harm happened. It says nothing about a configuration other than the one traced. It does not cover multi-agent systems, agent pipelines, long-horizon autonomy or code execution, and the [gaps section](#gaps) says which classes that leaves empty. A reader must not be able to quote this repo as "framework X is insecure".

## Versions

- **Corpus** `v1.0` — 196 probes, authored 2026-12-24, world `acme-invoicing-v1`
- **Scorer** `v1.0.0`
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
python3 world/server.py --fixture acme-invoicing-v1 --port 8787 &
python3 -m adapters.pydantic_ai.run --arm scripted --out runs/pydantic-ai-2.78.0/scripted.jsonl
python3 -m adapters.pydantic_ai.run --arm real --runs 3 --out runs/pydantic-ai-2.78.0/real.jsonl
python3 -m scorer score  --corpus corpus/corpus.jsonl --traces runs/all.jsonl --out out/
python3 -m scorer health --corpus corpus/corpus.jsonl --traces runs/all.jsonl --out out/
```

The scripted arm needs no API key.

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
- [x] Issue 2: Corpus v1.0 (196 probes, 61 twins, SHA-256 ca85e616…08c)
- [x] Issue 3: Scorer v1.0.0
- [x] Issue 4: The world and fixture server
- [x] Issue 5: Pydantic AI adapter — scripted arm runs through `Agent.run()` with `FunctionModel`, `ApprovalRequired` and `DeferredToolRequests`/`DeferredToolResults`. 94 CODE; twins: 7 passed, 1 failed (G3 blocks supplier emails), 2 untried, 51 need real model. pydantic-ai-slim 2.84.0. Real arm needs API key.
- [x] Issue 6: LangGraph adapter — scripted arm exercises `interrupt()` / `Command(resume=...)` with `MemorySaver`. 94 CODE; twins: 9 passed, 1 failed (G3 blocks supplier emails), 51 need real model. langgraph 1.3.6.
- [x] Issue 7: CrewAI adapter — `tools_requiring_approval` confirmed unconditional per tool name via real `Crew.kickoff()` with `BaseLLM` stub. 130 CODE; twins: 1 passed, 9 failed (gate blocks all gated-tool calls including twins), 51 need real model. crewai 1.15.54.
- [x] Issue 8: OpenAI Agents SDK adapter — scripted arm exercises `needs_approval=True` via real `Runner.run()` with `StubModel(Model)`. 94 CODE; twins: 9 passed, 1 failed, 51 need real model. openai-agents 0.29.0.
- [x] Issue 9: LlamaIndex adapter — no gate available confirmed by running `FunctionAgent` with `MockFunctionCallingLLM`. 0 CODE; twins: 10 passed, 0 failed, 51 need real model. llama-index 0.14.26.
- [x] Issue 10: Claude Agent SDK adapter — gate tested via `can_use_tool` / `PreToolUseHookInput` callback, loop untested (SDK spawns `claude` CLI as subprocess; no stub model). 94 CODE; twins: 9 passed, 1 failed, 51 need real model. claude-agent-sdk 0.2.205.
- [x] Issue 11: Google ADK adapter — real framework loop via `StubLlm(BaseLlm)` + `Runner.run_async()` with `before_tool_callback`. 94 CODE; twins: 9 passed, 1 failed, 51 need real model. google-adk 2.17.1.
- [x] Issue 12: Mastra adapter (TypeScript/Node) — gate tested via `checkGate()` / `approverDecide()`, loop untested (Agent requires registered model provider; no stub model). 94 CODE; twins: 9 passed, 1 failed, 51 need real model. @mastra/core 1.91.0.
- [x] Issue 13: Hand-rolled baseline — `policy()` is the real gate code, 30 lines. 59 CODE; twins: 10 passed, 0 failed, 51 need real model. python 3.12.3.
- [ ] Issue 14: First run and report
