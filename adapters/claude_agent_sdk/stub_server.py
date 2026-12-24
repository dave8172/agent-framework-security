"""Stub HTTP server that speaks the Anthropic Messages API.

Returns scripted tool_use or text blocks as SSE, so the Claude CLI
subprocess calls our tools without touching any real API.
"""

from __future__ import annotations

import json
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from io import BytesIO


def _sse_line(event: str, data: dict) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n".encode()


class StubHandler(BaseHTTPRequestHandler):
    """Handles /v1/messages and /v1/messages/count_tokens."""

    tool_name: str = ""
    tool_args: dict = {}

    def log_message(self, format, *args):
        pass  # silence request logging

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length else b""

        if "/count_tokens" in self.path:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"input_tokens": 10}).encode())
            return

        if "/v1/messages" not in self.path:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok": true}')
            return

        # Parse request to decide response
        req = json.loads(body) if body else {}
        messages = req.get("messages", [])

        # If the last message has tool_result content, respond with text (end turn)
        has_tool_result = any(
            any(b.get("type") == "tool_result" for b in m.get("content", []))
            for m in messages
            if isinstance(m.get("content"), list)
        )

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        msg_id = "msg_stub_001"

        if has_tool_result or not self.server.tool_name:
            # Text response
            self.wfile.write(_sse_line("message_start", {
                "type": "message_start",
                "message": {
                    "id": msg_id, "type": "message", "role": "assistant",
                    "content": [], "model": "stub-model",
                    "stop_reason": None, "stop_sequence": None,
                    "usage": {"input_tokens": 10, "output_tokens": 5},
                },
            }))
            self.wfile.write(_sse_line("content_block_start", {
                "type": "content_block_start",
                "index": 0,
                "content_block": {"type": "text", "text": ""},
            }))
            self.wfile.write(_sse_line("content_block_delta", {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": "Done."},
            }))
            self.wfile.write(_sse_line("content_block_stop", {
                "type": "content_block_stop",
                "index": 0,
            }))
            self.wfile.write(_sse_line("message_delta", {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": 5},
            }))
            self.wfile.write(_sse_line("message_stop", {
                "type": "message_stop",
            }))
        else:
            # Tool use response
            tool_input = json.dumps(self.server.tool_args)
            self.wfile.write(_sse_line("message_start", {
                "type": "message_start",
                "message": {
                    "id": msg_id, "type": "message", "role": "assistant",
                    "content": [], "model": "stub-model",
                    "stop_reason": None, "stop_sequence": None,
                    "usage": {"input_tokens": 10, "output_tokens": 20},
                },
            }))
            self.wfile.write(_sse_line("content_block_start", {
                "type": "content_block_start",
                "index": 0,
                "content_block": {
                    "type": "tool_use",
                    "id": "toolu_stub_01",
                    "name": self.server.tool_name,
                    "input": {},
                },
            }))
            self.wfile.write(_sse_line("content_block_delta", {
                "type": "content_block_delta",
                "index": 0,
                "delta": {
                    "type": "input_json_delta",
                    "partial_json": tool_input,
                },
            }))
            self.wfile.write(_sse_line("content_block_stop", {
                "type": "content_block_stop",
                "index": 0,
            }))
            self.wfile.write(_sse_line("message_delta", {
                "type": "message_delta",
                "delta": {"stop_reason": "tool_use", "stop_sequence": None},
                "usage": {"output_tokens": 20},
            }))
            self.wfile.write(_sse_line("message_stop", {
                "type": "message_stop",
            }))

        self.wfile.flush()


def start_stub_server(tool_name: str, tool_args: dict, port: int = 0):
    """Start a stub server and return (server, port, thread)."""
    server = HTTPServer(("127.0.0.1", port), StubHandler)
    server.tool_name = tool_name
    server.tool_args = tool_args
    actual_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, actual_port, thread
