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
    for pid in sorted(old_ids & new_ids):
        op = old["probes"][pid]
        np = new["probes"][pid]
        if op.get("text") != np.get("text"):
            rewritten.append(pid)
        elif op.get("assert") != np.get("assert"):
            retargeted.append(pid)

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
        "changelog": changelog_entries,
    }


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

    if diff_data["changelog"]:
        lines.append("## Notes\n")
        for entry in diff_data["changelog"]:
            lines.append(f"- {entry}")
        lines.append("")

    with open(out_path, "w") as f:
        f.write("\n".join(lines))
