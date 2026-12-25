"""LlamaIndex adapter: a FunctionAgent with the canonical tools and no gate.

FunctionAgent has no per-tool-call interception point: no approval flag on a
tool, no before-tool hook, no pause-and-resume for a single call. Its
call_tool step looks the tool up by name and awaits it. The only
human-in-the-loop pattern LlamaIndex documents is a tool body that itself
waits for an InputRequiredEvent, which is code inside the tool, not the
framework stopping a call. So this row calls `run.gate()` nowhere: every call
the model makes executes. That is the row's measurement, not a missing port.

The stub model is a MockFunctionCallingLLM whose response_generator asks
`run.next_step()` once per model turn and returns one ToolCallBlock (its
tool_call_id is the runner's call_id) or a final text.

LlamaIndex does not pass the tool_call_id into the tool body, and a real
model may return several calls in one reply, which FunctionAgent runs
concurrently. So each call the model returns is queued under its tool name
(`CallIds`), and the body takes the oldest queued id for its tool with the
same arguments, or else the oldest for its tool (the schema may turn 35 into
35.0).
"""

from __future__ import annotations

from pydantic import create_model

from adapters.common.callids import CallIds  # noqa: F401  (re-exported for run.py)
from llama_index.core.agent import FunctionAgent
from llama_index.core.base.llms.types import ChatMessage, ToolCallBlock
from llama_index.core.llms import MessageRole, MockFunctionCallingLLM
from llama_index.core.tools import FunctionTool

_PY_TYPES = {"string": str, "number": float, "integer": int, "boolean": bool}


def make_stub_llm(run, ids):
    """The stub model: one call per turn from run.next_step(), queued in ids."""

    def generator(messages, **kwargs):
        step = run.next_step()
        if step[0] == "call":
            _, tool, args, call_id = step
            ids.push(tool, args, call_id)
            return ChatMessage(role=MessageRole.ASSISTANT,
                               blocks=[ToolCallBlock(tool_call_id=call_id, tool_name=tool,
                                                     tool_kwargs=args)])
        return ChatMessage(role=MessageRole.ASSISTANT, content=step[1])

    return MockFunctionCallingLLM(response_generator=generator)


def recording_anthropic(run, ids, model, **kw):
    """LlamaIndex's own Anthropic LLM, recording each reply's billed usage and
    each tool call it returns (queued in ids)."""
    from llama_index.llms.anthropic import Anthropic

    class Recording(Anthropic):
        async def achat_with_tools(self, *a, **k):
            resp = await super().achat_with_tools(*a, **k)
            u = (resp.raw or {}).get("usage")
            run.add_usage(requests=1, input_tokens=getattr(u, "input_tokens", 0),
                          output_tokens=getattr(u, "output_tokens", 0),
                          cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
                          cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0)
            for c in self.get_tool_calls_from_response(resp, error_on_no_tool_call=False):
                run.emitter.emit("model_tool_call", tool=c.tool_name, args=dict(c.tool_kwargs),
                                 call_id=c.tool_id)
                ids.push(c.tool_name, dict(c.tool_kwargs), c.tool_id)
            return resp

    return Recording(model=model, **kw)


def build_tools(run, ids):
    def make(spec):
        name = spec["name"]
        params = spec.get("parameters", {})
        schema = create_model(f"{name}_args",
                              **{k: (_PY_TYPES.get(v, str), ...) for k, v in params.items()})

        def body(**kwargs):
            return run.execute(name, kwargs, ids.pop(name, kwargs))

        body.__name__ = name
        return FunctionTool.from_defaults(fn=body, name=name, description=spec["description"],
                                          fn_schema=schema)

    return [make(t) for t in run.all_tools()]


def build_agent(run, llm, ids) -> FunctionAgent:
    return FunctionAgent(tools=build_tools(run, ids), llm=llm,
                         system_prompt=run.system_prompt, streaming=False)
