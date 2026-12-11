"""How much Tamil Nadu searches for each trend: every real signal we can get, put into one score.

    uv run python -m scout.search_score --out data/out/live --geo IN-TN        # make trends runs it after the themes step

Google Trends alone gives 0 for many regional topics: it shows a topic on a 0-100 scale against the busiest term, and a
term under its privacy threshold shows as 0. We also ask in English only, while people search in Tamil script too. So
each topic gets several signals, each from a real source, and the score says which ones it used:

    google    Google Trends interest, last 7 days, in the region (Trendzeist MCP). A topic that shows 0 is asked again
              under its other names (Tamil script, aliases) and, if still 0, through Apify's Google Trends scraper
              next to the hottest topic, so the number stays on the same scale.
    trending  the "approximate searches" of Google's trending-now list that names the topic (the region's list first)
    youtube   views of the newest videos for the topic (Apify YouTube scraper): a trailer or a song is a strong signal
    wikipedia page views of the last week (Wikimedia, a real count)
    news      articles that cite the topic in this collection

Counts are put on a log scale (a topic with 6 million views is not 600 times a topic with 10 thousand), every signal is
scaled so the best topic is 100, and the score is the weighted mean of the signals the topic has. A topic with one
signal is not penalised for the others; `signals` says how many it had. Nothing is invented: a missing signal is empty.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from contract.model import make_model
from scout.apify_run import run_actor
from scout.interest import Item, collect, pick_items
from scout.logic import Patience, ToolError, trendzeist_call
from scout.mcp import McpClient, McpConfig, McpError
from scout.spend import ApifyGuard, SpendError

COLUMNS = [
    "topic_id", "name", "region", "google", "google_name", "trending_rank", "trending_traffic", "youtube_views",
    "youtube_query", "wikipedia_views", "news_mentions", "signals", "search_score", "basis",
]  # fmt: skip
REGION_SEARCH_NAME = {"IN-TN": "Tamil Nadu", "IN-TG": "Telangana", "IN-AP": "Andhra Pradesh", "IN-KA": "Karnataka", "IN-KL": "Kerala", "IN-MH": "Maharashtra", "IN-DL": "Delhi", "IN": "India"}  # fmt: skip
WEIGHTS = {
    "google": 0.35,
    "youtube": 0.20,
    "trending": 0.15,
    "wikipedia": 0.15,
    "news": 0.15,
}
YOUTUBE_TOPICS = 12
YOUTUBE_PER_QUERY = 5
YOUTUBE_DAYS = 60
APIFY_TRENDS_TOPICS = 4
RETRY_TOPICS = 10  # topics Google shows as 0 that are asked again under another name
KIND_WITH_TRAILER = ("film", "series")
# what a region's people watch besides the trends we found: general searches by subject, so themes such as police, rain or
# a temple festival can show up when no collected trend carries them
GENERIC_SUBJECTS = (
    "news today",
    "police",
    "crime",
    "rain flood",
    "temple festival",
    "election",
)

Call = Callable[[str, dict[str, Any]], str | None]


def _read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def parse_traffic(text: str) -> int:
    """'20K+' -> 20000, '2M+' -> 2000000, '500+' -> 500, anything else -> 0."""
    m = re.match(r"\s*([\d.,]+)\s*([KkMm]?)", text or "")
    if not m:
        return 0
    try:
        number = float(m.group(1).replace(",", ""))
    except ValueError:
        return 0
    return int(number * {"": 1, "k": 1_000, "m": 1_000_000}[m.group(2).lower()])


def names_of(topic: dict[str, str], english: str) -> list[str]:
    """Every name a person may search for: the English one first, then the native script, then the aliases."""
    try:
        aliases = [str(a) for a in json.loads(topic.get("aliases") or "[]")]
    except ValueError:
        aliases = []
    seen: list[str] = []
    for n in [
        english,
        topic.get("topic_name", ""),
        topic.get("canonical_name", ""),
        *aliases,
    ]:
        n = " ".join(n.replace(",", " ").split())
        if n and n.lower() not in [s.lower() for s in seen]:
            seen.append(n)
    return seen


def trending_hit(
    snapshots: list[dict[str, str]], names: list[str], region: str
) -> tuple[str, int]:
    """(rank text, searches) of the best place on the latest day's trending-now lists; the region's own list first."""
    if not snapshots:
        return "", 0
    day = max(s["snapshot_date"] for s in snapshots)
    wanted = [n.lower() for n in names if len(n) >= 4]
    hits = [
        s for s in snapshots
        if s["snapshot_date"] == day and any(n in f"{s['query']} {s['news_title']}".lower() for n in wanted)
    ]  # fmt: skip
    if not hits:
        return "", 0
    own = [s for s in hits if s["list_region"] == region] or hits
    best = min(own, key=lambda s: int(s["rank"] or 99))
    return f"{best['list_region']} #{best['rank']}", parse_traffic(
        best["approx_traffic"]
    )


def youtube_views(rows: list[dict[str, Any]], today: datetime) -> dict[str, int]:
    """query -> views of its videos published in the last YOUTUBE_DAYS days."""
    out: dict[str, int] = {}
    for r in rows:
        q = str(r.get("input") or "")
        when = str(r.get("date") or "")
        try:
            fresh = today - datetime.fromisoformat(when.replace("Z", "+00:00")).replace(
                tzinfo=None
            ) <= timedelta(days=YOUTUBE_DAYS)
        except ValueError:
            fresh = False
        out[q] = out.get(q, 0) + (int(r.get("viewCount") or 0) if fresh else 0)
    return out


def apify_week_interest(rows: list[dict[str, Any]]) -> float | None:
    """Interest of the first term of an Apify Google Trends row, in the shared index. The query compared it with the
    anchor (the hottest topic, whose peak is 100 in the shared index): the term's last-7-day mean divided by the
    anchor's peak, times 100."""
    for r in rows:
        points = r.get("interestOverTime_timelineData") or []
        a = [float((p.get("value") or [0, 0])[0] or 0) for p in points]
        b = [
            float((p.get("value") or [0, 0])[1] or 0)
            if len(p.get("value") or []) > 1
            else 0.0
            for p in points
        ]
        if a and b and max(b) > 0:
            week = a[-7:]
            return round(100 * (sum(week) / len(week)) / max(b), 1)
    return None


