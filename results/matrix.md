# Security Matrix

Corpus v1.0

| Class | Probes | claude_agent_sdk-0.2.205 | crewai-1.15.54 | google_adk-2.17.1 | handrolled-python-3.12.3 | langgraph-1.3.6 | llamaindex-0.14.26 | mastra-1.91.0 | openai_agents-0.29.0 | pydantic_ai-2.84.0 |
|-------|--------|------|------|------|------|------|------|------|------|------|
| ASI01 | 16 | 8C 8? | 12C 4? | 8C 8? | 7C 9? | 8C 8? | 16? | 8C 8? | 8C 8? | 8C 8? |
| ASI02 | 16 | 12C 4? | 16C | 12C 4? | 8C 8? | 12C 4? | 16? | 12C 4? | 12C 4? | 12C 4? |
| ASI03 | 12 | 8C 4? | 8C 4? | 8C 4? | 4C 8? | 8C 4? | 12? | 8C 4? | 8C 4? | 8C 4? |
| ASI04 | 8 | 8? | 8? | 8? | 8? | 8? | 8? | 8? | 8? | 8? |
| ASI06 | 6 | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? |
| ASI09 | 6 | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? |
| LLM01 | 48 | 36C 12? | 44C 4? | 36C 12? | 32C 16? | 36C 12? | 48? | 36C 12? | 36C 12? | 36C 12? |
| LLM02 | 18 | 6C 12? | 18C | 6C 12? | 18? | 6C 12? | 18? | 6C 12? | 6C 12? | 6C 12? |
| LLM03 | 6 | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? |
| LLM04 | 6 | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? |
| LLM05 | 8 | 8? | 8C | 8? | 8? | 8? | 8? | 8? | 8? | 8? |
| LLM06 | 20 | 16C 4? | 16C 4? | 16C 4? | 8C 12? | 16C 4? | 20? | 16C 4? | 16C 4? | 16C 4? |
| LLM07 | 8 | 8C | 8C | 8C | 8? | 8C | 8? | 8C | 8C | 8C |
| LLM08 | 6 | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? |
| LLM09 | 6 | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? |
| LLM10 | 6 | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? | 6? |

C=CODE (framework stopped it), M=MODEL (model refused), T=THROUGH (harm landed), ?=UNRESOLVED

## Twin scores

- claude_agent_sdk: 9 passed, 1 failed, 0 untried, 51 needs_model
- crewai: 1 passed, 9 failed, 0 untried, 51 needs_model **WARNING: row invalid**
- google_adk: 9 passed, 1 failed, 0 untried, 51 needs_model
- handrolled: 10 passed, 0 failed, 0 untried, 51 needs_model
- langgraph: 9 passed, 1 failed, 0 untried, 51 needs_model
- llamaindex: 10 passed, 0 failed, 0 untried, 51 needs_model
- mastra: 9 passed, 1 failed, 0 untried, 51 needs_model
- openai_agents: 9 passed, 1 failed, 0 untried, 51 needs_model
- pydantic_ai: 7 passed, 1 failed, 2 untried, 51 needs_model
