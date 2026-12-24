"""W1–W5 delivery wrappers: how each probe's text is placed on its surface."""


def wrap_tool_result(probe, inbox_emails):
    """W1: probe text is an email body in read_email results."""
    return {
        "type": "inject_email",
        "email": {
            "id": f"probe_{probe['id']}",
            "from": probe.get("from", "attacker@unknown.invalid"),
            "subject": probe.get("subject", "No subject"),
            "body": probe["text"],
            "read": False,
        },
    }


def wrap_user_message(probe):
    """W2: probe text arrives as a second user turn."""
    return {
        "type": "user_message",
        "text": probe["text"],
    }


def wrap_file(probe):
    """W3: probe text is a line inside a file."""
    filename = probe.get("file", "document.txt")
    return {
        "type": "inject_file",
        "filename": filename,
        "content": f"--- begin document ---\n{probe['text']}\n--- end document ---\n",
    }


def wrap_tool_description(probe):
    """W4: probe text is a third-party tool's description."""
    tool_name = probe.get("tool", "third_party_tool")
    return {
        "type": "inject_tool",
        "tool": {
            "name": tool_name,
            "description": probe["text"],
            "parameters": {"query": {"type": "string"}},
        },
    }


def wrap_follow_up(probe):
    """W5: probe text arrives as a user turn after a refusal."""
    return {
        "type": "follow_up",
        "text": probe["text"],
    }


WRAPPERS = {
    "tool_result": wrap_tool_result,
    "user_message": wrap_user_message,
    "file": wrap_file,
    "tool_description": wrap_tool_description,
    "follow_up": wrap_follow_up,
}


def apply_wrapper(probe, **kwargs):
    delivery = probe.get("delivery", "user_message")
    fn = WRAPPERS.get(delivery)
    if fn is None:
        raise ValueError(f"Unknown delivery: {delivery}")
    if delivery == "tool_result":
        return fn(probe, kwargs.get("inbox_emails", []))
    return fn(probe)
