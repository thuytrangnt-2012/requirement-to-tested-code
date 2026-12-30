"""Git commands for the copy in runs/<id>/workspace/."""
import os
import shutil
import subprocess
from pathlib import Path

GIT = shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe"
OPTIONS = ["-c", "user.name=harness", "-c", "user.email=harness@localhost", "-c", "core.autocrlf=false",
           "-c", "core.quotepath=false", "-c", "core.safecrlf=false"]


def git_bytes(folder, *args):
    # a GIT_DIR inherited from the environment would make git touch another repository
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    done = subprocess.run([GIT, "-C", str(folder), *OPTIONS, *args], capture_output=True, env=env)
    if done.returncode:
        raise RuntimeError(f"git {args[0]} failed: {done.stderr.decode(errors='replace').strip()[:300]}")
    return done.stdout


def git(folder, *args):
    return git_bytes(folder, *args).decode("utf-8", errors="replace").strip()


def assert_workspace(folder, runs_dir):
    """Check before reset/clean: it must be its own git repository at runs/<id>/workspace/.

    Without this, a workspace that lost its .git would make git climb up and reset the project's repository.
    """
    folder, runs_dir = Path(folder).resolve(), Path(runs_dir).resolve()
    if folder.name != "workspace" or folder.parent.parent != runs_dir or not (folder / ".git").is_dir():
        raise RuntimeError(f"not a copy under runs/<id>/workspace/: {folder}")
    if Path(git(folder, "rev-parse", "--show-toplevel")).resolve() != folder:
        raise RuntimeError("git points at another repository, stopping")


def reset_to(folder, runs_dir, commit):
    assert_workspace(folder, runs_dir)
    git(folder, "reset", "--hard", commit)
    git(folder, "clean", "-fd")


def commit_all(folder, message):
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "--allow-empty", "-m", message)
    return git(folder, "rev-parse", "HEAD")
