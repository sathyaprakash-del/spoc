"""check_trend_run: the gate in front of the Archive to FAST channel pipeline.

The channel pipeline builds themes from the trend files the Trends finder wrote (topics, trends_weekly, events,
topic_region). It must not run on trends that were never checked, were built from a failed run, or are too old.
This block reads the one record the Trends finder leaves (trend_run.csv) and checks it again on its own, trusting
nothing the record says about itself:

- the status is `success`, and the evidence check passed at least one trend;
- the trends were collected, then checked, then built (in that order);
- the topics and events in the data are the ones the record says it built;
- every topic has a language and a state in topic_region;
- the trends were collected no more than `max_age_days` before the launch week, and not after it.

When any rule fails the block raises, and the run stops here with every reason. A dataset that has no live trends at
all (a seeded test dataset) passes with a note. A dataset that says it has live trends but no record fails.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult


class TrendGateError(RuntimeError):
    """The trends are not ready: the run stops here."""


class CheckTrendRunInput(BaseModel):
    """No inputs: it reads the data's own record of the Trends finder run."""


class CheckTrendRunOutput(BaseModel):
    verdict: str
    run_id: str
    collected_at: str
    checked_at: str
    built_at: str
    topics: int
    events: int
    reasons: list[str]
    summary: str


class CheckTrendRunSettings(BaseModel):
    max_age_days: int = Field(default=30, ge=0, le=365)
    require: bool = True


def _time(text: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(text))
    except ValueError:
        return None


class CheckTrendRun(Block[CheckTrendRunInput, CheckTrendRunOutput]):
    name = "check_trend_run"
    input_model = CheckTrendRunInput
    output_model = CheckTrendRunOutput
    settings_model = CheckTrendRunSettings

    def run(
        self, inputs: CheckTrendRunInput, ctx: BlockContext
    ) -> BlockResult[CheckTrendRunOutput]:
        settings = CheckTrendRunSettings.model_validate(ctx.settings)
        has_live = bool((ctx.store.meta or {}).get("live"))
        tables = set(ctx.store.tables())
        if "raw.trend_run" not in tables:
            if has_live and settings.require:
                raise TrendGateError(
                    "this data says it has live trends but has no trend_run record: run the Trends finder first"
                )
            note = "no live trends in this dataset: nothing to gate"
            ctx.note(note)
            return ctx.result(
                CheckTrendRunOutput(
                    verdict="skipped",
                    run_id="",
                    collected_at="",
                    checked_at="",
                    built_at="",
                    topics=0,
                    events=0,
                    reasons=[],
                    summary=note,
                )  # fmt: skip
            )
        rows = ctx.store.query("SELECT * FROM raw.trend_run ORDER BY built_at DESC")
        if not rows:
            raise TrendGateError("trend_run is empty: run the Trends finder first")
        row = rows[0]
        topics = ctx.store.query("SELECT count(*) AS n FROM raw.topics")[0]["n"]
        events = ctx.store.query("SELECT count(*) AS n FROM raw.events")[0]["n"]
        reasons: list[str] = []
        if str(row["status"]) != "success":
            reasons.append(
                f"the last Trends finder run ended as {row['status']!r}, not success"
            )
        if int(row["events_passed"] or 0) < 1:
            reasons.append("the evidence check passed no trend")
        collected, checked, built = (
            _time(row["collected_at"]),
            _time(row["checked_at"]),
            _time(row["built_at"]),
        )
        if not (collected and checked and built):
            reasons.append(
                "the record is missing when the trends were collected, checked or built"
            )
        elif not collected <= checked <= built:
            reasons.append(
                "the trends were not collected, then checked, then built in that order"
            )
        if int(row["topics_built"] or 0) != int(topics):
            reasons.append(
                f"the record says {row['topics_built']} topics were built but the data has {topics}"
            )
        if int(row["events_built"] or 0) != int(events):
            reasons.append(
                f"the record says {row['events_built']} events were built but the data has {events}"
            )
        if "raw.topic_region" not in tables:
            reasons.append("topic_region (each topic's language and state) is missing")
        else:
            missing = ctx.store.query(
                "SELECT count(*) AS n FROM raw.topics t "
                "LEFT JOIN raw.topic_region r ON r.topic = t.topic WHERE r.topic IS NULL OR r.language IS NULL"
            )[0]["n"]
            if missing:
                reasons.append(
                    f"{missing} topics have no language or state in topic_region"
                )
        meta = ctx.store.meta or {}
        try:
            as_of = date.fromisoformat(str(meta["as_of_date"]))
            offset = int((meta.get("params") or {}).get("launch_offset_days", 7))
            days = int((meta.get("params") or {}).get("launch_days", 7))
        except (KeyError, ValueError):
            as_of = None
        if as_of is not None and collected is not None:
            start = as_of + timedelta(days=offset)
            end = start + timedelta(days=days - 1)
            age = (start - collected.date()).days
            if collected.date() > end:
                reasons.append(
                    f"the trends were collected {collected.date()}, after the launch week ended ({end})"
                )
            elif age > settings.max_age_days:
                reasons.append(
                    f"the trends are {age} days older than the launch week (limit {settings.max_age_days})"
                )
        for r in reasons:
            ctx.decide("trend run", "stop", r)
        if reasons:
            raise TrendGateError("; ".join(reasons))
        summary = (
            f"trend run {row['run_id']} passed: {row['events_passed']} trends checked, "
            f"{topics} topics and {events} events built"
        )
        ctx.decide("trend run", "pass", summary)
        ctx.note(summary)
        return ctx.result(
            CheckTrendRunOutput(
                verdict="passed",
                run_id=str(row["run_id"]),
                collected_at=str(row["collected_at"]),
                checked_at=str(row["checked_at"]),
                built_at=str(row["built_at"]),
                topics=int(topics),
                events=int(events),
                reasons=[],
                summary=summary,
            )  # fmt: skip
        )
