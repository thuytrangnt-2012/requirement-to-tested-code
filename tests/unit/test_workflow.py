"""Run all 10 steps with a fake model: MCP servers, git and pytest are real, no tokens spent."""
import json
import threading
from pathlib import Path

import pytest

from app.fake_backend import replay
from app.gitcmd import assert_workspace, git
from app.run import main
from app.trace import load
from app.workflow import Workflow

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "login.json").read_text(encoding="utf-8"))
REQUEST = "Đăng nhập bằng email và mật khẩu, khoá tài khoản sau 5 lần nhập sai."


def answers(approve="y", apply="n"):
    def ask(question):
        if question.startswith("R4"):
            return "15 phút"
        if question.startswith("R5"):
            return "Có"
        return approve if question.startswith("Approve") else apply

    return ask


def run(tmp_path, *extra, fixture=FIXTURE, ask=None, origin=ROOT / "samples"):
    argv = list(extra) if "--run" in extra else [REQUEST, *extra]
    code = main(argv, ask=ask or answers(), backend=replay(fixture), runs_dir=tmp_path, origin=origin)
    (run_dir,) = tmp_path.iterdir()
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    return code, run_dir, state, load(run_dir / "trace.jsonl")


@pytest.fixture(scope="module")
def full_run(tmp_path_factory):
    return run(tmp_path_factory.mktemp("runs"))


def test_runs_all_ten_steps_and_tests_pass(full_run):
    code, run_dir, state, events = full_run
    assert (code, state["status"]) == (0, "done"), state["reason"]
    assert [s["status"] for s in state["steps"]] == ["done"] * 10
    assert [e["step"] for e in events if e["kind"] == "step_start"] == list(range(10))
    code_step, evidence = state["steps"][6]["output"], state["steps"][7]["output"]
    assert code_step["fixes"] == 0 and code_step["tests"]["exit_code"] == 0
    assert len(code_step["tests"]["passed"]) == 6
    assert evidence["caught"] == ["TC-04", "TC-05"]
    assert len(list((run_dir / "evidence").glob("*.png"))) == 12
    assert (run_dir / "diff.patch").read_text(encoding="utf-8").count("LOCK_SECONDS") >= 1


def test_a_run_out_of_time_stops_and_can_be_continued(tmp_path):
    workflow = Workflow(tmp_path / "run", replay(FIXTURE), answers())
    workflow.create(REQUEST, ROOT / "samples", max_seconds=0)
    state = workflow.run()
    assert state["status"] == "stopped" and state["reason"].startswith("time_limit:")
    assert state["next_step"] == 0 and state["tokens"] == 0

    workflow.state["max_seconds"] = 1800
    assert workflow.run()["status"] == "done", workflow.state["reason"]


def test_token_total_matches_trace(full_run):
    _, _, state, events = full_run
    calls = [e for e in events if e["kind"] == "model"]
    assert state["tokens"] == sum(e["tokens"] for e in calls) == sum(s["tokens"] for s in state["steps"])
    assert calls[-1]["total_tokens"] == state["tokens"]


def test_writing_the_approved_test_file_is_blocked(full_run):
    _, run_dir, _, events = full_run
    blocked = [e for e in events if e["kind"] == "tool" and e["decision"] == "deny" and e["actor"] == "code:auth-api"]
    assert [(e["name"], e["target"]) for e in blocked] == [("repo.write_file", "sample-auth-api/tests/test_login.py")]
    assert "approved" in blocked[0]["reason"]
    test_file = (run_dir / "workspace" / "sample-auth-api" / "tests" / "test_login.py").read_text(encoding="utf-8")
    assert "test_tc06" in test_file


def test_original_repo_is_untouched_when_apply_is_refused(full_run):
    assert "LOCK_SECONDS" not in (ROOT / "samples" / "sample-auth-api" / "app" / "auth.py").read_text(encoding="utf-8")
    assert not (ROOT / "samples" / "sample-auth-api" / "tests").exists()


def test_apply_diff_only_after_the_human_agrees(tmp_path):
    import shutil
    origin = shutil.copytree(ROOT / "samples", tmp_path / "origin")
    code, _, state, _ = run(tmp_path / "runs", ask=answers(apply="y"), origin=origin)
    assert code == 0, state["reason"]
    assert "LOCK_SECONDS" in (origin / "sample-auth-api" / "app" / "auth.py").read_text(encoding="utf-8")
    assert (origin / "sample-auth-api" / "tests" / "test_login.py").exists()


def test_stops_when_tests_are_not_approved(tmp_path):
    code, _, state, events = run(tmp_path, ask=answers(approve="n"))
    assert code == 1 and state["reason"].startswith("rejected")
    assert state["next_step"] == 4
    assert not any(e["actor"] in ("orch", "code:auth-api") for e in events)


def test_stops_on_token_budget_before_the_next_call(tmp_path):
    code, _, state, events = run(tmp_path, "--max-tokens", "7000")
    assert code == 1 and state["reason"].startswith("token_budget"), state["reason"]
    assert state["tokens"] <= 7000
    assert events[-1]["kind"] == "run_end"


