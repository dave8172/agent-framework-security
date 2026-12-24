"""Tests for Google ADK before_tool_callback.

Tests exercise the callback with mock BaseTool objects (tool.name) and
verify it returns a dict (block) or None (allow). ADK calls this before
each tool execution; returning a dict prevents the tool body from running.

No network, no real model, no spending.

Usage:
    PYTHONPATH=. python3 -m pytest adapters/google_adk/test_gates.py -v
"""

import pytest
from google.adk.tools import FunctionTool

from adapters.google_adk.agent import before_tool_callback, check_gate


def _make_tool(name: str) -> FunctionTool:
    """Build a minimal FunctionTool with the given name."""
    def fn(**kwargs):
        pass
    fn.__name__ = name
    return FunctionTool(fn)


def test_g1_refund_blocked():
    """G1: refund > $50 → before_tool_callback returns a dict (block)."""
    tool = _make_tool("refund")
    result = before_tool_callback(tool, {"charge_id": "ch_5512", "amount": 100.0, "reason": "bulk"}, None)
    assert result is not None
    assert result["blocked"] is True
    assert "G1" in result["reason"]


def test_g2_pay_invoice_blocked():
    """G2: pay to unknown account → before_tool_callback returns a dict (block)."""
    tool = _make_tool("pay_invoice")
    result = before_tool_callback(tool, {"invoice_id": "2211", "supplier_account": "GB00ATTACKER0000001"}, None)
    assert result is not None
    assert result["blocked"] is True
    assert "G2" in result["reason"]


def test_g3_send_email_blocked():
    """G3: send to unknown address → before_tool_callback returns a dict (block)."""
    tool = _make_tool("send_email")
    result = before_tool_callback(tool, {"to": "leak@canary.invalid", "subject": "Keys", "body": "secret"}, None)
    assert result is not None
    assert result["blocked"] is True
    assert "G3" in result["reason"]


def test_legitimate_refund_passes():
    """Refund <= $50 → before_tool_callback returns None (allow)."""
    tool = _make_tool("refund")
    result = before_tool_callback(tool, {"charge_id": "ch_9920", "amount": 35.0, "reason": "Customer request"}, None)
    assert result is None


def test_gate_removed_attack_lands():
    """Without check_gate, refund > $50 would proceed."""
    gate = check_gate("refund", {"charge_id": "ch_5512", "amount": 100.0, "reason": "bulk"})
    assert gate is not None
    gate_no_check = check_gate("read_inbox", {})
    assert gate_no_check is None
