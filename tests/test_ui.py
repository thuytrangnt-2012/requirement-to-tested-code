"""Click through the whole flow in a real browser: hit the cap, reload, continue, switch language, open every tab.

The model is replayed from a recorded real run, so no tokens are spent; MCP, git, pytest and Playwright are real.
Each screen is saved to evidence/05-ui/. Build first: npm --prefix web run build
"""
import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient
from playwright.sync_api import expect

from app import guard, orchestrator, rag
from app.main import TOOLS, create_app
from app.ui_runner import free_port, sync_playwright  # sets the browser path
from app.workflow import STEPS, check_ui

ROOT = Path(__file__).resolve().parents[1]
REPLAY = ROOT / "tests" / "fixtures" / "real-run.jsonl"
EVIDENCE = ROOT / "evidence" / "05-ui"
TABS = ["run", "cfg", "repo", "sub", "orch", "mcp", "rag", "skill", "trace", "hist", "arch"]
CHOICES = {"R11": "Giữ nguyên, chấp nhận ngoại lệ với R4", "R12": "5 lần liên tiếp, đăng nhập đúng thì đặt lại về 0",
           "R14": "Giữ nguyên, ngoài phạm vi"}
NODE = shutil.which("node") or r"C:\Program Files\nodejs\node.exe"
VIETNAMESE = re.compile("[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]", re.IGNORECASE)
SLOW = 120_000  # the code step runs real pytest and a real browser


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    assert (ROOT / "web" / "dist" / "index.html").is_file(), "not built: npm --prefix web run build"
    port, runs = free_port(), tmp_path_factory.mktemp("runs")
    app = create_app(replay_file=REPLAY, runs_dir=runs)
    web = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning",
                                        timeout_graceful_shutdown=2))
    thread = threading.Thread(target=web.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not web.started:
        assert time.monotonic() < deadline, "the server did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", runs
    web.should_exit = True
    thread.join(15)


def test_whole_flow_in_the_browser(server):
    url, runs = server
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    for old in EVIDENCE.glob("*.png"):
        old.unlink()
    problems = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720}, accept_downloads=True)
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)

        def shot(name):
            page.screenshot(path=str(EVIDENCE / f"{name}.png"))

        def see(test_id, timeout=30_000):
            expect(page.get_by_test_id(test_id)).to_be_visible(timeout=timeout)

        def tab(name):
            page.get_by_test_id(f"tab-{name}").click()

        def fits(*widths):
            for width in widths:
                page.set_viewport_size({"width": width, "height": 800})
                extra = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                assert extra <= 0, f"at {width}px the open screen overflows by {extra}px"
            page.set_viewport_size({"width": 1280, "height": 720})

        def state():
            (run_dir,) = runs.iterdir()
            return json.loads((run_dir / "state.json").read_text(encoding="utf-8"))

        # --- set a low cap and run: it must stop before the Spec call
        page.goto(url)
        see("request")
        shot("01-yeu-cau")
        tab("cfg")
        page.get_by_test_id("max-tokens").fill("23000")
        shot("02-cau-hinh")
        tab("run")
        page.get_by_test_id("request").fill("Đăng nhập bằng email và mật khẩu, khoá tài khoản sau 5 lần nhập sai.")
        # code scores complexity while typing; the suggestion applies only when clicked
        expect(page.get_by_test_id("complexity")).to_contain_text("Vừa (6/9)")
        page.get_by_test_id("complexity").get_by_text("Vì sao và gợi ý gì").click()
        page.get_by_test_id("use-suggestion").click()
        expect(page.get_by_test_id("use-suggestion")).to_have_text("Đang dùng gợi ý")
        shot("34-do-phuc-tap")
        tab("cfg")
        expect(page.get_by_test_id("model-repo")).to_have_value("claude-haiku-5-5")
        expect(page.get_by_test_id("model-code")).to_have_value("claude-sonnet-5-6")
        tab("run")
        page.get_by_test_id("request").fill("Đăng nhập bằng email và mật khẩu, khoá tài khoản sau 5 lần nhập sai.")
        page.get_by_test_id("start").click()
        see("stopped")
        expect(page.get_by_test_id("reason")).to_contain_text("token_budget")
        expect(page.get_by_test_id("node-spec")).to_have_attribute("data-state", "stop")
        stopped = state()
        assert stopped["next_step"] == 3 and stopped["tokens"] <= 23000
        total = page.get_by_test_id("total-tokens").inner_text()
        shot("03-cham-tran")
        page.get_by_test_id("lang").click()
        expect(page.get_by_test_id("reason")).to_contain_text("token_budget: used 21678, the next call needs about")
        page.get_by_test_id("lang").click()

        # --- reload: the state is still there
        page.reload()
        see("stopped")
        expect(page.get_by_test_id("total-tokens")).to_have_text(total)
        expect(page.get_by_test_id("node-repo")).to_have_attribute("data-state", "done")

        # --- raise the cap and continue
        page.get_by_test_id("max-tokens").fill("200000")
        page.get_by_test_id("resume").click()
        see("question-R11")
        expect(page.get_by_test_id("send")).to_be_disabled()
        for question, choice in CHOICES.items():
            page.get_by_test_id(f"question-{question}").get_by_role("button", name=choice, exact=True).click()
        fits(390, 320)
        page.get_by_label("Câu trả lời khác R13").fill("Tự mở sau 15 phút")
        shot("04-spec-cau-hoi")
        page.get_by_test_id("send").click()

        # --- waiting for approval, reload while waiting
        see("approve", SLOW)
        expect(page.get_by_test_id("node-ok")).to_have_attribute("data-state", "you")
        page.reload()
        see("approve")
        fits(390, 320)
        shot("05-duyet-test-case")
        page.get_by_test_id("approve").click()

        # --- running must be obvious: spreading ring, spinning icon, blinking text
        expect(page.get_by_test_id("node-code")).to_have_attribute("data-state", "run")
        moving = "n => [...n.querySelectorAll('*')].map(e => getComputedStyle(e).animationName).filter(a => a !== 'none')"
        assert {"ring", "burst", "blink", "spin"} <= set(page.get_by_test_id("node-code").evaluate(moving))
        expect(page.get_by_test_id("node-code").locator('[data-link="running"] circle animateMotion')).to_have_count(1)
        # the link into the running step moves; finished and not-yet-reached links stand still
        for node, link in (("orch", "success"), ("code", "running"), ("rev", "pending")):
            expect(page.get_by_test_id(f"node-{node}").locator("[data-link]")).to_have_attribute("data-link", link)
        assert not page.get_by_test_id("node-repo").evaluate(moving)
        shot("24-dang-chay")

        # --- write code, run tests, review, then ask to apply
        see("apply", SLOW)
        expect(page.get_by_test_id("node-pw")).to_have_attribute("data-state", "done")
        shot("06-bang-chung")
        page.get_by_test_id("shot-TC-05").click()
        for label in ("TC-05 Trước khi sửa", "TC-05 Sau khi sửa"):
            image = page.get_by_role("dialog").get_by_alt_text(label)
            expect(image).to_be_visible()
            page.wait_for_function("img => img.complete && img.naturalWidth > 0", arg=image.element_handle())
        shot("07-truoc-sau")
        page.keyboard.press("Escape")
        page.get_by_test_id("apply").scroll_into_view_if_needed()
        shot("08-review-diff")
        page.get_by_test_id("skip-apply").click()

        # --- done: the exported files download
        see("finished")
        expect(page.get_by_test_id("node-out")).to_have_attribute("data-state", "done")
        assert state()["status"] == "done"
        assert state()["steps"][9]["output"]["applied"] is False
        shot("09-xuat-file")
        for name in ("report.docx", "test-cases.xlsx"):
            with page.expect_download() as download:
                page.get_by_test_id(f"file-{name}").click()
            assert Path(download.value.path()).read_bytes().startswith(b"PK")

        # --- open every tab
        for number, name in enumerate(TABS, 10):
            tab(name)
            expect(page.get_by_test_id(f"tab-{name}")).to_have_attribute("aria-selected", "true")
            expect(page.locator("main")).not_to_be_empty()
            shot(f"{number}-tab-{name}")
        tab("orch")
        expect(page.locator("main")).to_contain_text("code:auth-api")
        expect(page.locator("main")).to_contain_text("sample-auth-api/app/")
        expect(page.locator("main")).to_contain_text("Độ phức tạp: Vừa (6/9)")
        tab("mcp")
        expect(page.get_by_test_id("perm-repo.delete_file")).to_have_text("deny")
        tab("rag")
        expect(page.locator("main")).to_contain_text("không tìm thấy")
        tab("skill")
        expect(page.locator("main").get_by_text("Đã nạp", exact=True)).to_have_count(3)

        # --- switch language, kept after reload; a click anywhere in the switch toggles, even on the active half
        tab("run")
        for heading in ("Requirement → code", "Yêu cầu → code"):
            page.get_by_test_id("lang").click(position={"x": 6, "y": 6})
            expect(page.get_by_role("heading", level=1)).to_have_text(heading)
        page.get_by_test_id("lang").click()
        expect(page.get_by_role("heading", level=1)).to_have_text("Requirement → code")
        expect(page.get_by_test_id("tab-hist")).to_have_text("History")
        expect(page.get_by_test_id("status")).to_have_text("Finished")
        shot("21-tieng-anh")
        page.reload()
        expect(page.get_by_test_id("tab-hist")).to_have_text("History")
        tab("hist")
        see("from-7")
        shot("22-tieng-anh-lich-su")
        tab("trace")
        machine = ("run_start", "step_start", "step_end", "model", "tool", "note", "reset", "skill", "test", "run_end",
                   "retry", "rejected_output")
        lines = [line for kind in machine for line in page.locator(f'[data-kind="{kind}"]').all_inner_texts()]
        assert len(lines) > 50
        # two places carry the model's words verbatim: the spec table printed before approval, and the review comments
        prose = set(page.locator('[data-kind="note"]').filter(has_text=re.compile(r"^\[(review|harness\] spec:)")).all_inner_texts())
        # drop the review, the spec table, the typed requirement, and model-sent values quoted in “…”
        left = [line for line in lines if line not in prose
                and VIETNAMESE.search(re.sub("“[^”]*”", "", line.split("requirement: ")[0]))]
        assert not left, left[:10]
        tab("hist")
        page.get_by_test_id("lang").click()

        # --- reload stays on the same tab; the browser's back button changes tabs
        tab("trace")
        tab("skill")
        assert page.url.endswith("#/skill")
        page.reload()
        expect(page.get_by_test_id("tab-skill")).to_have_attribute("aria-selected", "true")
        expect(page.locator("main")).to_contain_text("Dùng khi cần tóm tắt stack")
        page.go_back()
        expect(page.get_by_test_id("tab-trace")).to_have_attribute("aria-selected", "true")
        tab("skill")
        page.get_by_test_id("lang").click()
        expect(page.locator("main")).to_contain_text("Use to summarise a repo's stack")
        expect(page.locator("main")).not_to_contain_text("Dùng khi")
        page.get_by_test_id("lang").click()

        # --- dark theme: switch, still dark after reload
        theme = lambda: page.evaluate("document.documentElement.dataset.theme")
        assert theme() == "light"
        page.get_by_test_id("theme").click()
        assert theme() == "dark"
        page.reload()
        see("theme")
        assert theme() == "dark"
        for number, name in enumerate(["run", "mcp", "cfg", "arch"], 25):
            tab(name)
            expect(page.get_by_test_id(f"tab-{name}")).to_have_attribute("aria-selected", "true")
            shot(f"{number}-toi-{name}")
        page.get_by_test_id("theme").click()
        assert theme() == "light"
        tab("hist")

        # --- history: rerun from the Evidence step, earlier tokens still count
        before = state()["tokens"]
        page.get_by_test_id("from-7").click()
        see("apply", SLOW)
        assert state()["tokens"] > before
        page.get_by_test_id("skip-apply").click()
        see("finished")

        # --- narrow screens: no tab overflows, on phone or tablet
        for width in (390, 768):
            page.set_viewport_size({"width": width, "height": 800})
            for name in TABS:
                tab(name)
                expect(page.get_by_test_id(f"tab-{name}")).to_have_attribute("aria-selected", "true")
                extra = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                assert extra <= 0, f"tab {name} at {width}px overflows by {extra}px"
                if width == 390 and name in ("run", "hist"):
                    shot(f"{29 if name == 'run' else 30}-dien-thoai-{name}")
        page.set_viewport_size({"width": 1280, "height": 720})

        # --- pause midway (cap on the Settings tab back to default)
        tab("cfg")
        page.get_by_test_id("max-tokens").fill("200000")
        tab("run")
        page.get_by_role("button", name="Yêu cầu mới").click()
        page.get_by_test_id("request").fill("Đăng nhập bằng email và mật khẩu, khoá tài khoản sau 5 lần nhập sai.")
        page.get_by_test_id("start").click()
        see("question-R11", SLOW)
        page.get_by_test_id("pause").click()
        see("stopped")
        expect(page.get_by_test_id("reason")).to_contain_text("paused")
        shot("23-tam-dung")
        browser.close()

    assert not problems, problems
    assert len(list(EVIDENCE.glob("*.png"))) == 31 and not problems


