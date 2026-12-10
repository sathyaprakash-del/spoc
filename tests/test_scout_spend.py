"""scout.spend: the guard stops paid calls at its limits. The usage reader is faked."""

import pytest

from scout.spend import ApifyGuard, SpendError, Usage


def guard(used: list[float], **kw: float) -> ApifyGuard:
    readings = iter(used)
    return ApifyGuard("tok", usage=lambda _t: Usage(next(readings), 5.0), **kw)  # type: ignore[arg-type]


def test_it_must_be_started() -> None:
    with pytest.raises(SpendError, match="not started"):
        guard([0.0]).before_call()


def test_the_call_cap_stops_the_run() -> None:
    g = guard([0.0] * 10, max_calls=2)
    g.start()
    for _ in range(2):
        g.before_call()
        g.after_call()
    with pytest.raises(SpendError, match="cap of 2 paid calls"):
        g.before_call()


def test_the_run_spend_limit_counts_only_this_runs_cost() -> None:
    g = guard([2.0, 2.2, 2.6], max_usd=0.5, max_calls=9)
    g.start()
    g.before_call()
    g.after_call()  # +0.20
    g.before_call()
    g.after_call()  # +0.40 more: 0.60 in this run
    assert g.spent_usd == pytest.approx(0.6)
    with pytest.raises(SpendError, match="limit of \\$0.50"):
        g.before_call()


def test_it_stops_at_90_percent_of_the_accounts_monthly_cap() -> None:
    g = guard([4.6], max_usd=1.0)
    g.start()
    with pytest.raises(SpendError, match="monthly cap"):
        g.before_call()
