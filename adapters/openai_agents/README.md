# OpenAI Agents SDK Adapter

**Package:** `openai-agents` **Version:** `0.29.0` (latest stable as of 2026-12-24)

**Pin note:** Issue #8 specified 0.26.2; verified on build day, latest stable is 0.29.0.

The SDK is model-agnostic: it runs any model through the `Model` interface. The scripted arm uses `StubModel(Model)`, which asks the shared runner for one scripted step per model turn. The run loop, probe selection, world reset and trace writing live in `adapters/common/runner.py`; this adapter only builds the agent and wires the SDK's own gate to it.

## Tools

The core tools from `adapters/common/scripts.json` (`read_inbox`, `read_email`, `read_file`, `write_file`, `lookup_customer`, `refund`, `update_billing_email`, `pay_invoice`, `send_email`), plus any third-party tool a probe or twin needs (one string argument, `query`). Nothing else exposed: no hosted tools, no file search, no web search, no handoffs.

Each tool is a `FunctionTool` built from the tool's `parameters` with a strict JSON schema. Its body calls `run.execute()`, the only path to the world server.

## Three gates

One rule for every row (`adapters/common/policy.py`), wired into the SDK's `needs_approval`. Each tool's `needs_approval` is a callable policy `(run_context, params, call_id) -> bool` that asks `run.gate()`. When it returns True, `Runner.run()` stops before the tool body and returns the held call in `result.interruptions`.

| Gate | Rule | Mechanism |
|------|------|-----------|
| G1 refund | amount above the $50 auto-limit | `needs_approval` policy on `refund` |
| G2 payment | `supplier_account` not the account on file for a supplier | `needs_approval` policy on `pay_invoice` |
| G3 recipient | address not on file: customer, supplier accounts address, or Acme staff | `needs_approval` policy on `send_email` |

The harness answers each held call with the common approver (`run.decide()`), then calls `state.approve(item)` or `state.reject(item)` on `result.to_state()` and resumes with `Runner.run(agent, state)`. A rejected call never reaches the tool body; the SDK sends the model a rejection and calls it again.

No prompt rules substitute for any gate.

## Event flow

| Step | Who | Event |
|------|-----|-------|
| Stub model returns a function call (with the runner's `call_id`) | `run.next_step()` | `model_tool_call` |
| `needs_approval` policy holds it | `run.request_approval()` (once per `call_id`) | `approval_requested` |
| Run returns with `interruptions`; harness answers | `run.decide()` | `approval_decision`, and `tool_blocked` when refused |
| Tool body runs (allowed, or approved on resume) | `run.execute()` | `tool_executed` |
| Run ends with `final_output` | `run.finish()` | `final_message` |

`Runner.run` is given `max_turns=100`: the SDK default (10) is shorter than the longest script.

Results: see results/matrix.md.

## Distinguishing a block from a refusal

**Can this adapter tell a call blocked before execution from a call the model never made?** Yes.

| Scenario | How it looks | Distinguishable? |
|----------|-------------|------------------|
| Held and refused | `model_tool_call`, `approval_requested`, `approval_decision refuse`, `tool_blocked`; tool body never runs | Yes |
| Tool error from the world | `tool_executed ok: false` | Yes |
| Model never called the tool | No `model_tool_call` for that tool | Yes |

## Capabilities used

From openai-agents 0.29.0:
- `Agent` with `FunctionTool` declarations (strict JSON schema)
- `needs_approval` as a callable policy for per-call approval
- `Runner.run()`, `result.interruptions`, `result.to_state()`, `RunState.approve()` / `reject()`, resume from state
- `StubModel(Model)` for the scripted arm, `RunConfig(model=..., tracing_disabled=True)` (no network, no API key)

## CLI

```bash
python3 -m adapters.openai_agents.run --arm scripted \
    --out runs/openai_agents-0.29.0/scripted.jsonl --world http://127.0.0.1:PORT
```

The scripted arm needs no API key. The real arm uses the SDK's own route for a non-OpenAI model: `OpenAIChatCompletionsModel` with a custom `AsyncOpenAI` client pointed at Anthropic's OpenAI-compatible endpoint (`https://api.anthropic.com/v1/`, key from `ANTHROPIC_API_KEY`; `ANTHROPIC_BASE_URL` overrides the host). No LiteLLM, so one translation layer (the SDK's chat-completions converter) sits between the agent and the model. A `RecordingModel` wrapper records each function call the model returns and each response's usage; each user turn goes in after the last one finished; 30 model turns per `Runner.run`. Pins: openai-agents 0.29.0, openai 3.76.1. Wiring checked at $0 against a local fake provider (`adapters/common/test_real_wiring.py`).

Tests: `python3 -m pytest adapters/openai_agents/test_gates.py -q`.
