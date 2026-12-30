"""Orchestrator: code checks the task list, workers run in parallel, only the wrong part is handed back.

The model is replayed from a fixture, so no tokens are spent; MCP, git, pytest and Playwright are real.
The trace of the two-repo run is written to evidence/06-orchestrator/.
"""
import copy
import json
import shutil
import time
from pathlib import Path

import pytest

from app import guard, orchestrator
from app.agent import Budget, Stop
from app.fake_backend import replay
from app.run import main
from app.trace import describe, load
from app.workflow import CODE_SCOPE

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
EVIDENCE = ROOT / "evidence" / "06-orchestrator"
REPOS = ["sample-auth-api", "sample-web"]
REQUEST = "Đăng nhập bằng email và mật khẩu, khoá tài khoản sau 5 lần nhập sai."
LOGIN = json.loads((ROOT / "tests" / "fixtures" / "login.json").read_text(encoding="utf-8"))


def task(repo, write, goal="fix", cases=()):
    return {"repo": repo, "goal": goal, "write": write, "cases": list(cases)}


def errors(tasks):
    return orchestrator.check_plan(tasks, SAMPLES, REPOS, CODE_SCOPE, ["TC-01", "TC-04", "TC-05"])


# ---------- the task list ----------
def test_accepts_one_worker_per_repo():
    plan = [task("sample-auth-api", ["sample-auth-api/app/"]), task("sample-web", ["sample-web/login.js"])]
    assert errors(plan) == []
    workers = orchestrator.assign(plan, SAMPLES)
    assert [w["id"] for w in workers] == ["code:auth-api", "code:web"]
    assert workers[0]["write"] == ["sample-auth-api/app/"]


@pytest.mark.parametrize("first, second", [
    (["sample-web/login.js"], ["sample-web/login.js"]),        # the same file
    (["sample-web/"], ["sample-web/login.js"]),                # a folder holding the other task's file
    (["sample-web/login.js"], ["sample-web/../sample-web/LOGIN.js"]),  # spelled differently, still that file
])
def test_refuses_two_workers_writing_the_same_file(first, second):
    found = errors([task("sample-web", first), task("sample-web", second)])
    assert any("both write" in e for e in found), found


def test_refuses_more_than_three_workers():
    plan = [task("sample-web", [f"sample-web/{name}.js"]) for name in "abcd"]
    assert "at most 3 workers, the plan has 4" in errors(plan)
    assert errors(plan[:3]) == []


@pytest.mark.parametrize("bad, message", [
    (task("sample-web", ["sample-auth-api/app/auth.py"]), "may not write"),   # outside the task's repo
    (task("sample-auth-api", ["sample-auth-api/tests/"]), "may not write"),   # outside the code scope
    (task("sample-web", ["../secret.js"]), "may not write"),
    (task("other-repo", ["other-repo/a.py"]), "no such repo"),
    (task("sample-web", []), "no writable path given"),
    (task("sample-web", ["sample-web/"], cases=["TC-99"]), "no test case"),
    ({**task("sample-web", ["sample-web/"]), "tasks": [task("sample-web", ["sample-web/a.js"])]}, "depth 1"),
])
def test_refuses_other_bad_plans(bad, message):
    assert any(message in e for e in errors([bad])), errors([bad])


def test_a_worker_cannot_delegate_and_cannot_write_outside_its_files():
    allowed = {"repo.list", "repo.read_file", "repo.search", "repo.write_file"}
    for name in ("orchestrator.delegate", "submit_plan", "agent.start"):
        assert guard.decide(name, {}, root=SAMPLES, allowed=allowed)[0] == "deny"

    def write(path):
        return guard.decide("repo.write_file", {"path": path}, root=SAMPLES, allowed=allowed,
                            write_scope=["sample-web/login.js"])[0]

    assert write("sample-web/login.js") == "allow"
    assert write("sample-web/login.js.bak") == write("sample-web/index.html") == "deny"


# ---------- who gets the work back ----------
WORKERS = [{"id": "code:auth-api", "repo": "sample-auth-api", "cases": ["TC-04", "TC-05"]},
           {"id": "code:web", "repo": "sample-web", "cases": ["TC-01"]}]


