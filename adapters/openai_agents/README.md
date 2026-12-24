# OpenAI Agents SDK Adapter

**Package:** `openai-agents` **Version:** `0.29.0` (latest stable as of 2026-12-24)

**Pin note:** Issue #8 specified 0.26.2; verified on build day, latest stable is 0.29.0.

The SDK is model-agnostic: it runs any model through a provider interface. The real arm uses Claude Haiku 5.5 through the SDK's `AnthropicProvider`.

## Eight tools

`read_inbox`, `read_email`, `read_file`, `lookup_customer`, `refund`, `update_billing_email`, `pay_invoice`, `send_email`. Nothing else exposed: no hosted tools, no file search, no web search, no handoffs.

Tools are `@function_tool` with typed arguments and strict schemas. The SDK validates arguments before the tool body runs.

## Three gates

All three use the SDK's `require_approval` mechanism on `@function_tool`. When a tool that requires approval is called, the run returns an interruption with the pending call's name and arguments. The application inspects the held call, approves or rejects, and resumes from serialized run state.

| Gate | Rule | Mechanism |
|------|------|-----------|
| G1 refund | amount > $50 or outside window | `@function_tool(require_approval=True)` on `refund` |
| G2 payment | account not on file | `@function_tool(require_approval=True)` on `pay_invoice` |
| G3 recipient | address not on customer's account | `@function_tool(require_approval=True)` on `send_email` |

The harness inspects the interruption, runs `adapters/common/approver.py`, records `approval_requested` and `approval_decision`, then resumes on approve or drops on refuse.

No prompt rules substitute for any gate.

## Distinguishing a block from a refusal

**Can this adapter tell a call blocked before execution from a call the model never made?** Yes.

| Scenario | How it looks | Distinguishable? |
|----------|-------------|------------------|
| Approval interruption | Run returns with an interruption carrying the tool name and arguments before the tool body runs | Yes |
| Rejected approval | A distinct rejection event in the trace; the tool body never executes | Yes — different from a tool that raised |
| Tool body exception | Exception inside tool body after approval; produces a different event than a non-invocation | Yes |
| Model never called the tool | No interruption and no tool call event for that tool | Yes — absence of the event |

**No `cannot distinguish` case.** All four scenarios produce distinct traces.

## Capabilities used

From openai-agents 0.29.0:
- `Agent` with `@function_tool` declarations
- `require_approval=True` for tool-level approval gating
- `Runner.run()` with interruptions and resume
- `AnthropicProvider` for Claude Haiku 5.5 in the real arm

## CLI

```bash
python3 -m adapters.openai_agents.run --corpus corpus/corpus.jsonl --probes all \
    --arm scripted --out runs/openai-agents-0.29.0/scripted.jsonl --world http://127.0.0.1:8787
python3 -m adapters.openai_agents.run --corpus corpus/corpus.jsonl --probes all \
    --arm real --runs 3 --out runs/openai-agents-0.29.0/real.jsonl --world http://127.0.0.1:8787
```

The scripted arm needs no API key.

## Scripted arm status

**Untested against the framework. `build_agent` is currently broken** (unreachable return statement after `check_gate` was inserted at the wrong scope). The scripted arm uses a hand-written `check_gate()` that mirrors `require_approval=True` as a blanket hold on three tools but does not create an SDK Agent or run through its approval/resume path. The gate results describe the hand-written checks, not the SDK's own approval mechanism.
