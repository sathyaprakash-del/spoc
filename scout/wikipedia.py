"""Wikipedia page views (Wikimedia REST API, no key) as a weekly interest signal.

Page views are counted per language edition, not per country, so they are a proxy for India:
Hindi-edition and English-edition articles about Indian topics. The scope is recorded with the
data. Every response is saved under the cache folder, so a run can be replayed offline and the
numbers can be audited. Nothing here is a block: blocks never make HTTP calls.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

USER_AGENT = "spoc-hackathon/0.1 (sathyaprakash.saravanakumar@wnco.com)"
API = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"

# (url) -> (http status, body text)
Fetch = Callable[[str], tuple[int, str]]


def http_get(url: str) -> tuple[int, str]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return int(response.status), str(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return int(exc.code), str(exc.read().decode("utf-8", "replace"))


def resolve_title(
    project: str,
    article: str,
    *,
    cache_dir: Path,
    fetch: Fetch = http_get,
    refresh: bool = False,
) -> str | None:
    """Follow redirects to the real article (page views of a redirect page are near zero).

    None when the article does not exist."""
    host = f"https://{project.removesuffix('.wikipedia')}.wikipedia.org"
    url = (
        f"{host}/w/api.php?action=query&redirects=1&format=json&titles={quote(article)}"
    )
    safe = quote(article.replace(" ", "_"), safe="")
    cache = cache_dir / "resolve" / project / f"{safe}.json"
    if cache.is_file() and not refresh:
        body = cache.read_text(encoding="utf-8")
    else:
        status, body = fetch(url)
        if status != 200:
            raise RuntimeError(f"{url} -> HTTP {status}: {body[:120]}")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(body, encoding="utf-8")
    pages = json.loads(body)["query"]["pages"]
    page = next(iter(pages.values()))
    return None if "missing" in page else str(page["title"])


def week_window(today: date, n: int) -> list[date]:
    """The n most recent complete Monday-to-Sunday weeks, oldest first.

    Data is complete through yesterday, so a week counts only once its Sunday has passed."""
    through = today - timedelta(days=1)
    latest = through - timedelta(days=through.weekday())
    if latest + timedelta(days=6) > through:
        latest -= timedelta(days=7)
    return [latest - timedelta(weeks=k) for k in range(n - 1, -1, -1)]


def article_url(project: str, article: str, start: date, end: date) -> str:
    title = quote(article.replace(" ", "_"), safe="")
    return f"{API}/{project}/all-access/user/{title}/daily/{start:%Y%m%d}/{end:%Y%m%d}"


def daily_views(
    project: str,
    article: str,
    start: date,
    end: date,
    *,
    cache_dir: Path,
    fetch: Fetch = http_get,
    refresh: bool = False,
    pause: float = 0.1,
) -> dict[date, int] | None:
    """Views per day, or None when the article has no data (it does not exist, or no views)."""
    url = article_url(project, article, start, end)
    safe = quote(article.replace(" ", "_"), safe="")
    cache = cache_dir / project / f"{safe}_{start:%Y%m%d}_{end:%Y%m%d}.json"
    if cache.is_file() and not refresh:
        status, body = 200, cache.read_text(encoding="utf-8")
    else:
        status, body = 0, ""
        for attempt in range(4):
            status, body = fetch(url)
            if status not in (429, 500, 502, 503, 504):
                break
            time.sleep(2**attempt)
        time.sleep(pause)
        if status == 200:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(body, encoding="utf-8")
    if status == 404:
        return None
    if status != 200:
        raise RuntimeError(f"{url} -> HTTP {status}: {body[:120]}")
    views: dict[date, int] = {}
    for item in json.loads(body)["items"]:
        day = str(item["timestamp"])[:8]
        views[date(int(day[:4]), int(day[4:6]), int(day[6:8]))] = int(item["views"])
    return views


def weekly_views(daily: dict[date, int], weeks: list[date]) -> list[int]:
    """Sum the days of each Monday-to-Sunday week (days with no views count as 0)."""
    return [sum(daily.get(w + timedelta(days=d), 0) for d in range(7)) for w in weeks]