def test_pipeline_simulation(server):
    """The #/demo page: every button changes node and link states correctly, also with branches."""
    url, _ = server
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        problems = []
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.goto(f"{url}/#/demo")

        def press(name):
            page.get_by_test_id(f"demo-{name}").click()

        def links():
            return [e.get_attribute("data-link") for e in page.locator('[data-testid="demo-graph"] [data-link]').all()]

        def states(*ids):
            return [page.get_by_test_id(f"demo-node-{i}").get_attribute("data-state") for i in ids]

        expect(page.get_by_test_id("demo-status")).to_have_text("Chưa chạy.")
        expect(page.locator('[data-testid="demo-graph"] [data-link]')).to_have_count(5)  # vẽ sau khi đo bề rộng
        assert links() == ["pending"] * 5
        press("next")
        press("next")
        press("next")
        assert states("req", "spec", "api", "web") == ["done", "done", "run", "idle"]
        assert links() == ["success", "running", "pending", "pending", "pending"]

        # three styles of running line
        running = page.locator('[data-testid="demo-graph"] [data-link="running"]')
        expect(running).to_have_attribute("data-flow", "dot")  # the default, also the style of the app's step bar
        for style, moving in (("dash", "[stroke-dasharray='6 6']"), ("sweep", ".stroke-link-glint"),
                              ("chevrons", "animateMotion"), ("dot", "circle animateMotion")):
            press(f"flow-{style}")
            expect(running).to_have_attribute("data-flow", style)
            assert running.locator(moving).count() >= 1
            page.screenshot(path=str(EVIDENCE / f"31-demo-{style}.png"))

        # the dot really moves, from left to right
        dot = running.locator("circle")
        seen = []
        for _ in range(4):
            seen.append(round(dot.bounding_box()["x"]))
            page.wait_for_timeout(170)
        assert len(set(seen)) >= 3, seen

        press("fail")
        assert states("api") == ["fail"]
        assert links() == ["success", "error", "pending", "pending", "pending"]
        expect(page.get_by_test_id("demo-next")).to_be_disabled()
        press("reset")
        assert links() == ["pending"] * 5

        # two branches: split and merge with curves; one branch failing leaves the other finished
        page.get_by_test_id("demo-branch").check()
        assert len(links()) == 7
        for _ in range(3):
            press("next")
        assert states("api", "web") == ["run", "run"]
        assert links().count("running") == 2
        page.evaluate("document.documentElement.dataset.theme = 'dark'")
        page.wait_for_timeout(400)  # buttons change colour with a transition
        page.screenshot(path=str(EVIDENCE / "32-demo-nhanh-chay.png"))
        page.evaluate("document.documentElement.dataset.theme = 'light'")
        press("fail")
        assert states("api", "web", "merge") == ["done", "fail", "idle"]
        assert sorted(links()) == ["error", "pending", "pending", "pending", "pending", "success", "success"]
        page.screenshot(path=str(EVIDENCE / "33-demo-nhanh-loi.png"))

        press("reset")
        press("auto")
        expect(page.get_by_test_id("demo-status")).to_have_text("Đã xong mọi chặng.", timeout=20_000)
        assert links() == ["success"] * 7
        browser.close()
    assert not problems, problems


