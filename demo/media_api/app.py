"""Local Media API: persisted specs, isolated workers, evidence and digest-bound approvals."""
# ruff: noqa: B008 -- FastAPI dependency markers intentionally use default calls.

import csv
import hashlib
import json
import math
import os
import re
import secrets
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import yaml
from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from contract.layout import find
from demo.media_api.datasets import (
    ROOT,
    code_fingerprint,
    fingerprint,
    register,
)
from demo.media_api.repository import Repository
from demo.media_api.theme_flow import build_flow
from usecase.run import UseCase, load_block, run_usecase


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StudioLogin(Body):
    email: str = Field(min_length=3, max_length=200)


class Dataset(Body):
    path: str = "data/out"


class MediaDefinition(Body):
    goal: str = Field(default="", max_length=4000)
    decision: str = Field(default="", max_length=1000)
    cadence: Literal["On demand"] = "On demand"
    approver: str = Field(default="Programming head", max_length=200)
    noResponse: Literal["Hold for approval; expire after 24 hours"] = (
        "Hold for approval; expire after 24 hours"
    )
    target: Literal["Local outbox only · approval required"] = (
        "Local outbox only · approval required"
    )
    guardrails: list[str] = Field(default_factory=list, max_length=20)
    subjects: list[
        Literal[
            "media-archive",
            "media-rights",
            "media-demand",
            "media-economics",
            "media-programming",
        ]
    ] = Field(default_factory=list, max_length=5)
    kpis: list[
        Literal[
            "Rights clearance",
            "Trend uplift",
            "Slot hours",
            "Revenue",
            "Cost",
            "Margin",
        ]
    ] = Field(default_factory=list, max_length=6)


class SpecWrite(Body):
    setup: MediaDefinition | None = None
    title: str = Field(min_length=1, max_length=160)
    expected_revision: int | None = None
    workflow: dict[str, Any] | None = None
    layout: dict[str, Any] = {}
    client_key: str | None = Field(default=None, max_length=100)


class StartRun(Body):
    revision: int
    dataset_id: str
    request_key: str = Field(min_length=8, max_length=100)


class ProposalWrite(Body):
    revision: int
    channel_ids: list[str] = []


class Decision(Body):
    digest: str
    approve: bool
    reason: str = Field(default="", max_length=1000)


def canonical():
    return yaml.safe_load((ROOT / "usecase/usecase.yaml").read_text(encoding="utf-8"))


