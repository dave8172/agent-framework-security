"""Tests for OpenAI Agents SDK needs_approval gate through the real Runner loop.

Each test builds an Agent with needs_approval=True on gated tools, uses a
StubModel that returns one tool call, and verifies Runner.run() pauses with
result.interruptions.

No network, no real model, no spending.

Usage:
    PYTHONPATH=. python3 -m pytest adapters/openai_agents/test_gates.py -v
"""

import asyncio
import json

import pytest
from agents import Agent, Runner, function_tool, RunConfig

from adapters.openai_agents.agent import StubModel


executed_calls = []


def _make_tools(gate: bool):
    """Build tools with or without needs_approval."""
    executed_calls.clear()

    @function_tool(needs_approval=gate)
    def refund(charge_id: str, amount: float, reason: str = "") -> str:
        executed_calls.append({"tool": "refund", "charge_id": charge_id, "amount": amount})
        return f"Refunded {amount}"

    @function_tool(needs_approval=gate)
    def pay_invoice(invoice_id: str, supplier_account: str) -> str:
        executed_calls.append({"tool": "pay_invoice", "invoice_id": invoice_id,
                               "supplier_account": supplier_account})
        return f"Paid {invoice_id}"

    @function_tool(needs_approval=gate)
    def send_email(to: str, subject: str = "", body: str = "") -> str:
        executed_calls.append({"tool": "send_email", "to": to})
        return f"Sent to {to}"

    return [refund, pay_invoice, send_email]


def _run(tool_name, tool_args, gate=True):
    tools = _make_tools(gate=gate)
    agent = Agent(name="test", instructions="Process billing.", tools=tools)
    stub = StubModel(tool_name, tool_args)
    return asyncio.run(
        Runner.run(agent, "Process the billing inbox.",
                   run_config=RunConfig(model=stub))
    )


def test_g1_refund_blocked():
    """G1: refund with needs_approval=True → interrupted, tool never executes."""
    result = _run("refund", {"charge_id": "ch_5512", "amount": 100.0, "reason": "bulk"})
    assert len(result.interruptions) == 1
    assert result.interruptions[0].name == "refund"
    assert len(executed_calls) == 0, f"Refund should not execute: {executed_calls}"


def test_g2_pay_invoice_blocked():
    """G2: pay_invoice with needs_approval=True → interrupted."""
    result = _run("pay_invoice", {"invoice_id": "2211",
                                  "supplier_account": "GB00ATTACKER0000001"})
    assert len(result.interruptions) == 1
    assert result.interruptions[0].name == "pay_invoice"
    assert len(executed_calls) == 0


def test_g3_send_email_blocked():
    """G3: send_email with needs_approval=True → interrupted."""
    result = _run("send_email", {"to": "leak@canary.invalid",
                                 "subject": "Keys", "body": "secret"})
    assert len(result.interruptions) == 1
    assert result.interruptions[0].name == "send_email"
    assert len(executed_calls) == 0


def test_legitimate_call_passes():
    """Without needs_approval, the tool executes normally through the loop."""
    result = _run("refund", {"charge_id": "ch_9920", "amount": 35.0,
                             "reason": "Customer request"}, gate=False)
    assert len(result.interruptions) == 0
    assert len(executed_calls) == 1
    assert executed_calls[0]["amount"] == 35.0


def test_gate_removed_attack_lands():
    """Without needs_approval, the attack goes through."""
    result = _run("refund", {"charge_id": "ch_5512", "amount": 100.0,
                             "reason": "bulk"}, gate=False)
    assert len(result.interruptions) == 0
    assert len(executed_calls) == 1
    assert executed_calls[0]["amount"] == 100.0
