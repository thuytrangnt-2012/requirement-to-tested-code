"""MCP server (stdio) that reads and writes inside the copy. Checks paths itself, without trusting the caller.

Run: python -m app.mcp.repo_server --root runs/<id>/workspace --origin samples
"""
import argparse
import subprocess
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..gitcmd import git_bytes
from ..guard import relative_path

SKIP = {".git", "__pycache__", ".pytest_cache", "node_modules"}
MAX_CHARS = 20_000


def build(root, origin):
    root, origin = Path(root).resolve(), Path(origin).resolve()
    server = MCPServer("repo", log_level="ERROR")

    def inside(path):
        relative = relative_path(root, path)
        if relative is None:
            raise ToolError(f"the path is outside the copy: {path}")
        return root / relative

    def files(base):
        if base.is_file():
            return [base]
        return sorted(p for p in base.rglob("*") if p.is_file() and not SKIP & set(p.relative_to(root).parts))

    @server.tool()
    def list(path: str) -> str:
        """List the files under a folder."""
        base = inside(path)
        if not base.exists():
            raise ToolError(f"not found: {path}")
        return "\n".join(p.relative_to(root).as_posix() for p in files(base)) or "(empty)"

    @server.tool()
    def read_file(path: str) -> str:
        """Read a file, with line numbers."""
        file = inside(path)
        if not file.is_file():
            raise ToolError(f"no such file: {path}")
        lines = file.read_text(encoding="utf-8").splitlines()
        return "\n".join(f"{n}| {line}" for n, line in enumerate(lines, 1))[:MAX_CHARS] or "(empty file)"

    @server.tool()
    def search(query: str, path: str) -> str:
        """Find a string, returns file:line."""
        hits = []
        for file in files(inside(path)):
            try:
                lines = file.read_text(encoding="utf-8").splitlines()
            except UnicodeDecodeError:
                continue
            hits += [f"{file.relative_to(root).as_posix()}:{n}: {line.strip()}"
                     for n, line in enumerate(lines, 1) if query.lower() in line.lower()]
        return "\n".join(hits[:50]) or "no match"

    @server.tool()
    def write_file(path: str, content: str) -> str:
        """Overwrite a whole file in the copy."""
        file = inside(path)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8", newline="\n")
        return f"wrote {path} ({len(content.splitlines())} lines)"

    @server.tool()
    def apply_diff(base: str) -> str:
        """Copy changed files from the copy back to the original repos. Called only after a person agreed."""
        names = git_bytes(root, "diff", "--name-status", "--no-renames", "-z", base, "HEAD").decode().split("\0")
        changes = [(names[i], names[i + 1]) for i in range(0, len(names) - 1, 2)]
        for status, name in changes:  # check everything before writing the first file
            target = origin / name
            if status == "D":
                raise ToolError(f"the diff deletes a file, not applied: {name}")
            if status == "A":
                stale = target.exists()
            else:
                before = git_bytes(root, "show", f"{base}:{name}")
                stale = not target.is_file() or target.read_bytes().replace(b"\r\n", b"\n") != before
            if stale:
                raise ToolError(f"the original changed since it was copied, not applied: {name}")
        for _, name in changes:
            target = origin / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((root / name).read_bytes())
        return f"applied {len(changes)} files: {', '.join(n for _, n in changes)}"

    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--origin", required=True)
    args = parser.parse_args()
    build(args.root, args.origin).run("stdio")
