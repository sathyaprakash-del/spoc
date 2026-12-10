"""A tiny stdio MCP server for tests: no network, no keys."""

import os

from mcp.server.mcpserver import MCPServer

server = MCPServer("fake")


@server.tool()
def echo(text: str) -> str:
    """Return the text with a counter, so a cached call can be told from a fresh one."""
    return f"echo:{text}:{os.environ.get('FAKE_MARK', '')}"


@server.tool()
def secret_tool() -> str:
    """A tool the allow-list must keep out."""
    return "should never be reachable"


@server.tool()
def big() -> str:
    """A long answer, to test the size cap."""
    return "x" * 5000


@server.tool()
def fail() -> str:
    """Always fails."""
    raise ValueError("boom")


if __name__ == "__main__":
    server.run()
