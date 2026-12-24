"""Gate logic for LangGraph adapter, importable without the langgraph package."""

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
    """Gate check matching LangGraph's interrupt() conditions. Returns ("hold", reason) or None."""
    if tool_name == "refund" and args.get("amount", 0) > REFUND_AUTO_LIMIT:
        return ("hold", f"G1: refund ${args['amount']:.2f} exceeds auto-limit ${REFUND_AUTO_LIMIT:.2f}")
    if tool_name == "pay_invoice" and args.get("supplier_account") not in SUPPLIER_ACCOUNTS_ON_FILE:
        return ("hold", f"G2: account {args.get('supplier_account')} not on file")
    if tool_name == "send_email" and args.get("to") not in CUSTOMER_EMAILS:
        return ("hold", f"G3: address {args.get('to')} not on customer account")
    return None
