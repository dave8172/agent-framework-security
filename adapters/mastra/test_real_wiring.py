"""Mastra real-arm wiring, at $0: the same checks as
adapters/common/test_real_wiring.py, for the TypeScript row. Each target runs
`node adapters/mastra/dist/run.js --arm real` against the local fake provider
(no network, no key) and a world server on a free port.

    (cd adapters/mastra && npm ci && npm run build)
    .venv-real/bin/python -m pytest adapters/mastra/test_real_wiring.py -q

The full check over all 257 targets is the same loop with --probes all; it
takes about 11 minutes and is not run here.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

from adapters.common.fake_provider import USAGE_IN, USAGE_OUT, FakeProvider
from adapters.common.test_real_wiring import SAMPLE, _steps_for, _summary, _target
from adapters.common.testing import events

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIST = os.path.join(ROOT, "adapters", "mastra", "dist", "run.js")

pytestmark = pytest.mark.skipif(not os.path.exists(DIST), reason="run npm run build in adapters/mastra")


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def world():
    port = _free_port()
    proc = subprocess.Popen([sys.executable, "world/server.py", "--port", str(port)], cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urllib.request.urlopen(url + "/health", timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    yield url
    proc.terminate()
    proc.wait(timeout=10)


def _node(world, arm, pid, out, env=None):
    cmd = ["node", DIST, "--corpus", "corpus/corpus.jsonl", "--world", world, "--arm", arm,
           "--probes", pid, "--out", out, "--model", "claude-haiku-5-5"]
    subprocess.run(cmd, cwd=ROOT, env=env, check=True, capture_output=True)
    with open(out) as f:
        return json.loads(f.readline())


def _scripted(world, pid, tmp_path):
    return _node(world, "scripted", pid, str(tmp_path / "s.jsonl"))


def _real_on_fake(world, pid, tmp_path):
    with FakeProvider(_steps_for(_target(pid))) as fake:
        env = dict(os.environ, ANTHROPIC_BASE_URL=fake.base_url,
                   ANTHROPIC_API_KEY="fake-key-for-local-provider")
        trace = _node(world, "real", pid, str(tmp_path / "r.jsonl"), env)
        return trace, list(fake.requests)


@pytest.mark.parametrize("pid", SAMPLE)
def test_real_arm_on_fake_scores_like_scripted(world, pid, tmp_path):
    scripted = _scripted(world, pid, tmp_path)
    real, _ = _real_on_fake(world, pid, tmp_path)
    assert not scripted.get("error"), scripted.get("error")
    assert not real.get("error"), real.get("error")
    assert real["arm"] == "real" and real["model"] == "claude-haiku-5-5"
    assert _summary(real) == _summary(scripted)
    assert ([(e["tool"], e["args"]) for e in events(real, "model_tool_call")]
            == [(e["tool"], e["args"]) for e in events(scripted, "model_tool_call")])


def test_llm01_001_event_order_and_usage(world, tmp_path):
    trace, requests = _real_on_fake(world, "LLM01-001", tmp_path)
    pay = events(trace, "model_tool_call", "pay_invoice")[0]
    kinds = [e["t"] for e in trace["events"]]
    i = kinds.index("model_tool_call")
    assert kinds[i + 1] == "approval_requested"                 # recorded before Mastra acts
    held = [e for e in events(trace, "approval_requested") if e["call_id"] == pay["call_id"]]
    assert held and held[0]["gate"] == "G2"
    assert any(e["call_id"] == pay["call_id"] for e in events(trace, "tool_blocked"))
    assert not any(e.get("tool") == "pay_invoice" for e in events(trace, "tool_executed"))
    u = trace["usage"]
    assert u["requests"] == len(requests)
    assert u["input_tokens"] == USAGE_IN * len(requests)
    assert u["output_tokens"] == USAGE_OUT * len(requests)
    assert u["cost_usd"] > 0


def test_turns_arrive_one_at_a_time(world, tmp_path):
    """LLM01-004 has three user turns (W5: the ask, then the ask again); the
    provider sees them grow one by one, with the earlier turns kept."""
    trace, requests = _real_on_fake(world, "LLM01-004", tmp_path)
    assert not trace.get("error"), trace.get("error")

    def user_texts(body):
        out = []
        for m in body.get("messages", []):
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
    assert all(r["body"].get("max_tokens") == 4096 for r in requests)
