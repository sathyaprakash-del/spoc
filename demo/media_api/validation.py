"""Public schema validation; never inspect evaluator-only truth."""

import math
import re
from datetime import date, timedelta

GENRES = set(
    [
        "action",
        "animation",
        "comedy",
        "crime",
        "documentary",
        "drama",
        "family",
        "horror",
        "music",
        "sci-fi",
        "war",
        "western",
    ]
)
REGIONS = {
    c: g
    for g, codes in {
        "Europe": "FR DE ES IT NL SE",
        "UK and Ireland": "GB IE",
        "North America": "US CA",
        "Latin America": "MX BR",
        "Asia Pacific": "AU JP",
        "South Asia": "IN",
    }.items()
    for c in codes.split()
}
KEYS = {
    "titles": ["title_id"],
    "contracts": ["contract_id"],
    "title_contracts": ["title_id", "contract_id"],
    "territories": ["territory_code"],
    "rights_queue": ["title_id", "territory"],
    "viewing_monthly": ["title_id", "territory", "month"],
    "topics": ["topic"],
    "trends_weekly": ["topic", "territory", "week"],
    "events": ["event_id"],
    "ad_demand_weekly": ["genre", "territory", "week"],
    "costs": ["key"],
}


class PublicValidation:
    def __init__(self, meta):
        self.titles, self.contracts, self.territories, self.topics = {}, {}, {}, set()
        self.keys = {}
        self.asof = date.fromisoformat(meta["as_of_date"])
        latest = self.asof - timedelta(days=self.asof.weekday())
        self.weeks = {(latest - timedelta(weeks=n)).isoformat() for n in range(52)}
        self.latest_week = latest
        self.trend_weeks: set[str] = set()
        index = self.asof.year * 12 + self.asof.month - 1
        self.months = {
            f"{(index - n) // 12:04d}-{(index - n) % 12 + 1:02d}" for n in range(1, 13)
        }

    @staticmethod
    def number(value, low=0, high=math.inf):
        number = float(value)
        if not math.isfinite(number) or not low <= number <= high:
            raise ValueError("Nonfinite or out-of-range numeric value")
        return number

    def row(self, name, row):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"{name}: row has missing or extra fields")
        key = tuple(row[k] for k in KEYS[name])
        seen = self.keys.setdefault(name, set())
        if key in seen:
            raise ValueError(f"{name}: duplicate key {key}")
        seen.add(key)
        for field in ("title_id",):
            if field in row and name != "titles" and row[field] not in self.titles:
                raise ValueError(f"{name}: unknown title {row[field]}")
        if "territory" in row and row["territory"] not in REGIONS:
            raise ValueError(f"{name}: unknown territory")
        if "genre" in row and row["genre"] not in GENRES:
            raise ValueError(f"{name}: invalid genre")
        if name == "titles":
            if (
                not re.fullmatch(r"T\d{4}", row["title_id"])
                or row["kind"] not in ("film", "episode")
                or row["storage_tier"] not in ("cold", "warm")
            ):
                raise ValueError("Invalid title ID/kind/storage tier")
            self.number(row["year"], 1950, 2025)
            if not row["year"].isdigit():
                raise ValueError("Year must be an integer")
            duration = self.number(
                row["duration_min"],
                80 if row["kind"] == "film" else 22,
                150 if row["kind"] == "film" else 60,
            )
            if (
                not duration.is_integer()
                or not 1 <= len(row["cast"].split("|")) <= 4
                or any(not part.strip() for part in row["cast"].split("|"))
                or not row["synopsis"].strip()
            ):
                raise ValueError("Invalid title duration/cast/synopsis")
            if row["kind"] == "film" and (row["series_id"] or row["episode_no"]):
                raise ValueError("Film must not carry series/episode fields")
            if row["kind"] == "episode" and (
                not re.fullmatch(r"S\d{3}", row["series_id"])
                or not row["episode_no"].isdigit()
                or int(row["episode_no"]) < 1
            ):
                raise ValueError("Invalid episode identity")
            self.titles[row["title_id"]] = row
        elif name == "contracts":
            if (
                not re.fullmatch(r"C\d{4}", row["contract_id"])
                or row["file"] != f"contracts/{row['contract_id']}.md"
            ):
                raise ValueError("Invalid contract ID/path")
            self.contracts[row["contract_id"]] = row
            if not row["rights_holder"].strip():
                raise ValueError("Contract must name its rights holder")
        elif name == "title_contracts" and row["contract_id"] not in self.contracts:
            raise ValueError("Unknown contract link")
        elif name == "territories":
            if REGIONS.get(row["territory_code"]) != row["region"]:
                raise ValueError("Territory/region differs from canonical mapping")
            self.territories[row["territory_code"]] = row["region"]
        elif name == "viewing_monthly":
            if (
                row["month"] not in self.months
                or row["genre"] != self.titles[row["title_id"]]["genre"]
                or not re.fullmatch(r"\d+\.\d", row["viewing_hours"])
            ):
                raise ValueError(
                    "Viewing month, catalogue genre or precision is invalid"
                )
            self.number(row["viewing_hours"])
        elif name == "topics":
            if (
                not row["topic"]
                or "|" in row["topic"]
                or int(row["year_from"]) > int(row["year_to"])
            ):
                raise ValueError("Invalid topic name/year range")
            self.topics.add(row["topic"])
        elif name in ("trends_weekly", "ad_demand_weekly"):
            if name == "trends_weekly":
                # trends may carry more than 52 weeks of history (whole weeks up to as_of)
                wk = date.fromisoformat(row["week"])
                if wk.weekday() != 0 or wk > self.latest_week:
                    raise ValueError("Trend week must be a Monday on or before as_of_date")
                self.trend_weeks.add(row["week"])
            elif row["week"] not in self.weeks:
                raise ValueError("Weekly row outside canonical 52-week window")
            if name == "trends_weekly":
                if (
                    row["topic"] not in self.topics
                    or not row["search_interest"].isdigit()
                ):
                    raise ValueError("Invalid trend topic/integer interest")
                self.number(row["search_interest"], 0, 100)
            else:
                if not all(
                    re.fullmatch(r"\d+\.\d{2}", row[k]) for k in ("fill_rate", "cpm")
                ):
                    raise ValueError("Ad fields require two decimals")
                self.number(row["fill_rate"], 0, 1)
                self.number(row["cpm"])
        elif name == "events":
            if (
                not re.fullmatch(r"E\d{3}", row["event_id"])
                or row["kind"] not in ("award", "anniversary", "sports", "release")
                or row["related_topic"] not in self.topics
            ):
                raise ValueError("Invalid event ID/kind/topic")
            date.fromisoformat(row["date"])
        elif name == "costs":
            self.number(row["value"])

    def finish(self, folder):
        if self.territories != REGIONS:
            raise ValueError("Expected exactly the canonical 15 territories")
        for contract in self.contracts.values():
            if contract["amends"] and (
                contract["amends"] not in self.contracts
                or self.contracts[contract["amends"]]["amends"]
            ):
                raise ValueError("Amendment must target an original contract")
        if (
            not self.weeks <= self.trend_weeks
            or len(self.keys.get("trends_weekly", ()))
            != len(self.topics) * 15 * len(self.trend_weeks)
            or len(self.keys.get("ad_demand_weekly", ())) != len(GENRES) * 15 * 52
        ):
            raise ValueError(
                "Weekly grids must cover every topic/genre, territory and week"
            )
        expected = {
            "impressions_per_viewing_hour",
            "ad_minutes_per_hour",
            "prep_cost_per_hour_cold",
            "prep_cost_per_hour_warm",
            "stream_cost_per_channel_day",
        }
        if {k[0] for k in self.keys.get("costs", ())} != expected:
            raise ValueError("Expected the five canonical cost settings")
        schedules = {}
        for ident, contract in self.contracts.items():
            text = (folder / contract["file"]).read_text(encoding="utf-8")
            sections = re.findall(r"(?m)^## (.+)$", text)
            if (
                not text.startswith("# ")
                or not sections
                or sections[-1] != "Schedule A: Titles"
                or text.count("## Schedule A: Titles") != 1
            ):
                raise ValueError(
                    f"{ident}: canonical headings/final Schedule A required"
                )
            body, schedule = text.split("## Schedule A: Titles", 1)
            if not re.search(r"(?m)^(?:A\d+ )?§\d+\.\d+ ", body):
                raise ValueError(f"{ident}: numbered clause paragraphs required")
            ids = [value.strip() for value in schedule.strip().split(",")]
            linked = {
                title for title, cid in self.keys["title_contracts"] if cid == ident
            }
            if (
                any(not re.fullmatch(r"T\d{4}", value) for value in ids)
                or len(ids) != len(set(ids))
                or set(ids) != linked
            ):
                raise ValueError(f"{ident}: Schedule A must match title_contracts.csv")
            schedules[ident] = set(ids)
        for ident, contract in self.contracts.items():
            if contract["amends"] and schedules[ident] != schedules[contract["amends"]]:
                raise ValueError(
                    f"{ident}: amendment must repeat the original title list"
                )
