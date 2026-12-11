"""Run the real check_web_trends block over the live trend tables, and keep which trends passed.

Used by the Trends finder's run (demo/api/trends.py) and by `make build-out`, so the trend files are only ever
built from trends that went through the same evidence check.
"""

from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any


def _read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def run_check(
    live_dir: Path, min_state_confidence: float = 0.7, save: bool = False
) -> dict[str, Any] | None:
    """The check's verdict on the saved live tables; `save` keeps it in live/check_report.json."""
    from blocks.check_web_trends.block import CheckInput, CheckWebTrends
    from contract.block import make_context
    from contract.store import Store

    events = _read(live_dir / "trend_events.csv")
    if not events:
        return None
    collected = max(e["detected_at"] for e in events)
    inputs = CheckInput(
        as_of_date=date.fromisoformat(collected[:10]),
        topics=_read(live_dir / "trend_topics.csv"),
        sources=_read(live_dir / "trend_sources.csv"),
        observations=_read(live_dir / "trend_observations.csv"),
        events=events,
    )
    ctx = make_context(
        store=Store(), settings={"min_state_confidence": min_state_confidence}
    )
    out = CheckWebTrends().run(inputs, ctx).output
    result = {
        "summary": out.summary,
        "passed": len(out.events_ok),
        "passed_event_ids": [e["event_id"] for e in out.events_ok],
        "rejected": [r.model_dump() for r in out.rejected],
        "warnings": out.warnings,
        "collected_at": collected,
        "checked_at": datetime.now().isoformat(timespec="seconds"),
        "min_state_confidence": min_state_confidence,
    }
    if save:
        (live_dir / "check_report.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
    return result
