"""outlook_weeks: the one-week channel slots after the launch week, and which of them make
up next month and next quarter.

The launch week starts `first_offset_days` after as_of_date (the judged week). Outlook week k
(k = 1..26) starts k x 7 days after it and runs 7 days, both ends included. Calendar windows:

  next month    the calendar month after the launch week's month (launch in Feb -> March)
  next quarter  the calendar quarter after the launch week's quarter (Feb -> April-June)

A week belongs to a window when it starts inside it. 26 weeks always reach the end of next
quarter (the farthest case, a launch on 1 January, ends on 30 June). Each week's start and
end are separate output fields so a use case can hand them to a rights step per week.
"""

from __future__ import annotations

from datetime import date, timedelta

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult

WEEKS = 26


class OutlookWeeksInput(BaseModel):
    as_of_date: date


class OutlookWeek(BaseModel):
    week: int
    start: date
    end: date
    in_month: bool
    in_quarter: bool


class OutlookWeeksOutput(BaseModel):
    weeks: list[OutlookWeek]
    launch_start: date
    month_start: date
    month_end: date
    month_label: str
    quarter_start: date
    quarter_end: date
    quarter_label: str
    w01_start: date
    w01_end: date
    w02_start: date
    w02_end: date
    w03_start: date
    w03_end: date
    w04_start: date
    w04_end: date
    w05_start: date
    w05_end: date
    w06_start: date
    w06_end: date
    w07_start: date
    w07_end: date
    w08_start: date
    w08_end: date
    w09_start: date
    w09_end: date
    w10_start: date
    w10_end: date
    w11_start: date
    w11_end: date
    w12_start: date
    w12_end: date
    w13_start: date
    w13_end: date
    w14_start: date
    w14_end: date
    w15_start: date
    w15_end: date
    w16_start: date
    w16_end: date
    w17_start: date
    w17_end: date
    w18_start: date
    w18_end: date
    w19_start: date
    w19_end: date
    w20_start: date
    w20_end: date
    w21_start: date
    w21_end: date
    w22_start: date
    w22_end: date
    w23_start: date
    w23_end: date
    w24_start: date
    w24_end: date
    w25_start: date
    w25_end: date
    w26_start: date
    w26_end: date
    summary: str


class OutlookWeeksSettings(BaseModel):
    first_offset_days: int = Field(default=7, ge=0)
    week_days: int = Field(default=7, ge=1)


def add_months(d: date, n: int) -> date:
    """First day of the month n months after d's month."""
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


def windows(launch_start: date) -> tuple[date, date, date, date]:
    """(month_start, month_end, quarter_start, quarter_end) after the launch week's month."""
    month_start = add_months(launch_start, 1)
    month_end = add_months(launch_start, 2) - timedelta(days=1)
    q_first = date(launch_start.year, 3 * ((launch_start.month - 1) // 3) + 1, 1)
    quarter_start = add_months(q_first, 3)
    quarter_end = add_months(q_first, 6) - timedelta(days=1)
    return month_start, month_end, quarter_start, quarter_end


def week_dates(
    as_of: date, first_offset_days: int = 7, week_days: int = 7
) -> list[OutlookWeek]:
    """The 26 weeks after the launch week, with their month and quarter membership."""
    launch = as_of + timedelta(days=first_offset_days)
    ms, me, qs, qe = windows(launch)
    out = []
    for k in range(1, WEEKS + 1):
        start = launch + timedelta(days=7 * k)
        out.append(
            OutlookWeek(
                week=k,
                start=start,
                end=start + timedelta(days=week_days - 1),
                in_month=ms <= start <= me,
                in_quarter=qs <= start <= qe,
            )
        )
    return out


class OutlookWeeks(Block[OutlookWeeksInput, OutlookWeeksOutput]):
    name = "outlook_weeks"
    input_model = OutlookWeeksInput
    output_model = OutlookWeeksOutput
    settings_model = OutlookWeeksSettings

    def run(
        self, inputs: OutlookWeeksInput, ctx: BlockContext
    ) -> BlockResult[OutlookWeeksOutput]:
        s = OutlookWeeksSettings.model_validate(ctx.settings)
        launch = inputs.as_of_date + timedelta(days=s.first_offset_days)
        ms, me, qs, qe = windows(launch)
        weeks = week_dates(inputs.as_of_date, s.first_offset_days, s.week_days)
        fields: dict[str, date] = {}
        for w in weeks:
            fields[f"w{w.week:02d}_start"] = w.start
            fields[f"w{w.week:02d}_end"] = w.end
        month_label = ms.strftime("%B %Y")
        quarter_label = f"{qs.strftime('%B')}-{qe.strftime('%B %Y')}"
        in_m = [w.week for w in weeks if w.in_month]
        in_q = [w.week for w in weeks if w.in_quarter]
        summary = (
            f"launch week starts {launch}; next month {month_label} = weeks "
            f"{in_m[0]}-{in_m[-1]}; next quarter {quarter_label} = weeks {in_q[0]}-{in_q[-1]}"
        )
        ctx.note(summary)
        return ctx.result(
            OutlookWeeksOutput.model_validate(
                {
                    "weeks": weeks,
                    "launch_start": launch,
                    "month_start": ms,
                    "month_end": me,
                    "month_label": month_label,
                    "quarter_start": qs,
                    "quarter_end": qe,
                    "quarter_label": quarter_label,
                    **fields,
                    "summary": summary,
                }
            )
        )
