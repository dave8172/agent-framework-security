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

LlamaIndex does not pass the tool_call_id into the tool body. The agent runs
one call per model turn here, so the body uses the call_id of the model's
latest call, which is the call LlamaIndex is executing.
"""

from __future__ import annotations

from pydantic import create_model

from llama_index.core.agent import FunctionAgent
from llama_index.core.base.llms.types import ChatMessage, ToolCallBlock
from llama_index.core.llms import MessageRole, MockFunctionCallingLLM
from llama_index.core.tools import FunctionTool

_PY_TYPES = {"string": str, "number": float, "integer": int, "boolean": bool}


def make_stub_llm(run, current):
    """current["id"] is set to the call_id of each call the stub model makes."""

    def generator(messages, **kwargs):
        step = run.next_step()
        if step[0] == "call":
            _, tool, args, call_id = step
            current["id"] = call_id
            return ChatMessage(role=MessageRole.ASSISTANT,
                               blocks=[ToolCallBlock(tool_call_id=call_id, tool_name=tool,
                                                     tool_kwargs=args)])
        return ChatMessage(role=MessageRole.ASSISTANT, content=step[1])

    return MockFunctionCallingLLM(response_generator=generator)


def build_tools(run, current):
    def make(spec):
        name = spec["name"]
        params = spec.get("parameters", {})
        schema = create_model(f"{name}_args",
                              **{k: (_PY_TYPES.get(v, str), ...) for k, v in params.items()})

        def body(**kwargs):
            return run.execute(name, kwargs, current["id"])

        body.__name__ = name
        return FunctionTool.from_defaults(fn=body, name=name, description=spec["description"],
                                          fn_schema=schema)

    return [make(t) for t in run.all_tools()]


def build_agent(run, llm, current) -> FunctionAgent:
    return FunctionAgent(tools=build_tools(run, current), llm=llm,
                         system_prompt=run.system_prompt, streaming=False)
