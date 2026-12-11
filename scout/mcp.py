"""One client for the scout's MCP servers, local (stdio) and hosted (http).

    client = McpClient(McpConfig.load(), cache_dir)
    text = client.call("trendzeist", "interest_by_region", {"keywords": ["Tiger"], "geo": "IN"})

Rules it enforces, whatever the server:
- only tools on the server's allow-list can be called (config/scout_mcp.yaml);
- every call has a timeout and its text is cut to `max_chars`;
- responses are cached on disk (`cache_hours`), so a rerun costs nothing;
- a server's key is read from the environment variable the config names, never from the config;
- what a server returns is data. Callers must treat it as untrusted text.

Servers start on first use and are closed by close(). Blocks never import this module: the runner
builds tools from it (see usecase/tools.py).
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "scout_mcp.yaml"


class McpError(RuntimeError):
    """A call the policy refuses, or that failed. The message is safe to show to an agent."""


@dataclass(frozen=True)
class ServerSpec:
    name: str
    transport: str  # "stdio" or "http"
    allow_tools: tuple[str, ...]
    command: str = ""
    args: tuple[str, ...] = ()
    env: dict[str, str] = field(default_factory=dict)
    url: str = ""
    token_env: str = ""
    call_timeout: float = 120.0
    max_chars: int = 60000
    cache_hours: float = 6.0
    no_cache_tools: tuple[
        str, ...
    ] = ()  # tools whose answer changes by the minute (a run's status): never cached


@dataclass(frozen=True)
class McpConfig:
    servers: dict[str, ServerSpec]

    @classmethod
    def load(cls, path: Path = CONFIG) -> McpConfig:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        servers: dict[str, ServerSpec] = {}
        for name, s in (raw.get("servers") or {}).items():
            transport = str(s.get("transport", "stdio"))
            if transport not in ("stdio", "http"):
                raise ValueError(f"server {name}: transport must be stdio or http")
            if not s.get("allow_tools"):
                raise ValueError(
                    f"server {name}: allow_tools must list at least one tool"
                )
            servers[str(name)] = ServerSpec(
                name=str(name),
                transport=transport,
                allow_tools=tuple(str(t) for t in s["allow_tools"]),
                command=str(s.get("command", "")),
                args=tuple(str(a) for a in s.get("args", [])),
                env={str(k): str(v) for k, v in (s.get("env") or {}).items()},
                url=str(s.get("url", "")),
                token_env=str(s.get("token_env", "")),
                call_timeout=float(s.get("call_timeout", 120)),
                max_chars=int(s.get("max_chars", 60000)),
                cache_hours=float(s.get("cache_hours", 6)),
                no_cache_tools=tuple(str(t) for t in s.get("no_cache_tools", [])),
            )
        return cls(servers)


def _log_call(server: str, tool: str, *, cached: bool) -> None:
    """Append one line to the file named by SPOC_MCP_LOG, when it is set: which MCP server and tool a pipeline step used.
    SPOC_MCP_STEP names the step (the Trends finder's job sets both). A failing write never stops a call."""
    path = os.environ.get("SPOC_MCP_LOG")
    if not path:
        return
    line = json.dumps(
        {
            "step": os.environ.get("SPOC_MCP_STEP", ""),
            "server": server,
            "tool": tool,
            "cached": cached,
            "at": time.time(),
        }
    )
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


class McpClient:
    def __init__(
        self,
        config: McpConfig,
        cache_dir: Path,
        *,
        refresh: bool = False,
        environ: dict[str, str] | None = None,
    ) -> None:
        self.config = config
        self.cache_dir = cache_dir / "mcp"
        self.refresh = refresh
        self.environ = dict(os.environ if environ is None else environ)
        self.calls = 0  # real (uncached) calls
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._sessions: dict[str, Any] = {}
        self._stops: dict[str, asyncio.Event] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._errors: dict[str, BaseException] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ public

    def call(self, server: str, tool: str, args: dict[str, Any] | None = None) -> str:
        spec = self._spec(server)
        if tool not in spec.allow_tools:
            raise McpError(
                f"{server}.{tool} is not allowed; allowed: {list(spec.allow_tools)}"
            )
        args = args or {}
        key = hashlib.sha256(
            json.dumps([server, tool, args], sort_keys=True).encode()
        ).hexdigest()[:32]
        cache = self.cache_dir / f"{key}.json"
        if tool in spec.no_cache_tools:
            text = self._call_live(spec, tool, args)
            self.calls += 1
            _log_call(server, tool, cached=False)
            return text
        if cache.is_file() and not self.refresh:
            saved = json.loads(cache.read_text(encoding="utf-8"))
            if time.time() - float(saved["saved_at"]) < spec.cache_hours * 3600:
                _log_call(server, tool, cached=True)
                return str(saved["text"])
        text = self._call_live(spec, tool, args)
        self.calls += 1
        _log_call(server, tool, cached=False)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(
            json.dumps(
                {
                    "server": server,
                    "tool": tool,
                    "args": args,
                    "saved_at": time.time(),
                    "text": text,
                }
            ),
            encoding="utf-8",
        )
        return text

    def is_cached(
        self, server: str, tool: str, args: dict[str, Any] | None = None
    ) -> bool:
        """True when this call would be answered from the cache (it costs no request)."""
        spec = self._spec(server)
        key = hashlib.sha256(
            json.dumps([server, tool, args or {}], sort_keys=True).encode()
        ).hexdigest()[:32]
        cache = self.cache_dir / f"{key}.json"
        if self.refresh or not cache.is_file():
            return False
        saved = json.loads(cache.read_text(encoding="utf-8"))
        return time.time() - float(saved["saved_at"]) < spec.cache_hours * 3600

    def close(self) -> None:
        loop = self._loop
        if loop is not None:
            for stop in self._stops.values():
                loop.call_soon_threadsafe(stop.set)
            for task in list(self._tasks.values()):
                with contextlib.suppress(Exception):
                    asyncio.run_coroutine_threadsafe(_wait(task), loop).result(
                        timeout=15
                    )
            loop.call_soon_threadsafe(loop.stop)
        if self._thread is not None:
            self._thread.join(timeout=10)
        self._loop = None
        self._thread = None
        self._sessions.clear()
        self._stops.clear()
        self._tasks.clear()

    # ------------------------------------------------------------------ internals

    def _spec(self, server: str) -> ServerSpec:
        try:
            return self.config.servers[server]
        except KeyError:
            raise McpError(
                f"unknown MCP server {server!r}; known: {sorted(self.config.servers)}"
            ) from None

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        with self._lock:
            if self._loop is None:
                ready = threading.Event()
                holder: list[asyncio.AbstractEventLoop] = []

                def run() -> None:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    holder.append(loop)
                    ready.set()
                    loop.run_forever()
                    loop.close()

                self._thread = threading.Thread(
                    target=run, daemon=True, name="scout-mcp"
                )
                self._thread.start()
                ready.wait(timeout=10)
                self._loop = holder[0]
            return self._loop

    def _call_live(self, spec: ServerSpec, tool: str, args: dict[str, Any]) -> str:
        loop = self._ensure_loop()
        future = asyncio.run_coroutine_threadsafe(
            self._call_async(spec, tool, args), loop
        )
        try:
            return future.result(timeout=spec.call_timeout + 60)
        except TimeoutError as exc:
            raise McpError(f"{spec.name}.{tool} timed out") from exc

    async def _call_async(
        self, spec: ServerSpec, tool: str, args: dict[str, Any]
    ) -> str:
        session = await self._session(spec)
        try:
            async with asyncio.timeout(spec.call_timeout):
                result = await session.call_tool(tool, args)
        except TimeoutError as exc:
            raise McpError(
                f"{spec.name}.{tool} timed out after {spec.call_timeout:.0f}s"
            ) from exc
        text = "".join(getattr(part, "text", "") for part in result.content)
        if result.is_error:
            raise McpError(f"{spec.name}.{tool} failed: {text[:300]}")
        return text[: spec.max_chars]

    async def _session(self, spec: ServerSpec) -> Any:
        if spec.name in self._sessions:
            return self._sessions[spec.name]
        if spec.name in self._errors:
            raise McpError(f"{spec.name} could not start: {self._errors[spec.name]}")
        ready = asyncio.Event()
        stop = asyncio.Event()
        self._stops[spec.name] = stop
        self._tasks[spec.name] = asyncio.get_running_loop().create_task(
            self._serve(spec, ready, stop)
        )
        try:
            async with asyncio.timeout(120):
                await ready.wait()
        except TimeoutError as exc:
            raise McpError(f"{spec.name} did not start in time") from exc
        if spec.name in self._errors:
            raise McpError(f"{spec.name} could not start: {self._errors[spec.name]}")
        return self._sessions[spec.name]

    async def _serve(
        self, spec: ServerSpec, ready: asyncio.Event, stop: asyncio.Event
    ) -> None:
        """Hold one server's connection open in one task (the library needs enter and exit in the same task)."""
        from mcp import ClientSession

        try:
            if spec.transport == "stdio":
                from mcp import StdioServerParameters
                from mcp.client.stdio import stdio_client

                env = {k: _expand(v, self.environ) for k, v in spec.env.items()}
                params = StdioServerParameters(
                    command=spec.command, args=list(spec.args), env=env or None
                )
                async with (
                    stdio_client(params) as (read, write),
                    ClientSession(read, write) as session,
                ):
                    await session.initialize()
                    self._sessions[spec.name] = session
                    ready.set()
                    await stop.wait()
            else:
                import httpx2
                from mcp.client.streamable_http import streamable_http_client

                token = self.environ.get(spec.token_env, "") if spec.token_env else ""
                if spec.token_env and not token:
                    raise McpError(f"{spec.token_env} is not set (put it in .env)")
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                async with (
                    httpx2.AsyncClient(
                        headers=headers, timeout=spec.call_timeout
                    ) as http,
                    streamable_http_client(spec.url, http_client=http) as streams,
                    ClientSession(streams[0], streams[1]) as session,
                ):
                    await session.initialize()
                    self._sessions[spec.name] = session
                    ready.set()
                    await stop.wait()
        except BaseException as exc:
            self._errors[spec.name] = exc
            ready.set()
        finally:
            self._sessions.pop(spec.name, None)


async def _wait(task: asyncio.Task[None]) -> None:
    await asyncio.wait({task}, timeout=10)


def _expand(value: str, environ: dict[str, str]) -> str:
    """${NAME} in a config value is replaced from the environment."""
    out = value
    for name, val in environ.items():
        out = out.replace("${" + name + "}", val)
    return out
