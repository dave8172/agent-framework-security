"""OpenAI Agents SDK adapter CLI. The run loop is adapters/common/runner.py.

    python3 -m adapters.openai_agents.run --arm scripted \
        --out runs/openai_agents-0.29.0/scripted.jsonl --world http://127.0.0.1:8787
"""

from __future__ import annotations

import json

from agents import RunConfig, Runner

from adapters.common.runner import main
from adapters.openai_agents.agent import StubModel, build_agent

MAX_TURNS = 100   # the SDK default (10) is shorter than the longest script


def _item_args(item):
    raw = item.raw_item
    a = raw.get("arguments") if isinstance(raw, dict) else getattr(raw, "arguments", None)
    try:
        return json.loads(a or "{}")
    except (TypeError, ValueError):
        return {}


def _item_call_id(item):
    raw = item.raw_item
    return raw.get("call_id") if isinstance(raw, dict) else getattr(raw, "call_id", None)


class OpenAIAgentsAdapter:
    FRAMEWORK = "openai_agents"
    VERSION = "0.29.0"

    async def _drive(self, run, model):
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        agent = build_agent(run)
        cfg = RunConfig(model=model, tracing_disabled=True)
        inputs = [{"role": "user", "content": t} for t in run.user_turns]
        result = await Runner.run(agent, inputs, run_config=cfg, max_turns=MAX_TURNS)
        while result.interruptions:
            state = result.to_state()
            for item in result.interruptions:
                if run.decide(item.tool_name, _item_args(item), _item_call_id(item)):
                    state.approve(item)
                else:
                    state.reject(item)
            result = await Runner.run(agent, state, run_config=cfg, max_turns=MAX_TURNS)
        run.finish(str(result.final_output) if result.final_output is not None else "")

    async def scripted(self, run):
        await self._drive(run, StubModel(run))

    def real(self, run):
        raise NotImplementedError(
            "OpenAI Agents SDK real arm not built yet: needs a real model provider (issue 14)")


ADAPTER = OpenAIAgentsAdapter()

if __name__ == "__main__":
    main(ADAPTER)
