"""Limits of the loop and the guard's rules."""
import pytest

from app import guard
from app.agent import TEXT, Agent, Budget, Stop, tool
from app.fake_backend import replay
from app.trace import Trace

SUBMIT = tool("submit", "submit", answer=TEXT)


class Box:
    """Fake tools: always answer."""

    def definitions(self):
        return []

    def run(self, name, args):
        return "ok", True


def agent(tmp_path, turns, *, max_tokens=1_000_000, check=lambda r: [], **kwargs):
    trace = Trace(tmp_path / "trace.jsonl", "t")
    return Agent("a", replay({"a": turns}), "system", trace, Budget(max_tokens), submit=SUBMIT, check=check,
                 toolbox=Box(), sleep=lambda s: None, **kwargs)


def read(path):
    return {"calls": [{"name": "repo.read_file", "input": {"path": path}}]}


def submit(answer="done"):
    return {"calls": [{"name": "submit", "input": {"answer": answer}}]}


def stop_reason(subject):
    with pytest.raises(Stop) as stopped:
        subject.run("task")
    return stopped.value.reason


def test_stops_after_twenty_turns(tmp_path):
    subject = agent(tmp_path, [read(f"f{n}") for n in range(30)])
    assert stop_reason(subject) == "max_turns"
    assert subject.turns == 20


def test_stops_when_the_run_has_worked_too_long(tmp_path):
    subject = agent(tmp_path, [read("a"), submit()])
    now = [0.0]
    subject.budget = Budget(1_000_000, max_seconds=100, clock=lambda: now[0])
    now[0] = 101
    assert stop_reason(subject) == "time_limit"
    assert subject.budget.used == 0  # stopped before the call, not after


def test_time_spent_waiting_for_a_person_does_not_count():
    now = [0.0]
    budget = Budget(1000, max_seconds=100, clock=lambda: now[0])
    now[0], budget.idle = 250, 200
    assert budget.seconds_left() == 50
    budget.check(1)


def test_one_call_cannot_outlast_the_time_left(tmp_path):
    subject = agent(tmp_path, [submit()])
    given, replayed = [], subject.model
    subject.model = lambda messages, left, timeout: given.append(timeout) or replayed(messages, left, timeout)
    subject.budget = Budget(1_000_000, max_seconds=30, clock=lambda: 0.0)
    subject.run("task")
    assert given == [30]


def test_stops_on_the_third_identical_call(tmp_path):
    subject = agent(tmp_path, [read("a")] * 5)
    assert stop_reason(subject) == "no_progress"
    assert subject.turns == 3


def test_stops_before_a_call_that_would_pass_the_token_budget(tmp_path):
    subject = agent(tmp_path, [{**read("a"), "usage": {"input_tokens": 3000, "output_tokens": 0}}, submit()],
                    max_tokens=4000)
    assert stop_reason(subject) == "token_budget"
    assert subject.budget.used == 3000


def test_model_error_is_tried_three_times(tmp_path):
    assert agent(tmp_path, [{"error": "503"}, {"error": "503"}, submit()]).run("task") == {"answer": "done"}
    subject = agent(tmp_path, [{"error": "503"}] * 3 + [submit()])
    assert stop_reason(subject) == "model_error"


def test_bad_output_is_sent_back_twice(tmp_path):
    check = lambda result: [] if result["answer"] == "right" else ["wrong"]
    subject = agent(tmp_path, [submit("a"), submit("b"), submit("right")], check=check)
    assert subject.run("task") == {"answer": "right"}
    subject = agent(tmp_path, [submit("a"), submit("b"), submit("c"), submit("right")], check=check)
    assert stop_reason(subject) == "bad_output"


@pytest.mark.parametrize("name,path,decision", [
    ("repo.write_file", "sample-auth-api/app/auth.py", "allow"),
    ("repo.write_file", "sample-auth-api/tests/test_login.py", "deny"),
    ("repo.write_file", "sample-auth-api/app/../tests/test_login.py", "deny"),
    ("repo.write_file", "sample-auth-api/tests/TEST_LOGIN.py", "deny"),
    ("repo.write_file", "sample-auth-api/tests/test_login.py.", "deny"),
    ("repo.write_file", "../samples/sample-auth-api/app/auth.py", "deny"),
    ("repo.write_file", "C:/Windows/x", "deny"),
    ("repo.write_file", "sample-auth-api/app/a.py:stream", "deny"),
    ("repo.write_file", ".git/config", "deny"),
    ("repo.write_file", "sample-auth-api/pytest.ini", "deny"),
    ("repo.read_file", "sample-auth-api/tests/test_login.py", "allow"),
    ("repo.delete_file", "sample-auth-api/app/auth.py", "deny"),
    ("deploy", "x", "deny"),
    ("repo.apply_diff", "x", "deny"),
])
def test_guard(tmp_path, name, path, decision):
    got, reason = guard.decide(name, {"path": path}, root=tmp_path,
                               allowed={"repo.read_file", "repo.write_file"},
                               write_scope=["sample-auth-api/app/"], locked=["sample-auth-api/tests/test_login.py"])
    assert got == decision, reason


def test_lock_holds_even_inside_the_write_scope(tmp_path):
    got, reason = guard.decide("repo.write_file", {"path": "api/tests/t.py"}, root=tmp_path,
                               allowed={"repo.write_file"}, write_scope=["api/"], locked=["api/tests/t.py"])
    assert got == "deny" and "approved" in reason


def test_apply_diff_asks_a_person(tmp_path):
    assert guard.decide("repo.apply_diff", {}, root=tmp_path, allowed={"repo.apply_diff"})[0] == "ask"
