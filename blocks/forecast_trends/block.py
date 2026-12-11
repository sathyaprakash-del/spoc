"""forecast_trends: search interest for each topic and territory over the 26 weeks after
the launch week.

Only weekly search interest up to the latest week on or before as_of_date is used; later
weeks are the future and are never read. Base models (a `method` setting):

  naive       every future week = the latest week
  moving_avg  every future week = the mean of the last `window_weeks` weeks
  damped      Holt's damped trend: today's level and direction, flattening by `phi` a week
  fade        hype cools: the gap between the latest week and the long-run mean of all
              history shrinks by `phi` each week (a spike fades back to normal)
  seasonal_naive  every future week = the same week a year earlier
  seasonal_fade   fade x a yearly season index learned from past years (a season must repeat
              every past year, at a similar size, as a 3-week hump, and is halved when no
              similar theme in the territory shares it): for each past year,
              that week's interest / the mean of the 52 weeks around it, averaged over the
              years (at least `min_season_years`, else no season)
  auto        seasonal_fade when the history holds at least `min_season_years` + 1 years,
              otherwise fade (the default; 52-week data falls back to fade)

Two optional adjustments, multiplied on top of the base forecast:

  events      an event in events.csv for the same topic and territory, dated inside a
              forecast week (a known upcoming event), lifts that week by the event lift
              measured from past events in the same data: search interest in the event's
              week / the mean of the 12 weeks before it, averaged over past events. Fewer
              than `min_events_for_lift` past events, or no measurable lift, gives 1.0.
  calendar    a `calendar` setting of recurring days (month-day, so it applies in any year)
              with territories, genres and a lift. These lifts are planning assumptions,
              not learned from data; an empty calendar changes nothing. Not applied when a
              seasonal model is used, since the seasons are then learned from the history.

Moments (optional input from scan_moments), per topic, territory and week:

  confirmed   a moment lifts the topic's genre and the history shows a season: the learned
              size is kept and the moment names it
  moment      a moment lifts the genre but the history shows no season: its calendar lift,
              or at most `ai_only_lift` when only the model names it
  busy        a moment pulls viewers away: x `busy_factor`
  avoid       a moment makes the genre inappropriate: marked, so the outlook skips the week
With moments given, the calendar setting is not applied here (scan_moments uses it).

Predicted uplift = predicted interest / the current 12-week mean, the same definition as
the launch-week uplift, so 1.5 means "as trending as a judged theme".
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult

Method = Literal[
    "naive", "moving_avg", "damped", "fade", "seasonal_naive", "seasonal_fade", "auto"
]
SEASONAL = ("seasonal_naive", "seasonal_fade")
YEAR = 52


class CalendarDay(BaseModel):
    name: str
    month_day: str = Field(pattern=r"^\d{2}-\d{2}$")
    territories: list[str] = []
    genres: list[str] = []
    lift: float = Field(default=1.0, gt=0)


class MomentIn(BaseModel):
    territory: str
    week_start: date
    name: str
    kind: str = "other"
    boost_genres: list[str] = []
    avoid_genres: list[str] = []
    busy_elsewhere: bool = False
    reason: str = ""
    source: str = "calendar"
    lift: float | None = None


class ForecastTrendsInput(BaseModel):
    as_of_date: date
    moments: list[MomentIn] = []


class TrendForecast(BaseModel):
    topic: str
    territory: str
    week: int
    week_start: date
    week_end: date
    predicted_interest: float
    predicted_uplift: float
    current_mean: float
    drivers: list[str]


class ForecastTrendsOutput(BaseModel):
    forecasts: list[TrendForecast]
    event_lift: float
    past_events_used: int
    method: str
    summary: str


class ForecastTrendsSettings(BaseModel):
    horizon_weeks: int = Field(default=26, ge=1, le=26)
    first_offset_days: int = Field(default=14, ge=0)
    method: Method = "auto"
    window_weeks: int = Field(default=12, ge=1)
    alpha: float = Field(default=0.5, gt=0, le=1)
    beta: float = Field(default=0.3, ge=0, le=1)
    phi: float = Field(default=0.8, ge=0, le=1)
    use_events: bool = True
    min_events_for_lift: int = Field(default=3, ge=1)
    max_event_lift: float = Field(default=3.0, ge=1)
    calendar: list[CalendarDay] = Field(default_factory=list)
    min_season_years: int = Field(default=2, ge=1)
    min_season_lift: float = Field(default=1.15, ge=1)
    min_season_consistency: float = Field(default=0.6, ge=0, le=1)
    alone_season_factor: float = Field(default=0.5, ge=0, le=1)
    ai_only_lift: float = Field(default=1.2, ge=1)
    busy_factor: float = Field(default=0.9, gt=0, le=1)


def season_ratios(series: list[float], pos: int) -> list[tuple[float, float]]:
    """For each past year, (peak, hump) for the week `pos` - 52k: the week's value and the
    mean of that week and its two neighbours, each divided by the mean of the 52 weeks
    around it. Newest year first."""
    out: list[tuple[float, float]] = []
    q = pos - YEAR
    while q >= 0:
        lo, hi = max(0, q - YEAR // 2), min(len(series), q + YEAR // 2)
        window = series[lo:hi]
        if q < len(series) and len(window) >= YEAR // 2 and sum(window) > 0:
            mean = sum(window) / len(window)
            near = series[max(0, q - 1) : min(len(series), q + 2)]
            out.append((series[q] / mean, sum(near) / len(near) / mean))
        q -= YEAR
    return out


def season_index(
    series: list[float],
    pos: int,
    min_years: int = 2,
    min_lift: float = 1.15,
    min_consistency: float = 0.6,
) -> float:
    """How far week `pos` usually sits above its year, or 1.0 when it is not a real season.

    A real season must pass three checks over the past years:
      repeats     every past year is at least `min_lift` (not just the average), with at
                  least `min_years` past years
      same size   the smallest yearly lift is at least `min_consistency` of the biggest
                  (1.8, 1.9, 1.7 passes; 2.5 then 1.0 is luck)
      smooth      the 3-week hump around the week is also at least `min_lift` each year,
                  so a single random spike does not count
    The index is the mean yearly lift of the week itself."""
    ratios = season_ratios(series, pos)
    if len(ratios) < min_years:
        return 1.0
    peaks = [p for p, _ in ratios]
    humps = [h for _, h in ratios]
    if min(peaks) < min_lift or min(humps) < min_lift:
        return 1.0
    if min(peaks) < min_consistency * max(peaks):
        return 1.0
    return sum(peaks) / len(peaks)


def share_seasons(
    indexes: dict[tuple[str, str], list[float]],
    genres_of: dict[str, set[str]],
    alone_factor: float = 0.5,
) -> dict[tuple[str, str], list[float]]:
    """Shared by similar themes: a season seen in a topic is kept in full when another topic
    with a shared genre in the same territory has a season the same week; a season seen in
    one topic alone keeps only `alone_factor` of its boost."""
    out: dict[tuple[str, str], list[float]] = {}
    for (topic, terr), idx in indexes.items():
        peers = [
            other
            for (o, t), other in indexes.items()
            if t == terr
            and o != topic
            and genres_of.get(o, set()) & genres_of.get(topic, set())
        ]
        adj: list[float] = []
        for h, v in enumerate(idx):
            if v > 1.0 and not any(p[h] > 1.0 for p in peers):
                v = 1 + (v - 1) * alone_factor
            adj.append(v)
        out[(topic, terr)] = adj
    return out


def resolve_method(method: Method, weeks_of_history: int, min_years: int = 2) -> Method:
    if method != "auto":
        return method
    return "seasonal_fade" if weeks_of_history >= YEAR * (min_years + 1) else "fade"


def forecast_series(
    series: list[float],
    steps: int,
    method: Method,
    window_weeks: int = 12,
    alpha: float = 0.5,
    beta: float = 0.3,
    phi: float = 0.8,
    min_season_years: int = 2,
    min_season_lift: float = 1.15,
) -> list[float]:
    """Forecast `steps` weeks after the last value of `series` (oldest first)."""
    if not series:
        return [0.0] * steps
    method = resolve_method(method, len(series), min_season_years)
    n = len(series)
    if method == "seasonal_naive":
        mean = sum(series) / n
        return [
            float(series[n - 1 + h - YEAR]) if n - 1 + h - YEAR >= 0 else mean
            for h in range(1, steps + 1)
        ]
    if method == "seasonal_fade":
        base = forecast_series(series, steps, "fade", phi=phi)
        return [
            min(
                100.0,
                b * season_index(series, n - 1 + h, min_season_years, min_season_lift),
                # (the shared-by-similar-themes rule needs other series: run() applies it)
            )
            for h, b in enumerate(base, 1)
        ]
    if method == "naive":
        return [float(series[-1])] * steps
    if method == "moving_avg":
        recent = series[-window_weeks:]
        return [sum(recent) / len(recent)] * steps
    if method == "fade":
        normal = sum(series) / len(series)
        gap = float(series[-1]) - normal
        return [max(0.0, normal + gap * phi**h) for h in range(1, steps + 1)]
    level = float(series[0])
    trend = float(series[1] - series[0]) if len(series) > 1 else 0.0
    for y in series[1:]:
        previous = level
        level = alpha * y + (1 - alpha) * (level + phi * trend)
        trend = beta * (level - previous) + (1 - beta) * phi * trend
    out: list[float] = []
    damp = 0.0
    for h in range(1, steps + 1):
        damp += phi**h
        out.append(min(100.0, max(0.0, level + damp * trend)))
    return out


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def days_in(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


class ForecastTrends(Block[ForecastTrendsInput, ForecastTrendsOutput]):
    name = "forecast_trends"
    input_model = ForecastTrendsInput
    output_model = ForecastTrendsOutput
    settings_model = ForecastTrendsSettings

    def run(
        self, inputs: ForecastTrendsInput, ctx: BlockContext
    ) -> BlockResult[ForecastTrendsOutput]:
        s = ForecastTrendsSettings.model_validate(ctx.settings)
        latest = monday(inputs.as_of_date)
        series: dict[tuple[str, str], dict[date, float]] = {}
        for r in ctx.store.query(
            "SELECT topic, territory, CAST(week AS DATE) AS week, search_interest "
            f"FROM raw.trends_weekly WHERE CAST(week AS DATE) <= DATE '{latest.isoformat()}'"
        ):
            key = (str(r["topic"]), str(r["territory"]))
            series.setdefault(key, {})[r["week"]] = float(r["search_interest"])
        genres_of: dict[str, set[str]] = {}
        for r in ctx.store.query("SELECT topic, genre FROM raw.topics"):
            genres_of.setdefault(str(r["topic"]), set()).add(str(r["genre"]))
        events = ctx.store.query(
            "SELECT event_id, CAST(date AS DATE) AS date, territory, related_topic FROM raw.events"
        )

        # event lift learned from past events only
        ratios: list[float] = []
        for e in events:
            if e["date"] > inputs.as_of_date:
                continue
            pts = series.get((str(e["related_topic"]), str(e["territory"])), {})
            wk = monday(e["date"])
            before = [
                pts[wk - timedelta(weeks=i)]
                for i in range(1, 13)
                if wk - timedelta(weeks=i) in pts
            ]
            if wk in pts and len(before) == 12 and sum(before) > 0:
                ratios.append(pts[wk] / (sum(before) / 12))
        event_lift = 1.0
        if s.use_events and len(ratios) >= s.min_events_for_lift:
            event_lift = min(s.max_event_lift, max(1.0, sum(ratios) / len(ratios)))

        first = inputs.as_of_date + timedelta(days=s.first_offset_days)
        weeks = [
            (
                k + 1,
                first + timedelta(days=7 * k),
                first + timedelta(days=7 * k + 6),
            )
            for k in range(s.horizon_weeks)
        ]
        future_events = [e for e in events if e["date"] > inputs.as_of_date]
        steps_ahead = [
            max(1, round((start - latest).days / 7)) for _, start, _ in weeks
        ]

        forecasts: list[TrendForecast] = []
        used: set[str] = set()
        horizon = max(steps_ahead)
        moments_at: dict[tuple[str, date], list[MomentIn]] = {}
        for m in inputs.moments:
            moments_at.setdefault((m.territory, m.week_start), []).append(m)
        prepared: dict[tuple[str, str], tuple[list[float], Method, list[float]]] = {}
        seasons: dict[tuple[str, str], list[float]] = {}
        for (topic, terr), pts in sorted(series.items()):
            ordered = [float(pts[w]) for w in sorted(pts)]
            method = resolve_method(s.method, len(ordered), s.min_season_years)
            if method == "seasonal_fade":
                base = forecast_series(ordered, horizon, "fade", phi=s.phi)
                seasons[(topic, terr)] = [
                    season_index(
                        ordered,
                        len(ordered) - 1 + h,
                        s.min_season_years,
                        s.min_season_lift,
                        s.min_season_consistency,
                    )
                    for h in range(1, horizon + 1)
                ]
            else:
                base = forecast_series(
                    ordered, horizon, method, s.window_weeks, s.alpha, s.beta, s.phi,
                    s.min_season_years, s.min_season_lift,
                )  # fmt: skip
            prepared[(topic, terr)] = (ordered, method, base)
        shared = share_seasons(seasons, genres_of, s.alone_season_factor)
        for (topic, terr), (ordered, method, base) in prepared.items():
            used.add(method)
            window = ordered[-s.window_weeks :]
            mean = sum(window) / len(window) if window else 0.0
            season = shared.get((topic, terr))
            for (k, start, end), h in zip(weeks, steps_ahead, strict=True):
                value = base[h - 1]
                drivers: list[str] = []
                if season is not None and season[h - 1] > 1.0:
                    idx = season[h - 1]
                    value *= idx
                    raw = seasons[(topic, terr)][h - 1]
                    drivers.append(
                        f"learned season x{idx:.2f}"
                        + ("" if idx == raw else " (seen in this theme only, halved)")
                    )
                if s.use_events:
                    for e in future_events:
                        if (
                            str(e["related_topic"]) == topic
                            and str(e["territory"]) == terr
                            and start <= e["date"] <= end
                        ):
                            value *= event_lift
                            drivers.append(f"event {e['event_id']} on {e['date']}")
                week_days = {d.strftime("%m-%d") for d in days_in(start, end)}
                tg = genres_of.get(topic, set())
                seasoned = season is not None and season[h - 1] > 1.0
                for m in moments_at.get((terr, start), []):
                    if tg & set(m.boost_genres):
                        if seasoned:
                            drivers.append(f"confirmed by {m.name}: {m.reason}")
                        else:
                            lift = m.lift if m.lift is not None else s.ai_only_lift
                            if m.source == "model":
                                lift = min(lift, s.ai_only_lift)
                            if lift != 1.0:
                                value *= lift
                                drivers.append(
                                    f"moment {m.name} x{lift:.2f}"
                                    + (" (AI only)" if m.source == "model" else "")
                                    + f": {m.reason}"
                                )
                    if m.busy_elsewhere:
                        value *= s.busy_factor
                        drivers.append(f"busy elsewhere: {m.name}: {m.reason}")
                    if tg & set(m.avoid_genres):
                        drivers.append(f"avoid: {m.name}: {m.reason}")
                use_calendar = method not in SEASONAL and not inputs.moments
                for c in s.calendar if use_calendar else []:
                    if c.month_day not in week_days:
                        continue
                    if c.territories and terr not in c.territories:
                        continue
                    if c.genres and not (genres_of.get(topic, set()) & set(c.genres)):
                        continue
                    value *= c.lift
                    drivers.append(f"calendar {c.name} ({c.month_day})")
                value = min(100.0, value)
                forecasts.append(
                    TrendForecast(
                        topic=topic,
                        territory=terr,
                        week=k,
                        week_start=start,
                        week_end=end,
                        predicted_interest=round(value, 2),
                        predicted_uplift=round(value / mean, 4) if mean > 0 else 0.0,
                        current_mean=round(mean, 4),
                        drivers=drivers,
                    )
                )
        hot = len(
            {(f.topic, f.territory) for f in forecasts if f.predicted_uplift >= 1.5}
        )
        summary = (
            f"{'/'.join(sorted(used)) or s.method} forecast for {len(series)} topic/territory pairs over "
            f"{s.horizon_weeks} weeks; event lift {event_lift:.2f} from {len(ratios)} past "
            f"events; {hot} pairs reach uplift 1.5 in some week"
        )
        ctx.note(summary)
        return ctx.result(
            ForecastTrendsOutput(
                forecasts=forecasts,
                event_lift=round(event_lift, 4),
                past_events_used=len(ratios),
                method="/".join(sorted(used)) or s.method,
                summary=summary,
            )
        )