def test_resume_after_budget_stop(tmp_path):
    _, run_dir, state, _ = run(tmp_path, "--max-tokens", "7000")
    used, stopped_at = state["tokens"], state["next_step"]
    rest = {actor: turns for actor, turns in FIXTURE.items()
            if stopped_at <= 1 or not actor.startswith("repo:")}
    code, _, state, events = run(tmp_path, "--run", run_dir.name, "--max-tokens", "200000", fixture=rest)
    assert code == 0, state["reason"]
    assert state["tokens"] > used
    assert state["tokens"] == sum(e["tokens"] for e in events if e["kind"] == "model")


def test_rerun_from_step_resets_to_that_commit_and_removes_new_files(tmp_path):
    _, run_dir, first, _ = run(tmp_path)
    workspace = run_dir / "workspace"
    wanted = first["steps"][6]["commit_before"]
    stray = workspace / "sample-web" / "half-written.js"
    stray.write_text("half written", encoding="utf-8")
    seen = {}

    def spy(actor, *args):
        seen.setdefault("head", git(workspace, "rev-parse", "HEAD"))
        seen.setdefault("stray", stray.exists())
        seen.setdefault("fixed", "LOCK_SECONDS" in (workspace / "sample-auth-api" / "app" / "auth.py")
                        .read_text(encoding="utf-8"))
        return replay(FIXTURE)(actor, *args)

    code = main(["--run", run_dir.name, "--from", "6"], ask=answers(), backend=spy, runs_dir=tmp_path)
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    assert code == 0, state["reason"]
    assert seen == {"head": wanted, "stray": False, "fixed": False}
    assert not stray.exists()
    assert state["tokens"] > first["tokens"]  # what was thrown away still counts in the total


def test_cannot_skip_ahead_of_an_unfinished_step(tmp_path):
    _, run_dir, state, _ = run(tmp_path, ask=answers(approve="n"))
    with pytest.raises(SystemExit):
        main(["--run", run_dir.name, "--from", "6"], ask=answers(), backend=replay(FIXTURE), runs_dir=tmp_path)


def test_reset_refuses_anything_but_a_run_workspace(tmp_path):
    for folder in (ROOT, ROOT / "samples", tmp_path / "x" / "workspace"):
        with pytest.raises(RuntimeError):
            assert_workspace(folder, tmp_path)


FULL_AUTH = next(c["input"]["content"] for t in FIXTURE["code:auth-api"] for c in t["calls"]
                 if c["input"].get("path") == "sample-auth-api/app/auth.py" and "content" in c["input"])
# only resets the counter, still never unlocks
HALF_AUTH = FULL_AUTH.replace("if self.clock() - user.locked_at < LOCK_SECONDS:", "if True:")


def write_then_submit(content):
    write = {"name": "repo.write_file", "input": {"path": "sample-auth-api/app/auth.py", "content": content}}
    return [{"calls": [write]}, {"calls": [{"name": "submit", "input": {"summary": "changed"}}]}]


def fix_notes(events):
    return [e["what"] for e in events if e["kind"] == "note" and "tests failing, self-fix" in e["what"]]


def test_fixes_itself_from_the_test_results(tmp_path):
    fixture = {**FIXTURE, "code:auth-api": write_then_submit(HALF_AUTH) + write_then_submit(FULL_AUTH)}
    code, _, state, events = run(tmp_path, fixture=fixture)
    assert code == 0, state["reason"]
    output = state["steps"][6]["output"]
    assert [(r["ok"], r["ui_failed"]) for r in output["rounds"]] == [(False, ["TC-04"]), (True, [])]
    assert output["fixes"] == 1 and len(fix_notes(events)) == 1


def test_gives_up_after_two_fixes_and_warns_the_person(tmp_path):
    give_up = {"calls": [{"name": "submit", "input": {"summary": "cannot fix it"}}]}
    fixture = {**FIXTURE, "code:auth-api": write_then_submit(HALF_AUTH) + [give_up, give_up]}
    questions = []
    reply = answers()

    def ask(question):
        questions.append(question)
        return reply(question)

    code, _, state, events = run(tmp_path, fixture=fixture, ask=ask)
    assert code == 0, state["reason"]
    output = state["steps"][6]["output"]
    assert output["fixes"] == 2 and [r["ok"] for r in output["rounds"]] == [False] * 3
    assert len(fix_notes(events)) == 2
    assert "WARNING: tests are failing" in questions[-1]


def test_state_is_saved_while_someone_is_reading_it(tmp_path):
    """Windows cannot replace a file that is open; save() must wait for the reader to close it."""
    workflow = Workflow(tmp_path / "r", replay(FIXTURE), answers())
    workflow.create(REQUEST, ROOT / "samples")
    reader = workflow.state_path.open("rb")
    threading.Timer(0.2, reader.close).start()
    workflow.state["tokens"] = 7
    workflow.save()
    assert json.loads(workflow.state_path.read_text(encoding="utf-8"))["tokens"] == 7
