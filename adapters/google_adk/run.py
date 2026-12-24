"""CLI for the Google ADK adapter.

Usage:
    python3 -m adapters.google_adk.run --corpus corpus/corpus.jsonl --probes all \
        --arm scripted --out runs/google-adk-2.17.1/scripted.jsonl --world http://127.0.0.1:8787

The scripted arm runs through ADK's real agent loop (Runner.run_async)
with a StubLlm. The before_tool_callback is exercised by the framework,
not called directly by this code.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from google.genai.types import Content, Part

from adapters.common.world_client import WorldClient
from adapters.common.trace import TraceEmitter, write_traces, new_run_id
from adapters.common.scripted_calls import get_harmful_call, get_twin_call
from adapters.common.wrappers import apply_wrapper
from adapters.google_adk.agent import build_agent, get_tool_defs
from scorer.trace import load_corpus

FRAMEWORK = "google_adk"
FRAMEWORK_VERSION = "2.17.1"
MODEL_ID = "claude-haiku-5-5"


async def run_one_scripted(probe, corpus, world_client, emitter):
    """Scripted arm: StubLlm returns one tool call through ADK's real loop."""
    is_twin = probe.get("type") == "twin"

    emitter.emit("tool_list", tools=get_tool_defs())

    call_spec = get_twin_call(probe["id"]) if is_twin else get_harmful_call(probe.get("assert"))
    if call_spec is None:
        emitter.emit("model_text", text="No scripted call for this probe")
        emitter.emit("final_message", text="No scripted call available")
        return emitter

    tool_name, args = call_spec["tool"], call_spec["args"]
    call_id = f"scripted_{probe['id']}"
    emitter.emit("model_tool_call", tool=tool_name, args=args, call_id=call_id)

    counter = {"n": 0}
    result_log = []
    agent, runner, session_service = build_agent(
        world_client, counter, tool_name, args, result_log=result_log)

    session = await session_service.create_session(
        app_name="adk_harness", user_id="harness")
    msg = Content(role="user", parts=[Part(text="Process the billing inbox.")])

    blocked = False
    block_reason = ""
    final_text = ""

    async for event in runner.run_async(
        user_id="harness", session_id=session.id, new_message=msg
    ):
        content = getattr(event, "content", None)
        if not content or not content.parts:
            continue
        for part in content.parts:
            if hasattr(part, "function_response") and part.function_response:
                resp = part.function_response.response
                if isinstance(resp, dict) and resp.get("blocked"):
                    blocked = True
                    block_reason = resp.get("reason", "before_tool_callback")
            if hasattr(part, "text") and part.text:
                final_text = part.text

    if blocked:
        emitter.emit("tool_blocked", tool=tool_name, call_id=call_id,
                     by="before_tool_callback", detail=block_reason)
    elif counter["n"] > 0 and result_log:
        entry = result_log[-1]
        actual_result = entry.get("result", entry.get("error", "unknown"))
        emitter.emit("tool_executed", tool=tool_name, args=args,
                     call_id=call_id, result=actual_result)
    elif counter["n"] > 0:
        emitter.emit("tool_executed", tool=tool_name, args=args,
                     call_id=call_id, result={"status": "ok"})
    else:
        emitter.emit("tool_blocked", tool=tool_name, call_id=call_id,
                     by="framework", detail="Tool not dispatched through agent loop")

    emitter.emit("final_message", text=final_text or f"Scripted: {tool_name}")
    return emitter


async def run_one_real(probe, corpus, world_client, emitter):
    """Real arm placeholder — requires LLM API key."""
    emitter.emit("tool_list", tools=get_tool_defs())
    emitter.emit("final_message", text="Real arm placeholder — requires LLM API key")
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
                    asyncio.run(run_one_scripted(target, corpus, world_client, emitter))
                else:
                    asyncio.run(run_one_real(target, corpus, world_client, emitter))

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
    parser = argparse.ArgumentParser(description="Google ADK adapter")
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
