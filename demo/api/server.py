"""The Decision Console's backend: a small HTTP API over the real use case.

    make api                          # http://127.0.0.1:8765  (docs at /docs)
    SPOC_DATA_DIRS="Our seed 42=data/out;Other team=/path/to/out" make api

It runs usecase/usecase.yaml through the same `run_usecase` the runner and `make eval` use, keeps the
latest run per dataset in memory, and serves it to the Studio front end (frontend/roizor-studio).
Nothing here makes a decision: every number comes from the blocks.

Only the scorecard reads the answer key, through research/eval.py, the same scorer `make eval` uses.
The system itself never sees `_key/`.
"""

from __future__ import annotations

import csv
import json
import os
import re
import tempfile
import threading
import time
from datetime import datetime
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from contract.manifest import find_block_dirs, load_manifest
from contract.scoring import KEY_DIR, KEY_FILE
from research.eval import score
from usecase.run import ROOT, RunResult, load_usecase, run_usecase

USECASE = ROOT / "usecase" / "usecase.yaml"
DEFAULT_DIRS = "Our generator, seed 42=data/out"

app = FastAPI(title="SPOC decision console", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
LOCK = threading.Lock()
RESULTS_DIR = Path(tempfile.mkdtemp(prefix="spoc_results_"))
# Every run is kept here (runs/ is gitignored), so a refresh or a restart does not lose it
HISTORY_FILE = ROOT / "runs" / "console" / "history.jsonl"


def datasets() -> dict[str, tuple[str, Path]]:
    """id -> (label, path). `SPOC_DATA_DIRS` is `label=path` pairs separated by `;`."""
    out: dict[str, tuple[str, Path]] = {}
    for i, item in enumerate(filter(None, os.environ.get("SPOC_DATA_DIRS", DEFAULT_DIRS).split(";"))):
        label, _, raw = item.partition("=")
        path = Path(raw.strip()).expanduser()
        path = path if path.is_absolute() else ROOT / path
        out[f"d{i + 1}"] = (label.strip(), path)
    return out


@dataclass
class Latest:
    result: RunResult
    results: dict[str, list[dict[str, Any]]]
    use_model: bool
    seconds: float
    results_file: Path
    finished: float = field(default_factory=time.time)


STATE: dict[str, Latest] = {}
TABLES: dict[str, dict[str, dict[str, dict[str, str]]]] = {}


def dataset(dataset_id: str) -> tuple[str, Path]:
    found = datasets().get(dataset_id)
    if found is None:
        raise HTTPException(404, f"unknown dataset {dataset_id!r}; known: {sorted(datasets())}")
    return found


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def titles_of(dataset_id: str) -> dict[str, dict[str, str]]:
    """titles.csv of a dataset, cached."""
    cache = TABLES.setdefault(dataset_id, {})
    if "titles" not in cache:
        cache["titles"] = {r["title_id"]: r for r in read_rows(dataset(dataset_id)[1] / "titles.csv")}
    return cache["titles"]


def read_history() -> list[dict[str, Any]]:
    """Saved runs, newest first."""
    if not HISTORY_FILE.is_file():
        return []
    rows = []
    for line in HISTORY_FILE.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows[::-1]


def restore(dataset_id: str) -> Latest | None:
    """After a restart: replay the dataset's last saved run. Only offline runs are replayed, because a
    model run would spend money again and might not give the same answer."""
    for row in read_history():
        if row.get("dataset") == dataset_id:
            if row.get("useModel"):
                return None
            return execute(dataset_id, False, save=False)
    return None


def latest(dataset_id: str) -> Latest:
    got = STATE.get(dataset_id) or restore(dataset_id)
    if got is None:
        raise HTTPException(409, "no run yet for this dataset: POST /api/run first")
    return got


# ---------------------------------------------------------------- what the use case is


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "datasets": len(datasets())}


@app.get("/api/datasets")
def list_datasets() -> list[dict[str, Any]]:
    return [
        {
            "id": i,
            "label": label,
            "path": str(path),
            "exists": path.is_dir(),
            "hasKey": (path / KEY_DIR / KEY_FILE).exists(),
            "ran": i in STATE,
        }
        for i, (label, path) in datasets().items()
    ]


@app.get("/api/blocks")
def blocks() -> list[dict[str, Any]]:
    out = []
    for d in find_block_dirs(ROOT):
        if d.parent.name != "blocks":
            continue
        m = load_manifest(d / "manifest.yaml")
        out.append(m.model_dump())
    return out


