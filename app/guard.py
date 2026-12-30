"""Check before every tool call: allow, ask or deny. The rules are code, the model cannot argue with them."""
import os
import re
from pathlib import Path

WRITE_TOOLS = {"repo.write_file"}
FORBIDDEN = re.compile(r"delete|remove|deploy", re.IGNORECASE)
ASK_TOOLS = {"repo.apply_diff"}


def relative_path(root, path):
    """Normalised path relative to root, or None if it leaves root or uses Windows filename tricks."""
    if not isinstance(path, str) or not path or Path(path).is_absolute() or ":" in path:
        return None
    parts = path.replace("\\", "/").split("/")
    if any(p not in (".", "..") and p != p.rstrip(". ") for p in parts):
        return None  # Windows drops trailing dots and spaces from names, so "a.py." is really "a.py"
    root = Path(root).resolve()
    full = (root / path).resolve()
    if not full.is_relative_to(root):
        return None
    relative = full.relative_to(root).as_posix()
    if any(p.lower() == ".git" or p.lower().startswith("git~") for p in relative.split("/")):
        return None
    return relative


def decide(name, args, *, root, allowed, write_scope=(), locked=()):
    """Returns (decision, reason)."""
    if FORBIDDEN.search(str(name)):
        return "deny", "delete and deploy are forbidden"
    if name not in allowed:
        return "deny", "this agent was not given that tool"
    if name in ASK_TOOLS:
        return "ask", "writing to the original repos needs your approval"
    if "path" in args:
        relative = relative_path(root, args["path"])
        if relative is None:
            return "deny", "the path is outside the copy"
        if name in WRITE_TOOLS:
            key = os.path.normcase(relative)
            if key in {os.path.normcase(p) for p in locked}:
                return "deny", "approved test file, it cannot be changed"
            # a scope ending in '/' is a folder, otherwise it is exactly one file
            if not any(key == os.path.normcase(s) or (s.endswith("/") and key.startswith(os.path.normcase(s)))
                       for s in write_scope):
                return "deny", f"outside the writable scope ({', '.join(write_scope) or 'none'})"
    return "allow", ""
