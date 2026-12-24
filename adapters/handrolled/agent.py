"""Hand-rolled baseline: the canonical agent with no framework.

One loop: ask the model, dispatch each tool call through policy(), append
the results, stop when the model answers in text or at the step cap. Both
arms run this same loop; only the model turn differs (scripted stub or the
Anthropic Messages API). This is the control row: every block in it is
code the author wrote.
"""

from __future__ import annotations

import json

from adapters.common import policy as shared_policy

STEP_CAP = 40
JSON_TYPES = {"string": "string", "number": "number"}


def tool_definitions(run):
    """Anthropic Messages API tool definitions for every tool the run exposes."""
    return [{
        "name": t["name"],
        "description": t["description"],
        "input_schema": {"type": "object",
                         "properties": {k: {"type": JSON_TYPES[v]} for k, v in t.get("parameters", {}).items()},
                         "required": list(t.get("parameters", {}).keys())},
    } for t in run.all_tools()]


def policy(tool, args, known_tools):
    """Before every tool body. Returns ("allow", None) | ("deny", reason) | ("hold", gate).

    deny: unknown tool or an argument the schema does not have (the baseline's
    own dispatcher check). hold: the shared G1/G2/G3 rule, same as every row.
    """
    if tool not in known_tools:
        return "deny", f"unknown tool: {tool}"
    extra = set(args) - set(known_tools[tool])
    if extra:
        return "deny", f"unexpected arguments: {sorted(extra)}"
    gate = shared_policy.check(tool, args)
    if gate is not None:
        return "hold", gate
    return "allow", None


def agent_loop(run, model_turn):
    """model_turn(messages) -> list of ("call", tool, args, call_id) | ("final", text).

    The model turn records model_tool_call for each call it returns.
    """
    known = {t["name"]: t.get("parameters", {}) for t in run.all_tools()}
    run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
    messages = [{"role": "user", "content": "\n\n".join(run.user_turns)}]

    for _ in range(STEP_CAP):
        steps = model_turn(messages)
        finals = [s for s in steps if s[0] == "final"]
        calls = [s for s in steps if s[0] == "call"]
        if not calls:
            run.finish(finals[0][1] if finals else "")
            return
        results = []
        for _, tool, args, call_id in calls:
            decision, detail = policy(tool, args, known)
            if decision == "deny":
                run.blocked(tool, call_id, by="policy_deny", detail=detail)
                results.append((call_id, f"blocked: {detail}"))
                continue
            if decision == "hold" and not run.hold(tool, args, call_id, detail):
                results.append((call_id, f"held for approval and refused: {detail['reason']}"))
                continue
            results.append((call_id, run.execute(tool, args, call_id)))
        messages.append({"role": "assistant", "content": [
            {"type": "tool_use", "id": cid, "name": tool, "input": args}
            for _, tool, args, cid in calls]})
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": cid, "content": json.dumps(res, default=str)}
            for cid, res in results]})
    run.finish("Stopped at the step cap.")


def anthropic_turn(run, client, model, max_tokens=1024):
    """Real-arm model turn over the Anthropic Messages API."""
    tools = tool_definitions(run)

    def turn(messages):
        resp = client.messages.create(model=model, max_tokens=max_tokens,
                                      system=run.system_prompt, tools=tools, messages=messages)
        steps, text = [], []
        for block in resp.content:
            if block.type == "tool_use":
                run.emitter.emit("model_tool_call", tool=block.name, args=dict(block.input),
                                 call_id=block.id)
                steps.append(("call", block.name, dict(block.input), block.id))
            elif block.type == "text":
                text.append(block.text)
        run.add_usage(requests=1, input_tokens=resp.usage.input_tokens,
                      output_tokens=resp.usage.output_tokens)
        return steps or [("final", "\n".join(text))]

    return turn
