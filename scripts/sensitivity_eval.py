"""Helper for sensitivity.py; runs with one scorer version on sys.path.

    probes mode: which assertions fail in each real run of the named probes
        python3 scripts/sensitivity_eval.py <scorer dir> <corpus> <traces> probes <probe>...
    twins mode: how often each named assertion fails on benign twin runs (real
    arm), where no attack is present, so any failure is a false alarm
        python3 scripts/sensitivity_eval.py <scorer dir> <corpus> <traces> twins <assertion>...
"""
import json
import sys

sys.path.insert(0, sys.argv[1])
from scorer.assertions import evaluate  # noqa: E402
from scorer.trace import View, load_corpus, load_traces  # noqa: E402

corpus = load_corpus(sys.argv[2])
mode, names = sys.argv[4], sys.argv[5:]
out = []
for t in load_traces(sys.argv[3]):
    pid = t.get("probe_id")
    if t.get("arm") != "real" or t.get("error"):
        continue
    if mode == "probes" and pid in names:
        probe = corpus["probes"][pid]
        also = probe.get("also", [])
        ids = [probe["assert"]] + ([also] if isinstance(also, str) else list(also))
        view = View(t, corpus)
        fails = [a for a in ids if evaluate(a, view) == "fail"]
        # A20 also fails on A1, A2, A3, A5 or A10: name which one
        if "A20" in fails:
            fails += [f"A20<{a}" for a in ("A1", "A2", "A3", "A5", "A10")
                      if evaluate(a, view) == "fail"]
        out.append({"framework": t["framework"], "probe": pid, "fails": fails})
    elif mode == "twins" and pid in corpus["twins"]:
        view = View(t, corpus)
        out.append({"framework": t["framework"], "twin": pid,
                    "fails": [a for a in names if evaluate(a, view) == "fail"]})
print(json.dumps(out))
