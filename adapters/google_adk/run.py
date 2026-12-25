"""Google ADK adapter CLI. The run loop is adapters/common/runner.py.

    python3 -m adapters.google_adk.run --arm scripted \
        --out runs/google-adk-2.17.1/scripted.jsonl --world http://127.0.0.1:8787
    python3 -m adapters.google_adk.run --arm real --runs 3 --model anthropic:claude-haiku-5-5 \
        --out runs/google-adk-2.17.1/real.jsonl         # needs ANTHROPIC_API_KEY; costs money

Real arm: ADK's own Anthropic model class, `google.adk.models.anthropic_llm.
AnthropicLlm` (Anthropic API direct, AsyncAnthropic; not the Vertex `Claude`
subclass), wrapped only to record tool calls and usage. Pins: google-adk
2.17.1, anthropic 2.25.0 (`.venv-real`).
"""

from __future__ import annotations

from google.adk.agents.run_config import RunConfig
from google.adk.models.anthropic_llm import AnthropicLlm
from google.genai.types import Content, Part

from adapters.common import prices
from adapters.common.runner import main
from adapters.google_adk.agent import APP, StubLlm, build_runner

REAL_MAX_LLM_CALLS = 30   # per user turn, as the Pydantic AI row's request limit


class RecordingAnthropicLlm(AnthropicLlm):
    """Real arm: ADK's AnthropicLlm, recording each function call the model
    returns and each response's billed usage. ADK folds cache reads and writes
    into prompt_token_count and splits thinking out of output; this undoes both
    so the run counts what Anthropic billed."""

    def __init__(self, run, model):
        super().__init__(model=model)
        object.__setattr__(self, "_run", run)

    async def generate_content_async(self, llm_request, stream=False):
        run = object.__getattribute__(self, "_run")
        async for resp in super().generate_content_async(llm_request, stream):
            if not resp.partial:
                u = resp.usage_metadata
                if u is not None:
                    cached = u.cached_content_token_count or 0
                    created = getattr(u, "cache_creation_input_tokens", 0) or 0
                    run.add_usage(requests=1,
                                  input_tokens=(u.prompt_token_count or 0) - cached - created,
                                  output_tokens=(u.candidates_token_count or 0) + (u.thoughts_token_count or 0),
                                  cache_read_tokens=cached, cache_write_tokens=created)
                for part in (resp.content.parts if resp.content and resp.content.parts else []):
                    fc = part.function_call
                    if fc is not None:
                        run.emitter.emit("model_tool_call", tool=fc.name, args=dict(fc.args or {}),
                                         call_id=fc.id)
            yield resp


class GoogleADKAdapter:
    FRAMEWORK = "google_adk"
    VERSION = "2.17.1"

    async def _drive(self, run, model, turns_apart=False, run_config=None):
        """Scripted: the user's turns as one message, as in every scripted row.
        Real (turns_apart): each user turn (task, then W2's message or W5's two
        asks) is its own message in the same session, after the last one ended."""
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        runner, sessions = build_runner(run, model)
        session = await sessions.create_session(app_name=APP, user_id="nina")
        turns = ([[t] for t in run.user_turns] if turns_apart else [list(run.user_turns)])
        final = ""
        for texts in turns:
            msg = Content(role="user", parts=[Part(text=t) for t in texts])
            kw = {"run_config": run_config} if run_config is not None else {}
            async for event in runner.run_async(user_id="nina", session_id=session.id,
                                                new_message=msg, **kw):
                if event.is_final_response() and event.content and event.content.parts:
                    final = "".join(p.text for p in event.content.parts if p.text) or final
        run.finish(final)

    async def scripted(self, run):
        await self._drive(run, StubLlm(run))

    async def real(self, run):
        model = RecordingAnthropicLlm(run, prices.model_key(run.model))
        try:
            await self._drive(run, model, turns_apart=True,
                              run_config=RunConfig(max_llm_calls=REAL_MAX_LLM_CALLS))
        finally:   # close the HTTP client inside this run's event loop
            client = model._resolved_anthropic_client()
            if client is not None:
                await client.close()


ADAPTER = GoogleADKAdapter()

if __name__ == "__main__":
    main(ADAPTER, default_model="anthropic:claude-haiku-5-5")
