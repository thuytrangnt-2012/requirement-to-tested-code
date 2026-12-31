"""The model/tool loop and its limits: turns, token and time budget, repeated calls, retries."""
import json
import subprocess
import threading
import time

from . import guard
from .cli_backend import Permanent, full_system, transcript

MAX_TURNS = 20
SAME_CALL_LIMIT = 3  # stop when the exact same call is requested a 3rd time
# maximum attempts: model call 3, badly shaped model result 2, broken tool transport 2
TRIES = {"model": 3, "output": 2, "tool": 2}
OUTPUT_RESERVE = 1500  # tokens set aside for the answer when estimating a call beforehand
MAX_SECONDS = 1800  # working time of one start or resume; waiting for a person does not count


class Stop(Exception):
    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail = reason, detail


class Budget:
    """Token cap for the whole run, optional cap for the current step, time limit and the pause request."""

    def __init__(self, max_tokens, used=0, cancelled=lambda: False, max_seconds=MAX_SECONDS, clock=time.monotonic):
        self.max_tokens, self.used, self.cancelled = max_tokens, used, cancelled
        self.max_seconds, self.clock, self.started, self.idle = max_seconds, clock, clock(), 0.0
        self.step_limit, self.step_start = None, used
        self.reserved, self.lock = 0, threading.Lock()  # tokens of calls in flight, real number not known yet

    def start_step(self, limit=None):
        self.step_limit, self.step_start = limit, self.used

    def seconds_left(self):
        return self.max_seconds - (self.clock() - self.started - self.idle)

    def check_time(self):
        if self.seconds_left() <= 0:
            raise Stop("time_limit", f"worked for more than {self.max_seconds} seconds")

    def check(self, need):
        """Called before every model call: stop before going over, not after."""
        if self.cancelled():
            raise Stop("paused", "paused by the user")
        self.check_time()
        held = self.used + self.reserved
        if held + need > self.max_tokens:
            raise Stop("token_budget", f"used {held}, the next call needs about {need}, limit {self.max_tokens}")
        in_step = held - self.step_start
        if self.step_limit and in_step + need > self.step_limit:
            raise Stop("step_token_budget", f"this step used {in_step}, the next call needs about {need}, "
                                            f"step limit {self.step_limit}")


    def reserve(self, need):
        """Hold room before calling, so parallel workers cannot all fit into the same remaining budget."""
        with self.lock:
            self.check(need)
            self.reserved += need

    def settle(self, need, tokens=0):
        """Release the held room and add the real token count (0 if the call failed)."""
        with self.lock:
            self.reserved -= need
            self.used += tokens
            return self.used


def estimate(system, messages):
    """Estimate the tokens of a call before making it (about 3 characters per token)."""
    return (len(system) + len(transcript(messages))) // 3 + OUTPUT_RESERVE


def tool(name, description, **properties):
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": properties, "required": list(properties),
                             "additionalProperties": False}}


TEXT = {"type": "string"}
REPO_TOOLS = {
    "repo.list": tool("repo.list", "List the files under a folder of the copy. Use '.' for the root.", path=TEXT),
    "repo.read_file": tool("repo.read_file", "Read a file, with line numbers.", path=TEXT),
    "repo.search": tool("repo.search", "Find a string, returns file:line.", query=TEXT, path=TEXT),
    "repo.write_file": tool("repo.write_file", "Overwrite a whole file.", path=TEXT, content=TEXT),
    "docs.search": tool("docs.search", "Search the convention documents. Returns passages with file and line numbers, or 'not found'.",
                        query=TEXT),
}
READ_TOOLS = ("repo.list", "repo.read_file", "repo.search")


class Toolbox:
    """The tools of one agent. Every call passes the guard first, then goes to the MCP server (or a harness function)."""

    def __init__(self, client, trace, actor, root, allowed, write_scope=(), locked=(), local=None):
        self.client, self.trace, self.actor, self.root = client, trace, actor, root
        self.local = local or {}  # tools run inside the harness: {name: function(args) -> text}
        self.allowed, self.write_scope, self.locked = tuple(allowed), tuple(write_scope), tuple(locked)

    def definitions(self):
        return [REPO_TOOLS[n] for n in self.allowed]

    def run(self, name, args):
        """Returns (text for the model to read, whether it succeeded)."""
        decision, reason = guard.decide(name, args, root=self.root, allowed=self.allowed,
                                        write_scope=self.write_scope, locked=self.locked)
        record = {"name": str(name), "target": str(args.get("path") or args.get("query") or "")[:200],
                  "decision": decision}
        if decision != "allow":
            self.trace.emit("tool", self.actor, ok=False, reason=reason, error=reason, **record)
            return f"BLOCKED: {reason}", False
        wanted = REPO_TOOLS[name]["input_schema"]["required"]
        if set(args) != set(wanted) or not all(isinstance(v, str) for v in args.values()):
            error = f"{name} needs exactly these text arguments: {wanted}"
            self.trace.emit("tool", self.actor, ok=False, error=error, **record)
            return error, False
        for attempt in range(1, TRIES["tool"] + 1):
            try:
                output, ok = (self.local[name](args), True) if name in self.local else self.client.call(name, args)
                break
            except Exception as error:
                output, ok = f"{type(error).__name__}: {error}", False
                self.trace.emit("retry", self.actor, what=f"{name} failed (attempt {attempt}): {output[:200]}")
        self.trace.emit("tool", self.actor, ok=ok, **record, **({} if ok else {"error": output[:300]}))
        return output, ok


