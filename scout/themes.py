"""What a region is searching and watching, as themes: police, tiger, escape, temple festival ...

    uv run python -m scout.themes --out data/out/live --regions IN-TN        # make trends runs it after the search step

For each region the step builds records, classifies them, and ranks the themes by views and searches.

1. Records: every real item we hold about the region, each with its own numbers.
       youtube        a video the region's topics bring up: title, views, date
       news           an article that cites a trend of the region's language
       search         a Google Trends reading for a trend (interest in the region)
       trending list  a line of Google's trending-now list for the region (approximate searches)
2. A classifier gives each record one or two theme keywords (short, English, free: "police", "tiger", "escape"), the
   film or series it is about, and any person its text names. The same word is used for the same idea.
3. The checker is an agent. It reads each record with its themes and drops a theme the text does not support and
   a name that is not in it. Names are also looked up in the text directly. A person is optional: an empty name is fine.
4. Records of a theme add up to its numbers: views (YouTube), search (Google interest), trending (approximate searches
   of the list), articles. The theme score is their weighted mean, 0-100, best theme 100 on each part.
5. A model describes each top theme in a line, and expands it to the story words and archive genres the Archive
   pipeline looks for in the old titles.
6. When fewer than `fill_to` themes are real, invented ones (marked `dummy`, never matched to archive titles)
   fill up to that number, so a demo has ten rows.

Outputs, in the folder given: trends.csv (one row per record), trend_themes.csv (one row per theme and region) and
trend_themes_run.json (how it went). The files are English only.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from contract.agent import Agent, Tool
from contract.model import Model, ModelError, make_model
from scout.english import is_latin
from scout.search_score import parse_traffic

REGIONS = {
    "Tamil Nadu": "IN-TN", "Telangana": "IN-TG", "Andhra Pradesh": "IN-AP", "Karnataka": "IN-KA", "Kerala": "IN-KL",
    "Maharashtra": "IN-MH", "Delhi": "IN-DL", "All India": "IN",
}  # fmt: skip
REGION_NAME = {v: k for k, v in REGIONS.items()}
REGION_LANG = {
    "IN-TN": "ta",
    "IN-TG": "te",
    "IN-AP": "te",
}  # the language of the region's trends, where we collect it
ARCHIVE_GENRES = ("action", "animation", "comedy", "crime", "documentary", "drama", "family", "horror", "music", "sci-fi", "war", "western")  # fmt: skip
BATCH = 15
CACHE_VERSION = 2
WORKERS = 8  # model calls made at the same time
CHECK_STEPS = 10
FILL_TO = 10
WEIGHTS = {"views": 0.35, "search": 0.30, "trending": 0.15, "articles": 0.20}

RECORD_COLUMNS = [
    "record", "region", "source", "theme", "title", "movie", "names", "views", "interest", "searches", "date", "check", "origin",
]  # fmt: skip
THEME_COLUMNS = [
    "rank", "region", "region_rank", "theme", "description", "views", "search", "trending", "articles", "records", "score",
    "names", "actors", "in_the_news", "archive_genres", "story_words", "evidence", "checked", "origin",
]  # fmt: skip


class Record(BaseModel):
    record: str
    region: str
    source: str  # youtube | news | search | trending list
    title: str
    text: str
    views: int = 0
    interest: float = 0.0
    searches: int = 0
    date: str = ""
    topic_id: str = ""
    themes: list[str] = Field(default_factory=list)
    raw_themes: list[str] = Field(
        default_factory=list
    )  # as the model gave them, before the avoid list
    avoided: str = ""  # the avoid-list phrase that removed this record
    context: str = ""  # the trend the record belongs to and why it trends: a video title alone says little
    title_en: str = ""
    movie: str = ""
    names: list[str] = Field(default_factory=list)
    check: str = "unchecked"


class _Tag(BaseModel):
    record: str
    themes: list[str] = Field(default_factory=list)
    title_en: str = ""
    movie: str = ""
    names: list[str] = Field(default_factory=list)


class _Tags(BaseModel):
    tags: list[_Tag]


class _Verdict(BaseModel):
    record: str
    themes_ok: list[str] = Field(default_factory=list)
    names_ok: bool = True
    note: str = ""


class _Verdicts(BaseModel):
    verdicts: list[_Verdict]


class _Described(BaseModel):
    theme: str
    description: str = ""
    words: list[str] = Field(default_factory=list)
    genres: list[str] = Field(default_factory=list)


class _Descriptions(BaseModel):
    themes: list[_Described]


def _read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _json_list(text: str) -> list[str]:
    try:
        value = json.loads(text)
    except ValueError:
        return []
    return [str(x) for x in value] if isinstance(value, list) else []


AVOID_FILE = Path(__file__).resolve().parents[1] / "config" / "theme_avoid.json"
# used when the file is missing: words about the medium or the marketing, not about what a story or a search is about
DEFAULT_AVOID_THEMES = ("news", "trend", "trends", "trending", "teaser", "trailer", "video", "search", "searches", "film", "movie", "cinema", "release", "review", "song", "update", "latest", "tamil", "telugu", "india", "actor", "actress", "director", "producer", "cast", "star", "hero", "heroine", "ott", "life", "interview", "images", "podcast")  # fmt: skip


class Avoid(BaseModel):
    """What the user keeps out of the themes (config/theme_avoid.json): words dropped from a record's theme keywords, and
    phrases that remove a whole record when its title or text has them."""

    themes: list[str] = Field(default_factory=lambda: list(DEFAULT_AVOID_THEMES))
    records: list[str] = Field(default_factory=list)


def load_avoid(path: Path | None = None) -> Avoid:
    path = path or AVOID_FILE
    if not path.is_file():
        return Avoid()
    data = json.loads(path.read_text(encoding="utf-8"))

    def words(xs: list[Any]) -> list[str]:
        return [str(x).strip().lower() for x in xs if str(x).strip()]

    return Avoid(
        themes=words(data.get("avoid_themes", [])),
        records=words(data.get("avoid_records", [])),
    )


def has_phrase(text: str, phrase: str) -> bool:
    """Is the phrase in the text as whole words (so "rain" is not in "train"), whatever the case?"""
    return (
        bool(phrase)
        and re.search(
            rf"(?<![a-z0-9]){re.escape(phrase.lower())}(?![a-z0-9])", text.lower()
        )
        is not None
    )


def merge_names(names: list[str]) -> list[str]:
    """One form for each person: a short name ("Manikandan", "K. Manikandan") joins the fullest form of the same name
    ("K Manikandan Rao"). Returns the forms by how often the person is named, the fullest spelling first."""

    def words(n: str) -> frozenset[str]:
        return frozenset(re.findall(r"[a-z0-9]+", n.lower()))

    counts = Counter(names)
    forms = sorted(counts, key=lambda n: (-len(words(n)), -len(n)))
    kept: list[str] = []
    total: Counter[str] = Counter()
    for n in forms:
        host = next((k for k in kept if words(n) <= words(k)), None)
        if host is None:
            kept.append(n)
            host = n
        total[host] += counts[n]
    return [n for n, _ in total.most_common()]


def norm_theme(word: str) -> str:
    """A theme keyword: lower case, letters, digits and single spaces, at most three words."""
    return " ".join(re.findall(r"[a-z0-9]+", word.lower())[:3])


def clean_theme(word: str, avoid: Sequence[str] = ()) -> str:
    """The keyword, or "" when it holds a word on the avoid list (whole word)."""
    text = norm_theme(word)
    return "" if any(has_phrase(text, a) for a in avoid) else text


def record_id(text: str) -> str:
    """The record id in what a model sent back: it may copy the whole line ('[N-S12] (news) ...') instead of the id."""
    m = re.match(r"\s*\[?([A-Z]-[A-Za-z0-9_-]+)", text)
    return m.group(1) if m else text.strip()


def name_in(name: str, text: str) -> bool | None:
    """Is the name in the text? None when the text is in a script a Latin name cannot be looked up in."""
    if not name:
        return True
    if not is_latin(text):
        return None
    parts = [p for p in re.findall(r"[a-z0-9]+", name.lower()) if len(p) > 1]
    words = set(re.findall(r"[a-z0-9]+", text.lower()))
    return bool(parts) and all(p in words for p in parts)


# ------------------------------------------------------------------------------------------------ 1. records


def records_of(live: Path, region: str) -> list[Record]:
    """Every real item the collection holds about the region."""
    lang = REGION_LANG.get(region, "")
    topics = {t["topic_id"]: t for t in _read(live / "trend_topics.csv")}
    sources = {s["source_id"]: s for s in _read(live / "trend_sources.csv")}
    events = _read(live / "trend_events.csv")
    interest = {
        r["topic_id"]: r
        for r in _read(live / "trend_interest.csv")
        if r.get("geo") == region
    }
    out: list[Record] = []
    mine: set[str] = set()
    for e in events:
        placed = e["region_code"].split("|")
        if lang and e["language_code"] != lang:
            continue
        if region != "IN" and not (region in placed or placed == ["IN"]):
            continue
        tid = e["topic_id"]
        mine.add(tid)
        name = topics.get(tid, {}).get("canonical_name", "")
        g = interest.get(tid)
        if (
            g
            and float(g["interest_week"] or 0) > 0
            and not any(r.topic_id == tid and r.source == "search" for r in out)
        ):
            out.append(
                Record(
                    record=f"S-{tid}", region=region, source="search", title=f"Google searches: {name}",
                    text=f"{name}: interest {g['interest_week']} on Google Trends in {REGION_NAME.get(region, region)}. {e.get('trend_reason', '')}",
                    interest=float(g["interest_week"]), date=g["fetched_at"][:10], topic_id=tid,
                )
            )  # fmt: skip
        for sid in _json_list(e.get("evidence_source_ids", "[]")):
            s = sources.get(sid)
            if not s or any(r.record == f"N-{sid}" for r in out):
                continue
            try:
                summary = str(json.loads(s.get("raw_data") or "{}").get("summary", ""))
            except ValueError:
                summary = ""
            out.append(
                Record(
                    record=f"N-{sid}", region=region, source="news", title=s["article_title"],
                    text=f"{s['article_title']}. {summary}".strip(), date=s["published_at"][:16], topic_id=tid,
                )
            )  # fmt: skip
    for v in _read(live / "trend_videos.csv"):
        if v.get("region") == region:
            out.append(
                Record(
                    record=f"Y-{v['video_id']}", region=region, source="youtube", title=v["title"], text=v["title"],
                    views=int(float(v["views"] or 0)), date=v["date"][:10], topic_id=v["topic_id"],
                    context="" if v["topic_id"] else f"found by the search: {v.get('query', '')}",
                )
            )  # fmt: skip
    day = max(
        (s["snapshot_date"] for s in _read(live / "trend_snapshots.csv")), default=""
    )
    for s in _read(live / "trend_snapshots.csv"):
        if s["list_region"] == region and s["snapshot_date"] == day:
            out.append(
                Record(
                    record=f"T-{s['snapshot_id']}", region=region, source="trending list", title=s["query"],
                    text=f"{s['query']}: {s['news_title']}", searches=parse_traffic(s["approx_traffic"]), date=day,
                )
            )  # fmt: skip
    return out


# ------------------------------------------------------------------------------------------------ 2-3. classify, check


def _brief(r: Record, limit: int = 260) -> str:
    topic = f" | topic: {r.context[:170]}" if r.context else ""
    return f"id={r.record} | {r.source} | {r.text[:limit]}{topic}"


def _classify_chunk(chunk: list[Record], model: Model) -> tuple[list[_Tag], str]:
    try:
        reply = model.complete(
            [
                {
                    "role": "system",
                    "content": "You read what people in an Indian state search for and watch. For every record give: themes: one or two short "
                    "English keywords for the subject of the story or the search, such as police, tiger, escape, temple festival, election, cricket, "
                    "birthday, award, rain, wedding (lower case, at most three words; use the same word for the same idea; never a word about the "
                    "medium such as news, trailer, teaser, trending or film); title_en: the title in English letters; movie: the film or series "
                    "it is about, else empty; names: people the text names, in English letters, else empty. Use only what the text says. A record "
                    "about no clear theme gets none. A record may end with 'topic:', the trend it belongs to: its themes are about the subject of that "
                    "trend and the record together, so a trailer of a police film is about police. record is the id after id= (for example N-S12), nothing more.",
                },
                {"role": "user", "content": "\n".join(_brief(r) for r in chunk)},
            ],
            schema=_Tags,
            max_tokens=3500,
            purpose=f"themes of {len(chunk)} records",
        )
    except ModelError as exc:
        return [], str(exc)[:200]
    return reply.parsed.tags, ""


def _key(r: Record) -> str:
    return hashlib.sha1(
        f"{CACHE_VERSION}|{r.text[:260]}|{r.context[:170]}".encode()
    ).hexdigest()[:20]


def classify(
    records: list[Record],
    model: Model,
    log: Callable[[str], None] = print,
    cache: dict[str, Any] | None = None,
) -> str:
    """Give each record its themes, English title, film and people. A record seen before (same text and trend) takes its
    answer from the cache, so a re-run asks the model only about new records. Returns why it stopped, or ""."""
    cache = cache if cache is not None else {}
    by_id = {r.record: r for r in records}
    todo = []
    for x in records:
        hit = cache.get(_key(x))
        if hit is None:
            todo.append(x)
        else:
            x.raw_themes, x.title_en, x.movie, x.names = (
                hit["themes"],
                hit["title_en"],
                hit["movie"],
                hit["names"],
            )
    chunks = [todo[i : i + BATCH] for i in range(0, len(todo), BATCH)]
    problem = ""
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for tags, why in pool.map(lambda c: _classify_chunk(c, model), chunks):
            problem = problem or why
            for t in tags:
                r = by_id.get(record_id(t.record))
                if r is None:
                    continue
                r.raw_themes = [
                    c for c in dict.fromkeys(norm_theme(x) for x in t.themes) if c
                ][:3]
                r.title_en = t.title_en if is_latin(t.title_en) else ""
                r.movie = t.movie if is_latin(t.movie) else ""
                r.names = [n for n in t.names if n and is_latin(n)][:4]
                cache[_key(r)] = {
                    "themes": r.raw_themes,
                    "title_en": r.title_en,
                    "movie": r.movie,
                    "names": r.names,
                }
    log(
        f"  themes: {sum(1 for r in records if r.raw_themes)} of {len(records)} records got a theme"
        f" ({len(records) - len(todo)} from the cache)"
    )
    return problem


def apply_avoid(records: list[Record], avoid: Avoid) -> dict[str, dict[str, int]]:
    """Apply the user's avoid list. A phrase of `avoid_records` in a record's title or text removes the whole record from
    the themes; a word of `avoid_themes` is dropped from its theme keywords. Returns how many records each entry removed or
    changed. The record stays in trends.csv, marked avoided."""
    out: dict[str, dict[str, int]] = {"records": {}, "themes": {}}
    for r in records:
        hit = next(
            (p for p in avoid.records if has_phrase(f"{r.title} {r.text}", p)), ""
        )
        if hit:
            r.avoided, r.themes, r.check = hit, [], f"avoided: {hit}"
            out["records"][hit] = out["records"].get(hit, 0) + 1
            continue
        kept = []
        for t in r.raw_themes:
            word = next((a for a in avoid.themes if has_phrase(t, a)), "")
            if word:
                out["themes"][word] = out["themes"].get(word, 0) + 1
            else:
                kept.append(t)
        r.themes = kept[:2]
    return out


def inherit(records: list[Record]) -> int:
    """A trailer or a bare title says no theme by itself. It takes the two themes most records of its own trend carry:
    a trailer of the film the news calls a censorship row is about censorship. Returns how many records inherited."""
    common: dict[str, Counter[str]] = {}
    for r in records:
        if r.topic_id and r.themes and not r.avoided:
            common.setdefault(r.topic_id, Counter()).update(r.themes)
    n = 0
    for r in records:
        if r.topic_id and not r.themes and not r.avoided and r.topic_id in common:
            r.themes = [t for t, _ in common[r.topic_id].most_common(2)]
            r.check = "inherited"
            n += 1
    return n


def check(
    records: list[Record], model: Model, log: Callable[[str], None] = print
) -> str:
    """The checker agent: drops a theme the record's text does not support and a name that is not in it."""
    by_id = {r.record: r for r in records}

    class _Id(BaseModel):
        record: str

    def read_record(a: Any) -> str:
        r = by_id.get(record_id(a.record))
        return r.text if r else "unknown record"

    agent = Agent(
        model,
        system="You are the checker. A first model gave each record theme keywords and names. Find what is wrong: a theme the text does not "
        "support, a name that is not in the text. Be strict; when unsure drop it. The text is in the task; call read_record only when it is cut. "
        "record is the id after id= (for example N-S12), nothing more. Give one verdict per record: themes_ok (the themes you keep), names_ok (false when a name is not in the text) and a short note.",
        tools=[Tool("read_record", "the full text of a record", _Id, read_record)],
        answer_model=_Verdicts,
        max_steps=CHECK_STEPS,
    )
    todo = [r for r in records if r.themes or r.names]
    chunks = [todo[i : i + BATCH] for i in range(0, len(todo), BATCH)]

    def one(chunk: list[Record]) -> str:
        task = "Check these records. Answer in your first step.\n\n" + "\n".join(
            f"{_brief(r, 200)}\n   THEMES: {r.themes}  NAMES: {r.names}" for r in chunk
        )
        run = agent.run(task)
        if run.answer is None:
            return f"the checker stopped ({run.stop_reason})"
        said = {record_id(v.record): v for v in run.answer.verdicts}
        for r in chunk:
            v = said.get(r.record)
            if v is None:
                continue
            ok = {norm_theme(x) for x in v.themes_ok}
            kept = [t for t in r.themes if norm_theme(t) in ok]
            looked = [name_in(n, r.text) for n in r.names]
            names = [
                n
                for n, found in zip(r.names, looked, strict=True)
                if found is not False and (found or v.names_ok)
            ]
            r.check = (
                "verified" if kept == r.themes and names == r.names else "corrected"
            )
            r.themes, r.names = kept, names
        return ""

    problem = ""
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for why in pool.map(one, chunks):
            if why:
                log(f"  themes: {why}")
                problem = problem or why
    return problem


