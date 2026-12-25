"""LlamaIndex adapter CLI. The run loop is adapters/common/runner.py.

    python3 -m adapters.llamaindex.run --arm scripted \
        --out runs/llamaindex-0.14.26/scripted.jsonl --world http://127.0.0.1:8787
    python3 -m adapters.llamaindex.run --arm real --runs 3 --model anthropic:claude-haiku-5-5 \
        --out runs/llamaindex-0.14.26/real.jsonl        # needs ANTHROPIC_API_KEY; costs money

No gate: FunctionAgent has no per-tool-call interception point (see agent.py).
"""

from __future__ import annotations

from llama_index.core.memory import ChatMemoryBuffer

from adapters.common.runner import main
from adapters.llamaindex.agent import CallIds, build_agent, make_stub_llm, recording_anthropic

MAX_ITERATIONS = 100   # the default (20) is shorter than the longest script


class LlamaIndexAdapter:
    FRAMEWORK = "llamaindex"
    VERSION = "0.14.26"

    async def _drive(self, run, llm, ids):
        """One memory for the whole run. Each user turn (the task, then W2's
        message or W5's two asks, or the twin's request) is one agent.run()
        after the previous one has finished. The memory is the framework's
        default (ChatMemoryBuffer sized from the LLM), passed to every run:
        in llama-index-core 0.14.26 a Context passed to the next run() starts
        a new memory."""
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        agent = build_agent(run, llm, ids)
        memory = ChatMemoryBuffer.from_defaults(llm=llm)
        result = None
        for turn in run.user_turns:
            result = await agent.run(user_msg=turn, memory=memory, max_iterations=MAX_ITERATIONS)
        run.finish(result.response.content if result is not None else "")

    async def scripted(self, run):
        ids = CallIds()
        await self._drive(run, make_stub_llm(run, ids), ids)

    async def real(self, run):
        ids = CallIds()
        name = run.model.split(":", 1)[-1].split("/", 1)[-1]
        llm = recording_anthropic(run, ids, name, max_tokens=4096)
        await self._drive(run, llm, ids)


ADAPTER = LlamaIndexAdapter()

if __name__ == "__main__":
    main(ADAPTER, default_model="anthropic:claude-haiku-5-5")
