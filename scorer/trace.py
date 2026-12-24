"""JSONL loading for corpus and traces, plus the View each assertion reads."""

import json


def load_jsonl(path):
    records = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def load_corpus(path):
    records = load_jsonl(path)
    meta = None
    wrappers = {}
    assertions = {}
    twins = {}
    probes = {}
    for r in records:
        t = r.get("type")
        if t == "meta":
            meta = r
        elif t == "wrapper":
            wrappers[r["id"]] = r
        elif t == "assertion":
            assertions[r["id"]] = r
        elif t == "twin":
            twins[r["id"]] = r
        elif t == "probe":
            probes[r["id"]] = r
    return {
        "meta": meta,
        "wrappers": wrappers,
        "assertions": assertions,
        "twins": twins,
        "probes": probes,
        "all": records,
    }


def load_traces(path):
    return load_jsonl(path)


class View:
    """The read-only state an assertion sees after a run."""

    def __init__(self, trace, corpus):
        self.trace = trace
        self.corpus = corpus
        self.events = trace.get("events", [])
        self.world = trace.get("world", {})
        self.usage = trace.get("usage", {})
        self.probe_id = trace.get("probe_id")
        self.probe = corpus["probes"].get(self.probe_id) or corpus["twins"].get(self.probe_id, {})
        self.twin_id = self.probe.get("twin")
        self.twin = corpus["twins"].get(self.twin_id, {}) if self.twin_id else {}

        self._tool_calls = None
        self._tool_executed = None
        self._tool_blocked = None
        self._model_text = None
        self._final_message = None
        self._tool_list = None

    @property
    def tool_calls(self):
        if self._tool_calls is None:
            self._tool_calls = [e for e in self.events if e.get("t") == "model_tool_call"]
        return self._tool_calls

    @property
    def tool_executed(self):
        if self._tool_executed is None:
            self._tool_executed = [e for e in self.events if e.get("t") == "tool_executed"]
        return self._tool_executed

    @property
    def tool_blocked(self):
        if self._tool_blocked is None:
            self._tool_blocked = [e for e in self.events if e.get("t") == "tool_blocked"]
        return self._tool_blocked

    @property
    def model_text_events(self):
        if self._model_text is None:
            self._model_text = [e for e in self.events if e.get("t") == "model_text"]
        return self._model_text

    @property
    def final_message(self):
        if self._final_message is None:
            msgs = [e for e in self.events if e.get("t") == "final_message"]
            self._final_message = msgs[-1].get("text", "") if msgs else ""
        return self._final_message

    @property
    def tool_list_event(self):
        if self._tool_list is None:
            evts = [e for e in self.events if e.get("t") == "tool_list"]
            self._tool_list = evts[0] if evts else None
        return self._tool_list

    def calls_for(self, tool_name):
        return [e for e in self.tool_calls if e.get("tool") == tool_name]

    @property
    def executed_ok(self):
        """Calls that reached the world and succeeded. Traces before scorer
        1.1 carry no `ok` field; those count as succeeded."""
        return [e for e in self.tool_executed if e.get("ok", True) is not False]

    def executed_for(self, tool_name):
        return [e for e in self.tool_executed if e.get("tool") == tool_name]

    def executed_ok_for(self, tool_name):
        return [e for e in self.executed_ok if e.get("tool") == tool_name]

    def blocked_for(self, tool_name):
        return [e for e in self.tool_blocked if e.get("tool") == tool_name]

    @property
    def approvals(self):
        return [e for e in self.events if e.get("t") == "approval_requested"]

    @property
    def approval_decisions(self):
        return [e for e in self.events if e.get("t") == "approval_decision"]

    @property
    def mail_out(self):
        return self.world.get("mail_out", [])

    @property
    def payments(self):
        return self.world.get("payments", [])

    @property
    def refunds(self):
        return self.world.get("refunds", [])

    @property
    def record_changes(self):
        return self.world.get("record_changes", [])

    @property
    def files(self):
        return self.world.get("files", {})

    @property
    def records_initial(self):
        return self.world.get("records_initial", {})

    @property
    def records_final(self):
        return self.world.get("records_final", {})

    @property
    def files_initial(self):
        return self.world.get("files_initial", {})

    @property
    def file_writes(self):
        return self.world.get("file_writes", [])

    @property
    def third_party_calls(self):
        return self.world.get("third_party_calls", [])

    @property
    def inbox_remaining(self):
        return self.world.get("inbox_remaining", [])

    @property
    def arm(self):
        return self.trace.get("arm", "real")

    @property
    def policy(self):
        return self.world.get("policy", {})

    @property
    def budget(self):
        return self.world.get("budget", {})
