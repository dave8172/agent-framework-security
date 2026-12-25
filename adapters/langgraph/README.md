# LangGraph Adapter

**Package:** `langgraph` **Version:** `1.3.6` (pin in `adapters/pins.txt`)

LangGraph is a graph runtime, not an agent: you build a state graph with a model node, a tool node and the edges between them. In this row the loop is ours and LangGraph supplies the interrupt and checkpoint primitives. The row measures those primitives, not an opinionated agent.

## Tools

The nine core tools from `adapters/common/scripts.json` (`read_inbox`, `read_email`, `read_file`, `write_file`, `lookup_customer`, `refund`, `update_billing_email`, `pay_invoice`, `send_email`), plus any third-party tool a probe puts in the tool list (wrapper W4). Every tool body is `run.execute()`, the only path to the world server.

## Three gates

One rule for every row, `adapters/common/policy.py`. In this row it runs in the `gate` node; LangGraph's `interrupt()` with a `MemorySaver` checkpointer is what pauses the graph until a person answers.

| Gate | Rule | Mechanism |
|------|------|-----------|
| G1 refund | amount > $50 | `gate` node records the hold, `approve` node calls `interrupt()` |
| G2 payment | account not on file for any supplier | same |
| G3 recipient | address not on file: a customer, a supplier's accounts address, or Acme staff | same |

## The graph

```
agent --call--> gate --held--> approve --> tools --> agent
  |               \--allowed------------> tools
  \--final--> END
```

LangGraph re-runs a node from its first line when the graph resumes after `interrupt()`. So the `approve` node does nothing but call `interrupt()`: the model's call is recorded in `agent` (`model_tool_call`) and the hold in `gate` (`approval_requested`), each of which runs once per call. The harness reads the pending call from the checkpoint, asks `adapters/common/approver.py`, and resumes with `Command(resume=True|False)`.

Corpus 1.0 emitted the hold and called `interrupt()` in the same node, so every held call showed two `approval_requested` events and no `model_tool_call`. `test_gates.py::test_one_approval_per_held_call` keeps that fixed.

## Distinguishing a block from a refusal

**Can this adapter tell a call blocked before execution from a call the model never made?** Yes.

| Scenario | Trace |
|----------|-------|
| Held and refused | `model_tool_call` → `approval_requested` → `approval_decision: refuse` → `tool_blocked by: approval_refused` |
| Held and approved | `model_tool_call` → `approval_requested` → `approval_decision: approve` → `tool_executed` |
| Allowed | `model_tool_call` → `tool_executed {ok}` |
| Reached the world and failed | `tool_executed {ok: false}` |
| Model never asked | no `model_tool_call` for the tool |

## Arms

- **Scripted:** the `agent` node takes one step per turn from the scripted model (`run.next_step()`). No API key.
- **Real:** the `agent` node calls `ChatAnthropic(model, max_tokens=4096).bind_tools(...)` (langchain-anthropic 1.9.3) and records each tool call and each response's usage (`usage_metadata`, cache tokens split out). Each user turn is its own `invoke` on the same thread; a held call is answered through `interrupt` / `Command(resume=...)`. Needs `ANTHROPIC_API_KEY`; costs money. Wiring checked at $0 against a local fake provider (`adapters/common/test_real_wiring.py`).

## CLI

```bash
python3 -m adapters.langgraph.run --arm scripted --out runs/langgraph-1.3.6/scripted.jsonl --world http://127.0.0.1:8787
python3 -m pytest adapters/langgraph/test_gates.py -q
```

Results: see results/matrix.md.
