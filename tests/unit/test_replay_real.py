"""Replay the model answers of a real run: the same input gives the same result, at no token cost."""
import json
from pathlib import Path

from app.fake_backend import replay
from app.run import main

ROOT = Path(__file__).resolve().parents[2]
ANSWERS = {"R11.": "Giữ nguyên, chấp nhận ngoại lệ với R4",
           "R12.": "5 lần liên tiếp, đăng nhập đúng thì đặt lại về 0",
           "R13.": "Tự mở sau 15 phút", "R14.": "Giữ nguyên, ngoài phạm vi", "Approve": "y", "The diff": "n"}


def test_recorded_live_run_replays_to_the_same_result(tmp_path):
    def ask(question):
        return next(answer for start, answer in ANSWERS.items() if question.startswith(start))

    code = main(["Đăng nhập bằng email và mật khẩu, khoá tài khoản sau 5 lần nhập sai."], ask=ask,
                backend=replay(ROOT / "tests" / "fixtures" / "real-run.jsonl"), runs_dir=tmp_path)
    (run_dir,) = tmp_path.iterdir()
    state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
    assert code == 0, state["reason"]
    assert state["tokens"] == 130695
    assert len(state["steps"][6]["output"]["tests"]["passed"]) == 12
    assert state["steps"][7]["output"]["caught"] == ["TC-05", "TC-07", "TC-08"]
