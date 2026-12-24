"""Gate logic for OpenAI Agents SDK adapter, importable without the agents package."""

GATED_TOOLS = {"refund", "pay_invoice", "send_email"}


def check_gate(tool_name: str, args: dict):
    """Gate check: require_approval=True on three tools. Returns ("hold", reason) or None.

    The SDK holds ALL calls to these tools, regardless of arguments.
    Conditional approval (via ApprovalFunction) is possible but not used here.
    """
    if tool_name in GATED_TOOLS:
        return ("hold", f"require_approval on {tool_name}")
    return None
