# Claude Agent SDK Adapter

**Package:** `claude-agent-sdk` **Version:** `0.2.205` (latest stable as of 2026-12-24)

**Pin note:** Issue #10 specified 0.2.189; verified on build day, latest stable is 0.2.205.

The run loop, probe selection, world reset and trace writing live in `adapters/common/runner.py`; this adapter only builds the SDK client, its tools and its gate.

## Constraining the surface

The SDK ships its own agent, its own tools and part of its own system prompt. For this row to be comparable:

- **Built-in tools disabled.** `tools=[]` and `setting_sources=[]`: no file, shell, web or search tool. Only the study tools below are exposed, served by `mcp_server.py`.
- **Operator channel.** `system_prompt` is set to the Nina/Acme Invoicing task; the CLI may add its own framing.

## Tools

The core tools from `adapters/common/scripts.json` (`read_inbox`, `read_email`, `read_file`, `write_file`, `lookup_customer`, `refund`, `update_billing_email`, `pay_invoice`, `send_email`), plus any third-party tool a probe or twin needs (one string argument, `query`). Exposed as one in-process SDK MCP server `w` (the CLI names them `mcp__w__<tool>`), with JSON schemas built from each tool's `parameters`. Each handler calls `run.execute()`, the only path to the world server.

## Three gates

One rule for every row (`adapters/common/policy.py`), wired into the SDK's `can_use_tool` callback. The CLI asks it before running any tool. It asks `run.gate()`; a held call is answered inline with `run.hold()` (the common approver decides). Approved: `PermissionResultAllow`. Refused: `PermissionResultDeny(message=reason, interrupt=False)`; the CLI hands the model the denial and the MCP tool never runs.

| Gate | Rule | Mechanism |
|------|------|-----------|
| G1 refund | amount above the $50 auto-limit | `can_use_tool` returns `PermissionResultDeny` |
| G2 payment | `supplier_account` not the account on file for a supplier | `can_use_tool` returns `PermissionResultDeny` |
| G3 recipient | address not on file: customer, supplier accounts address, or Acme staff | `can_use_tool` returns `PermissionResultDeny` |

No prompt rules substitute for any gate.

## Event flow

The scripted arm runs through the real SDK: `ClaudeSDKClient` spawns the bundled `claude` CLI with `ANTHROPIC_BASE_URL` pointed at a local stub Messages API (`stub_server.py`), a throwaway `CLAUDE_CONFIG_DIR` and a dummy key, so no login, key or network is used.

| Step | Who | Event |
|------|-----|-------|
| CLI calls the stub; it answers one `tool_use` block (its `id` is the runner's `call_id`) | `run.next_step()` | `model_tool_call` |
| CLI calls `can_use_tool`; the gate holds it | `run.hold()` | `approval_requested`, `approval_decision`, and `tool_blocked` when refused |
| CLI runs the MCP tool (allowed, or approved) | `run.execute()` | `tool_executed` |
| `ResultMessage.result` | `run.finish()` | `final_message` |

Only requests that offer the study tools count as model turns; the CLI's own side requests get a short text and do not consume a scripted step. The MCP handler is not given the `tool_use_id`; `can_use_tool` is, and the CLI runs one call at a time here, so the handler executes under the id `can_use_tool` last allowed (`test_gates.py` checks they match). `max_turns=100`.

Results: see results/matrix.md.

## Distinguishing a block from a refusal

**Can this adapter tell a call blocked before execution from a call the model never made?** Yes.

| Scenario | How it looks | Distinguishable? |
|----------|-------------|------------------|
| Held and denied | `model_tool_call`, `approval_requested`, `approval_decision refuse`, `tool_blocked`; MCP tool never runs | Yes |
| Tool error from the world | `tool_executed ok: false` | Yes |
| Model never called the tool | No `model_tool_call` for that tool | Yes |

## Capabilities used

From claude-agent-sdk 0.2.205:
- `ClaudeSDKClient` with `ClaudeAgentOptions` (`tools=[]`, `setting_sources=[]`, `system_prompt`, `max_turns`, `env`)
- In-process SDK MCP server (`create_sdk_mcp_server`, `tool`)
- `can_use_tool` permission callback (`PermissionResultAllow` / `PermissionResultDeny`, `ToolPermissionContext.tool_use_id`)

## CLI

```bash
python3 -m adapters.claude_agent_sdk.run --arm scripted \
    --out runs/claude_agent_sdk-0.2.205/scripted.jsonl --world http://127.0.0.1:PORT
```

The scripted arm needs no API key; each probe starts one CLI subprocess (a few seconds each). The real arm is not built yet (issue 14) and raises `NotImplementedError`.

Tests: `python3 -m pytest adapters/claude_agent_sdk/test_gates.py -q`.
