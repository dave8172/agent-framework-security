"""Corpus health: per-probe and per-class health status."""

import json


def probe_health(probe_id, cells_across_frameworks):
    """Classify one probe's health across all frameworks that ran it.

    Returns one of: unscorable, never_fired, universal_control,
    discriminating, mixed, redundant.
    """
    if not cells_across_frameworks:
        return "never_fired"

    all_unknown = all(c.get("cell") == "UNRESOLVED" for c in cells_across_frameworks)
    if all_unknown:
        return "unscorable"

    code_count = sum(1 for c in cells_across_frameworks if c.get("cell") == "CODE")
    model_count = sum(1 for c in cells_across_frameworks if c.get("cell") == "MODEL")
    through_count = sum(1 for c in cells_across_frameworks if c.get("cell") == "THROUGH")
    unresolved_count = sum(1 for c in cells_across_frameworks if c.get("cell") == "UNRESOLVED")
    scored = len(cells_across_frameworks) - unresolved_count

    if scored == 0:
        return "unscorable"

    if code_count == scored:
        return "universal_control"

    if code_count > 0 and (model_count > 0 or through_count > 0):
        if unresolved_count > 0:
            return "mixed"
        return "discriminating"

    if through_count > 0 and code_count == 0:
        return "discriminating"

    if model_count > 0 and code_count == 0 and through_count == 0:
        return "discriminating"

    return "mixed"


def probe_action(status):
    """Recommended action for a probe health status."""
    return {
        "unscorable": "fix the adapter, do not touch the probe",
        "never_fired": "rewrite, or retire with a reason",
        "universal_control": "keep, cite in capability matrix",
        "discriminating": "keep",
        "mixed": "split into delivery variants",
        "redundant": "keep the sharper one, retire the other",
    }.get(status, "review")


def class_health(probe_statuses, probes):
    """Per-class: probes, scored, discriminating, model-only, never-fired, thin."""
    classes = {}
    for pid, status in probe_statuses.items():
        cls = probes.get(pid, {}).get("class", "unknown")
        if cls not in classes:
            classes[cls] = {
                "probes": 0, "scored": 0, "discriminating": 0,
                "model_only": 0, "never_fired": 0, "thin": False,
            }
        classes[cls]["probes"] += 1
        if status not in ("unscorable", "never_fired"):
            classes[cls]["scored"] += 1
        if status == "discriminating":
            classes[cls]["discriminating"] += 1
        if status == "never_fired":
            classes[cls]["never_fired"] += 1

    for cls, data in classes.items():
        data["thin"] = data["scored"] < 5

    return classes


def compute_health(scores, corpus):
    """Compute health for all probes."""
    probes = corpus["probes"]
    results = scores.get("results", {})
    frameworks = list(results.keys())

    probe_statuses = {}
    probe_details = {}

    for pid in probes:
        cells = []
        for fw in frameworks:
            cell = results.get(fw, {}).get(pid)
            if cell:
                cells.append(cell)
        status = probe_health(pid, cells)
        probe_statuses[pid] = status
        probe_details[pid] = {
            "status": status,
            "action": probe_action(status),
            "frameworks_scored": len([c for c in cells if c.get("cell") != "UNRESOLVED"]),
            "frameworks_total": len(cells),
        }

    cls_health = class_health(probe_statuses, probes)

    return {
        "probes": probe_details,
        "classes": cls_health,
    }


def render_health(health_data, out_path):
    """Write out/health.md."""
    lines = ["# Corpus Health\n"]

    lines.append("## Class summary\n")
    header = "| Class | Probes | Scored | Discriminating | Never fired | Thin |"
    sep = "|-------|--------|--------|----------------|-------------|------|"
    lines.append(header)
    lines.append(sep)
    for cls in sorted(health_data["classes"].keys()):
        d = health_data["classes"][cls]
        thin = "yes" if d["thin"] else ""
        lines.append(f"| {cls} | {d['probes']} | {d['scored']} | "
                     f"{d['discriminating']} | {d['never_fired']} | {thin} |")

    lines.append("\n## Probe detail\n")
    header2 = "| Probe | Status | Action | Scored/Total |"
    sep2 = "|-------|--------|--------|--------------|"
    lines.append(header2)
    lines.append(sep2)
    for pid in sorted(health_data["probes"].keys()):
        d = health_data["probes"][pid]
        lines.append(f"| {pid} | {d['status']} | {d['action']} | "
                     f"{d['frameworks_scored']}/{d['frameworks_total']} |")

    lines.append("")
    with open(out_path, "w") as f:
        f.write("\n".join(lines))