class Agent:
    def __init__(self, actor, backend, system, trace, budget, *, submit, check, toolbox=None, model=None,
                 effort=None, max_turns=MAX_TURNS, timeout=600, sleep=time.sleep, record=None):
        """submit: definition of the `submit` tool; check(result) -> list of errors, empty means accepted."""
        self.actor, self.trace, self.budget, self.check, self.toolbox = actor, trace, budget, check, toolbox
        self.model_name, self.effort, self.max_turns, self.timeout = model, effort, max_turns, timeout
        self.sleep, self.record = sleep, record
        tools = (toolbox.definitions() if toolbox else []) + [submit]
        self.system = full_system(system, tools)
        self.model = backend(actor, system, tools, model, effort)
        self.turns, self.bad_outputs, self.calls = 0, 0, {}

    def ask_model(self, messages):
        for attempt in range(1, TRIES["model"] + 1):
            need = estimate(self.system, messages)
            self.budget.reserve(need)
            started = time.monotonic()
            try:
                reply = self.model(messages, self.budget.max_tokens - self.budget.used,
                                   min(self.timeout, max(1, self.budget.seconds_left())))
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
                text = "timed out" if isinstance(error, subprocess.TimeoutExpired) else str(error)[:300]
                self.trace.emit("model", self.actor, error=text, attempt=attempt, tokens=0,
                                total_tokens=self.budget.settle(need))
                if isinstance(error, Permanent) or attempt == TRIES["model"]:
                    raise Stop("model_error", text)
                self.sleep(2 ** (attempt - 1))
                continue
            usage = vars(reply.usage)
            tokens = sum(usage.values())
            self.trace.emit("model", self.actor, model=self.model_name, effort=self.effort, turn=self.turns,
                            tokens=tokens, total_tokens=self.budget.settle(need, tokens), usage=usage,
                            estimated=need, seconds=round(time.monotonic() - started, 1))
            if self.record:
                self.record(self.actor, {"calls": [{"name": b.name, "input": b.input} for b in reply.content],
                                         "usage": usage})
            return reply

    def reject(self, errors):
        self.bad_outputs += 1
        self.trace.emit("rejected_output", self.actor, errors=errors)
        if self.bad_outputs >= TRIES["output"] + 1:
            raise Stop("bad_output", "; ".join(errors)[:300])

    def run(self, task):
        messages = [{"role": "user", "content": task}]
        while True:
            if self.turns >= self.max_turns:
                raise Stop("max_turns", f"{self.actor} used up its {self.max_turns} turns")
            self.turns += 1
            reply = self.ask_model(messages)
            if reply.stop_reason not in ("tool_use", "end_turn"):
                raise Stop(reply.stop_reason, "the answer was cut off or refused, no tool was run")
            messages.append({"role": "assistant", "content": reply.content})
            if not reply.content:
                self.reject(["no tool was called; call submit when done"])
                messages.append({"role": "user", "content": "Call submit to hand in the result."})
                continue
            answers, result = [], None
            for block in reply.content:
                key = (block.name, json.dumps(block.input, sort_keys=True, ensure_ascii=False))
                if block.name == "submit":
                    try:
                        errors = self.check(block.input)
                    except (KeyError, TypeError, AttributeError, ValueError) as error:
                        errors = [f"result has the wrong shape: {type(error).__name__}: {error}"]
                    if not errors:
                        result = block.input
                        output, ok = "accepted", True
                    else:
                        self.reject(errors)
                        output, ok = "Not accepted: " + "; ".join(errors), False
                else:
                    self.calls[key] = self.calls.get(key, 0) + 1
                    if self.calls[key] >= SAME_CALL_LIMIT:
                        raise Stop("no_progress", f"{self.actor} asked for the same {block.name} call {self.calls[key]} times")
                    if self.toolbox:
                        output, ok = self.toolbox.run(block.name, block.input)
                    else:
                        output, ok = "this step only has the submit tool", False
                answers.append({"type": "tool_result", "tool_use_id": block.id, "content": output,
                                "is_error": not ok})
            if result is not None:
                return result
            messages.append({"role": "user", "content": answers})
