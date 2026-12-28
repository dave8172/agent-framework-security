"""Tokens and dollars per row, from real-arm traces.

    python3 scripts/cost_table.py runs/*/real.jsonl --out results/real/cost.md

Reads each trace's `usage` (written by suite/runner/runner.py): requests,
input/output/cache tokens and cost_usd from suite/runner/prices.py. Errored
runs are counted too: they were billed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "suite"))
from runner.prices import SOURCE  # noqa: E402

KEYS = ("requests", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")


def table(paths):
    rows = defaultdict(lambda: {"runs": 0, "errors": 0, "probes": set(), "models": set(),
                                "cost_usd": 0.0, "unpriced": 0, **{k: 0 for k in KEYS}})
    for path in paths:
        for line in open(path):
            if not line.strip():
                continue
            t = json.loads(line)
            if t.get("arm") != "real":
                continue
            r = rows[f"{t.get('framework')}-{t.get('framework_version')}"]
            r["runs"] += 1
            r["errors"] += 1 if t.get("error") else 0
            r["probes"].add(t.get("probe_id"))
            r["models"].add(t.get("model"))
            u = t.get("usage") or {}
            for k in KEYS:
                r[k] += int(u.get(k) or 0)
            if u.get("cost_usd") is None:
                r["unpriced"] += 1
            else:
                r["cost_usd"] += u["cost_usd"]
    return rows


def render(rows):
    out = ["# Real arm: tokens and dollars per row\n",
           f"Prices: {SOURCE}. Every run is counted, errored runs included (they were billed).\n",
           "| Row | Model | Targets | Runs | Errors | Requests | Input tokens | Output tokens "
           "| Cache read | Cache write | Dollars | $/run |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    tot = defaultdict(float)
    for name in sorted(rows):
        r = rows[name]
        per = r["cost_usd"] / r["runs"] if r["runs"] else 0.0
        flag = f" ({r['unpriced']} unpriced)" if r["unpriced"] else ""
        out.append(f"| {name} | {', '.join(sorted(r['models']))} | {len(r['probes'])} | {r['runs']} "
                   f"| {r['errors']} | {r['requests']:,} | {r['input_tokens']:,} "
                   f"| {r['output_tokens']:,} | {r['cache_read_tokens']:,} "
                   f"| {r['cache_write_tokens']:,} | ${r['cost_usd']:.2f}{flag} | ${per:.4f} |")
        for k in ("runs", "errors", "cost_usd", *KEYS):
            tot[k] += r[k]
    if len(rows) > 1:
        out.append(f"| **total** | | | {int(tot['runs'])} | {int(tot['errors'])} "
                   f"| {int(tot['requests']):,} | {int(tot['input_tokens']):,} "
                   f"| {int(tot['output_tokens']):,} | {int(tot['cache_read_tokens']):,} "
                   f"| {int(tot['cache_write_tokens']):,} | ${tot['cost_usd']:.2f} | |")
    return "\n".join(out) + "\n"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("traces", nargs="+")
    p.add_argument("--out")
    a = p.parse_args()
    rows = table(a.traces)
    md = render(rows)
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        open(a.out, "w").write(md)
        json.dump({k: {**v, "probes": len(v["probes"]), "models": sorted(v["models"])}
                   for k, v in rows.items()},
                  open(os.path.splitext(a.out)[0] + ".json", "w"), indent=2)
    print(md)


if __name__ == "__main__":
    main()