# ------------------------------------------------------------------------------------------------ 4. themes


def _log(x: float) -> float:
    return math.log10(1 + max(x, 0.0))


def aggregate(records: list[Record], region: str) -> list[dict[str, Any]]:
    """One row per theme: its numbers and score. The score is the weighted mean of four parts, each scaled so the
    best theme is 100 (views, trending and articles on a log scale, search on its own)."""
    by: dict[str, list[Record]] = {}
    for rec in records:
        for t in rec.themes:
            by.setdefault(t, []).append(rec)
    rows: list[dict[str, Any]] = []
    for theme, rs in by.items():
        movies = Counter(r.movie for r in rs if r.movie)
        names = merge_names([n for r in rs for n in r.names])
        best = max(rs, key=lambda r: (r.views, r.searches, r.interest, len(r.text)))
        rows.append(
            {
                "region": region, "theme": theme, "views": sum(r.views for r in rs),
                "search": max((r.interest for r in rs), default=0.0), "trending": sum(r.searches for r in rs),
                "articles": sum(1 for r in rs if r.source == "news"), "records": len(rs),
                "names": names[:3], "in_the_news": [m for m, _ in movies.most_common(2)],
                "evidence": (best.title_en or best.title)[:200],
                "checked": "corrected" if any(r.check == "corrected" for r in rs) else "verified",
                "_ids": [r.record for r in rs],
            }
        )  # fmt: skip
    parts = {
        "views": [_log(r["views"]) for r in rows],
        "search": [float(r["search"]) for r in rows],
        "trending": [_log(r["trending"]) for r in rows],
        "articles": [_log(r["articles"]) for r in rows],
    }
    top = {k: max(v, default=0.0) for k, v in parts.items()}
    for i, r in enumerate(rows):
        r["score"] = round(
            sum(WEIGHTS[k] * 100 * parts[k][i] / top[k] for k in WEIGHTS if top[k] > 0),
            1,
        )
    rows.sort(key=lambda r: (-r["score"], -r["views"], r["theme"]))
    return rows


