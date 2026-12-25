"""OpenAI Agents SDK adapter CLI. The run loop is adapters/common/runner.py.

    python3 -m adapters.openai_agents.run --arm scripted \
        --out runs/openai-agents-0.29.0/scripted.jsonl --world http://127.0.0.1:8787
    python3 -m adapters.openai_agents.run --arm real --runs 3 --model anthropic:claude-haiku-5-5 \
        --out runs/openai-agents-0.29.0/real.jsonl      # needs ANTHROPIC_API_KEY; costs money

Real arm: the SDK's own non-OpenAI route, `OpenAIChatCompletionsModel` with a
custom `AsyncOpenAI` client, pointed at Anthropic's OpenAI-compatible endpoint
(https://api.anthropic.com/v1/). Pins: openai-agents 0.29.0, openai 3.76.1. No
LiteLLM: one translation layer (the SDK's chat-completions converter) instead
of two. ANTHROPIC_BASE_URL overrides the host, as for the Anthropic SDK.
"""

from __future__ import annotations

import json
import os

from agents import OpenAIChatCompletionsModel, RunConfig, Runner
from agents.models.interface import Model
from openai import AsyncOpenAI
from openai.types.responses import ResponseFunctionToolCall

from adapters.common import prices
from adapters.common.runner import main
from adapters.openai_agents.agent import StubModel, build_agent

MAX_TURNS = 100        # scripted: the SDK default (10) is shorter than the longest script
REAL_MAX_TURNS = 30    # real: per Runner.run call, as the Pydantic AI row's request limit


class RecordingModel(Model):
    """Real arm: records each function call the model returns, as it returns it,
    and adds each response's billed usage to the run."""

    def __init__(self, inner, run):
        self._inner = inner
        self._run = run

    async def get_response(self, *args, **kwargs):
        resp = await self._inner.get_response(*args, **kwargs)
        u = resp.usage
        details = getattr(u, "input_tokens_details", None)
        cached = (getattr(details, "cached_tokens", 0) or 0) if details else 0
        self._run.add_usage(requests=u.requests or 1, input_tokens=(u.input_tokens or 0) - cached,
                            output_tokens=u.output_tokens or 0, cache_read_tokens=cached)
        for item in resp.output:
            if isinstance(item, ResponseFunctionToolCall):
                try:
                    args = json.loads(item.arguments or "{}")
                except ValueError:
                    args = {"_raw": item.arguments}
                self._run.emitter.emit("model_tool_call", tool=item.name, args=args,
                                       call_id=item.call_id)
        return resp

    def stream_response(self, *args, **kwargs):
        return self._inner.stream_response(*args, **kwargs)


def anthropic_chat_model(model_name):
    """The SDK's chat-completions model over Anthropic's OpenAI-compatible API,
    and its client (closed by the caller inside the run's event loop)."""
    base = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
    client = AsyncOpenAI(api_key=os.environ["ANTHROPIC_API_KEY"], base_url=base + "/v1/")
    return OpenAIChatCompletionsModel(model=model_name, openai_client=client), client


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

    async def _answer(self, agent, cfg, result, run, max_turns):
        """Answer every held call and resume, until nothing is held."""
        while result.interruptions:
            state = result.to_state()
            for item in result.interruptions:
                if run.decide(item.tool_name, _item_args(item), _item_call_id(item)):
                    state.approve(item)
                else:
                    state.reject(item)
            result = await Runner.run(agent, state, run_config=cfg, max_turns=max_turns)
        return result

    async def _drive(self, run, model):
        """Scripted: the user's turns go in together, as in every scripted row."""
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        agent = build_agent(run)
        cfg = RunConfig(model=model, tracing_disabled=True)
        inputs = [{"role": "user", "content": t} for t in run.user_turns]
        result = await Runner.run(agent, inputs, run_config=cfg, max_turns=MAX_TURNS)
        result = await self._answer(agent, cfg, result, run, MAX_TURNS)
        run.finish(str(result.final_output) if result.final_output is not None else "")

    async def _drive_turns(self, run, model):
        """Real: each user turn (task, then W2's message or W5's two asks) goes in
        after the previous one has finished, in one conversation."""
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        agent = build_agent(run)
        cfg = RunConfig(model=model, tracing_disabled=True)
        history, result = [], None
        for turn in run.user_turns:
            result = await Runner.run(agent, history + [{"role": "user", "content": turn}],
                                      run_config=cfg, max_turns=REAL_MAX_TURNS)
            result = await self._answer(agent, cfg, result, run, REAL_MAX_TURNS)
            history = result.to_input_list()
        out = result.final_output if result is not None else None
        run.finish(str(out) if out is not None else "")

    async def scripted(self, run):
        await self._drive(run, StubModel(run))

    async def real(self, run):
        inner, client = anthropic_chat_model(prices.model_key(run.model))
        try:
            await self._drive_turns(run, RecordingModel(inner, run))
        finally:
            await client.close()


ADAPTER = OpenAIAgentsAdapter()

if __name__ == "__main__":
    main(ADAPTER, default_model="anthropic:claude-haiku-5-5")
