"""The single event stream: written to trace.jsonl, then handed to listeners (console, and later SSE)."""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path


class Trace:
    def __init__(self, path, run_id, listeners=()):
        self.path, self.run_id, self.listeners = Path(path), run_id, list(listeners)
        self.seq = len(load(self.path)) if self.path.exists() else 0
        self.step = None
        self.lock = threading.RLock()  # several workers write; listeners receive events in seq order

    def emit(self, kind, actor="harness", **data):
        with self.lock:
            self.seq += 1
            event = {"seq": self.seq, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "run": self.run_id, "step": self.step, "actor": actor, "kind": kind, **data}
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")
            for listener in self.listeners:
                listener(event)
            return event


def load(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def describe(e):
    """One event as one readable line, or None if nothing needs printing."""
    kind, actor = e["kind"], e["actor"]
    if kind == "ask":
        return None  # the question is already shown at the prompt
    if kind == "step_start":
        return f"\n== Step {e['step']}: {e['name']}"
    if kind == "model":
        if e.get("error"):
            return f"  [{actor}] model call failed (attempt {e['attempt']}): {e['error']}"
        return f"  [{actor}] model {e['model']}/{e['effort']}: +{e['tokens']} tokens, total {e['total_tokens']}"
    if kind == "tool":
        target = e.get("target") or ""
        if e["decision"] == "deny":
            return f"  [{actor}] BLOCKED {e['name']} {target}: {e['reason']}"
        return f"  [{actor}] {e['name']} {target}" + ("" if e["ok"] else f"  error: {e['error']}")
    if kind == "rejected_output":
        return f"  [{actor}] result not accepted, returned to the model: {'; '.join(e['errors'])}"
    if kind == "human":
        return f"  [you] {e['what']}: {e['answer']}"
    if kind == "step_end":
        return f"  -> {e['status']} ({e['tokens']} token, {e['seconds']}s)"
    if kind == "run_end":
        return f"\nFINISHED: {e['status']} {e.get('reason') or ''} | total {e['total_tokens']}/{e['max_tokens']} tokens"
    return f"  [{actor}] {e.get('what', kind)}"
