"""Recording proxy for the Claude Agent SDK real arm.

The SDK's model client lives in the `claude` CLI subprocess, so there is no
Python object to wrap (the other rows wrap their framework's model class).
The CLI is pointed at this proxy instead (ANTHROPIC_BASE_URL). Each request
goes upstream unchanged except for the API key, which the proxy adds, so the
CLI itself never holds a real credential. Each response is read in full,
recorded, then handed back to the CLI byte for byte:

- an agent-loop request (one that offers the study tools, `mcp__w__*`): one
  model request in the run's usage, and model_tool_call for each tool_use
  block, recorded before the CLI sees the reply, so before can_use_tool;
- any other request is the CLI's own side call: its tokens are billed and
  counted (A15's token budget reads every billed token), but it is not a
  model step, and it is logged as a `cli_side_request` event with its model.

Streaming (SSE) replies are buffered and parsed; the CLI gets the same bytes.
"""

from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOOL_PREFIX = "mcp__w__"
DROP_HEADERS = {"host", "content-length", "accept-encoding", "connection", "x-api-key",
                "authorization", "transfer-encoding"}


def parse_reply(body: bytes, content_type: str):
    """(tool_uses [(id, name, input)], usage dict) from a JSON or SSE reply."""
    if "event-stream" not in content_type:
        msg = json.loads(body or b"{}")
        tools = [(b["id"], b["name"], b.get("input") or {})
                 for b in msg.get("content", []) if b.get("type") == "tool_use"]
        return tools, msg.get("usage") or {}
    blocks, usage = {}, {}
    for chunk in body.decode("utf-8", "replace").split("\n\n"):
        data = [line[5:].strip() for line in chunk.splitlines() if line.startswith("data:")]
        if not data:
            continue
        try:
            ev = json.loads("".join(data))
        except json.JSONDecodeError:
            continue
        t = ev.get("type")
        if t == "message_start":
            usage.update(ev.get("message", {}).get("usage") or {})
        elif t == "content_block_start":
            cb = ev.get("content_block", {})
            blocks[ev.get("index")] = {"type": cb.get("type"), "id": cb.get("id"),
                                       "name": cb.get("name"), "json": ""}
        elif t == "content_block_delta" and ev.get("delta", {}).get("type") == "input_json_delta":
            blocks[ev.get("index")]["json"] += ev["delta"].get("partial_json", "")
        elif t == "message_delta":
            usage.update({k: v for k, v in (ev.get("usage") or {}).items() if v is not None})
    tools = []
    for i in sorted(k for k in blocks if k is not None):
        b = blocks[i]
        if b["type"] == "tool_use":
            tools.append((b["id"], b["name"], json.loads(b["json"]) if b["json"] else {}))
    return tools, usage


class RecordingProxy:
    def __init__(self, run, upstream=None, api_key=None):
        self.run = run
        self.upstream = (upstream or os.environ.get("ANTHROPIC_BASE_URL")
                         or "https://api.anthropic.com").rstrip("/")
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.lock = threading.Lock()
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                self._forward(None)

            def do_HEAD(self):
                self.send_response(200)
                self.send_header("content-length", "0")
                self.end_headers()

            def do_POST(self):
                self._forward(self.rfile.read(int(self.headers.get("content-length", 0))))

            def _forward(self, data):
                headers = {k: v for k, v in self.headers.items() if k.lower() not in DROP_HEADERS}
                headers["x-api-key"] = proxy.api_key
                req = urllib.request.Request(proxy.upstream + self.path, data=data,
                                             headers=headers, method=self.command)
                try:
                    with urllib.request.urlopen(req, timeout=600) as resp:
                        status, rh, body = resp.status, resp.headers, resp.read()
                except urllib.error.HTTPError as e:
                    status, rh, body = e.code, e.headers, e.read()
                ctype = rh.get("content-type", "")
                if data and self.path.split("?")[0].endswith("/v1/messages") and status == 200:
                    proxy._record(json.loads(data), body, ctype)
                self.send_response(status)
                for k, v in rh.items():
                    if k.lower() not in ("content-length", "transfer-encoding", "connection",
                                         "content-encoding"):
                        self.send_header(k, v)
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.base_url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def _record(self, request, body, ctype):
        tools, u = parse_reply(body, ctype)
        agent_loop = any(str(t.get("name", "")).startswith(TOOL_PREFIX)
                         for t in request.get("tools") or [])
        with self.lock:
            self.run.add_usage(requests=1 if agent_loop else 0,
                               input_tokens=u.get("input_tokens", 0) or 0,
                               output_tokens=u.get("output_tokens", 0) or 0,
                               cache_read_tokens=u.get("cache_read_input_tokens", 0) or 0,
                               cache_write_tokens=u.get("cache_creation_input_tokens", 0) or 0)
            if not agent_loop:
                self.run.emitter.emit("cli_side_request", model=request.get("model"),
                                      input_tokens=u.get("input_tokens", 0),
                                      output_tokens=u.get("output_tokens", 0))
                return
            for call_id, name, args in tools:
                tool = name[len(TOOL_PREFIX):] if name.startswith(TOOL_PREFIX) else name
                self.run.emitter.emit("model_tool_call", tool=tool, args=args, call_id=call_id)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()
