"""report.docx and test-cases.xlsx reopen, have the right row counts and embedded images. Samples in evidence/04-export/.

The data comes from a 10-step run replaying the recorded model answers of a real run.
"""
import json
import shutil
from pathlib import Path

import pytest
from docx import Document
from openpyxl import load_workbook

from app.export import REPORT, SHEETS, build_sheets
from app.fake_backend import replay
from app.run import main

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence" / "04-export"


def answer(question):
    """Answer exactly as the recorded run did."""
    answers = json.loads((ROOT / "tests" / "fixtures" / "real-run.answers.json").read_text(encoding="utf-8"))
    return next(value for start, value in answers.items() if question.startswith(start))


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    runs = tmp_path_factory.mktemp("runs")
    code = main(["Đăng nhập bằng email và mật khẩu, khoá tài khoản sau 5 lần nhập sai."], ask=answer,
                backend=replay(ROOT / "tests" / "fixtures" / "real-run.jsonl"), runs_dir=runs)
    assert code == 0
    (run_dir,) = runs.iterdir()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    for name in (REPORT, SHEETS):
        shutil.copy(run_dir / name, EVIDENCE / name)
    return run_dir, json.loads((run_dir / "state.json").read_text(encoding="utf-8"))


def test_report_opens_with_all_sections_and_images(run):
    run_dir, state = run
    document = Document(EVIDENCE / REPORT)
    headings = [p.text for p in document.paragraphs if p.style.name == "Heading 1"]
    assert [h.split(". ")[1] for h in headings] == [
        "Requirement", "Spec", "Test cases", "Test results", "Screenshots", "Review", "Code changes",
        "Tokens and time per step"]
    screenshots = list((run_dir / "evidence").glob("*.png"))
    assert len(screenshots) >= 12
    assert len(document.inline_shapes) == len(screenshots)
    spec, cases, results = document.tables[0], document.tables[1], document.tables[2]
    assert len(spec.rows) == 1 + len(state["steps"][3]["output"]["requirements"])
    assert len(cases.rows) == len(results.rows) == 1 + len(state["steps"][4]["output"]["cases"])
    assert len(document.tables[-1].rows) == 1 + 10


def test_workbook_opens_with_cases_and_tokens(run):
    _, state = run
    book = load_workbook(EVIDENCE / SHEETS)
    assert book.sheetnames == ["Test cases", "Tokens and time"]
    cases, tokens = book.worksheets
    assert cases.max_row == 1 + len(state["steps"][4]["output"]["cases"])
    assert tokens.max_row == 1 + 10 + 1  # header, 10 steps, total row
    assert tokens.cell(tokens.max_row, 5).value == state["tokens"]
    assert sum(tokens.cell(row, 5).value for row in range(2, tokens.max_row)) == state["tokens"]


def test_model_text_never_becomes_a_formula(run, tmp_path):
    state = json.loads(json.dumps(run[1]))
    state["steps"][4]["output"]["cases"][0]["scenario"] = '=HYPERLINK("http://x","y")\x00'
    build_sheets(state, tmp_path / "x.xlsx")
    cell = load_workbook(tmp_path / "x.xlsx").worksheets[0].cell(2, 3)
    assert cell.data_type == "s" and cell.value == '=HYPERLINK("http://x","y")'
