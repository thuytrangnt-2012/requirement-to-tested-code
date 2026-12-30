"""Orchestrator: the model proposes the task list, code checks it before assigning and decides who gets work back.

Limits: at most 3 workers, depth 1 (workers have no delegation tool), at most 2 hand-backs, two workers never
write the same file. Complexity is also scored by code, at no token cost; it only suggests model and effort.
"""
import os
import re
from pathlib import Path

from . import guard

MAX_WORKERS = 3
MAX_DEPTH = 1
MAX_REASSIGN = 2
TASK_FIELDS = {"repo", "goal", "write", "cases"}


def scope(root, path):
    """One entry of a write scope: a folder ends with '/', a file does not. None if it leaves the copy."""
    clean = guard.relative_path(root, path)
    if clean is None or clean == ".":
        return None
    return clean + "/" if str(path).endswith(("/", "\\")) or (Path(root) / clean).is_dir() else clean


def overlaps(a, b):
    a, b = os.path.normcase(a), os.path.normcase(b)
    folder = os.path.normcase("x/")[-1]
    return a == b or (a.endswith(folder) and b.startswith(a)) or (b.endswith(folder) and a.startswith(b))


def check_plan(tasks, root, repos, writable, cases=()):
    """What is wrong with a task list; empty means it may be assigned."""
    if not isinstance(tasks, list) or not tasks:
        return ["the plan needs at least one task"]
    errors = []
    if len(tasks) > MAX_WORKERS:
        errors.append(f"at most {MAX_WORKERS} workers, the plan has {len(tasks)}")
    claimed = []
    for number, task in enumerate(tasks, 1):
        extra = sorted(set(task) - TASK_FIELDS)
        if extra:
            errors.append(f"task {number}: a worker cannot delegate (depth {MAX_DEPTH}), unknown fields: {', '.join(extra)}")
        repo = task.get("repo")
        if repo not in repos:
            errors.append(f"task {number}: no such repo {repo}")
            continue
        if not str(task.get("goal", "")).strip():
            errors.append(f"task {number}: the goal is missing")
        if not task.get("write"):
            errors.append(f"task {number}: no writable path given")
        for path in task.get("write", []):
            clean = scope(root, path)
            if clean is None or not clean.startswith(f"{repo}/") or not any(clean.startswith(w) for w in writable):
                errors.append(f"task {number}: may not write {path}")
                continue
            errors += [f"tasks {other} and {number} both write {clean}"
                       for other, taken in claimed if other != number and overlaps(taken, clean)]
            claimed.append((number, clean))
        errors += [f"task {number}: no test case {c}" for c in task.get("cases", []) if cases and c not in cases]
    return errors


def assign(tasks, root):
    """Name each worker after its repo and normalise the write scope. Call only after check_plan reports nothing."""
    workers, used = [], {}
    for task in tasks:
        short = task["repo"].removeprefix("sample-")
        used[short] = used.get(short, 0) + 1
        workers.append({"id": f"code:{short}" + (f"-{used[short]}" if used[short] > 1 else ""), "repo": task["repo"],
                        "goal": task["goal"], "write": [scope(root, p) for p in task["write"]],
                        "cases": list(task.get("cases", []))})
    return workers


def blame(workers, tests, ui, api_repo):
    """The workers that must redo their part, and each one's failing cases.

    pytest runs on the API only, so pytest failures belong to the API. Passing pytest but failing on the page is web.
    """
    def case_of(name):
        found = re.match(r"test_tc(\d\d)", name)
        return f"TC-{found.group(1)}" if found else None

    api = [w for w in workers if w["repo"] == api_repo] or workers
    web = [w for w in workers if w["repo"] != api_repo] or api
    failed_api = {case_of(name) for name in tests["failed"]} - {None}
    failed_page = {r["id"] for r in ui if not r["passed"]} - failed_api
    blamed = {}
    for owners, failed in ((api, failed_api), (web, failed_page)):
        for case in sorted(failed):
            for worker in [w for w in owners if case in w["cases"]] or owners:
                blamed.setdefault(worker["id"], []).append(case)
    if tests["exit_code"] and not blamed:  # the test file does not run: no case known, hand back to the API part
        blamed = {w["id"]: [] for w in api}
    return [w for w in workers if w["id"] in blamed], blamed


# ---------- complexity ----------
SENSITIVE = re.compile(r"đăng nhập|mật khẩu|kho[áa]|kh[óo]a|token|thanh toán|phân quyền|xo[áa]|x[óo]a|auth|password|"
                       r"login|payment|permission", re.IGNORECASE)
SOURCE = {".py", ".js", ".ts", ".tsx", ".html"}
SONNET, OPUS, HAIKU = "claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5"
PROFILES = {
    "low": {"repo": (HAIKU, "low"), "spec": (HAIKU, "medium"), "tc": (HAIKU, "medium"), "orch": (SONNET, "low"),
            "code": (SONNET, "low"), "rev": (SONNET, "medium")},
    "mid": {"repo": (HAIKU, "low"), "spec": (SONNET, "medium"), "tc": (SONNET, "medium"), "orch": (SONNET, "medium"),
            "code": (SONNET, "medium"), "rev": (SONNET, "high")},
    "high": {"repo": (HAIKU, "medium"), "spec": (OPUS, "medium"), "tc": (SONNET, "high"), "orch": (OPUS, "medium"),
             "code": (OPUS, "high"), "rev": (OPUS, "high")},
}


def assess(request, root):
    """Score from signs readable in the request and the repos, then suggest model and effort per role."""
    root = Path(root)
    repos = [p for p in root.iterdir() if p.is_dir()]
    files = [p for p in root.rglob("*") if p.suffix in SOURCE
             and not {"__pycache__", "node_modules", ".git"} & set(p.relative_to(root).parts)]
    tested = any(p.name.startswith("test_") or ".test." in p.name for p in files)
    sensitive = bool(SENSITIVE.search(request))
    behaviours = len([part for part in re.split(r"[,;.\n]+", request) if part.strip()])
    signals = [
        {"key": "repos", "value": len(repos), "points": min(2, max(0, len(repos) - 1) * 2)},
        {"key": "sensitive", "value": sensitive, "points": 2 if sensitive else 0},
        {"key": "behaviours", "value": behaviours, "points": 2 if behaviours >= 4 else 1 if behaviours >= 2 else 0},
        {"key": "tests", "value": tested, "points": 0 if tested else 1},
        {"key": "files", "value": len(files), "points": 2 if len(files) > 40 else 1 if len(files) > 10 else 0},
    ]
    score = sum(s["points"] for s in signals)
    level = "low" if score <= 3 else "mid" if score <= 6 else "high"
    config = {}
    for role, (model, effort) in PROFILES[level].items():
        # sensitive area: a small model is allowed only for reading repos
        if sensitive and role != "repo" and model == HAIKU:
            model, effort = SONNET, "low"
        config[role] = {"model": model, "effort": effort}
    return {"score": score, "max": 9, "level": level, "signals": signals, "config": config}
