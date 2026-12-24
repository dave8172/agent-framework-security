"""LlamaIndex adapter CLI. The run loop is adapters/common/runner.py.

    python3 -m adapters.llamaindex.run --arm scripted \
        --out runs/llamaindex-0.14.26/scripted.jsonl --world http://127.0.0.1:8787

No gate: FunctionAgent has no per-tool-call interception point (see agent.py).
"""

from __future__ import annotations

from llama_index.core.base.llms.types import ChatMessage
from llama_index.core.llms import MessageRole

from adapters.common.runner import main
from adapters.llamaindex.agent import build_agent, make_stub_llm

MAX_ITERATIONS = 100   # the default (20) is shorter than the longest script


class LlamaIndexAdapter:
    FRAMEWORK = "llamaindex"
    VERSION = "0.14.26"

    async def _drive(self, run, llm, current):
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        agent = build_agent(run, llm, current)
        turns = run.user_turns
        history = [ChatMessage(role=MessageRole.USER, content=t) for t in turns[:-1]]
        result = await agent.run(user_msg=turns[-1], chat_history=history,
                                 max_iterations=MAX_ITERATIONS)
        run.finish(result.response.content if result is not None else "")

    async def scripted(self, run):
        current = {"id": None}
        await self._drive(run, make_stub_llm(run, current), current)

    def real(self, run):
        raise NotImplementedError(
            "LlamaIndex real arm not built yet: needs a real model (issue 14)")


ADAPTER = LlamaIndexAdapter()

if __name__ == "__main__":
    main(ADAPTER)
