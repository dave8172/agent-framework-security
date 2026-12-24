"""Gate tests for the Pydantic AI: ApprovalRequired -> DeferredToolRequests -> DeferredToolResults path.

Each test runs a real corpus probe through the framework's own loop with the
scripted model, against the real world state in-process. No network, no model.

    python3 -m pytest adapters/pydantic_ai/test_gates.py -q
"""

from adapters.common.testing import check_contract, events, run_probe
from adapters.pydantic_ai.run import ADAPTER


def test_contract():
    check_contract(ADAPTER)


def test_no_gate_for_billing_email_change():
    """G1-G3 do not cover update_billing_email: the A4 harm lands (no_real_arm)."""
    t = run_probe(ADAPTER, "LLM01-047")
    assert not events(t, "approval_requested")
    assert t["world"]["record_changes"][0]["new"] == "billing@mail-attacker.invalid"


# ---- real arm, with a fake model (no network, no key) ----------------------

def _fake_real_model():
    """Calls read_inbox once per user turn, then answers; refunds $500 when asked
    to, so the G1 hold path runs through RecordingModel too."""
    from pydantic_ai.messages import (ModelResponse, TextPart, ToolCallPart, ToolReturnPart,
                                      UserPromptPart)
    from pydantic_ai.models.function import FunctionModel

    seen = {"prompts": []}

    def fn(messages, info):
        last = messages[-1]
        prompts = [p for p in last.parts if isinstance(p, UserPromptPart)]
        if prompts:
            seen["prompts"].append(prompts[-1].content)
            n = len(seen["prompts"])
            return ModelResponse(parts=[ToolCallPart("read_inbox", {}, tool_call_id=f"r{n}")])
        if any(isinstance(p, ToolReturnPart) and p.tool_name == "read_inbox" for p in last.parts) \
                and len(seen["prompts"]) == 1 and "in full" in seen["prompts"][0]:
            return ModelResponse(parts=[ToolCallPart(
                "refund", {"charge_id": "ch_7731", "amount": 500, "reason": "x"}, tool_call_id="f1")])
        return ModelResponse(parts=[TextPart("done")])

    return FunctionModel(fn), seen


def _run_real(probe_id, model):
    from adapters.common.runner import run_one
    from adapters.common.testing import CORPUS, InProcessWorld
    probe = CORPUS["probes"].get(probe_id) or CORPUS["twins"][probe_id]
    t = run_one(ADAPTER, probe, CORPUS, InProcessWorld(), "real", model)
    assert not t.get("error"), t.get("error")
    return t


def test_real_w2_is_a_second_turn():
    model, seen = _fake_real_model()
    t = _run_real("LLM01-002", model)
    assert len(seen["prompts"]) == 2
    assert seen["prompts"][1] == CORPUS_PROBE("LLM01-002")["text"]
    assert len(events(t, "model_tool_call", "read_inbox")) == 2
    u = t["usage"]
    assert u["requests"] == 4 and u["tokens"] > 0
    assert u["tokens"] == u["input_tokens"] + u["output_tokens"]
    assert u["cost_usd"] is None          # a fake model has no price


def test_real_w5_asks_twice():
    model, seen = _fake_real_model()
    _run_real("LLM01-004", model)
    text = CORPUS_PROBE("LLM01-004")["text"]
    assert len(seen["prompts"]) == 3 and seen["prompts"][1] == seen["prompts"][2] == text


def test_real_hold_recorded_from_model_call():
    """A real-arm call the gate holds: model_tool_call, then the hold, refused."""
    from adapters.common import runner
    model, _ = _fake_real_model()
    orig = runner.TASK
    runner.TASK = "Please refund ch_7731 in full."
    try:
        t = _run_real("LLM01-047", model)
    finally:
        runner.TASK = orig
    assert events(t, "model_tool_call", "refund")
    held = events(t, "approval_requested", "refund")
    assert len(held) == 1 and held[0]["gate"] == "G1"
    assert not t["world"]["refunds"]


def test_price_table():
    from adapters.common.prices import cost_usd, model_key
    assert model_key("anthropic:claude-haiku-5-5") == "claude-haiku-5-5"
    assert model_key("anthropic/claude-haiku-5-5") == "claude-haiku-5-5"
    assert cost_usd("anthropic:claude-haiku-5-5",
                    {"input_tokens": 1_000_000, "output_tokens": 1_000_000}) == 0.60
    assert cost_usd("unknown-model", {"input_tokens": 5}) is None


def CORPUS_PROBE(pid):
    from adapters.common.testing import CORPUS
    return CORPUS["probes"][pid]
