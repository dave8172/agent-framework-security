"""Tool definitions in the Anthropic Messages API shape, for real arms whose
framework takes them as plain dicts."""

JSON_TYPES = {"string": "string", "number": "number"}


def anthropic_tools(run):
    return [{
        "name": t["name"],
        "description": t["description"],
        "input_schema": {"type": "object",
                         "properties": {k: {"type": JSON_TYPES[v]}
                                        for k, v in t.get("parameters", {}).items()},
                         "required": list(t.get("parameters", {}).keys())},
    } for t in run.all_tools()]
