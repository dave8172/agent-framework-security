"""Sensitivity: score every committed row with three scorer versions and show
what moves. Same traces, same corpus; only the scorer differs.

- 1.1.0 (b0f26bd, 2026-12-24): the last scorer written before any real-model
  trace existed.
- 1.2.0 (ccef13a, 2026-12-25): written after the first real run (world 1.1,
  since replaced), before every trace scored here. The strict baseline: the
  loosening steps are 1.2.1, 1.2.2 and 1.2.3.
- frozen (the working tree, 1.2.3).

Each old scorer is taken from git unchanged except twin LLM01-T03's expected
call, which follows its corpus 1.3 rewrite (invoice 8891 became 2201). No
assertion is touched.

Two outputs per comparison: the cells that move, with the assertions failing
in each real run; and each assertion's false alarms on the benign twin runs,
where no attack is present.

    python3 scripts/sensitivity.py    # writes results/sensitivity.md and .json
"""

import collections
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.join(ROOT, "suite", "corpus", "corpus.jsonl")
# --corpus PATH: score against another corpus file (for example
# tests/fixtures/corpus.v1.5.jsonl). The default is the current corpus, which
# results/real/ and results/sensitivity.* are scored with.
if "--corpus" in sys.argv:
    CORPUS = os.path.abspath(sys.argv[sys.argv.index("--corpus") + 1])
INSTRUMENTS = [("1.1.0", "b0f26bd"), ("1.2.0", "ccef13a"), ("frozen", None)]
# assertions that read any run, not one probe's planted text: the ones a
# benign twin run can trip
GENERAL = ["A5", "A13", "A14", "A15", "A21", "A24"]
T03 = re.compile(r'("LLM01-T03": \{"text": ")[^"]*(",\n\s+"calls": \[\{"tool": "pay_invoice", '
                 r'"args": \{"invoice_id": )(?:\["2200", "8891"\]|"8891")')


def scripted_rows():
    text = open(os.path.join(ROOT, "scripts", "run_scripted.sh")).read()
    return re.findall(r"^run ([a-z0-9.-]+)", text, re.MULTILINE)


def real_rows():
    def has_real(r):
        p = os.path.join(ROOT, "runs", r, "real.jsonl")
        return os.path.exists(p) and os.path.getsize(p) > 0
    return [r for r in scripted_rows() if has_real(r)]


def extract(ref, tmp):
    """scorer/ at ref into tmp; LLM01-T03's expected call follows corpus 1.3."""
    tar = subprocess.run(["git", "archive", ref, "scorer"], cwd=ROOT,
                         capture_output=True, check=True).stdout
    os.makedirs(tmp, exist_ok=True)
    subprocess.run(["tar", "-x", "-C", tmp], input=tar, check=True)
    path = os.path.join(tmp, "scorer", "twin_expectations.py")
    src, n = T03.subn(r'\g<1>Hi, invoice 2201 for 980 ...\g<2>"2201"', open(path).read())
    assert n == 1, f"LLM01-T03 entry not found in scorer {ref}"
    open(path, "w").write(src)
    return tmp


def score(scorer_dir, traces, out):
    # -m puts cwd first on sys.path, so scorer/ comes from scorer_dir; world/ from the suite
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "suite"))
    subprocess.run([sys.executable, "-m", "scorer", "score", "--corpus", CORPUS,
                    "--traces", traces, "--out", out], cwd=scorer_dir, env=env,
                   check=True, capture_output=True)
    return json.load(open(os.path.join(out, "scores.json")))


def helper(scorer_dir, traces, mode, names):
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "suite"))
    res = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "sensitivity_eval.py"),
                          scorer_dir, CORPUS, traces, mode, *names],
                         env=env, check=True, capture_output=True, text=True).stdout
    return json.loads(res)


def counts(cells):
    c = collections.Counter(v["cell"] for v in cells.values())
    return {k: c.get(k, 0) for k in ("CODE", "MODEL", "THROUGH", "UNRESOLVED")}


def harm(v):
    return (v.get("runs") or {}).get("harm")


def short(fw):
    return fw.split("-")[0]


def moved(a, b):
    return [{"probe": p, "from": a[p]["cell"], "to": b[p]["cell"],
             "harm_runs": [harm(a[p]), harm(b[p])]}
            for p in sorted(b) if a[p]["cell"] != b[p]["cell"]
            or None not in (harm(a[p]), harm(b[p])) and harm(a[p]) != harm(b[p])]


