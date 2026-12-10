"""The scout's safe web layer: one place that decides what may be fetched and how much.

Every tool the agent gets goes through `SafeWeb`: https only, domains from an allow list
(config/scout_sources.yaml), a cap on real requests, a cap on page size, and every response
cached on disk so a run can be replayed offline. The transport behind it is a `Backend`:
`MCPBackend` talks to the `mcp-server-fetch` MCP server (it also obeys robots.txt) and
`UrllibBackend` is the plain fallback. Blocks never import this module: they only see the
tools that the runner builds from it.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import threading
import urllib.robotparser
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlparse

import yaml

from scout.wikipedia import USER_AGENT, Fetch, http_get

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "scout_sources.yaml"


class WebError(RuntimeError):
    """A request the policy refuses, or that failed. The message is shown to the agent."""


@dataclass(frozen=True)
class Policy:
    domains: tuple[str, ...]
    feeds: dict[str, str] = field(default_factory=dict)
    max_fetches: int = 60
    max_chars: int = 60000
    max_feed_items: int = 25

    @classmethod
    def load(cls, path: Path = CONFIG, *, trend_job: bool = False) -> Policy:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        caps = raw.get("trend_caps" if trend_job else "caps", {})
        return cls(
            domains=tuple(str(d).lower() for d in raw.get("domains", [])),
            feeds={str(k): str(v) for k, v in (raw.get("feeds") or {}).items()},
            max_fetches=int(caps.get("max_fetches", 60)),
            max_chars=int(caps.get("max_chars", 60000)),
            max_feed_items=int(caps.get("max_feed_items", 25)),
        )

    def allows(self, url: str) -> bool:
        parts = urlparse(url)
        host = (parts.hostname or "").lower()
        return parts.scheme == "https" and any(
            host == d or host.endswith("." + d) for d in self.domains
        )


class Backend(Protocol):
    def fetch(self, url: str, max_chars: int) -> tuple[int, str]: ...
    def close(self) -> None: ...


class UrllibBackend:
    """Plain HTTPS with a robots.txt check. The fallback when no MCP server is available."""

    def __init__(self) -> None:
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}

    def _allowed(self, url: str) -> bool:
        parts = urlparse(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if "/api/" in parts.path or parts.path.startswith("/w/api.php"):
            return True  # documented public APIs, not pages
        if host not in self._robots:
            status, body = http_get(host + "/robots.txt")
            parser = urllib.robotparser.RobotFileParser()
            if status == 200:
                parser.parse(body.splitlines())
            elif status in (401, 403):
                parser.parse(["User-agent: *", "Disallow: /"])
            else:
                parser.parse(["User-agent: *", "Allow: /"])
            self._robots[host] = parser
        return self._robots[host].can_fetch(USER_AGENT, url)

    def fetch(self, url: str, max_chars: int) -> tuple[int, str]:
        if not self._allowed(url):
            raise WebError(f"robots.txt does not allow automated access to {url}")
        status, body = http_get(url)
        return status, body[:max_chars]

    def close(self) -> None:
        return None


_TRUNCATED = re.compile(
    r"\n\n<error>Content truncated\. .*start_index of (\d+).*</error>\s*$", re.S
)
_STATUS = re.compile(r"status code (\d{3})")


class MCPBackend:
    """Fetch through the `mcp-server-fetch` MCP server (started on first use, closed by close())."""

    def __init__(
        self,
        command: str = "uvx",
        args: tuple[str, ...] = ("mcp-server-fetch",),
        *,
        call_timeout: float = 90.0,
    ) -> None:
        self.command = command
        self.args = args
        self.call_timeout = call_timeout
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._session: Any = None
        self._stop: asyncio.Event | None = None
        self._ready = threading.Event()
        self._error: BaseException | None = None

    # -- life cycle --------------------------------------------------------------------

    def _start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._thread_main, daemon=True, name="mcp-fetch"
        )
        self._thread.start()
        if not self._ready.wait(timeout=120):
            raise WebError("the MCP fetch server did not start in time")
        if self._error is not None:
            raise WebError(f"the MCP fetch server failed to start: {self._error}")

    def _thread_main(self) -> None:
        try:
            asyncio.run(self._serve())
        except BaseException as exc:
            self._error = exc
            self._ready.set()

    async def _serve(self) -> None:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        self._loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        params = StdioServerParameters(command=self.command, args=list(self.args))
        async with (
            stdio_client(params) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            self._session = session
            self._ready.set()
            await self._stop.wait()

    def close(self) -> None:
        if self._loop is not None and self._stop is not None:
            self._loop.call_soon_threadsafe(self._stop.set)
        if self._thread is not None:
            self._thread.join(timeout=10)
        self._thread = None
        self._loop = None
        self._session = None
        self._ready.clear()

    # -- requests ----------------------------------------------------------------------

    async def _call(self, args: dict[str, Any]) -> tuple[bool, str]:
        result = await self._session.call_tool("fetch", args)
        text = "".join(getattr(part, "text", "") for part in result.content)
        return bool(result.is_error), text

    def _call_sync(self, args: dict[str, Any]) -> tuple[bool, str]:
        self._start()
        assert self._loop is not None
        future = asyncio.run_coroutine_threadsafe(self._call(args), self._loop)
        try:
            return future.result(timeout=self.call_timeout)
        except TimeoutError as exc:
            raise WebError("the MCP fetch call timed out") from exc

    def fetch(self, url: str, max_chars: int) -> tuple[int, str]:
        pieces: list[str] = []
        start = 0
        total = 0
        while True:
            is_error, text = self._call_sync(
                {
                    "url": url,
                    "raw": True,
                    "max_length": min(50000, max_chars - total),
                    "start_index": start,
                }
            )
            if is_error:
                match = _STATUS.search(text)
                if match:
                    return int(match.group(1)), text
                raise WebError(text.replace("Error executing tool fetch: ", "")[:200])
            text = re.sub(
                r"^(Content type .*?raw content:\n)?Contents of [^\n]*?:\n",
                "",
                text,
                count=1,
                flags=re.S,
            )
            more = _TRUNCATED.search(text)
            if more:
                text = text[: more.start()]
            pieces.append(text)
            total += len(text)
            if not more or total >= max_chars:
                break
            start = int(more.group(1))
        return 200, "".join(pieces)


def is_api_url(url: str) -> bool:
    """Documented public APIs: Wikimedia's REST and action APIs."""
    parts = urlparse(url)
    host = (parts.hostname or "").lower()
    on_wikimedia = host.endswith(("wikipedia.org", "wikimedia.org", "wikidata.org"))
    return on_wikimedia and (
        "/api/" in parts.path or parts.path.startswith("/w/api.php")
    )


