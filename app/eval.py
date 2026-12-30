"""Compare three ways of doing the same requirement: python -m app.eval --arm all

  single        the pipeline with one coding agent
  orchestrator  the pipeline with the orchestrator and its workers
  oneshot       one model call with the requirement and every file, no tools and no steps

single and orchestrator share steps 0-4 (analysis, spec, approved tests): these run once per case, then the run
folder is copied, so only the coding differs. Both stop after step 6, because review and export change no code.
A case is a folder in evals/cases/ with case.json (request, notes), hidden.py and optionally hidden_ui.json.
The hidden tests grade each result; they are never copied into a run, so no agent can read them.
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from . import guard
from .agent import TEXT, Agent, Budget, Stop, tool
from .fake_backend import replay
from .gitcmd import commit_all, git, git_bytes
from .run import PROJECT, live_backend
from .trace import Trace, describe
from .ui_runner import API_REPO, WEB_REPO, run_cases
from .workflow import CODE_SCOPE, DEFAULT_CONFIG, RULES, Workflow, array

ARMS = ("single", "orchestrator", "oneshot")
FIELDS = ["case", "arm", "correct", "hidden_passed", "hidden_total", "own_tests", "tokens", "coding_tokens", "seconds",
          "status", "reason"]
MAX_TOKENS = 400_000  # per arm, shared steps included
IGNORE = shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "node_modules")


class SingleAgent(Workflow):
    """The same pipeline without an orchestrator: one worker owns everything that may be written."""

    def step_5(self):
        cases = [c["id"] for c in self.output(4)["cases"]]
        return {"tasks": [{"id": "code", "repo": "all", "goal": self.state["request"], "write": CODE_SCOPE,
                           "cases": cases}]}


def load_cases(folder, names=None):
    found = []
    for path in sorted(Path(folder).glob("*/case.json")):
        if not names or path.parent.name in names:
            found.append({**json.loads(path.read_text(encoding="utf-8")), "name": path.parent.name, "dir": path.parent})
    missing = sorted(set(names or []) - {c["name"] for c in found})
    if missing or not found:
        raise ValueError(f"no such case: {', '.join(missing) or folder}")
    return found


def page_ok(wanted, result):
    """With "contains"/"excludes", look anywhere on the page: the requirement does not say which element shows a line.
    Otherwise the message line must match exactly."""
    if "contains" not in wanted:
        return result["passed"]
    seen = result.get("page", "")
    return (not result["actual"].startswith("error: ") and all(t in seen for t in wanted["contains"])
            and not any(t in seen for t in wanted.get("excludes", [])))


def grade(folder, case):
    """Run the hidden tests of a case on a throwaway copy of the two repos in `folder`."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        copy = Path(temporary)
        for repo in (API_REPO, WEB_REPO):
            shutil.copytree(Path(folder) / repo, copy / repo, ignore=IGNORE)
        tests = copy / API_REPO / "tests"
        shutil.rmtree(tests, ignore_errors=True)  # only the hidden test runs, not the one the run wrote
        tests.mkdir()
        shutil.copy(case["dir"] / "hidden.py", tests / "test_hidden.py")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")}
        command = [sys.executable, "-m", "pytest", "tests/test_hidden.py", "-c", "pytest.ini", "-q", "-rA", "-p",
                   "no:cacheprovider"]
        try:
            done = subprocess.run(command, cwd=copy / API_REPO, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=120, env={**env, "PYTHONIOENCODING": "utf-8"})
            output, code = done.stdout + done.stderr, done.returncode
        except subprocess.TimeoutExpired:
            output, code = "timed out after 120 seconds", -1
        passed = re.findall(r"^PASSED \S+::(\S+)", output, re.MULTILINE)
        failed = re.findall(r"^(?:FAILED|ERROR) \S+::(\S+)", output, re.MULTILINE)
        page = case["dir"] / "hidden_ui.json"
        if page.is_file():
            wanted = {c["id"]: c for c in json.loads(page.read_text(encoding="utf-8"))}
            results, _ = run_cases(copy, list(wanted.values()), "hidden test", whole_page=True)
            for result in results:
                (passed if page_ok(wanted[result["id"]], result) else failed).append(result["id"])
        return {"passed": passed, "failed": failed, "ran": code in (0, 1), "output": output}


def preflight(case, origin):
    """Costs nothing: the hidden tests must run, and must fail somewhere before the change is made."""
    if not (case["dir"] / "hidden.py").is_file():
        return "no hidden.py"
    result = grade(origin, case)
    if not result["ran"]:
        return f"the hidden test does not run:\n{result['output'][-2000:]}"
    if not result["failed"]:
        return "the hidden test already passes on the unchanged repos, so it proves nothing"
    return None


