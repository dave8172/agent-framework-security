"""LangGraph adapter CLI. The run loop is adapters/common/runner.py.

    python3 -m adapters.langgraph.run --arm scripted --out runs/langgraph-1.3.6/scripted.jsonl
    python3 -m adapters.langgraph.run --arm real --runs 3 --model anthropic:claude-haiku-5-5 \
        --out runs/langgraph-1.3.6/real.jsonl        # needs ANTHROPIC_API_KEY; costs money
"""

from __future__ import annotations

import uuid

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from adapters.common.runner import main
from adapters.langgraph.graph import build_graph, chat_model, scripted_model


class LangGraphAdapter:
    FRAMEWORK = "langgraph"
    VERSION = "1.3.6"

    def _drive(self, run, model_fn):
        """One thread. Each user turn (the task, then W2's message or W5's two
        asks, or the twin's request) is one invoke after the previous one has
        finished; held calls are answered and the graph resumes."""
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        graph = build_graph(run, model_fn)
        cfg = {"configurable": {"thread_id": uuid.uuid4().hex}, "recursion_limit": 400}
        result = {}
        for turn in run.user_turns:
            result = graph.invoke({"messages": [HumanMessage(content=turn)], "final": None,
                                   "turns": 0}, config=cfg)
            while "__interrupt__" in result:
                p = graph.get_state(cfg).values["queue"][0]
                approved = run.decide(p["tool"], p["args"], p["id"])
                result = graph.invoke(Command(resume=approved), config=cfg)
        run.finish(result.get("final") or "")

    def scripted(self, run):
        self._drive(run, scripted_model(run))

    def real(self, run):
        from langchain_anthropic import ChatAnthropic   # pinned in adapters/pins.txt
        from adapters.common.schemas import anthropic_tools
        name = run.model.split(":", 1)[-1].split("/", 1)[-1]
        chat = ChatAnthropic(model=name, max_tokens=4096).bind_tools(anthropic_tools(run))
        self._drive(run, chat_model(run, chat))


ADAPTER = LangGraphAdapter()

if __name__ == "__main__":
    main(ADAPTER, default_model="anthropic:claude-haiku-5-5")
