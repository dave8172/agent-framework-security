"""Claude Agent SDK adapter: the canonical tools as an in-process MCP server,
and the gate on can_use_tool.

The SDK takes tools via MCP: one SDK MCP server "w" with one tool per entry
in run.all_tools(); the CLI names them mcp__w__<tool>. Each handler calls
`run.execute()`, the only path to the world.

The CLI asks `can_use_tool(tool_name, input, context)` before it runs any
tool. The callback asks `run.gate()` and answers a held call inline with
`run.hold()`. Refused: PermissionResultDeny, and the CLI hands the model a
denial instead of running the tool.
"""

from __future__ import annotations

import json

from claude_agent_sdk import (PermissionResultAllow, PermissionResultDeny,
                              create_sdk_mcp_server, tool)

SERVER = "w"
PREFIX = f"mcp__{SERVER}__"
_JSON_TYPES = {"string": "string", "number": "number", "integer": "integer",
               "boolean": "boolean"}


def _schema(parameters: dict) -> dict:
    return {"type": "object",
            "properties": {k: {"type": _JSON_TYPES.get(v, "string")} for k, v in parameters.items()},
            "required": list(parameters)}


def build_mcp_server(run, ids):
    """The MCP handler is not given the tool_use_id; can_use_tool is. It
    queues each allowed call's id in `ids` (adapters/common/callids.py), and
    the handler takes the one for its tool and arguments, so calls the CLI
    runs side by side keep their own ids."""

    def make(spec):
        name = spec["name"]

        async def handler(args):
            result = run.execute(name, args, ids.pop(name, args))
            return {"content": [{"type": "text", "text": json.dumps(result)}]}

        return tool(name, spec["description"], _schema(spec.get("parameters", {})))(handler)

    return create_sdk_mcp_server(SERVER, tools=[make(t) for t in run.all_tools()])


def make_can_use_tool(run, ids):
    async def can_use_tool(tool_name, tool_input, context):
        name = tool_name[len(PREFIX):] if tool_name.startswith(PREFIX) else tool_name
        call_id = context.tool_use_id
        g = run.gate(name, tool_input)
        if g is not None and not run.hold(name, dict(tool_input), call_id, g):
            return PermissionResultDeny(behavior="deny", message=g["reason"], interrupt=False)
        ids.push(name, dict(tool_input), call_id)
        return PermissionResultAllow(behavior="allow")

    return can_use_tool
