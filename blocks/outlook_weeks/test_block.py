from __future__ import annotations

from datetime import date, timedelta

from contract.block import make_context
from contract.store import Store

from .block import OutlookWeeks, OutlookWeeksInput, windows


def _run(as_of: date):  # type: ignore[no-untyped-def]
    ctx = make_context(store=Store())
    return OutlookWeeks().run(OutlookWeeksInput(as_of_date=as_of), ctx).output


def test_feb_launch_gives_march_and_april_to_june() -> None:
    out = _run(date(2026, 2, 1))  # launch week 8-14 Feb
    assert out.launch_start == date(2026, 2, 8)
    assert (out.month_start, out.month_end) == (date(2026, 3, 1), date(2026, 3, 31))
    assert (out.quarter_start, out.quarter_end) == (date(2026, 4, 1), date(2026, 6, 30))
    assert out.month_label == "March 2026"
    assert out.quarter_label == "April-June 2026"
    assert (out.w01_start, out.w01_end) == (date(2026, 2, 15), date(2026, 2, 21))
    month = [w for w in out.weeks if w.in_month]
    quarter = [w for w in out.weeks if w.in_quarter]
    assert [w.start for w in month] == [date(2026, 3, d) for d in (1, 8, 15, 22, 29)]
    assert quarter[0].start == date(2026, 4, 5) and quarter[-1].start == date(
        2026, 6, 28
    )


def test_windows_roll_over_the_year() -> None:
    assert windows(date(2026, 12, 10)) == (
        date(2027, 1, 1),
        date(2027, 1, 31),
        date(2027, 1, 1),
        date(2027, 3, 31),
    )


def test_26_weeks_reach_the_end_of_next_quarter_from_a_january_launch() -> None:
    out = _run(date(2025, 12, 25))  # launch week starts 1 Jan
    quarter = [w for w in out.weeks if w.in_quarter]
    assert quarter[-1].start >= date(2026, 6, 24)
    assert out.weeks[-1].start >= out.quarter_end - timedelta(days=6)


def test_weeks_follow_each_other_without_gaps() -> None:
    out = _run(date(2025, 12, 30))
    for a, b in zip(out.weeks, out.weeks[1:], strict=False):
        assert (b.start - a.end).days == 1
        assert (a.end - a.start).days == 6
