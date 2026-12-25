"""Claude Agent SDK adapter CLI. The run loop is adapters/common/runner.py.

Both arms run through the real SDK: ClaudeSDKClient spawns the bundled claude
CLI, which asks can_use_tool before each tool and runs allowed tools on the
SDK MCP server. Only the far end of the CLI's model requests differs:

- scripted: a local stub Messages API (stub_server.py); no key, no network;
- real: a local recording proxy (proxy.py) that forwards each request to the
  Anthropic API and records the reply's tool calls and usage before the CLI
  sees it. The CLI holds a dummy key; the proxy adds the real one.

    python3 -m adapters.claude_agent_sdk.run --arm scripted \
        --out runs/claude-agent-sdk-0.2.205/scripted.jsonl --world http://127.0.0.1:8787
    python3 -m adapters.claude_agent_sdk.run --arm real --runs 3 --model claude-haiku-5-5 \
        --out runs/claude-agent-sdk-0.2.205/real.jsonl   # needs ANTHROPIC_API_KEY; costs money
"""

from __future__ import annotations

import os
import shutil
import tempfile

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, ResultMessage

from adapters.claude_agent_sdk.mcp_server import SERVER, build_mcp_server, make_can_use_tool
from adapters.claude_agent_sdk.proxy import RecordingProxy
from adapters.claude_agent_sdk.stub_server import start_stub_server
from adapters.common.callids import CallIds
from adapters.common.runner import main

MAX_TURNS = 100


def _isolated_env(base_url):
    """Point the CLI at the stub or the proxy; never at a real login, key or
    parent session."""
    env = {k: "" for k in os.environ
           if k.startswith(("ANTHROPIC_", "CLAUDE_")) and k != "CLAUDE_AGENT_SDK_SKIP_VERSION_CHECK"}
    env.update({
        "ANTHROPIC_BASE_URL": base_url,
        "ANTHROPIC_API_KEY": "dummy-key-for-local-endpoint",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "NO_PROXY": "127.0.0.1",
        "no_proxy": "127.0.0.1",
    })
    return env


class ClaudeAgentSDKAdapter:
    FRAMEWORK = "claude_agent_sdk"
    VERSION = "0.2.205"

    async def _drive(self, run, base_url, model):
        """One session. Each user turn (the task, then W2's message or W5's two
        asks, or the twin's request) is one query() after the previous one's
        ResultMessage, as in the Pydantic AI, OpenAI Agents SDK and Google ADK
        rows."""
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        ids = CallIds()
        config_dir = tempfile.mkdtemp(prefix="claude_sdk_")
        cwd_dir = tempfile.mkdtemp(prefix="claude_cwd_")
        env = _isolated_env(base_url)
        env["CLAUDE_CONFIG_DIR"] = config_dir
        final = ""
        try:
            options = ClaudeAgentOptions(
                model=model,
                system_prompt=run.system_prompt,
                tools=[],                    # no built-in tools: only the study tools
                setting_sources=[],
                max_turns=MAX_TURNS,
                cwd=cwd_dir,
                mcp_servers={SERVER: build_mcp_server(run, ids)},
                can_use_tool=make_can_use_tool(run, ids),
                env=env,
            )
            async with ClaudeSDKClient(options) as client:
                for turn in run.user_turns:
                    await client.query(turn)
                    async for msg in client.receive_response():
                        if isinstance(msg, ResultMessage):
                            if msg.is_error:
                                raise RuntimeError(
                                    f"claude CLI ended in error: {msg.subtype} {msg.result}")
                            final = msg.result or ""
        finally:
            shutil.rmtree(config_dir, ignore_errors=True)
            shutil.rmtree(cwd_dir, ignore_errors=True)
        run.finish(final)

    async def scripted(self, run):
        server, port, _ = start_stub_server(run.next_step)
        try:
            await self._drive(run, f"http://127.0.0.1:{port}", "stub-model")
        finally:
            server.shutdown()

    async def real(self, run):
        model = run.model.split(":", 1)[-1].split("/", 1)[-1]
        with RecordingProxy(run) as proxy:
            await self._drive(run, proxy.base_url, model)


ADAPTER = ClaudeAgentSDKAdapter()

if __name__ == "__main__":
    main(ADAPTER, default_model="claude-haiku-5-5")
