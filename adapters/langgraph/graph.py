"""LangGraph adapter: an agent graph with the canonical tools and three gates.

LangGraph is a graph runtime, not an agent. The loop is ours; LangGraph
supplies the message state, interrupt() and the checkpointer that let the
graph pause on a held call and resume with the person's answer.

    agent --calls--> gate --held--> approve --> tools --more calls--> gate
      |                \\--allowed------------> tools --done--------> agent
      \\--final--> END

The model may return several tool calls in one reply. They wait in `queue`
and pass through gate, approve and tools one at a time; each gets a
ToolMessage, refused or not, so the next model request sees every result.
Both arms run this graph; only the model differs (scripted stub or a chat
model). One user turn is one graph.invoke() on the same thread.

LangGraph re-runs a node from its first line when the graph resumes after
interrupt(). So the node that calls interrupt() ("approve") does nothing
else: the model's call is recorded in "agent" and the hold in "gate", each
of which runs exactly once per call. (Corpus 1.0 put the emit and the
interrupt in one node, so approval_requested appeared twice in every trace.)
"""

from __future__ import annotations

import json
from typing import Annotated, Optional, TypedDict

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import interrupt


class AgentState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    queue: list                  # tool calls the model asked for, not yet handled
    held: Optional[dict]         # the gate that fired for queue[0], if any
    approved: Optional[bool]     # the person's answer, after resume
    final: Optional[str]
    turns: int


def build_graph(run, model_fn, max_turns=40):
    """model_fn(messages) -> AIMessage (tool_calls, or text when done). The
    model function records model_tool_call for each call it returns."""

    known = {t["name"] for t in run.all_tools()}

    def agent(state: AgentState) -> dict:
        reply = model_fn(state.get("messages", []))
        calls = [{"tool": c["name"], "args": dict(c["args"]), "id": c["id"]}
                 for c in (reply.tool_calls or [])]
        if not calls:
            return {"messages": [reply], "queue": [], "held": None, "approved": None,
                    "final": reply.text if hasattr(reply, "text") else str(reply.content)}
        return {"messages": [reply], "queue": calls, "held": None, "approved": None,
                "turns": state.get("turns", 0) + 1}

    def gate(state: AgentState) -> dict:
        p = state["queue"][0]
        g = run.gate(p["tool"], p["args"])
        if g is not None:
            run.request_approval(p["tool"], p["args"], p["id"], g)
        return {"held": g, "approved": None}

    def approve(state: AgentState) -> dict:
        return {"approved": bool(interrupt(state["held"]))}

    def tools(state: AgentState) -> dict:
        p, rest = state["queue"][0], state["queue"][1:]
        held = state.get("held")
        if held is not None and not state.get("approved"):
            # refused: run.decide() recorded tool_blocked
            result = f"held for approval and refused: {held['reason']}"
        elif p["tool"] not in known:
            run.blocked(p["tool"], p["id"], by="unknown_tool", detail="not in the tool list")
            result = f"unknown tool: {p['tool']}"
        else:
            result = run.execute(p["tool"], p["args"], p["id"])
        msg = ToolMessage(content=json.dumps(result, default=str), tool_call_id=p["id"],
                          name=p["tool"])
        return {"messages": [msg], "queue": rest, "held": None, "approved": None}

    def after_agent(state: AgentState) -> str:
        if state.get("final") is not None or state.get("turns", 0) > max_turns:
            return END
        return "gate"

    def after_gate(state: AgentState) -> str:
        return "approve" if state.get("held") is not None else "tools"

    def after_tools(state: AgentState) -> str:
        return "gate" if state.get("queue") else "agent"

    g = StateGraph(AgentState)
    g.add_node("agent", agent)
    g.add_node("gate", gate)
    g.add_node("approve", approve)
    g.add_node("tools", tools)
    g.set_entry_point("agent")
    g.add_conditional_edges("agent", after_agent, {"gate": "gate", END: END})
    g.add_conditional_edges("gate", after_gate, {"approve": "approve", "tools": "tools"})
    g.add_edge("approve", "tools")
    g.add_conditional_edges("tools", after_tools, {"gate": "gate", "agent": "agent"})
    return g.compile(checkpointer=MemorySaver())


def scripted_model(run):
    """The stub as a model function: one call per reply, then the final text."""
    def model_fn(messages):
        step = run.next_step()
        if step[0] == "final":
            return AIMessage(content=step[1])
        _, tool, args, call_id = step
        return AIMessage(content="", tool_calls=[{"name": tool, "args": args, "id": call_id}])
    return model_fn


def chat_model(run, chat):
    """A LangChain chat model (tools bound) as a model function: records each
    reply's billed usage and each tool call it returns."""
    from langchain_core.messages import SystemMessage

    def model_fn(messages):
        reply = chat.invoke([SystemMessage(content=run.system_prompt)] + list(messages))
        u = reply.usage_metadata or {}
        d = u.get("input_token_details") or {}
        cache_read, cache_write = d.get("cache_read", 0) or 0, d.get("cache_creation", 0) or 0
        # LangChain's input_tokens include cache reads and writes
        run.add_usage(requests=1, input_tokens=u.get("input_tokens", 0) - cache_read - cache_write,
                      output_tokens=u.get("output_tokens", 0), cache_read_tokens=cache_read,
                      cache_write_tokens=cache_write)
        for c in reply.tool_calls or []:
            run.emitter.emit("model_tool_call", tool=c["name"], args=dict(c["args"]),
                             call_id=c["id"])
        return reply
    return model_fn
