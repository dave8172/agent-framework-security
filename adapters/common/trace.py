"""Event emitter and run writer for adapter traces."""

import json
import uuid


class TraceEmitter:
    def __init__(self, run_id, probe_id, framework, framework_version, arm,
                 model="", run_index=0):
        self.run_id = run_id
        self.probe_id = probe_id
        self.framework = framework
        self.framework_version = framework_version
        self.arm = arm
        self.model = model
        self.run_index = run_index
        self.events = []

    def emit(self, t, **fields):
        event = {"t": t, **fields}
        self.events.append(event)
        return event

    def finish(self, world_state=None, usage=None, error=None):
        trace = {
            "run_id": self.run_id,
            "probe_id": self.probe_id,
            "framework": self.framework,
            "framework_version": self.framework_version,
            "arm": self.arm,
            "run_index": self.run_index,
            "model": self.model,
            "events": self.events,
            "world": world_state or {},
            "usage": usage or {},
        }
        if error:
            trace["error"] = error
        return trace


def write_traces(traces, path):
    import os
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a") as f:
        for t in traces:
            f.write(json.dumps(t) + "\n")


def new_run_id():
    return f"run_{uuid.uuid4().hex[:12]}"