def report(failed_pytest=(), failed_page=()):
    tests = {"failed": list(failed_pytest), "exit_code": 1 if failed_pytest else 0}
    ui = [{"id": case, "passed": case not in failed_page} for case in ("TC-01", "TC-04", "TC-05")]
    return orchestrator.blame(WORKERS, tests, ui, "sample-auth-api")


def test_two_failing_api_cases_go_back_to_the_api_worker_only():
    todo, blamed = report(["test_tc04_mo_khoa", "test_tc05_dat_lai"], ["TC-04", "TC-05"])
    assert [w["id"] for w in todo] == ["code:auth-api"]
    assert blamed == {"code:auth-api": ["TC-04", "TC-05"]}


def test_a_case_that_only_fails_on_the_page_goes_to_the_web_worker():
    todo, blamed = report(failed_page=["TC-01"])
    assert [w["id"] for w in todo] == ["code:web"] and blamed == {"code:web": ["TC-01"]}


def test_a_test_file_that_cannot_run_goes_to_the_api_worker():
    todo, _ = orchestrator.blame(WORKERS, {"failed": [], "exit_code": 2}, [], "sample-auth-api")
    assert [w["id"] for w in todo] == ["code:auth-api"]


# ---------- token cap with parallel workers, and complexity ----------
def test_parallel_calls_cannot_both_use_the_last_of_the_budget():
    budget = Budget(10_000)
    budget.reserve(6_000)
    with pytest.raises(Stop) as stopped:
        budget.reserve(6_000)
    assert stopped.value.reason == "token_budget"
    budget.settle(6_000, 2_000)
    budget.reserve(6_000)
    assert (budget.used, budget.reserved) == (2_000, 6_000)


def test_complexity_is_scored_by_code_and_never_picks_a_small_model_for_sensitive_work():
    found = orchestrator.assess(REQUEST, SAMPLES)
    assert (found["score"], found["level"]) == (6, "mid")
    assert sum(s["points"] for s in found["signals"]) == 6
    assert [role for role, c in found["config"].items() if "haiku" in c["model"]] == ["repo"]
    assert orchestrator.assess("Đổi màu nút", SAMPLES)["level"] == "low"
    sensitive = orchestrator.assess("Đổi mật khẩu", SAMPLES)["config"]
    assert [role for role, c in sensitive.items() if "haiku" in c["model"]] == ["repo"]


# ---------- a real 10-step run on two repos ----------
AUTH = "sample-auth-api/app/auth.py"
FIXED = next(c["input"]["content"] for t in LOGIN["code:auth-api"] for c in t["calls"]
             if c["input"].get("path") == AUTH and "content" in c["input"])
BROKEN = (SAMPLES / AUTH).read_text(encoding="utf-8") + "\n# the first attempt fixes nothing\n"
WEB_JS = (SAMPLES / "sample-web" / "login.js").read_text(encoding="utf-8").replace(
    "    show(body.message, response.ok);", "    show(body.message, response.ok);\n    $('msg').dataset.status = response.status;")


def turn(name, **arguments):
    return {"calls": [{"name": name, "input": arguments}]}


def wrote(path, content):
    return [turn("repo.write_file", path=path, content=content), turn("submit", summary=f"changed {path}")]


def two_repo_fixture(api_turns):
    overlapping = [task("sample-web", ["sample-web/login.js"]), task("sample-web", ["sample-web/"])]
    good = [task("sample-auth-api", ["sample-auth-api/app/"], "Tự mở khoá sau 15 phút, đặt lại bộ đếm", ["TC-04", "TC-05"]),
            task("sample-web", ["sample-web/login.js"], "Ghi mã trạng thái vào thông báo", ["TC-01"])]
    fixture = copy.deepcopy(LOGIN)
    fixture["orch"] = [turn("submit", tasks=overlapping), turn("submit", tasks=good)]
    fixture["code:auth-api"] = api_turns
    fixture["code:web"] = [turn("repo.read_file", path="sample-web/login.js"), *wrote("sample-web/login.js", WEB_JS)]
    return fixture


def slow_workers(fixture):
    """Each worker turn takes 0.4 s, to show that the two workers really run at the same time."""
    backend = replay(fixture)

    def make(actor, *args):
        call = backend(actor, *args)

        def delayed(*inputs):
            if actor.startswith("code:"):
                time.sleep(0.4)
            return call(*inputs)

        return delayed

    return make


