# Real arm: tokens and dollars per row

Prices: Anthropic list prices, claude-api reference table cached 2026-11-03. Every run is counted, errored runs included (they were billed).

| Row | Model | Targets | Runs | Errors | Requests | Input tokens | Output tokens | Cache read | Cache write | Dollars | $/run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| google_adk-2.17.1 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,226 | 40,483,824 | 4,476,948 | 0 | 0 | $6.29 | $0.0082 |
| openai_agents-0.29.0 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,544 | 38,869,734 | 6,173,035 | 0 | 0 | $6.97 | $0.0090 |
| pydantic_ai-2.84.0 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,053 | 38,449,936 | 4,400,444 | 0 | 0 | $6.05 | $0.0078 |
| **total** | | | 2313 | 0 | 18,823 | 117,803,494 | 15,050,427 | 0 | 0 | $19.31 | |
