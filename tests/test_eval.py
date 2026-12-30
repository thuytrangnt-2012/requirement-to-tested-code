"""The evaluation harness, with replayed model answers: MCP, git, pytest and the browser are real."""
import copy
import csv
import json
import shutil
from pathlib import Path

import pytest

from app import eval as evaluation
from app.cli_backend import Permanent
from app.fake_backend import replay

ROOT = Path(__file__).resolve().parents[1]
SAMPLES, CASES = ROOT / "samples", ROOT / "evals" / "cases"
LOGIN = json.loads((ROOT / "tests" / "fixtures" / "login.json").read_text(encoding="utf-8"))


def turn(name, **arguments):
    return {"calls": [{"name": name, "input": arguments}]}


def fixture():
    data = copy.deepcopy(LOGIN)
    data["code"] = copy.deepcopy(data["code:auth-api"])
    unchanged = (SAMPLES / "sample-auth-api/app/auth.py").read_text(encoding="utf-8")
    data["oneshot"] = [turn("submit", files=[{"path": "sample-auth-api/tests/x.py", "content": "x"}]),  # refused
                       turn("submit", files=[{"path": "sample-auth-api/app/auth.py", "content": unchanged}])]
    return data


@pytest.mark.parametrize("case", evaluation.load_cases(CASES), ids=lambda c: c["name"])
def test_every_hidden_test_runs_and_fails_before_the_change(case):
    assert evaluation.preflight(case, SAMPLES) is None


def test_refuses_to_spend_tokens_on_a_case_whose_hidden_test_proves_nothing(tmp_path, capsys):
    shutil.copytree(CASES / "01-lockout", tmp_path / "cases" / "01-lockout")
    (tmp_path / "cases" / "01-lockout" / "hidden.py").write_text("def test_nothing():\n    pass\n", encoding="utf-8")
    (tmp_path / "cases" / "01-lockout" / "hidden_ui.json").unlink()

    def never():
        raise AssertionError("the model must not be called")

    assert evaluation.main([], backend=never, cases_dir=tmp_path / "cases", runs_dir=tmp_path / "runs",
                           out=tmp_path / "out") == 1
    assert "proves nothing" in capsys.readouterr().out and not (tmp_path / "runs").exists()


def test_a_usage_limit_is_not_graded_as_a_wrong_answer(tmp_path, capsys):
    def over_limit(*args, **kwargs):
        raise Permanent("You've hit your 5-hour limit")

    out = tmp_path / "out"
    assert evaluation.main(["--case", "01-lockout"], backend=lambda: lambda *setup: over_limit, runs_dir=tmp_path / "runs", out=out) == 1
    assert "Nothing was recorded" in capsys.readouterr().out
    assert not (out / "results.csv").exists()


def test_a_line_shown_outside_the_message_box_counts(tmp_path):
    shutil.copytree(SAMPLES, tmp_path / "repos")
    script = tmp_path / "repos" / "sample-web" / "login.js"
    script.write_text(script.read_text(encoding="utf-8").replace(
        "show(body.message, response.ok);",
        "show(body.message, response.ok); document.body.insertAdjacentHTML('beforeend', '<p>Dong them</p>');"),
        encoding="utf-8")
    (tmp_path / "case").mkdir()
    (tmp_path / "case" / "hidden.py").write_text("def test_nothing():\n    pass\n", encoding="utf-8")
    steps = [{"action": "login", "email": "an@example.com", "password": "Demo-pass-1"}]
    page = [{"id": "UI-01", "steps": steps, "message": "", "contains": ["Dong them"]},
            {"id": "UI-02", "steps": steps, "message": "", "contains": [], "excludes": ["Dong them"]}]
    (tmp_path / "case" / "hidden_ui.json").write_text(json.dumps(page), encoding="utf-8")
    graded = evaluation.grade(tmp_path / "repos", {"dir": tmp_path / "case"})
    assert "UI-01" in graded["passed"] and graded["failed"] == ["UI-02"]


def test_three_arms_on_one_case(tmp_path):
    runs, out = tmp_path / "runs", tmp_path / "out"
    code = evaluation.main(["--case", "01-lockout"], backend=lambda: replay(fixture()), runs_dir=runs, out=out)
    assert code == 0
    with (out / "results.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = {r["arm"]: r for r in csv.DictReader(f)}
    assert {arm: r["correct"] for arm, r in rows.items()} == {"single": "True", "orchestrator": "True",
                                                              "oneshot": "False"}
    assert rows["oneshot"]["status"] == "done" and int(rows["oneshot"]["hidden_passed"]) < int(
        rows["oneshot"]["hidden_total"])

    shared = json.loads(next(runs.glob("*-shared/state.json")).read_text(encoding="utf-8"))
    assert shared["next_step"] == 5
    for arm in ("single", "orchestrator"):
        # steps 0-4 are paid once and counted in both arms; only coding is extra
        assert int(rows[arm]["tokens"]) == shared["tokens"] + int(rows[arm]["coding_tokens"])
        state = json.loads(next(runs.glob(f"*-{arm}/state.json")).read_text(encoding="utf-8"))
        assert state["next_step"] == 7 and [s["n"] for s in state["steps"]] == list(range(7))
    assert not list(runs.rglob("test_hidden.py")) and not list(runs.rglob("hidden*.json"))
    assert (out / "01-lockout-single" / "trace.jsonl").is_file()
