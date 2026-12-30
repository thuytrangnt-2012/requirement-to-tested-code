"""Call the model through the subscription: each agent turn is one non-interactive run of the `claude` command.

The CLI runs with all of its own tools turned off. It only proposes tool calls as JSON; agent.py runs the tools,
so the loop, the limits, the permissions and the trace all live in this project's code.
"""
import itertools
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["calls"], "properties": {"calls": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["name", "input"],
                               "properties": {"name": {"type": "string"}, "input": {"type": "object"}}}}}}
EFFORTS = ("low", "medium", "high", "xhigh", "max")
USAGE_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


class Permanent(RuntimeError):
    """Calling again would fail the same way (not signed in, no command): do not retry."""


def transcript(messages):
    """The whole conversation as text, because each CLI call remembers nothing."""
    lines = []
    for m in messages:
        content = m["content"]
        if not isinstance(content, str):
            content = json.dumps([c if isinstance(c, dict) else vars(c) for c in content], ensure_ascii=False)
        lines.append(f"[{m['role']}] {content}")
    return "\n".join(lines)


def full_system(system, tools):
    return (system + "\n\nYou cannot run anything yourself. Answer with the tool calls you want in `calls`; the "
            "results arrive in the next message. Call `submit` when the task is done.\nTools:\n"
            + json.dumps(tools, ensure_ascii=False))


def find_cli():
    local = Path.home() / ".local" / "bin" / "claude.exe"
    return os.environ.get("CLAUDE_BIN") or shutil.which("claude") or (str(local) if local.exists() else None)


def cli_model(system, tools, model=None, effort=None, run=subprocess.run, exe=None):
    exe = exe or find_cli()
    if not exe:
        raise Permanent("command 'claude' not found: install the CLI, sign in, or set CLAUDE_BIN")
    system = full_system(system, tools)
    ids = itertools.count(1)
    # with an API key in the environment, calls would be billed to the key instead of the subscription
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}

    def call(messages, max_tokens, timeout):  # the CLI cannot cap one call's tokens; agent.py adds them up
        command = [exe, "-p", "Choose the next tool calls for the conversation on stdin.", "--output-format", "json",
                   "--system-prompt", system, "--json-schema", json.dumps(SCHEMA), "--tools", "",
                   "--strict-mcp-config", "--safe-mode", "--no-session-persistence"]
        if model:
            command += ["--model", model]
        if effort:
            command += ["--effort", effort]
        with tempfile.TemporaryDirectory() as empty:  # so the CLI picks up no project configuration
            done = run(command, input=transcript(messages), capture_output=True, text=True, encoding="utf-8",
                       timeout=timeout, cwd=empty, env=env)
        try:
            out = json.loads(done.stdout)
        except ValueError:
            raise RuntimeError(f"the CLI returned no JSON (exit {done.returncode}): {done.stderr.strip()[:300]}")
        if out.get("is_error") or out.get("subtype") != "success":
            text = str(out.get("result"))[:300]
            kind = Permanent if any(w in text.lower() for w in ("login", "authentic", "permission")) else RuntimeError
            raise kind(f"the CLI reported an error ({out.get('subtype')}): {text}")
        usage = out.get("usage") or {}
        if "input_tokens" not in usage or "output_tokens" not in usage:
            raise Permanent("the CLI reported no token count, so the limit cannot be enforced")
        usage = NS(**{k: usage.get(k) or 0 for k in USAGE_KEYS})
        stop = out.get("stop_reason")
        if stop in ("max_tokens", "refusal", "model_context_window_exceeded"):
            return NS(content=[], stop_reason=stop, usage=usage)
        answer = out.get("structured_output")
        if not isinstance(answer, dict) or not isinstance(answer.get("calls"), list):
            raise RuntimeError("the CLI returned no structured output")
        content = [NS(type="tool_use", id=f"cli_{next(ids)}", name=c.get("name"), input=c.get("input") or {})
                   for c in answer["calls"]]
        return NS(content=content, stop_reason="tool_use" if content else "end_turn", usage=usage)

    return call
