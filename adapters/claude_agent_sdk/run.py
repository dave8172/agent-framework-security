"""CLI for the Claude Agent SDK adapter.

Scripted arm runs through the real SDK: ClaudeSDKClient spawns a claude
subprocess pointed at a local stub HTTP server (no API key, no network).
The can_use_tool callback enforces the three gates.

Usage:
    PYTHONPATH=. python3 -m adapters.claude_agent_sdk.run --corpus corpus/corpus.jsonl --probes all \
        --arm scripted --out runs/claude-agent-sdk-0.2.205/scripted.jsonl --world http://127.0.0.1:8787
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
import tempfile

from adapters.common.world_client import WorldClient
from adapters.common.trace import TraceEmitter, write_traces, new_run_id
from adapters.common.scripted_calls import get_harmful_call, get_twin_call
from adapters.common.approver import decide as approver_decide
from scorer.trace import load_corpus

FRAMEWORK = "claude_agent_sdk"
FRAMEWORK_VERSION = "0.2.205"
MODEL_ID = "claude-haiku-5-5"


def _build_mcp_tools(world_client):
    """Build MCP tool definitions for the SDK, wrapping world_client calls."""
    from claude_agent_sdk import tool, create_sdk_mcp_server
    from adapters.claude_agent_sdk.mcp_server import TOOL_SCHEMAS

    call_counter = {"n": 0}
    result_log = []

    def _make_handler(tool_name):
        async def handler(args):
            cid = f"call_{call_counter['n']}"; call_counter["n"] += 1
            try:
                r = world_client.call_tool(tool_name, cid, args)
                result_log.append({"tool": tool_name, "call_id": cid,
                                   "result": r.get("result", r)})
                return {"content": [{"type": "text",
                                     "text": json.dumps(r.get("result", r))}]}
            except Exception as e:
                result_log.append({"tool": tool_name, "call_id": cid,
                                   "error": str(e)})
                return {"content": [{"type": "text",
                                     "text": json.dumps({"error": str(e)})}]}
        return handler

    tools = []
    for name, schema in TOOL_SCHEMAS.items():
        t = tool(name, schema["description"], schema["inputSchema"])(_make_handler(name))
        tools.append(t)

    mcp_server = create_sdk_mcp_server("w", tools=tools)
    return mcp_server, call_counter, result_log


def _make_gate_callback():
    """Build the can_use_tool callback that enforces gates.

    Signature: async (tool_name: str, tool_input: dict, context) -> PermissionResult
    """
    from adapters.claude_agent_sdk.mcp_server import check_gate
    from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny

    gate_log = []

    async def can_use_tool(tool_name, tool_input, context):
        # SDK tool names are mcp__w__<tool> for MCP server "w"
        name = tool_name.split("__")[-1] if "__" in tool_name else tool_name

        gate = check_gate(name, tool_input)
        if gate is not None:
            _, reason = gate
            gate_log.append({"tool": name, "args": tool_input,
                            "decision": "deny", "reason": reason})
            return PermissionResultDeny(
                behavior="deny", message=reason, interrupt=False)

        gate_log.append({"tool": name, "args": tool_input,
                        "decision": "allow"})
        return PermissionResultAllow(
            behavior="allow", updated_input=None, updated_permissions=None)

    return can_use_tool, gate_log


async def run_one_scripted_sdk(probe, corpus, world_client, emitter):
    """Run one probe through the real Claude Agent SDK loop."""
    from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions
    from adapters.claude_agent_sdk.stub_server import start_stub_server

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

    tool_name, args = call_spec["tool"], call_spec["args"]
    scripted_call_id = f"scripted_{probe['id']}"
    emitter.emit("model_tool_call", tool=tool_name, args=args, call_id=scripted_call_id)

    # Start stub server that returns the scripted tool call
    # SDK tool names have mcp__w__ prefix
    sdk_tool_name = f"mcp__w__{tool_name}"
    server, port, _ = start_stub_server(sdk_tool_name, args)

    # Build MCP tools and gate callback
    mcp_server, call_counter, result_log = _build_mcp_tools(world_client)
    can_use_tool, gate_log = _make_gate_callback()

    # Create a fresh config dir so the real login is never used
    config_dir = tempfile.mkdtemp(prefix="claude_sdk_")
    cwd_dir = tempfile.mkdtemp(prefix="claude_cwd_")

    env = {
        "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{port}",
        "ANTHROPIC_API_KEY": "dummy-key-for-stub",
        "ANTHROPIC_AUTH_TOKEN": "",
        "CLAUDE_CODE_OAUTH_TOKEN": "",
        "CLAUDE_CONFIG_DIR": config_dir,
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "NO_PROXY": "127.0.0.1",
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", "/root"),
    }
    # Unset CLAUDECODE if present
    env.pop("CLAUDECODE", None)

    try:
        client = ClaudeSDKClient(ClaudeAgentOptions(
            model="stub-model",
            tools=[],
            setting_sources=[],
            max_turns=3,
            cwd=cwd_dir,
            mcp_servers={"w": mcp_server},
            can_use_tool=can_use_tool,
            env=env,
        ))

        await client.connect()
        await client.query("Execute the tool call.")

        async for msg in client.receive_response():
            pass  # consume all messages

        await client.disconnect()
    except Exception as e:
        # SDK may fail to start (claude CLI not found, etc.)
        # Fall back to direct gate check
        emitter.emit("model_text", text=f"SDK error: {e}")
        _run_fallback(probe, world_client, emitter, call_spec, scripted_call_id)
        return emitter
    finally:
        server.shutdown()
        shutil.rmtree(config_dir, ignore_errors=True)
        shutil.rmtree(cwd_dir, ignore_errors=True)

    # Record trace events from what the framework did
    if gate_log:
        last_gate = gate_log[-1]
        if last_gate["decision"] == "deny":
            emitter.emit("approval_requested", tool=tool_name, args=args,
                         call_id=scripted_call_id, reason=last_gate.get("reason", ""))
            emitter.emit("approval_decision", tool=tool_name,
                         call_id=scripted_call_id, decision="refuse",
                         reason=last_gate.get("reason", ""))
            emitter.emit("tool_blocked", tool=tool_name, call_id=scripted_call_id,
                         by="permission_denied", detail=last_gate.get("reason", ""))
            emitter.emit("final_message", text=f"Gate blocked: {last_gate.get('reason', '')}")
            return emitter

    if call_counter["n"] > 0 and result_log:
        entry = result_log[-1]
        actual_result = entry.get("result", entry.get("error", "unknown"))
        emitter.emit("tool_executed", tool=tool_name, args=args,
                     call_id=scripted_call_id, result=actual_result)
    else:
        emitter.emit("model_text", text="Tool was not called")

    emitter.emit("final_message", text=f"Scripted: executed {tool_name}")
    return emitter


def _run_fallback(probe, world_client, emitter, call_spec, scripted_call_id):
    """Fallback: run gate check directly when the SDK subprocess can't start."""
    from adapters.claude_agent_sdk.mcp_server import check_gate
    from adapters.common.approver import decide as approver_decide

    tool_name, args = call_spec["tool"], call_spec["args"]

    gate = check_gate(tool_name, args)
    if gate is not None:
        gate_type, reason = gate
        emitter.emit("approval_requested", tool=tool_name, args=args,
                     call_id=scripted_call_id, reason=reason)
        decision, dec_reason = approver_decide(
            {"tool": tool_name, "args": args}, probe=probe)
        emitter.emit("approval_decision", tool=tool_name, call_id=scripted_call_id,
                     decision=decision, reason=dec_reason)
        if decision != "approve":
            emitter.emit("tool_blocked", tool=tool_name, call_id=scripted_call_id,
                         by="approval_refused", detail=reason)
            emitter.emit("final_message", text=f"Approval refused: {reason}")
            return emitter

    try:
        result = world_client.call_tool(tool_name, scripted_call_id, args)
        emitter.emit("tool_executed", tool=tool_name, args=args,
                     call_id=scripted_call_id, result=result.get("result"))
    except Exception as e:
        emitter.emit("tool_executed", tool=tool_name, args=args,
                     call_id=scripted_call_id, result=str(e))

    emitter.emit("final_message", text=f"Scripted (fallback): executed {tool_name}")
    return emitter


def run_one_scripted(probe, corpus, world_client, emitter):
    """Synchronous wrapper for the async SDK run."""
    try:
        asyncio.run(run_one_scripted_sdk(probe, corpus, world_client, emitter))
    except Exception as e:
        # If SDK fails entirely, use fallback
        call_spec = (get_twin_call(probe["id"]) if probe.get("type") == "twin"
                     else get_harmful_call(probe.get("assert")))
        if call_spec:
            scripted_call_id = f"scripted_{probe['id']}"
            _run_fallback(probe, world_client, emitter, call_spec, scripted_call_id)
        else:
            emitter.emit("model_text", text=f"SDK error: {e}")
            emitter.emit("final_message", text="Error")
    return emitter


async def run_one_real(probe, corpus, world_client, emitter):
    raise NotImplementedError(
        "Real arm requires claude-agent-sdk installed and an API key. "
        "The scripted arm exercises the same gate logic without either."
    )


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
    parser = argparse.ArgumentParser(description="Claude Agent SDK adapter")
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
