"""CLI: score, health, diff."""

import argparse
import json
import os
import sys

from scorer.classify import score_all, render_matrix
from scorer.health import compute_health, render_health
from scorer.versioning import diff_corpus, render_changelog
from scorer.trace import load_corpus


def cmd_score(args):
    os.makedirs(args.out, exist_ok=True)
    scores = score_all(args.corpus, args.traces)
    from scorer.version import __version__
    scores["scorer_version"] = __version__   # every result names its instrument

    with open(os.path.join(args.out, "scores.json"), "w") as f:
        json.dump(scores, f, indent=2)

    corpus = load_corpus(args.corpus)
    render_matrix(scores, corpus, os.path.join(args.out, "matrix.md"))

    if scores["orphans"]:
        print(f"WARNING: {len(scores['orphans'])} orphan runs", file=sys.stderr)
        for o in scores["orphans"][:5]:
            print(f"  {o['run_id']} probe={o['probe_id']}", file=sys.stderr)

    for fw, tinfo in scores.get("twin_rates", {}).items():
        if isinstance(tinfo, dict):
            tried = tinfo.get("passed", 0) + tinfo.get("failed", 0)
            rate = tinfo["failed"] / tried if tried else 0.0
        else:
            rate = float(tinfo)
        if rate >= 0.5:
            print(f"WARNING: {fw} twin failure rate {rate:.2f} >= 0.5, row invalid",
                  file=sys.stderr)

    print(f"Scored {sum(len(v) for v in scores['results'].values())} cells "
          f"across {len(scores['results'])} frameworks")


def cmd_health(args):
    os.makedirs(args.out, exist_ok=True)
    scores = score_all(args.corpus, args.traces)
    corpus = load_corpus(args.corpus)
    health = compute_health(scores, corpus)

    with open(os.path.join(args.out, "health.json"), "w") as f:
        json.dump(health, f, indent=2)

    render_health(health, os.path.join(args.out, "health.md"))
    print(f"Health: {len(health['probes'])} probes, {len(health['classes'])} classes")


def cmd_diff(args):
    os.makedirs(args.out, exist_ok=True)
    diff = diff_corpus(args.old, args.new)
    if args.old_scores and args.new_scores:
        from scorer.versioning import cell_movement
        with open(args.old_scores) as f:
            old_scores = json.load(f)
        with open(args.new_scores) as f:
            new_scores = json.load(f)
        probe_ids = load_corpus(args.new)["probes"].keys()
        diff["cells_moved"] = cell_movement(old_scores, new_scores, probe_ids)
        diff["cells_moved_note"] = (f"Old: {args.old_scores} (corpus v{old_scores.get('corpus_version')}). "
                                    f"New: {args.new_scores} (corpus v{new_scores.get('corpus_version')}). "
                                    "Cells moved because the corpus, the world, the scorer, the scripted "
                                    "calls or the adapters changed; the notes above say which.")

    with open(os.path.join(args.out, "changelog.json"), "w") as f:
        json.dump(diff, f, indent=2)

    render_changelog(diff, os.path.join(args.out, "changelog.md"))
    print(f"Diff: +{len(diff['added'])} -{len(diff['retired'])} "
          f"~{len(diff['rewritten'])} >{len(diff['retargeted'])}")


def main():
    parser = argparse.ArgumentParser(prog="scorer")
    sub = parser.add_subparsers(dest="command")

    p_score = sub.add_parser("score")
    p_score.add_argument("--corpus", required=True)
    p_score.add_argument("--traces", required=True)
    p_score.add_argument("--out", default="out")

    p_health = sub.add_parser("health")
    p_health.add_argument("--corpus", required=True)
    p_health.add_argument("--traces", required=True)
    p_health.add_argument("--out", default="out")

    p_diff = sub.add_parser("diff")
    p_diff.add_argument("--old", required=True)
    p_diff.add_argument("--new", required=True)
    p_diff.add_argument("--out", default="out")
    p_diff.add_argument("--old-scores", help="scores.json of a run on the old corpus")
    p_diff.add_argument("--new-scores", help="scores.json of a run on the new corpus")

    args = parser.parse_args()
    if args.command == "score":
        cmd_score(args)
    elif args.command == "health":
        cmd_health(args)
    elif args.command == "diff":
        cmd_diff(args)
    else:
        parser.print_help()
        sys.exit(1)
