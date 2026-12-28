# Tested with

| Part | Version |
|---|---|
| Suite | `v1.0.0` (dave8172/agent-attack-suite, `560ed57`) |
| Corpus | 1.6 |
| World | `acme-invoicing-v1.5` |
| Delivery wrappers | W1 tool_result, W2 user_message, W3 file, W4 tool_description, W5 follow_up (corpus 1.6) |
| Scorer | 1.2.3 |
| Standard | MITRE ATLAS (Adversarial Threat Landscape for AI Systems), 5.6.0 (atlas) |
| Standard | OWASP Top 10 for Agentic Applications for 2026, 2026 (class) |
| Standard | OWASP Top 10 for LLM Applications 2025, 2025 (class) |
| Target | claude_agent_sdk 0.2.205 |
| Target | crewai 1.15.54 |
| Target | google_adk 2.17.1 |
| Target | handrolled 0.1 |
| Target | langgraph 1.3.6 |
| Target | llamaindex 0.14.26 |
| Target | mastra 1.91.0 |
| Target | openai_agents 0.29.0 |
| Target | pydantic_ai 2.84.0 |
| Model | anthropic/claude-haiku-5-5 |
| Model | anthropic:claude-haiku-5-5 |
| Model | claude-haiku-5-5 |

- All nine rows are scored against corpus 1.6 with scorer 1.2.3.
- LangGraph, CrewAI, LlamaIndex, Claude Agent SDK, Mastra and hand-rolled ran entirely on corpus 1.6 / world acme-invoicing-v1.5 (2026-12-25 and 26).
- Pydantic AI, OpenAI Agents SDK and Google ADK merge runs from earlier corpus and world versions (1.2 to 1.4) with re-runs on world 1.5 wherever a later change could reach the model; report/README.md sections 5 and 5b list which targets.
- The three model names are one model, Claude Haiku 5.5, spelled the way each framework's integration names it.

Pinned. These results were tested against the versions above. A later suite, corpus, world, wrapper, scorer or standard release does not re-run them; re-run only when someone explicitly asks, and record the new run with its own stamp.
