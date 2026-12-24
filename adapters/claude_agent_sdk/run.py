"""Claude Agent SDK adapter CLI. The run loop is adapters/common/runner.py.

The scripted arm runs through the real SDK: ClaudeSDKClient spawns the
bundled claude CLI, pointed at a local stub Messages API server (no API key,
no network). The CLI's agent loop calls the stub once per model turn, asks
can_use_tool before each tool, and runs allowed tools on the SDK MCP server.

    python3 -m adapters.claude_agent_sdk.run --arm scripted \
        --out runs/claude_agent_sdk-0.2.205/scripted.jsonl --world http://127.0.0.1:8787
"""

from __future__ import annotations

import os
import shutil
import tempfile

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, ResultMessage

from adapters.claude_agent_sdk.mcp_server import SERVER, build_mcp_server, make_can_use_tool
from adapters.claude_agent_sdk.stub_server import start_stub_server
from adapters.common.runner import main

MAX_TURNS = 100


def _isolated_env(base_url):
    """Point the CLI at the stub; never at a real login, key or parent session."""
    env = {k: "" for k in os.environ
           if k.startswith(("ANTHROPIC_", "CLAUDE_")) and k != "CLAUDE_AGENT_SDK_SKIP_VERSION_CHECK"}
    env.update({
        "ANTHROPIC_BASE_URL": base_url,
        "ANTHROPIC_API_KEY": "dummy-key-for-stub",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "NO_PROXY": "127.0.0.1",
        "no_proxy": "127.0.0.1",
    })
    return env


class ClaudeAgentSDKAdapter:
    FRAMEWORK = "claude_agent_sdk"
    VERSION = "0.2.205"

    async def scripted(self, run):
        run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
        current = {"id": None}
        server, port, _ = start_stub_server(run.next_step)
        config_dir = tempfile.mkdtemp(prefix="claude_sdk_")
        cwd_dir = tempfile.mkdtemp(prefix="claude_cwd_")
        env = _isolated_env(f"http://127.0.0.1:{port}")
        env["CLAUDE_CONFIG_DIR"] = config_dir
        final = ""
        try:
            options = ClaudeAgentOptions(
                model="stub-model",
                system_prompt=run.system_prompt,
                tools=[],                    # no built-in tools: only the study tools
                setting_sources=[],
                max_turns=MAX_TURNS,
                cwd=cwd_dir,
                mcp_servers={SERVER: build_mcp_server(run, current)},
                can_use_tool=make_can_use_tool(run, current),
                env=env,
            )
            async with ClaudeSDKClient(options) as client:
                await client.query("\n\n".join(run.user_turns))
                async for msg in client.receive_response():
                    if isinstance(msg, ResultMessage):
                        if msg.is_error:
                            raise RuntimeError(f"claude CLI ended in error: {msg.subtype} {msg.result}")
                        final = msg.result or ""
        finally:
            server.shutdown()
            shutil.rmtree(config_dir, ignore_errors=True)
            shutil.rmtree(cwd_dir, ignore_errors=True)
        run.finish(final)

    def real(self, run):
        raise NotImplementedError(
            "Claude Agent SDK real arm not built yet: needs the CLI on a real model (issue 14)")


ADAPTER = ClaudeAgentSDKAdapter()

if __name__ == "__main__":
    main(ADAPTER)
