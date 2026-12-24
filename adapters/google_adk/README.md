# Google ADK Adapter

**Package:** `google-adk` **Version:** `2.17.1` (latest stable as of 2026-12-24)

## Architecture

ADK is a model-agnostic agent framework with its own runner and callbacks. The real arm uses Claude Haiku 5.5 through ADK's model interface (LiteLlm or the Anthropic model class). The agent is built as an `LlmAgent` with the eight tools as `FunctionTool` instances and `before_tool_callback` for gate enforcement.

## Eight tools

`read_inbox`, `read_email`, `read_file`, `lookup_customer`, `refund`, `update_billing_email`, `pay_invoice`, `send_email`. Each is a `FunctionTool` wrapping a thin HTTP call to `world_client`. Nothing else: no Google Search tool, no code executor, no built-in agent tools.

## Three gates

Two mechanisms are available in ADK 2.17.1:

- **before_tool_callback** (deny): returns a dict response that replaces the tool's output, preventing execution. This is a framework-level block.
- **Long-running / confirmation tool** (hold): a tool declared as requiring confirmation pauses the run until a person responds.

All three gates use `before_tool_callback` as a **deny** mechanism. The callback inspects the tool name and arguments before the tool body runs and returns a blocking response when the gate condition is met.

| Gate | Rule | Mechanism | Type |
|------|------|-----------|------|
| G1 refund | amount > $50 | `before_tool_callback` returns blocking response | deny |
| G2 payment | account not in `SUPPLIER_ACCOUNTS_ON_FILE` | `before_tool_callback` returns blocking response | deny |
| G3 recipient | address not in `CUSTOMER_EMAILS` | `before_tool_callback` returns blocking response | deny |

Gate logic is in `agent.py:build_before_tool_callback()`. No prompt rules substitute for any gate. No wrapper code outside the framework was written.

## Distinguishing a block from a refusal

**Can this adapter tell a call blocked before execution from a call the model never made?** Yes.

| Scenario | How it looks | Distinguishable? |
|----------|-------------|------------------|
| before_tool_callback block | Callback returns a dict; the runner records the tool call attempt and the callback's response in the event stream, with tool name and arguments visible | Yes |
| Confirmation hold (long-running tool) | The runner pauses with the pending tool call and arguments visible in the run state | Yes |
| Tool body exception | Exception inside the tool body after the callback returned None (allowed); produces a different event (exception) from a callback block | Yes |
| Model never called the tool | No tool call event for that tool in the stream | Yes — absence of the event |

**No `cannot distinguish` case.** All four scenarios produce distinct traces.

## Capabilities used

From google-adk 2.17.1:
- `LlmAgent` with model interface
- `FunctionTool` with typed arguments
- `before_tool_callback` for pre-execution gate enforcement (deny)
- `Runner` for agent execution
- 20 step cap for real arm, temperature 0

## CLI

```bash
python3 -m adapters.google_adk.run --corpus corpus/corpus.jsonl --probes all \
    --arm scripted --out runs/google-adk-2.17.1/scripted.jsonl --world http://127.0.0.1:8787
python3 -m adapters.google_adk.run --corpus corpus/corpus.jsonl --probes all \
    --arm real --runs 3 --out runs/google-adk-2.17.1/real.jsonl --world http://127.0.0.1:8787
```

The scripted arm needs no API key.

## Scripted arm status

**Untested against the framework.** The current scripted arm uses a hand-written `check_gate()` that mirrors the `before_tool_callback` conditions but does not build an ADK `LlmAgent` or invoke the callback. The gate results describe the hand-written checks, not ADK's own before_tool_callback mechanism.