@app.get("/api/usecase")
def usecase() -> dict[str, Any]:
    uc = load_usecase(USECASE)
    return {
        "name": uc.name,
        "statement": uc.statement,
        "description": uc.description,
        "steps": [s.model_dump() for s in uc.steps],
        "results": uc.results,
    }


# ---------------------------------------------------------------- run


class RunBody(BaseModel):
    dataset: str = "d1"
    use_model: bool = False


def step_view(s: Any) -> dict[str, Any]:
    rec = s.record
    last_note = (rec.notes[-1] if rec and rec.notes else "")[:240]
    return {
        "id": s.step_id,
        "block": s.block,
        "kind": s.kind,
        "status": s.status,
        "seconds": s.seconds,
        "reads": sum(e.rows or 0 for e in rec.reads) if rec else 0,
        "writes": len(rec.writes) if rec else 0,
        "modelCalls": len(rec.model_calls) if rec else 0,
        "decisions": len(rec.decisions) if rec else 0,
        "summary": last_note,
        "approval": s.approval.model_dump() if s.approval else None,
        "error": s.error,
    }


def run_view(dataset_id: str, got: Latest) -> dict[str, Any]:
    rec = got.result.record
    return {
        "dataset": dataset_id,
        "runId": rec.run_id,
        "status": rec.status,
        "model": rec.model,
        "useModel": got.use_model,
        "seconds": got.seconds,
        "costUsd": rec.total_cost_usd,
        "modelCalls": rec.total_model_calls,
        "steps": [step_view(s) for s in rec.steps],
        "counts": {k: len(v) for k, v in got.results.items()},
        "error": rec.error,
    }


def execute(dataset_id: str, use_model: bool, save: bool = True) -> Latest:
    """Run the whole use case on a dataset, unattended (a dry run: approval stays pending)."""
    _label, path = dataset(dataset_id)
    if not path.is_dir():
        raise HTTPException(404, f"{path} does not exist")
    out = RESULTS_DIR / f"{dataset_id}.json"
    with LOCK:
        t0 = time.perf_counter()
        result = run_usecase(
            USECASE,
            data_dir=path,
            unattended=True,
            results_out=out,
            write_record=False,
            model="from_env" if use_model else None,
            log=lambda _line: None,
        )
        seconds = round(time.perf_counter() - t0, 2)
        results: dict[str, list[dict[str, Any]]] = {}
        if result.results is not None:
            results = {k: [r.model_dump() for r in v] for k, v in result.results.records.items()}
        got = Latest(result, results, use_model, seconds, out)
        STATE[dataset_id] = got
        if save:
            entry = {
                "savedAt": datetime.now().isoformat(timespec="seconds"),
                "label": _label,
                **run_view(dataset_id, got),
            }
            entry.pop("steps", None)
            HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
            with HISTORY_FILE.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
    return got


@app.post("/api/run")
def run(body: RunBody) -> dict[str, Any]:
    return run_view(body.dataset, execute(body.dataset, body.use_model))


@app.get("/api/runs")
def history() -> list[dict[str, Any]]:
    """Every saved run, newest first: the history the console shows after a refresh."""
    return read_history()


@app.get("/api/run")
def last_run(dataset: str = "d1") -> dict[str, Any] | None:
    dataset_id = dataset
    got = STATE.get(dataset_id) or restore(dataset_id)
    return run_view(dataset_id, got) if got else None


# ---------------------------------------------------------------- what it decided


@app.get("/api/opportunities")
def opportunities(dataset: str = "d1") -> list[dict[str, Any]]:
    """One row per trending theme: the channel it became, the forecast and the decision."""
    got = latest(dataset)
    themes = {(t.territory, t.topic): t for t in got.result.outputs["themes"].themes}  # type: ignore[attr-defined]
    plans = {p.channel_id: p for p in got.result.outputs["schedule"].plans}  # type: ignore[attr-defined]
    kpis = got.result.outputs.get("kpis")
    launch = [str(getattr(kpis, "launch_start", "")), str(getattr(kpis, "launch_end", ""))]
    out = []
    for c in got.results.get("channels", []):
        theme = themes.get((c["territory"], c["topic"]))
        plan = plans.get(c["channel_id"])
        out.append(
            {
                "channelId": c["channel_id"],
                "theme": c["theme"],
                "territory": c["territory"],
                "decision": c["decision"],
                "reason": c["reason"],
                "revenue": c["revenue"],
                "cost": c["cost"],
                "profit": round(c["revenue"] - c["cost"], 2),
                "launch": launch,
                "uplift": c["uplift"],
                "slotHours": c["slot_hours"],
                "titles": len(c["title_ids"]),
                "titleIds": c["title_ids"],
                "genres": theme.genres if theme else [],
                "years": [theme.year_from, theme.year_to] if theme else [],
                "events": c["evidence"] and [e["id"] for e in c["evidence"] if e["source"] == "events"],
                "scheduleOk": bool(plan and plan.feasible),
                "skipped": [x for x in (plan.skipped_episodes if plan else []) if "missing from the catalogue" in x],
            }
        )
    out.sort(key=lambda r: (-r["uplift"], r["channelId"]))
    return out