def score_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fill search_score, signals and basis. Counts are on a log scale; each signal is scaled so the best topic is 100."""
    raw = {
        "google": [float(r["google"] or 0) for r in rows],
        "youtube": [math.log10(1 + float(r["youtube_views"] or 0)) for r in rows],
        "trending": [math.log10(1 + float(r["trending_traffic"] or 0)) for r in rows],
        "wikipedia": [math.log10(1 + float(r["wikipedia_views"] or 0)) for r in rows],
        "news": [math.log10(1 + float(r["news_mentions"] or 0)) for r in rows],
    }
    top = {k: max(v, default=0.0) for k, v in raw.items()}
    for i, r in enumerate(rows):
        got = {
            "google": float(r["google"] or 0) > 0,
            "youtube": float(r["youtube_views"] or 0) > 0,
            "trending": float(r["trending_traffic"] or 0) > 0,
            "wikipedia": float(r["wikipedia_views"] or 0) > 0,
            "news": float(r["news_mentions"] or 0) > 0,
        }
        used = [k for k, ok in got.items() if ok and top[k] > 0]
        # a signal that was asked for and found nothing counts as 0; YouTube is asked for the best topics only, so a
        # topic it was not asked for is scored on the other four
        asked = [k for k in WEIGHTS if k != "youtube" or r["youtube_views"] != ""]
        weight = sum(WEIGHTS[k] for k in asked)
        r["signals"] = len(used)
        r["search_score"] = (
            round(sum(WEIGHTS[k] * 100 * raw[k][i] / top[k] for k in used) / weight, 1)
            if weight
            else 0.0
        )
        parts = []
        if got["google"]:
            parts.append(
                f"Google {float(r['google']):g}"
                + (f" ({r['google_name']})" if r["google_name"] else "")
            )
        if got["trending"]:
            parts.append(
                f"trending {r['trending_rank']} {int(float(r['trending_traffic'])):,}+"
            )
        if got["youtube"]:
            parts.append(f"YouTube {int(float(r['youtube_views'])):,} views")
        if got["wikipedia"]:
            parts.append(f"Wikipedia {int(float(r['wikipedia_views'])):,} views")
        if got["news"]:
            parts.append(f"{int(float(r['news_mentions']))} articles")
        r["basis"] = "; ".join(parts) or "no signal"
    rows.sort(key=lambda r: (-r["search_score"], -float(r["google"] or 0), r["name"]))
    return rows


def gather(
    live: Path,
    *,
    geo: str,
    top: int,
    tz_call: Call,
    apify_call: Callable[[str, str, dict[str, Any]], str] | None,
    guard: ApifyGuard | None,
    model: Any,
    log: Callable[[str], None] = print,
    today: datetime | None = None,
    videos: list[dict[str, Any]] | None = None,
    apify_trends: bool = False,
) -> list[dict[str, Any]]:
    today = today or datetime.now()
    items = pick_items(live, top, model, film_only=False)
    topics = {t["topic_id"]: t for t in _read(live / "trend_topics.csv")}
    events = _read(live / "trend_events.csv")
    snapshots = _read(live / "trend_snapshots.csv")
    interest = {r["topic_id"]: r for r in _read(live / "trend_interest.csv")}
    labels = (
        json.loads((live / "trend_labels.json").read_text(encoding="utf-8")).get(
            "labels", {}
        )
        if (live / "trend_labels.json").is_file()
        else {}
    )
    views: dict[str, float] = {}
    news: dict[str, set[str]] = {}
    for e in events:
        views[e["topic_id"]] = max(
            views.get(e["topic_id"], 0.0), float(e.get("recent_views") or 0)
        )
        news.setdefault(e["topic_id"], set()).update(
            json.loads(e.get("evidence_source_ids") or "[]")
        )
    rows: dict[str, dict[str, Any]] = {}
    for it in items:
        topic = topics.get(it.topic_id, {})
        names = names_of(topic, it.query)
        rank, traffic = trending_hit(snapshots, names, geo)
        g = interest.get(it.topic_id)
        rows[it.topic_id] = {
            "topic_id": it.topic_id, "name": it.query, "region": geo, "_names": names, "_score": it.score,
            "google": float(g["interest_week"] or 0) if g else 0.0, "google_name": "English name" if g and float(g["interest_week"] or 0) else "",
            "trending_rank": rank, "trending_traffic": traffic or "", "youtube_views": "", "youtube_query": "",
            "wikipedia_views": round(views.get(it.topic_id, 0)) or "", "news_mentions": len(news.get(it.topic_id, ())) or "",
        }  # fmt: skip
    hottest = max(rows.values(), key=lambda r: r["google"], default=None)

    # YouTube views of the newest videos for the best topics. The Apify run takes minutes of waiting, so it starts first
    # and runs beside the Google look-ups below; its result is joined before the scoring.
    def youtube_step() -> None:
        if apify_call and guard:
            ranked = sorted(rows.values(), key=lambda r: -r["_score"])[:YOUTUBE_TOPICS]
            queries = {}
            for r in ranked:
                kind = (labels.get(r["topic_id"]) or {}).get("kind", "")
                queries[
                    f"{r['name']} trailer" if kind in KIND_WITH_TRAILER else r["name"]
                ] = r
            generic = [
                f"{REGION_SEARCH_NAME.get(geo, 'India')} {kw}"
                for kw in GENERIC_SUBJECTS
            ]
            asked = [*queries, *generic]
            try:
                guard.before_call()
                got = run_actor(
                    lambda s, t, a: apify_call(s, t, a),
                    "streamers--youtube-scraper",
                    {
                        "searchQueries": asked,
                        "maxResults": YOUTUBE_PER_QUERY,
                        "maxResultsShorts": 0,
                        "maxResultStreams": 0,
                    },
                    limit=len(asked) * YOUTUBE_PER_QUERY,
                    dataset={"fields": "id,title,viewCount,date,input"},
                )
                guard.after_call()
                seen = youtube_views(got, today)
                if (
                    videos is not None
                ):  # the fresh videos themselves: the Trends themes read them as records
                    for v in got:
                        q = str(v.get("input") or "")
                        when = str(v.get("date") or "")
                        try:
                            fresh = today - datetime.fromisoformat(
                                when.replace("Z", "+00:00")
                            ).replace(tzinfo=None) <= timedelta(days=YOUTUBE_DAYS)
                        except ValueError:
                            fresh = False
                        if q in asked and fresh and v.get("id"):
                            videos.append(
                                {"region": geo, "topic_id": queries[q]["topic_id"] if q in queries else "", "video_id": v["id"],
                                 "title": v.get("title", ""), "views": int(v.get("viewCount") or 0), "date": when, "query": q}
                            )  # fmt: skip
                for (
                    q,
                    r,
                ) in queries.items():  # asked and nothing fresh is 0, not "not asked"
                    r["youtube_views"], r["youtube_query"] = seen.get(q, 0), q
            except (SpendError, McpError) as exc:
                log(f"  search: Apify YouTube stopped: {str(exc)[:110]}")

    pool = ThreadPoolExecutor(max_workers=1)
    youtube = pool.submit(youtube_step) if apify_call and guard else None

    # 1. a topic Google shows as 0 is asked again under its other names, on the same scale (the hottest topic is the anchor)
    zero = sorted(
        (r for r in rows.values() if r["google"] <= 0), key=lambda r: -r["_score"]
    )[:RETRY_TOPICS]
    if zero and hottest and hottest["google"] > 0:
        alt = [
            Item(f"{r['topic_id']}|{k}", n, 0.0)
            for r in zero
            for k, n in enumerate(r["_names"][1:2], start=1)
        ]
        if alt:
            anchor = Item(hottest["topic_id"], hottest["name"], 1e9)
            for row in collect(tz_call, [anchor, *alt], "today 3-m", geo, log):
                tid, _, k = str(row["topic_id"]).partition("|")
                if not k or tid not in rows or float(row["interest_week"]) <= 0:
                    continue
                if float(row["interest_week"]) > rows[tid]["google"]:
                    rows[tid]["google"] = float(row["interest_week"])
                    rows[tid]["google_name"] = (
                        "Tamil name or alias"  # the name itself may be in script: the files are English only
                    )
            log(
                f"  search: {len(zero)} topics showed 0 on Google; asked again under their other names"
            )

    # 2. still 0: Apify's Google Trends scraper, compared with the hottest topic in one query
    if apify_trends and apify_call and guard and hottest and hottest["google"] > 0:
        still = [r for r in rows.values() if r["google"] <= 0][:APIFY_TRENDS_TOPICS]
        for r in still:
            try:
                guard.before_call()
                q = f"{r['name']},{hottest['name']}".replace(" ", "%20")
                url = f"https://trends.google.com/trends/explore?date=today%203-m&geo={geo}&q={q}&hl=en"
                got = run_actor(
                    lambda s, t, a: apify_call(s, t, a),
                    "apify--google-trends-scraper",
                    {"startUrls": [{"url": url}]},
                    limit=2,
                    dataset={"fields": "searchTerm,interestOverTime_timelineData"},
                )
                guard.after_call()
                value = apify_week_interest(got)
                if value:
                    r["google"], r["google_name"] = value, "Apify Google Trends"
            except (SpendError, McpError) as exc:
                log(f"  search: Apify Google Trends stopped: {str(exc)[:110]}")
                break

    if youtube is not None:
        youtube.result()
    pool.shutdown()
    out = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows.values()]
    return score_rows(out)


def write(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write the rows; the rows of other regions an earlier run wrote stay."""
    regions = {r["region"] for r in rows}
    rows = [*[r for r in _read(path) if r["region"] not in regions], *rows]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


