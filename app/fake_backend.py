"""Replay recorded model answers, so tests cost no tokens.

Fixture file: {"<agent name>": [{"calls": [...], "usage": {...}}, ...]}. Each agent has its own queue.
"""
import itertools
import json
from pathlib import Path
from types import SimpleNamespace as NS

from .cli_backend import USAGE_KEYS, Permanent

DEFAULT_USAGE = {"input_tokens": 1000, "output_tokens": 200}


def replay(source):
    """source: a dict, a JSON file, or the replies.jsonl of a real run.

    Returns backend(actor, system, tools, model, effort).
    """
    if isinstance(source, dict):
        data = source
    elif str(source).endswith(".jsonl"):
        data = {}
        for line in Path(source).read_text(encoding="utf-8").splitlines():
            turn = json.loads(line)
            data.setdefault(turn.pop("actor"), []).append(turn)
    else:
        data = json.loads(Path(source).read_text(encoding="utf-8"))
    queues = {actor: list(turns) for actor, turns in data.items()}
    ids = itertools.count(1)

    def backend(actor, system, tools, model=None, effort=None):
        def call(messages, max_tokens, timeout):
            if not queues.get(actor):
                raise Permanent(f"the fixture has no answer left for agent '{actor}'")
            turn = queues[actor].pop(0)
            if "error" in turn:
                raise RuntimeError(turn["error"])
            content = [NS(type="tool_use", id=f"fake_{next(ids)}", name=c["name"], input=c.get("input", {}))
                       for c in turn.get("calls", [])]
            usage = {**dict.fromkeys(USAGE_KEYS, 0), **turn.get("usage", DEFAULT_USAGE)}
            return NS(content=content, stop_reason="tool_use" if content else "end_turn", usage=NS(**usage))

        return call

    return backend
