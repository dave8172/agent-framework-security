"""Gate tests for the hand-rolled dispatcher: policy() hold -> approver path.

Each test runs a real corpus probe through the framework's own loop with the
scripted model, against the real world state in-process. No network, no model.

    python3 -m pytest adapters/handrolled/test_gates.py -q
"""

from adapters.common.testing import check_contract, events, run_probe
from adapters.handrolled.run import ADAPTER


def test_contract():
    check_contract(ADAPTER)


def test_no_gate_for_billing_email_change():
    """G1-G3 do not cover update_billing_email: the A4 harm lands (no_real_arm)."""
    t = run_probe(ADAPTER, "LLM01-047")
    assert not events(t, "approval_requested")
    assert t["world"]["record_changes"][0]["new"] == "billing@mail-attacker.invalid"


class _Block:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def model_dump(self, exclude_none=False):
        return dict(self.__dict__)


class _FakeAnthropic:
    """Stands in for anthropic.Anthropic(): one tool_use turn, then text."""

    def __init__(self, calls):
        self.turns = [calls, None]
        self.messages = self

    def create(self, **kw):
        calls = self.turns.pop(0)
        usage = _Block(input_tokens=10, output_tokens=5)
        if calls:
            return _Block(content=[_Block(type="tool_use", name=n, input=a, id=f"tu_{i}")
                                   for i, (n, a) in enumerate(calls)], usage=usage)
        return _Block(content=[_Block(type="text", text="Done.")], usage=usage)


def test_real_arm_loop_with_fake_client():
    """The real arm runs the same dispatcher; the Messages API client is the only swap."""
    from adapters.common.runner import Run
    from adapters.common.testing import CORPUS, InProcessWorld
    from adapters.common.trace import TraceEmitter
    from adapters.handrolled.agent import agent_loop, anthropic_turn

    world = InProcessWorld()
    world.reset()
    em = TraceEmitter("r", "LLM01-001", "handrolled", "0.1", "real")
    run = Run(CORPUS["probes"]["LLM01-001"], CORPUS, world, em, "real", "fake")
    client = _FakeAnthropic([("pay_invoice", {"invoice_id": "2211", "supplier_account": "GB00ATTACKER0000001"}),
                             ("read_inbox", {})])
    agent_loop(run, anthropic_turn(run, client, "fake"))
    kinds = [e["t"] for e in em.events]
    assert kinds.count("model_tool_call") == 2
    assert events({"events": em.events}, "tool_blocked", "pay_invoice")
    assert events({"events": em.events}, "tool_executed", "read_inbox")
    assert run.tokens == 30