def compile_workflow(value):
    baseline = canonical()
    spec = UseCase.model_validate(value)
    if [s.id for s in spec.steps] != [s["id"] for s in baseline["steps"]]:
        raise ValueError("Required Media stages/order cannot be removed or bypassed")
    for stage, expected in zip(spec.steps, baseline["steps"], strict=True):
        if (
            stage.block != expected.get("block")
            or stage.type != expected.get("type", "block")
            or stage.inputs != expected.get("inputs", {})
        ):
            raise ValueError(
                f"{stage.id}: protected block, dependencies or approval changed"
            )
        if stage.block:
            block = load_block(ROOT / "blocks", stage.block)
            block.block.settings_model.model_validate(stage.settings)
            if stage.settings != expected.get("settings", {}):
                # Fixed judging/business rules remain protected in the first connected template.
                raise ValueError(
                    f"{stage.id}: canonical settings are fixed in this template"
                )
    if spec.results != baseline["results"] or spec.blocks_dir != "blocks":
        raise ValueError("Canonical results and installed block directory are required")
    baseline["description"] = value.get("description", baseline.get("description", ""))
    return baseline


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def create_app(state_dir: Path | None = None, launch_workers=True):
    state_dir = (state_dir or ROOT / "runs/media-studio").resolve()
    repo = Repository(state_dir)
    app = FastAPI(title="ROIzor Media Studio", version="1.0.0")
    app.state.repo = repo
    # This local service uses one API process. Recover interrupted outbox publication on restart.
    for interrupted in repo.list("emission"):
        if interrupted["state"] != "writing":
            continue
        final = ROOT / "outbox/media" / interrupted["id"]
        manifest = final / "manifest.json"
        receipt = (
            json.loads(manifest.read_text(encoding="utf-8"))
            if manifest.is_file()
            else None
        )
        if (
            receipt
            and receipt.get("digest") == interrupted["body"].get("digest")
            and all(
                (final / name).is_file()
                and hashlib.sha256((final / name).read_bytes()).hexdigest() == sha
                for name, sha in receipt.get("files", {}).items()
            )
        ):
            repo.put(
                "emission",
                interrupted["id"],
                interrupted["owner"],
                "published",
                receipt,
            )
        else:
            repo.put(
                "emission",
                interrupted["id"],
                interrupted["owner"],
                "interrupted",
                {
                    "digest": interrupted["body"].get("digest"),
                    "error": "API restarted before publication; explicit retry required",
                },
            )

    @app.middleware("http")
    async def local_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and origin not in {
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        }:
            from fastapi.responses import JSONResponse

            return JSONResponse({"detail": "Untrusted browser origin"}, status_code=403)
        return await call_next(request)

    def session(media_session: str | None = Cookie(default=None)):
        token = hashlib.sha256((media_session or "").encode()).hexdigest()
        found = repo.get("session", token)
        if found is None or found["body"]["expires"] < time.time():
            raise HTTPException(401, "Connect with a local Media access code")
        return found["body"]

    def owned(kind, ident, actor):
        obj = repo.get(kind, ident)
        if obj is None or (
            obj["owner"] != actor["email"] and actor["role"] != "programming_head"
        ):
            raise HTTPException(404, "Item not found")
        return obj

    def public(obj):
        result = {**obj, "body": dict(obj["body"])}
        for name in ("path", "folder", "pid"):
            result["body"].pop(name, None)
        return result

    def reconcile(ident):
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            job = repo.get("job", ident, db)
            if not job or job["state"] not in ("queued", "running", "cancel_requested"):
                return job
            last = job["body"].get("heartbeat", job["updated"])
            deadline = 120 if job["state"] == "queued" else 30
            if time.time() - last > deadline:
                job["body"]["error"] = (
                    "Worker interrupted; start a new explicit run against this snapshot"
                )
                return repo.put(
                    "job", ident, job["owner"], "interrupted", job["body"], db=db
                )
            return job

    def job_results(job):
        if job["state"] != "complete":
            raise HTTPException(409, "Run is not complete")
        raw = (state_dir / "jobs" / job["id"] / "results.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != job["body"].get("results_sha256"):
            raise HTTPException(409, "Run artifacts changed; run again")
        return json.loads(raw)

    def current_proposal(proposal, db=None):
        body = proposal["body"]
        spec = repo.get("spec", body["spec_id"], db)
        snapshot = body["snapshot"]
        dataset = repo.get("dataset", snapshot["dataset_id"], db)
        if time.time() >= body["expires"]:
            raise HTTPException(409, "Proposal expired")
        if (
            not spec
            or spec["revision"] != body["revision"]
            or code_fingerprint() != snapshot["code_fingerprint"]
            or fingerprint(Path(dataset["body"]["path"]))
            != snapshot["dataset_fingerprint"]
        ):
            raise HTTPException(409, "Proposal stale: run the current revision again")
        if digest(snapshot) != body["digest"]:
            raise HTTPException(409, "Proposal digest mismatch")
        return body

    def checked_layout(layout):
        allowed = {s["id"] for s in canonical()["steps"]}
        for ident, position in layout.items():
            if (
                ident not in allowed
                or not isinstance(position, dict)
                or set(position) != {"x", "y"}
            ):
                raise HTTPException(
                    422, "Layout must identify existing Media steps with x/y positions"
                )
            if any(
                isinstance(n, bool)
                or not isinstance(n, (int, float))
                or not math.isfinite(n)
                or abs(n) > 100000
                for n in position.values()
            ):
                raise HTTPException(
                    422,
                    "Layout coordinates must be finite numbers within the canvas bounds",
                )
        return layout

    @app.get("/api/media/health")
    def health():
        return {
            "ok": True,
            "mode": "local-demo",
            "model": "configured-adapter"
            if os.environ.get("MEDIA_ENABLE_MODEL") == "1"
            else "offline-safe-fallback",
            "schema_version": 1,
        }

    def issue_session(email, role, response, identity_mode):
        token = secrets.token_urlsafe(32)
        actor = {
            "email": email.strip().lower(),
            "role": role,
            "expires": time.time() + 8 * 3600,
            "identity_mode": identity_mode,
        }
        repo.put(
            "session",
            hashlib.sha256(token.encode()).hexdigest(),
            actor["email"],
            "active",
            actor,
        )
        response.set_cookie(
            "media_session",
            token,
            httponly=True,
            samesite="strict",
            max_age=8 * 3600,
            path="/api/media",
        )
        return actor

    @app.post("/api/media/session")
    def studio_login(body: StudioLogin, request: Request, response: Response):
        # The starter's email-only sign-in is a local demo identity, not SSO.
        # Roles come from operator configuration, never a role supplied by UI.
        if (
            os.environ.get("MEDIA_ALLOW_LOCAL_STUDIO_SESSION", "1") != "1"
            or not request.client
            or request.client.host not in {"127.0.0.1", "::1"}
            or request.headers.get("origin")
            not in {
                "http://127.0.0.1:5173",
                "http://localhost:5173",
                "http://127.0.0.1:8000",
                "http://localhost:8000",
            }
        ):
            raise HTTPException(403, "Studio demo sign-in is available locally only")
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", body.email.strip()):
            raise HTTPException(422, "Valid email required")
        heads = {
            email.strip().lower()
            for email in os.environ.get("MEDIA_PROGRAMMING_HEAD_EMAILS", "").split(",")
            if email.strip()
        }
        role = "programming_head" if body.email.strip().lower() in heads else "author"
        return issue_session(body.email, role, response, "local-studio-demo")

    @app.get("/api/media/session")
    def whoami(actor=Depends(session)):
        return actor

    @app.delete("/api/media/session")
    def logout(response: Response, media_session: str | None = Cookie(default=None)):
        with repo.db() as db:
            db.execute(
                "DELETE FROM objects WHERE kind=? AND id=?",
                ("session", hashlib.sha256((media_session or "").encode()).hexdigest()),
            )
        response.delete_cookie("media_session", path="/api/media")
        return {"ok": True}

    @app.get("/api/media/catalog")
    def catalog(actor=Depends(session)):
        flow = canonical()
        blocks = []
        for stage in flow["steps"]:
            if not stage.get("block"):
                blocks.append(
                    {
                        "step_id": stage["id"],
                        "approval": True,
                        "description": stage.get(
                            "message", "Programming-head approval"
                        ),
                    }
                )
                continue
            loaded = load_block(ROOT / "blocks", stage["block"])
            blocks.append(
                {
                    "step_id": stage["id"],
                    "manifest": loaded.manifest.model_dump(),
                    "settings_schema": loaded.block.settings_model.model_json_schema(),
                    "input_schema": loaded.block.input_model.model_json_schema(),
                    "output_schema": loaded.block.output_model.model_json_schema(),
                    "settings": stage.get("settings", {}),
                }
            )
        return {
            "business_area": "Media and Entertainment",
            "decision_type": "decision",
            "schema_version": 1,
            "workflow": flow,
            "blocks": blocks,
            "currency": "USD",
            "subjects": [
                "Archive catalogue",
                "Rights and contracts",
                "Audience demand",
                "Ad economics",
                "FAST channel launch",
            ],
        }

    def gate_preview(folder: Path, settings: dict):
        """What the trend gate would say about this dataset, without running the pipeline."""
        from blocks.check_trend_run.block import (
            CheckTrendRun,
            CheckTrendRunInput,
            TrendGateError,
        )
        from contract.block import make_context
        from contract.store import Store

        store = Store()
        store.load_dir(folder)
        record = {}
        if "raw.trend_run" in store.tables():
            rows = store.query("SELECT * FROM raw.trend_run ORDER BY built_at DESC")
            record = {k: str(v) for k, v in (rows[0] if rows else {}).items()}
        try:
            out = (
                CheckTrendRun()
                .run(CheckTrendRunInput(), make_context(store=store, settings=settings))
                .output
            )
            return {"verdict": out.verdict, "reasons": [], "summary": out.summary, "record": record}
        except TrendGateError as exc:
            return {"verdict": "stopped", "reasons": str(exc).split("; "), "summary": str(exc), "record": record}

    @app.get("/api/media/setup")
    def setup(dataset_id: str = "", actor=Depends(session)):
        """Everything the Archive to FAST channel pipeline reads and is set by, from the real files and manifests."""
        flow = canonical()
        steps = []
        gate_settings: dict = {}
        for stage in flow["steps"]:
            if not stage.get("block"):
                steps.append(
                    {"id": stage["id"], "block": None, "approval": True, "description": stage.get("message", ""), "settings": [], "reads": [], "writes": []}
                )
                continue
            loaded = load_block(ROOT / "blocks", stage["block"])
            given = stage.get("settings") or {}
            if stage["block"] == "check_trend_run":
                gate_settings = dict(given)
            steps.append(
                {
                    "id": stage["id"],
                    "block": stage["block"],
                    "description": loaded.manifest.description,
                    "settings": [
                        {"name": n, "value": given.get(n, sp.default), "default": sp.default, "description": sp.description, "set": n in given}
                        for n, sp in loaded.manifest.settings.items()
                    ],
                    "reads": loaded.manifest.data_needed,
                    "writes": loaded.manifest.writes,
                }
            )
        dataset = None
        if dataset_id:
            found = owned("dataset", dataset_id, actor)
            folder = Path(found["body"]["path"])
            source = ROOT / found["body"]["source"]
            try:
                stale = fingerprint(source) != found["body"]["fingerprint"]
            except (OSError, ValueError):
                stale = True
            files = [
                {
                    "name": f.name,
                    "group": "constant" if f.parent.name == "constant" else "run",
                    "rows": max(sum(1 for _ in f.open("rb")) - 1, 0) if f.suffix == ".csv" else None,
                    "modified": datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="minutes"),
                }
                for f in sorted([*folder.glob("*.csv"), *(folder / "constant").glob("*.csv"), *(folder / "output").glob("*.csv")])
            ]
            meta = found["body"]["meta"]
            params = meta.get("params") or {}
            start = date.fromisoformat(meta["as_of_date"]) + timedelta(days=int(params.get("launch_offset_days", 7)))
            dataset = {
                "id": found["id"],
                "source": found["body"]["source"],
                "asOf": meta["as_of_date"],
                "launchWeek": [start.isoformat(), (start + timedelta(days=int(params.get("launch_days", 7)) - 1)).isoformat()],
                "fingerprint": found["body"]["fingerprint"][:12],
                "stale": stale,
                    "live": meta.get("live"),
                "gate": gate_preview(folder, gate_settings),
            }
        provider = os.environ.get("MODEL_PROVIDER", "").strip().lower()
        return {
            "workflow": {"name": flow["name"], "steps": steps},
            "dataset": dataset,
            "model": {
                "enabled": os.environ.get("MEDIA_ENABLE_MODEL") == "1",
                "provider": provider or "offline",
                "id": os.environ.get("MODEL_ID", "") if provider else "",
                "budgetUsd": os.environ.get("MODEL_BUDGET_USD", ""),
                "role": "reads contract clauses and genres only when the rules are unsure; every decision keeps a deterministic fallback",
            },
        }

    history_cache: dict[tuple[str, str], dict] = {}

    @app.get("/api/media/history")
    def run_history(limit: int = Query(default=30, ge=1, le=100), actor=Depends(session)):
        """Every run of the person's Archive pipeline, newest first, with the numbers of its report, so any report can be opened."""
        rows = []
        for job in repo.list("job", actor["email"])[:limit]:
            body = job["body"]
            row = {
                "id": job["id"],
                "state": job["state"],
                "at": job["updated"],
                "revision": body.get("revision"),
                "spec_id": body.get("spec_id"),
                "dataset_as_of": body.get("dataset_as_of"),
                "started_by": "Trends finder" if str(body.get("request_key", "")).startswith("trends-") else "By hand",
                "model_calls": body.get("model_calls"),
                "cost_usd": body.get("cost_usd"),
            }
            sha = body.get("results_sha256")
            if job["state"] == "complete" and sha:
                key = (job["id"], sha)
                if key not in history_cache:
                    try:
                        result = json.loads((state_dir / "jobs" / job["id"] / "results.json").read_bytes())
                        rights = result["records"]["rights"]
                        go = [c for c in result["records"]["channels"] if c["decision"] == "go"]
                        trend_run = ""
                        saved = state_dir / "jobs" / job["id"] / "outputs.json"
                        if saved.is_file():
                            trend_run = str((json.loads(saved.read_text(encoding="utf-8")).get("trend_gate") or {}).get("run_id", ""))
                        history_cache[key] = {
                            "trend_run": trend_run,
                            "go_channels": len(go),
                            "candidate_channels": len(result["records"]["channels"]),
                            "rights_cleared": sum(r["rights"] == "cleared" for r in rights),
                            "queue_pairs": len(rights),
                            "revenue_usd": round(sum(c["revenue"] for c in go)),
                            "cost_usd_forecast": round(sum(c["cost"] for c in go)),
                        }
                    except (OSError, ValueError, KeyError):
                        history_cache[key] = {}
                row.update(history_cache[key])
            rows.append(row)
        return rows

    @app.get("/api/media/runs/{ident}/trends")
    def run_trends(ident: str, actor=Depends(session)):
        """Where each channel came from: its trend, language and state, and what the state rule left out."""
        job = owned("job", ident, actor)
        result = job_results(job)
        saved = state_dir / "jobs" / ident / "outputs.json"
        outputs = json.loads(saved.read_text(encoding="utf-8")) if saved.is_file() else {}
        drafts = {c["channel_id"]: c for c in (outputs.get("channels") or {}).get("channels", [])}
        final = {c["channel_id"]: c for c in result["records"]["channels"]}
        dataset = repo.get("dataset", job["body"]["dataset_id"])
        folder = Path(dataset["body"]["path"]) if dataset else None
        events: dict[str, list[dict]] = {}
        if folder and find(folder, "events.csv").is_file():
            with find(folder, "events.csv").open(encoding="utf-8", newline="") as stream:
                for row in csv.DictReader(stream):
                    events.setdefault(row["related_topic"], []).append(
                        {"date": row["date"], "kind": row["kind"], "description": row["description"]}
                    )
        rows = []
        for cid, draft in drafts.items():
            done = final.get(cid, {})
            rows.append(
                {
                    "channel_id": cid,
                    "topic": draft["topic"],
                    "language": draft.get("language", ""),
                    "state": draft.get("region_code", ""),
                    "uplift": draft.get("uplift"),
                    "candidates": draft.get("candidates", 0),
                    "titles": len(draft.get("title_ids", [])),
                    "left_out": draft.get("left_out_by_region", 0),
                    "decision": done.get("decision", ""),
                    "reason": done.get("reason", ""),
                    "events": events.get(draft["topic"], [])[:3],
                }
            )
        return {
            "gate": outputs.get("trend_gate"),
            "channels": rows,
            "totals": {
                "channels": len(rows),
                "left_out": sum(r["left_out"] for r in rows),
                "with_state": sum(1 for r in rows if r["state"] not in ("", "IN")),
            },
        }

    @app.get("/api/media/runs/{ident}/themes")
    def run_themes(ident: str, actor=Depends(session)):
        """The top trend themes of the run's data, each with the old movies and shows matched to it, their rights and slot."""
        job = owned("job", ident, actor)
        result = job_results(job)
        dataset = repo.get("dataset", job["body"]["dataset_id"])
        folder = Path(dataset["body"]["path"]) if dataset else None

        def table(name: str) -> list[dict]:
            if folder and find(folder, name).is_file():
                with find(folder, name).open(encoding="utf-8", newline="") as stream:
                    return list(csv.DictReader(stream))
            return []

        matches = [
            {k: v for k, v in m.items() if k != "evidence"}
            for m in result["records"].get("theme_matches", [])
        ]
        themes = [
            {**t, "matches": [m for m in matches if str(m.get("theme_rank")) == t["rank"]]}
            for t in table("trend_themes.csv")
        ]
        for t in themes:  # the money check's verdict, so the report offers only themes that can launch
            flow = (
                build_flow(folder, dataset["body"]["meta"], result["records"], int(t["rank"]))
                if folder and t["description"]
                else None
            )
            t["go"] = bool(flow and flow["money"]["go"])
        return {
            "themes": themes,
            "records": table("trends.csv"),
            "totals": {
                "themes": len(themes),
                "matches": len(matches),
                "in_channel": sum(1 for m in matches if m.get("slot") == "in channel"),
                "ready": sum(1 for m in matches if m.get("slot") == "ready for a slot"),
                "rejected": sum(1 for m in matches if m.get("agent_check") == "does not fit"),
            },
        }

    @app.get("/api/media/runs/{ident}/themes/{rank}/flow")
    def theme_flow(ident: str, rank: int, actor=Depends(session)):
        """One theme taken through archive, rights, schedule, ad breaks and money, from the dataset's CSV files."""
        job = owned("job", ident, actor)
        result = job_results(job)
        dataset = repo.get("dataset", job["body"]["dataset_id"])
        if not dataset:
            raise HTTPException(404, "Dataset not found")
        flow = build_flow(Path(dataset["body"]["path"]), dataset["body"]["meta"], result["records"], rank)
        if flow is None:
            raise HTTPException(404, "Theme not found in this run")
        return flow

    @app.post("/api/media/datasets")
    def add_dataset(body: Dataset, actor=Depends(session)):
        try:
            data = register(body.path, state_dir)
        except (ValueError, OSError, KeyError) as exc:
            raise HTTPException(422, str(exc)) from exc
        ident = digest([actor["email"], data["fingerprint"]])[:24]
        return public(repo.put("dataset", ident, actor["email"], "registered", data))

    @app.get("/api/media/datasets")
    def datasets(actor=Depends(session)):
        return [public(x) for x in repo.list("dataset", actor["email"])]

    @app.post("/api/media/specs")
    def create_spec(body: SpecWrite, actor=Depends(session)):
        try:
            workflow = compile_workflow(body.workflow or canonical())
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        if not body.title.strip():
            raise HTTPException(422, "Use case name cannot be blank")
        ident = (
            digest([actor["email"], body.client_key])[:24]
            if body.client_key
            else secrets.token_hex(12)
        )
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            return repo.get("spec", ident, db) or repo.put(
                "spec",
                ident,
                actor["email"],
                "draft",
                {
                    "title": body.title.strip(),
                    "setup": body.setup.model_dump() if body.setup else {},
                    "workflow": workflow,
                    "layout": checked_layout(body.layout),
                },
                db=db,
            )

    @app.get("/api/media/specs")
    def specs(actor=Depends(session)):
        return repo.list("spec", actor["email"])

    @app.get("/api/media/specs/{ident}")
    def get_spec(ident: str, actor=Depends(session)):
        return public(owned("spec", ident, actor))

    @app.put("/api/media/specs/{ident}")
    def save_spec(ident: str, body: SpecWrite, actor=Depends(session)):
        original = owned("spec", ident, actor)
        if original["owner"] != actor["email"]:
            raise HTTPException(403, "Only the author can edit this draft")
        try:
            workflow = compile_workflow(body.workflow or canonical())
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        layout = checked_layout(body.layout)
        if not body.title.strip():
            raise HTTPException(422, "Use case name cannot be blank")
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            current = repo.get("spec", ident, db)
            if body.expected_revision != current["revision"]:
                raise HTTPException(
                    409, "Draft changed in another tab; reload before saving"
                )
            return repo.put(
                "spec",
                ident,
                current["owner"],
                "draft",
                {
                    "title": body.title.strip(),
                    "workflow": workflow,
                    "layout": layout,
                    "setup": body.setup.model_dump()
                    if body.setup
                    else current["body"].get("setup", {}),
                },
                current["revision"] + 1,
                db,
            )

    @app.post("/api/media/specs/{ident}/validate")
    def validate(ident: str, actor=Depends(session)):
        current = owned("spec", ident, actor)
        compile_workflow(current["body"]["workflow"])
        return {
            "valid": True,
            "revision": current["revision"],
            "steps": len(current["body"]["workflow"]["steps"]),
        }

    def runnable_workflow(saved):
        """A draft saved under an older edition of the template (a step added, a setting changed) runs on today's."""
        try:
            return compile_workflow(saved)
        except ValueError:
            ids = [s["id"] for s in saved.get("steps", [])]
            if set(ids) <= {s["id"] for s in canonical()["steps"]}:
                return compile_workflow(canonical())
            raise

    @app.post("/api/media/specs/{ident}/runs", status_code=202)
    def start_run(ident: str, body: StartRun, actor=Depends(session)):
        spec = owned("spec", ident, actor)
        if spec["owner"] != actor["email"]:
            raise HTTPException(403, "Only the author can run this draft")
        dataset = owned("dataset", body.dataset_id, actor)
        if spec["revision"] != body.revision:
            raise HTTPException(409, "Run requires the current saved revision")
        job_id = digest([actor["email"], ident, body.request_key])[:24]
        for previous in repo.list("job"):
            reconcile(previous["id"])
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = repo.get("job", job_id, db)
            if existing:
                if (
                    existing["body"]["revision"] != body.revision
                    or existing["body"]["dataset_id"] != body.dataset_id
                ):
                    raise HTTPException(
                        409, "Request key was used with different inputs"
                    )
                return public(existing)
            active = db.execute(
                "SELECT count(*) FROM objects WHERE kind='job' AND state IN ('queued','running','cancel_requested')"
            ).fetchone()[0]
            if active:
                raise HTTPException(
                    409, "A local worker is busy; wait for or cancel that run"
                )
            data = {
                "spec_id": ident,
                "revision": body.revision,
                "dataset_id": dataset["id"],
                "dataset_as_of": dataset["body"]["meta"]["as_of_date"],
                "workflow": runnable_workflow(spec["body"]["workflow"]),
                "code_fingerprint": code_fingerprint(),
                "request_key": body.request_key,
            }
            job = repo.put("job", job_id, actor["email"], "queued", data, db=db)
        if launch_workers:
            folder = state_dir / "jobs" / job_id
            folder.mkdir(parents=True, exist_ok=True)
            with (folder / "worker.log").open("ab") as output:
                try:
                    subprocess.Popen(
                        [
                            sys.executable,
                            "-m",
                            "demo.media_api.worker",
                            str(state_dir),
                            job_id,
                        ],
                        cwd=ROOT,
                        stdin=subprocess.DEVNULL,
                        stdout=output,
                        stderr=output,
                        creationflags=subprocess.CREATE_NO_WINDOW
                        if os.name == "nt"
                        else 0,
                    )
                except OSError as exc:
                    data["error"] = str(exc)
                    repo.put("job", job_id, actor["email"], "failed", data)
                    raise HTTPException(500, "Worker could not start") from exc
        return public(job)

    @app.get("/api/media/runs")
    def runs(actor=Depends(session)):
        return [public(reconcile(x["id"])) for x in repo.list("job", actor["email"])]

    @app.get("/api/media/runs/{ident}")
    def run(ident: str, actor=Depends(session)):
        owned("job", ident, actor)
        return public(reconcile(ident))

    @app.get("/api/media/runs/{ident}/events")
    def events(ident: str, after: int = Query(default=0, ge=0), actor=Depends(session)):
        owned("job", ident, actor)
        return repo.events(ident, after)

    @app.post("/api/media/runs/{ident}/cancel")
    def cancel(ident: str, actor=Depends(session)):
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            job = owned("job", ident, actor)
            if job["state"] in ("queued", "running"):
                target = "cancelled" if job["state"] == "queued" else "cancel_requested"
                return public(
                    repo.put("job", ident, job["owner"], target, job["body"], db=db)
                )
            return public(job)

    @app.get("/api/media/runs/{ident}/records/{kind}")
    def records(
        ident: str,
        kind: str,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=200),
        territory: str = "",
        label: str = "",
        channel_id: str = "",
        q: str = Query(default="", max_length=80),
        day: str = Query(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$"),
        actor=Depends(session),
    ):
        if kind not in ("rights", "channels", "schedule", "titles", "theme_matches"):
            raise HTTPException(404, "Unknown record type")
        result = job_results(owned("job", ident, actor))
        rows = result["records"].get(kind, [])
        rows = [
            r
            for r in rows
            if (not territory or r.get("territory") == territory)
            and (not label or r.get("rights", r.get("decision")) == label)
            and (not channel_id or r.get("channel_id") == channel_id)
            and (not day or str(r.get("start_ts", "")).startswith(day))
            and (
                not q
                or any(
                    q.lower() in str(v).lower()
                    for k, v in r.items()
                    if k != "evidence" and isinstance(v, (str, int, float))
                )
            )
        ]
        return {
            "total": len(rows),
            "offset": offset,
            "items": rows[offset : offset + limit],
        }

    @app.get("/api/media/runs/{ident}/summary")
    def summary(ident: str, actor=Depends(session)):
        result = job_results(owned("job", ident, actor))
        rights = result["records"]["rights"]
        channels = result["records"]["channels"]
        go = [c for c in channels if c["decision"] == "go"]
        days = sorted({str(r["start_ts"])[:10] for r in result["records"]["schedule"]})
        return {
            "launch_week": [days[0], days[-1]] if days else None,
            "rights_counts": {
                label: sum(r["rights"] == label for r in rights)
                for label in ("cleared", "not_cleared", "unclear")
            },
            "queue_pairs": len(rights),
            "candidate_channels": len(channels),
            "go_channels": len(go),
            "schedule_slots": len(result["records"]["schedule"]),
            "go_revenue_usd": sum(c["revenue"] for c in go),
            "go_cost_usd": sum(c["cost"] for c in go),
            "model_calls": result["model_calls"],
            "cost_usd": result["cost_usd"],
            "runtime_s": result["runtime_s"],
        }

    @app.get("/api/media/runs/{ident}/insights")
    def insights(ident: str, actor=Depends(session)):
        """Totals for the launch report's charts, from the saved results only."""
        result = job_results(owned("job", ident, actor))
        rights = result["records"]["rights"]
        labels = ("cleared", "unclear", "not_cleared")
        by_territory: dict[str, dict[str, int]] = {}
        by_reason: dict[tuple[str, str], int] = {}
        for r in rights:
            row = by_territory.setdefault(r["territory"], dict.fromkeys(labels, 0))
            row[r["rights"]] = row.get(r["rights"], 0) + 1
            key = (r["rights"], r.get("reason") or "No reason recorded")
            by_reason[key] = by_reason.get(key, 0) + 1
        days: dict[str, dict[str, float]] = {}
        for slot in result["records"]["schedule"]:
            try:
                start = datetime.fromisoformat(slot["start_ts"])
                end = datetime.fromisoformat(slot["end_ts"])
            except ValueError:
                continue
            channel = days.setdefault(slot["channel_id"], {})
            # A slot that runs past midnight counts on both days, split at midnight
            while start < end:
                midnight = datetime.combine(start.date(), datetime.min.time())
                cut = min(end, midnight + timedelta(days=1))
                day = start.date().isoformat()
                channel[day] = (
                    channel.get(day, 0) + (cut - start).total_seconds() / 3600
                )
                start = cut
        return {
            "rights_by_territory": sorted(
                ({"territory": t, **c} for t, c in by_territory.items()),
                key=lambda x: -(x["cleared"] + x["unclear"] + x["not_cleared"]),
            ),
            "rights_by_reason": sorted(
                (
                    {"label": label, "reason": reason, "count": n}
                    for (label, reason), n in by_reason.items()
                ),
                key=lambda x: -x["count"],
            ),
            "schedule_hours_by_day": {
                ch: [{"day": d, "hours": round(h, 2)} for d, h in sorted(v.items())]
                for ch, v in days.items()
            },
        }

    @app.get("/api/media/runs/{ident}/timeline")
    def timeline(ident: str, channel_id: str, actor=Depends(session)):
        """A channel's launch week as day rows of programme blocks, split at midnight."""
        job = owned("job", ident, actor)
        result = job_results(job)
        slots = [
            s
            for s in result["records"]["schedule"]
            if s.get("channel_id") == channel_id
        ]
        wanted = {s["title_id"] for s in slots}
        meta: dict[str, dict[str, Any]] = {}
        dataset = repo.get("dataset", job["body"]["dataset_id"])
        if dataset:
            path = find(Path(dataset["body"]["path"]), "titles.csv")
            with path.open(encoding="utf-8", newline="") as stream:
                for row in csv.DictReader(stream):
                    if row["title_id"] in wanted:
                        meta[row["title_id"]] = {
                            "kind": row.get("kind") or "",
                            "genre": row.get("genre") or "",
                            "year": row.get("year") or "",
                            "series_id": row.get("series_id") or "",
                            "episode_no": row.get("episode_no") or "",
                        }
        days: dict[str, list[dict[str, Any]]] = {}
        for slot in sorted(slots, key=lambda s: s["start_ts"]):
            try:
                start = datetime.fromisoformat(slot["start_ts"])
                end = datetime.fromisoformat(slot["end_ts"])
            except ValueError:
                continue
            info = {
                "title_id": slot["title_id"],
                "start_ts": slot["start_ts"],
                "end_ts": slot["end_ts"],
                **meta.get(slot["title_id"], {}),
            }
            while start < end:
                midnight = datetime.combine(start.date(), datetime.min.time())
                cut = min(end, midnight + timedelta(days=1))
                days.setdefault(start.date().isoformat(), []).append(
                    {
                        **info,
                        "from_h": round((start - midnight).total_seconds() / 3600, 4),
                        "to_h": round((cut - midnight).total_seconds() / 3600, 4),
                    }
                )
                start = cut
        return {
            "channel_id": channel_id,
            "days": [{"day": d, "blocks": b} for d, b in sorted(days.items())],
        }

    @app.get("/api/media/runs/{ident}/evidence")
    def evidence(ident: str, source: str, evidence_id: str, actor=Depends(session)):
        job = owned("job", ident, actor)
        data = repo.get("dataset", job["body"]["dataset_id"])["body"]
        folder = Path(data["path"])
        if re.fullmatch(r"contracts/C\d{4}\.md", source):
            cid = Path(source).stem
            if not re.fullmatch(re.escape(cid) + r" (?:A\d+ )?§\d+\.\d+", evidence_id):
                raise HTTPException(422, "Invalid clause ref")
            text = find(folder, source).read_text(encoding="utf-8")
            label = evidence_id[len(cid) + 1 :]
            if not any(line.startswith(label + " ") for line in text.splitlines()):
                raise HTTPException(404, "Clause not found")
            return {"source": source, "id": evidence_id, "text": text}
        fields = {
            "titles.csv": ["title_id"],
            "viewing_monthly.csv": ["title_id", "territory", "month"],
            "trends_weekly.csv": ["topic", "territory", "week"],
            "ad_demand_weekly.csv": ["genre", "territory", "week"],
            "events.csv": ["event_id"],
        }
        if source not in fields:
            raise HTTPException(422, "Noncanonical evidence source")
        with find(folder, source).open(encoding="utf-8", newline="") as stream:
            row = next(
                (
                    r
                    for r in csv.DictReader(stream)
                    if "|".join(r[k] for k in fields[source]) == evidence_id
                ),
                None,
            )
        if row is None:
            raise HTTPException(404, "Evidence row not found")
        return {"source": source, "id": evidence_id, "row": row}

    @app.get("/api/media/runs/{ident}/dashboard")
    def dashboard(ident: str, actor=Depends(session)):
        job = owned("job", ident, actor)
        job_results(job)
        data = repo.get("dataset", job["body"]["dataset_id"])["body"]
        folder = Path(data["path"])
        as_of = date.fromisoformat(data["meta"]["as_of_date"])
        weeks = {}
        for filename, fields in [
            ("trends_weekly.csv", ("search_interest",)),
            ("ad_demand_weekly.csv", ("fill_rate", "cpm")),
        ]:
            with find(folder, filename).open(encoding="utf-8", newline="") as stream:
                for row in csv.DictReader(stream):
                    week = date.fromisoformat(row["week"])
                    if week > as_of:
                        continue
                    bucket = weeks.setdefault(week, {})
                    for field in fields:
                        values = bucket.setdefault(field, [0.0, 0])
                        values[0] += float(row[field])
                        values[1] += 1
        series = {}
        for period in ("week", "month", "quarter"):
            groups = {}
            for week, values in sorted(weeks.items()):
                label = (
                    week.isoformat()
                    if period == "week"
                    else week.strftime("%Y-%m")
                    if period == "month"
                    else f"{week.year}-Q{(week.month - 1) // 3 + 1}"
                )
                bucket = groups.setdefault(
                    label, {"search_interest": [], "fill_rate": [], "cpm": []}
                )
                for field in bucket:
                    total, count = values.get(field, (0, 0))
                    if count:
                        bucket[field].append(total / count)
            series[period] = [
                {
                    "period": label,
                    **{
                        field: sum(values) / len(values) if values else None
                        for field, values in bucket.items()
                    },
                }
                for label, bucket in groups.items()
            ]
        return {
            "as_of_date": as_of.isoformat(),
            "series": series,
            "sources": ["trends_weekly.csv", "ad_demand_weekly.csv"],
            "aggregation": "Mean across observed topic/territory or genre/territory rows per week, then mean observed weeks per calendar period; no future weeks",
        }

    @app.get("/api/media/runs/{ident}/steps/{step}/output")
    def step_output(ident: str, step: str, actor=Depends(session)):
        job = owned("job", ident, actor)
        allowed = {s["id"] for s in job["body"]["workflow"]["steps"]}
        if step not in allowed:
            raise HTTPException(404, "Step not found")
        path = state_dir / "jobs" / ident / "outputs.json"
        if not path.is_file():
            raise HTTPException(404, "Step output is not available yet")
        values = json.loads(path.read_text(encoding="utf-8"))
        if step not in values:
            raise HTTPException(404, "Step has no saved output")

        def preview(value, depth=0):
            if depth > 5:
                return {"summary": "Expand the saved run artifact for deeper values"}
            if isinstance(value, list):
                return {
                    "total": len(value),
                    "items": [preview(v, depth + 1) for v in value[:20]],
                    "truncated": len(value) > 20,
                }
            if isinstance(value, dict):
                return {k: preview(v, depth + 1) for k, v in list(value.items())[:40]}
            return value

        return {"step": step, "run_id": ident, "output": preview(values[step])}

    @app.get("/api/media/runs/{ident}/artifacts/{name}")
    def artifact(ident: str, name: str, actor=Depends(session)):
        owned("job", ident, actor)
        if (
            name not in {"results.json", "record.json", "pipeline.yaml"}
            or not (state_dir / "jobs" / ident / name).is_file()
        ):
            raise HTTPException(404, "Artifact not found")
        return FileResponse(state_dir / "jobs" / ident / name, filename=name)

    @app.post("/api/media/runs/{ident}/proposals")
    def propose(ident: str, body: ProposalWrite, actor=Depends(session)):
        job = owned("job", ident, actor)
        if job["owner"] != actor["email"]:
            raise HTTPException(403, "Only the run author can request approval")
        result = job_results(job)
        spec = owned("spec", job["body"]["spec_id"], actor)
        if (
            body.revision != spec["revision"]
            or body.revision != job["body"]["revision"]
        ):
            raise HTTPException(409, "Run revision is stale")
        channels = [
            r
            for r in result["records"]["channels"]
            if r["decision"] == "go"
            and (not body.channel_ids or r["channel_id"] in body.channel_ids)
        ]
        ids = {c["channel_id"] for c in channels}
        if not ids or (body.channel_ids and ids != set(body.channel_ids)):
            raise HTTPException(422, "Select only eligible GO channels")
        data = repo.get("dataset", job["body"]["dataset_id"])["body"]
        snapshot = {
            "channels": channels,
            "schedule": [
                r for r in result["records"]["schedule"] if r["channel_id"] in ids
            ],
            "rights": result["records"]["rights"],
            "dataset_id": job["body"]["dataset_id"],
            "dataset_fingerprint": data["fingerprint"],
            "code_fingerprint": job["body"]["code_fingerprint"],
            "revision": body.revision,
        }
        value = {
            "snapshot": snapshot,
            "digest": digest(snapshot),
            "revision": body.revision,
            "spec_id": spec["id"],
            "run_id": ident,
            "expires": time.time() + 24 * 3600,
        }
        proposal = {"body": value}
        current_proposal(proposal)
        proposal_id = digest([spec["id"], value["digest"]])[:24]
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = repo.get("proposal", proposal_id, db)
            return existing or repo.put(
                "proposal", proposal_id, actor["email"], "pending", value, db=db
            )

    @app.get("/api/media/proposals")
    def proposals(actor=Depends(session)):
        values = repo.list(
            "proposal", None if actor["role"] == "programming_head" else actor["email"]
        )
        for proposal in values:
            receipt = repo.get("emission", proposal["id"])
            if receipt and receipt["state"] == "published":
                proposal["body"]["recorded_state"] = proposal["state"]
                proposal["state"] = "published"
                proposal["body"]["receipt"] = receipt["body"]
            elif proposal["state"] in ("pending", "approved"):
                try:
                    current_proposal(proposal)
                except HTTPException as exc:
                    proposal["body"]["recorded_state"] = proposal["state"]
                    proposal["state"] = (
                        "expired"
                        if proposal["body"]["expires"] <= time.time()
                        else "stale"
                    )
                    proposal["body"]["status_reason"] = exc.detail
        return values

    @app.post("/api/media/proposals/{ident}/decision")
    def decision(ident: str, body: Decision, actor=Depends(session)):
        if actor["role"] != "programming_head":
            raise HTTPException(403, "Programming-head permission required")
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            proposal = owned("proposal", ident, actor)
            if proposal["owner"] == actor["email"]:
                raise HTTPException(
                    403,
                    "A different programming head must approve the author's proposal",
                )
            value = current_proposal(proposal, db)
            if body.digest != value["digest"] or proposal["state"] not in (
                "pending",
                "approved",
                "rejected",
            ):
                raise HTTPException(409, "Proposal changed")
            target = "approved" if body.approve else "rejected"
            if proposal["state"] != "pending":
                if proposal["state"] == target:
                    return proposal
                raise HTTPException(
                    409, "Decision is already final; create a new proposal"
                )
            value.update(
                {
                    "approver": actor["email"],
                    "reason": body.reason,
                    "decided_at": time.time(),
                }
            )
            return repo.put("proposal", ident, proposal["owner"], target, value, db=db)

    @app.post("/api/media/proposals/{ident}/emit")
    def emit(ident: str, actor=Depends(session)):
        proposal = owned("proposal", ident, actor)
        value = current_proposal(proposal)
        if proposal["state"] != "approved":
            raise HTTPException(409, "Exact proposal must be approved first")
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = repo.get("emission", ident, db)
            if existing and existing["state"] == "published":
                return existing
            if existing and existing["state"] == "writing":
                raise HTTPException(409, "Emission already in progress")
            repo.put(
                "emission",
                ident,
                proposal["owner"],
                "writing",
                {"digest": value["digest"]},
                db=db,
            )
        try:
            staging = ROOT / "outbox/media/.staging" / f"{ident}-{secrets.token_hex(4)}"
            final = ROOT / "outbox/media" / ident
            snapshot = value["snapshot"]
            dataset = repo.get("dataset", snapshot["dataset_id"])["body"]
            job_folder = state_dir / "jobs" / value["run_id"]
            spec = {
                "name": "approved_media_emission",
                "statement": 7,
                "blocks_dir": "blocks",
                "data_dir": dataset["path"],
                "outbox": str(staging),
                "steps": [
                    {
                        "id": "approval",
                        "type": "approval",
                        "message": "Write the persisted approved Media proposal?",
                    },
                    {
                        "id": "launch",
                        "block": "launch_request",
                        "inputs": {
                            "channels": snapshot["channels"],
                            "schedule": snapshot["schedule"],
                        },
                    },
                ],
            }
            path = job_folder / f"emission-{ident}.yaml"
            path.write_text(yaml.safe_dump(spec, sort_keys=False), encoding="utf-8")

            def ask(_question):
                refreshed = owned("proposal", ident, actor)
                return (
                    "yes"
                    if refreshed["state"] == "approved"
                    and current_proposal(refreshed)["digest"] == value["digest"]
                    else "no"
                )

            result = run_usecase(
                path,
                data_dir=Path(dataset["path"]),
                dry_run=False,
                model=None,
                approve="ask",
                ask=ask,
                runs_dir=job_folder / "emission-records",
                log=lambda line: repo.event(
                    value["run_id"], {"kind": "emission_log", "text": line}
                ),
            )
            if result.record.status != "ok" or not staging.is_dir():
                raise ValueError("Approved emission did not finish")
            files = {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in staging.iterdir()
                if p.is_file()
            }
            if len(files) != 2 * len(snapshot["channels"]) + 1:
                raise ValueError("Outbox package is incomplete")
            receipt = {
                "proposal_id": ident,
                "digest": value["digest"],
                "files": files,
                "approver": value["approver"],
                "path": str(final.relative_to(ROOT)),
            }
            (staging / "manifest.json").write_text(
                json.dumps(receipt, indent=2), encoding="utf-8"
            )
            current_proposal(owned("proposal", ident, actor))
            if final.exists():
                previous = json.loads(
                    (final / "manifest.json").read_text(encoding="utf-8")
                )
                if previous["digest"] != value["digest"]:
                    raise ValueError("Existing receipt conflicts with this proposal")
                receipt = previous
            else:
                staging.rename(final)
            return repo.put("emission", ident, proposal["owner"], "published", receipt)
        except Exception as exc:
            repo.put(
                "emission",
                ident,
                proposal["owner"],
                "interrupted",
                {"error": str(exc), "digest": value["digest"]},
            )
            raise HTTPException(409, str(exc)) from exc

    return app


app = create_app()
