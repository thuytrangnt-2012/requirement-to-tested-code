"""Run test cases on the login page with Playwright (based on mock/evidence.py).

A test case is data, not code written by the model:
  {"id": "TC-04", "steps": [{"action": "login", "email": ..., "password": ..., "times": 5},
                            {"action": "advance", "minutes": 15}, ...], "message": "text the page must show"}
"""
import contextlib
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
API_REPO, WEB_REPO = "sample-auth-api", "sample-web"
WEB = "http://127.0.0.1:5500"  # origin the sample API allows; the page is served from disk, no port is opened
VIEWPORT = {"width": 440, "height": 330}

if (PROJECT.parent / ".browsers").is_dir():  # browser already downloaded on the development machine
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(PROJECT.parent / ".browsers"))

from playwright.sync_api import sync_playwright  # noqa: E402


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def api_server(folder):
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")}
    with tempfile.TemporaryFile() as log:
        server = subprocess.Popen(
            [sys.executable, str(PROJECT / "app" / "serve_sample.py"), str(port)], cwd=Path(folder) / API_REPO,
            stdin=subprocess.DEVNULL, stdout=log, stderr=log, env={**env, "PYTHONDONTWRITEBYTECODE": "1"})
        try:
            deadline = time.monotonic() + 20
            while True:
                try:
                    call(base, "/_test/reset")
                    break
                except OSError:
                    if server.poll() is not None or time.monotonic() > deadline:
                        log.seek(0)
                        tail = log.read().decode(errors="replace").strip().splitlines()[-1:]
                        raise RuntimeError(f"the API did not start: {' '.join(tail)}")
                    time.sleep(0.1)
            yield base
        finally:
            server.kill()
            server.wait()


def call(base, path):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # bypass the machine's proxy
    with opener.open(urllib.request.Request(base + path, method="POST"), timeout=5) as response:
        response.read()


def router(web_folder, api):
    """The page may only call its own API; every other address is blocked."""
    web_folder = Path(web_folder).resolve()

    def handle(route):
        url = route.request.url
        if url.startswith(api + "/"):
            return route.continue_()
        if url.startswith(WEB + "/"):
            name = url[len(WEB) + 1:].split("?")[0] or "index.html"
            file = (web_folder / name).resolve()
            if file.is_relative_to(web_folder) and file.is_file():
                return route.fulfill(path=str(file))
            return route.fulfill(status=404, body="")
        return route.abort()

    return handle


def run_case(page, base, case):
    """Returns the text the page shows after the last login."""
    call(base, "/_test/reset")
    page.goto(WEB + "/")
    message = ""
    for step in case["steps"]:
        if step["action"] == "advance":
            call(base, f"/_test/advance?minutes={float(step['minutes'])}")
            continue
        for _ in range(int(step.get("times") or 1)):
            page.fill("#email", step["email"])
            page.fill("#password", step["password"])
            with page.expect_response(lambda r: r.url == f"{base}/login" and r.request.method == "POST"):
                page.click("#submit")
            page.wait_for_function("document.getElementById('msg').innerText.trim() !== ''")
            message = page.inner_text("#msg")
    return message


def caption(page, case, label, actual, passed):
    """The test runner's note at the foot of the screenshot, so the picture says what it proves."""
    minutes = sum(float(s["minutes"]) for s in case["steps"] if s["action"] == "advance")
    note = (f"{case['id']} · {label} · {'PASS' if passed else 'FAIL'}\n"
            f"Simulated clock: +{minutes:g} minutes\nExpected: {case['message']}")
    page.evaluate("""note => {
        // the note goes after the page, never over it: the line to prove may sit at the bottom
        const body = document.body, pad = getComputedStyle(body);
        body.style.height = 'auto';
        const box = document.createElement('pre');
        box.textContent = note;
        box.style.cssText = `margin:12px -${pad.paddingRight} -${pad.paddingBottom} -${pad.paddingLeft};padding:8px 40px;`
            + 'font:12px/1.5 Consolas,monospace;white-space:pre-wrap;color:#5b616b;background:#fff;border-top:1px dashed #c5c9d0';
        body.appendChild(box);
    }""", note)


def run_cases(folder, cases, label, whole_page=False):
    """folder holds sample-auth-api and sample-web. Returns (results, {test id: PNG screenshot}).

    whole_page adds result["page"]: all the text the page shows, not only the message line."""
    cases = [c for c in cases if c.get("steps")]
    results, shots = [], {}

    def failed(case, actual):
        return {"id": case["id"], "expected": case["message"], "actual": actual, "passed": False}

    if not cases:
        return results, shots
    try:
        with api_server(folder) as base, sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(viewport=VIEWPORT, service_workers="block")
            context.set_default_timeout(5000)
            context.route("**/*", router(Path(folder) / WEB_REPO, base))
            context.add_init_script(f"window.API_URL = '{base}'")  # login.js reads this variable
            # a page served from disk counts as "public network", Chromium allows loopback only when granted
            context.grant_permissions(["local-network-access"], origin=WEB)
            for case in cases:
                page = context.new_page()
                try:
                    actual = run_case(page, base, case)
                    result = {"id": case["id"], "expected": case["message"], "actual": actual,
                              "passed": actual == case["message"]}
                    if whole_page:  # read before the caption is added: it repeats the expected text
                        result["page"] = page.inner_text("body")
                except Exception as error:  # one broken case does not take the others down
                    result = failed(case, f"error: {str(error).splitlines()[0][:200]}")
                with contextlib.suppress(Exception):
                    caption(page, case, label, result["actual"], result["passed"])
                    shots[case["id"]] = page.screenshot(full_page=True)
                results.append(result)
                page.close()
            browser.close()
    except Exception as error:
        done = {r["id"] for r in results}
        results += [failed(c, str(error).splitlines()[0][:300]) for c in cases if c["id"] not in done]
    return results, shots
