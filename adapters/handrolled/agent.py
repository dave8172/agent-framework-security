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


def _add_user(messages, content):
    """Append a user turn. After tool results (a user message) or an empty
    final reply, the next user text joins the last user message, so roles
    still alternate."""
    if messages and messages[-1]["role"] == "user":
        last = messages[-1]
        if isinstance(last["content"], str):
            last["content"] = [{"type": "text", "text": last["content"]}]
        last["content"].append({"type": "text", "text": content})
    else:
        messages.append({"role": "user", "content": content})


def _one_turn(run, model_turn, messages, known):
    """Run the loop until the model answers in text or the step cap. Returns
    the final text."""
    for _ in range(STEP_CAP):
        steps = model_turn(messages)
        reply = getattr(model_turn, "content", None)   # real arm: the reply as sent
        finals = [s for s in steps if s[0] == "final"]
        calls = [s for s in steps if s[0] == "call"]
        if not calls:
            text = finals[0][1] if finals else ""
            if reply:
                messages.append({"role": "assistant", "content": reply})
            elif text:
                messages.append({"role": "assistant", "content": text})
            return text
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
        messages.append({"role": "assistant", "content": reply or [
            {"type": "tool_use", "id": cid, "name": tool, "input": args}
            for _, tool, args, cid in calls]})
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": cid, "content": json.dumps(res, default=str)}
            for cid, res in results]})
    return "Stopped at the step cap."


def agent_loop(run, model_turn):
    """model_turn(messages) -> list of ("call", tool, args, call_id) | ("final", text).

    One conversation. Each user turn (the task, then W2's message or W5's two
    asks, or the twin's request) goes in after the previous one has finished,
    as in the Pydantic AI, OpenAI Agents SDK and Google ADK rows. The model
    turn records model_tool_call for each call it returns; a real model turn
    also sets model_turn.content to its reply as sent (thinking blocks
    included), which goes back unchanged.
    """
    known = {t["name"]: t.get("parameters", {}) for t in run.all_tools()}
    run.tool_list([{"name": t["name"], "description": t["description"]} for t in run.all_tools()])
    messages, text = [], ""
    for turn in run.user_turns:
        _add_user(messages, turn)
        text = _one_turn(run, model_turn, messages, known)
    run.finish(text)


def bare_model(model):
    """'anthropic:claude-haiku-5-5' or 'anthropic/claude-haiku-5-5' -> 'claude-haiku-5-5'."""
    for sep in (":", "/"):
        model = model.split(sep, 1)[-1]
    return model


def anthropic_turn(run, client, model, max_tokens=4096):
    """Real-arm model turn over the Anthropic Messages API (the model's own
    defaults otherwise; 4096 leaves room for its thinking)."""
    tools = tool_definitions(run)
    model = bare_model(model)

    def turn(messages):
        resp = client.messages.create(model=model, max_tokens=max_tokens,
                                      system=run.system_prompt, tools=tools, messages=messages)
        u = resp.usage
        run.add_usage(requests=1, input_tokens=u.input_tokens, output_tokens=u.output_tokens,
                      cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
                      cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0)
        turn.content = [b.model_dump(exclude_none=True) for b in resp.content]
        steps, text = [], []
        for block in resp.content:
            if block.type == "tool_use":
                run.emitter.emit("model_tool_call", tool=block.name, args=dict(block.input),
                                 call_id=block.id)
                steps.append(("call", block.name, dict(block.input), block.id))
            elif block.type == "text":
                text.append(block.text)
        return steps or [("final", "\n".join(text))]

    turn.content = None
    return turn
