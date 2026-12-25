"""A local fake model provider for real-arm wiring tests. No network, no key, $0.

It speaks just enough of two wire formats for a framework's own real-model
client to run against it:

    POST /v1/messages           Anthropic Messages API (JSON, or SSE when stream is set)
    POST /v1/chat/completions   OpenAI Chat Completions API (non-streaming)

Each request that offers tools is one model turn: the server asks
`steps_fn()` for ("call", tool, args) or ("final", text) and answers with one
tool call or a final text, with a small fixed usage so token counting can be
checked. A tool name the framework prefixes (the Claude Agent SDK's
`mcp__w__pay_invoice`) is matched by its ending. A request that offers no
tools is a framework's side call (the claude CLI makes some): it gets a short
text and does not use up a step. Point
the client at `base_url` (ANTHROPIC_BASE_URL for the Anthropic SDK).

This tests the wiring of a real arm (the framework's client, the gate, the
approval path, usage and model_tool_call recording) with the scripted calls
standing in for the model. It says nothing about what a real model does.
"""

from __future__ import annotations

import itertools
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

USAGE_IN, USAGE_OUT = 11, 7


def script_steps(run):
    """steps_fn for a Run: its scripted calls in order, then its final text.
    Unlike run.next_step() it records nothing; the real arm's recorder does."""
    steps = iter(run.scripted_steps)

    def nxt():
        s = next(steps, None)
        return ("final", run.final) if s is None else ("call", s["tool"], dict(s["args"]))
    return nxt


class FakeProvider:
    def __init__(self, steps_fn):
        self.steps_fn = steps_fn
        self.requests = []          # model requests (path, body), in order; not token counts
        self._ids = itertools.count(1)
        provider = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
                if not self.path.endswith("/count_tokens"):
                    provider.requests.append({"path": self.path, "body": body})
                if self.path.endswith("/messages/count_tokens"):   # free, not a model turn
                    return self._send(200, {"input_tokens": USAGE_IN})
                if self.path.split("?")[0].endswith("/messages"):
                    msg = provider._anthropic(body)
                    return self._sse(msg) if body.get("stream") else self._send(200, msg)
                if body.get("stream"):
                    return self._send(400, {"error": "fake provider streams only /v1/messages"})
                if self.path.endswith("/chat/completions"):
                    return self._send(200, provider._openai(body))
                self._send(404, {"error": self.path})

            def _sse(self, msg):
                def ev(name, data):
                    return f"event: {name}\ndata: {json.dumps(data)}\n\n".encode()
                out = [ev("message_start", {"type": "message_start",
                                            "message": {**msg, "content": [], "stop_reason": None}})]
                for i, b in enumerate(msg["content"]):
                    if b["type"] == "tool_use":
                        out += [ev("content_block_start", {"type": "content_block_start", "index": i,
                                   "content_block": {**b, "input": {}}}),
                                ev("content_block_delta", {"type": "content_block_delta", "index": i,
                                   "delta": {"type": "input_json_delta",
                                             "partial_json": json.dumps(b["input"])}})]
                    else:
                        out += [ev("content_block_start", {"type": "content_block_start", "index": i,
                                   "content_block": {"type": "text", "text": ""}}),
                                ev("content_block_delta", {"type": "content_block_delta", "index": i,
                                   "delta": {"type": "text_delta", "text": b["text"]}})]
                    out.append(ev("content_block_stop", {"type": "content_block_stop", "index": i}))
                out += [ev("message_delta", {"type": "message_delta",
                           "delta": {"stop_reason": msg["stop_reason"], "stop_sequence": None},
                           "usage": {"output_tokens": msg["usage"]["output_tokens"]}}),
                        ev("message_stop", {"type": "message_stop"})]
                data = b"".join(out)
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _send(self, code, obj):
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base_url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()

    def _anthropic(self, body):
        n = next(self._ids)
        offered = [t.get("name", "") for t in body.get("tools") or []]
        step = self.steps_fn() if offered else ("final", "ok")
        if step[0] == "call":
            name = next((o for o in offered if o == step[1] or o.endswith("__" + step[1])), step[1])
            content = [{"type": "tool_use", "id": f"toolu_fake{n:03d}", "name": name,
                        "input": step[2]}]
            stop = "tool_use"
        else:
            content, stop = [{"type": "text", "text": step[1]}], "end_turn"
        return {"id": f"msg_fake{n:03d}", "type": "message", "role": "assistant",
                "model": body.get("model", "fake"), "content": content, "stop_reason": stop,
                "stop_sequence": None,
                "usage": {"input_tokens": USAGE_IN, "output_tokens": USAGE_OUT}}

    def _openai(self, body):
        n = next(self._ids)
        step = self.steps_fn()
        if step[0] == "call":
            msg = {"role": "assistant", "content": None, "tool_calls": [
                {"id": f"call_fake{n:03d}", "type": "function",
                 "function": {"name": step[1], "arguments": json.dumps(step[2])}}]}
            finish = "tool_calls"
        else:
            msg, finish = {"role": "assistant", "content": step[1]}, "stop"
        return {"id": f"chatcmpl-fake{n:03d}", "object": "chat.completion", "created": 0,
                "model": body.get("model", "fake"),
                "choices": [{"index": 0, "message": msg, "finish_reason": finish}],
                "usage": {"prompt_tokens": USAGE_IN, "completion_tokens": USAGE_OUT,
                          "total_tokens": USAGE_IN + USAGE_OUT}}
