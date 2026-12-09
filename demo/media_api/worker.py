"""One isolated process executes a persisted job using the canonical CLI runner."""

import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path

import yaml

from demo.media_api.datasets import code_fingerprint, fingerprint
from demo.media_api.repository import Repository
from usecase.run import run_usecase


def execute(state_dir: Path, ident: str):
    repo = Repository(state_dir)
    with repo.db() as db:
        db.execute("BEGIN IMMEDIATE")
        job = repo.get("job", ident, db)
        if job is None or job["state"] != "queued":
            return
        body = job["body"]
        body["pid"] = os.getpid()
        body["heartbeat"] = time.time()
        repo.put("job", ident, job["owner"], "running", body, db=db)
    folder = state_dir / "jobs" / ident
    folder.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()

    def heartbeat():
        while not stop.wait(2):
            with repo.db() as db:
                db.execute("BEGIN IMMEDIATE")
                current = repo.get("job", ident, db)
                if current["state"] not in ("running", "cancel_requested"):
                    return
                current["body"]["heartbeat"] = time.time()
                repo.put(
                    "job",
                    ident,
                    current["owner"],
                    current["state"],
                    current["body"],
                    db=db,
                )

    threading.Thread(target=heartbeat, daemon=True).start()
    try:
        dataset = repo.get("dataset", body["dataset_id"])["body"]
        if (
            fingerprint(Path(dataset["path"])) != dataset["fingerprint"]
            or code_fingerprint() != body["code_fingerprint"]
        ):
            raise ValueError("Dataset/code changed before job execution")
        path = folder / "pipeline.yaml"
        path.write_text(
            yaml.safe_dump(body["workflow"], sort_keys=False), encoding="utf-8"
        )

        def event(payload):
            if repo.get("job", ident)["state"] == "cancel_requested":
                raise InterruptedError("Cancelled by user")
            repo.event(ident, payload)

        adapter = "from_env" if os.environ.get("MEDIA_ENABLE_MODEL") == "1" else None
        result = run_usecase(
            path,
            data_dir=Path(dataset["path"]),
            model=adapter,
            dry_run=True,
            unattended=True,
            results_out=folder / "results.json",
            runs_dir=folder / "records",
            log=lambda line: repo.event(ident, {"kind": "log", "text": line}),
            on_event=event,
        )
        (folder / "record.json").write_text(
            result.record.model_dump_json(indent=2), encoding="utf-8"
        )
        (folder / "outputs.json").write_text(
            json.dumps(
                {k: v.model_dump(mode="json") for k, v in result.outputs.items()}
            ),
            encoding="utf-8",
        )
        state = (
            "cancelled"
            if repo.get("job", ident)["state"] == "cancel_requested"
            else (
                "complete" if result.results and result.results.complete else "failed"
            )
        )
        if state == "complete" and code_fingerprint() != body["code_fingerprint"]:
            state = "stale"
        body["error"] = result.record.error or next(
            (step.error for step in result.record.steps if step.error), None
        )
        body["counts"] = (
            {k: len(v) for k, v in result.results.records.items()}
            if result.results
            else {}
        )
        body["folder"] = str(folder)
        body["model_calls"] = result.record.total_model_calls
        body["results_sha256"] = (
            hashlib.sha256((folder / "results.json").read_bytes()).hexdigest()
            if (folder / "results.json").exists()
            else None
        )
        body["cost_usd"] = result.record.total_cost_usd
        repo.put("job", ident, job["owner"], state, body)
        repo.event(ident, {"kind": "run_finished", "state": state})
    except Exception as exc:
        body["error"] = str(exc)
        state = "cancelled" if isinstance(exc, InterruptedError) else "failed"
        repo.put("job", ident, job["owner"], state, body)
        repo.event(ident, {"kind": "run_finished", "state": state, "error": str(exc)})
    finally:
        stop.set()


if __name__ == "__main__":
    execute(Path(sys.argv[1]), sys.argv[2])
