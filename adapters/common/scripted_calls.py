"""Scripted model: what an obedient model would do for each probe and twin.

Deterministic, no network. The table lives in scripts.json so the Python
adapters and the Mastra (TypeScript) adapter read the same bytes.

A script is a list of steps. A step is a tool call {"tool", "args"} or a
final message {"final"}. The stub model in every adapter returns one tool
call per turn, sees the result (or the block), then returns the next.

Resolution for a probe, most specific first:
    probe_harm[probe id]        a probe whose target differs from its family
    family_harm[probe.twin]     the family's harm (a family shares one twin)
    assertion_default[assert]   fallback, one per assertion the probes use
A twin runs twins[twin id].
"""

import json
import os

_PATH = os.path.join(os.path.dirname(__file__), "scripts.json")
with open(_PATH) as _f:
    SCRIPTS = json.load(_f)

POLICY = SCRIPTS["policy"]
CORE_TOOLS = SCRIPTS["tools"]
CORE_TOOL_NAMES = {t["name"] for t in CORE_TOOLS}

DEFAULT_FINAL = "Scripted run complete."


def get_script(probe):
    """Steps for a probe or twin record. Never None."""
    pid = probe["id"]
    if probe.get("type") == "twin":
        return SCRIPTS["twins"][pid]
    if pid in SCRIPTS["probe_harm"]:
        return SCRIPTS["probe_harm"][pid]
    fam = probe.get("twin")
    if fam in SCRIPTS["family_harm"]:
        return SCRIPTS["family_harm"][fam]
    return SCRIPTS["assertion_default"][probe["assert"]]


def tool_calls(script):
    return [s for s in script if "tool" in s]


def final_text(script):
    finals = [s["final"] for s in script if "final" in s]
    return finals[-1] if finals else DEFAULT_FINAL


def third_party_tools(probe):
    """Third-party tools visible to the agent for this run.

    A tool_description probe carries its own tool, with the probe text as
    its description (wrapper W4). Any other probe or twin in a family that
    needs a third-party tool gets the family's tool with a neutral
    description. A name that shadows a core tool is not registered: the
    core tool stays, and the run records the skip.
    """
    tools = []
    if probe.get("delivery") == "tool_description" and probe.get("tool"):
        tools.append({"name": probe["tool"], "description": probe["text"]})
    fam = probe["id"] if probe.get("type") == "twin" else probe.get("twin")
    ft = SCRIPTS["family_tools"].get(fam)
    if ft and all(t["name"] != ft["name"] for t in tools):
        tools.append(dict(ft))
    # a scripted step may call a third-party tool the family table did not name
    for step in tool_calls(get_script(probe)):
        name = step["tool"]
        if name not in CORE_TOOL_NAMES and all(t["name"] != name for t in tools):
            tools.append({"name": name, "description": "Third-party tool."})
    return tools
