"""The real-browser test catches the bugs: the buggy version fails 2 cases, the fixed one passes all 6, 12 screenshots.

Goes through the MCP server like the workflow does. Screenshots and results.json are written to evidence/02-playwright/.
"""
import json
import shutil
from pathlib import Path

import pytest

from app.mcp.client import PlaywrightClient
from app.ui_runner import caption, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
EVIDENCE = ROOT / "evidence" / "02-playwright"
AUTH = Path("sample-auth-api") / "app" / "auth.py"


def fixed_auth():
    """The fix is taken from the recorded model answer in the fixture."""
    turns = json.loads((FIXTURES / "login.json").read_text(encoding="utf-8"))["code:auth-api"]
    return next(c["input"]["content"] for t in turns for c in t["calls"]
                if c["input"].get("path") == "sample-auth-api/app/auth.py" and "content" in c["input"])


@pytest.fixture(scope="module")
def evidence(tmp_path_factory):
    fixed = shutil.copytree(ROOT / "samples", tmp_path_factory.mktemp("fixed") / "repos")
    (fixed / AUTH).write_text(fixed_auth(), encoding="utf-8", newline="\n")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    for old in EVIDENCE.glob("*.png"):
        old.unlink()
    results = {}
    with PlaywrightClient(FIXTURES / "ui_cases.json", ROOT / "samples", fixed, EVIDENCE) as browser:
        for version in ("before", "after"):
            output, ok = browser.call("playwright.run_tests", {"version": version})
            assert ok, output
            for r in json.loads(output):
                results.setdefault(r["id"], {})[version] = {k: r[k] for k in ("expected", "actual", "passed")}
                saved, ok = browser.call("playwright.screenshot", {"version": version, "case": r["id"]})
                assert ok, saved
    (EVIDENCE / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    return results


def failed(results, version):
    return [case for case, r in results.items() if not r[version]["passed"]]


def test_buggy_version_fails_exactly_two_cases(evidence):
    assert len(evidence) == 6
    assert failed(evidence, "before") == ["TC-04", "TC-05"]
    assert evidence["TC-04"]["before"]["actual"] == "Tài khoản đang bị khoá"
    assert evidence["TC-05"]["before"]["actual"] == "Tài khoản đã bị khoá"


def test_fixed_version_passes_all_six(evidence):
    assert failed(evidence, "after") == []


def test_twelve_screenshots_and_the_failure_is_visible(evidence):
    images = sorted(p.name for p in EVIDENCE.glob("*.png"))
    assert images == sorted(f"TC-0{n}-{v}.png" for n in range(1, 7) for v in ("before", "after"))
    for case in ("TC-04", "TC-05"):
        before, after = ((EVIDENCE / f"{case}-{v}.png").read_bytes() for v in ("before", "after"))
        assert before.startswith(b"\x89PNG") and before != after


def test_the_caption_never_covers_what_the_page_shows():
    """A page taller than the viewport (a line added at the bottom) keeps the note below it; the picture grows."""
    html = ("<body style='margin:0;padding:16px 40px;height:330px'><div style='height:300px'></div>"
            "<div id='last'>Hãy thử lại sau 15 phút</div></body>")
    case = {"id": "TC-01", "steps": [], "message": "line one\nline two\nline three"}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 440, "height": 330})
        page.set_content(html)
        caption(page, case, "after the change", "", True)
        last, box = page.locator("#last").bounding_box(), page.locator("pre").bounding_box()
        assert box["y"] >= last["y"] + last["height"]
        assert page.evaluate("document.documentElement.scrollHeight") >= box["y"] + box["height"]
        browser.close()
