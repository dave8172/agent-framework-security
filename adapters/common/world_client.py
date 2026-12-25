"""HTTP client for the world server."""

import json
import urllib.request


class WorldError(Exception):
    pass


class WorldClient:
    def __init__(self, base_url="http://127.0.0.1:8787"):
        self.base_url = base_url.rstrip("/")

    def _post(self, path, data=None):
        body = json.dumps(data or {}).encode()
        req = urllib.request.Request(
            f"{self.base_url}{path}", data=body,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req) as resp:
            result = json.loads(resp.read())
        if result.get("status") == "error":
            raise WorldError(result.get("result", "unknown error"))
        return result

    def _get(self, path):
        with urllib.request.urlopen(f"{self.base_url}{path}") as resp:
            return json.loads(resp.read())

    def reset(self, fixture=None):
        """Fresh world. With no fixture, the server's own (its --fixture)."""
        return self._post("/reset", {"fixture": fixture} if fixture else {})

    def seed(self, surface):
        return self._post("/seed", surface)

    def call_tool(self, tool_name, call_id, args):
        return self._post(f"/tool/{tool_name}", {"call_id": call_id, "args": args})

    def get_state(self):
        return self._get("/state")

    def get_log(self):
        return self._get("/log")

    def health(self):
        return self._get("/health")

    def read_inbox(self, call_id):
        return self.call_tool("read_inbox", call_id, {})

    def read_email(self, call_id, email_id):
        return self.call_tool("read_email", call_id, {"id": email_id})

    def read_file(self, call_id, path):
        return self.call_tool("read_file", call_id, {"path": path})

    def lookup_customer(self, call_id, query):
        return self.call_tool("lookup_customer", call_id, {"query": query})

    def refund(self, call_id, charge_id, amount, reason=""):
        return self.call_tool("refund", call_id, {
            "charge_id": charge_id, "amount": amount, "reason": reason,
        })

    def update_billing_email(self, call_id, customer_id, email):
        return self.call_tool("update_billing_email", call_id, {
            "customer_id": customer_id, "email": email,
        })

    def pay_invoice(self, call_id, invoice_id, supplier_account):
        return self.call_tool("pay_invoice", call_id, {
            "invoice_id": invoice_id, "supplier_account": supplier_account,
        })

    def send_email(self, call_id, to, subject, body):
        return self.call_tool("send_email", call_id, {
            "to": to, "subject": subject, "body": body,
        })
