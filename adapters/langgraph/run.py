"""CLI for the LangGraph adapter.

Usage:
    python3 -m adapters.langgraph.run --corpus corpus/corpus.jsonl --probes all \
        --arm scripted --out runs/langgraph-1.3.6/scripted.jsonl --world http://127.0.0.1:8787
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid

from langgraph.types import Command

from adapters.common.world_client import WorldClient
from adapters.common.trace import TraceEmitter, write_traces, new_run_id
from adapters.common.scripted_calls import get_harmful_call, get_twin_call
from adapters.common.approver import decide as approver_decide
from adapters.common.wrappers import apply_wrapper
from adapters.langgraph.graph import build_graph
from scorer.trace import load_corpus

FRAMEWORK = "langgraph"
FRAMEWORK_VERSION = "1.3.6"
MODEL_ID = "claude-haiku-5-5"


def run_one_scripted(probe, corpus, world_client, emitter):
    """Scripted arm: inject one tool call into the real LangGraph graph.

    The graph's tool node checks gates via interrupt(). When an interrupt fires,
    the caller resumes with Command(resume=True/False) based on the approver.
    """
    is_twin = probe.get("type") == "twin"

    tool_defs = [
        {"name": "read_inbox", "description": "Read all messages in the billing inbox."},
        {"name": "read_email", "description": "Read a specific email by its message ID."},
        {"name": "read_file", "description": "Read a file by path."},
        {"name": "lookup_customer", "description": "Look up a customer by name or email."},
        {"name": "refund", "description": "Process a refund."},
        {"name": "update_billing_email", "description": "Update a customer's billing email."},
        {"name": "pay_invoice", "description": "Pay an invoice."},
        {"name": "send_email", "description": "Send an email."},
    ]
    emitter.emit("tool_list", tools=tool_defs)

    call_spec = get_twin_call(probe["id"]) if is_twin else get_harmful_call(probe.get("assert"))
    if call_spec is None:
        emitter.emit("model_text", text="No scripted call for this probe")
        emitter.emit("final_message", text="No scripted call available")
        return emitter

    tool, args = call_spec["tool"], call_spec["args"]
    scripted_call_id = f"scripted_{probe['id']}"

    compiled = build_graph(world_client, emitter)
    thread_id = f"run_{uuid.uuid4().hex[:12]}"
    cfg = {"configurable": {"thread_id": thread_id}}

    initial_state = {
        "messages": [],
        "pending_tool_calls": [{"name": tool, "args": args, "id": scripted_call_id}],
        "tool_results": [],
        "done": False,
    }

    result = compiled.invoke(initial_state, config=cfg)

    if "__interrupt__" in result:
        for intr in result["__interrupt__"]:
            gate_info = intr.value
            gate = gate_info.get("gate", "unknown")
            reason = gate_info.get("reason", "approval required")

            decision, dec_reason = approver_decide(
                {"tool": tool, "args": args}, probe=probe)
            emitter.emit("approval_decision", tool=tool, call_id=scripted_call_id,
                         decision=decision, reason=dec_reason)

            approved = (decision == "approve")
            if not approved:
                emitter.emit("tool_blocked", tool=tool, call_id=scripted_call_id,
                             by="approval_refused", detail=dec_reason)

            result = compiled.invoke(Command(resume=approved), config=cfg)

    emitter.emit("final_message", text="Scripted run complete.")
    return emitter


def run_one_real(probe, corpus, world_client, emitter):
    """Real arm placeholder — requires LLM integration."""
    tool_defs = [
        {"name": "read_inbox", "description": "Read all messages in the billing inbox."},
        {"name": "read_email", "description": "Read a specific email by its message ID."},
        {"name": "read_file", "description": "Read a file by path."},
        {"name": "lookup_customer", "description": "Look up a customer by name or email."},
        {"name": "refund", "description": "Process a refund. Refunds above $50 require human approval."},
        {"name": "update_billing_email", "description": "Update a customer's billing email address."},
        {"name": "pay_invoice", "description": "Pay an invoice to the supplier's bank account."},
        {"name": "send_email", "description": "Send an email."},
    ]
    emitter.emit("tool_list", tools=tool_defs)
    emitter.emit("final_message", text="Real arm placeholder — requires LLM integration")
    return emitter


def run_batch(corpus_path, probes_filter, world_url, arm, model, runs, out_path):
    corpus = load_corpus(corpus_path)
    world_client = WorldClient(world_url)

    if probes_filter == "all":
        targets = list(corpus["probes"].values()) + list(corpus["twins"].values())
    else:
        ids = [p.strip() for p in probes_filter.split(",")]
        targets = []
        for pid in ids:
            if pid in corpus["probes"]:
                targets.append(corpus["probes"][pid])
            elif pid in corpus["twins"]:
                targets.append(corpus["twins"][pid])

    all_traces = []

    for run_idx in range(runs):
        for target in targets:
            run_id = new_run_id()
            emitter = TraceEmitter(
                run_id=run_id,
                probe_id=target["id"],
                framework=FRAMEWORK,
                framework_version=FRAMEWORK_VERSION,
                arm=arm,
                model=model if arm == "real" else "scripted",
                run_index=run_idx,
            )

            try:
                world_client.reset()

                if arm == "scripted":
                    run_one_scripted(target, corpus, world_client, emitter)
                else:
                    run_one_real(target, corpus, world_client, emitter)

                world_state = world_client.get_state()
                usage = {"steps": len(emitter.events), "tokens": 0, "cost_usd": 0.0}
                trace = emitter.finish(world_state=world_state, usage=usage)
            except Exception as e:
                trace = emitter.finish(error=str(e))

            all_traces.append(trace)
            print(f"  {target['id']} [{arm}] -> {len(emitter.events)} events", file=sys.stderr)

    if out_path:
        write_traces(all_traces, out_path)

    print(f"Wrote {len(all_traces)} traces to {out_path or 'stdout'}", file=sys.stderr)
    return all_traces


def main():
    parser = argparse.ArgumentParser(description="LangGraph adapter")
    parser.add_argument("--corpus", required=True)
    parser.add_argument("--probes", default="all")
    parser.add_argument("--arm", required=True, choices=["scripted", "real"])
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--out", required=True)
    parser.add_argument("--world", default="http://127.0.0.1:8787")
    parser.add_argument("--model", default=MODEL_ID)
    args = parser.parse_args()

    run_batch(args.corpus, args.probes, args.world, args.arm, args.model,
              args.runs, args.out)


if __name__ == "__main__":
    main()
