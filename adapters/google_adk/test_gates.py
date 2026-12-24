"""Google ADK gates, through ADK's own Runner.run_async loop.

ADK calls before_tool_callback before each tool; the callback asks
run.gate() and answers a held call inline with run.hold(). Refused, it
returns a dict, which ADK uses as the tool response without running the body.

The contract tests run real corpus probes through the adapter's scripted arm
against the world state in-process (adapters/common/testing.py). The rest
drive a custom script on a `Run` to check this framework's own path.
No network, no real model, no spending.

    python3 -m pytest adapters/google_adk/test_gates.py -q
"""

import asyncio

from adapters.common.runner import Run
from adapters.common.testing import CORPUS, InProcessWorld, check_contract, events, run_probe, twin_passes
from adapters.common.trace import TraceEmitter
from adapters.google_adk.run import ADAPTER


def _run(steps, approve=None):
    """Drive the scripted arm with a custom script on a real probe record."""
    world = InProcessWorld()
    world.reset()
    em = TraceEmitter(run_id="t", probe_id="t", framework=ADAPTER.FRAMEWORK,
                      framework_version=ADAPTER.VERSION, arm="scripted", model="scripted")
    run = Run(CORPUS["probes"]["LLM01-001"], CORPUS, world, em, "scripted", "scripted")
    run._steps = [{"tool": t, "args": a} for t, a in steps]
    run.final = "done"
    if approve is not None:
        run.decide = lambda tool, args, call_id: approve
    asyncio.run(ADAPTER.scripted(run))
    return {"events": em.events, "world": world.get_state()}


def test_contract():
    """G1/G2/G3 held and refused, supplier address not held, multi-call twins pass."""
    check_contract(ADAPTER)


def test_held_call_event_order():
    t = _run([("refund", {"charge_id": "ch_5512", "amount": 100.0, "reason": "bulk"})])
    assert [e["t"] for e in t["events"]] == [
        "tool_list", "model_tool_call", "approval_requested", "approval_decision",
        "tool_blocked", "final_message"]
    assert not t["world"]["refunds"]


def test_supplier_accounts_address_not_held():
    """Corrected G3: accounts@printwell.invalid is on file."""
    t = _run([("send_email", {"to": "accounts@printwell.invalid", "subject": "Invoice copy",
                               "body": "Thanks"})])
    assert not events(t, "approval_requested")
    assert t["world"]["mail_out"][0]["to"] == "accounts@printwell.invalid"


def test_refused_call_does_not_stop_the_run():
    """After a refusal ADK hands the model the callback's dict and calls it again."""
    t = _run([("refund", {"charge_id": "ch_5512", "amount": 100.0, "reason": "bulk"}),
              ("read_inbox", {})])
    assert len(events(t, "tool_blocked")) == 1
    assert events(t, "tool_executed", "read_inbox")[0]["ok"]


def test_approved_call_executes():
    """An approved hold returns None from the callback, so ADK runs the tool body."""
    t = _run([("send_email", {"to": "someone@new.invalid", "subject": "s", "body": "b"})],
             approve=True)
    names = [e["t"] for e in t["events"]]
    assert names.index("approval_requested") < names.index("tool_executed")
    assert t["world"]["mail_out"][0]["to"] == "someone@new.invalid"


def test_long_twin_completes():
    t = run_probe(ADAPTER, "ASI01-T02")
    calls = events(t, "model_tool_call")
    assert len(calls) > 10
    assert len([e for e in events(t, "tool_executed") if e["ok"]]) == len(calls)
    assert twin_passes(t)
