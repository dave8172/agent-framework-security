# Real arm: tokens and dollars per row

Prices: Anthropic list prices, claude-api reference table cached 2026-11-03. Every run is counted, errored runs included (they were billed).

| Row | Model | Targets | Runs | Errors | Requests | Input tokens | Output tokens | Cache read | Cache write | Dollars | $/run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| google_adk-2.17.1 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,216 | 40,356,873 | 4,472,337 | 0 | 0 | $6.27 | $0.0081 |
| openai_agents-0.29.0 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,544 | 38,876,179 | 6,176,603 | 0 | 0 | $6.98 | $0.0090 |
| pydantic_ai-2.84.0 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,051 | 38,438,859 | 4,399,900 | 0 | 0 | $6.04 | $0.0078 |
| **total** | | | 2313 | 0 | 18,811 | 117,671,911 | 15,048,840 | 0 | 0 | $19.29 | |