class RoutedBackend:
    """Pages and feeds go through the MCP fetch server; Wikimedia's APIs go direct.

    The MCP fetch server obeys robots.txt, and Wikimedia's robots.txt shuts generic crawlers out
    of /api/ and /w/. Those endpoints are meant for API clients that identify themselves
    (Wikimedia's API etiquette), which is what UrllibBackend does with its User-Agent."""

    def __init__(self, pages: Backend, apis: Backend) -> None:
        self.pages = pages
        self.apis = apis

    def fetch(self, url: str, max_chars: int) -> tuple[int, str]:
        backend = self.apis if is_api_url(url) else self.pages
        return backend.fetch(url, max_chars)

    def close(self) -> None:
        self.pages.close()
        self.apis.close()


class SafeWeb:
    """Policy, caps and cache in front of a Backend."""

    def __init__(
        self,
        backend: Backend,
        policy: Policy,
        cache_dir: Path,
        *,
        refresh: bool = False,
    ) -> None:
        self.backend = backend
        self.policy = policy
        self.cache_dir = cache_dir / "web"
        self.refresh = refresh
        self.requests = 0
        self.seen_urls: list[str] = []

    def check(self, url: str) -> None:
        if not self.policy.allows(url):
            raise WebError(
                f"{url} is not allowed: only https pages on the allowed domains "
                f"({', '.join(self.policy.domains)}) can be read"
            )

    def get(self, url: str) -> tuple[int, str]:
        self.check(url)
        key = hashlib.sha256(url.encode()).hexdigest()[:32]
        cache = self.cache_dir / f"{key}.json"
        if cache.is_file() and not self.refresh:
            saved = json.loads(cache.read_text(encoding="utf-8"))
            self.seen_urls.append(url)
            return int(saved["status"]), str(saved["body"])
        if self.requests >= self.policy.max_fetches:
            raise WebError(
                f"the cap of {self.policy.max_fetches} requests per run is reached"
            )
        self.requests += 1
        status, body = self.backend.fetch(url, self.policy.max_chars)
        if status in (200, 404):
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(
                json.dumps({"url": url, "status": status, "body": body}),
                encoding="utf-8",
            )
        if status == 200:
            self.seen_urls.append(url)
        return status, body

    def as_fetch(self) -> Fetch:
        """The same policy for scout.wikipedia, which wants (url) -> (status, body)."""

        def fetch(url: str) -> tuple[int, str]:
            return self.get(url)

        return fetch

    def close(self) -> None:
        self.backend.close()


def make_backend(kind: str = "mcp") -> Backend:
    if kind == "mcp":
        return RoutedBackend(MCPBackend(), UrllibBackend())
    if kind == "urllib":
        return UrllibBackend()
    raise ValueError(f"unknown web backend {kind!r}")


BackendFactory = Callable[[], Backend]
