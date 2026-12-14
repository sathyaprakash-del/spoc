"""The Studio backend runs the FAST pipeline: a draft with its own settings, a registered input, a run in its own folder."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from demo.media_api import worker
from demo.media_api.app import create_app
from usecase.run import ROOT

StudioState = tuple[TestClient, Path, list[str]]

ORIGIN = {"origin": "http://127.0.0.1:5173"}
BLOCK_AT = {
    "fast_schedule_pool": 6
}  # index of a block in the FAST workflow (the prompts step is first)


@pytest.fixture
def studio() -> Iterator[StudioState]:
    # the state folder is under runs/ like the real one: a registered input must be inside the repository
    tmp_path = ROOT / "runs" / "_test_studio"
    shutil.rmtree(tmp_path, ignore_errors=True)
    client = TestClient(
        create_app(state_dir=tmp_path, launch_workers=False),
        base_url="http://127.0.0.1:8000",
        client=("127.0.0.1", 5000),
    )
    assert (
        client.post(
            "/api/media/session", json={"email": "a@b.io"}, headers=ORIGIN
        ).status_code
        == 200
    )
    jobs: list[str] = []
    yield client, tmp_path, jobs
    for job in jobs:
        shutil.rmtree(ROOT / "runs/fast" / job, ignore_errors=True)
    shutil.rmtree(tmp_path, ignore_errors=True)
    shutil.rmtree(tmp_path, ignore_errors=True)


def test_the_catalog_is_the_fast_pipeline_and_a_setting_can_change_in_a_draft(
    studio: StudioState,
) -> None:
    client, _, _ = studio
    catalog = client.get("/api/media/catalog", headers=ORIGIN).json()
    assert [s["id"] for s in catalog["workflow"]["steps"]][:4] == [
        "prompts",
        "filter",
        "split",
        "slots",
    ]
    flow = catalog["workflow"]
    flow["steps"][BLOCK_AT["fast_schedule_pool"]]["settings"] = {"plan_themes": 3}
    ok = client.post(
        "/api/media/specs", json={"title": "FAST", "workflow": flow}, headers=ORIGIN
    )
    assert ok.status_code == 200 and ok.json()["body"]["workflow"]["steps"][
        BLOCK_AT["fast_schedule_pool"]
    ]["settings"] == {"plan_themes": 3}
    flow["steps"][BLOCK_AT["fast_schedule_pool"]]["settings"] = {"plan_themes": 99}
    assert (
        client.post(
            "/api/media/specs", json={"title": "FAST", "workflow": flow}, headers=ORIGIN
        ).status_code
        == 422
    )
    flow["steps"][BLOCK_AT["fast_schedule_pool"]]["settings"] = {}
    flow["steps"][1], flow["steps"][2] = flow["steps"][2], flow["steps"][1]
    assert (
        client.post(
            "/api/media/specs", json={"title": "FAST", "workflow": flow}, headers=ORIGIN
        ).status_code
        == 422
    )


def test_a_run_makes_its_own_folder_with_its_own_settings_and_the_report_reads_it(
    studio: StudioState,
) -> None:
    client, state, jobs = studio
    dataset = client.post(
        "/api/media/datasets", json={"path": "data/out/in"}, headers=ORIGIN
    ).json()
    flow = client.get("/api/media/catalog", headers=ORIGIN).json()["workflow"]
    for step in flow["steps"]:
        if step["block"] in (
            "fast_filter_themes",
            "fast_schedule_week",
            "fast_ad_plan",
        ):
            step["settings"] = {"use_agent": False}
    flow["steps"][BLOCK_AT["fast_schedule_pool"]]["settings"] = {
        "plan_themes": 3
    }  # the pool step plans the themes
    spec = client.post(
        "/api/media/specs", json={"title": "FAST", "workflow": flow}, headers=ORIGIN
    ).json()
    run = client.post(
        f"/api/media/specs/{spec['id']}/runs",
        json={
            "revision": spec["revision"],
            "dataset_id": dataset["id"],
            "request_key": "run-key-0001",
        },
        headers=ORIGIN,
    )
    assert run.status_code == 202
    job = run.json()["id"]
    jobs.append(job)
    worker.execute(state, job)
    done = client.get(f"/api/media/runs/{job}", headers=ORIGIN).json()
    assert done["state"] == "complete", done["body"].get("error")
    folder = ROOT / "runs/fast" / job
    assert '"plan_themes": 3' in (folder / "in/schedule_settings.json").read_text()
    assert (folder / "out/FC01_schedule_stage6.csv").exists()
    overview = client.get(
        f"/api/media/fast/{job}/overview?language=ta", headers=ORIGIN
    ).json()
    assert [c["channel_id"] for c in overview["channels"]][:2] == [
        "FC01",
        "FC02",
    ] and overview["channels"][0]["week"]["ok"]
    assert len(overview["channels"][0]["planned_themes"]) <= 3
    assert job in [
        w["id"] for w in client.get("/api/media/fast/workspaces", headers=ORIGIN).json()
    ]


def test_the_predict_pipeline_is_a_pipeline_of_its_own_with_its_own_run_folder(
    studio: StudioState,
) -> None:
    client, state, jobs = studio
    flow = client.get("/api/media/catalog?pipeline=predict", headers=ORIGIN).json()[
        "workflow"
    ]
    assert [s["block"] for s in flow["steps"]] == [
        "load_prompts",
        "predict_find_events",
        "predict_read_themes",
        "predict_match_rules",
        "predict_ask_agent",
        "predict_decide",
        "predict_write",
    ]
    for step in flow["steps"]:
        step["settings"] = {
            "predict_find_events": {"event_lookahead_weeks": 20},
            "predict_ask_agent": {"use_agent": False},
            "predict_match_rules": {"predict_max_themes": 1},
        }.get(step["block"], {})
    spec = client.post(
        "/api/media/specs",
        json={"title": "Predict", "workflow": flow, "client_key": "predict-test"},
        headers=ORIGIN,
    ).json()
    dataset = client.post(
        "/api/media/datasets", json={"path": "data/out/in"}, headers=ORIGIN
    ).json()
    run = client.post(
        f"/api/media/specs/{spec['id']}/runs",
        json={
            "revision": spec["revision"],
            "dataset_id": dataset["id"],
            "request_key": "predict-key-01",
        },
        headers=ORIGIN,
    )
    job = run.json()["id"]
    jobs.append(job)
    worker.execute(state, job)
    assert (
        client.get(f"/api/media/runs/{job}", headers=ORIGIN).json()["state"]
        == "complete"
    )
    folder = ROOT / "runs/predict" / job
    try:
        assert (
            '"event_lookahead_weeks": 20'
            in (folder / "in/schedule_settings.json").read_text()
        )
        assert (folder / "predict/FC01_event_themes_predict.csv").is_file()
        body = client.get(
            f"/api/media/predict/{job}/events?language=ta", headers=ORIGIN
        ).json()
        assert (
            body["channels"][0]["events"]
            and body["channels"][0]["channel_id"] == "FC01"
        )
        assert job in [
            w["id"]
            for w in client.get("/api/media/predict/workspaces", headers=ORIGIN).json()
        ]
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    assert (
        client.get("/api/media/runs", headers=ORIGIN).json()[0]["body"]["pipeline"]
        == "predict"
    )


def test_the_trends_pipeline_runs_from_the_saved_collection_and_writes_only_trends_csv(
    studio: StudioState,
) -> None:
    client, state, jobs = studio
    out = ROOT / "data/out/_test_trends"
    flow = client.get("/api/media/catalog?pipeline=trends", headers=ORIGIN).json()[
        "workflow"
    ]
    assert (
        len(flow["steps"]) == 10
        and flow["steps"][0]["block"] == "load_prompts"
        and flow["steps"][1]["block"] == "trends_load_topics"
    )
    for step in flow["steps"]:
        if step["block"] == "trends_write":
            step["settings"] = {"output_dir": "data/out/_test_trends"}
        if step["block"] in ("trends_tag_records", "trends_check_records"):
            step["settings"] = {"use_agent": False}
    spec = client.post(
        "/api/media/specs",
        json={"title": "Trends", "workflow": flow, "client_key": "trends-test"},
        headers=ORIGIN,
    ).json()
    dataset = client.post(
        "/api/media/datasets", json={"path": "data/out/in"}, headers=ORIGIN
    ).json()
    run = client.post(
        f"/api/media/specs/{spec['id']}/runs",
        json={
            "revision": spec["revision"],
            "dataset_id": dataset["id"],
            "request_key": "trends-key-01",
        },
        headers=ORIGIN,
    )
    job = run.json()["id"]
    jobs.append(job)
    try:
        worker.execute(state, job)
        done = client.get(f"/api/media/runs/{job}", headers=ORIGIN).json()
        assert done["state"] == "complete", done["body"].get("error")
        assert (out / "trends.csv").is_file() and [p.name for p in out.iterdir()] == [
            "trends.csv"
        ]
    finally:
        shutil.rmtree(out, ignore_errors=True)