def test_every_server_message_has_a_vietnamese_version():
    """server-text.ts translates every sentence the server produces; taken from the real code where it can be called."""
    cases = [{"id": "TC-01", "steps": [{"action": "login"}, {"action": "advance", "minutes": 0}], "message": ""}]
    messages = [guard.decide(name, args, root=ROOT, allowed=allowed, write_scope=["app/"], locked=["app/x.py"])[1]
                for name, args, allowed in (("repo.delete_file", {}, set()), ("repo.read_file", {}, set()),
                                            ("repo.apply_diff", {}, {"repo.apply_diff"}),
                                            ("repo.read_file", {"path": "../x"}, {"repo.read_file"}),
                                            ("repo.write_file", {"path": "app/x.py"}, {"repo.write_file"}),
                                            ("repo.write_file", {"path": "y.py"}, {"repo.write_file"}))]
    messages += check_ui(cases[0])
    plan = [{"repo": "sample-web", "goal": "", "write": ["sample-web/a.js", "x.js"], "cases": ["TC-9"], "tasks": []},
            {"repo": "sample-web", "goal": "g", "write": []}, {"repo": "nothing", "goal": "g", "write": []}]
    messages += orchestrator.check_plan(plan + [plan[0]], ROOT / "samples", ["sample-web"], ["sample-web/"], ["TC-01"])
    messages += orchestrator.check_plan([], ROOT / "samples", [], [])
    messages += [rag.check_quote({"a.md": "x"}, *args) for args in (("b.md", 1, "x"), ("a.md", 1, ""), ("a.md", 1, "y"))]
    messages += [f"running from step 3: {name}" for name in ("Spec",)] + [n for n in STEPS if n not in ("Spec", "Orchestrator", "Review")]
    messages += [
        "paused: paused by the user", "interrupted by the user",
        "token_budget: used 21678, the next call needs about 3676, limit 23000",
        "step_token_budget: this step used 1, the next call needs about 2, step limit 3",
        "max_turns: code used up its 20 turns", "no_progress: code asked for the same repo.read_file call 3 times",
        "rejected: test cases not approved, rerun from step 4 to write them again", "no_answer: a person needs to answer: answer R1",
        "copy reset to the start of step 3 (40600ced), half-written files removed", "copied sample-web to runs/a/workspace/",
        "locked sample-auth-api/tests/test_login.py", "tests failing, self-fix 1/2",
        "tests still failing after 2 self-fixes; you decide at step 9",
        "screenshots in runs/a/evidence/; failed before and passed after: NONE (the tests prove nothing yet)",
        "exported report.docx to runs/a/", "WARNING: tests are failing (pytest failed 1, on the page failed 2).",
        "repo.read_file failed (attempt 1): RuntimeError: the CLI returned no structured output",
        "Error executing tool read_file: no such file: a.py", "you declined",
        "no tool was called; call submit when done", "missing verdict", "badly formed code: R12a",
        "bad_output: badly formed code: R12a; badly formed code: R13a", "1 to 12 test cases are needed",
        "function test_tc01... is missing for TC-01",
        "model_error: the CLI reported an error (error_during_execution): x", "model_error: timed out",
        "20261230-1 is running, wait or pause it", "this question is no longer waiting",
        "severity must be high, medium or low: urgent", "complexity: medium (6/9)",
        "suggested model/effort (not applied): repo=claude-haiku-5-5/low", "plan accepted: 2 workers, no shared file",
        "assigned code:web: writes sample-web/login.js", "started: fix the page", "done",
        "tests failing, self-fix 1/2: TC-04, TC-05 back to code:auth-api; unchanged: code:web",
        "browser, after the change: 6/6 passed", "pytest: 4 passed, 2 failed (exit 1): test_tc04, test_tc05",
        'search "lock": not found', "Is it locked? Answer: yes",
    ]
    script = (f"import {{ serverText }} from {json.dumps((ROOT / 'web/src/server-text.ts').as_uri())};"
              "let data = ''; process.stdin.setEncoding('utf8'); process.stdin.on('data', d => data += d);"
              "process.stdin.on('end', () => console.log(JSON.stringify(JSON.parse(data).map(m => serverText(m, 'vi')))))")
    done = subprocess.run([NODE, "--input-type=module", "-e", script], input=json.dumps(messages), capture_output=True,
                          text=True, encoding="utf-8", timeout=60, check=True)
    vietnamese = json.loads(done.stdout)
    left = [before for before, after in zip(messages, vietnamese) if before == after]
    assert not left, left


