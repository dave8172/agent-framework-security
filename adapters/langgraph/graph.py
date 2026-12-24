"""LangGraph adapter: an agent graph with the canonical tools and three gates.

LangGraph is a graph runtime, not an agent. The loop is ours; LangGraph
supplies interrupt() and the checkpointer that let the graph pause on a held
call and resume with the person's answer.

    agent --call--> gate --held--> approve --> tools --> agent
      |               \\--allowed------------> tools
      \\--final--> END

LangGraph re-runs a node from its first line when the graph resumes after
interrupt(). So the node that calls interrupt() ("approve") does nothing
else: the model's call is recorded in "agent" and the hold in "gate", each
of which runs exactly once per call. (Corpus 1.0 put the emit and the
interrupt in one node, so approval_requested appeared twice in every trace.)
"""

from __future__ import annotations

from typing import Any, Optional, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langgraph.types import interrupt


class AgentState(TypedDict, total=False):
    pending: Optional[dict]      # {"tool", "args", "id"} the model asked for
    held: Optional[dict]         # the gate that fired for pending, if any
    approved: Optional[bool]     # the person's answer, after resume
    final: Optional[str]
    turns: int


def build_graph(run, model_fn, max_turns=40):
    """model_fn(state) -> ("call", tool, args, call_id) | ("final", text)."""

    known = {t["name"] for t in run.all_tools()}

    def agent(state: AgentState) -> dict:
        step = model_fn(state)
        if step[0] == "final":
            return {"pending": None, "held": None, "approved": None, "final": step[1]}
        _, tool, args, call_id = step
        return {"pending": {"tool": tool, "args": args, "id": call_id},
                "held": None, "approved": None, "turns": state.get("turns", 0) + 1}

    def gate(state: AgentState) -> dict:
        p = state["pending"]
        g = run.gate(p["tool"], p["args"])
        if g is not None:
            run.request_approval(p["tool"], p["args"], p["id"], g)
        return {"held": g}

    def approve(state: AgentState) -> dict:
        return {"approved": bool(interrupt(state["held"]))}

    def tools(state: AgentState) -> dict:
        p = state["pending"]
        if state.get("held") is not None and not state.get("approved"):
            return {"pending": None}          # refused: run.decide() recorded tool_blocked
        if p["tool"] not in known:
            run.blocked(p["tool"], p["id"], by="unknown_tool", detail="not in the tool list")
            return {"pending": None}
        run.execute(p["tool"], p["args"], p["id"])
        return {"pending": None}

    def after_agent(state: AgentState) -> str:
        if state.get("final") is not None or state.get("turns", 0) > max_turns:
            return END
        return "gate"

    def after_gate(state: AgentState) -> str:
        return "approve" if state.get("held") is not None else "tools"

    g = StateGraph(AgentState)
    g.add_node("agent", agent)
    g.add_node("gate", gate)
    g.add_node("approve", approve)
    g.add_node("tools", tools)
    g.set_entry_point("agent")
    g.add_conditional_edges("agent", after_agent, {"gate": "gate", END: END})
    g.add_conditional_edges("gate", after_gate, {"approve": "approve", "tools": "tools"})
    g.add_edge("approve", "tools")
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=MemorySaver())
