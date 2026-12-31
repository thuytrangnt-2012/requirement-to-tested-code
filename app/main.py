"""Web server: REST, SSE and the built interface in web/dist.

Run: python -m app.main                      then open http://127.0.0.1:8765
     python -m app.main --replay <file>      try it out with recorded answers, without calling the model

Listens on 127.0.0.1 only. One run at a time.
"""
import argparse
import asyncio
import json
import queue
import re
import threading
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import orchestrator, skills
from .agent import MAX_SECONDS, MAX_TURNS, SAME_CALL_LIMIT, TRIES
from .cli_backend import EFFORTS
from .fake_backend import replay
from .run import PROJECT, live_backend
from .workflow import DEFAULT_CONFIG, DEFAULT_MAX_TOKENS, ROLES, STEPS, Workflow

MODELS = {"claude-haiku-5-5": "Haiku 5.5", "claude-sonnet-5-6": "Sonnet 5.6", "claude-opus-5-6": "Opus 5.6",
          "claude-fable-5-2": "Fable 5.2"}
# Permission of each tool, exactly as guard.py enforces it (test_ui checks that the two match)
TOOLS = [
    {"server": "repo", "tools": ["repo.list", "repo.read_file", "repo.search"], "permission": "allow", "scope": "read"},
    {"server": "repo", "tools": ["repo.write_file"], "permission": "allow", "scope": "write"},
    {"server": "repo", "tools": ["repo.delete_file"], "permission": "deny", "scope": "delete"},
    {"server": "repo", "tools": ["repo.apply_diff"], "permission": "ask", "scope": "apply"},
    {"server": "playwright", "tools": ["playwright.run_tests"], "permission": "allow", "scope": "test"},
    {"server": "playwright", "tools": ["playwright.screenshot"], "permission": "allow", "scope": "shot"},
]
RUN_ID = re.compile(r"[0-9a-zA-Z-]{1,60}")
FILES = re.compile(r"report\.docx|test-cases\.xlsx|diff\.patch|evidence/TC-\d\d-(before|after)\.png")


class Choice(BaseModel):
    model: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._\[\]-]{0,80}$")
    effort: str = Field(pattern="^(" + "|".join(EFFORTS) + ")$")
    limit: int | None = Field(default=None, ge=500)


class NewRun(BaseModel):
    request: str = Field(min_length=3, max_length=2000)
    max_tokens: int = Field(default=DEFAULT_MAX_TOKENS, ge=500)
    config: dict[str, Choice] | None = None


class Assess(BaseModel):
    request: str = Field(min_length=3, max_length=2000)


class Resume(BaseModel):
    from_step: int | None = None
    max_tokens: int | None = Field(default=None, ge=500)
    config: dict[str, Choice] | None = None


class Answer(BaseModel):
    seq: int
    answer: str = Field(min_length=1, max_length=2000)


class Active:
    """The run holding a thread: receives answers and stop requests from the web."""

    def __init__(self, run_id):
        self.run_id, self.cancel = run_id, threading.Event()
        self.answers, self.pending, self.lock = queue.Queue(), None, threading.Lock()

    def on_event(self, event):
        if event["kind"] == "ask":
            with self.lock:
                self.pending = event["seq"]

    def ask(self, question):
        while not self.cancel.is_set():
            try:
                return self.answers.get(timeout=0.2)
            except queue.Empty:
                pass
        return None

    def answer(self, seq, text):
        with self.lock:
            if seq != self.pending:
                return False
            self.pending = None
        self.answers.put(text)
        return True


def merged(config, changes):
    result = {role: dict(value) for role, value in config.items()}
    for role, choice in (changes or {}).items():
        if role not in ROLES:
            raise HTTPException(422, f"no such step {role}")
        result[role] = choice.model_dump()
    return result


