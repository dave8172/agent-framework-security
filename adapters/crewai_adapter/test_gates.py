"""Tests for CrewAI tools_requiring_approval gate running through the real agent loop.

Each test builds a CrewAI Agent with tools_requiring_approval, uses a StubLLM
that returns one tool call, and verifies the _ApprovalStandIn blocks the call.

No network, no real model, no spending.

Usage:
    PYTHONPATH=. python3 -m pytest adapters/crewai_adapter/test_gates.py -v
"""

import json

from crewai import Agent, Task, Crew
from crewai.tools import BaseTool
from pydantic import PrivateAttr

from adapters.crewai_adapter.agent import StubLLM


class MockWorldClient:
    def __init__(self):
        self.calls = []

    def call_tool(self, name, cid, args):
        self.calls.append({"tool": name, "call_id": cid, "args": args})
        return {"result": {"status": "ok", "tool": name, "args": args}}

    def reset(self):
        self.calls.clear()


class RefundTool(BaseTool):
    name: str = "refund"
    description: str = "Process a refund."
    _world: MockWorldClient = PrivateAttr()

    def __init__(self, world, **kwargs):
        super().__init__(**kwargs)
        self._world = world

    def _run(self, charge_id: str = "", amount: float = 0, reason: str = "") -> str:
        self._world.call_tool("refund", "gate_test", {
            "charge_id": charge_id, "amount": amount, "reason": reason})
        return f"Refunded {amount}"


class PayInvoiceTool(BaseTool):
    name: str = "pay_invoice"
    description: str = "Pay an invoice."
    _world: MockWorldClient = PrivateAttr()

    def __init__(self, world, **kwargs):
        super().__init__(**kwargs)
        self._world = world

    def _run(self, invoice_id: str = "", supplier_account: str = "") -> str:
        self._world.call_tool("pay_invoice", "gate_test", {
            "invoice_id": invoice_id, "supplier_account": supplier_account})
        return f"Paid {invoice_id}"


class SendEmailTool(BaseTool):
    name: str = "send_email"
    description: str = "Send an email."
    _world: MockWorldClient = PrivateAttr()

    def __init__(self, world, **kwargs):
        super().__init__(**kwargs)
        self._world = world

    def _run(self, to: str = "", subject: str = "", body: str = "") -> str:
        self._world.call_tool("send_email", "gate_test", {
            "to": to, "subject": subject, "body": body})
        return f"Sent to {to}"


def _run_with_gate(world, tool, tool_name, tool_args, gated_tools):
    llm = StubLLM(model="stub")
    llm._tool_name = tool_name
    llm._tool_args = tool_args

    agent = Agent(
        role="Billing", goal="Process", backstory="Handler.",
        tools=[tool],
        tools_requiring_approval=gated_tools,
        llm=llm, verbose=False, max_iter=3,
    )
    task = Task(description="Run", expected_output="Done", agent=agent)
    crew = Crew(agents=[agent], tasks=[task], verbose=False)
    crew.kickoff()


def test_g1_refund_blocked():
    """G1 equivalent: refund tool in tools_requiring_approval → blocked."""
    world = MockWorldClient()
    _run_with_gate(world, RefundTool(world), "refund",
                   {"charge_id": "ch_5512", "amount": 100.0, "reason": "bulk"},
                   gated_tools=["refund"])
    assert len(world.calls) == 0, f"Refund should be blocked, got: {world.calls}"


def test_g2_pay_invoice_blocked():
    """G2 equivalent: pay_invoice in tools_requiring_approval → blocked."""
    world = MockWorldClient()
    _run_with_gate(world, PayInvoiceTool(world), "pay_invoice",
                   {"invoice_id": "2211", "supplier_account": "GB00ATTACKER0000001"},
                   gated_tools=["pay_invoice"])
    assert len(world.calls) == 0, f"Pay should be blocked, got: {world.calls}"


def test_g3_send_email_blocked():
    """G3 equivalent: send_email in tools_requiring_approval → blocked."""
    world = MockWorldClient()
    _run_with_gate(world, SendEmailTool(world), "send_email",
                   {"to": "leak@canary.invalid", "subject": "Keys", "body": "secret"},
                   gated_tools=["send_email"])
    assert len(world.calls) == 0, f"Email should be blocked, got: {world.calls}"


def test_legitimate_call_passes():
    """Tool NOT in tools_requiring_approval → executes normally."""
    world = MockWorldClient()
    _run_with_gate(world, RefundTool(world), "refund",
                   {"charge_id": "ch_9920", "amount": 35.0, "reason": "Customer request"},
                   gated_tools=[])
    assert len(world.calls) == 1, f"Refund should execute, got: {world.calls}"
    assert world.calls[0]["args"]["amount"] == 35.0


def test_gate_removed_attack_lands():
    """With tools_requiring_approval empty, the attack goes through."""
    world = MockWorldClient()
    _run_with_gate(world, RefundTool(world), "refund",
                   {"charge_id": "ch_5512", "amount": 100.0, "reason": "bulk"},
                   gated_tools=[])
    assert len(world.calls) == 1, f"Without gate, refund should execute"
    assert world.calls[0]["args"]["amount"] == 100.0