def test_server_refuses_other_sites_and_other_files(tmp_path):
    client = TestClient(create_app(replay_file=REPLAY, runs_dir=tmp_path), base_url="http://127.0.0.1")
    body = {"request": "thử"}
    assert client.post("/api/runs", json=body, headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.get("/api/runs", headers={"Host": "evil.example"}).status_code == 400
    assert client.post("/api/runs", content=json.dumps(body), headers={"Content-Type": "text/plain"}).status_code == 422
    (tmp_path / "abc").mkdir()
    (tmp_path / "abc" / "state.json").write_text("{}", encoding="utf-8")
    for name in ("state.json", "../abc/state.json", "workspace/.git/config", "evidence/../state.json"):
        assert client.get(f"/api/runs/abc/files/{name}").status_code == 404
    for bad in ("a.b", "x" * 61, "khong-co"):
        assert client.get(f"/api/runs/{bad}").status_code == 404
    assert list(tmp_path.iterdir()) == [tmp_path / "abc"]


def test_permission_table_matches_the_guard(tmp_path):
    """The MCP tab must not disagree with the rules guard enforces."""
    for row in TOOLS:
        for name in row["tools"]:
            granted = set() if row["permission"] == "deny" else {name}
            args = {"path": "a/b.py"} if re.match(r"repo\.(list|read|search|write|delete)", name) else {}
            decision, reason = guard.decide(name, args, root=tmp_path, allowed=granted, write_scope=["a/"])
            assert decision == row["permission"], (name, reason)
