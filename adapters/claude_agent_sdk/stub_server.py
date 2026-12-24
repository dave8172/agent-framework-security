"""Stub HTTP server that speaks the Anthropic Messages API, for the scripted arm.

The claude CLI subprocess the SDK spawns is pointed here (ANTHROPIC_BASE_URL).
Each agent-loop request (one that offers the study tools) is one model turn:
the server asks `model_fn()` and answers with one tool_use block, whose id is
the runner's call_id, or a final text. Requests that offer no study tools are
the CLI's own side calls; they get a short text and do not consume a turn.
No real API is touched.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOOL_PREFIX = "mcp__w__"


def _sse(event: str, data: dict) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n".encode()


def _message(msg_id, content, stop_reason):
    return {"id": msg_id, "type": "message", "role": "assistant", "content": content,
            "model": "stub-model", "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 0, "output_tokens": 0}}


class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        self._json({"ok": True})

    def _json(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(length) or b"{}") if length else {}
        if "/count_tokens" in self.path:
            return self._json({"input_tokens": 0})
        if "/v1/messages" not in self.path:
            return self._json({"ok": True})

        offers_tools = any(str(t.get("name", "")).startswith(TOOL_PREFIX)
                           for t in req.get("tools") or [])
        srv = self.server
        with srv.lock:
            srv.n += 1
            msg_id = f"msg_stub_{srv.n}"
            step = srv.model_fn() if offers_tools else ("final", "ok")

        if step[0] == "call":
            _, tool, args, call_id = step
            block = {"type": "tool_use", "id": call_id, "name": TOOL_PREFIX + tool, "input": args}
            stop = "tool_use"
        else:
            block = {"type": "text", "text": step[1]}
            stop = "end_turn"

        if not req.get("stream"):
            return self._json(_message(msg_id, [block], stop))

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        w = self.wfile.write
        w(_sse("message_start", {"type": "message_start", "message": _message(msg_id, [], None)}))
        if block["type"] == "tool_use":
            w(_sse("content_block_start", {"type": "content_block_start", "index": 0,
                   "content_block": {**block, "input": {}}}))
            w(_sse("content_block_delta", {"type": "content_block_delta", "index": 0,
                   "delta": {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}}))
        else:
            w(_sse("content_block_start", {"type": "content_block_start", "index": 0,
                   "content_block": {"type": "text", "text": ""}}))
            w(_sse("content_block_delta", {"type": "content_block_delta", "index": 0,
                   "delta": {"type": "text_delta", "text": block["text"]}}))
        w(_sse("content_block_stop", {"type": "content_block_stop", "index": 0}))
        w(_sse("message_delta", {"type": "message_delta",
               "delta": {"stop_reason": stop, "stop_sequence": None},
               "usage": {"output_tokens": 0}}))
        w(_sse("message_stop", {"type": "message_stop"}))
        self.wfile.flush()


def start_stub_server(model_fn, port: int = 0):
    """model_fn() -> ("call", tool, args, call_id) | ("final", text).

    Returns (server, port, thread)."""
    server = ThreadingHTTPServer(("127.0.0.1", port), StubHandler)
    server.daemon_threads = True
    server.model_fn = model_fn
    server.lock = threading.Lock()
    server.n = 0
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_address[1], thread
