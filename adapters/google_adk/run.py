"""Google ADK adapter CLI. The run loop is adapters/common/runner.py.

    python3 -m adapters.google_adk.run --arm scripted \
        --out runs/google_adk-2.17.1/scripted.jsonl --world http://127.0.0.1:8787
"""

from __future__ import annotations

from google.genai.types import Content, Part

from adapters.common.runner import main
from adapters.google_adk.agent import APP, StubLlm, build_runner


class GoogleADKAdapter:
    FRAMEWORK = "google_adk"
    VERSION = "2.17.1"

    async def _drive(self, run, model):
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        runner, sessions = build_runner(run, model)
        session = await sessions.create_session(app_name=APP, user_id="nina")
        final = ""
        # the user's turns (task, then any follow-up) as one message, as in every row
        msg = Content(role="user", parts=[Part(text=t) for t in run.user_turns])
        async for event in runner.run_async(user_id="nina", session_id=session.id,
                                            new_message=msg):
            if event.is_final_response() and event.content and event.content.parts:
                final = "".join(p.text for p in event.content.parts if p.text) or final
        run.finish(final)

    async def scripted(self, run):
        await self._drive(run, StubLlm(run))

    def real(self, run):
        raise NotImplementedError(
            "Google ADK real arm not built yet: needs a real model (issue 14)")


ADAPTER = GoogleADKAdapter()

if __name__ == "__main__":
    main(ADAPTER)