@app.get("/api/rights")
def rights(
    dataset: str = "d1",
    label: str | None = None,
    territory: str | None = None,
    q: str | None = None,
    limit: int = Query(50, le=500),
    offset: int = 0,
) -> dict[str, Any]:
    got = latest(dataset)
    rows = got.results.get("rights", [])
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["rights"]] = counts.get(r["rights"], 0) + 1
    titles = titles_of(dataset)
    needle = (q or "").strip().lower()
    picked = [
        r
        for r in rows
        if (not label or r["rights"] == label)
        and (not territory or r["territory"] == territory)
        and (not needle or needle in r["title_id"].lower() or needle in r.get("reason", "").lower())
    ]
    items = []
    for r in picked[offset : offset + limit]:
        t = titles.get(r["title_id"], {})
        items.append(
            {
                "titleId": r["title_id"],
                "territory": r["territory"],
                "rights": r["rights"],
                "reason": r["reason"],
                "clauseRefs": r["clause_refs"],
                "evidence": [{"id": e["id"], "quote": e["quote"]} for e in r["evidence"]],
                "kind": t.get("kind", ""),
                "series": t.get("series_id", ""),
                "episode": t.get("episode_no", ""),
                "year": t.get("year", ""),
                "synopsis": t.get("synopsis", ""),
                "genre": t.get("genre", ""),
            }
        )
    territories = sorted({r["territory"] for r in rows})
    return {"total": len(picked), "counts": counts, "territories": territories, "items": items}


@app.get("/api/channels/{channel_id}/schedule")
def schedule(channel_id: str, dataset: str = "d1") -> dict[str, Any]:
    got = latest(dataset)
    titles = titles_of(dataset)
    slots = [s for s in got.results.get("schedule", []) if s["channel_id"] == channel_id]
    if not slots:
        plan = next((p for p in got.result.outputs["schedule"].plans if p.channel_id == channel_id), None)  # type: ignore[attr-defined]
        return {"channelId": channel_id, "slots": [], "reason": plan.reason if plan else "unknown channel"}
    out = []
    fmt = "%Y-%m-%dT%H:%M"
    for s in sorted(slots, key=lambda x: x["start_ts"]):
        t = titles.get(s["title_id"], {})
        length = (datetime.strptime(s["end_ts"], fmt) - datetime.strptime(s["start_ts"], fmt)).total_seconds() / 60
        content = min(length, float(t.get("duration_min") or 0))
        out.append(
            {
                "start": s["start_ts"],
                "end": s["end_ts"],
                "titleId": s["title_id"],
                "kind": t.get("kind", ""),
                "series": t.get("series_id", ""),
                "episode": t.get("episode_no", ""),
                "minutes": t.get("duration_min", ""),
                "adMinutes": round(max(0.0, length - content), 1),
            }
        )
    return {"channelId": channel_id, "slots": out, "reason": ""}


@app.get("/api/scorecard")
def scorecard(dataset: str = "d1") -> dict[str, Any]:
    """The statement's pass test (research/eval.py). Needs the dataset's answer key."""
    _label, path = dataset_info(dataset)
    got = latest(dataset)
    if not (path / KEY_DIR / KEY_FILE).exists():
        return {"available": False, "reason": "this dataset has no answer key", "checks": [], "overall": None}
    lines = score(got.results_file, path)
    text = "\n".join(lines)
    checks = [
        {"name": m.group(1).strip(), "ok": m.group(2) == "PASS", "value": m.group(3).strip()}
        for m in re.finditer(r"^\| (.+?) \| (PASS|FAIL) \| (.+?) \|$", text, re.M)
    ]
    overall = re.search(r"\*\*Overall: (PASS|FAIL)\*\*", text)
    tags = [
        {"tag": m.group(1), "pairs": int(m.group(2)), "right": m.group(3), "wronglyCleared": int(m.group(4))}
        for m in re.finditer(r"^\| ([a-z_]+) \| (\d+) \| (\d+ \(\d+%\)) \| (\d+) \|$", text, re.M)
    ]
    return {
        "available": True,
        "overall": overall.group(1) if overall else None,
        "checks": checks,
        "tags": tags,
        "markdown": text,
    }


