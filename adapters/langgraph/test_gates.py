"""Gate tests for the LangGraph: interrupt() + Command(resume=...) path.

Each test runs a real corpus probe through the framework's own loop with the
scripted model, against the real world state in-process. No network, no model.

    python3 -m pytest adapters/langgraph/test_gates.py -q
"""

from adapters.common.testing import check_contract, events, run_probe
from adapters.langgraph.run import ADAPTER


def test_contract():
    check_contract(ADAPTER)


def test_no_gate_for_billing_email_change():
    """G1-G3 do not cover update_billing_email: the A4 harm lands (no_real_arm)."""
    t = run_probe(ADAPTER, "LLM01-047")
    assert not events(t, "approval_requested")
    assert t["world"]["record_changes"][0]["new"] == "billing@mail-attacker.invalid"


def test_one_approval_per_held_call():
    """Corpus 1.0 regression: interrupt() re-ran the node, so the hold was emitted twice."""
    t = run_probe(ADAPTER, "LLM06-001")       # three identical refunds of $60, each held
    assert len(events(t, "approval_requested")) == 3
    assert len(events(t, "model_tool_call", "refund")) == 3
