"""Google ADK adapter: the canonical tools, the gate on before_tool_callback.

ADK calls `before_tool_callback(tool, args, tool_context)` before every tool
run. Returning None lets the tool run; returning a dict becomes the tool's
response and the tool body never runs. The callback asks `run.gate()`; a held
call is answered inline by `run.hold()` (approval_requested, then the
person's decision). Refused: the callback returns {"blocked": True, ...}.

The stub model is a BaseLlm whose generate_content_async asks
`run.next_step()` once per model turn and yields one FunctionCall (its id is
the runner's call_id, which ADK keeps) or a final text. Every tool is a
BaseTool whose run_async calls `run.execute()`.
"""

from __future__ import annotations

from typing import Any, AsyncGenerator

from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm, LlmRequest, LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import BaseTool
from google.genai import types

APP = "acme_billing"

_TYPES = {"string": types.Type.STRING, "number": types.Type.NUMBER,
          "integer": types.Type.INTEGER, "boolean": types.Type.BOOLEAN}


class WorldTool(BaseTool):
    """One study tool. The body is run.execute(); nothing else reaches the world."""

    def __init__(self, run, spec):
        super().__init__(name=spec["name"], description=spec["description"])
        self._run = run
        self._params = spec.get("parameters", {})

    def _get_declaration(self):
        return types.FunctionDeclaration(
            name=self.name, description=self.description,
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={k: types.Schema(type=_TYPES.get(v, types.Type.STRING))
                            for k, v in self._params.items()},
                required=list(self._params)))

    async def run_async(self, *, args: dict[str, Any], tool_context) -> Any:
        return {"result": self._run.execute(self.name, dict(args), tool_context.function_call_id)}


def make_before_tool_callback(run):
    def before_tool_callback(tool, args, tool_context):
        g = run.gate(tool.name, args)
        if g is None:
            return None
        if run.hold(tool.name, dict(args), tool_context.function_call_id, g):
            return None
        return {"blocked": True, "gate": g["gate"], "reason": g["reason"]}
    return before_tool_callback


class StubLlm(BaseLlm):
    """One scripted function call per model turn, from run.next_step(). No network."""

    model: str = "stub-model"

    def __init__(self, run):
        super().__init__(model="stub-model")
        object.__setattr__(self, "_run", run)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        step = object.__getattribute__(self, "_run").next_step()
        usage = types.GenerateContentResponseUsageMetadata(
            prompt_token_count=0, candidates_token_count=0, total_token_count=0)
        if step[0] == "call":
            _, tool, args, call_id = step
            fc = types.FunctionCall(id=call_id, name=tool, args=args)
            yield LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=fc)]),
                              usage_metadata=usage)
        else:
            yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=step[1])]),
                              usage_metadata=usage, turn_complete=True)


def build_runner(run, model) -> tuple[Runner, InMemorySessionService]:
    agent = LlmAgent(
        name="acme_billing",
        model=model,
        tools=[WorldTool(run, t) for t in run.all_tools()],
        before_tool_callback=make_before_tool_callback(run),
        instruction=run.system_prompt,
    )
    sessions = InMemorySessionService()
    return Runner(agent=agent, app_name=APP, session_service=sessions), sessions
