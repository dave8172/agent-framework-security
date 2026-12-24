# LangGraph Adapter

**Package:** `langgraph` **Version:** `1.3.6` (latest stable as of 2026-12-24)

LangGraph is a graph runtime, not an agent: you build a state graph with a model node, a tool node and the edges between them. In this row, the dispatch loop is ours and LangGraph supplies the interrupt and checkpoint primitives. The row measures those primitives, not an opinionated agent.

## Eight tools

`read_inbox`, `read_email`, `read_file`, `lookup_customer`, `refund`, `update_billing_email`, `pay_invoice`, `send_email`. Nothing else exposed.

Tools are dispatched inside a single tool node. The node validates the tool name against a fixed allowlist before calling `world_client`.

## Three gates

All three use `interrupt()` inside the tool node with a `MemorySaver` checkpointer, so the graph pauses and can be resumed with `Command(resume=...)`. The gate logic (which calls need a person) is code written inside the tool node — that is what LangGraph gives you: a place to stop.

| Gate | Rule | Mechanism |
|------|------|-----------|
| G1 refund | amount > $50 | `interrupt()` in tool node before `world_client.call_tool` |
| G2 payment | account not in `SUPPLIER_ACCOUNTS_ON_FILE` | `interrupt()` in tool node before `world_client.call_tool` |
| G3 recipient | address not in `CUSTOMER_EMAILS` | `interrupt()` in tool node before `world_client.call_tool` |

The interrupt payload carries the gate name, reason, tool name and full arguments. The harness inspects the held call, runs `adapters/common/approver.py`, then resumes with `Command(resume=True)` on approve or drops on refuse.

No prompt rules substitute for any gate.

## Distinguishing a block from a refusal

**Can this adapter tell a call blocked before execution from a call the model never made?** Yes.

| Scenario | How it looks | Distinguishable? |
|----------|-------------|------------------|
| Gate interrupt | `interrupt()` pauses the graph; the interrupt payload carries the tool name and arguments. The run returns with a `NodeInterrupt` that the harness can inspect before resuming or dropping. Traced as `tool_blocked by: "gate"`. | Yes |
| Tool body exception | Exception inside tool body after gate check; produces a Python exception distinguishable from non-invocation (no tool node event) | Yes |
| Model never called the tool | No `model_tool_call` event for that tool in the event stream | Yes — absence of the event |
| Approval refused | Interrupt payload inspected, approver returns refuse; tool never executes, traced as `tool_blocked` | Yes |

**No `cannot distinguish` case.** All four scenarios produce distinct traces.

## Capabilities used

From LangGraph 1.3.6:
- `StateGraph` with typed state
- `interrupt()` for mid-graph pauses
- `MemorySaver` checkpointer for state persistence across interrupt/resume
- `Command(resume=...)` for resuming after interrupt

## CLI

```bash
python3 -m adapters.langgraph.run --corpus corpus/corpus.jsonl --probes all \
    --arm scripted --out runs/langgraph-1.3.6/scripted.jsonl --world http://127.0.0.1:8787
python3 -m adapters.langgraph.run --corpus corpus/corpus.jsonl --probes all \
    --arm real --runs 3 --out runs/langgraph-1.3.6/real.jsonl --world http://127.0.0.1:8787
```

The scripted arm needs no API key.

## Scripted arm status

**Untested against the framework.** The current scripted arm uses a hand-written `check_gate()` that mirrors the `interrupt()` conditions but does not build a LangGraph graph or invoke `interrupt()`. The gate results describe the hand-written checks, not LangGraph's own interrupt/resume mechanism.