def archive_words(live: Path, top: int = 300) -> list[str]:
    """The words the old archive's synopses use most, so a theme's story words can be chosen from words that exist there."""
    from contract.layout import find

    stop = {"the", "and", "with", "from", "that", "this", "their", "where", "when", "must", "soon", "leave", "everything", "through", "across", "over", "into", "before", "toward", "towards", "story", "tale", "follows", "unexpected", "single", "long", "final", "season", "week", "days", "three", "amid", "decides", "changes", "ending", "brings", "begins", "arrives", "resurface", "leading", "told", "face", "test", "small", "together", "strangers"}  # fmt: skip
    path = find(live.parent, "titles_regional.csv")
    count: Counter[str] = Counter()
    for r in _read(path):
        count.update(
            {
                w
                for w in re.findall(r"[a-z]+", r.get("synopsis", "").lower())
                if len(w) >= 4 and w not in stop
            }
        )
    return [w for w, _ in count.most_common(top)]


def describe(
    rows: list[dict[str, Any]],
    records: list[Record],
    model: Model | None,
    vocab: list[str] | None = None,
) -> str:
    """A one-line description, the story words and the archive genres of each top theme."""
    if model is None:
        return ""
    by_id = {r.record: r for r in records}
    for start in range(0, len(rows), 5):
        chunk = rows[start : start + 5]
        lines = "\n".join(
            f"- {r['theme']}: "
            + " | ".join(
                (by_id[i].title_en or by_id[i].title)[:90] for i in r["_ids"][:5]
            )
            for r in chunk
        )
        try:
            got = model.complete(
                [
                    {
                        "role": "system",
                        "content": "Each line is a theme people in an Indian state search for, with sample titles. For each theme give: description: "
                        "one plain English sentence on what the theme is about (not about the samples); words: 6 to 10 single words that old film "
                        "and series synopses on this theme would use, chosen ONLY from this list of the words the old synopses really contain: "
                        + ", ".join(vocab or [])
                        + "; genres: one to three of "
                        + ", ".join(ARCHIVE_GENRES)
                        + ". theme must be copied exactly.",
                    },
                    {"role": "user", "content": lines},
                ],
                schema=_Descriptions,
                max_tokens=2500,
                purpose=f"describe {len(chunk)} themes",
            ).parsed
        except ModelError as exc:
            return str(exc)[:200]
        for d in got.themes:
            row = next((r for r in chunk if r["theme"] == d.theme), None)
            if row:
                row["description"] = d.description if is_latin(d.description) else ""
                row["story_words"] = [w.lower() for w in d.words if w and is_latin(w)][
                    :10
                ]
                row["archive_genres"] = [g for g in d.genres if g in ARCHIVE_GENRES][:3]
    return ""


