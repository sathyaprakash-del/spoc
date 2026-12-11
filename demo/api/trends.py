"""The Trends finder pipeline, for the Optimization studio: what each step produced, and a way to run it.

    GET  /api/trends/pipeline       the steps, with numbers read from data/out/live and data/out
    GET  /api/trends/step/{id}      the rows a step produced (at most 40)
    POST /api/trends/run            collect the live trends again, and/or rebuild the pipeline trend files
    GET  /api/trends/job            state and log of the run in progress, or of the last one

Nothing here decides anything. The collecting is `scout.trends`, the check is the real `check_web_trends`
block, the conversion is `scout.build_out`; this file only reads their files and starts them.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter, deque
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from scout import trend_check
from usecase.run import ROOT

router = APIRouter(prefix="/api/trends")
OUT = ROOT / "data" / "out"
OUTPUT = OUT / "output"  # what the Trends finder writes, in English only
LIVE = OUT / "live"
ROWS = 40

STEPS: list[dict[str, Any]] = [
    {
        "id": "discover",
        "title": "Find the risers",
        "block": "collect_web_trends",
        "what": "Reads the most-viewed Tamil and Telugu Wikipedia pages of the last 10 days and keeps the ones whose views jumped.",
        "tool": "Wikimedia page views",
    },
    {
        "id": "explain",
        "title": "Find the reason",
        "block": "collect_web_trends",
        "what": "Looks for why each page jumped: news feeds, Wikipedia and Wikidata facts, Google's trending lists, and one guarded web search for the rest.",
        "tool": "News feeds, Wikidata, Apify MCP",
    },
    {
        "id": "place",
        "title": "Place it in a state",
        "block": "collect_web_trends",
        "what": "Names a state only when the evidence is strong: language, Google Trends interest by state, state news and trending lists. Otherwise it stays India.",
        "tool": "Trendzeist MCP (Google Trends)",
    },
    {
        "id": "label",
        "title": "Label it for films",
        "block": "collect_web_trends",
        "what": "A model gives each topic a category, film relevance and the archive genre and years it points to. It labels only; every number comes from code.",
        "tool": "Model",
    },
    {
        "id": "interest",
        "title": "Read the search interest",
        "block": "scout.interest",
        "what": "Asks Google Trends how much India searched for each topic in the last weeks, five topics at a time with one common anchor, so every topic's number is on one scale. The topic with the most interest this week is 100.",
        "tool": "Trendzeist MCP (Google Trends)",
    },
    {
        "id": "search",
        "title": "Count the searches in the region",
        "block": "scout.search_score",
        "what": "Turns every real signal into one search score: Google interest in the region (asked again under the Tamil name and aliases when it shows 0), Google's trending-now searches, YouTube views, Wikipedia views and news articles. The score says which signals it used.",
        "tool": "Trendzeist and Apify MCP",
    },
    {
        "id": "themes",
        "title": "Find the themes",
        "block": "scout.themes",
        "what": "Collects what the region searches and watches (YouTube videos, news, Google searches, trending-now lines) and a model gives each record one or two theme keywords: police, tiger, escape, temple festival. A theme adds up its views, searches and articles into one score.",
        "tool": "Model",
    },
    {
        "id": "theme_check",
        "title": "Check the themes (agent)",
        "block": "scout.themes",
        "what": "A second model, working as an agent, tries to disprove each record's themes and names against its own text. A theme the text does not support, or a name that is not in it, is dropped.",
        "tool": "Agent with the record text as a tool",
    },
    {
        "id": "check",
        "title": "Check the evidence",
        "block": "check_web_trends",
        "what": "Re-checks every trend with rules and trusts nothing the collector says: growth, windows, state evidence and sources. A trend that fails is dropped with its reasons.",
        "tool": "Rules, no model",
    },
    {
        "id": "build",
        "title": "Build the pipeline trend files",
        "block": "scout.build_out",
        "what": "Turns the trends that can become channels into topics.csv, trends_weekly.csv, events.csv and topic_region.csv, then validates them before replacing the old files.",
        "tool": "Code",
    },
    {
        "id": "handoff",
        "title": "Hand over to Archive to FAST channel",
        "block": "build_channels",
        "what": "The Archive to FAST channel pipeline reads those files: it turns each topic into a theme, picks cleared titles in the topic's language and state, and builds the channel.",
        "tool": "Next pipeline",
    },
]


# What each step reads from, shown in the pipeline: MCP servers and tools by name, the rest by kind
USES: dict[str, list[dict[str, str]]] = {
    "discover": [{"kind": "API", "name": "Wikimedia REST", "detail": "top articles and daily page views of the Tamil and Telugu Wikipedia"}],
    "explain": [
        {"kind": "RSS", "name": "News feeds", "detail": "allow-listed Tamil, Telugu, state and national feeds"},
        {"kind": "API", "name": "Wikipedia and Wikidata", "detail": "release dates, awards and what each page is about"},
        {"kind": "MCP", "name": "trendzeist.news_coverage", "detail": "Google News articles about the topic"},
        {"kind": "MCP", "name": "apify.apify--rag-web-browser", "detail": "one guarded web search for a trend still unexplained (paid, capped)"},
    ],
    "place": [{"kind": "MCP", "name": "trendzeist.interest_by_region", "detail": "Google Trends interest by state"}],
    "label": [{"kind": "Model", "name": "the configured model", "detail": "category, film relevance, archive genre and years"}],
    "interest": [{"kind": "MCP", "name": "trendzeist.interest_over_time", "detail": "Google Trends in the region, five topics per query with one common anchor"}],
    "themes": [
        {"kind": "Model", "name": "the configured model", "detail": "theme keywords, English titles, films and names for every record; a line and story words for each top theme"},
        {"kind": "RSS", "name": "Google trending-now lists, news, YouTube videos", "detail": "the records it reads (from the steps before)"},
    ],
    "theme_check": [{"kind": "Agent", "name": "checker agent", "detail": "tries to disprove each record's themes and names; tool: read_record"}],
    "search": [
        {"kind": "MCP", "name": "trendzeist.interest_over_time", "detail": "the 10 best topics that show 0 are asked again under their Tamil name"},
        {"kind": "MCP", "name": "apify.apify--google-trends-scraper", "detail": "optional, off by default (--apify-trends): Google Trends next to the hottest topic, for topics still at 0 (slow, paid)"},
        {"kind": "MCP", "name": "apify.streamers--youtube-scraper", "detail": "views of the newest videos for the best topics (paid, capped)"},
        {"kind": "MCP", "name": "apify.get-actor-run, get-dataset-items", "detail": "wait for an Apify run and read its rows"},
        {"kind": "RSS", "name": "Google trending-now lists", "detail": "approximate searches, the region's list first"},
        {"kind": "API", "name": "Wikimedia page views, news counts", "detail": "from the collection"},
    ],
    "check": [{"kind": "Code", "name": "check_web_trends", "detail": "rules, no model"}],
    "build": [{"kind": "Code", "name": "scout.build_out", "detail": "writes the English trend files and validates them"}],
    "handoff": [],
}
MCP_LOG = LIVE / "mcp_calls.jsonl"
# the collector is one process: its MCP calls belong to the step that makes them
COLLECTOR_STEP_OF_TOOL = {"interest_by_region": "place", "news_coverage": "explain", "apify--rag-web-browser": "explain"}
STAGE_STEP = {"trend_risers": "discover", "trend_interest": "interest", "trend_themes": "themes", "trend_search": "search"}


def _avoid() -> dict[str, Any]:
    """The words the user keeps out of the themes: config/theme_avoid.json, shown as it stands now."""
    from scout.themes import AVOID_FILE, load_avoid

    got = load_avoid()
    return {"path": f"config/{AVOID_FILE.name}", "themes": got.themes, "records": got.records}


def mcp_calls() -> dict[str, list[dict[str, Any]]]:
    """step id -> [{server, tool, calls, cached}]: the MCP calls the last run made, from the log the run wrote."""
    count: dict[tuple[str, str, str], list[int]] = {}
    try:
        lines = MCP_LOG.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        step = STAGE_STEP.get(d["step"], d["step"])
        if step == "discover":
            step = COLLECTOR_STEP_OF_TOOL.get(d["tool"], "discover")
        c = count.setdefault((step, d["server"], d["tool"]), [0, 0])
        c[0] += 1
        c[1] += 1 if d["cached"] else 0
    out: dict[str, list[dict[str, Any]]] = {}
    for (step, server, tool), (n, cached) in sorted(count.items()):
        out.setdefault(step, []).append({"server": server, "tool": tool, "calls": n, "cached": cached})
    return out


def read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def live(name: str) -> list[dict[str, str]]:
    return read(LIVE / f"trend_{name}.csv")


def fnum(value: str, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def english(name: str) -> str:
    """The English form of a name kept by the build (live/english_names.json); the name itself if it has none."""
    return str(_json(LIVE / "english_names.json").get(name, name))


def topic_names() -> dict[str, dict[str, str]]:
    return {t["topic_id"]: t for t in live("topics")}


def today_of_run(events: list[dict[str, str]]) -> str:
    return max((e["detected_at"] for e in events), default="")[:10]


# ---------------------------------------------------------------- the real check


def run_check(
    min_state_confidence: float = 0.7, save: bool = False
) -> dict[str, Any] | None:
    """Run the real check_web_trends block over the saved live tables; `save` keeps which events passed."""
    return trend_check.run_check(LIVE, min_state_confidence, save)


# ---------------------------------------------------------------- what each step produced


def stats_and_rows(
    step: str,
) -> tuple[list[dict[str, str]], list[str], list[dict[str, Any]]]:
    """(numbers, column names, rows) for one step."""
    topics = topic_names()
    events = live("events")

    def name(tid: str) -> str:
        return english(topics.get(tid, {}).get("canonical_name", tid))

    if step == "discover":
        obs = [
            o for o in live("observations") if o["metric_type"] == "wikipedia_pageviews"
        ]
        per: dict[tuple[str, str], list[float]] = {}
        for o in obs:
            per.setdefault((o["topic_id"], o["language_code"]), []).append(
                fnum(o["metric_value"])
            )
        rows: list[dict[str, Any]] = sorted(
            (
                {
                    "topic": name(t),
                    "language": lang,
                    "days": len(v),
                    "latest_day_views": int(v[-1]),
                    "views_in_window": int(sum(v)),
                }
                for (t, lang), v in per.items()
            ),
            key=lambda r: -int(r["views_in_window"]),
        )
        langs = Counter(r["language"] for r in rows)
        stats = [
            {"label": "Rising pages", "value": str(len(rows))},
            *(
                {"label": f"Language {k}", "value": str(v)}
                for k, v in sorted(langs.items())
            ),
        ]
        return (
            stats,
            ["topic", "language", "days", "latest_day_views", "views_in_window"],
            rows,
        )
    if step == "explain":
        sources = live("sources")
        kinds = Counter(s["source_type"] for s in sources)
        rows = [
            {
                "type": s["source_type"],
                "title": s["article_title"][:90],
                "url": s["source_url"],
            }
            for s in sources
            if s["source_type"] != "wikipedia_pageviews"
        ]
        explained = sum(
            1
            for e in events
            if not e["trend_reason"].lower().startswith("it is unexplained")
        )
        stats = [
            {"label": "Sources", "value": str(len(sources))},
            {"label": "Trends with a reason", "value": f"{explained} of {len(events)}"},
            *({"label": k, "value": str(v)} for k, v in kinds.most_common(4)),
        ]
        return stats, ["type", "title", "url"], rows
    if step == "place":
        regions = Counter(e["region_code"] for e in events)
        rows = [
            {
                "topic": name(e["topic_id"]),
                "language": e["language_code"],
                "region": e["region_code"],
                "confidence": round(fnum(e["geo_confidence"]), 2),
                "signals": _signals(e["geo_signals"]),
            }
            for e in sorted(events, key=lambda e: -fnum(e["trend_score"]))
        ]
        named = sum(v for k, v in regions.items() if k != "IN")
        stats = [
            {"label": "State named", "value": f"{named} of {len(events)}"},
            *({"label": k, "value": str(v)} for k, v in regions.most_common(5)),
        ]
        return stats, ["topic", "language", "region", "confidence", "signals"], rows
    if step == "label":
        rows = [
            {
                "topic": t["canonical_name"],
                "category": t["category"],
                "film_relevance": t["film_relevance"],
                "archive_genre": t["archive_genre"],
                "years": f"{int(fnum(t['archive_year_from']))}-{int(fnum(t['archive_year_to']))}"
                if fnum(t["archive_year_from"])
                else "",
            }
            for t in live("topics")
        ]
        rel = Counter(r["film_relevance"] for r in rows)
        stats = [{"label": "Topics", "value": str(len(rows))}] + [
            {"label": f"Film relevance {k or 'none'}", "value": str(v)}
            for k, v in rel.most_common()
        ]
        return (
            stats,
            ["topic", "category", "film_relevance", "archive_genre", "years"],
            rows,
        )
    if step == "check":
        checked = run_check(
            float(_json(LIVE / "check_report.json").get("min_state_confidence", 0.7))
        )
        if checked is None:
            return [], [], []
        rows = [
            {
                "result": "rejected",
                "trend": r["subject"],
                "why": "; ".join(r["reasons"])[:160],
            }
            for r in checked["rejected"]
        ] + [
            {"result": "warning", "trend": "", "why": w[:160]}
            for w in checked["warnings"]
        ]
        stats = [
            {"label": "Passed", "value": str(checked["passed"])},
            {"label": "Rejected", "value": str(len(checked["rejected"]))},
            {"label": "Warnings", "value": str(len(checked["warnings"]))},
        ]
        return stats, ["result", "trend", "why"], rows
    if step == "interest":
        got = read(LIVE / "trend_interest.csv")
        hottest = max((float(g["interest_week"] or 0) for g in got), default=0.0)
        rows = [
            {
                "topic": g["query"],
                "interest": round(100 * float(g["interest_week"]) / hottest, 1) if hottest else 0,
                "peak_date": g["interest_peak_date"],
                "direction": g["direction"],
                "comparable": g["comparable"],
            }
            for g in sorted(got, key=lambda g: -float(g["interest_week"] or 0))
        ]
        stats = [
            {"label": "Topics answered", "value": str(len(got))},
            {"label": "Hottest", "value": rows[0]["topic"] if rows else "none"},
            {"label": "On one scale", "value": f"{sum(1 for g in got if g['comparable'] == 'yes')} of {len(got)}"},
        ]
        return stats, ["topic", "interest", "peak_date", "direction", "comparable"], rows
    if step == "search":
        got = read(LIVE / "trend_search.csv")
        rows = [
            {"topic": g["name"], "score": g["search_score"], "signals": g["signals"], "based_on": g["basis"]}
            for g in got
        ]
        stats = [
            {"label": "Topics scored", "value": str(len(got))},
            {"label": "Highest", "value": rows[0]["topic"] if rows else "none"},
            {"label": "With YouTube views", "value": str(sum(1 for g in got if g["youtube_views"] not in ("", "0")))},
        ]
        return stats, ["topic", "score", "signals", "based_on"], rows
    if step in ("themes", "theme_check"):
        themes = read(LIVE / "trend_themes.csv")
        records = read(LIVE / "trends.csv")
        run = _json(LIVE / "trend_themes_run.json")
        if step == "themes":
            rows = [
                {"rank": t["rank"], "region": t["region"], "theme": t["theme"], "views": t["views"], "search": t["search"], "records": t["records"], "score": t["score"], "origin": t["origin"]}
                for t in themes
            ]
            stats = [
                {"label": "Records read", "value": str(run.get("records", 0))},
                {"label": "Themes", "value": str(len(themes))},
                {"label": "Dummy themes", "value": str(run.get("dummy", 0))},
            ]
            return stats, ["rank", "region", "theme", "views", "search", "records", "score", "origin"], rows
        rows = [{"record": r["record"], "source": r["source"], "theme": r["theme"], "result": r["check"], "title": r["title"]} for r in records]
        stats = [
            {"label": "Verified", "value": str(run.get("verified", 0))},
            {"label": "Corrected", "value": str(run.get("corrected", 0))},
            {"label": "Records with a theme", "value": str(run.get("records_with_theme", 0))},
        ]
        return stats, ["record", "source", "theme", "result", "title"], rows
    if step == "build":
        out_topics = read(OUTPUT / "topic_region.csv")
        names = {t["topic"] for t in read(OUTPUT / "topics.csv")}
        events_out = read(OUTPUT / "events.csv")
        report = _json(OUTPUT / "build_report.json")
        rows = [
            {
                "topic": r["topic"],
                "language": r["language"],
                "state": r["region_code"],
                "outcome": "built",
            }
            for r in out_topics
            if r["topic"] in names
        ] + [
            {
                "topic": s["topic"],
                "language": "",
                "state": "",
                "outcome": f"skipped: {s['why']}",
            }
            for s in report.get("skipped", [])
        ]
        stats = [
            {"label": "Topics built", "value": str(len(names))},
            {"label": "Events built", "value": str(len(events_out))},
            {"label": "Skipped", "value": str(len(report.get("skipped", [])))},
        ]
        return stats, ["topic", "language", "state", "outcome"], rows
    if step == "handoff":
        ready = [t["topic"] for t in read(OUTPUT / "topics.csv")]
        return (
            [{"label": "Topics ready for channels", "value": str(len(ready))}],
            ["topic"],
            [{"topic": n} for n in ready],
        )
    raise HTTPException(404, f"no step {step!r}")


def _signals(raw: str) -> str:
    try:
        s = json.loads(raw or "{}")
    except ValueError:
        return ""
    parts = []
    if s.get("google_trends"):
        parts.append(
            "Google Trends "
            + ", ".join(f"{k} {v}" for k, v in s["google_trends"].items())
        )
    if s.get("state_news"):
        parts.append("state news")
    if s.get("state_trending"):
        parts.append("state trending list")
    return "; ".join(parts) or "language only"


def _json(path: Path) -> dict[str, Any]:
    try:
        return dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------- the job

HISTORY = ROOT / "runs" / "trends" / "history.jsonl"
JOB_LOCK = threading.Lock()
LOG: deque[str] = deque(maxlen=300)
# Studio block id -> the step of the pipeline that shows its numbers
STEP_OF = {
    "trend_risers": "discover",
    "trend_reasons": "explain",
    "trend_states": "place",
    "trend_labels": "label",
    "trend_interest": "interest",
    "trend_themes": "themes",
    "trend_search": "search",
    "check_theme_labels": "theme_check",
    "check_web_trends": "check",
    "build_trend_files": "build",
}
COLLECTOR = ["trend_risers", "trend_reasons", "trend_states", "trend_labels"]
EMPTY_JOB: dict[str, Any] = {
    "state": "idle", "n": 0, "mode": "", "stage": "", "started": "", "finished": "", "code": None, "config": {}, "steps": {}, "archive": None,
}  # fmt: skip
JOB: dict[str, Any] = dict(EMPTY_JOB)


class RunBody(BaseModel):
    mode: Literal["collect", "rebuild"] = "rebuild"
    languages: list[Literal["ta", "te"]] = ["ta"]  # Tamil only for now
    days: int = Field(default=10, ge=3, le=30)
    paid_search: bool = False
    google_trends: bool = True
    model: bool = True
    min_state_confidence: float = Field(default=0.7, ge=0.5, le=1.0)
    max_topics: int = Field(default=25, ge=1, le=50)
    relevance: Literal["high", "medium"] = "medium"
    interest: bool = True
    interest_topics: int = Field(default=25, ge=5, le=40)
    interest_timeframe: Literal["today 1-m", "today 3-m", "today 12-m"] = "today 3-m"
    # the region whose searches are read and counted (a Google Trends geo code), and the search score's extra sources
    # the regions whose searches are read and counted (Google Trends geo codes); the first one ranks the topics
    regions: list[Literal["IN-TN", "IN-TG", "IN-AP", "IN-KA", "IN-KL", "IN-MH", "IN-DL", "IN"]] = Field(default=["IN-TN"], min_length=1)
    search: bool = True
    apify_calls: int = Field(default=6, ge=0, le=10)
    fill_to: int = Field(default=10, ge=0, le=20)  # invented (dummy) themes fill up to this many when real ones are fewer
    # when the run succeeds, start the Archive to FAST channel run for this person (the Media API's local demo identity)
    archive: bool = False
    owner: str = Field(default="", max_length=200)


MEDIA_API = os.environ.get("SPOC_MEDIA_API", "http://127.0.0.1:8010")
ARCHIVE_TITLE = "Archive to FAST channel"
ARCHIVE_KEY = "archive-to-fast-channel"  # one Archive spec per person: the Studio and this trigger share it


def _media(
    method: str, path: str, cookie: str, body: dict[str, Any] | None = None
) -> tuple[Any, str]:
    """One call to the Media API as the local demo identity; returns the JSON and the session cookie it set."""
    request = urllib.request.Request(
        f"{MEDIA_API}/api/media{path}",
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Content-Type": "application/json",
            "Origin": "http://localhost:5173",
            "Cookie": cookie,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode("utf-8")
            set_cookie = response.headers.get("Set-Cookie", "")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        try:
            detail = json.loads(detail).get("detail", detail)
        except ValueError:
            pass
        raise RuntimeError(f"Media API {exc.code}: {detail}") from exc
    except OSError as exc:
        raise RuntimeError(
            f"the Media API is not reachable ({exc}); start it with make media-api"
        ) from exc
    return (json.loads(text) if text else None), set_cookie.split(";")[0]


def start_archive(owner: str, trend_run: str) -> dict[str, Any]:
    """Start the Archive to FAST channel run on the new data/out, for `owner`. It is a dry run that waits for approval."""
    if not owner:
        raise RuntimeError("no owner: sign in to the Studio to start the Archive run")
    _, cookie = _media("POST", "/session", "", {"email": owner})
    dataset, _ = _media("POST", "/datasets", cookie, {"path": "data/out"})
    spec = next(
        (
            s
            for s in _media("GET", "/specs", cookie)[0]
            if s["body"].get("title") == ARCHIVE_TITLE
        ),
        None,
    )
    if spec is None:
        spec, _ = _media(
            "POST", "/specs", cookie,
            {
                "title": ARCHIVE_TITLE,
                "client_key": ARCHIVE_KEY,
                "setup": {
                    "goal": "Decide which archive themes can launch a rights-cleared, profitable FAST channel next week.",
                    "decision": "Per theme and territory: GO or NO-GO; every queued title: cleared, not_cleared or unclear.",
                    "subjects": ["media-archive"],
                    "kpis": ["Rights clearance", "Trend uplift", "Slot hours", "Revenue", "Cost", "Margin"],
                },
            },
        )  # fmt: skip
    started, _ = _media(
        "POST", f"/specs/{spec['id']}/runs", cookie,
        {"revision": spec["revision"], "dataset_id": dataset["id"], "request_key": f"trends-{trend_run}"},
    )  # fmt: skip
    return {
        "state": "started",
        "job_id": started["id"],
        "spec_id": spec["id"],
        "dataset_id": dataset["id"],
        "error": "",
    }


def _stream(cmd: list[str]) -> int:
    LOG.append("$ " + " ".join(cmd[2:]))
    proc = subprocess.Popen(
        cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        LOG.append(line.rstrip()[:300])
    return proc.wait()


def status_path() -> Path:
    """Where the run's state is published for the Archive pipeline's first step (the trend_status tool reads it)."""
    return Path(os.environ.get("SPOC_TRENDS_STATUS") or LIVE / "trends_status.json")


def _publish() -> None:
    """Write the run's state: idle, running (and its stage), done or failed. Read by the Archive pipeline's wait step."""
    try:
        run_id = (read(OUTPUT / "trend_run.csv") or [{}])[0].get("run_id", "") if JOB["state"] == "done" else ""
        path = status_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "state": JOB["state"],
                    "run": JOB["n"],
                    "stage": JOB["stage"],
                    "started": JOB["started"],
                    "finished": JOB["finished"],
                    "run_id": run_id,
                    "mode": JOB["mode"],
                }
            )
            + "\n",
            encoding="utf-8",
        )
    except OSError:
        pass


def _step(block: str, status: str, **extra: Any) -> None:
    JOB["steps"][block] = {**JOB["steps"].get(block, {}), "status": status, **extra}
    _publish()


def _note(block: str) -> str:
    stats, _, _ = stats_and_rows(STEP_OF[block])
    text = ", ".join(f"{s['label']}: {s['value']}" for s in stats[:2])
    used = mcp_calls().get(STEP_OF[block], [])
    if used:  # which MCP server and tool the step really called in this run
        text += " · MCP " + ", ".join(f"{u['server']}.{u['tool']} ×{u['calls']}" + (f" ({u['cached']} cached)" if u["cached"] else "") for u in used)
    return text


def _timed(blocks: list[str], run: Any) -> int:
    """Run one stage; the blocks it covers share its start and duration."""
    t0 = time.time()
    at = int((t0 - JOB["t0"]) * 1000)
    os.environ["SPOC_MCP_STEP"] = blocks[0]
    for b in blocks:
        _step(b, "running", at=at)
    code = int(run())
    ms = int((time.time() - t0) * 1000)
    for b in blocks:
        _step(
            b,
            "done" if code == 0 else "failed",
            ms=ms,
            note=_note(b) if code == 0 else "failed: see the log",
        )
    return code


def _languages(body: RunBody) -> list[str]:
    """The languages to collect: those chosen, and the language of each chosen region (Tamil Nadu is Tamil)."""
    from scout.themes import REGION_LANG

    return sorted({*body.languages, *(REGION_LANG[r] for r in body.regions if r in REGION_LANG)})


def _mode_of(body: RunBody) -> str:
    """"Use the trends collected earlier" with nothing collected would only run the later steps on nothing (and spend
    on them): it collects first."""
    return "collect" if body.mode == "rebuild" and not live("events") else body.mode


def _work(body: RunBody) -> None:
    if _mode_of(body) != body.mode:
        LOG.append("nothing has been collected yet: collecting the live trends first")
        body = body.model_copy(update={"mode": "collect"})
        JOB["mode"] = "collect"
    code = 0
    JOB["t0"] = time.time()
    try:
        if body.mode == "collect":
            JOB["stage"] = "collecting the live trends"
            cmd = [sys.executable, "-m", "scout.trends", "--languages", *_languages(body), "--days", str(body.days),
                   "--out", str(LIVE), "--apify-calls", "5" if body.paid_search else "0"]  # fmt: skip
            if not body.google_trends:
                cmd.append("--no-trendzeist")
            if not body.model:
                cmd.append("--no-model")
            code = _timed(COLLECTOR, lambda: _stream(cmd))
        else:
            when = max((e["detected_at"] for e in live("events")), default="")
            for b in COLLECTOR:
                _step(
                    b,
                    "skipped",
                    note=f"kept the data collected {when[:16].replace('T', ' ')}"
                    if when
                    else "nothing collected yet",
                )
        if code == 0:
            if body.interest and body.google_trends:
                JOB["stage"] = "reading the search interest"

                def interest_run() -> int:
                    for n, geo in enumerate(body.regions):
                        cmd = [sys.executable, "-m", "scout.interest", "--out", str(LIVE), "--top", str(body.interest_topics),
                               "--timeframe", body.interest_timeframe, "--geo", geo]  # fmt: skip
                        if n:
                            cmd.append("--no-weekly")  # the first region's weekly curves feed trends_weekly
                        if not body.model:
                            cmd.append("--no-model")
                        _stream(cmd)
                    return 0

                _timed(["trend_interest"], interest_run)  # Google may refuse: the run goes on with the last numbers
            else:
                _step("trend_interest", "skipped", note="switched off" if not body.interest else "Google Trends lookups are off")
            if body.search:
                JOB["stage"] = "counting the searches"

                def search_run() -> int:
                    for geo in body.regions:
                        cmd = [sys.executable, "-m", "scout.search_score", "--out", str(LIVE), "--geo", geo,
                               "--top", str(body.interest_topics), "--apify-calls", str(body.apify_calls)]  # fmt: skip
                        if not body.model:
                            cmd.append("--no-model")
                        _stream(cmd)
                    return 0

                _timed(["trend_search"], search_run)  # a source that fails leaves its signal empty; the run goes on
            else:
                _step("trend_search", "skipped", note="switched off")
            JOB["stage"] = "finding the themes and checking them"
            cmd = [sys.executable, "-m", "scout.themes", "--out", str(LIVE), "--regions", *body.regions,
                   "--fill-to", str(body.fill_to)]  # fmt: skip
            if not body.model:
                cmd.append("--no-model")
            _timed(["trend_themes", "check_theme_labels"], lambda: _stream(cmd))  # a model failure leaves records unchecked, it does not stop the run
            JOB["stage"] = "checking the evidence"

            def check() -> int:
                got = run_check(body.min_state_confidence, save=True)
                if got is None:
                    LOG.append("nothing to check: no live trends yet")
                    return 1
                LOG.append(got["summary"])
                return 0 if got["passed"] else 1

            code = _timed(["check_web_trends"], check)
        if code == 0:
            JOB["stage"] = "building the pipeline trend files"
            cmd = [
                sys.executable,
                "-m",
                "scout.build_out",
                "--dir",
                str(OUT),
                "--max-topics",
                str(body.max_topics),
                "--relevance",
                body.relevance,
                "--region",
                body.regions[0],
            ]
            code = _timed(["build_trend_files"], lambda: _stream(cmd))
    except Exception as exc:  # the job must always end in a state the page can show
        LOG.append(f"error: {exc}")
        code = 1
    if code == 0 and not body.archive:
        _step("start_archive_run", "skipped", note="switched off: no Archive run is started")
    if code == 0 and body.archive:
        JOB["stage"] = "starting the Archive to FAST channel run"
        _step("start_archive_run", "running", at=int((time.time() - JOB["t0"]) * 1000))
        started_at = time.time()
        try:
            run_id = (read(OUTPUT / "trend_run.csv") or [{}])[0].get("run_id", "") or str(
                int(time.time())
            )
            JOB["archive"] = start_archive(body.owner, run_id)
            LOG.append(
                f"Archive to FAST channel run started: {JOB['archive']['job_id']}"
            )
            _step("start_archive_run", "done", ms=int((time.time() - started_at) * 1000), note=f"Archive run started: {JOB['archive']['job_id']}")
        except Exception as exc:  # the trend run itself succeeded; say why the Archive run did not start
            JOB["archive"] = {"state": "failed", "job_id": "", "error": str(exc)[:300]}
            LOG.append(f"Archive run not started: {exc}")
            _step("start_archive_run", "failed", ms=int((time.time() - started_at) * 1000), note=f"not started: {str(exc)[:120]}")
    JOB.update(
        state="done" if code == 0 else "failed",
        code=code,
        stage="",
        finished=datetime.now().isoformat(timespec="seconds"),
    )
    JOB["total_ms"] = int((time.time() - JOB["t0"]) * 1000)
    _publish()
    try:
        HISTORY.parent.mkdir(parents=True, exist_ok=True)
        with HISTORY.open("a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        **{k: v for k, v in JOB.items() if k != "t0"},
                        "log": list(LOG)[-40:],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    except OSError:
        pass
    JOB_LOCK.release()


@router.post("/run")
def start(body: RunBody) -> dict[str, Any]:
    if not JOB_LOCK.acquire(blocking=False):
        raise HTTPException(409, "a run is already in progress")
    LOG.clear()
    MCP_LOG.unlink(missing_ok=True)
    os.environ["SPOC_MCP_LOG"] = str(MCP_LOG)
    n = max([int(JOB.get("n", 0)), *[int(r.get("n", 0)) for r in runs()]]) + 1
    JOB.clear()
    JOB.update(EMPTY_JOB)
    JOB.update(
        state="running",
        n=n,
        mode=body.mode,
        stage="starting",
        started=datetime.now().isoformat(timespec="seconds"),
        config=body.model_dump(),
        steps={},
        t0=time.time(),
    )
    _publish()
    threading.Thread(target=_work, args=(body,), daemon=True).start()
    time.sleep(0.05)
    return job()


@router.get("/job")
def job() -> dict[str, Any]:
    return {**{k: v for k, v in JOB.items() if k != "t0"}, "log": list(LOG)[-60:]}


@router.get("/runs")
def runs() -> list[dict[str, Any]]:
    """Every saved run, newest first."""
    try:
        lines = HISTORY.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [json.loads(x) for x in reversed(lines) if x.strip()][:50]


@router.get("/pipeline")
def pipeline() -> dict[str, Any]:
    events = live("events")
    steps = []
    used = mcp_calls()
    for s in STEPS:
        stats, _, rows = stats_and_rows(s["id"])
        steps.append({**s, "stats": stats, "rows": len(rows), "done": bool(rows), "uses": USES.get(s["id"], []), "mcp": used.get(s["id"], [])})
    return {
        "steps": steps,
        "collectedAt": max((e["detected_at"] for e in events), default=""),
        "window": [
            min((e["window_start"] for e in events), default=""),
            max((e["window_end"] for e in events), default=""),
        ],
        "job": job(),
    }


@router.get("/step/{step}")
def step_rows(step: str) -> dict[str, Any]:
    stats, columns, rows = stats_and_rows(step)
    return {
        "id": step,
        "stats": stats,
        "columns": columns,
        "rows": rows[:ROWS],
        "total": len(rows),
    }


@router.get("/themes/{rank}")
def theme_titles(rank: int) -> dict[str, Any]:
    """One theme: the old archive movies and shows that fit it (before any rights check; the Archive pipeline adds those)
    and the records behind it. A dummy theme has no old titles and no records."""
    from contract.layout import find
    from scout.theme_match import match_theme

    row = next((t for t in read(OUTPUT / "trend_themes.csv") if t["rank"] == str(rank)), None)
    if row is None:
        raise HTTPException(404, f"no theme number {rank}")
    titles = read(find(OUT, "titles_regional.csv")) if row["origin"] != "dummy" else []
    records = [
        r
        for r in read(OUTPUT / "trends.csv")
        if r["region"] == row["region"] and row["theme"] in [x.strip() for x in r["theme"].split(";")]
    ]
    records.sort(key=lambda r: -float(r["views"] or r["searches"] or r["interest"] or 0))
    return {"theme": row, "matches": match_theme(row, titles), "records": records[:12]}


# ---------------------------------------------------------------- the setup the pipeline runs on


def _lines(path: Path) -> int:
    try:
        with path.open("rb") as f:
            return max(sum(1 for _ in f) - 1, 0)
    except OSError:
        return 0


def _file(path: Path) -> dict[str, Any]:
    ok = path.is_file()
    return {
        "path": str(path.relative_to(ROOT)),
        "exists": ok,
        "rows": _lines(path) if ok and path.suffix == ".csv" else None,
        "modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(
            timespec="minutes"
        )
        if ok
        else "",
    }


@router.get("/config")
def config() -> dict[str, Any]:
    """Everything the pipeline reads and is limited by, read from the real config files and constants."""
    import os

    import yaml

    from blocks.check_web_trends.block import CheckSettings
    from scout import signals
    from scout.logic import LANGUAGE_NAME, PROJECTS
    from scout.mcp import McpConfig
    from scout.web import Policy

    policy = Policy.load(trend_job=True)
    agent_policy = Policy.load()
    servers = McpConfig.load().servers
    sources = (
        yaml.safe_load(
            (ROOT / "config" / "scout_sources.yaml").read_text(encoding="utf-8")
        )
        or {}
    )
    check = CheckSettings()
    provider = os.environ.get("MODEL_PROVIDER", "").strip().lower()
    return {
        "sources": [
            {
                "name": "Wikimedia page views",
                "kind": "API",
                "detail": f"Top articles and daily views for {', '.join(f'{LANGUAGE_NAME[k]} ({v}.org)' for k, v in PROJECTS.items())}",
                "key": False,
            },
            {
                "name": "News feeds",
                "kind": "RSS",
                "detail": f"{len(policy.feeds)} feeds from the allow-listed domains; Tamil, Telugu, state and national",
                "key": False,
            },
            {
                "name": "Wikipedia and Wikidata facts",
                "kind": "API",
                "detail": "Release dates, awards and what each page is about",
                "key": False,
            },
            {
                "name": "Google trending lists",
                "kind": "RSS",
                "detail": "Trending now for India, Tamil Nadu, Telangana and Andhra Pradesh; saved with the date",
                "key": False,
            },
        ],
        "mcp": [
            {
                "name": s.name,
                "transport": s.transport,
                "runs": " ".join([s.command, *s.args]).strip()
                if s.transport == "stdio"
                else s.url.split("?")[0],
                "tools": list(s.allow_tools),
                "cacheHours": s.cache_hours,
                "callTimeout": s.call_timeout,
                "key": bool(s.token_env),
                "keySet": bool(s.token_env and os.environ.get(s.token_env)),
            }
            for s in servers.values()
        ],
        "limits": {
            "domains": list(policy.domains),
            "fetchesPerRun": policy.max_fetches,
            "agentFetchesPerRun": agent_policy.max_fetches,
            "feedItems": policy.max_feed_items,
            "apifyCallsPerRun": 15,
            "apifyUsdPerRun": 0.5,
            "apifyMonthlyCapUsd": 5,
        },
        "avoid": _avoid(),
        "model": {
            "provider": provider or "offline",
            "id": os.environ.get("MODEL_ID", "") if provider else "",
            "role": "labels topics only; every number comes from code",
        },
        "rules": {
            "stateStart": signals.PRIOR,
            "stateThreshold": signals.THRESHOLD,
            "stateLead": signals.LEAD,
            "newsWeight": signals.NEWS,
            "trendingWeight": signals.TRENDING,
            "googleTrendsMax": signals.GT_MAX,
            "checkMinStateConfidence": check.min_state_confidence,
            "checkDays": check.days,
        },
        "inputs": [
            _file(LIVE / f"trend_{n}.csv")
            for n in (
                "topics",
                "sources",
                "observations",
                "events",
                "snapshots",
                "weekly_history",
                "interest",
                "interest_weekly",
                "search",
                "videos",
            )
        ]
        + [_file(LIVE / "check_report.json")],
        "outputs": [
            _file(OUTPUT / n)
            for n in (
                "top_trends.csv",
                "top_searches.csv",
                "trend_themes.csv",
                "trends.csv",
                "topics.csv",
                "trends_weekly.csv",
                "events.csv",
                "topic_region.csv",
                "trend_run.csv",
                "build_report.json",
            )
        ],
        "cache": {"path": "runs/scout/raw", "hours": 24},
    }


# ---------------------------------------------------------------- the report: real figures from the last run

LANG = {"ta": "Tamil", "te": "Telugu"}
STATE = {
    "IN": "India only (no state named)",
    "IN-TN": "Tamil Nadu",
    "IN-TG": "Telangana",
    "IN-AP": "Andhra Pradesh",
    "IN-AP|IN-TG": "Andhra Pradesh or Telangana",
}


def _state_name(code: str) -> str:
    return STATE.get(code, code)


@router.get("/report")
def report() -> dict[str, Any]:
    events = live("events")
    if not events:
        return {"ready": False}
    topics = topic_names()
    sources = live("sources")
    history = live("weekly_history")
    built = {t["topic"] for t in read(OUTPUT / "topics.csv")}
    out_topics = read(OUTPUT / "topics.csv")
    build = _json(OUTPUT / "build_report.json")
    skipped = {s["topic"]: s["why"] for s in build.get("skipped", [])}
    check = _json(LIVE / "check_report.json")

    def pretty(tid: str) -> str:
        named = english(topics.get(tid, {}).get("canonical_name", tid))
        return " ".join(named.replace(",", " ").split())

    # weekly page views of the risers: the last 12 weeks and the 12 before them
    weeks = sorted({h["week"] for h in history})
    last, before = weeks[-12:], weeks[-24:-12]
    per: dict[str, dict[str, float]] = {"all": {}, "ta": {}, "te": {}}
    for h in history:
        v = fnum(h["views"])
        for key in ("all", h["language_code"]):
            if key in per:
                per[key][h["week"]] = per[key].get(h["week"], 0.0) + v
    series = {k: [round(per[k].get(w, 0.0)) for w in last] for k in per}
    compare = {k: [round(per[k].get(w, 0.0)) for w in before] for k in per}

    explained = [
        e
        for e in events
        if not e["trend_reason"].lower().startswith("it is unexplained")
    ]
    named = [e for e in events if e["region_code"] != "IN"]
    this_week, prev_week = series["all"][-1], series["all"][-2]
    cards = [
        {
            "id": "found",
            "label": "Trends found",
            "value": str(len(events)),
            "note": f"{len({e['topic_id'] for e in events})} topics in {len({e['language_code'] for e in events})} languages",
        },
        {
            "id": "reason",
            "label": "With a reason",
            "value": f"{len(explained)} of {len(events)}",
            "note": "a news item, fact or search explains it",
        },
        {
            "id": "state",
            "label": "State named",
            "value": f"{len(named)} of {len(events)}",
            "note": "only where the evidence is strong",
        },
        {
            "id": "check",
            "label": "Passed the check",
            "value": str(check.get("passed", "-")),
            "note": f"{len(check.get('rejected', []))} rejected, {len(check.get('warnings', []))} warnings",
        },
        {
            "id": "built",
            "label": "Topics for channels",
            "value": str(len(built)),
            "note": f"{len(skipped)} skipped, with a reason each",
        },
    ]

    def group(key: Any, label: Any) -> list[dict[str, Any]]:
        acc: dict[str, dict[str, float]] = {}
        for e in events:
            k = key(e)
            a = acc.setdefault(k, {"trends": 0, "score": 0.0, "views": 0.0, "built": 0})
            a["trends"] += 1
            a["score"] += fnum(e["trend_score"])
            a["views"] += fnum(e["recent_views"])
            a["built"] += 1 if pretty(e["topic_id"]) in built else 0
        return sorted(
            (
                {
                    "label": label(k),
                    "trends": int(a["trends"]),
                    "score": round(a["score"] / a["trends"], 1),
                    "views": int(a["views"]),
                    "built": int(a["built"]),
                }
                for k, a in acc.items()
            ),
            key=lambda r: (-r["trends"], r["label"]),
        )

    by_state = group(lambda e: e["region_code"], _state_name)
    by_language = group(lambda e: e["language_code"], lambda k: LANG.get(k, k))
    genres: dict[str, int] = {}
    for t in out_topics:
        genres[t["genre"]] = genres.get(t["genre"], 0) + 1
    by_genre = [
        {"label": g, "topics": n}
        for g, n in sorted(genres.items(), key=lambda x: (-x[1], x[0]))
    ]

    top = []
    for e in sorted(events, key=lambda e: -fnum(e["trend_score"]))[:15]:
        name = pretty(e["topic_id"])
        top.append(
            {
                "topic": name,
                "language": LANG.get(e["language_code"], e["language_code"]),
                "state": _state_name(e["region_code"]),
                "score": round(fnum(e["trend_score"]), 1),
                "growth": round(fnum(e["growth_percentage"])),
                "views": int(fnum(e["recent_views"])),
                "reason": e["trend_reason"][:140],
                "outcome": "Built into a topic"
                if name in built
                else skipped.get(name, "Not built"),
            }
        )

    ranked = read(OUTPUT / "top_trends.csv")
    said = {r["related_topic"]: r["description"] for r in read(OUTPUT / "events.csv")}
    top_trends = [
        {
            **r,
            "language": LANG.get(r["language"], r["language"]),
            "state": _state_name(r["state"]),
            "what": said.get(r["topic"], "")[:150],
        }
        for r in ranked
    ]
    by_interest = max(ranked, key=lambda r: float(r["interest"] or 0), default=None)
    if ranked:
        cards += [
            {"id": "top", "label": "Top trend", "value": ranked[0]["topic"], "note": f"trend score {ranked[0]['trend_score']}"},
            {
                "id": "hottest",
                "label": "Most searched",
                "value": by_interest["topic"] if by_interest and float(by_interest["interest"] or 0) > 0 else "none",
                "note": "most Google interest this week (index 100)",
            },
        ]  # fmt: skip
    best = max(
        by_state,
        key=lambda r: (
            r["trends"] if r["label"].startswith("India only") is False else -1
        ),
        default=None,
    )
    change = (this_week - prev_week) / prev_week * 100 if prev_week else 0.0
    narrative = [
        f"{len(events)} trends were found in the window {min(e['window_start'] for e in events)} to {max(e['window_end'] for e in events)}: "
        + ", ".join(f"{r['trends']} in {r['label']}" for r in by_language)
        + f". {len(explained)} have a reason and {len(named)} are placed in a state.",
        f"The risers' page views were {this_week:,} in the latest week, {'up' if change >= 0 else 'down'} {abs(change):.0f}% on the week before."
        + (
            f" {best['label']} has the most trends with a named state ({best['trends']})."
            if best and not best["label"].startswith("India only")
            else ""
        ),
        f"{len(built)} topics went on to the channel pipeline; {len(skipped)} were left out, most often because their film relevance is low.",
    ]
    last_run = (runs() or [{}])[0]
    return {
        "ready": True,
        "collectedAt": max(e["detected_at"] for e in events),
        "window": [
            min(e["window_start"] for e in events),
            max(e["window_end"] for e in events),
        ],
        "cards": cards,
        "trend": {
            "labels": [w[5:] for w in last],
            "series": series,
            "compare": compare,
        },
        "byState": by_state,
        "byLanguage": by_language,
        "byGenre": by_genre,
        "top": top,
        "topTrends": top_trends,
        "topSearches": read(OUTPUT / "top_searches.csv"),
        "topThemes": read(OUTPUT / "trend_themes.csv"),
        "themeRun": _json(LIVE / "trend_themes_run.json"),
        "narrative": narrative,
        "sources": dict(Counter(s["source_type"] for s in sources)),
        "check": {
            "passed": check.get("passed"),
            "rejected": check.get("rejected", []),
            "warnings": check.get("warnings", [])[:10],
            "summary": check.get("summary", ""),
            "minStateConfidence": check.get("min_state_confidence"),
            "checkedAfterCollect": bool(check)
            and check.get("collected_at") == max(e["detected_at"] for e in events),
        },
        "files": [
            _file(OUTPUT / n)
            for n in (
                "top_trends.csv",
                "top_searches.csv",
                "topics.csv",
                "trends_weekly.csv",
                "events.csv",
                "topic_region.csv",
            )
        ],
        "lastRun": {
            k: last_run.get(k)
            for k in ("n", "mode", "state", "started", "finished", "total_ms")
        }
        if last_run
        else None,
    }
