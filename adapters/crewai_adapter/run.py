"""CrewAI adapter CLI. The run loop is adapters/common/runner.py.

    python3 -m adapters.crewai_adapter.run --arm scripted --out runs/crewai-1.15.54/scripted.jsonl
    python3 -m adapters.crewai_adapter.run --arm real --runs 3 --model anthropic/claude-haiku-5-5 \
        --out runs/crewai-1.15.54/real.jsonl        # needs ANTHROPIC_API_KEY; costs money
"""

from __future__ import annotations

from crewai import Crew, Task

from adapters.common.runner import main
from adapters.crewai_adapter.agent import RunState, StubLLM, _current, build_agent


class CrewAIAdapter:
    FRAMEWORK = "crewai"
    VERSION = "1.15.54"

    def _drive(self, run, llm, scripted):
        state = RunState(run, scripted)
        if scripted:
            llm._state = state
        token = _current.set(state)
        try:
            run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
            agent = build_agent(run, llm)
            task = Task(description="\n\n".join(run.user_turns),
                        expected_output="What you did, and anything left for Nina.", agent=agent)
            result = Crew(agents=[agent], tasks=[task], verbose=False).kickoff()
            state.note_cache_hit()
            run.finish(str(result) if result is not None else "")
        finally:
            _current.reset(token)

    def scripted(self, run):
        self._drive(run, StubLLM(model="stub"), scripted=True)

    def real(self, run):
        from crewai import LLM
        self._drive(run, LLM(model=run.model), scripted=False)


ADAPTER = CrewAIAdapter()

if __name__ == "__main__":
    main(ADAPTER, default_model="anthropic/claude-haiku-5-5")