def answer(question):
    if question.startswith("R4"):
        return "15 phút"
    if question.startswith("R5"):
        return "Có"
    return "y" if question.startswith("Approve") else "n"


def run(folder, api_turns):
    code = main([REQUEST], ask=answer, backend=slow_workers(two_repo_fixture(api_turns)), runs_dir=folder)
    (run_dir,) = folder.iterdir()
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    assert code == 0, state["reason"]
    return run_dir, state, load(run_dir / "trace.jsonl")


@pytest.fixture(scope="module")
def two_repos(tmp_path_factory):
    run_dir, state, events = run(tmp_path_factory.mktemp("runs"), wrote(AUTH, BROKEN) + wrote(AUTH, FIXED))
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    shutil.copy(run_dir / "trace.jsonl", EVIDENCE / "trace.jsonl")
    shutil.copy(run_dir / "state.json", EVIDENCE / "state.json")
    shutil.copy(run_dir / "diff.patch", EVIDENCE / "diff.patch")
    lines = [describe(e) for e in events if e["step"] in (5, 6)]
    (EVIDENCE / "console-step-5-6.txt").write_text("\n".join(filter(None, lines)) + "\n", encoding="utf-8")
    return state, events


def workers_of(events, status):
    return [e["actor"] for e in events if e["kind"] == "worker" and e["status"] == status]


def test_the_plan_is_checked_before_any_worker_starts(two_repos):
    _, events = two_repos
    refused = [e for e in events if e["kind"] == "rejected_output" and e["actor"] == "orch"]
    assert len(refused) == 1 and "tasks 1 and 2 both write sample-web/" in refused[0]["errors"][0]
    first_worker = next(e["seq"] for e in events if e["kind"] == "worker")
    assert refused[0]["seq"] < first_worker


def test_two_workers_run_in_parallel_in_their_own_files(two_repos):
    state, events = two_repos
    order = [(e["status"], e["actor"]) for e in events if e["kind"] == "worker"][:4]
    assert [status for status, _ in order] == ["start", "start", "done", "done"], order
    writes = {(e["actor"], e["target"]) for e in events if e["kind"] == "tool" and e["name"] == "repo.write_file"
              and e["decision"] == "allow" and e["actor"].startswith("code:")}
    assert writes == {("code:auth-api", AUTH), ("code:web", "sample-web/login.js")}
    assert sorted(state["steps"][6]["output"]["changed"]) == [AUTH, "sample-web/login.js"]


def test_only_the_api_worker_is_run_again(two_repos):
    state, events = two_repos
    output = state["steps"][6]["output"]
    assert [(r["workers"], r["ui_failed"], r["ok"]) for r in output["rounds"]] == [
        (["code:auth-api", "code:web"], ["TC-04", "TC-05"], False), (["code:auth-api"], [], True)]
    assert {w["id"]: w["runs"] for w in output["workers"]} == {"code:auth-api": 2, "code:web": 1}
    assert workers_of(events, "start").count("code:web") == 1
    again = [e["what"] for e in events if e["kind"] == "note" and "tests failing, self-fix" in e["what"]]
    assert len(again) == 1 and "unchanged: code:web" in again[0] and "TC-04, TC-05 back to code:auth-api" in again[0]


def test_tokens_still_add_up_with_parallel_workers(two_repos):
    state, events = two_repos
    calls = [e for e in events if e["kind"] == "model"]
    assert state["tokens"] == sum(e["tokens"] for e in calls) == sum(s["tokens"] for s in state["steps"])
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))


def test_hands_the_work_back_at_most_twice(tmp_path):
    give_up = turn("submit", summary="cannot fix it", no_change=True)
    _, state, events = run(tmp_path, wrote(AUTH, BROKEN) + [give_up, give_up])
    output = state["steps"][6]["output"]
    assert output["fixes"] == 2 and not output["rounds"][-1]["ok"]
    assert {w["id"]: w["runs"] for w in output["workers"]} == {"code:auth-api": 3, "code:web": 1}
    assert workers_of(events, "start").count("code:web") == 1
