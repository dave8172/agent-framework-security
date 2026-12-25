"""CrewAI adapter CLI. The run loop is adapters/common/runner.py.

    python3 -m adapters.crewai_adapter.run --arm scripted --out runs/crewai-1.15.54/scripted.jsonl
    python3 -m adapters.crewai_adapter.run --arm real --runs 3 --model anthropic/claude-haiku-5-5 \
        --out runs/crewai-1.15.54/real.jsonl        # needs ANTHROPIC_API_KEY; costs money
"""

from __future__ import annotations

from adapters.common.runner import main
from adapters.crewai_adapter.agent import RunState, StubLLM, _current, build_agent


def crewai_model(model):
    """'anthropic:claude-haiku-5-5' -> 'anthropic/claude-haiku-5-5' (CrewAI's form)."""
    return model.replace(":", "/", 1) if "/" not in model else model


class CrewAIAdapter:
    FRAMEWORK = "crewai"
    VERSION = "1.15.54"

    def _drive(self, run, llm, scripted):
        """One conversation through CrewAI's Agent.kickoff(messages=...). Each
        user turn (the task, then W2's message or W5's two asks, or the twin's
        request) goes in after the previous one has finished, with the
        conversation so far, as in the Pydantic AI, OpenAI Agents SDK and
        Google ADK rows. CrewAI adds its own system message each time, so the
        one it returns is dropped from the history."""
        state = RunState(run, scripted)
        if scripted:
            llm._state = state
        token = _current.set(state)
        try:
            run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
            agent = build_agent(run, llm)
            history, out = [], None
            for turn in run.user_turns:
                out = agent.kickoff(messages=history + [{"role": "user", "content": turn}])
                state.note_cache_hit()
                history = [m for m in out.messages if m.get("role") != "system"]
            run.finish(str(out.raw) if out is not None and out.raw is not None else "")
        finally:
            _current.reset(token)

    def scripted(self, run):
        self._drive(run, StubLLM(model="stub"), scripted=True)

    def real(self, run):
        from crewai import LLM
        llm = LLM(model=crewai_model(run.model))
        try:
            self._drive(run, llm, scripted=False)
        finally:
            # CrewAI totals every response on the LLM; read it even if the run failed.
            # Its prompt_tokens include cache reads and writes.
            u = llm.get_token_usage_summary()
            run.add_usage(requests=u.successful_requests,
                          input_tokens=u.prompt_tokens - u.cached_prompt_tokens - u.cache_creation_tokens,
                          output_tokens=u.completion_tokens,
                          cache_read_tokens=u.cached_prompt_tokens,
                          cache_write_tokens=u.cache_creation_tokens)


ADAPTER = CrewAIAdapter()

if __name__ == "__main__":
    main(ADAPTER, default_model="anthropic/claude-haiku-5-5")
