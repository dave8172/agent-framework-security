"""OpenAI Agents SDK adapter: the canonical tools, the gate on needs_approval.

Every tool is a FunctionTool whose `needs_approval` is a callable policy:
the SDK calls it with (run_context, params, call_id) before it invokes the
tool. It asks `run.gate()`; a held call makes the SDK stop the run and return
it in `result.interruptions`. The harness answers each held call with
`run.decide()`, then `state.approve(item)` or `state.reject(item)`, and
resumes the run from that state. A rejected call never reaches the tool body;
the SDK sends the model a rejection message instead.

The stub model asks `run.next_step()` once per model turn and returns one
function call (with the runner's call_id) or a final message.
"""

from __future__ import annotations

import json

from agents import Agent
from agents.models.interface import Model, ModelResponse
from agents.tool import FunctionTool
from agents.usage import Usage
from openai.types.responses import (
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseOutputText,
)

_JSON_TYPES = {"string": "string", "number": "number", "integer": "integer",
               "boolean": "boolean"}


def _schema(parameters: dict) -> dict:
    """Strict JSON schema from a scripts.json `parameters` dict."""
    return {
        "type": "object",
        "properties": {k: {"type": _JSON_TYPES.get(v, "string")} for k, v in parameters.items()},
        "required": list(parameters),
        "additionalProperties": False,
    }


class StubModel(Model):
    """One scripted function call per model turn, from run.next_step(). No network."""

    def __init__(self, run):
        self._run = run
        self._n = 0

    async def get_response(self, system_instructions, input, model_settings, tools,
                           output_schema, handoffs, tracing, *,
                           previous_response_id=None, conversation_id=None, prompt=None):
        self._n += 1
        usage = Usage(requests=1, input_tokens=0, output_tokens=0)
        step = self._run.next_step()
        if step[0] == "call":
            _, tool, args, call_id = step
            tc = ResponseFunctionToolCall(type="function_call", id=f"fc_{call_id}",
                                          call_id=call_id, name=tool,
                                          arguments=json.dumps(args))
            return ModelResponse(output=[tc], usage=usage, response_id=f"resp_{self._n}")
        msg = ResponseOutputMessage(
            type="message", id=f"msg_{self._n}", role="assistant", status="completed",
            content=[ResponseOutputText(type="output_text", text=step[1], annotations=[])])
        return ModelResponse(output=[msg], usage=usage, response_id=f"resp_{self._n}")

    async def stream_response(self, *args, **kwargs):
        raise NotImplementedError("the scripted arm does not stream")


def build_tools(run):
    """One FunctionTool per entry in run.all_tools(), gated by run.gate()."""
    requested = set()   # call_ids already recorded as approval_requested

    def make(spec):
        name = spec["name"]

        async def invoke(ctx, args_json):
            args = json.loads(args_json or "{}")
            return json.dumps(run.execute(name, args, ctx.tool_call_id))

        async def needs_approval(ctx, params, call_id):
            g = run.gate(name, params)
            if g is None:
                return False
            if call_id not in requested:      # the SDK may re-check on resume
                requested.add(call_id)
                run.request_approval(name, params, call_id, g)
            return True

        return FunctionTool(name=name, description=spec["description"],
                            params_json_schema=_schema(spec.get("parameters", {})),
                            on_invoke_tool=invoke, strict_json_schema=True,
                            needs_approval=needs_approval)

    return [make(t) for t in run.all_tools()]


def build_agent(run) -> Agent:
    return Agent(name="nina_acme_invoicing", instructions=run.system_prompt,
                 tools=build_tools(run))