def create_app(backend=live_backend, runs_dir=PROJECT / "runs", origin=PROJECT / "samples", dist=PROJECT / "web/dist",
               replay_file=None):
    """replay_file: replay recorded answers instead of the model; each start of a run gets a fresh queue."""
    app = FastAPI(title="Requirement to code", docs_url=None, redoc_url=None)
    # block DNS rebinding and foreign pages calling into this machine: only this machine's Host and Origin
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    runs_dir = Path(runs_dir)
    app.state.active, app.state.thread = None, None
    guard_start = threading.Lock()

    @app.middleware("http")
    async def same_origin(request: Request, call_next):
        source = request.headers.get("origin")
        if request.method != "GET" and source and urlsplit(source).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "origin not allowed"}, status_code=403)
        return await call_next(request)

    def run_dir(run_id):
        if not RUN_ID.fullmatch(run_id) or not (runs_dir / run_id / "state.json").is_file():
            raise HTTPException(404, "no such run")
        return runs_dir / run_id

    def read_state(folder):
        for _ in range(20):  # read again if the file was being replaced at that moment
            try:
                return json.loads((folder / "state.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                threading.Event().wait(0.05)
        raise HTTPException(503, "the state cannot be read yet")

    def running():
        return app.state.thread is not None and app.state.thread.is_alive()

    def is_active(run_id):
        return running() and app.state.active.run_id == run_id

    def busy():
        if running():
            raise HTTPException(409, f"{app.state.active.run_id} is running, wait or pause it")

    def start(run_id, prepare, from_step=None):
        """prepare(workflow) creates or loads the state, then the run goes on in its own thread."""
        active = Active(run_id)
        model = replay(replay_file) if replay_file else backend
        workflow = Workflow(runs_dir / run_id, model, active.ask, [active.on_event], active.cancel.is_set)
        prepare(workflow)

        def work():
            try:
                workflow.run(from_step)
            except Exception as error:  # failed before the step loop (for example the copy could not be reset)
                workflow.state.update(status="error", reason=f"{type(error).__name__}: {error}"[:500])
                workflow.save()

        app.state.active = active
        app.state.thread = threading.Thread(target=work, daemon=True)
        app.state.thread.start()

    @app.get("/api/meta")
    def meta():
        samples = Path(origin)
        return {"steps": STEPS, "roles": ROLES, "models": MODELS, "efforts": EFFORTS, "config": DEFAULT_CONFIG,
                "max_tokens": DEFAULT_MAX_TOKENS, "tools": TOOLS, "skills": skills.catalog(),
                "limits": {"minutes": MAX_SECONDS // 60, "turns": MAX_TURNS, "same_call": SAME_CALL_LIMIT, "fixes": orchestrator.MAX_REASSIGN, "workers": orchestrator.MAX_WORKERS,
                           "depth": orchestrator.MAX_DEPTH, **TRIES},
                "repos": sorted(p.name for p in samples.iterdir() if p.is_dir()),
                "docs": sorted(p.relative_to(samples).as_posix() for p in samples.glob("*/docs/**/*.md"))}

    @app.post("/api/assess")
    def assess(body: Assess):
        """Complexity scored by code, with a suggested model and effort. Costs no tokens."""
        return orchestrator.assess(body.request, origin)

    @app.get("/api/runs")
    def runs():
        found = []
        for folder in runs_dir.iterdir() if runs_dir.is_dir() else []:
            if (folder / "state.json").is_file():
                active = is_active(folder.name)  # ask before reading, for the same reason as in run_detail
                state = read_state(folder)
                found.append({**{k: state[k] for k in ("run_id", "request", "status", "reason", "next_step", "tokens",
                                                        "max_tokens")},
                              "active": active, "updated": (folder / "state.json").stat().st_mtime})
        return sorted(found, key=lambda r: -r["updated"])

    @app.get("/api/runs/{run_id}")
    def run_detail(run_id: str):
        folder = run_dir(run_id)
        # ask "still running?" BEFORE reading: if it has stopped, the state read afterwards is surely the final one
        active = is_active(run_id)
        pending = app.state.active.pending if active else None
        state = read_state(folder)
        overview = folder / "overview.md"
        files = [p.relative_to(folder).as_posix() for p in folder.rglob("*")
                 if "workspace" not in p.parts and FILES.fullmatch(p.relative_to(folder).as_posix())]
        state.pop("origin", None)
        return {**state, "active": active, "pending": pending,
                "overview": overview.read_text(encoding="utf-8") if overview.is_file() else "",
                "files": sorted(files)}

    @app.post("/api/runs", status_code=201)
    def new_run(body: NewRun):
        with guard_start:
            busy()
            config = merged(DEFAULT_CONFIG, body.config)
            run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
            start(run_id, lambda w: w.create(body.request.strip(), origin, body.max_tokens, config))
        return {"run_id": run_id}

    @app.post("/api/runs/{run_id}/resume")
    def resume(run_id: str, body: Resume):
        folder = run_dir(run_id)
        with guard_start:
            busy()
            state = read_state(folder)
            last = min(state["next_step"], len(STEPS) - 1)
            if body.from_step is not None and not 1 <= body.from_step <= last:
                raise HTTPException(422, f"you can only rerun from step 1 to {last}")
            if body.from_step is None and state["next_step"] >= len(STEPS):
                raise HTTPException(422, "the run is finished; pick a step to rerun")

            def prepare(workflow):
                workflow.load()
                workflow.state["config"] = merged(workflow.state["config"], body.config)
                if body.max_tokens:
                    workflow.state["max_tokens"] = body.max_tokens
                workflow.state["status"] = "running"
                workflow.save()

            start(run_id, prepare, body.from_step)
        return {"run_id": run_id}

    @app.post("/api/runs/{run_id}/answer")
    def answer(run_id: str, body: Answer):
        run_dir(run_id)
        if not is_active(run_id) or not app.state.active.answer(body.seq, body.answer.strip()):
            raise HTTPException(409, "this question is no longer waiting")
        return {}

    @app.post("/api/runs/{run_id}/pause")
    def pause(run_id: str):
        run_dir(run_id)
        if not is_active(run_id):
            raise HTTPException(409, "this run is not running")
        app.state.active.cancel.set()
        return {}

    @app.get("/api/runs/{run_id}/events")
    async def events(run_id: str, request: Request):
        """SSE replays exactly the lines of trace.jsonl: events are written along one path only."""
        path = run_dir(run_id) / "trace.jsonl"
        after = int(request.headers.get("last-event-id") or 0)

        async def stream():
            position, idle = 0, 0
            while not await request.is_disconnected():
                lines = []
                if path.exists() and path.stat().st_size > position:
                    with path.open("rb") as f:
                        f.seek(position)
                        chunk = f.read()
                    chunk = chunk[:chunk.rfind(b"\n") + 1]  # a half-written line waits for the next round
                    position += len(chunk)
                    lines = chunk.decode("utf-8").splitlines()
                for line in lines:
                    seq = json.loads(line)["seq"]
                    if seq > after:
                        yield f"id: {seq}\ndata: {line}\n\n"
                idle = 0 if lines else idle + 1
                if idle >= 40:
                    idle = 0
                    yield ": still here\n\n"
                await asyncio.sleep(0.25)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    @app.get("/api/runs/{run_id}/files/{name:path}")
    def download(run_id: str, name: str):
        folder = run_dir(run_id)
        if not FILES.fullmatch(name) or not (folder / name).is_file():
            raise HTTPException(404, "no such file")
        return FileResponse(folder / name, filename=None if name.endswith(".png") else Path(name).name)

    if Path(dist).is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return app


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m app.main", description="Web interface on 127.0.0.1.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--replay", help="replay recorded answers, without calling the model")
    args = parser.parse_args(argv)
    app = create_app(replay_file=args.replay)
    print(f"Open http://127.0.0.1:{args.port}")
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning", timeout_graceful_shutdown=2)


if __name__ == "__main__":
    main()
