"""Export report.docx and test-cases.xlsx from state.json and the folder of one run."""
import re
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

REPORT, SHEETS = "report.docx", "test-cases.xlsx"
ROLE_OF_STEP = {1: "repo", 3: "spec", 4: "tc", 5: "orch", 6: "code", 8: "rev"}
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def clean(value):
    """Text written by the model may hold characters Office files refuse."""
    return CONTROL.sub("", value) if isinstance(value, str) else value


def result_word(result):
    return "not run" if result is None else "pass" if result else "fail"


def data(state):
    """Collect what both files need."""
    out = [s.get("output") or {} for s in state["steps"]]
    spec, cases, code, evidence = out[3], out[4]["cases"], out[6], out[7]["results"]

    def pytest_result(case_id):
        prefix = "test_" + case_id.lower().replace("-", "")
        names = {name: passed for passed, key in ((True, "passed"), (False, "failed"))
                 for name in code["tests"][key] if name.startswith(prefix)}
        return all(names.values()) if names else None

    rows = [{**c, "pytest": pytest_result(c["id"]),
             "before": evidence.get(c["id"], {}).get("before", {}).get("passed"),
             "after": evidence.get(c["id"], {}).get("after", {}).get("passed")} for c in cases]
    steps = []
    for entry in state["steps"]:
        role = ROLE_OF_STEP.get(entry["n"])
        config = state["config"][role] if role else {}
        steps.append({"n": entry["n"], "name": entry["name"], "model": config.get("model", ""),
                      "effort": config.get("effort", ""), "tokens": entry["tokens"], "seconds": entry["seconds"]})
    return {"spec": spec, "cases": rows, "code": code, "review": out[8], "steps": steps,
            "total_tokens": state["tokens"]}


def actions(case):
    return "; ".join(f"skip {s['minutes']} minutes" if s["action"] == "advance"
                     else f"log in {s['email']} / {s['password']} x{s.get('times', 1)}" for s in case["steps"])


def add_table(document, headers, rows):
    table = document.add_table(rows=1, cols=len(headers), style="Light Grid Accent 1")
    for cell, text in zip(table.rows[0].cells, headers):
        cell.text = text
    for row in rows:
        for cell, text in zip(table.add_row().cells, row):
            cell.text = clean(str(text))
    return table


def build_report(state, run_dir, path):
    d, run_dir = data(state), Path(run_dir)
    document = Document()
    document.styles["Normal"].font.size = Pt(10)
    document.add_heading("Implementation report", 0)
    document.add_paragraph(f"Run {state['run_id']}")

    document.add_heading("1. Requirement", 1)
    document.add_paragraph(clean(state["request"]))

    document.add_heading("2. Spec", 1)
    add_table(document, ["ID", "Text", "Source"], [
        (r["id"], r["text"], f"{r['file']}:{r['line']}" if r.get("quote") else "") for r in d["spec"]["requirements"]])

    document.add_heading("3. Test cases", 1)
    add_table(document, ["ID", "Requirement", "Scenario", "Expected result"],
              [(c["id"], c["requirement"], c["scenario"], c["expected"]) for c in d["cases"]])

    document.add_heading("4. Test results", 1)
    tests = d["code"]["tests"]
    document.add_paragraph(f"pytest after the change: {len(tests['passed'])} passed, {len(tests['failed'])} failed. "
                           f"Self-fixes: {d['code']['fixes']}.")
    add_table(document, ["ID", "pytest", "On the page, before", "On the page, after"],
              [(c["id"], result_word(c["pytest"]), result_word(c["before"]), result_word(c["after"]))
               for c in d["cases"]])

    document.add_heading("5. Screenshots", 1)
    for case in d["cases"]:
        images = [run_dir / "evidence" / f"{case['id']}-{v}.png" for v in ("before", "after")]
        if not any(i.exists() for i in images):
            continue
        document.add_heading(clean(f"{case['id']}: {case['scenario']}"), 2)
        table = document.add_table(rows=2, cols=2)
        for column, (label, image) in enumerate(zip(("Before the change", "After the change"), images)):
            table.cell(0, column).text = label
            if image.exists():
                table.cell(1, column).paragraphs[0].add_run().add_picture(str(image), width=Inches(3))

    document.add_heading("6. Review", 1)
    document.add_paragraph(clean(d["review"]["verdict"]))
    if d["review"]["findings"]:
        add_table(document, ["Severity", "File", "Comment"],
                  [(f["severity"], f["file"], f["comment"]) for f in d["review"]["findings"]])

    document.add_heading("7. Code changes", 1)
    diff = (run_dir / "diff.patch").read_text(encoding="utf-8")
    run = document.add_paragraph().add_run(clean(diff[:40_000]))
    run.font.name, run.font.size = "Consolas", Pt(8)
    if len(diff) > 40_000:
        document.add_paragraph("The diff is longer than what is printed here, see diff.patch.")

    document.add_heading("8. Tokens and time per step", 1)
    add_table(document, ["Step", "Name", "Model", "Effort", "Tokens", "Seconds"],
              [(s["n"], s["name"], s["model"], s["effort"], s["tokens"], s["seconds"]) for s in d["steps"]])
    document.add_paragraph(f"Total tokens: {d['total_tokens']}. Time excludes waiting for a person to answer.")
    document.save(path)


def add_sheet(sheet, headers, rows, widths):
    sheet.append(headers)
    for row in rows:
        sheet.append([clean(v) for v in row])
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # text starting with "=" stays text, it does not become a formula
    for cell in sheet[1]:
        cell.font, cell.fill = Font(bold=True), PatternFill("solid", fgColor="DDE5F0")
    for row in sheet.iter_rows():
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    for letter, width in zip("ABCDEFGH", widths):
        sheet.column_dimensions[letter].width = width
    sheet.freeze_panes = "A2"


def build_sheets(state, path):
    d = data(state)
    book = Workbook()
    book.active.title = "Test cases"
    add_sheet(book.active, ["ID", "Requirement", "Scenario", "Expected result", "Actions on the page", "pytest",
                            "Before", "After"],
              [(c["id"], c["requirement"], c["scenario"], c["expected"], actions(c), result_word(c["pytest"]),
                result_word(c["before"]), result_word(c["after"])) for c in d["cases"]],
              [8, 9, 40, 40, 44, 9, 14, 13])
    rows = [(s["n"], s["name"], s["model"], s["effort"], s["tokens"], s["seconds"]) for s in d["steps"]]
    rows.append(("", "Total", "", "", d["total_tokens"], round(sum(s["seconds"] for s in d["steps"]), 1)))
    add_sheet(book.create_sheet("Tokens and time"), ["Step", "Name", "Model", "Effort", "Tokens", "Seconds"], rows,
              [7, 18, 20, 9, 10, 8])
    book.save(path)


def build(state, run_dir):
    """Create both files in the folder of the run."""
    run_dir = Path(run_dir)
    build_report(state, run_dir, run_dir / REPORT)
    build_sheets(state, run_dir / SHEETS)
    return [REPORT, SHEETS]
