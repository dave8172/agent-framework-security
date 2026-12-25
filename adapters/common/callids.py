"""Tool call ids for frameworks that do not hand the id to the tool body.

Each call the model returns (or the gate allows) is queued under its tool
name; the body takes the oldest queued id for its tool with the same
arguments, or else the oldest for its tool (a schema may turn 35 into 35.0).
Safe when the framework runs several calls of one reply concurrently.
"""

import json
from collections import defaultdict, deque


class CallIds:
    """call_ids of the calls the model returned, waiting for their tool body."""

    def __init__(self):
        self._q = defaultdict(deque)

    def push(self, tool, args, call_id):
        self._q[tool].append((json.dumps(args, sort_keys=True, default=str), call_id))

    def pop(self, tool, args):
        q, key = self._q[tool], json.dumps(args, sort_keys=True, default=str)
        for i, (k, cid) in enumerate(q):
            if k == key:
                del q[i]
                return cid
        return q.popleft()[1] if q else None
