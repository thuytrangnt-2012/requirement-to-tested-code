"""Command line: python -m app.run "requirement"

Continue an unfinished run:      python -m app.run --run <id>
Rerun from the start of a step:  python -m app.run --run <id> --from 6
"""
import argparse
import sys
import uuid
from datetime import datetime
from pathlib import Path

from .agent import MAX_SECONDS
from .cli_backend import EFFORTS, cli_model
from .fake_backend import replay
from .trace import describe
from .workflow import DEFAULT_CONFIG, DEFAULT_MAX_TOKENS, ROLES, Workflow

PROJECT = Path(__file__).resolve().parents[1]


def live_backend(actor, system, tools, model=None, effort=None):
    return cli_model(system, tools, model, effort)


def arguments(argv):
    parser = argparse.ArgumentParser(prog="python -m app.run", description="Turn a small requirement into tested code.")
    parser.add_argument("request", nargs="?", help="the requirement; leave empty with --run")
    parser.add_argument("--run", help="id of a run to continue")
    parser.add_argument("--from", dest="from_step", type=int, help="rerun from this step (1 to 9)")
    parser.add_argument("--max-tokens", type=int, help=f"token limit, default {DEFAULT_MAX_TOKENS}")
    parser.add_argument("--max-minutes", type=int,
                        help=f"working time limit for each start or resume, default {MAX_SECONDS // 60}")
    parser.add_argument("--model", help="model for every step")
    parser.add_argument("--effort", choices=EFFORTS, help="effort for every step")
    parser.add_argument("--set", action="append", default=[], metavar="STEP=MODEL:EFFORT",
                        help=f"one step only; steps: {', '.join(ROLES)}")
    parser.add_argument("--replay", help="replay recorded answers (.json or replies.jsonl), without calling the model")
    args = parser.parse_args(argv)
    if bool(args.request) == bool(args.run):
        parser.error("give exactly one of: a requirement, or --run <id>")
    if args.from_step is not None and not args.run:
        parser.error("--from only works with --run")
    return parser, args


def configure(config, args, parser):
    config = {role: dict(value) for role, value in config.items()}
    for value in config.values():
        value.update({k: v for k, v in (("model", args.model), ("effort", args.effort)) if v})
    for item in args.set:
        role, _, choice = item.partition("=")
        model, _, effort = choice.partition(":")
        if role not in ROLES or not model or effort not in EFFORTS:
            parser.error(f"bad --set: {item} (for example spec={DEFAULT_CONFIG['spec']['model']}:high)")
        config[role] = {"model": model, "effort": effort}
    return config


def keyboard(question):
    try:
        answer = input(question)
    except EOFError:
        return None
    if not sys.stdin.isatty():
        print(answer)  # a piped answer does not show on screen by itself
    return answer


def main(argv=None, ask=keyboard, backend=None, runs_dir=PROJECT / "runs", origin=PROJECT / "samples"):
    for stream in (sys.stdin, sys.stdout):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8-sig" if stream is sys.stdin else "utf-8", errors="replace")
    parser, args = arguments(argv)
    backend = backend or (replay(args.replay) if args.replay else live_backend)
    run_id = args.run or f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
    if Path(run_id).name != run_id:
        parser.error("invalid run id")
    run_dir = Path(runs_dir) / run_id
    console = run_dir / "console.txt"

    def write(text):
        print(text, flush=True)
        with console.open("a", encoding="utf-8") as f:
            f.write(text + "\n")

    def asked(question):
        answer = ask(question)
        with console.open("a", encoding="utf-8") as f:
            f.write(f"{question}{'' if answer is None else answer}\n")
        return answer

    def show(event):
        line = describe(event)
        if line is not None:
            write(line)

    workflow = Workflow(run_dir, backend, asked, [show])
    if args.run:
        if not (run_dir / "state.json").exists():
            parser.error(f"no run {run_id}")
        workflow.load()
        workflow.state["config"] = configure(workflow.state["config"], args, parser)
        if args.max_tokens:
            workflow.state["max_tokens"] = args.max_tokens
        if args.max_minutes:
            workflow.state["max_seconds"] = args.max_minutes * 60
    else:
        config = configure(DEFAULT_CONFIG, args, parser)
        workflow.create(args.request, origin, args.max_tokens or DEFAULT_MAX_TOKENS, config,
                        args.max_minutes * 60 if args.max_minutes else MAX_SECONDS)
    write(f"run {run_id}: {workflow.state['request']}")
    try:
        state = workflow.run(args.from_step)
    except ValueError as error:
        parser.error(str(error))
    if state["status"] != "done":
        write(f"Continue with: python -m app.run --run {run_id}")
    return 0 if state["status"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
