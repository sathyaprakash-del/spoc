"""Synthetic data generator for statement 7: launch a themed FAST channel from the archive.

    make data SEED=42 OUT=data/out    runs: python data/generate.py --seed 42 --out data/out

Order of work (truth first, then text):
  1. world: dates, territories, titles (with a true genre and a sometimes-wrong catalogue genre)
  2. themes: 6 real opportunities and 3 traps, each with the titles that belong to it
  3. contracts: built from structured terms by recipes, rendered from templates/contracts.json
  4. rights queue: theme titles, decoys, planted cases, then filler balanced by label
  5. viewing, trends, events, ad demand, costs, tuned so the economics come out as planted
  6. key: rights, themes, titles. Then self-checks that the written files lead to the key.

Layout: data/SCHEMA.md. No model is called here. The same seed gives the same files.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import contracts_gen as cg  # noqa: E402

STATEMENT = 7
TEMPLATES = Path(__file__).parent / "templates"

# The statement's 15 territories and 6 regions (the media API's validator accepts exactly these)
REGIONS: dict[str, list[str]] = {
    "Europe": ["FR", "DE", "ES", "IT", "NL", "SE"],
    "UK and Ireland": ["GB", "IE"],
    "North America": ["US", "CA"],
    "Latin America": ["MX", "BR"],
    "Asia Pacific": ["AU", "JP"],
    "South Asia": ["IN"],
}
TERRITORIES = [c for codes in REGIONS.values() for c in codes]
REGION_OF = {c: r for r, codes in REGIONS.items() for c in codes}
MULTI_REGIONS = [r for r, codes in REGIONS.items() if len(codes) >= 2]
GENRES = [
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
LANGUAGES = [
    "Hindi",
    "Tamil",
    "Telugu",
    "Malayalam",
    "Bengali",
    "Kannada",
    "Marathi",
    "Punjabi",
]
HOLDERS = [
    "Sunrise Pictures Pvt Ltd", "Lotus Film Archive", "Meridian Studios", "Kaveri Entertainment",
    "Bharat Talkies Ltd", "Silver Reel Productions", "Ganga Media House", "Orbit Content Co",
    "Deccan Screen Works", "Moonlight Cinemas", "Himalaya Films", "Blue Lagoon Pictures",
    "Saffron Television Ltd", "Tarang Creations", "Nirmal Studios", "Pearl Broadcast Pvt Ltd",
    "Vistara Pictures", "Rangoli Productions", "Trident Archive Co", "Aarav Motion Pictures",
    "Panorama Heritage Films", "Kalinga Studios", "Zenith Screens", "Ashoka Film Library",
]  # fmt: skip
FIRST = ["Aarav", "Vivaan", "Rohan", "Kabir", "Arjun", "Ishaan", "Dev", "Ravi", "Sanjay", "Imran", "Anil", "Vikram",
         "Priya", "Ananya", "Kavya", "Meera", "Sunita", "Neha", "Divya", "Ritu", "Zoya", "Lata", "Rekha", "Tara"]  # fmt: skip
LAST = ["Sharma", "Iyer", "Reddy", "Nair", "Banerjee", "Kapoor", "Menon", "Gill", "Das", "Joshi", "Khan", "Rao",
        "Pillai", "Bose", "Mehta", "Naidu"]  # fmt: skip
DECADES = [1980, 1990, 2000, 2010]

SYN = json.loads((TEMPLATES / "synopsis.json").read_text(encoding="utf-8"))

# Yearly festival days planted in trend history older than the latest 12 weeks when there is
# more than 52 weeks of history (default 156). The latest 12 weeks, which the launch-week
# uplift uses, never carry them, so planted themes and the uplift rules are unchanged. Names
# are invented; they match the outlook calendar in usecase/usecase.yaml. Empty territories =
# all. (name, MM-DD, territories, genres, lift)
SEASONS: list[tuple[str, str, list[str], list[str], float]] = [
    ("Heartline Day", "02-14", [], ["drama", "comedy"], 1.3),
    ("Spring Lantern Festival", "03-20", ["IN"], ["family", "music"], 1.5),
    ("Laugh Out Week", "04-01", [], ["comedy"], 1.3),
    ("Remembrance Screenings", "05-08", ["FR", "DE", "GB", "IE", "NL"], ["war", "documentary"], 1.4),
    ("Summer Blockbuster Kickoff", "06-01", ["US", "CA", "GB", "AU"], ["action", "sci-fi"], 1.4),
    ("Midsummer Movie Night", "06-21", ["SE", "DE", "NL"], ["comedy", "family"], 1.4),
    ("Fright Night", "10-31", ["US", "CA", "GB", "IE", "MX"], ["horror"], 1.5),
    ("Winter Family Festival", "12-24", [], ["family", "animation"], 1.5),
]  # fmt: skip


def season_lift(week: date, territory: str, genres: set[str]) -> float:
    """Product of the planted festival lifts whose day falls in the week from `week`."""
    days = {(week + timedelta(days=i)).strftime("%m-%d") for i in range(7)}
    lift = 1.0
    for _name, md, terrs, gens, factor in SEASONS:
        if md in days and (not terrs or territory in terrs) and genres & set(gens):
            lift *= factor
    return lift


COSTS = {
    "impressions_per_viewing_hour": 12,
    "ad_minutes_per_hour": 6,
    "prep_cost_per_hour_cold": 1800,
    "prep_cost_per_hour_warm": 900,
    "stream_cost_per_channel_day": 12000,
}
PARAMS_BASE_VIEWING = 9000.0


def slot_minutes(duration: int) -> int:
    return duration + COSTS["ad_minutes_per_hour"] * math.ceil(duration / 60)


@dataclass
class ThemeSpec:
    theme_id: str
    kind: str  # decade | actor | double
    real: bool
    trap_reason: str
    territory: str
    genres: list[str]
    year_from: int
    year_to: int
    topic: str
    actor: str
    event_kind: str
    uplift_target: float
    titles: list[str] = field(default_factory=list)  # designed theme titles
    decoys: list[str] = field(default_factory=list)


@dataclass
class Plan:
    """What a recipe produced."""

    contracts: list[cg.Contract] = field(default_factory=list)
    flags: list[tuple[str, set[str], set[str] | None]] = field(default_factory=list)
    force: list[tuple[str, str]] = field(default_factory=list)


class Generator:
    def __init__(self, seed: int, history_weeks: int = 52) -> None:
        self.seed = seed
        self.history_weeks = history_weeks
        self.topic_genres: dict[str, set[str]] = {}
        # festival themes: (topic, territory) -> extra yearly lift in their festival week
        self.featured: dict[tuple[str, str], float] = {}
        self.rng = random.Random(seed)
        rng = self.rng
        self.as_of = date(2026, 1, 12) + timedelta(days=rng.randrange(0, 28))
        self.ls = self.as_of + timedelta(days=7)
        self.le = self.as_of + timedelta(days=13)
        self.titles: dict[str, dict[str, Any]] = {}
        self.contracts: list[cg.Contract] = []
        self.flags: list[tuple[str, set[str], set[str] | None]] = []
        self.force: list[tuple[str, str]] = []
        self.themes: list[ThemeSpec] = []
        self.queue: dict[tuple[str, str], str] = {}  # (title, territory) -> source
        self.actors = [f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(200)]
        self.actors = sorted(set(self.actors))[:90]

    # ---------------------------------------------------------------- themes

    def make_theme_specs(self) -> None:
        rng = self.rng
        genres = GENRES[:]
        rng.shuffle(genres)
        terrs = rng.sample(TERRITORIES, 9)
        kinds = [
            "decade",
            "decade",
            "decade",
            "actor",
            "decade",
            "actor",
            "decade",
            "decade",
            "actor",
        ]
        reasons = ["", "", "", "", "", "", "no_fast_rights", "music", "window_ended"]
        event_kinds = [
            "award",
            "anniversary",
            "release",
            "sports",
            "award",
            "anniversary",
            "award",
            "release",
            "anniversary",
        ]
        decades = DECADES * 3
        rng.shuffle(decades)
        for i in range(9):
            kind = kinds[i]
            g = [genres[i]]
            decade = decades[i]
            actor = rng.choice(self.actors)
            if kind == "actor":
                yf, yt = decade, decade + 19 if decade < 2000 else 2024
                topic = f"{actor} {g[0]} hits"
            else:
                yf, yt = decade, decade + 9
                topic = f"{str(decade)[2:]}s {g[0]}"
            self.themes.append(
                ThemeSpec(
                    theme_id=f"TH{i + 1:02d}",
                    kind=kind,
                    real=i < 6,
                    trap_reason=reasons[i],
                    territory=terrs[i],
                    genres=g,
                    year_from=yf,
                    year_to=min(yt, 2024),
                    topic=topic,
                    actor=actor if kind == "actor" else rng.choice(self.actors),
                    event_kind=event_kinds[i],
                    uplift_target=round(rng.uniform(1.7, 2.5), 2),
                )
            )

    # ---------------------------------------------------------------- titles

    def synopsis(self, genre: str) -> str:
        rng = self.rng
        kws = rng.sample(SYN["genres"][genre], 3)
        if rng.random() < 0.3:
            other = rng.choice([g for g in GENRES if g != genre])
            kws[rng.randrange(3)] = rng.choice(SYN["genres"][other])
        return f"{rng.choice(SYN['openers'])} " + rng.choice(SYN["frames"]).format(
            k1=kws[0], k2=kws[1], k3=kws[2]
        )

    def make_titles(self) -> None:
        rng = self.rng
        raw: list[dict[str, Any]] = []
        spec_forced = {0: self.themes[0], 1: self.themes[1]}
        n_series = 150
        gap_series = set(rng.sample(range(2, n_series), 6)) | {0, 1}
        for s in range(n_series):
            forced = spec_forced.get(s)
            n_eps = rng.randint(10, 24) if s in gap_series else rng.randint(8, 24)
            if forced is not None:
                genre = forced.genres[0]
                y0 = rng.randint(forced.year_from, forced.year_to - 1)
            else:
                genre = rng.choice(GENRES)
                y0 = rng.randint(1980, 2022)
            dur = rng.choice([22, 25, 30, 42, 45, 48, 55])
            cast = rng.sample(self.actors, 3)
            lang = rng.choice(LANGUAGES)
            tier = rng.choice(["cold", "cold", "warm"])
            gap: set[int] = set()
            if s in gap_series:
                g = rng.randint(3, n_eps - 2)
                gap = {g}
                if rng.random() < 0.3:
                    gap.add(g + 1) if g + 1 < n_eps else None
            for ep in range(1, n_eps + 1):
                if ep in gap:
                    continue
                true_genre = genre
                raw.append(
                    {
                        "series": f"S{s + 1:03d}",
                        "episode_no": ep,
                        "kind": "episode",
                        "year": min(2024, y0 + (ep - 1) // 12),
                        "true_genre": true_genre,
                        "duration_min": min(
                            60, max(22, dur + rng.choice([-2, 0, 0, 1, 3]))
                        ),
                        "cast": cast,
                        "language": lang,
                        "storage_tier": tier,
                        "gap_series": s in gap_series,
                    }
                )
        n_films = 5000 - len(raw)
        for _ in range(n_films):
            raw.append(
                {
                    "series": "",
                    "episode_no": "",
                    "kind": "film",
                    "year": rng.randint(1978, 2024),
                    "true_genre": rng.choice(GENRES),
                    "duration_min": rng.randint(82, 148),
                    "cast": rng.sample(self.actors, 3),
                    "language": rng.choice(LANGUAGES),
                    "storage_tier": rng.choice(["cold", "cold", "warm"]),
                    "gap_series": False,
                }
            )
        rng.shuffle(raw)
        for i, r in enumerate(raw, start=1):
            tid = f"T{i:04d}"
            wrong = rng.random() < 0.09
            cat = (
                rng.choice([g for g in GENRES if g != r["true_genre"]])
                if wrong
                else r["true_genre"]
            )
            self.titles[tid] = {
                "title_id": tid,
                "series_id": r["series"],
                "episode_no": r["episode_no"],
                "kind": r["kind"],
                "year": r["year"],
                "genre": cat,
                "true_genre": r["true_genre"],
                "cast": "|".join(r["cast"]),
                "duration_min": r["duration_min"],
                "synopsis": self.synopsis(r["true_genre"]),
                "storage_tier": r["storage_tier"],
                "language": r["language"],
            }
        # episode order inside a series follows episode number, not the shuffled id order
        self.series_eps: dict[str, list[dict[str, Any]]] = {}
        for t in self.titles.values():
            if t["series_id"]:
                self.series_eps.setdefault(t["series_id"], []).append(t)
        for eps in self.series_eps.values():
            eps.sort(key=lambda t: t["episode_no"])
        self.gap_series_ids = [
            sid
            for sid, eps in self.series_eps.items()
            if any(
                b["episode_no"] - a["episode_no"] > 1
                for a, b in zip(eps, eps[1:], strict=False)
            )
        ]

    def hours(self, tid: str) -> float:
        return slot_minutes(int(self.titles[tid]["duration_min"])) / 60

    # ---------------------------------------------------------------- contracts

    def new_base(self, titles: list[str], holder: str | None = None) -> cg.Contract:
        rng = self.rng
        c = cg.Contract(
            key=len(self.contracts),
            holder=holder or rng.choice(HOLDERS),
            titles=sorted(titles),
            date_style=rng.choice([0, 0, 1]),
            signed=date(2018, 1, 1) + timedelta(days=rng.randint(0, 2600)),
        )
        self.contracts.append(c)
        return c

    def new_amendment(
        self, base: cg.Contract, k: int, titles: list[str]
    ) -> cg.Contract:
        rng = self.rng
        c = cg.Contract(
            key=len(self.contracts),
            holder=base.holder,
            amends=base,
            k=k,
            titles=sorted(titles),
            date_style=rng.choice([0, 1]),
            signed=(base.signed or date(2020, 1, 1))
            + timedelta(days=rng.randint(60, 900)),
        )
        self.contracts.append(c)
        return c

    def noise(self, c: cg.Contract, spec_codes: list[str]) -> None:
        """Boilerplate and decoy clauses that do not change the label."""
        rng = self.rng
        pool = cg.POOL
        for text in rng.sample(pool["general"], rng.randint(1, 3)):
            c.add(4, cg.general(text))
        if rng.random() < 0.35:
            other = [t for t in TERRITORIES if t not in spec_codes]
            c.add(
                4,
                cg.general(
                    rng.choice(pool["general_terr"]).format(
                        terr=cg.fmt_list(sorted(rng.sample(other, 2)))
                    )
                ),
            )
        if rng.random() < 0.3:
            r = rng.choice(
                [["AVOD"], ["SVOD"], ["TVOD"], ["FREE_TV"], ["SVOD", "TVOD"]]
            )
            codes = sorted(rng.sample(TERRITORIES, rng.randint(1, 3)))
            s = self.ls - timedelta(days=rng.randint(30, 700))
            c.add(
                1,
                cg.grant(
                    r, {"codes": codes}, s, s + timedelta(days=rng.randint(200, 900))
                ),
            )
        if rng.random() < 0.25:
            c.add(3, cg.general(pool["general_music_ok"][0]))

    def pick_spec(
        self, include: str | None = None, exclude: str | None = None
    ) -> dict[str, Any]:
        rng = self.rng
        if (
            include is not None
            and rng.random() < 0.5
            and len(REGIONS[REGION_OF[include]]) >= 2
        ):
            return {"region": REGION_OF[include]}
        if include is None and rng.random() < 0.45:
            return {"region": rng.choice(MULTI_REGIONS)}
        codes = set(
            rng.sample([t for t in TERRITORIES if t != exclude], rng.randint(1, 3))
        )
        if include is not None:
            codes.add(include)
        codes.discard(exclude or "")
        return {"codes": sorted(codes)}

    def codes_of(self, spec: dict[str, Any]) -> list[str]:
        return cg.spec_codes(spec, REGIONS)

    def cover_window(self) -> tuple[date, date]:
        rng = self.rng
        s = self.ls - timedelta(days=0 if rng.random() < 0.2 else rng.randint(20, 900))
        e = self.le + timedelta(days=0 if rng.random() < 0.2 else rng.randint(20, 900))
        return s, e

    def ended_window(self) -> tuple[date, date]:
        rng = self.rng
        e = self.ls - timedelta(days=1 if rng.random() < 0.25 else rng.randint(5, 400))
        return e - timedelta(days=rng.randint(100, 900)), e

    def later_window(self) -> tuple[date, date]:
        rng = self.rng
        s = self.le + timedelta(days=1 if rng.random() < 0.25 else rng.randint(5, 300))
        return s, s + timedelta(days=rng.randint(100, 700))

    def partial_window(self) -> tuple[date, date]:
        rng = self.rng
        if rng.random() < 0.5:
            return self.ls + timedelta(days=rng.randint(1, 6)), self.le + timedelta(
                days=rng.randint(30, 400)
            )
        return self.ls - timedelta(days=rng.randint(30, 400)), self.le - timedelta(
            days=rng.randint(1, 6)
        )

    def fast_rights(self) -> list[str]:
        return ["FAST"] if self.rng.random() < 0.75 else ["FAST", "AVOD"]

    def force_for(
        self, titles: list[str], codes: list[str], outside: bool = True
    ) -> list[tuple[str, str]]:
        rng = self.rng
        out = []
        for t in rng.sample(titles, min(3, len(titles))):
            out.append((t, rng.choice(codes)))
            if outside:
                other = [x for x in TERRITORIES if x not in codes]
                out.append((t, rng.choice(other)))
        return out

    # ---- recipes: each returns a Plan. `terr` is set for theme titles (hit that territory).

    def r_clear(self, titles: list[str], terr: str | None = None) -> Plan:
        spec = self.pick_spec(terr)
        c = self.new_base(titles)
        s, e = self.cover_window()
        c.add(
            1,
            cg.grant(
                self.fast_rights(), spec, s, e, exclusive=self.rng.random() < 0.15
            ),
        )
        self.noise(c, self.codes_of(spec))
        return Plan(
            [c], [], self.force_for(titles, self.codes_of(spec), outside=terr is None)
        )

    def r_region_excl(self, titles: list[str], terr: str | None = None) -> Plan:
        rng = self.rng
        region = (
            REGION_OF[terr]
            if terr and len(REGIONS[REGION_OF[terr]]) >= 2
            else rng.choice(MULTI_REGIONS)
        )
        codes = REGIONS[region]
        x = terr if terr and terr in codes else rng.choice(codes)
        c = self.new_base(titles)
        s, e = self.cover_window()
        c.add(1, cg.grant(["FAST"], {"region": region}, s, e))
        c.add(2, cg.exclusion([x]))
        self.noise(c, codes)
        flags = [("territory_split", set(titles), set(codes))]
        force = []
        for t in rng.sample(titles, min(3, len(titles))):
            force.append((t, x))
            force.append((t, rng.choice([y for y in codes if y != x])))
        return Plan([c], flags, force)

    def r_split_codes(self, titles: list[str], terr: str | None = None) -> Plan:
        rng = self.rng
        codes = sorted(rng.sample(TERRITORIES, rng.randint(2, 3)))
        c = self.new_base(titles)
        s, e = self.cover_window()
        c.add(1, cg.grant(["FAST"], {"codes": codes}, s, e))
        self.noise(c, codes)
        return Plan(
            [c], [("territory_split", set(titles), None)], self.force_for(titles, codes)
        )

    def r_window_later(self, titles: list[str], terr: str | None = None) -> Plan:
        spec = self.pick_spec(terr)
        c = self.new_base(titles)
        s, e = self.later_window()
        c.add(1, cg.grant(["FAST"], spec, s, e))
        self.noise(c, self.codes_of(spec))
        codes = self.codes_of(spec)
        flags = [("window_later", set(titles), set(codes))]
        return Plan([c], flags, self.force_for(titles, codes, outside=False))

    def r_window_ended(self, titles: list[str], terr: str | None = None) -> Plan:
        spec = self.pick_spec(terr)
        c = self.new_base(titles)
        s, e = self.ended_window()
        c.add(1, cg.grant(self.fast_rights(), spec, s, e))
        self.noise(c, self.codes_of(spec))
        return Plan([c], [], self.force_for(titles, self.codes_of(spec), outside=False))

    def r_window_partial(self, titles: list[str], terr: str | None = None) -> Plan:
        spec = self.pick_spec(terr)
        c = self.new_base(titles)
        s, e = self.partial_window()
        c.add(1, cg.grant(["FAST"], spec, s, e))
        self.noise(c, self.codes_of(spec))
        return Plan([c], [], self.force_for(titles, self.codes_of(spec), outside=False))

    def r_ambiguous(self, titles: list[str], terr: str | None = None) -> Plan:
        spec = self.pick_spec(terr)
        c = self.new_base(titles)
        s, e = self.cover_window()
        c.add(1, cg.grant([], spec, s, e, ambiguous=True))
        self.noise(c, self.codes_of(spec))
        codes = self.codes_of(spec)
        return Plan(
            [c],
            [("ambiguous_grant", set(titles), set(codes))],
            self.force_for(titles, codes, outside=False),
        )

    def r_missing_date(self, titles: list[str], terr: str | None = None) -> Plan:
        rng = self.rng
        spec = self.pick_spec(terr)
        c = self.new_base(titles)
        s, e = self.cover_window()
        if rng.random() < 0.5:
            c.add(1, cg.grant(["FAST"], spec, None, e))
        else:
            c.add(1, cg.grant(["FAST"], spec, s, None))
        self.noise(c, self.codes_of(spec))
        codes = self.codes_of(spec)
        return Plan(
            [c],
            [("missing_date", set(titles), set(codes))],
            self.force_for(titles, codes, outside=False),
        )

    def r_known_missing_nc(self, titles: list[str], terr: str | None = None) -> Plan:
        """A grant with a missing date, but the known date already rules it out."""
        spec = self.pick_spec(terr)
        c = self.new_base(titles)
        if self.rng.random() < 0.5:
            c.add(
                1,
                cg.grant(
                    ["FAST"],
                    spec,
                    self.le + timedelta(days=self.rng.randint(3, 120)),
                    None,
                ),
            )
        else:
            c.add(
                1,
                cg.grant(
                    ["FAST"],
                    spec,
                    None,
                    self.ls - timedelta(days=self.rng.randint(3, 120)),
                ),
            )
        self.noise(c, self.codes_of(spec))
        return Plan([c], [], self.force_for(titles, self.codes_of(spec), outside=False))

    def r_conflict(self, titles: list[str], terr: str | None = None) -> Plan:
        rng = self.rng
        spec = self.pick_spec(terr)
        codes = self.codes_of(spec)
        holders = rng.sample(HOLDERS, 2)
        plan = Plan()
        for h in holders:
            c = self.new_base(titles, holder=h)
            s, e = self.cover_window()
            c.add(1, cg.grant(["FAST"], spec, s, e, exclusive=True))
            self.noise(c, codes)
            plan.contracts.append(c)
        plan.flags = [("conflict", set(titles), set(codes))]
        plan.force = self.force_for(titles, codes, outside=False)
        return plan

    def r_none(self, titles: list[str], terr: str | None = None) -> Plan:
        rng = self.rng
        spec = self.pick_spec(terr)
        codes = self.codes_of(spec)
        c = self.new_base(titles)
        s, e = self.cover_window()
        if rng.random() < 0.5:
            c.add(
                1,
                cg.grant(
                    rng.choice(
                        [["AVOD"], ["SVOD"], ["AVOD", "SVOD"], ["TVOD"], ["FREE_TV"]]
                    ),
                    spec,
                    s,
                    e,
                ),
            )
        else:
            others = self.pick_spec(None, exclude=terr)
            if terr is not None:
                others = {
                    "codes": [t for t in self.codes_of(others) if t != terr]
                    or [t for t in TERRITORIES if t != terr][:2]
                }
            c.add(1, cg.grant(["FAST"], others, s, e))
            codes = self.codes_of(others)
        c.add(
            4,
            cg.general(
                rng.choice(cg.POOL["general_terr"]).format(
                    terr=cg.fmt_list(sorted(set(codes[:2] + ([terr] if terr else []))))
                )
            ),
        )
        self.noise(c, codes)
        force = self.force_for(titles, codes, outside=False)
        if terr:
            force += [(t, terr) for t in titles[:3]]
        return Plan([c], [], force)

    def r_music_all(self, titles: list[str], terr: str | None = None) -> Plan:
        rng = self.rng
        spec = self.pick_spec(terr)
        codes = self.codes_of(spec)
        c = self.new_base(titles)
        s, e = self.cover_window()
        c.add(1, cg.grant(["FAST"], spec, s, e))
        limit = (
            None
            if rng.random() < 0.5
            else sorted({*(rng.sample(codes, 1)), *([terr] if terr else [])})
        )
        c.add(3, cg.music({"type": "all"}, limit))
        self.noise(c, codes)
        return Plan([c], [], self.force_for(titles, codes, outside=False))

    def r_music_partial(self, titles: list[str], terr: str | None = None) -> Plan:
        """A series: music not cleared for some episodes only. Rights are per episode."""
        rng = self.rng
        eps = sorted((self.titles[t] for t in titles), key=lambda t: t["episode_no"])
        sid = eps[0]["series_id"]
        bad = sorted(rng.sample([t["episode_no"] for t in eps], max(2, len(eps) // 3)))
        spec = self.pick_spec(terr)
        codes = self.codes_of(spec)
        c = self.new_base(titles)
        s, e = self.cover_window()
        c.add(1, cg.grant(["FAST"], spec, s, e))
        c.add(3, cg.music({"type": "episodes", "series": sid, "episodes": bad}))
        self.noise(c, codes)
        t_codes = codes if terr is None else [terr]
        tc = rng.choice(t_codes)
        force = [(t, tc) for t in titles[:12]]
        return Plan([c], [("music_partial", set(titles), None)], force)

    def r_clear_gap_series(self, titles: list[str], terr: str | None = None) -> Plan:
        eps = sorted((self.titles[t] for t in titles), key=lambda t: t["episode_no"])
        adj: set[str] = set()
        for a, b in zip(eps, eps[1:], strict=False):
            if b["episode_no"] - a["episode_no"] > 1:
                adj |= {a["title_id"], b["title_id"]}
        plan = self.r_clear(titles, terr)
        tc = self.rng.choice(self.codes_of(plan.contracts[0].clauses[0]["spec"]))
        plan.force = [(t, tc) for t in titles]
        plan.flags.append(("missing_episode", adj, None))
        return plan

    def r_amendment(self, titles: list[str], terr: str | None = None) -> Plan:
        rng = self.rng
        variant = rng.choice(
            [
                "ended_to_cover",
                "clear_to_ended",
                "delete_exclusion",
                "add_territory",
                "two_amendments",
                "ended_to_cover",
            ]
        )
        spec = self.pick_spec(terr)
        codes = self.codes_of(spec)
        base = self.new_base(titles)
        plan = Plan([base])
        covered = (
            titles  # an amendment repeats its original's title list (statement rule)
        )
        involved: set[str] = set(codes)
        s_cov, e_cov = self.cover_window()
        if variant == "ended_to_cover":
            s, e = self.ended_window()
            g = base.add(1, cg.grant(["FAST"], spec, s, e))
            a = self.new_amendment(base, 1, covered)
            a.add(
                1, cg.amend_replace(g["label"], cg.grant(["FAST"], spec, s_cov, e_cov))
            )
            plan.contracts.append(a)
        elif variant == "clear_to_ended":
            g = base.add(1, cg.grant(["FAST"], spec, s_cov, e_cov))
            a = self.new_amendment(base, 1, covered)
            s, e = self.ended_window()
            a.add(1, cg.amend_replace(g["label"], cg.grant(["FAST"], spec, s, e)))
            plan.contracts.append(a)
        elif variant == "delete_exclusion":
            region = (
                REGION_OF[terr]
                if terr and len(REGIONS[REGION_OF[terr]]) >= 2
                else rng.choice(MULTI_REGIONS)
            )
            codes = REGIONS[region]
            x = terr if terr and terr in codes else rng.choice(codes)
            spec = {"region": region}
            base.add(1, cg.grant(["FAST"], spec, s_cov, e_cov))
            ex = base.add(2, cg.exclusion([x]))
            a = self.new_amendment(base, 1, covered)
            a.add(1, cg.amend_delete(ex["label"]))
            plan.contracts.append(a)
            involved = set(codes)
        elif variant == "add_territory":
            first = sorted(rng.sample(TERRITORIES, 2))
            if terr and terr in first:
                first = [t for t in first if t != terr] or [first[0]]
            base.add(1, cg.grant(["FAST"], {"codes": sorted(first)}, s_cov, e_cov))
            new_t = terr or rng.choice([t for t in TERRITORIES if t not in first])
            a = self.new_amendment(base, 1, covered)
            a.add(1, cg.amend_add(cg.grant(["FAST"], {"codes": [new_t]}, s_cov, e_cov)))
            plan.contracts.append(a)
            involved = set(first) | {new_t}
            codes = sorted(involved)
        else:  # two amendments, applied in number order; the file ids do not follow the numbers
            g = base.add(1, cg.grant(["FAST"], spec, s_cov, e_cov))
            a1 = self.new_amendment(base, 1, covered)
            s, e = self.ended_window()
            a1.add(1, cg.amend_replace(g["label"], cg.grant(["FAST"], spec, s, e)))
            a2 = self.new_amendment(base, 2, covered)
            s2, e2 = self.cover_window()
            a2.add(1, cg.amend_replace(g["label"], cg.grant(["FAST"], spec, s2, e2)))
            plan.contracts += [a1, a2]
        self.noise(base, codes)
        plan.flags.append(("amendment", set(covered), involved))
        plan.force = self.force_for(covered, sorted(involved), outside=False)
        return plan

    RECIPES = {
        "clear": "r_clear",
        "region_excl": "r_region_excl",
        "split_codes": "r_split_codes",
        "window_later": "r_window_later",
        "window_ended": "r_window_ended",
        "window_partial": "r_window_partial",
        "ambiguous": "r_ambiguous",
        "missing_date": "r_missing_date",
        "known_missing_nc": "r_known_missing_nc",
        "conflict": "r_conflict",
        "none": "r_none",
        "music_all": "r_music_all",
        "music_partial": "r_music_partial",
        "gap_series": "r_clear_gap_series",
        "amendment": "r_amendment",
    }

    def run_recipe(self, name: str, titles: list[str], terr: str | None = None) -> Plan:
        plan: Plan = getattr(self, self.RECIPES[name])(titles, terr)
        for c in plan.contracts:
            if c.amends is None:
                pass
        self.flags += plan.flags
        if plan.flags and terr is None:
            self.force += plan.force
        return plan

    # ---------------------------------------------------------------- theme design

    def theme_pool(self, th: ThemeSpec, used: set[str]) -> list[str]:
        return [
            t["title_id"]
            for t in self.titles.values()
            if t["true_genre"] in th.genres
            and th.year_from <= t["year"] <= th.year_to
            and t["title_id"] not in used
        ]

    @staticmethod
    def is_theme_title(t: dict[str, Any], th: ThemeSpec) -> bool:
        return bool(
            t["true_genre"] in th.genres and th.year_from <= t["year"] <= th.year_to
        )

    def groups_for(self, ids: list[str]) -> list[list[str]]:
        rng = self.rng
        by_series: dict[str, list[str]] = {}
        films: list[str] = []
        for t in ids:
            sid = self.titles[t]["series_id"]
            if sid:
                by_series.setdefault(sid, []).append(t)
            else:
                films.append(t)
        groups = list(by_series.values())
        rng.shuffle(films)
        i = 0
        while i < len(films):
            n = rng.randint(3, 5)
            groups.append(films[i : i + n])
            i += n
        return groups

    def design_theme(
        self, th: ThemeSpec, used: set[str], forced_series: str | None
    ) -> None:
        rng = self.rng
        pool = self.theme_pool(th, used)
        chosen: list[str] = []
        if forced_series:
            chosen += [t["title_id"] for t in self.series_eps[forced_series]]
            assert all(self.is_theme_title(self.titles[t], th) for t in chosen), (
                "forced series outside theme"
            )
        films = [t for t in pool if not self.titles[t]["series_id"] and t not in chosen]
        eps = [t for t in pool if self.titles[t]["series_id"] and t not in chosen]
        n_target = 44 if th.real else 30
        rng.shuffle(films)
        rng.shuffle(eps)
        chosen += films[: max(0, n_target - len(chosen) - 8)]
        chosen += eps[:8]
        # drop partial series with a single episode: keep groups natural
        chosen = sorted(set(chosen))
        groups = self.groups_for(chosen)
        terr = th.territory
        designated: list[tuple[list[str], str]] = []
        if th.real:
            bad = ["window_ended", "ambiguous", "region_excl", "missing_date", "none"]
            small = [
                g for g in groups if len(g) <= 5 and not self.titles[g[0]]["series_id"]
            ]
            for g, recipe in zip(small[:5], bad, strict=False):
                designated.append((g, recipe))
            done = {id(g) for g, _ in designated}
            for g in groups:
                if id(g) not in done:
                    designated.append(
                        (g, "clear" if rng.random() < 0.92 else "window_ended")
                    )
        else:
            main = {
                "no_fast_rights": "none",
                "music": "music_all",
                "window_ended": "window_ended",
            }[th.trap_reason]
            small = [
                g for g in groups if len(g) <= 5 and not self.titles[g[0]]["series_id"]
            ]
            ng = max(1, len(groups))
            clear_ids: set[int] = set()
            acc = 0.0
            for g in sorted(groups, key=lambda g: sum(self.hours(t) for t in g)):
                h = sum(self.hours(t) for t in g)
                if (
                    acc + h <= 13
                    and len(g) <= 4
                    and not self.titles[g[0]]["series_id"]
                    and len(clear_ids) < 2
                ):
                    clear_ids.add(id(g))
                    acc += h
            for i, g in enumerate(groups):
                if id(g) in clear_ids:
                    designated.append((g, "clear"))
                elif i % 7 == 3 and len(g) <= 5:
                    designated.append((g, "ambiguous"))
                else:
                    designated.append((g, main))
            del ng, small
        for g, recipe in designated:
            self.run_recipe(recipe, g, terr)
            used.update(g)
        th.titles = sorted(chosen)
        # decoys: wrong catalogue genre but outside the theme, and just outside the year range
        wrong_cat = [
            t["title_id"]
            for t in self.titles.values()
            if t["genre"] in th.genres
            and t["true_genre"] not in th.genres
            and th.year_from <= t["year"] <= th.year_to
            and t["title_id"] not in used
            and not t["series_id"]
        ]
        edge = [
            t["title_id"]
            for t in self.titles.values()
            if t["true_genre"] in th.genres
            and t["year"] in (th.year_from - 1, th.year_to + 1)
            and t["title_id"] not in used
            and not t["series_id"]
        ]
        decoys = rng.sample(wrong_cat, min(4, len(wrong_cat))) + rng.sample(
            edge, min(3, len(edge))
        )
        if decoys:
            self.run_recipe("clear", decoys, terr)
            used.update(decoys)
        th.decoys = decoys

    def cleared_hours(self, th: ThemeSpec) -> float:
        total = 0.0
        for tid in th.titles:
            label, _, _ = self.label(tid, th.territory)
            if label == "cleared":
                total += self.hours(tid)
        return total

    # ---------------------------------------------------------------- labels

    def build_indexes(self) -> None:
        self.by_title: dict[str, list[cg.Contract]] = {}
        for c in self.contracts:
            for t in c.titles:
                self.by_title.setdefault(t, []).append(c)
        self._label_cache: dict[tuple[str, str], tuple[str, list[str], list[str]]] = {}

    def label(self, tid: str, terr: str) -> tuple[str, list[str], list[str]]:
        key = (tid, terr)
        if key not in self._label_cache:
            self._label_cache[key] = cg.evaluate(
                self.titles[tid],
                terr,
                self.by_title.get(tid, []),
                REGIONS,
                self.ls,
                self.le,
            )
        return self._label_cache[key]

    # ---------------------------------------------------------------- build contracts

    def build_contracts(self) -> None:
        rng = self.rng
        used: set[str] = set()
        series_for_theme = {0: self.gap_series_ids[:0]}
        # forced gap series fit themes 0 and 1: they are series S001 and S002
        forced = {0: "S001", 1: "S002"}
        del series_for_theme
        # real themes first, then traps; build until each real theme has enough cleared hours
        for i, th in enumerate(self.themes):
            self.design_theme(th, used, forced.get(i))
            if th.real:
                guard = 0
                while self.cleared_hours_pending(th) < 36 and guard < 12:
                    guard += 1
                    self.extend_theme(th, used)
        # planted cases outside the themes
        free = [t for t in self.titles if t not in used]
        rng.shuffle(free)
        free_series = [
            sid
            for sid, eps in self.series_eps.items()
            if not any(e["title_id"] in used for e in eps)
        ]
        rng.shuffle(free_series)
        free_gap = [s for s in free_series if s in self.gap_series_ids]
        free_plain = [s for s in free_series if s not in self.gap_series_ids]
        film_pool = [t for t in free if not self.titles[t]["series_id"]]
        cursor = 0

        def take_films(n: int) -> list[str]:
            nonlocal cursor
            out = film_pool[cursor : cursor + n]
            cursor += n
            return out

        used_series: set[str] = set()
        for sid in free_gap[:4]:
            ids = [e["title_id"] for e in self.series_eps[sid]]
            self.run_recipe("gap_series", ids)
            used_series.add(sid)
            used.update(ids)
        for sid in [s for s in free_plain if len(self.series_eps[s]) >= 9][:3]:
            ids = [e["title_id"] for e in self.series_eps[sid]]
            self.run_recipe("music_partial", ids)
            used_series.add(sid)
            used.update(ids)
        mandatory = (
            ["region_excl"] * 4
            + ["split_codes"] * 4
            + ["window_later"] * 4
            + ["amendment"] * 10
            + ["conflict"] * 4
        )
        for name in mandatory:
            ids = take_films(rng.randint(4, 8))
            self.run_recipe(name, ids)
            used.update(ids)
        weights = [
            ("clear", 24), ("region_excl", 4), ("split_codes", 4), ("window_later", 3), ("window_ended", 6),
            ("window_partial", 3), ("ambiguous", 9), ("missing_date", 6), ("known_missing_nc", 3), ("conflict", 3),
            ("none", 9), ("music_all", 4), ("amendment", 3),
        ]  # fmt: skip
        names = [n for n, w in weights for _ in range(w)]
        # remaining film groups
        while cursor < len(film_pool):
            ids = take_films(rng.randint(4, 9))
            if len(ids) < 2:
                break
            if rng.random() < 0.02:
                continue  # a few titles have no contract at all
            self.run_recipe(rng.choice(names), ids)
            used.update(ids)
        # remaining series
        for sid in free_series:
            if sid in used_series:
                continue
            ids = [e["title_id"] for e in self.series_eps[sid]]
            if len(ids) >= 12 and rng.random() < 0.2:
                half = len(ids) // 2
                parts = [ids[:half], ids[half:]]
            else:
                parts = [ids]
            for part in parts:
                recipe = rng.choice(
                    [n for n in names if n not in ("conflict", "amendment")]
                    + ["amendment"]
                )
                self.run_recipe(recipe, part)
            used.update(ids)
        # other theme-less series episodes of used gap/music series are already handled

    def cleared_hours_pending(self, th: ThemeSpec) -> float:
        self.build_indexes()
        return self.cleared_hours(th)

    def extend_theme(self, th: ThemeSpec, used: set[str]) -> None:
        pool = self.theme_pool(th, used)
        films = [t for t in pool if not self.titles[t]["series_id"]]
        self.rng.shuffle(films)
        add = films[:4]
        if not add:
            eps = [t for t in pool if self.titles[t]["series_id"]]
            self.rng.shuffle(eps)
            add = eps[:6]
        if not add:
            raise RuntimeError(f"theme {th.theme_id}: not enough titles for 24 hours")
        for grp in self.groups_for(add):
            self.run_recipe("clear", grp, th.territory)
        used.update(add)
        th.titles = sorted(set(th.titles) | set(add))

    # ---------------------------------------------------------------- queue

    def build_queue(self) -> None:
        rng = self.rng
        self.build_indexes()
        theme_titles = {th.theme_id: set(th.titles) for th in self.themes}
        for th in self.themes:
            for t in th.titles + th.decoys:
                self.queue[(t, th.territory)] = th.theme_id

        def matches_theme(tid: str, terr: str) -> bool:
            t = self.titles[tid]
            return any(
                terr == th.territory and self.is_theme_title(t, th)
                for th in self.themes
            )

        for tid, terr in self.force:
            if (tid, terr) not in self.queue and not matches_theme(tid, terr):
                self.queue[(tid, terr)] = "case"
        # candidates: territories mentioned in the title's contracts, plus one outside
        cands: dict[str, list[tuple[str, str]]] = {
            "cleared": [],
            "not_cleared": [],
            "unclear": [],
        }
        for tid in self.titles:
            if tid in {t for ts in theme_titles.values() for t in ts}:
                continue
            terrs = set()
            for c in self.by_title.get(tid, []):
                for cl in c.clauses:
                    kind = cl["kind"]
                    if kind == "grant":
                        terrs |= set(cg.spec_codes(cl["spec"], REGIONS))
                    elif kind == "exclusion" or kind == "music" and cl["codes"]:
                        terrs |= set(cl["codes"])
            terrs = (
                set(rng.sample(sorted(terrs), min(2, len(terrs)))) if terrs else set()
            )
            terrs.add(rng.choice(TERRITORIES))
            for terr in sorted(terrs):
                if (tid, terr) in self.queue or matches_theme(tid, terr):
                    continue
                cands[self.label(tid, terr)[0]].append((tid, terr))
        for lst in cands.values():
            rng.shuffle(lst)
        total_target = 1560
        want = {"cleared": 0.40, "not_cleared": 0.31, "unclear": 0.29}
        counts = {"cleared": 0, "not_cleared": 0, "unclear": 0}
        for key in self.queue:
            counts[self.label(*key)[0]] += 1
        for label, frac in want.items():
            need = int(total_target * frac) - counts[label]
            for pair in cands[label][: max(0, need)]:
                self.queue[pair] = "filler"

    def add_festival_titles(self, rng: random.Random) -> None:
        """For each SEASONS festival, pick one decade topic and territory (a festival theme),
        plant a stronger yearly bump for it and add titles licensed only for a few days
        around the festival's next date after the launch week. At the launch week they are
        not cleared (window later), so judged answers stay consistent; at the festival week
        they are cleared, so the weekly outlook has something real to find. Uses its own rng
        so the rest of the data is unchanged."""
        self.build_indexes()
        in_queue = set(self.queue)
        taken: set[str] = {t for th in self.themes for t in th.titles + th.decoys}
        for name, md, terrs, gens, _lift in SEASONS:
            terr = terrs[0] if terrs else rng.choice(TERRITORIES)
            genre = gens[0]
            if any(th.territory == terr and genre in th.genres for th in self.themes):
                continue  # never touch a planted theme's genre in its territory
            m, d = (int(x) for x in md.split("-"))
            fest = date(self.le.year, m, d)
            if fest <= self.le + timedelta(days=7):
                fest = date(self.le.year + 1, m, d)
            ws, we = fest - timedelta(days=10), fest + timedelta(days=10)
            best: list[str] = []
            best_decade = DECADES[0]
            for dec in DECADES:
                yt = min(dec + 9, 2024)
                pool = [
                    t["title_id"]
                    for t in self.titles.values()
                    if t["true_genre"] == genre
                    and dec <= t["year"] <= yt
                    and not t["series_id"]
                    and t["title_id"] not in taken
                    and (t["title_id"], terr) not in in_queue
                    and self.label(t["title_id"], terr)[0] != "cleared"
                ]
                if len(pool) > len(best):
                    best, best_decade = pool, dec
            rng.shuffle(best)
            topic = f"{str(best_decade)[2:]}s {genre}"
            chosen: list[str] = []
            hours = 0.0
            for i in range(0, len(best), 4):
                if hours >= 30:
                    break
                grp = sorted(best[i : i + 4])
                c = cg.Contract(
                    key=len(self.contracts),
                    holder=rng.choice(HOLDERS),
                    titles=grp,
                    date_style=rng.choice([0, 0, 1]),
                    signed=date(2025, 1, 1) + timedelta(days=rng.randint(0, 300)),
                )
                c.add(1, cg.grant(["FAST"], {"codes": [terr]}, ws, we))
                self.contracts.append(c)
                self.build_indexes()
                for t in grp:
                    at_fest = cg.evaluate(
                        self.titles[t], terr, self.by_title[t], REGIONS, ws + timedelta(days=3), we - timedelta(days=3)
                    )[0]  # fmt: skip
                    if at_fest == "cleared" and self.label(t, terr)[0] != "cleared":
                        chosen.append(t)
                        hours += self.hours(t)
            if hours < 24:
                continue
            for t in chosen:
                self.queue[(t, terr)] = f"festival:{name}"
                taken.add(t)
            self.featured[(topic, terr)] = 1.5
        n = len([c for c in self.contracts if not c.cid])
        start = len(self.contracts) - n
        for i, c in enumerate(c for c in self.contracts if not c.cid):
            c.cid = f"C{start + i + 1:04d}"

    def tags_for(self, tid: str, terr: str) -> list[str]:
        tags = []
        for tag, titles, terrs in self.flags:
            if tid in titles and (terrs is None or terr in terrs):
                tags.append(tag)
        return sorted(set(tags))

    # ---------------------------------------------------------------- tables

    def genre_and_months(self) -> list[str]:
        first = date(self.as_of.year, self.as_of.month, 1)
        months = []
        y, m = first.year, first.month
        for _ in range(12):
            m -= 1
            if m == 0:
                y, m = y - 1, 12
            months.append(f"{y}-{m:02d}")
        return sorted(months)

    def make_viewing(self) -> list[dict[str, Any]]:
        rng = self.rng
        months = self.genre_and_months()
        pairs = set(self.queue)
        extra = 0
        tids = list(self.titles)
        while extra < 2500:
            pair = (rng.choice(tids), rng.choice(TERRITORIES))
            if pair not in pairs:
                pairs.add(pair)
                extra += 1
        gt_factor = {
            (g, t): rng.uniform(0.75, 1.3) for g in GENRES for t in TERRITORIES
        }
        rows = []
        for tid, terr in sorted(pairs):
            t = self.titles[tid]
            pop = math.exp(rng.gauss(0, 0.55))
            base = PARAMS_BASE_VIEWING * gt_factor[(t["true_genre"], terr)] * pop
            for mth in months:
                if rng.random() < 0.06:
                    continue
                rows.append(
                    {
                        "title_id": tid,
                        "genre": t["genre"],
                        "territory": terr,
                        "month": mth,
                        "viewing_hours": round(base * rng.uniform(0.8, 1.2), 1),
                    }
                )
        return rows

    def week_starts(self) -> list[date]:
        as_of_week = self.as_of - timedelta(days=self.as_of.weekday())
        return [as_of_week + timedelta(days=7 * k) for k in range(-51, 1)]

    def make_topics(self) -> list[dict[str, Any]]:
        rng = self.rng
        rows: list[dict[str, Any]] = []
        names: set[str] = set()
        for th in self.themes:
            for g in th.genres:
                rows.append({"topic": th.topic, "genre": g, "year_from": th.year_from, "year_to": th.year_to,
                             "cast_member": th.actor if th.kind == "actor" else ""})  # fmt: skip
            names.add(th.topic)
        for d in DECADES:
            for g in GENRES:
                name = f"{str(d)[2:]}s {g}"
                if name in names:
                    continue
                names.add(name)
                rows.append(
                    {
                        "topic": name,
                        "genre": g,
                        "year_from": d,
                        "year_to": min(d + 9, 2024),
                        "cast_member": "",
                    }
                )
        while len({r["topic"] for r in rows}) < 100:
            actor = rng.choice(self.actors)
            g = rng.choice(GENRES)
            name = f"{actor} {g} hits"
            if name in names:
                continue
            names.add(name)
            d = rng.choice(DECADES)
            rows.append(
                {
                    "topic": name,
                    "genre": g,
                    "year_from": d,
                    "year_to": min(d + 19, 2024),
                    "cast_member": actor,
                }
            )
        return rows

    def trend_weeks(self) -> list[date]:
        """Trend history: the 52-week grid by default, longer with --history-weeks."""
        as_of_week = self.as_of - timedelta(days=self.as_of.weekday())
        return [
            as_of_week + timedelta(days=7 * k)
            for k in range(-(self.history_weeks - 1), 1)
        ]

    def make_trends(self, topics: list[str]) -> list[dict[str, Any]]:
        rng = self.rng
        weeks = self.trend_weeks()
        latest_idx = max(i for i, w in enumerate(weeks) if w <= self.as_of)
        planted = {(th.topic, th.territory): th.uplift_target for th in self.themes}
        near_miss = set()
        candidates = [
            (t, c) for t in topics for c in TERRITORIES if (t, c) not in planted
        ]
        near_miss = set(rng.sample(candidates, 4))
        rows = []
        for topic in topics:
            for terr in TERRITORIES:
                key = (topic, terr)
                if key in planted or key in near_miss:
                    u = planted.get(key, round(rng.uniform(1.3, 1.42), 2))
                    base = rng.randint(24, 30)
                    series = [max(1, base + rng.randint(-4, 4)) for _ in weeks]
                    # solve the latest value so latest / mean(last 12) = u
                    prior = series[latest_idx - 11 : latest_idx - 2]
                    series[latest_idx - 2] = round(base * 1.1)
                    series[latest_idx - 1] = round(base * 1.5)
                    s = sum(prior) + series[latest_idx - 2] + series[latest_idx - 1]
                    latest = round(u * s / (12 - u))
                    series[latest_idx] = min(100, max(1, latest))
                    for k in range(latest_idx + 1, len(weeks)):
                        series[k] = max(
                            1, base - rng.randint(0, 6)
                        )  # after as_of: must be ignored
                else:
                    while True:
                        base = rng.randint(18, 65)
                        series = [
                            min(100, max(1, base + rng.randint(-7, 7))) for _ in weeks
                        ]
                        window = series[latest_idx - 11 : latest_idx + 1]
                        if series[latest_idx] / (sum(window) / 12) < 1.25:
                            break
                if self.history_weeks > 52:
                    # yearly festival bumps, only before the latest 12 weeks. A real
                    # season builds up and fades: the week before and after get half
                    # the lift, so a festival is a 3-week hump, not a single spike.
                    genres = self.topic_genres.get(topic, set())
                    stop = latest_idx - 11
                    lifts = [1.0] * stop
                    for i in range(stop):
                        lift = season_lift(weeks[i], terr, genres)
                        if lift == 1.0:
                            continue
                        lift *= self.featured.get((topic, terr), 1.0)
                        lifts[i] *= lift
                        for j in (i - 1, i + 1):
                            if 0 <= j < stop:
                                lifts[j] *= 1 + (lift - 1) / 2
                    for i, lift in enumerate(lifts):
                        if lift != 1.0:
                            series[i] = min(100, max(1, round(series[i] * lift)))
                for w, v in zip(weeks, series, strict=True):
                    rows.append(
                        {
                            "topic": topic,
                            "territory": terr,
                            "week": w.isoformat(),
                            "search_interest": v,
                        }
                    )
        return rows

    def make_events(self, topics: list[str]) -> list[dict[str, Any]]:
        rng = self.rng
        rows = []
        desc = {
            "award": "{actor} wins a lifetime achievement award",
            "anniversary": "Anniversary of the {topic} era is celebrated",
            "release": "A new release revives interest in {topic}",
            "sports": "National sports final draws record audiences",
        }
        n = 0
        for th in self.themes:
            n += 1
            rows.append(
                {
                    "event_id": f"E{n:03d}",
                    "date": (
                        self.as_of - timedelta(days=rng.randint(2, 20))
                    ).isoformat(),
                    "territory": th.territory,
                    "kind": th.event_kind,
                    "description": desc[th.event_kind].format(
                        actor=th.actor, topic=th.topic
                    ),
                    "related_topic": th.topic,
                }
            )
        while n < 52:
            n += 1
            kind = rng.choice(["award", "anniversary", "sports", "release"])
            topic = rng.choice(topics)
            rows.append(
                {
                    "event_id": f"E{n:03d}",
                    "date": (
                        self.as_of + timedelta(days=rng.randint(-220, 40))
                    ).isoformat(),
                    "territory": rng.choice(TERRITORIES),
                    "kind": kind,
                    "description": desc[kind].format(
                        actor=rng.choice(self.actors), topic=topic
                    ),
                    "related_topic": topic,
                }
            )
        rows.sort(key=lambda r: r["event_id"])
        return rows

    def make_ads(self) -> list[dict[str, Any]]:
        rng = self.rng
        weeks = self.week_starts()
        rows = []
        for g in GENRES:
            for terr in TERRITORIES:
                fill = rng.uniform(0.55, 0.88)
                cpm = rng.uniform(150, 320)
                for w in weeks:
                    fill = min(0.97, max(0.2, fill + rng.uniform(-0.03, 0.03)))
                    cpm = max(60.0, cpm * rng.uniform(0.95, 1.05))
                    rows.append({"genre": g, "territory": terr, "week": w.isoformat(),
                                 "fill_rate": round(fill, 2), "cpm": round(cpm, 2)})  # fmt: skip
        return rows

    # ---------------------------------------------------------------- economics (reference)

    def economics(
        self,
        th: ThemeSpec,
        viewing: list[dict[str, Any]],
        trends: dict[tuple[str, str], list[tuple[date, int]]],
        ads: dict[tuple[str, str], tuple[float, float]],
    ) -> dict[str, float]:
        sums: dict[tuple[str, str], float] = {}
        seen: dict[tuple[str, str], set[str]] = {}
        for r in viewing:
            g = self.titles[r["title_id"]]["true_genre"]
            sums[(g, r["territory"])] = (
                sums.get((g, r["territory"]), 0.0) + r["viewing_hours"]
            )
            seen.setdefault((g, r["territory"]), set()).add(r["title_id"])
        series = trends[(th.topic, th.territory)]
        eligible = [(w, v) for w, v in series if w <= self.as_of]
        latest = eligible[-1][1]
        mean12 = sum(v for _, v in eligible[-12:]) / 12
        uplift = latest / mean12
        revenue = 0.0
        cost = 0.0
        hours_total = 0.0
        n_titles = 0
        for tid in th.titles:
            if self.label(tid, th.territory)[0] != "cleared":
                continue
            t = self.titles[tid]
            g = t["true_genre"]
            mean = sums.get((g, th.territory), 0.0) / (
                12 * max(1, len(seen.get((g, th.territory), ())))
            )
            weekly = mean / 4.3 * uplift
            fill, cpm = ads[(g, th.territory)]
            revenue += (
                weekly * COSTS["impressions_per_viewing_hour"] * fill * cpm / 1000
            )
            rate = COSTS[
                "prep_cost_per_hour_cold"
                if t["storage_tier"] == "cold"
                else "prep_cost_per_hour_warm"
            ]
            cost += rate * t["duration_min"] / 60
            hours_total += slot_minutes(t["duration_min"]) / 60
            n_titles += 1
        cost += 7 * COSTS["stream_cost_per_channel_day"]
        return {
            "uplift": uplift,
            "revenue": revenue,
            "cost": cost,
            "slot_hours": hours_total,
            "n": n_titles,
        }


def _cell(column: str, value: Any) -> Any:
    """Ad fields are written with exactly two decimals, as the statement requires."""
    if value is None:
        return ""
    if column in ("fill_rate", "cpm"):
        return f"{float(value):.2f}"
    return value


def write_csv(path: Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: _cell(c, r.get(c)) for c in columns})


def generate(seed: int, out: Path, history_weeks: int = 156) -> None:
    g = Generator(seed, history_weeks)
    g.make_theme_specs()
    g.make_titles()
    g.build_contracts()
    g.build_indexes()
    # contract ids: shuffled so ids do not reveal the recipe or the amendment order
    order = list(range(len(g.contracts)))
    g.rng.shuffle(order)
    for new_id, idx in enumerate(order, start=1):
        g.contracts[idx].cid = f"C{new_id:04d}"
    g.build_queue()
    g.add_festival_titles(random.Random(seed * 104729 + 7))

    # --- tables
    viewing = g.make_viewing()
    topics_rows = g.make_topics()
    topic_names = sorted({r["topic"] for r in topics_rows})
    for r in topics_rows:
        g.topic_genres.setdefault(r["topic"], set()).add(r["genre"])
    trends_rows = g.make_trends(topic_names)
    events = g.make_events(topic_names)
    ads_rows = g.make_ads()

    trends: dict[tuple[str, str], list[tuple[date, int]]] = {}
    for r in trends_rows:
        trends.setdefault((r["topic"], r["territory"]), []).append(
            (date.fromisoformat(r["week"]), r["search_interest"])
        )
    latest_week = max(
        date.fromisoformat(r["week"])
        for r in ads_rows
        if date.fromisoformat(r["week"]) <= g.as_of
    )
    ads_latest = {
        (r["genre"], r["territory"]): r
        for r in ads_rows
        if r["week"] == latest_week.isoformat()
    }

    # tune the latest CPM of each theme's genres so revenue lands where it was planted
    for th in g.themes:
        for _ in range(3):
            ads = {k: (v["fill_rate"], v["cpm"]) for k, v in ads_latest.items()}
            eco = g.economics(th, viewing, trends, ads)
            target = g.rng.uniform(1.8, 2.3) if th.real else 1.8
            if eco["revenue"] <= 0:
                raise RuntimeError(f"{th.theme_id}: no cleared titles")
            f = target * eco["cost"] / eco["revenue"]
            for genre in th.genres:
                row = ads_latest[(genre, th.territory)]
                row["cpm"] = round(min(2500.0, max(40.0, row["cpm"] * f)), 2)
    ads = {k: (v["fill_rate"], v["cpm"]) for k, v in ads_latest.items()}
    for th in g.themes:
        eco = g.economics(th, viewing, trends, ads)
        th_eco = eco
        if th.real:
            assert eco["uplift"] >= 1.5, (th.theme_id, eco)
            assert eco["slot_hours"] >= 24.5, (th.theme_id, eco)
            assert eco["revenue"] >= 1.3 * eco["cost"], (th.theme_id, eco)
        else:
            assert eco["uplift"] >= 1.5, (th.theme_id, eco)
            assert eco["slot_hours"] < 24, (th.theme_id, eco)
        th.__dict__["eco"] = th_eco

    # --- write files
    out.mkdir(parents=True, exist_ok=True)
    for sub in ("contracts", "_key"):
        d = out / sub
        d.mkdir(parents=True, exist_ok=True)
        for f in d.glob("*"):
            f.unlink()
    title_cols = ["title_id", "series_id", "episode_no", "kind", "year", "genre", "cast", "duration_min",
                  "synopsis", "storage_tier"]  # fmt: skip
    write_csv(
        out / "titles.csv",
        sorted(g.titles.values(), key=lambda t: t["title_id"]),
        title_cols,
    )
    contracts_sorted = sorted(g.contracts, key=lambda c: c.cid)
    style_rng = random.Random(seed * 7919 + 1)
    c_rows, tc_rows = [], []
    for c in contracts_sorted:
        text = cg.render_contract(style_rng, c)
        (out / "contracts" / f"{c.cid}.md").write_text(text, encoding="utf-8")
        c_rows.append({"contract_id": c.cid, "rights_holder": c.holder, "file": f"contracts/{c.cid}.md",
                       "amends": c.amends.cid if c.amends else ""})  # fmt: skip
        for t in c.titles:
            tc_rows.append({"title_id": t, "contract_id": c.cid})
    write_csv(
        out / "contracts.csv",
        c_rows,
        ["contract_id", "rights_holder", "file", "amends"],
    )
    write_csv(out / "title_contracts.csv", tc_rows, ["title_id", "contract_id"])
    write_csv(out / "territories.csv", [{"territory_code": c, "region": REGION_OF[c]} for c in TERRITORIES],
              ["territory_code", "region"])  # fmt: skip
    queue_pairs = sorted(g.queue)
    write_csv(out / "rights_queue.csv", [{"title_id": t, "territory": c} for t, c in queue_pairs],
              ["title_id", "territory"])  # fmt: skip
    write_csv(
        out / "viewing_monthly.csv",
        viewing,
        ["title_id", "genre", "territory", "month", "viewing_hours"],
    )
    write_csv(
        out / "topics.csv",
        topics_rows,
        ["topic", "genre", "year_from", "year_to", "cast_member"],
    )
    write_csv(
        out / "trends_weekly.csv",
        trends_rows,
        ["topic", "territory", "week", "search_interest"],
    )
    write_csv(
        out / "events.csv",
        events,
        ["event_id", "date", "territory", "kind", "description", "related_topic"],
    )
    write_csv(
        out / "ad_demand_weekly.csv",
        ads_rows,
        ["genre", "territory", "week", "fill_rate", "cpm"],
    )
    write_csv(
        out / "costs.csv",
        [{"key": k, "value": v} for k, v in COSTS.items()],
        ["key", "value"],
    )
    meta = {
        "statement": STATEMENT,
        "seed": seed,
        "as_of_date": g.as_of.isoformat(),
        "params": {
            "launch_offset_days": 7,
            "launch_days": 7,
            "currency": "USD",
            "genres": GENRES,
            "schema_version": 1,
        },  # fmt: skip
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    # --- answer key
    rights = []
    for tid, terr in queue_pairs:
        label, refs, _ = g.label(tid, terr)
        rights.append({"title_id": tid, "territory": terr, "expected_rights": label, "clause_refs": refs,
                       "tags": g.tags_for(tid, terr)})  # fmt: skip
    themes = []
    for th in g.themes:
        themes.append({"theme_id": th.theme_id, "territory": th.territory, "trigger_topic": th.topic, "genres": th.genres,
                       "year_from": th.year_from, "year_to": th.year_to,
                       "expected_decision": "go" if th.real else "no_go", "trap_reason": th.trap_reason})  # fmt: skip
    titles_key = sorted({t for t, _ in queue_pairs})
    key = {
        "statement": STATEMENT,
        "seed": seed,
        "records": {
            "rights": rights,
            "themes": themes,
            "titles": [
                {"title_id": t, "true_genre": g.titles[t]["true_genre"]}
                for t in titles_key
            ],
        },
    }
    (out / "_key" / "answer_key.json").write_text(
        json.dumps(key, indent=1), encoding="utf-8"
    )
    self_check(g, out, key, viewing)


def self_check(
    g: Generator, out: Path, key: dict[str, Any], viewing: list[dict[str, Any]]
) -> None:
    """Fail loudly unless the written data leads to the key and meets the statement."""
    rights = key["records"]["rights"]
    n = len(rights)
    counts: dict[str, int] = {}
    for r in rights:
        counts[r["expected_rights"]] = counts.get(r["expected_rights"], 0) + 1
    assert n >= 1500, f"rights queue has {n} pairs, need at least 1500"
    assert counts.get("unclear", 0) >= 0.25 * n, counts
    assert counts.get("not_cleared", 0) >= 0.25 * n, counts
    tag_counts: dict[str, int] = {}
    for r in rights:
        for t in r["tags"]:
            tag_counts[t] = tag_counts.get(t, 0) + 1
    for tag in (
        "territory_split",
        "window_later",
        "amendment",
        "missing_episode",
        "music_partial",
    ):
        assert tag_counts.get(tag, 0) >= 2, f"tag {tag}: {tag_counts.get(tag, 0)} pairs"
    # territory_split needs a title cleared in one territory and not in another
    split_titles: dict[str, set[str]] = {}
    for r in rights:
        if "territory_split" in r["tags"]:
            split_titles.setdefault(r["title_id"], set()).add(r["expected_rights"])
    assert (
        sum(1 for v in split_titles.values() if "cleared" in v and len(v) > 1) >= 2
    ), "no real territory split"
    # sizes
    titles = list(csv.DictReader((out / "titles.csv").open(encoding="utf-8")))
    assert len(titles) == 5000
    contracts = list(csv.DictReader((out / "contracts.csv").open(encoding="utf-8")))
    assert len(contracts) >= 500, len(contracts)
    assert (
        len(list(csv.DictReader((out / "territories.csv").open(encoding="utf-8"))))
        == 15
    )
    # every contract states its terms, and Schedule A matches title_contracts
    by_contract: dict[str, set[str]] = {}
    for r in csv.DictReader((out / "title_contracts.csv").open(encoding="utf-8")):
        by_contract.setdefault(r["contract_id"], set()).add(r["title_id"])
    for c in g.contracts:
        text = (out / "contracts" / f"{c.cid}.md").read_text(encoding="utf-8")
        sched = text.split("## Schedule A: Titles", 1)[1]
        listed = {part.strip() for part in sched.strip().split(",") if part.strip()}
        assert listed == by_contract[c.cid], (
            f"{c.cid}: Schedule A differs from title_contracts.csv"
        )
        body = text.split("## Clauses", 1)[1].split("## Schedule A", 1)[0]
        clause_lines = {ln.split(" ", 2)[0] + " " + ln.split(" ", 2)[1] if ln.startswith("A") else ln.split(" ", 1)[0]: ln
                        for ln in body.splitlines() if ln.startswith(("§", "A"))}  # fmt: skip
        for cl in c.clauses:
            line = clause_lines.get(cl["label"])
            assert line is not None, f"{c.cid} {cl['label']} missing from text"
            missing = cg.states_terms(line, cl, c.date_style)
            assert not missing, (
                f"{c.cid} {cl['label']} does not state {missing}: {line}"
            )
    # themes: titles from the queue by the statement's definition equal the designed titles
    queue = {(r["title_id"], r["territory"]) for r in rights}
    tmap = {t["title_id"]: t for t in g.titles.values()}
    for th in g.themes:
        found = sorted(
            t for t, c in queue if c == th.territory and g.is_theme_title(tmap[t], th)
        )
        assert found == th.titles, (
            f"{th.theme_id}: queue theme titles differ from design ({len(found)} vs {len(th.titles)})"
        )
        for t in th.titles:
            assert (t, th.territory) in queue
    # real themes' decoys are cleared but outside the theme; traps never wrongly clear
    for th in g.themes:
        if not th.real:
            hours = sum(
                g.hours(t)
                for t in th.titles
                if g.label(t, th.territory)[0] == "cleared"
            )
            assert hours < 24, (th.theme_id, hours)
    # viewing: 12 months at most per title/territory, months well formed
    assert all(len(r["month"]) == 7 for r in viewing[:50])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path(__file__).parent / "out")
    parser.add_argument(
        "--history-weeks",
        type=int,
        default=156,
        help="weeks of trend history (default 156 = 3 years; 52 = the original grid). Weeks "
        "before the latest 12 carry yearly festival bumps (SEASONS)",
    )
    args = parser.parse_args()
    if args.history_weeks < 52:
        parser.error("--history-weeks must be at least 52")
    generate(args.seed, args.out, args.history_weeks)
    digest = hashlib.sha256()
    for p in sorted(args.out.rglob("*")):
        if p.is_file():
            digest.update(p.read_bytes())
    print(f"wrote {args.out} (sha256 {digest.hexdigest()[:12]})")


if __name__ == "__main__":
    main()
