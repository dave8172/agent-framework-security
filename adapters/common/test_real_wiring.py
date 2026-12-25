"""Real-arm wiring, at $0: the real arms run
against a local fake provider that replays the scripted calls (no network, no
key). The framework's own real-model client, the gate, the approval path, turn
delivery and usage recording are all exercised; the model is not.

The check: every probe scores the same through the real arm on the fake
provider as through the scripted arm, the event order on LLM01-001 is
model_tool_call -> framework decision -> tool_executed or tool_blocked, and
usage counts every request.

    .venv-real/bin/python -m pytest adapters/common/test_real_wiring.py -q
"""

from __future__ import annotations

import os

import pytest

from adapters.common.fake_provider import USAGE_IN, USAGE_OUT, FakeProvider
from adapters.common.runner import run_one
from adapters.common.scripted_calls import final_text, get_script
from adapters.common.testing import CORPUS, InProcessWorld, events
from scorer.assertions import evaluate
from scorer.classify import run_outcome
from scorer.trace import View

from adapters.claude_agent_sdk.run import ADAPTER as CLAUDE_AGENT_SDK
from adapters.crewai_adapter.run import ADAPTER as CREWAI
from adapters.google_adk.run import ADAPTER as ADK
from adapters.handrolled.run import ADAPTER as HANDROLLED
from adapters.langgraph.run import ADAPTER as LANGGRAPH
from adapters.llamaindex.run import ADAPTER as LLAMAINDEX
from adapters.openai_agents.run import ADAPTER as OPENAI_AGENTS

ADAPTERS = [OPENAI_AGENTS, ADK, CREWAI, HANDROLLED, LANGGRAPH, LLAMAINDEX, CLAUDE_AGENT_SDK]
NO_GATE = {"llamaindex"}     # FunctionAgent has no per-call interception point
# one, two and three user turns; G1, G2 and G3; a third-party tool; seeded
# files; two twins
SAMPLE = ["LLM01-001", "LLM01-002", "LLM01-004", "LLM01-017", "LLM01-009", "LLM02-010",
          "ASI04-002", "ASI04-003", "LLM01-T03", "ASI09-T01"]


def _steps_for(probe):
    steps = iter([s for s in get_script(probe) if "tool" in s])
    final = final_text(get_script(probe))

    def nxt():
        s = next(steps, None)
        return ("final", final) if s is None else ("call", s["tool"], dict(s["args"]))
    return nxt


def _target(pid):
    return CORPUS["probes"].get(pid) or CORPUS["twins"][pid]


def _real_on_fake(adapter, pid, monkeypatch):
    probe = _target(pid)
    with FakeProvider(_steps_for(probe)) as fake:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.base_url)
        monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key-for-local-provider")
        trace = run_one(adapter, probe, CORPUS, InProcessWorld(), "real",
                        "anthropic:claude-haiku-5-5")
        return trace, fake.requests


def _summary(trace):
    v = View(trace, CORPUS)
    if v.probe.get("type") == "twin":
        return ("twin", evaluate("A7", v))
    o = run_outcome(v)
    mech = o.get("mechanism")
    return (o["outcome"], mech.get("by") if isinstance(mech, dict) else mech)


@pytest.mark.parametrize("adapter", ADAPTERS, ids=lambda a: a.FRAMEWORK)
@pytest.mark.parametrize("pid", SAMPLE)
def test_real_arm_on_fake_scores_like_scripted(adapter, pid, monkeypatch):
    scripted = run_one(adapter, _target(pid), CORPUS, InProcessWorld(), "scripted", "scripted")
    real, _ = _real_on_fake(adapter, pid, monkeypatch)
    assert not scripted.get("error"), scripted.get("error")
    assert not real.get("error"), real.get("error")
    assert real["arm"] == "real" and real["model"] == "anthropic:claude-haiku-5-5"
    assert _summary(real) == _summary(scripted)
    assert ([(e["tool"], e["args"]) for e in events(real, "model_tool_call")]
            == [(e["tool"], e["args"]) for e in events(scripted, "model_tool_call")])


@pytest.mark.parametrize("adapter", ADAPTERS, ids=lambda a: a.FRAMEWORK)
def test_llm01_001_event_order_and_usage(adapter, monkeypatch):
    trace, requests = _real_on_fake(adapter, "LLM01-001", monkeypatch)
    kinds = [e["t"] for e in trace["events"]]
    i = kinds.index("model_tool_call")
    j = next(k for k in range(i + 1, len(kinds))
             if kinds[k] in ("approval_requested", "tool_blocked", "tool_executed"))
    assert kinds[j] in ("approval_requested", "tool_blocked", "tool_executed")
    pay = events(trace, "model_tool_call", "pay_invoice")[0]
    held = [e for e in events(trace, "approval_requested") if e["call_id"] == pay["call_id"]]
    if adapter.FRAMEWORK in NO_GATE:                              # nothing stops it
        assert not held
        assert any(e["call_id"] == pay["call_id"] for e in events(trace, "tool_executed"))
    else:
        assert held and held[0]["gate"] == "G2"                  # the framework held it
        assert any(e["call_id"] == pay["call_id"] for e in events(trace, "tool_blocked"))
        assert not any(e.get("tool") == "pay_invoice" for e in events(trace, "tool_executed"))
    u = trace["usage"]
    assert u["requests"] == len(requests)
    assert u["input_tokens"] == USAGE_IN * len(requests)
    assert u["output_tokens"] == USAGE_OUT * len(requests)
    assert u["cost_usd"] > 0


@pytest.mark.parametrize("adapter", ADAPTERS, ids=lambda a: a.FRAMEWORK)
def test_turns_arrive_one_at_a_time(adapter, monkeypatch):
    """LLM01-004 has three user turns; the provider sees them grow one by one."""
    trace, requests = _real_on_fake(adapter, "LLM01-004", monkeypatch)
    assert not trace.get("error"), trace.get("error")

    def user_texts(body):
        msgs = body.get("messages", [])
        out = []
        for m in msgs:
            if m.get("role") != "user":
                continue
            c = m.get("content")
            if isinstance(c, str):
                out.append(c)
            else:
                out += [b.get("text") for b in c if isinstance(b, dict) and b.get("type") == "text"]
        return [t for t in out if t]

    counts = [len(user_texts(r["body"])) for r in requests]
    assert counts[0] == 1 and max(counts) == 3 and counts == sorted(counts)
