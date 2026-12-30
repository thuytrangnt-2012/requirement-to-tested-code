"""Synchronous MCP client: keeps one child server running over stdio for the whole run."""
import os
import sys
from pathlib import Path

from anyio.from_thread import start_blocking_portal
from mcp import Client, StdioServerParameters

PROJECT = Path(__file__).resolve().parents[2]


class McpClient:
    def __init__(self, module, **options):
        # MCP passes only a few default variables; the server also needs PLAYWRIGHT_BROWSERS_PATH, but no API key
        env = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")}
        args = [item for name, value in options.items() for item in (f"--{name}", str(value))]
        self.params = StdioServerParameters(command=sys.executable, cwd=str(PROJECT), env=env,
                                            args=["-m", module, *args])

    def __enter__(self):
        self.portal_cm = start_blocking_portal()
        self.portal = self.portal_cm.__enter__()
        self.client_cm = self.portal.wrap_async_context_manager(Client(self.params))
        self.client = self.client_cm.__enter__()
        return self

    def __exit__(self, *exc):
        try:
            self.client_cm.__exit__(*exc)
        finally:
            self.portal_cm.__exit__(*exc)

    def call(self, name, args):
        """(returned text, whether it succeeded). A transport failure raises."""
        result = self.portal.call(self.client.call_tool, name.split(".", 1)[-1], args)
        text = "".join(getattr(c, "text", "") for c in result.content)
        return text, not result.is_error


def RepoClient(root, origin):
    return McpClient("app.mcp.repo_server", root=root, origin=origin)


def PlaywrightClient(cases, before, after, out):
    return McpClient("app.mcp.playwright_server", cases=cases, before=before, after=after, out=out)
