"""scout.mcp against a fake stdio server: allow-list, cache, size cap, errors. No network."""

import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from scout.mcp import McpClient, McpConfig, McpError, ServerSpec

SERVER = Path(__file__).parent / "fixtures" / "fake_mcp_server.py"


def spec(**over: object) -> ServerSpec:
    base: dict[str, object] = {
        "name": "fake",
        "transport": "stdio",
        "allow_tools": ("echo", "big", "fail"),
        "command": sys.executable,
        "args": (str(SERVER),),
        "env": {"FAKE_MARK": "m1"},
        "call_timeout": 60.0,
        "max_chars": 100,
        "cache_hours": 1.0,
    }
    return ServerSpec(**{**base, **over})  # type: ignore[arg-type]


@pytest.fixture
def client(tmp_path: Path) -> Iterator[McpClient]:
    c = McpClient(McpConfig({"fake": spec()}), tmp_path)
    yield c
    c.close()


def test_a_call_returns_the_tools_text(client: McpClient) -> None:
    assert client.call("fake", "echo", {"text": "hi"}) == "echo:hi:m1"


def test_a_tool_off_the_allow_list_is_refused_before_any_request(
    client: McpClient,
) -> None:
    with pytest.raises(McpError, match="not allowed"):
        client.call("fake", "secret_tool")
    assert client.calls == 0


def test_an_unknown_server_is_refused(client: McpClient) -> None:
    with pytest.raises(McpError, match="unknown MCP server"):
        client.call("nope", "echo")


def test_the_second_identical_call_comes_from_the_cache(client: McpClient) -> None:
    client.call("fake", "echo", {"text": "a"})
    client.call("fake", "echo", {"text": "a"})
    assert client.calls == 1
    client.call("fake", "echo", {"text": "b"})
    assert client.calls == 2


def test_the_cache_expires_and_refresh_bypasses_it(tmp_path: Path) -> None:
    c = McpClient(McpConfig({"fake": spec(cache_hours=0.0)}), tmp_path)
    try:
        c.call("fake", "echo", {"text": "a"})
        time.sleep(0.01)
        c.call("fake", "echo", {"text": "a"})
        assert c.calls == 2
    finally:
        c.close()
    r = McpClient(McpConfig({"fake": spec()}), tmp_path, refresh=True)
    try:
        r.call("fake", "echo", {"text": "a"})
        r.call("fake", "echo", {"text": "a"})
        assert r.calls == 2
    finally:
        r.close()


def test_long_output_is_cut_to_max_chars(client: McpClient) -> None:
    assert len(client.call("fake", "big")) == 100


def test_a_failing_tool_raises_a_short_error(client: McpClient) -> None:
    with pytest.raises(McpError, match="failed"):
        client.call("fake", "fail")


def test_a_hosted_server_without_its_key_says_which_variable_is_missing(
    tmp_path: Path,
) -> None:
    hosted = ServerSpec(
        name="hosted",
        transport="http",
        allow_tools=("x",),
        url="https://example.invalid/mcp",
        token_env="HOSTED_KEY",
    )
    c = McpClient(McpConfig({"hosted": hosted}), tmp_path, environ={})
    try:
        with pytest.raises(McpError, match="HOSTED_KEY is not set"):
            c.call("hosted", "x")
    finally:
        c.close()


def test_the_shipped_config_loads_with_allow_lists() -> None:
    cfg = McpConfig.load()
    assert set(cfg.servers) >= {"trendzeist", "apify"}
    assert "==" in cfg.servers["trendzeist"].args[0]  # pinned
    assert all(s.allow_tools for s in cfg.servers.values())
    assert cfg.servers["apify"].token_env == "APIFY_TOKEN"


def test_is_cached_says_whether_a_call_would_cost_a_request(client: McpClient) -> None:
    assert not client.is_cached("fake", "echo", {"text": "z"})
    client.call("fake", "echo", {"text": "z"})
    assert client.is_cached("fake", "echo", {"text": "z"})
    assert not client.is_cached("fake", "echo", {"text": "other"})
