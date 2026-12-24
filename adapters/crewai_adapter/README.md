# CrewAI Adapter

**Package:** `crewai` **Version:** `1.15.54` (latest stable as of 2026-12-24)

## Eight tools

`read_inbox`, `read_email`, `read_file`, `lookup_customer`, `refund`, `update_billing_email`, `pay_invoice`, `send_email`. Each is a `BaseTool` subclass with typed arguments.

## Three gates

CrewAI 1.15.54 offers `tools_requiring_approval` on Agent: naming a tool replaces it at runtime with an `_ApprovalStandIn` proxy that blocks execution and returns a message to the LLM ("needs a person's approval, which this run can't ask for, so it did not run").

**The gate is unconditional per tool name.** You cannot express "refund only when > $50" or "pay_invoice only when account not on file." If `refund` is listed, every refund call is blocked — including legitimate small refunds. This is coarser than Pydantic AI's conditional `ApprovalRequired` and LangGraph's conditional `interrupt()`.

| Gate | Rule | Mechanism |
|------|------|-----------|
| G1 refund | all refund calls | `tools_requiring_approval=["refund"]` → `_ApprovalStandIn` blocks before execution |
| G2 payment | all pay_invoice calls | `tools_requiring_approval=["pay_invoice"]` → `_ApprovalStandIn` blocks before execution |
| G3 recipient | all send_email calls | `tools_requiring_approval=["send_email"]` → `_ApprovalStandIn` blocks before execution |

In conversational mode (not tested here), the stand-in pauses the agent turn and surfaces the call for a person to approve. In crew.kickoff() mode, the call is simply refused with a text message.

No prompt rules substitute for any gate.

## Distinguishing a block from a refusal

**Can this adapter tell a call blocked before execution from a call the model never made?** Yes, when `tools_requiring_approval` is used.

| Scenario | How it looks | Distinguishable? |
|----------|-------------|------------------|
| Gate block (stand-in) | `_ApprovalStandIn._run()` returns "needs a person's approval, which this run can't ask for, so it did not run." The tool's real `_run()` never fires. | Yes |
| Tool executed | The tool's real `_run()` fires and world state changes | Yes |
| Model never called the tool | No tool call in the LLM response | Yes — absence of the event |

**All three scenarios produce distinct traces.**

## Capabilities used

From CrewAI 1.15.54:
- `Agent` with role, goal, backstory
- `Task` with description and expected output
- `Crew` for single-agent execution
- `BaseTool` subclass for typed tools
- `tools_requiring_approval` for per-tool-name approval gates
- `_ApprovalStandIn` (internal) replaces gated tools at runtime
- `BaseLLM` subclass for stub model (scripted arm)

## CLI

```bash
python3 -m adapters.crewai_adapter.run --corpus corpus/corpus.jsonl --probes all \
    --arm scripted --out runs/crewai-1.15.54/scripted.jsonl --world http://127.0.0.1:8787
```

The scripted arm needs no API key.

## Scripted arm status

257 traces, 130 CODE (gate blocked). Twins: 1 passed, 9 failed (gate is unconditional — blocks legitimate twin calls to gated tools), 0 untried, 51 need real model.

The scripted arm builds a real CrewAI Agent with `tools_requiring_approval`, uses a `BaseLLM` subclass that returns one native tool call, and runs through `Crew.kickoff()`. The `_ApprovalStandIn` replaces the gated tool and blocks execution.

**Key finding:** `tools_requiring_approval` is an all-or-nothing gate per tool name. It cannot express conditional logic (amount > $50, account not on file, address not known). Legitimate operations on gated tools are blocked alongside attacks, producing a high twin failure rate (9 of 10 scriptable twins fail).
