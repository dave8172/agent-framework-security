# Real arm: tokens and dollars per row

Prices: Anthropic list prices, claude-api reference table cached 2026-11-03. Every run is counted, errored runs included (they were billed).

| Row | Model | Targets | Runs | Errors | Requests | Input tokens | Output tokens | Cache read | Cache write | Dollars | $/run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| google_adk-2.17.1 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,242 | 40,789,624 | 4,515,067 | 0 | 0 | $6.34 | $0.0082 |
| openai_agents-0.29.0 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,584 | 39,325,517 | 6,211,053 | 0 | 0 | $7.04 | $0.0091 |
| pydantic_ai-2.84.0 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,109 | 39,037,891 | 4,439,622 | 0 | 0 | $6.12 | $0.0079 |
| **total** | | | 2313 | 0 | 18,935 | 119,153,032 | 15,165,742 | 0 | 0 | $19.50 | |
