"""A spend and call guard for Apify, the one paid service the scout uses.

    guard = ApifyGuard(token, max_usd=0.50, max_calls=5)
    guard.start()                 # reads this month's usage and the plan's limit
    guard.before_call()           # raises SpendError once a limit is reached
    guard.after_call()            # re-reads usage, so the cost of the call is counted

Limits: calls per run, dollars spent in this run, and the account's own monthly cap (the guard never
lets a run use the last 10% of it). Usage comes from Apify's own account API, not from our estimates.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

API = "https://api.apify.com/v2/users/me/limits"


class SpendError(RuntimeError):
    """A limit was reached: no further paid call is made."""


@dataclass
class Usage:
    used_usd: float
    cap_usd: float


def fetch_usage(token: str) -> Usage:
    request = urllib.request.Request(API, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            data = json.loads(response.read().decode("utf-8"))["data"]
    except (urllib.error.URLError, KeyError, ValueError) as exc:
        raise SpendError(
            f"could not read the Apify usage: {type(exc).__name__}"
        ) from exc
    return Usage(
        used_usd=float((data.get("current") or {}).get("monthlyUsageUsd") or 0.0),
        cap_usd=float((data.get("limits") or {}).get("maxMonthlyUsageUsd") or 0.0),
    )


class ApifyGuard:
    def __init__(
        self,
        token: str,
        *,
        max_usd: float = 0.50,
        max_calls: int = 5,
        usage: Callable[[str], Usage] = fetch_usage,
    ) -> None:
        self.token = token
        self.max_usd = max_usd
        self.max_calls = max_calls
        self._usage = usage
        self.calls = 0
        self.start_usage: Usage | None = None
        self.last_usage: Usage | None = None

    def start(self) -> Usage:
        self.start_usage = self.last_usage = self._usage(self.token)
        return self.start_usage

    @property
    def spent_usd(self) -> float:
        if self.start_usage is None or self.last_usage is None:
            return 0.0
        return round(self.last_usage.used_usd - self.start_usage.used_usd, 6)

    def before_call(self) -> None:
        if self.start_usage is None or self.last_usage is None:
            raise SpendError("the guard was not started: call start() first")
        if self.calls >= self.max_calls:
            raise SpendError(
                f"the cap of {self.max_calls} paid calls per run is reached"
            )
        if self.spent_usd >= self.max_usd:
            raise SpendError(
                f"this run has spent ${self.spent_usd:.4f}, at the limit of ${self.max_usd:.2f}"
            )
        cap = self.last_usage.cap_usd
        if cap and self.last_usage.used_usd >= 0.9 * cap:
            raise SpendError(
                f"the account has used ${self.last_usage.used_usd:.2f} of its ${cap:.2f} monthly cap: stopping at 90%"
            )

    def after_call(self) -> None:
        self.calls += 1
        self.last_usage = self._usage(self.token)
