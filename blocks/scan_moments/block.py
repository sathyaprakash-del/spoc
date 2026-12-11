"""scan_moments: what is happening in each territory in each outlook week.

For every territory and outlook week, list the moments that change what people watch:
festivals and religious days, public holidays and long weekends, school holidays, big sports
events, award shows and film events, cultural days, remembrance days, seasons and weather,
elections and major news.

Each moment says which genres it lifts, which genres to avoid that week, whether it pulls
viewers away (a big final, an election) and why, in one plain sentence. It never says how
big the effect is: forecast_trends measures that from the trend history.

Source, per territory:
  model     with `use_model` on and a model configured, one call per territory covers all
            weeks (capped by `max_model_calls`). Replies must follow a fixed schema; genres
            outside the archive's genre list and weeks outside the outlook are dropped.
  calendar  otherwise, or when a call fails: the `calendar` setting (recurring month-days),
            so the use case still runs offline with the same result every time.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult
from contract.model import ModelError

Kind = Literal[
    "festival",
    "holiday",
    "school_holiday",
    "sports",
    "awards",
    "cultural",
    "remembrance",
    "season",
    "election",
    "other",
]


class WeekIn(BaseModel):
    week: int
    start: date
    end: date


class CalendarDay(BaseModel):
    name: str
    month_day: str = Field(pattern=r"^\d{2}-\d{2}$")
    territories: list[str] = []
    genres: list[str] = []
    avoid_genres: list[str] = []
    kind: Kind = "festival"
    lift: float = Field(default=1.0, gt=0)


class ScanMomentsInput(BaseModel):
    weeks: list[WeekIn]


class Moment(BaseModel):
    territory: str
    week: int
    week_start: date
    week_end: date
    name: str
    kind: str
    boost_genres: list[str]
    avoid_genres: list[str]
    busy_elsewhere: bool
    reason: str
    source: Literal["model", "calendar"]
    lift: float | None = None


class ScanMomentsOutput(BaseModel):
    moments: list[Moment]
    territories_by_model: int
    territories_by_calendar: int
    model_calls: int
    summary: str


class ScanMomentsSettings(BaseModel):
    use_model: bool = False
    max_model_calls: int = Field(default=15, ge=0)
    calendar: list[CalendarDay] = Field(default_factory=list)


class _Moment(BaseModel):
    week: int
    name: str
    kind: Kind = "other"
    boost_genres: list[str] = []
    avoid_genres: list[str] = []
    busy_elsewhere: bool = False
    reason: str = ""


class _Reply(BaseModel):
    moments: list[_Moment]


SYSTEM = (
    "You plan themed film channels. For one country and a list of weeks, name the moments "
    "that change what people watch that week: festivals and religious days, public holidays "
    "and long weekends, school holidays, big sports events, award shows and film events, "
    "cultural days, remembrance days, seasons and weather, elections and major news. Only "
    "list moments you are confident fall in that exact week. For each, give the genres it "
    "lifts and the genres that would be inappropriate that week, only from the allowed "
    "list; set busy_elsewhere when it pulls viewers away from film channels; and give one "
    "plain sentence as the reason. Do not estimate how big the effect is. Weeks with "
    "nothing notable are left out."
)


def days_in(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


class ScanMoments(Block[ScanMomentsInput, ScanMomentsOutput]):
    name = "scan_moments"
    input_model = ScanMomentsInput
    output_model = ScanMomentsOutput
    settings_model = ScanMomentsSettings

    def run(
        self, inputs: ScanMomentsInput, ctx: BlockContext
    ) -> BlockResult[ScanMomentsOutput]:
        s = ScanMomentsSettings.model_validate(ctx.settings)
        territories = sorted(
            {
                str(r["territory_code"])
                for r in ctx.store.query("SELECT territory_code FROM raw.territories")
            }
        )
        genres = sorted(
            {str(r["genre"]) for r in ctx.store.query("SELECT genre FROM raw.topics")}
        )
        weeks = {w.week: w for w in inputs.weeks}

        moments: list[Moment] = []
        calls = 0
        by_model = 0
        can_ask = s.use_model and ctx.model is not None
        if s.use_model and ctx.model is None:
            ctx.note("use_model is on but no model is configured: using the calendar")
        for terr in territories:
            found: list[Moment] | None = None
            if can_ask and calls < s.max_model_calls:
                calls += 1
                found = self._ask(terr, weeks, genres, ctx)
            if found is None:
                found = self._calendar(terr, weeks, s.calendar)
            else:
                by_model += 1
            moments.extend(found)

        moments.sort(key=lambda m: (m.territory, m.week, m.name))
        summary = (
            f"{len(moments)} moments over {len(weeks)} weeks in {len(territories)} "
            f"territories ({by_model} by model in {calls} calls, "
            f"{len(territories) - by_model} from the calendar)"
        )
        ctx.note(summary)
        return ctx.result(
            ScanMomentsOutput(
                moments=moments,
                territories_by_model=by_model,
                territories_by_calendar=len(territories) - by_model,
                model_calls=calls,
                summary=summary,
            )
        )

    @staticmethod
    def _calendar(
        terr: str, weeks: dict[int, WeekIn], calendar: list[CalendarDay]
    ) -> list[Moment]:
        out: list[Moment] = []
        for w in weeks.values():
            days = {d.strftime("%m-%d") for d in days_in(w.start, w.end)}
            for c in calendar:
                if c.month_day not in days or (
                    c.territories and terr not in c.territories
                ):
                    continue
                out.append(
                    Moment(
                        territory=terr,
                        week=w.week,
                        week_start=w.start,
                        week_end=w.end,
                        name=c.name,
                        kind=c.kind,
                        boost_genres=c.genres,
                        avoid_genres=c.avoid_genres,
                        busy_elsewhere=False,
                        reason=f"{c.name} falls this week (calendar setting)",
                        source="calendar",
                        lift=c.lift,
                    )
                )
        return out

    @staticmethod
    def _ask(
        terr: str, weeks: dict[int, WeekIn], genres: list[str], ctx: BlockContext
    ) -> list[Moment] | None:
        assert ctx.model is not None
        lines = "\n".join(
            f"week {w.week}: {w.start} to {w.end}"
            for w in sorted(weeks.values(), key=lambda w: w.week)
        )
        try:
            reply = ctx.model.complete(
                [
                    {"role": "system", "content": SYSTEM},
                    {
                        "role": "user",
                        "content": f"Country code: {terr}\nAllowed genres: {', '.join(genres)}\n"
                        f"Weeks:\n{lines}",
                    },
                ],
                schema=_Reply,
                max_tokens=4000,
                purpose=f"moments in {terr}",
            )
        except ModelError as exc:
            ctx.note(f"model stopped for {terr}: {exc}; using the calendar")
            return None
        allowed = set(genres)
        out: list[Moment] = []
        for m in reply.parsed.moments:
            w = weeks.get(m.week)
            if w is None or not m.name.strip():
                continue
            out.append(
                Moment(
                    territory=terr,
                    week=w.week,
                    week_start=w.start,
                    week_end=w.end,
                    name=m.name.strip(),
                    kind=m.kind,
                    boost_genres=sorted(set(m.boost_genres) & allowed),
                    avoid_genres=sorted(set(m.avoid_genres) & allowed),
                    busy_elsewhere=m.busy_elsewhere,
                    reason=m.reason.strip() or m.name.strip(),
                    source="model",
                )
            )
        return out
