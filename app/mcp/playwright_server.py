"""MCP server (stdio): runs the approved test cases in a browser and saves evidence screenshots.

Run: python -m app.mcp.playwright_server --cases cases.json --before <dir> --after <dir> --out <dir>
The caller only picks the version (before/after); test cases are read from a file written by the harness.
"""
import argparse
import json
import re
from pathlib import Path

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..ui_runner import run_cases

LABELS = {"before": "before the change", "after": "after the change"}


def build(cases, before, after, out):
    server = MCPServer("playwright", log_level="ERROR")
    folders, shots = {"before": before, "after": after}, {}

    @server.tool()
    async def run_tests(version: str) -> str:
        """Run the approved test cases on one version and return the result of each case (JSON)."""
        if version not in folders:
            raise ToolError(f"version must be before or after: {version}")
        approved = json.loads(Path(cases).read_text(encoding="utf-8"))
        results, images = await anyio.to_thread.run_sync(run_cases, folders[version], approved, LABELS[version])
        for case, image in images.items():
            shots[version, case] = image
        return json.dumps(results, ensure_ascii=False)

    @server.tool()
    def screenshot(version: str, case: str) -> str:
        """Save the final screenshot of one case from the last run."""
        if (version, case) not in shots or not re.fullmatch(r"TC-\d\d", case):
            raise ToolError(f"no screenshot for {case} ({version}): run run_tests first")
        name = f"{case}-{version}.png"
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / name).write_bytes(shots[version, case])
        return name

    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("cases", "before", "after", "out"):
        parser.add_argument(f"--{name}", required=True)
    args = parser.parse_args()
    build(args.cases, args.before, args.after, args.out).run("stdio")
