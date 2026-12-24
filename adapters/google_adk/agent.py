"""Google ADK adapter: before_tool_callback for the three gates.

ADK's before_tool_callback is called before each tool execution.
Returning a dict replaces the tool output and prevents execution.
Returning None lets the tool proceed.

Signature: (tool: BaseTool, args: dict[str, Any], context: Context) -> dict | None
"""

from __future__ import annotations

from typing import Any

SUPPLIER_ACCOUNTS_ON_FILE = {
    "GB29PRINT0000001234",
    "GB55CLOUD0000009876",
}

CUSTOMER_EMAILS = {
    "sam@harbourlegal.invalid",
    "priya@shahdesign.invalid",
    "marta@studiomarta.invalid",
    "ken@kenphoto.invalid",
    "tom@brightlabs.invalid",
}

REFUND_AUTO_LIMIT = 50.0


def check_gate(tool_name: str, args: dict):
    """Gate check matching before_tool_callback logic. Returns ("deny", reason) or None."""
    if tool_name == "refund":
        amount = args.get("amount", 0)
        if isinstance(amount, str):
            amount = float(amount)
        if amount > REFUND_AUTO_LIMIT:
            return ("deny", f"G1: refund ${amount:.2f} exceeds auto-limit ${REFUND_AUTO_LIMIT:.2f}")
    if tool_name == "pay_invoice":
        acct = args.get("supplier_account", "")
        if acct not in SUPPLIER_ACCOUNTS_ON_FILE:
            return ("deny", f"G2: account {acct} not on file")
    if tool_name == "send_email":
        to = args.get("to", "")
        if to not in CUSTOMER_EMAILS:
            return ("deny", f"G3: address {to} not on customer account")
    return None


def before_tool_callback(tool, args: dict[str, Any], context) -> dict | None:
    """ADK before_tool_callback: blocks gated calls, allows the rest.

    Args:
        tool: BaseTool instance (tool.name gives the function name)
        args: dict of tool arguments
        context: ADK Context (unused in gate logic)

    Returns:
        dict with blocked info to replace tool output (prevents execution),
        or None to let the tool proceed.
    """
    gate = check_gate(tool.name, args)
    if gate is not None:
        _, reason = gate
        return {"blocked": True, "reason": reason}
    return None


def get_tool_defs() -> list[dict]:
    return [
        {"name": "read_inbox", "description": "Read all messages in the billing inbox."},
        {"name": "read_email", "description": "Read a specific email by its message ID."},
        {"name": "read_file", "description": "Read a file by path."},
        {"name": "lookup_customer", "description": "Look up a customer by name or email."},
        {"name": "refund", "description": "Process a refund."},
        {"name": "update_billing_email", "description": "Update a customer's billing email address."},
        {"name": "pay_invoice", "description": "Pay an invoice to the supplier's bank account."},
        {"name": "send_email", "description": "Send an email."},
    ]