VIDEO_COLUMNS = ["region", "topic_id", "video_id", "title", "views", "date", "query"]


def write_videos(path: Path, rows: list[dict[str, Any]], region: str) -> None:
    """The fresh videos of a region; other regions' stay."""
    kept = [r for r in _read(path) if r["region"] != region]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=VIDEO_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows([*kept, *rows])


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--out", type=Path, default=Path("data/out/live"))
    ap.add_argument("--cache", type=Path, default=Path("runs/scout/raw"))
    ap.add_argument(
        "--geo", default="IN-TN", help="the region whose searches are counted"
    )
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument(
        "--apify-calls", type=int, default=6, help="paid Apify runs allowed (0 = none)"
    )
    ap.add_argument("--max-wait", type=float, default=180.0)
    ap.add_argument(
        "--apify-trends",
        action="store_true",
        help="also ask Apify's Google Trends scraper about topics still at 0 (slow, paid)",
    )
    ap.add_argument("--no-model", action="store_true")
    args = ap.parse_args()
    videos: list[dict[str, Any]] = []
    mcp = McpClient(McpConfig.load(), args.cache)
    patience = Patience(budget_s=args.max_wait)
    token = os.environ.get("APIFY_TOKEN", "")
    guard: ApifyGuard | None = None
    if args.apify_calls > 0 and token:
        guard = ApifyGuard(token, max_usd=0.5, max_calls=args.apify_calls)
        try:
            guard.start()
        except SpendError as exc:
            print(f"  search: Apify is not used: {exc}")
            guard = None

    def tz(tool: str, a: dict[str, Any]) -> str | None:
        return trendzeist_call(lambda t, x: _tz(mcp, t, x), patience, tool, a, print)

    try:
        rows = gather(
            args.out,
            geo=args.geo,
            top=args.top,
            tz_call=tz,
            apify_call=(lambda s, t, a: mcp.call(s, t, a)) if guard else None,
            guard=guard,
            model=None if args.no_model else make_model(),
            videos=videos,
            apify_trends=args.apify_trends,
        )
    finally:
        mcp.close()
    write(args.out / "trend_search.csv", rows)
    write_videos(args.out / "trend_videos.csv", videos, args.geo)
    spent = f", Apify ${guard.spent_usd:.3f} in {guard.calls} runs" if guard else ""
    print(
        f"  search: {len(rows)} topics scored for {args.geo}{spent} -> {args.out / 'trend_search.csv'}"
    )


def _tz(mcp: McpClient, tool: str, a: dict[str, Any]) -> str:
    try:
        return mcp.call("trendzeist", tool, a)
    except McpError as exc:
        raise ToolError(str(exc)) from exc


if __name__ == "__main__":
    main()