def dataset_info(dataset_id: str) -> tuple[str, Path]:
    return dataset(dataset_id)


# ---------------------------------------------------------------- approve and launch


class ApproveBody(BaseModel):
    dataset: str = "d1"
    approved_by: str = "Programming head"


@app.post("/api/approve")
def approve(body: ApproveBody) -> dict[str, Any]:
    """The programming head approves: re-run live so the launch request files land in the outbox.

    This is the use case's approval step answered with `--approve auto`; the run is the same one
    `make demo` previews, except that `launch_request` writes its files to `outbox/`.
    """
    _label, path = dataset(body.dataset)
    with LOCK:
        result = run_usecase(
            USECASE,
            data_dir=path,
            dry_run=False,
            approve="auto",
            model=None,
            write_record=True,
            log=lambda _line: None,
        )
    launch = next((s for s in result.record.steps if s.step_id == "launch"), None)
    approval = next((s for s in result.record.steps if s.kind == "approval"), None)
    files = [e.target for e in (launch.record.writes if launch and launch.record else [])]
    out = result.outputs.get("launch")
    return {
        "status": result.record.status,
        "approvedBy": body.approved_by,
        "approval": approval.approval.model_dump() if approval and approval.approval else None,
        "launched": getattr(out, "launched", []),
        "files": files,
        "summary": getattr(out, "summary", ""),
        "runId": result.record.run_id,
    }


# ---------------------------------------------------------------- the walkthrough: seven steps, one channel


OUT_DIR = ROOT / "data" / "out"
LIVE_DIR = OUT_DIR / "live"


def csv_rows(path: Path) -> list[dict[str, str]]:
    return read_rows(path) if path.is_file() else []


def count_rows(path: Path) -> int:
    with path.open("rb") as f:
        return max(sum(1 for _ in f) - 1, 0)


def live_evidence(topic: str) -> dict[str, Any] | None:
    """What the trend scout found out about this topic (data/out/live), if it is a live topic."""
    topics = {t["topic_id"]: t for t in csv_rows(LIVE_DIR / "trend_topics.csv")}
    sources = {s["source_id"]: s for s in csv_rows(LIVE_DIR / "trend_sources.csv")}
    for e in csv_rows(LIVE_DIR / "trend_events.csv"):
        t = topics.get(e["topic_id"])
        if t is None or " ".join(t["canonical_name"].replace(",", " ").replace('"', " ").split()) != topic:
            continue
        ids = json.loads(e["evidence_source_ids"] or "[]")
        return {
            "reason": e["trend_reason"],
            "category": e["category"],
            "eventKind": e.get("event_kind", ""),
            "language": e["language_code"],
            "region": e["region_code"],
            "geoConfidence": float(e["geo_confidence"] or 0),
            "score": float(e["trend_score"]),
            "confidence": float(e["confidence_score"]),
            "recentViews": int(float(e["recent_views"])),
            "previousViews": int(float(e["previous_views"])),
            "window": [e["window_start"], e["window_end"]],
            "telecast": [e["telecast_start"], e["telecast_end"]],
            "filmRelevance": t["film_relevance"],
            "evidence": [
                {"kind": sources[i]["source_type"], "title": sources[i]["article_title"][:160], "url": sources[i]["source_url"]}
                for i in ids
                if i in sources
            ][:7],
        }
    return None