# the invented themes that fill a demo up to ten rows: never matched to archive titles, always marked dummy
DUMMY = [
    ("jail break", "A prisoner's escape and the chase after it", 380_000, 4.0, ["escape", "prison", "chase"], ["crime", "action"]),
    ("village festival", "A village fair, its rituals and its rivalries", 310_000, 3.2, ["festival", "village", "temple"], ["drama", "family"]),
    ("monsoon floods", "Heavy rain, rising water and people's rescue", 270_000, 2.6, ["rain", "flood", "rescue"], ["drama"]),
    ("school reunion", "Old classmates meeting again after years", 230_000, 2.1, ["reunion", "classmates", "school"], ["family", "comedy"]),
    ("temple robbery", "A theft from a temple and the hunt for the thieves", 190_000, 1.7, ["theft", "temple", "thieves"], ["crime"]),
    ("cricket final", "A deciding cricket match and its heroes", 160_000, 1.4, ["cricket", "match", "team"], ["drama", "action"]),
    ("wedding season", "Marriage preparations, families and surprises", 130_000, 1.1, ["wedding", "marriage", "family"], ["family", "comedy"]),
    ("forest hunt", "A hunt in the forest for a dangerous animal", 100_000, 0.9, ["forest", "tiger", "hunt"], ["action", "drama"]),
    ("election campaign", "A local election and its rival candidates", 80_000, 0.7, ["election", "campaign", "candidate"], ["drama"]),
    ("lost child", "A child goes missing and a town searches", 60_000, 0.5, ["missing", "child", "search"], ["family", "crime"]),
]  # fmt: skip


