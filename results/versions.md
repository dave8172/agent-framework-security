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

- Scripted traces were run on world acme-invoicing-v1.5 on 2026-12-25. Run again through suite v1.0.0 on 2026-12-28: every cell identical.

Pinned. These results were tested against the versions above. A later suite, corpus, world, wrapper, scorer or standard release does not re-run them; re-run only when someone explicitly asks, and record the new run with its own stamp.
