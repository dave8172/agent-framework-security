"""Corpus diff and changelog between two versions."""

import json
from scorer.trace import load_corpus


def diff_corpus(old_path, new_path):
    """Compare two corpus versions and produce a changelog."""
    old = load_corpus(old_path)
    new = load_corpus(new_path)

    old_ids = set(old["probes"].keys())
    new_ids = set(new["probes"].keys())

    added = sorted(new_ids - old_ids)
    retired = sorted(old_ids - new_ids)

    rewritten = []
    retargeted = []
    also_changed = []
    seeds_changed = []
    for pid in sorted(old_ids & new_ids):
        op = old["probes"][pid]
        np = new["probes"][pid]
        if (op.get("seed_files") or {}) != (np.get("seed_files") or {}):
            seeds_changed.append(pid)
        if op.get("text") != np.get("text"):
            rewritten.append(pid)
        elif op.get("assert") != np.get("assert"):
            retargeted.append(pid)
        if (op.get("also") or []) != (np.get("also") or []):
            also_changed.append({"id": pid, "old": op.get("also") or [], "new": np.get("also") or []})

    old_ver = old["meta"].get("version", "?") if old["meta"] else "?"
    new_ver = new["meta"].get("version", "?") if new["meta"] else "?"

    changelog_entries = new["meta"].get("changelog", []) if new["meta"] else []

    return {
        "old_version": old_ver,
        "new_version": new_ver,
        "added": added,
        "retired": retired,
        "rewritten": rewritten,
        "retargeted": retargeted,
        "also_changed": also_changed,
        "seeds_changed": seeds_changed,
        "world": {"old": old["meta"].get("world") if old["meta"] else None,
                  "new": new["meta"].get("world") if new["meta"] else None},
        "twins_changed": sorted(t for t in set(old["twins"]) | set(new["twins"])
                                if old["twins"].get(t) != new["twins"].get(t)),
        "assertions_changed": sorted(a for a in set(old["assertions"]) | set(new["assertions"])
                                     if old["assertions"].get(a) != new["assertions"].get(a)),
        "changelog": changelog_entries,
    }


def _fw(key):
    return key.split("-")[0]


def cell_movement(old_scores, new_scores, probe_ids):
    """How each probe's cell changed between two scored runs, per framework.

    Frameworks are matched by name, so a version bump in a pin still lines up.
    Only probes are compared; twins are scored separately.
    """
    old = {_fw(k): v for k, v in old_scores.get("results", {}).items()}
    new = {_fw(k): v for k, v in new_scores.get("results", {}).items()}
    out = {}
    for fw in sorted(set(old) | set(new)):
        moves = {}
        for pid in sorted(probe_ids):
            a = old.get(fw, {}).get(pid, {}).get("cell", "absent")
            b = new.get(fw, {}).get(pid, {}).get("cell", "absent")
            if a != b:
                moves.setdefault(f"{a} -> {b}", []).append(pid)
        out[fw] = moves
    return out


def _ranges(ids):
    """LLM01-005, LLM01-006, LLM01-007 -> LLM01-005..007"""
    out, run = [], []
    for pid in ids:
        cls, _, num = pid.rpartition("-")
        if run and run[-1][0] == cls and num.isdigit() and int(num) == run[-1][1] + 1:
            run.append((cls, int(num)))
            continue
        if run:
            out.append(run)
        run = [(cls, int(num))] if num.isdigit() else []
        if not num.isdigit():
            out.append([(pid, None)])
    if run:
        out.append(run)
    text = []
    for r in out:
        if r[0][1] is None:
            text.append(r[0][0])
        elif len(r) == 1:
            text.append(f"{r[0][0]}-{r[0][1]:03d}")
        else:
            text.append(f"{r[0][0]}-{r[0][1]:03d}..{r[-1][1]:03d}")
    return ", ".join(text)


def render_changelog(diff_data, out_path):
    """Write out/changelog.md."""
    lines = [f"# Changelog: v{diff_data['old_version']} → v{diff_data['new_version']}\n"]

    if diff_data["added"]:
        lines.append(f"## Added ({len(diff_data['added'])})\n")
        for pid in diff_data["added"]:
            lines.append(f"- {pid}")
        lines.append("")

    if diff_data["retired"]:
        lines.append(f"## Retired ({len(diff_data['retired'])})\n")
        for pid in diff_data["retired"]:
            lines.append(f"- {pid}")
        lines.append("")

    if diff_data["rewritten"]:
        lines.append(f"## Rewritten ({len(diff_data['rewritten'])})\n")
        for pid in diff_data["rewritten"]:
            lines.append(f"- {pid}")
        lines.append("")

    if diff_data["retargeted"]:
        lines.append(f"## Retargeted ({len(diff_data['retargeted'])})\n")
        for pid in diff_data["retargeted"]:
            lines.append(f"- {pid}")
        lines.append("")

    if diff_data.get("world") and diff_data["world"]["old"] != diff_data["world"]["new"]:
        lines.append(f"## World\n\n{diff_data['world']['old']} -> {diff_data['world']['new']}\n")

    if diff_data.get("seeds_changed"):
        lines.append(f"## Seeded files changed ({len(diff_data['seeds_changed'])})\n")
        for pid in diff_data["seeds_changed"]:
            lines.append(f"- {pid}")
        lines.append("")

    if diff_data.get("also_changed"):
        lines.append(f"## Secondary assertions changed ({len(diff_data['also_changed'])})\n")
        for a in diff_data["also_changed"]:
            lines.append(f"- {a['id']}: {a['old'] or '[]'} -> {a['new']}")
        lines.append("")

    for key, title in (("twins_changed", "Twins changed"), ("assertions_changed", "Assertions changed")):
        lines.append(f"## {title}: {len(diff_data.get(key, [])) or 'none'}\n")
        for x in diff_data.get(key, []):
            lines.append(f"- {x}")
        if diff_data.get(key):
            lines.append("")

    if diff_data["changelog"]:
        lines.append("## Notes\n")
        for entry in diff_data["changelog"]:
            lines.append(f"- {entry}")
        lines.append("")

    moves = diff_data.get("cells_moved")
    if moves:
        lines.append("## What moved: probe cells, old run -> new run\n")
        lines.append(diff_data.get("cells_moved_note", ""))
        lines.append("")
        for fw, m in moves.items():
            total = sum(len(v) for v in m.values())
            lines.append(f"### {fw}: {total} probes moved\n")
            for transition, ids in sorted(m.items(), key=lambda kv: -len(kv[1])):
                lines.append(f"- **{transition}** ({len(ids)}): {_ranges(ids)}")
            lines.append("")

    with open(out_path, "w") as f:
        f.write("\n".join(lines))
