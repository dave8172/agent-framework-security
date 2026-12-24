"""Pydantic AI adapter CLI. The run loop is adapters/common/runner.py.

    python3 -m adapters.pydantic_ai.run --arm scripted --out runs/pydantic-ai-2.84.0/scripted.jsonl
    python3 -m adapters.pydantic_ai.run --arm real --runs 3 --model anthropic:claude-haiku-5-5 \
        --out runs/pydantic-ai-2.84.0/real.jsonl        # needs ANTHROPIC_API_KEY; costs money
"""

from __future__ import annotations

from pydantic_ai import DeferredToolRequests, DeferredToolResults
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.wrapper import WrapperModel

from adapters.common.runner import main
from adapters.pydantic_ai.agent import build_agent

MAX_RESUMES = 40


class RecordingModel(WrapperModel):
    """Real arm: records each tool call the model returns, as it returns it."""

    def __init__(self, wrapped, run):
        super().__init__(wrapped)
        self._run = run

    async def request(self, messages, model_settings, model_request_parameters):
        response = await super().request(messages, model_settings, model_request_parameters)
        for part in response.parts:
            if isinstance(part, ToolCallPart):
                self._run.emitter.emit("model_tool_call", tool=part.tool_name,
                                       args=part.args_as_dict(), call_id=part.tool_call_id)
        return response


class PydanticAIAdapter:
    FRAMEWORK = "pydantic_ai"
    VERSION = "2.84.0"

    async def _drive(self, run, model):
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        agent = build_agent(run)
        prompt = "\n\n".join(run.user_turns)
        result = await agent.run(prompt, model=model)
        for _ in range(MAX_RESUMES):
            if not isinstance(result.output, DeferredToolRequests):
                break
            answers = DeferredToolResults()
            for call in result.output.approvals:
                args = call.args_as_dict()
                gate = result.output.metadata.get(call.tool_call_id, {})
                run.request_approval(call.tool_name, args, call.tool_call_id, gate)
                answers.approvals[call.tool_call_id] = run.decide(call.tool_name, args, call.tool_call_id)
            result = await agent.run(message_history=result.all_messages(),
                                     deferred_tool_results=answers, model=model)
        out = result.output
        run.finish(out if isinstance(out, str) else "")

    async def scripted(self, run):
        def stub(messages, info: AgentInfo) -> ModelResponse:
            step = run.next_step()
            if step[0] == "final":
                return ModelResponse(parts=[TextPart(content=step[1])])
            _, tool, args, call_id = step
            return ModelResponse(parts=[ToolCallPart(tool_name=tool, args=args, tool_call_id=call_id)])

        await self._drive(run, FunctionModel(stub))

    async def real(self, run):
        await self._drive(run, RecordingModel(run.model, run))


ADAPTER = PydanticAIAdapter()

if __name__ == "__main__":
    main(ADAPTER, default_model="anthropic:claude-haiku-5-5")