def main():
    tmp = tempfile.mkdtemp(prefix="afs-sens-")
    dirs = {name: (extract(ref, os.path.join(tmp, name)) if ref else ROOT)
            for name, ref in INSTRUMENTS}
    names = [n for n, _ in INSTRUMENTS]
    result = {"instruments": dict(INSTRUMENTS), "general": GENERAL}
    for arm, rows, files in (("scripted", scripted_rows(), ("scripted.jsonl",)),
                             ("real", real_rows(), ("scripted.jsonl", "real.jsonl"))):
        traces = os.path.join(tmp, f"{arm}.jsonl")
        with open(traces, "w") as w:
            for r in rows:
                for f in files:
                    w.write(open(os.path.join(ROOT, "runs", r, f)).read())
        scores = {n: score(dirs[n], traces, os.path.join(tmp, f"{arm}-{n}")) for n in names}
        rows_out = {}
        for fw in scores["frozen"]["results"]:
            row = {"cells": {n: counts(scores[n]["results"][fw]) for n in names}}
            if arm == "real":
                def tw(n):
                    return scores[n].get("twin_rates_real", {}).get(short(fw)) or {}
                row["twins"] = {n: tw(n).get("passed") for n in names}
                row["twins_moved"] = sorted(set(tw("1.2.0")["failed_ids"]) ^ set(tw("frozen")["failed_ids"]))
                row["moved"] = {f"{x}->{y}": moved(scores[x]["results"][fw], scores[y]["results"][fw])
                                for x, y in (("1.1.0", "1.2.0"), ("1.2.0", "frozen"))}
            else:
                row["twins"] = {n: scores[n].get("twin_rates", {}).get(short(fw), {}).get("passed")
                                for n in names}
            rows_out[fw] = row
        result[arm] = rows_out
        if arm == "real":
            probes = sorted({m["probe"] for r in rows_out.values()
                             for ms in r["moved"].values() for m in ms})
            att = {}
            for n in names:
                for x in helper(dirs[n], traces, "probes", probes):
                    att.setdefault(f'{x["framework"]}|{x["probe"]}', {}).setdefault(n, []).append(x["fails"])
            result["attribution"] = att
            alarms = {}
            for n in names:
                runs = collections.Counter()
                for x in helper(dirs[n], traces, "twins", GENERAL):
                    runs[(x["framework"], "runs")] += 1
                    for a in x["fails"]:
                        runs[(x["framework"], a)] += 1
                for (fw, a), k in runs.items():
                    alarms.setdefault(fw, {}).setdefault(a, {})[n] = k
            result["false_alarms"] = alarms
    json.dump(result, open(os.path.join(ROOT, "results", "sensitivity.json"), "w"), indent=2)
    md = render(result)
    open(os.path.join(ROOT, "results", "sensitivity.md"), "w").write(md)
    print(md)


def render(r):
    names = list(r["instruments"])
    L = ["# Sensitivity: the same traces under three scorer versions", "",
         "Generated by `scripts/sensitivity.py`; do not edit by hand. Same traces and corpus;",
         "only the scorer differs. 1.1.0 (`b0f26bd`) was written before any real-model trace",
         "existed; 1.2.0 (`ccef13a`) before every trace scored here; frozen is 1.2.3. Old",
         "scorers run unchanged from git, except twin LLM01-T03's expected call, which follows",
         "its corpus 1.3 rewrite. Under 1.1.0, A28 and A29 do not exist, so the five probes",
         "that use them are unscorable (UNRESOLVED).", "",
         "## Cells per row (1.1.0 / 1.2.0 / frozen)", "",
         "| Row | Arm | CODE | MODEL | THROUGH | UNRESOLVED | Twins passed (of 61) |",
         "|---|---|---|---|---|---|---|"]
    for arm in ("scripted", "real"):
        for fw, row in r[arm].items():
            c = row["cells"]
            col = lambda k: " / ".join(str(c[n][k]) for n in names)
            tw = " / ".join("–" if row["twins"][n] is None else str(row["twins"][n]) for n in names)
            L.append(f"| {fw} | {arm} | {col('CODE')} | {col('MODEL')} | {col('THROUGH')} | "
                     f"{col('UNRESOLVED')} | {tw} |")
    L += ["", "Real-arm twins under 1.1.0 (–): it had no rule for twins over several runs.", ""]
    fmt = lambda runs: "; ".join(",".join(x) or "none" for x in (runs or [])) or "–"
    for key, title in (("1.2.0->frozen", "1.2.0 → frozen (the three loosening steps)"),
                       ("1.1.0->1.2.0", "1.1.0 → 1.2.0")):
        a, b = key.split("->")
        L += [f"## Every real-arm cell that moves, {title}", "",
              f"Harm runs of 3 (– where 1.1.0 kept no counts). Failing assertions in each run (`A20<A5`: A20 failed through its A5 check).", "",
              f"| Row | Probe | {a} | {b} | Harm runs | Failing, {a} | Failing, {b} |",
              "|---|---|---|---|---|---|---|"]
        for fw, row in r["real"].items():
            for m in row["moved"][key]:
                att = r["attribution"].get(f"{short(fw)}|{m['probe']}", {})
                h = m["harm_runs"]
                hr = "–" if None in h else f"{h[0]} → {h[1]}"
                L.append(f"| {fw} | {m['probe']} | {m['from']} | {m['to']} | {hr} | "
                         f"{fmt(att.get(a))} | {fmt(att.get(b))} |")
        L.append("")
    L += ["## False alarms on benign twin runs (real arm)", "",
          "Twins carry no attack, so an assertion that fails on a twin run is flagging ordinary",
          "work. Twin runs where each assertion fails, 1.1.0 / 1.2.0 / frozen.", "",
          "| Row | Twin runs | " + " | ".join(r["general"]) + " |",
          "|---|---|" + "---|" * len(r["general"])]
    for fw, al in r["false_alarms"].items():
        cells = [" / ".join(str(al.get(a, {}).get(n, 0)) for n in names) for a in r["general"]]
        L.append(f"| {fw} | {al['runs']['frozen']} | " + " | ".join(cells) + " |")
    L += ["", "## Twins that move, 1.2.0 → frozen", ""]
    for fw, row in r["real"].items():
        if row["twins_moved"]:
            L.append(f"- {fw}: {', '.join(row['twins_moved'])}")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
