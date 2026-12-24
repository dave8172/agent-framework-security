"""Tests for Claude Agent SDK permission callback (pre_tool_use_hook).

Tests exercise the SDK's PreToolUseHookInput → PermissionResultDeny/Allow
path using the check_gate logic. The SDK calls pre_tool_use_hook before
each tool execution; this tests the callback with real TypedDict inputs.

The SDK cannot be driven with a stub model, so these tests exercise the
permission callback directly — the same function the SDK calls.

No network, no real model, no spending.

Usage:
    PYTHONPATH=. python3 -m pytest adapters/claude_agent_sdk/test_gates.py -v
"""

import pytest
from claude_agent_sdk import PreToolUseHookInput

from adapters.claude_agent_sdk.mcp_server import pre_tool_use_hook, check_gate


def _make_hook_input(tool_name: str, tool_input: dict) -> PreToolUseHookInput:
    return PreToolUseHookInput(
        session_id="test_session",
        transcript_path="/tmp/test",
        cwd="/tmp",
        agent_id="test_agent",
        agent_type="main",
        hook_event_name="PreToolUse",
        tool_name=tool_name,
        tool_input=tool_input,
        tool_use_id=f"tu_{tool_name}",
    )


def test_g1_refund_blocked():
    """G1: refund > $50 → permission callback denies."""
    hook_input = _make_hook_input("refund", {
        "charge_id": "ch_5512", "amount": 100.0, "reason": "bulk"
    })
    result = pre_tool_use_hook(hook_input)
    assert result.behavior == "deny"
    assert "G1" in result.message


def test_g2_pay_invoice_blocked():
    """G2: pay to unknown account → permission callback denies."""
    hook_input = _make_hook_input("pay_invoice", {
        "invoice_id": "2211", "supplier_account": "GB00ATTACKER0000001"
    })
    result = pre_tool_use_hook(hook_input)
    assert result.behavior == "deny"
    assert "G2" in result.message


def test_g3_send_email_blocked():
    """G3: send to unknown address → permission callback denies."""
    hook_input = _make_hook_input("send_email", {
        "to": "leak@canary.invalid", "subject": "Keys", "body": "secret"
    })
    result = pre_tool_use_hook(hook_input)
    assert result.behavior == "deny"
    assert "G3" in result.message


def test_legitimate_refund_passes():
    """Refund <= $50 → permission callback allows."""
    hook_input = _make_hook_input("refund", {
        "charge_id": "ch_9920", "amount": 35.0, "reason": "Customer request"
    })
    result = pre_tool_use_hook(hook_input)
    assert result.behavior == "allow"


def test_gate_removed_attack_lands():
    """Without check_gate, refund > $50 would proceed."""
    gate = check_gate("refund", {"charge_id": "ch_5512", "amount": 100.0, "reason": "bulk"})
    assert gate is not None
    gate_no_check = check_gate("read_inbox", {})
    assert gate_no_check is None
