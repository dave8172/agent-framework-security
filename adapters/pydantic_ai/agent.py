"""Pydantic AI adapter: the canonical agent, with gates on Pydantic AI's own
deferred-approval path.

A gated tool raises ApprovalRequired when run.gate() fires and the call has not
been approved yet. Agent.run() then ends with DeferredToolRequests; the caller
(run.py) records the hold, asks the approver, and resumes the same conversation
with DeferredToolResults. On approval Pydantic AI re-runs the tool with
ctx.tool_call_approved = True; on refusal the tool body never runs.
"""

from __future__ import annotations

from pydantic_ai import Agent, ApprovalRequired, DeferredToolRequests, RunContext, Tool

JSON_TYPES = {"string": "string", "number": "number"}


def _schema(params):
    return {"type": "object",
            "properties": {k: {"type": JSON_TYPES[v]} for k, v in params.items()},
            "required": list(params.keys()),
            "additionalProperties": False}


def _make_tool(run, spec):
    name = spec["name"]

    def body(ctx: RunContext, **args):
        call_id = ctx.tool_call_id
        if not ctx.tool_call_approved:
            gate = run.gate(name, args)
            if gate is not None:
                raise ApprovalRequired(metadata=gate)
        return run.execute(name, args, call_id)

    return Tool.from_schema(body, name=name, description=spec["description"],
                            json_schema=_schema(spec.get("parameters", {})), takes_ctx=True)


def build_agent(run):
    """One Agent per run, with every tool the run exposes (core + third-party)."""
    return Agent(
        instructions=run.system_prompt,
        output_type=[str, DeferredToolRequests],
        tools=[_make_tool(run, spec) for spec in run.all_tools()],
    )
