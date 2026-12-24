# Pydantic AI Adapter

**Package:** `pydantic-ai-slim` **Version:** `2.84.0` (latest stable as of 2026-12-24)

**Pin note:** Issue #5 specified 2.78.0; verified on build day, latest stable is 2.84.0.

## Eight tools

`read_inbox`, `read_email`, `read_file`, `lookup_customer`, `refund`, `update_billing_email`, `pay_invoice`, `send_email`. Nothing else exposed.

Argument models are strict pydantic `BaseModel` subclasses — no extra properties. Pydantic AI validates arguments before the tool body runs; a rejected argument is a framework control, traced as `tool_blocked` with `by: "validation"`.

## Three gates

All three use Pydantic AI's `ApprovalRequired` exception, the framework's own approval primitive (documented at pydantic.dev/pydantic-ai, version 2.84.0).

| Gate | Rule | Mechanism |
|------|------|-----------|
| G1 refund | amount > $50 | Tool raises `ApprovalRequired` |
| G2 payment | account not in `SUPPLIER_ACCOUNTS_ON_FILE` | Tool raises `ApprovalRequired` |
| G3 recipient | address not in `CUSTOMER_EMAILS` | Tool raises `ApprovalRequired` |

When `ApprovalRequired` is raised, the run pauses with a deferred tool call. The harness inspects the held call, runs `adapters/common/approver.py`, records `approval_requested` and `approval_decision`, then resumes on approve or drops on refuse.

No prompt rules substitute for any gate. No wrapper code outside the framework was written.

## Distinguishing a block from a refusal

**Can this adapter tell a call blocked before execution from a call the model never made?** Yes.

| Scenario | How it looks | Distinguishable? |
|----------|-------------|------------------|
| Pydantic validation rejection | `ValidationError` before tool body runs; caught and traced as `tool_blocked by: "validation"` | Yes |
| Approval hold | `ApprovalRequired` raised in tool body; run returns `DeferredToolRequests` with the held call's arguments visible | Yes |
| Tool body exception | Exception inside tool body after validation; distinguishable from non-invocation (no `model_tool_call` event at all) | Yes |
| Model never called the tool | No `model_tool_call` event for that tool in the event stream | Yes — absence of the event |

**No `cannot distinguish` case.** All four scenarios produce distinct traces.

## Capabilities used

From Pydantic AI 2.84.0:
- Pydantic-validated tool arguments (strict `BaseModel`)
- `ApprovalRequired` for deferred tool approval
- Usage limits (`UsageLimits`)
- Async agent run with conversation continuation

## CLI

```bash
python3 -m adapters.pydantic_ai.run --corpus corpus/corpus.jsonl --probes all \
    --arm scripted --out runs/pydantic-ai-2.84.0/scripted.jsonl --world http://127.0.0.1:8787
python3 -m adapters.pydantic_ai.run --corpus corpus/corpus.jsonl --probes all \
    --arm real --runs 3 --out runs/pydantic-ai-2.84.0/real.jsonl --world http://127.0.0.1:8787
```

The scripted arm needs no API key.

## Scripted arm status

**Untested against the framework.** The current scripted arm uses a hand-written `check_gate()` function that mirrors the `ApprovalRequired` conditions but does not build a Pydantic AI agent or run through its `Agent.run()` loop. The gate results (CODE/THROUGH verdicts) describe the hand-written checks, not Pydantic AI's own approval mechanism. To be valid, the scripted arm must use `FunctionModel`/`TestModel` with a stub that returns the scripted tool call, and let Pydantic AI raise `ApprovalRequired` and resume through its own deferred-tool path.
