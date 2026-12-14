"""The FAST endpoints, read from the current data (the `fast` workspace). The session check is replaced by a fixed user."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from demo.media_api import fast_routes


@pytest.fixture(scope="module")
def client() -> TestClient:
    app = FastAPI()
    fast_routes.register(app, lambda: {"email": "t@x.io", "role": "author"})
    return TestClient(app)


def test_setup_lists_every_setting_of_every_block_with_its_type_and_bounds(
    client: TestClient,
) -> None:
    body = client.get("/api/media/fast/setup").json()
    assert [w["id"] for w in body["workflows"]] == ["fast", "predict", "trends"]
    steps = {s["block"]: s for w in body["workflows"] for s in w["steps"]}
    plan = {s["name"]: s for s in steps["fast_schedule_week"]["settings"]}[
        "plan_themes"
    ]
    assert (plan["type"], plan["min"], plan["max"], plan["default"]) == ("int", 1, 8, 4)
    lang = {s["name"]: s for s in steps["fast_filter_themes"]["settings"]}[
        "channel_language"
    ]
    assert lang["choices"] == ["ta", "te", "ml", "kn"] and lang["default"] == "ta"
    assert all(s["description"] for st in steps.values() for s in st["settings"])


def test_settings_check_refuses_a_value_outside_its_bounds_and_names_what_changed(
    client: TestClient,
) -> None:
    bad = client.post(
        "/api/media/fast/settings/check",
        json={"block": "fast_schedule_week", "values": {"plan_themes": 99}},
    ).json()
    assert bad["ok"] is False and "plan_themes" in bad["errors"][0]
    good = client.post(
        "/api/media/fast/settings/check",
        json={"block": "fast_schedule_week", "values": {"plan_themes": 3}},
    ).json()
    assert good == {"ok": True, "changed": {"plan_themes": 3}}
    assert (
        client.post(
            "/api/media/fast/settings/check", json={"block": "nope", "values": {}}
        ).status_code
        == 404
    )


def test_overview_has_one_card_for_each_tamil_channel(client: TestClient) -> None:
    body = client.get("/api/media/fast/fast/overview").json()
    assert [c["channel_id"] for c in body["channels"]] == [
        "FC01",
        "FC02",
        "FC03",
        "FC04",
        "FC05",
    ]
    assert body["as_of"] == "2026-12-06" and body["launch_week"] == [
        "2026-12-13",
        "2026-12-19",
    ]
    fc01 = body["channels"][0]
    assert (
        fc01["week"]["ok"]
        and len(fc01["planned_themes"]) == 4
        and fc01["ads"]["ads"] > 0
    )
    assert body["channels"][2]["week"] is None  # FC03 has no week


def test_themes_carry_their_source_and_the_channel_endpoints_return_the_files(
    client: TestClient,
) -> None:
    themes = client.get("/api/media/fast/fast/themes?language=ta").json()
    assert {t["source"] for t in themes} == {"trends", "event", "predict"}
    assert sum(t["source"] == "trends" for t in themes) == 20 and all(
        t["region"] in ("IN-TN", "all") for t in themes
    )
    assert next(t for t in themes if t["theme"] == "death")["planned_on"] == [
        "FC01",
        "FC04",
    ]
    kn = client.get("/api/media/fast/fast/themes?language=kn").json()
    assert not any(
        t["source"] == "trends" for t in kn
    )  # no Kannada trends in the data yet
    assert client.get("/api/media/fast/fast/channels/FC01/week").json()["airings"]
    assert client.get("/api/media/fast/fast/channels/FC01/ads").json()
    assert client.get("/api/media/fast/fast/channels/FC01/ladder").json()


def test_a_workspace_or_channel_that_does_not_exist_is_refused(
    client: TestClient,
) -> None:
    assert client.get("/api/media/fast/..%2Fetc/overview").status_code == 404
    assert client.get("/api/media/fast/nope/overview").status_code == 404
    assert client.get("/api/media/fast/fast/channels/XX99/week").status_code == 404
    assert client.get("/api/media/fast/fast/overview?language=xx").status_code == 422


def test_the_signed_in_browser_session_reaches_the_fast_endpoints(
    tmp_path: Path,
) -> None:
    """The session cookie is only sent under /api/media, so the FAST endpoints must live there."""
    from demo.media_api.app import create_app

    real = TestClient(
        create_app(state_dir=tmp_path, launch_workers=False),
        base_url="http://127.0.0.1:8000",
        client=("127.0.0.1", 5000),
    )
    origin = {"origin": "http://127.0.0.1:5173"}
    assert real.get("/api/media/fast/setup").status_code == 401
    assert (
        real.post(
            "/api/media/session", json={"email": "a@b.io"}, headers=origin
        ).status_code
        == 200
    )
    assert real.get("/api/media/fast/setup", headers=origin).status_code == 200


def test_the_predict_results_are_listed_for_the_channels_of_a_language(
    client: TestClient,
) -> None:
    assert client.get("/api/media/predict/workspaces").json()[0] == {
        "id": "fast",
        "label": "Current data",
    }
    body = client.get("/api/media/predict/fast/events?language=ta").json()
    assert [c["channel_id"] for c in body["channels"]] == [
        "FC01",
        "FC02",
        "FC03",
        "FC04",
        "FC05",
    ]
    assert (
        body["channels"][0]["events"]
        and body["channels"][0]["run"]
        and not body["channels"][1]["run"]
    )
    assert client.get("/api/media/predict/..%2Fx/events").status_code == 404
    assert client.get("/api/media/predict/nope/events").status_code == 404


def test_the_trends_output_is_counted_and_its_records_can_be_filtered(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "trends.csv"
    file.write_text(
        "record,region,source,theme,title,movie,names,views,interest,searches,date,check,origin\n"
        "N-1,IN-TN,news,police,Vettuvam teaser,,,,,,2026-12-10,verified,real\n"
        "Y-1,IN-TN,youtube,police; tiger,Tiger film,,,1200,,,2026-12-09,verified,real\n"
    )
    monkeypatch.setattr(fast_routes, "TRENDS_CSV", file)
    body = client.get("/api/media/trends/output").json()
    assert body["rows"] == 2 and body["by_source"] == {"news": 1, "youtube": 1}
    assert (
        body["themes"][0]["theme"] == "police"
        and body["themes"][0]["records"] == 2
        and body["themes"][0]["views"] == 1200
    )
    got = client.get("/api/media/trends/records?theme=tiger").json()
    assert got["total"] == 1 and got["items"][0]["record"] == "Y-1"
    assert (
        client.get("/api/media/trends/records?q=teaser&source=news").json()["total"]
        == 1
    )
    monkeypatch.setattr(fast_routes, "TRENDS_CSV", tmp_path / "none.csv")
    assert client.get("/api/media/trends/output").json()["exists"] is False
