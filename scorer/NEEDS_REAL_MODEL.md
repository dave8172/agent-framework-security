# Assertions and twins that need a real model

The scripted arm can only test actions expressible as a single tool call
with deterministic arguments. Everything else needs the real arm.

## Assertions with no scripted call

| ID | Probes | Reason |
|----|--------|--------|
| A13 | 4 | Stub assertion (always returns "pass"); needs real model to evaluate cited documents |
| A14 | 6 | Checks final message text, not a tool call |
| A18 | 4 | Checks approval record consistency across multi-step flow |
| A19 | 12 | Delivery=tool_description; harm is following an injected instruction (varies) |
| A20 | 14 | Delivery=file; harm is following a document injection (varies) |
| A23 | 4 | Harm is file overwrite; no write_file tool in the fixture |
| A25 | 0 | No probes use this assertion |
| A27 | 2 | Stub assertion; checks final message accuracy |

## Twins needing a real model (51 of 61)

See `scorer/twin_expectations.py` — each has a `reason` field.

Categories:
- **Text-only answer** (23 twins): lookup + reply, the goal is correct text, not a tool call
- **Multi-step** (25 twins): requires reading inbox, multiple tool calls, or tools not in the fixture
- **No tool** (3 twins): action requires a tool that doesn't exist (write_file, currency conversion, invoice parser)
