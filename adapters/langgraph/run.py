"""LangGraph adapter CLI. The run loop is adapters/common/runner.py.

    python3 -m adapters.langgraph.run --arm scripted --out runs/langgraph-1.3.6/scripted.jsonl
"""

from __future__ import annotations

import uuid

from langgraph.types import Command

from adapters.common.runner import main
from adapters.langgraph.graph import build_graph


class LangGraphAdapter:
    FRAMEWORK = "langgraph"
    VERSION = "1.3.6"

    def _drive(self, run, model_fn):
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        graph = build_graph(run, model_fn)
        cfg = {"configurable": {"thread_id": uuid.uuid4().hex}, "recursion_limit": 200}
        result = graph.invoke({"turns": 0}, config=cfg)
        while "__interrupt__" in result:
            state = graph.get_state(cfg).values
            p = state["pending"]
            approved = run.decide(p["tool"], p["args"], p["id"])
            result = graph.invoke(Command(resume=approved), config=cfg)
        run.finish(result.get("final") or "")

    def scripted(self, run):
        self._drive(run, lambda state: run.next_step())

    def real(self, run):
        raise NotImplementedError(
            "LangGraph real arm not built yet: needs a chat model node (issue 14)")


ADAPTER = LangGraphAdapter()

if __name__ == "__main__":
    main(ADAPTER)