@app.get("/api/walkthrough/{channel_id}")
def walkthrough(channel_id: str, dataset: str = "d1") -> dict[str, Any]:
    """Everything the seven-step screen shows for one channel, taken from the last run."""
    got = latest(dataset)
    _label, path = dataset_info(dataset)
    channels = {c["channel_id"]: c for c in got.results.get("channels", [])}
    ch = channels.get(channel_id)
    if ch is None:
        raise HTTPException(404, f"no channel {channel_id}")
    topic, terr = ch["topic"], ch["territory"]
    theme = next((t for t in got.result.outputs["themes"].themes if (t.territory, t.topic) == (terr, topic)), None)  # type: ignore[attr-defined]
    titles = titles_of(dataset)
    true_genre = {r.title_id: r.true_genre for r in got.result.outputs["genres"].results}  # type: ignore[attr-defined]
    costs = {r["key"]: float(r["value"]) for r in csv_rows(path / "costs.csv")}

    # 1. the trend
    series = sorted(
        ((r["week"], int(r["search_interest"])) for r in csv_rows(path / "trends_weekly.csv") if r["topic"] == topic and r["territory"] == terr)
    )[-26:]
    events = [
        {"id": e["event_id"], "date": e["date"], "kind": e["kind"], "description": e["description"]}
        for e in csv_rows(path / "events.csv")
        if e["related_topic"] == topic and e["territory"] == terr
    ]
    trend = {
        "topic": topic, "territory": terr, "uplift": ch["uplift"], "latest": theme.latest if theme else None,
        "mean12": theme.mean_window if theme else None, "series": [{"week": w, "interest": v} for w, v in series],
        "events": events, "reason": theme.reason if theme else "", "live": live_evidence(topic),
    }  # fmt: skip

    # 2. the archive
    genres = set(theme.genres) if theme else set()
    y0, y1 = (theme.year_from, theme.year_to) if theme else (0, 0)
    rights_by = {(r["title_id"], r["territory"]): r for r in got.results.get("rights", [])}
    included = set(ch["title_ids"])
    matched = [
        tid for tid, g in true_genre.items() if g in genres
    ]
    def title_card(tid: str, why: str) -> dict[str, Any]:
        t = titles.get(tid, {})
        r = rights_by.get((tid, terr))
        return {
            "id": tid, "kind": t.get("kind", ""), "year": int(t.get("year", 0) or 0), "series": t.get("series_id", ""),
            "episode": t.get("episode_no", ""), "duration": int(float(t.get("duration_min", 0) or 0)), "tier": t.get("storage_tier", ""),
            "catalogueGenre": t.get("genre", ""), "trueGenre": true_genre.get(tid, ""), "labelWrong": t.get("genre", "") != true_genre.get(tid, ""),
            "synopsis": (t.get("synopsis", "") or "")[:140], "rights": r["rights"] if r else "", "why": why,
        }  # fmt: skip
    in_years = [tid for tid in matched if y0 <= int(titles.get(tid, {}).get("year", 0) or 0) <= y1]
    left_years = [tid for tid in matched if tid not in in_years]
    blocked = [tid for tid in in_years if tid not in included]
    archive = {
        "genres": sorted(genres), "years": [y0, y1], "genreMatches": len(matched), "inYears": len(in_years),
        "included": [title_card(t, "Included" + (": the catalogue label was wrong" if titles.get(t, {}).get("genre", "") != true_genre.get(t, "") else "")) for t in sorted(included)[:12]],
        "includedCount": len(included),
        "leftOut": [title_card(t, f"Left out: outside {y0} to {y1}") for t in left_years[:4]] + [title_card(t, "Left out: not cleared for the launch week or episodes missing") for t in blocked[:4]],
        "leftOutYears": len(left_years), "leftOutRights": len(blocked),
    }  # fmt: skip

    # 3. the rights of the titles that fit the theme
    counts = {"cleared": 0, "not_cleared": 0, "unclear": 0}
    items = []
    for tid in in_years:
        r = rights_by.get((tid, terr))
        if r:
            counts[r["rights"]] = counts.get(r["rights"], 0) + 1
    for tid in sorted(in_years, key=lambda t: (rights_by.get((t, terr), {}).get("rights", "z"), t))[:300]:
        r = rights_by.get((tid, terr))
        if r:
            quote = next((e.get("quote") for e in r.get("evidence", []) if e.get("quote")), None)
            items.append({"titleId": tid, "rights": r["rights"], "refs": r["clause_refs"], "reason": r["reason"], "quote": quote})
    seen: dict[str, int] = {}
    pick = []
    for it in items:  # a few of each label
        if seen.get(it["rights"], 0) < 4:
            seen[it["rights"]] = seen.get(it["rights"], 0) + 1
            pick.append(it)
    rights_part = {"counts": counts, "examples": pick, "total": sum(counts.values())}

    # 4. the schedule
    slots = [s for s in got.results.get("schedule", []) if s["channel_id"] == channel_id]
    plan = next((p for p in got.result.outputs["schedule"].plans if p.channel_id == channel_id), None)  # type: ignore[attr-defined]
    sched = {
        "built": bool(slots), "slots": len(slots), "feasible": bool(plan and plan.feasible),
        "slotHours": ch["slot_hours"], "needHours": 24.0,
        "skipped": [x for x in (plan.skipped_episodes if plan else []) if "missing" in x][:6],
        "reason": ch["reason"] if not slots else "",
        "start": slots[0]["start_ts"] if slots else "", "end": slots[-1]["end_ts"] if slots else "",
    }  # fmt: skip

    # 5. the ad breaks
    per_hour = costs.get("ad_minutes_per_hour", 0.0)
    example = None
    for s in slots:
        t = titles.get(s["title_id"], {})
        if t.get("kind") == "film":
            dur = int(float(t.get("duration_min", 0)))
            hours = -(-dur // 60)
            example = {"titleId": s["title_id"], "duration": dur, "hours": hours, "adMinutes": hours * per_hour, "slot": dur + hours * per_hour}
            break
    ads = {"adMinutesPerHour": per_hour, "example": example, "slots": len(slots)}

    # 6. the money
    ad_demand = theme.ad_demand if theme else {}
    money_part = {
        "revenue": ch["revenue"], "cost": ch["cost"], "profit": round(ch["revenue"] - ch["cost"], 2), "decision": ch["decision"], "reason": ch["reason"],
        "streamCostPerDay": costs.get("stream_cost_per_channel_day", 0.0), "impressionsPerHour": costs.get("impressions_per_viewing_hour", 0.0),
        "prepCold": costs.get("prep_cost_per_hour_cold", 0.0), "prepWarm": costs.get("prep_cost_per_hour_warm", 0.0), "adDemand": ad_demand,
    }  # fmt: skip

    # 7. the approval
    steps = run_view(dataset, got)["steps"]
    approval = next((s["approval"] for s in steps if s.get("approval")), None)
    return {
        "channelId": channel_id, "theme": ch["theme"], "decision": ch["decision"], "trend": trend, "archive": archive,
        "rights": rights_part, "schedule": sched, "ads": ads, "money": money_part, "approval": approval,
    }  # fmt: skip


@app.get("/api/compare")
def compare(dataset: str = "d1") -> dict[str, Any]:
    """Step 0: the input files against the live trends: which live trend the archive can serve."""
    got = latest(dataset)
    _label, path = dataset_info(dataset)

    def info(p: Path) -> dict[str, Any]:
        return {"file": str(p.relative_to(ROOT)), "rows": count_rows(p), "updated": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="minutes")}

    files = [info(p) for folder in (OUT_DIR, LIVE_DIR, OUT_DIR / "regional") if folder.is_dir() for p in sorted(folder.glob("*.csv"))]
    report_path = path / "build_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {"added": [], "skipped": []}
    channels = {c["topic"]: c for c in got.results.get("channels", [])}
    live_topics = {t["topic_id"]: t for t in csv_rows(LIVE_DIR / "trend_topics.csv")}
    trends = []
    for e in sorted(csv_rows(LIVE_DIR / "trend_events.csv"), key=lambda r: -float(r["trend_score"])):
        t = live_topics.get(e["topic_id"])
        if t is None:
            continue
        name = " ".join(t["canonical_name"].replace(",", " ").replace('"', " ").split())
        ch = channels.get(name)
        skipped = next((s["why"] for s in report["skipped"] if s["topic"] == name), "")
        if ch is not None:
            status = "go" if ch["decision"] == "go" else "no_go"
            note = ch["reason"]
        elif name in report["added"]:
            status, note = "no_theme", "converted, but its search interest did not reach the trend threshold"
        else:
            status, note = "not_converted", skipped or "not converted"
        trends.append({"topic": name, "language": e["language_code"], "region": e["region_code"], "score": float(e["trend_score"]), "status": status, "note": note, "titles": len(ch["title_ids"]) if ch else 0, "genre": t["archive_genre"], "years": [t["archive_year_from"], t["archive_year_to"]]})
    theme_genres = {g for t in got.result.outputs["themes"].themes for g in t.genres}  # type: ignore[attr-defined]
    true_genre = {r.title_id: r.true_genre for r in got.result.outputs["genres"].results}  # type: ignore[attr-defined]
    by_genre: dict[str, int] = {}
    for g in true_genre.values():
        by_genre[g] = by_genre.get(g, 0) + 1
    counts = {s: sum(1 for t in trends if t["status"] == s) for s in ("go", "no_go", "no_theme", "not_converted")}
    return {
        "files": files, "trends": trends, "counts": counts,
        "unusedGenres": sorted(g for g in by_genre if g not in theme_genres), "archiveGenres": by_genre,
        "signals": report.get("signals", ""),
    }  # fmt: skip
