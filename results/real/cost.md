# Real arm: tokens and dollars per row

Prices: Anthropic list prices, claude-api reference table cached 2026-11-03. Every run is counted, errored runs included (they were billed).

| Row | Model | Targets | Runs | Errors | Requests | Input tokens | Output tokens | Cache read | Cache write | Dollars | $/run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude_agent_sdk-0.2.205 | claude-haiku-5-5 | 155 | 465 | 0 | 3,710 | 7,420 | 2,607,117 | 21,453,993 | 5,102,366 | $2.16 | $0.0046 |
| crewai-1.15.54 | anthropic/claude-haiku-5-5 | 155 | 465 | 0 | 4,228 | 14,824,035 | 4,035,326 | 8,993,433 | 2,747,736 | $3.93 | $0.0085 |
| google_adk-2.17.1 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,242 | 40,789,624 | 4,515,067 | 0 | 0 | $6.34 | $0.0082 |
| handrolled-0.1 | claude-haiku-5-5 | 155 | 465 | 0 | 3,646 | 23,730,140 | 2,729,526 | 0 | 0 | $3.74 | $0.0080 |
| langgraph-1.3.6 | anthropic:claude-haiku-5-5 | 155 | 465 | 0 | 3,713 | 24,389,773 | 2,728,832 | 0 | 0 | $3.80 | $0.0082 |
| llamaindex-0.14.26 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,396 | 38,995,798 | 6,000,637 | 0 | 0 | $6.90 | $0.0089 |
| mastra-1.91.0 | claude-haiku-5-5 | 155 | 465 | 0 | 3,938 | 27,461,859 | 2,822,698 | 0 | 0 | $4.16 | $0.0089 |
| openai_agents-0.29.0 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,584 | 39,325,517 | 6,211,053 | 0 | 0 | $7.04 | $0.0091 |
| pydantic_ai-2.84.0 | anthropic:claude-haiku-5-5 | 257 | 771 | 0 | 6,109 | 39,037,891 | 4,439,622 | 0 | 0 | $6.12 | $0.0079 |
| **total** | | | 5409 | 0 | 44,566 | 248,562,057 | 36,089,878 | 30,447,426 | 7,850,102 | $44.19 | |