def answerer(notes):
    """Stands in for the person: approves the tests, never applies the diff, answers from the case notes."""
    def ask(question):
        if question.startswith("Approve"):
            return "y"
        if question.startswith("The diff"):
            return "n"
        options = re.search(r"\[(.*)\]: $", question, re.S)
        first = options[1].split(" / ")[0] if options else "tuỳ bạn"
        return f"{notes} (Nếu ghi chú này không nói tới điều đang hỏi: {first})"

    return ask


def show(event):
    line = describe(event)
    if line is not None:
        print(line, flush=True)


def pipeline(cls, run_dir, backend, case, stop_at, create=None):
    """Run (or continue) the workflow in run_dir and stop before step `stop_at`."""
    workflow = cls(run_dir, backend, answerer(case["notes"]), [show], lambda: workflow.state["next_step"] >= stop_at)
    if create:
        workflow.create(case["request"], *create)
    else:
        workflow.load()
    return workflow.run()


def fork(shared, run_dir):
    shutil.copytree(shared, run_dir)
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    state["run_id"] = run_dir.name
    (run_dir / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def seconds(state):
    return round(sum(s["seconds"] for s in state["steps"]), 1)


def oneshot(run_dir, backend, case, max_tokens, origin):
    workspace = run_dir / "workspace"
    shutil.copytree(origin, workspace, ignore=IGNORE)
    git(workspace, "init", "-q")
    base = commit_all(workspace, "copy of the original repos")
    trace = Trace(run_dir / "trace.jsonl", run_dir.name, [show])
    budget = Budget(max_tokens)
    submit = tool("submit", "Hand in every file you change, each one whole.", files=array({"path": TEXT, "content": TEXT}))

    def check(result):
        errors = [] if result["files"] else ["no file handed in"]
        for file in result["files"]:
            decision, reason = guard.decide("repo.write_file", {"path": file["path"]}, root=workspace,
                                            allowed={"repo.write_file"}, write_scope=CODE_SCOPE)
            errors += [f"{file['path']}: {reason}"] if decision != "allow" else []
        return errors

    files = [p for p in sorted(workspace.rglob("*")) if p.is_file() and ".git" not in p.parts]
    brief = "\n\n".join([f"Requirement: {case['request']}", f"Notes from the person who asked: {case['notes']}"] + [
        f"--- {p.relative_to(workspace).as_posix()}\n{p.read_text(encoding='utf-8')}" for p in files])
    choice = DEFAULT_CONFIG["code"]
    status, reason = "done", ""
    started = datetime.now()
    try:
        agent = Agent("oneshot", backend, "You change code to meet a requirement in one answer. You have no tool but "
                      f"submit. You may write only under: {', '.join(CODE_SCOPE)}. {RULES}", trace, budget,
                      submit=submit, check=check, model=choice["model"], effort=choice["effort"])
        for file in agent.run(brief)["files"]:
            target = workspace / guard.relative_path(workspace, file["path"])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(file["content"], encoding="utf-8", newline="\n")
    except Stop as stop:
        status, reason = "stopped", f"{stop.reason}: {stop.detail}"
    commit_all(workspace, "oneshot")
    (run_dir / "diff.patch").write_bytes(git_bytes(workspace, "diff", "--no-renames", base, "HEAD"))
    return {"tokens": budget.used, "coding_tokens": budget.used, "status": status, "reason": reason,
            "seconds": round((datetime.now() - started).total_seconds(), 1), "own_tests": ""}


class Unavailable(RuntimeError):
    """The model could not be called: nothing was measured, so nothing may be graded."""


def measured(reason):
    if "model_error" in reason:
        raise Unavailable(reason)


def record(out, rows, row, run_dir, graded):
    """results.csv is rewritten after every arm, so a stopped evaluation keeps what it already paid for."""
    rows[row["case"], row["arm"]] = row
    with (out / "results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        writer.writerows(rows[key] for key in sorted(rows))
    keep = out / f"{row['case']}-{row['arm']}"
    keep.mkdir(exist_ok=True)
    for name in ("trace.jsonl", "diff.patch"):
        if (run_dir / name).is_file():
            shutil.copy(run_dir / name, keep / name)
    (keep / "hidden-tests.json").write_text(json.dumps({k: graded[k] for k in ("passed", "failed")}, indent=1),
                                            encoding="utf-8")


def previous(out):
    path = out / "results.csv"
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {(row["case"], row["arm"]): row for row in csv.DictReader(f)}


def summary(rows):
    for arm in ARMS:
        mine = [r for (_, a), r in rows.items() if a == arm]
        if mine:
            correct = sum(str(r["correct"]) == "True" for r in mine)
            print(f"{arm}: {correct}/{len(mine)} correct, {sum(int(r['tokens']) for r in mine)} tokens")


def main(argv=None, backend=None, cases_dir=PROJECT / "evals" / "cases", runs_dir=PROJECT / "runs",
         origin=PROJECT / "samples", out=PROJECT / "evidence" / "07-eval"):
    """backend: a function returning a fresh model backend for one run (tests pass a replaying one)."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="python -m app.eval", description="Grade the three arms on evals/cases/.")
    parser.add_argument("--arm", choices=[*ARMS, "all"], default="all")
    parser.add_argument("--case", action="append", help="only this case (repeatable)")
    parser.add_argument("--max-tokens", type=int, default=MAX_TOKENS, help=f"token limit per arm, default {MAX_TOKENS}")
    parser.add_argument("--replay", help="replay recorded answers, without calling the model")
    parser.add_argument("--check", action="store_true", help="only check the cases and hidden tests; costs nothing")
    args = parser.parse_args(argv)
    backend = backend or ((lambda: replay(args.replay)) if args.replay else (lambda: live_backend))
    arms = ARMS if args.arm == "all" else (args.arm,)
    try:
        cases = load_cases(cases_dir, args.case)
    except ValueError as error:
        parser.error(str(error))
    problems = [f"{c['name']}: {problem}" for c in cases if (problem := preflight(c, origin))]
    if problems:
        print("\n".join(problems))
        return 1
    print(f"{len(cases)} cases ready: {', '.join(c['name'] for c in cases)}", flush=True)
    if args.check:
        return 0

    out, runs_dir = Path(out), Path(runs_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows, stamp = previous(out), f"eval-{datetime.now():%Y%m%d-%H%M%S}"
    try:
        evaluate(cases, arms, args, backend, rows, stamp, runs_dir, origin, out)
    except Unavailable as error:
        print(f"\nstopped: {error}\nNothing was recorded for this arm. Run the missing cases again with --case.")
        summary(rows)
        return 1
    print()
    summary(rows)
    print(f"results: {out / 'results.csv'}")
    return 0


def evaluate(cases, arms, args, backend, rows, stamp, runs_dir, origin, out):
    for case in cases:
        base = f"{stamp}-{case['name']}"
        shared, shared_dir = None, runs_dir / f"{base}-shared"
        if set(arms) - {"oneshot"}:
            print(f"\n=== {case['name']}: shared steps 0-4", flush=True)
            shared = pipeline(Workflow, shared_dir, backend(), case, 5,
                              create=(origin, args.max_tokens, DEFAULT_CONFIG))
            measured(shared["reason"] if shared["next_step"] < 5 else "")
        for arm in arms:
            print(f"\n=== {case['name']}: {arm}", flush=True)
            run_dir = runs_dir / f"{base}-{arm}"
            if arm == "oneshot":
                run_dir.mkdir(parents=True)
                result = oneshot(run_dir, backend(), case, args.max_tokens, origin)
            elif shared["next_step"] < 5:
                run_dir = shared_dir
                result = {"tokens": shared["tokens"], "coding_tokens": 0, "status": "stopped", "own_tests": "",
                          "seconds": seconds(shared), "reason": f"shared steps: {shared['reason']}"}
            else:
                fork(shared_dir, run_dir)
                state = pipeline(SingleAgent if arm == "single" else Workflow, run_dir, backend(), case, 7)
                done = state["next_step"] >= 7
                (run_dir / "diff.patch").write_bytes(
                    git_bytes(run_dir / "workspace", "diff", "--no-renames", state["base"]))
                result = {"tokens": state["tokens"], "coding_tokens": state["tokens"] - shared["tokens"],
                          "seconds": seconds(state), "status": "done" if done else state["status"],
                          "reason": "" if done else state["reason"],
                          "own_tests": ("pass" if state["steps"][6]["output"]["rounds"][-1]["ok"] else "fail") if done else ""}
            measured(result["reason"])
            graded = grade(run_dir / "workspace", case)
            total = len(graded["passed"]) + len(graded["failed"])
            row = {"case": case["name"], "arm": arm, "hidden_passed": len(graded["passed"]), "hidden_total": total,
                   "correct": result["status"] == "done" and graded["ran"] and total > 0 and not graded["failed"],
                   **result}
            record(out, rows, row, run_dir, graded)
            print(f"--> hidden tests {row['hidden_passed']}/{total}, {row['tokens']} tokens, {row['status']}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