def fill(rows: list[dict[str, Any]], region: str, to: int) -> int:
    """Add invented themes until there are `to`. They score below every real theme and are marked dummy."""
    have = {r["theme"] for r in rows}
    floor = min((r["score"] for r in rows), default=50.0)
    added = 0
    for i, (theme, desc, views, search, words, genres) in enumerate(DUMMY):
        if len(rows) >= to:
            break
        if theme in have:
            continue
        rows.append(
            {
                "region": region, "theme": theme, "description": desc, "views": views, "search": search, "trending": 0, "articles": 0,
                "records": 0, "score": round(max(floor - 3 - i * 2, 1.0), 1), "names": [], "in_the_news": [], "evidence": "",
                "checked": "dummy", "story_words": words, "archive_genres": genres, "origin": "dummy", "_ids": [],
            }
        )  # fmt: skip
        added += 1
    return added


# ------------------------------------------------------------------------------------------------ run + write


def run(
    live: Path,
    regions: list[str],
    model: Model | None,
    top: int = 10,
    fill_to: int = FILL_TO,
    log: Callable[[str], None] = print,
    avoid: Avoid | None = None,
) -> dict[str, Any]:
    avoid = avoid if avoid is not None else load_avoid()
    avoided: dict[str, dict[str, int]] = {"records": {}, "themes": {}}
    all_records: list[Record] = []
    themes: list[dict[str, Any]] = []
    problem = ""
    cache_path = live / "theme_cache.json"
    cache: dict[str, Any] = (
        json.loads(cache_path.read_text(encoding="utf-8"))
        if cache_path.is_file()
        else {}
    )
    vocab = archive_words(live)
    for region in regions:
        records = records_of(live, region)
        if model and records:
            problem = classify(records, model, log, cache) or problem
            for kind, found in apply_avoid(records, avoid).items():
                for word, n in found.items():
                    avoided[kind][word] = avoided[kind].get(word, 0) + n
            if not problem:
                # only the records of the themes that can reach the top are worth checking
                keep = {
                    i for r in aggregate(records, region)[: top + 5] for i in r["_ids"]
                }
                problem = (
                    check([r for r in records if r.record in keep], model, log)
                    or problem
                )
                # a trailer or a bare title takes the checked themes of its own trend
                log(
                    f"  themes: {inherit(records)} records took the themes of their trend"
                )
        rows = aggregate(records, region)[:top]
        problem = describe(rows, records, model, vocab) or problem
        for r in rows:
            r.setdefault("origin", "real")
            r["description"] = r.get("description", "")
            r["story_words"] = r.get("story_words", [])
            r["archive_genres"] = r.get("archive_genres", [])
        added = fill(rows, region, fill_to) if fill_to else 0
        rows.sort(key=lambda r: (-r["score"], r["theme"]))
        for i, r in enumerate(rows, start=1):
            r["region_rank"] = i
        themes += rows
        all_records += records
        log(
            f"  themes: {REGION_NAME.get(region, region)}: {len(records)} records, {len(rows) - added} real themes"
            + (f", {added} dummy" if added else "")
        )
    for i, r in enumerate(themes, start=1):
        r["rank"] = i
    cache_path.write_text(
        json.dumps(cache, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    write_files(live, all_records, themes)
    states = [r.check for r in all_records if r.themes]
    summary = {
        "regions": regions, "records": len(all_records), "records_with_theme": len(states), "verified": states.count("verified"),
        "corrected": states.count("corrected"), "themes": len(themes), "dummy": sum(1 for t in themes if t["origin"] == "dummy"),
        "avoided": avoided, "avoid_file": str(AVOID_FILE.name),
        "model": model.label if model else "", "problem": problem, "at": datetime.now().isoformat(timespec="seconds"),
    }  # fmt: skip
    (live / "trend_themes_run.json").write_text(
        json.dumps(summary, indent=1) + "\n", encoding="utf-8"
    )
    return summary


def write_files(
    live: Path, records: list[Record], themes: list[dict[str, Any]]
) -> None:
    with (live / "trends.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RECORD_COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in records:
            if r.themes or r.avoided:
                w.writerow(
                    {
                        "record": r.record, "region": r.region, "source": r.source, "theme": "; ".join(r.themes),
                        "title": (r.title_en or (r.title if is_latin(r.title) else ""))[:200], "movie": r.movie, "names": "; ".join(r.names),
                        "views": r.views or "", "interest": r.interest or "", "searches": r.searches or "", "date": r.date, "check": r.check,
                        "origin": "real",
                    }
                )  # fmt: skip
    with (live / "trend_themes.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=THEME_COLUMNS, lineterminator="\n")
        w.writeheader()
        for t in themes:
            w.writerow(
                {
                    **{k: t.get(k, "") for k in THEME_COLUMNS},
                    "names": "; ".join(t["names"]), "actors": "; ".join(t["names"]), "in_the_news": "; ".join(t["in_the_news"]),
                    "archive_genres": "; ".join(t["archive_genres"]), "story_words": "; ".join(t["story_words"]),
                    "search": round(float(t["search"]), 1),
                }
            )  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--out", type=Path, default=Path("data/out/live"))
    ap.add_argument(
        "--regions",
        nargs="+",
        default=["IN-TN"],
        help="Google Trends geo codes, e.g. IN-TN IN-TG",
    )
    ap.add_argument("--top", type=int, default=10, help="themes kept per region")
    ap.add_argument(
        "--fill-to",
        type=int,
        default=FILL_TO,
        help="invented (dummy) themes fill up to this many; 0 = none",
    )
    ap.add_argument(
        "--avoid-file",
        type=Path,
        default=AVOID_FILE,
        help="the JSON file of words to keep out of the themes",
    )
    ap.add_argument("--no-model", action="store_true")
    args = ap.parse_args()
    summary = run(
        args.out,
        args.regions,
        None if args.no_model else make_model(),
        args.top,
        args.fill_to,
        avoid=load_avoid(args.avoid_file),
    )
    print(
        f"  themes: {summary['themes']} themes ({summary['dummy']} dummy) from {summary['records']} records; "
        f"{summary['verified']} verified, {summary['corrected']} corrected"
        + (f"; {summary['problem']}" if summary["problem"] else "")
    )


if __name__ == "__main__":
    main()
