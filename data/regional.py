"""Dummy regional catalogue: invented Indian films and dramas, with their rights data, as CSV lists.

    make regional-data                     # data/out/constant/regional/
    uv run python data/regional.py --seed 42 --out data/out/constant/regional --as-of 2026-12-06

Everything here is invented: titles, cast, companies and contracts. One territory (India, IN). Language and
state are attributes of each title and each right. The lists are meant to be read first; a later step turns
them into the 11 canonical files (titles.csv, contracts.csv, ...) in the old format.

Files (data/out/constant/regional/):
    titles_regional.csv      films and dramas (a drama is a series with episodes)
    rights_holders.csv       the invented rights holders and where they are from
    contract_scope.csv       one row per contract: languages, states, media, window, FAST allowed, notes
    title_rights_scope.csv   which contract covers which title, for which language and states
    _key/expected_rights.csv the answer for each title (never read by the pipeline)

Same seed, same files.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any

TEMPLATES = Path(__file__).parent / "templates" / "synopsis.json"
SYN = json.loads(TEMPLATES.read_text(encoding="utf-8"))

# language code -> (name, share of titles, [(state, weight)])
LANGUAGES: dict[str, tuple[str, float, list[tuple[str, float]]]] = {
    "ta": ("Tamil", 0.28, [("IN-TN", 0.9), ("IN-PY", 0.1)]),
    "te": ("Telugu", 0.28, [("IN-AP", 0.5), ("IN-TG", 0.5)]),
    "ml": ("Malayalam", 0.14, [("IN-KL", 1.0)]),
    "kn": ("Kannada", 0.14, [("IN-KA", 1.0)]),
    "hi": ("Hindi", 0.16, [("IN-MH", 0.6), ("IN-UP", 0.2), ("IN-DL", 0.2)]),
}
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
YEAR_FROM, YEAR_TO = 1992, 2010  # the archive covers these release years only
GENRE_WEIGHTS = [10, 1, 14, 8, 2, 28, 10, 5, 8, 3, 3, 1]

# invented title words: (roman, native script) per language. The native text is illustrative.
WORDS: dict[str, list[tuple[str, str]]] = {
    "ta": [("Nilavu", "நிலவு"), ("Kadal", "கடல்"), ("Mazhai", "மழை"), ("Veeran", "வீரன்"), ("Kaadhal", "காதல்"), ("Oor", "ஊர்"), ("Thangam", "தங்கம்"), ("Rani", "ராணி"), ("Nanban", "நண்பன்"), ("Vetri", "வெற்றி"), ("Iravu", "இரவு"), ("Pookkal", "பூக்கள்"), ("Raja", "ராஜா"), ("Kalyanam", "கல்யாணம்"), ("Amma", "அம்மா"), ("Vaanam", "வானம்")],
    "te": [("Chandrudu", "చంద్రుడు"), ("Samudram", "సముద్రం"), ("Varsham", "వర్షం"), ("Veerudu", "వీరుడు"), ("Prema", "ప్రేమ"), ("Ooru", "ఊరు"), ("Bangaram", "బంగారం"), ("Rani", "రాణి"), ("Snehitudu", "స్నేహితుడు"), ("Vijayam", "విజయం"), ("Ratri", "రాత్రి"), ("Puvvulu", "పువ్వులు"), ("Raju", "రాజు"), ("Pelli", "పెళ్లి"), ("Amma", "అమ్మ"), ("Aakasam", "ఆకాశం")],
    "ml": [("Chandran", "ചന്ദ്രൻ"), ("Kadal", "കടൽ"), ("Mazha", "മഴ"), ("Veeran", "വീരൻ"), ("Pranayam", "പ്രണയം"), ("Nadu", "നാട്"), ("Swarnam", "സ്വർണം"), ("Rani", "റാണി"), ("Suhruthu", "സുഹൃത്ത്"), ("Vijayam", "വിജയം"), ("Rathri", "രാത്രി"), ("Pookkal", "പൂക്കൾ"), ("Rajavu", "രാജാവ്"), ("Vivaham", "വിവാഹം"), ("Amma", "അമ്മ"), ("Aakasham", "ആകാശം")],
    "kn": [("Chandra", "ಚಂದ್ರ"), ("Samudra", "ಸಮುದ್ರ"), ("Male", "ಮಳೆ"), ("Veera", "ವೀರ"), ("Preethi", "ಪ್ರೀತಿ"), ("Ooru", "ಊರು"), ("Chinna", "ಚಿನ್ನ"), ("Rani", "ರಾಣಿ"), ("Geleya", "ಗೆಳೆಯ"), ("Vijaya", "ವಿಜಯ"), ("Ratri", "ರಾತ್ರಿ"), ("Hoogalu", "ಹೂಗಳು"), ("Raja", "ರಾಜ"), ("Maduve", "ಮದುವೆ"), ("Amma", "ಅಮ್ಮ"), ("Aakasha", "ಆಕಾಶ")],
    "hi": [("Chand", "चाँद"), ("Sagar", "सागर"), ("Barish", "बारिश"), ("Veer", "वीर"), ("Pyaar", "प्यार"), ("Gaon", "गाँव"), ("Sona", "सोना"), ("Rani", "रानी"), ("Dost", "दोस्त"), ("Jeet", "जीत"), ("Raat", "रात"), ("Phool", "फूल"), ("Raja", "राजा"), ("Shaadi", "शादी"), ("Maa", "माँ"), ("Aasmaan", "आसमान")],
}  # fmt: skip
FIRST = {
    "ta": ["Arul", "Bharath", "Chelvan", "Dinesh", "Ezhil", "Gokul", "Hari", "Ilan", "Kavin", "Mani", "Nithin", "Parthi", "Anitha", "Bavya", "Deepa", "Gayathri", "Janani", "Kalai", "Lakshmi", "Meena"],
    "te": ["Aditya", "Bhanu", "Charan", "Dheeraj", "Eswar", "Gopal", "Harsha", "Jagan", "Kiran", "Naveen", "Pranav", "Ravi", "Anusha", "Bhavana", "Divya", "Geetha", "Harini", "Jyothi", "Kavya", "Lavanya"],
    "ml": ["Anoop", "Biju", "Dileep", "Febin", "Gireesh", "Haridas", "Jithin", "Kannan", "Manu", "Nikhil", "Renjith", "Sanal", "Anjana", "Bindu", "Divya", "Gopika", "Indu", "Maya", "Neethu", "Remya"],
    "kn": ["Abhi", "Basavaraj", "Chandan", "Darshan", "Ganesh", "Harish", "Kiran", "Manjunath", "Naveen", "Prakash", "Raghu", "Suresh", "Akshata", "Bhavya", "Chaitra", "Divya", "Kavitha", "Meghana", "Pallavi", "Shruthi"],
    "hi": ["Aman", "Bharat", "Chirag", "Deepak", "Gaurav", "Harsh", "Jatin", "Kunal", "Manish", "Nitin", "Rohit", "Sameer", "Aarti", "Bhavna", "Disha", "Garima", "Isha", "Kriti", "Neha", "Pooja"],
}  # fmt: skip
LAST = {
    "ta": ["Murugan", "Selvam", "Rajan", "Kumaran", "Pandian", "Velu", "Annamalai", "Chozhan", "Maran", "Thirumal"],
    "te": ["Raju", "Naidu", "Varma", "Chowdary", "Goud", "Murthy", "Sastry", "Prasad", "Babu", "Rao"],
    "ml": ["Nair", "Menon", "Pillai", "Kurup", "Varma", "Panicker", "Warrier", "Thampi", "Mathew", "George"],
    "kn": ["Gowda", "Shetty", "Hegde", "Bhat", "Naik", "Patil", "Kamath", "Rao", "Shenoy", "Murthy"],
    "hi": ["Sharma", "Verma", "Mishra", "Tiwari", "Chauhan", "Saxena", "Kapoor", "Malhotra", "Joshi", "Bansal"],
}  # fmt: skip
HOLDER_PREFIX = [
    "Kaveri",
    "Godavari",
    "Nilgiri",
    "Sahyadri",
    "Marina",
    "Vaigai",
    "Krishna",
    "Tungabhadra",
    "Malabar",
    "Charminar",
    "Coromandel",
    "Deccan",
    "Western Ghats",
    "Bay Side",
]
HOLDER_SUFFIX = [
    "Frames",
    "Reels",
    "Talkies",
    "Studios",
    "Picture House",
    "Screens",
    "Visuals",
    "Film Works",
]
STATES_BY_LANGUAGE = {
    "ta": ["IN-TN", "IN-PY"],
    "te": ["IN-AP", "IN-TG"],
    "ml": ["IN-KL"],
    "kn": ["IN-KA"],
    "hi": ["IN-MH", "IN-UP", "IN-DL"],
}
ALL_STATES = [
    "IN-TN",
    "IN-PY",
    "IN-AP",
    "IN-TG",
    "IN-KL",
    "IN-KA",
    "IN-MH",
    "IN-UP",
    "IN-DL",
]

# how contracts are spread over the cases the pipeline has to get right
CASES = [
    ("clear", 0.37), ("worded_oddly", 0.03), ("ended", 0.10), ("later", 0.08), ("state_limited", 0.14), ("language_limited", 0.06),
    ("ott_exclusive", 0.08), ("missing_date", 0.05), ("amended", 0.05), ("conflict", 0.04),
]  # fmt: skip


def pick(rng: random.Random, options: list[tuple[str, float]]) -> str:
    return rng.choices([o for o, _ in options], weights=[w for _, w in options])[0]


def write(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


# Words a keyword classifier has not seen for each genre: a person (or a model) still knows the genre.
RARE = {
    "action": [
        "a daredevil dash across rooftops",
        "a fistfight on a moving train",
        "a hostage standoff at dawn",
    ],
    "comedy": [
        "a wedding where nothing goes to plan",
        "mistaken identities at a sleepy lodge",
        "a prank that outgrows the village",
    ],
    "crime": [
        "a smuggling ring under a harbour",
        "an inspector tailing a forger",
        "a heist planned in a tea shop",
    ],
    "documentary": [
        "archive footage and elders recalling the old days",
        "a camera following a river from source to sea",
        "interviews with weavers and their guild",
    ],
    "drama": [
        "a family torn over an inheritance",
        "a teacher facing a hard choice",
        "two sisters and an unspoken grudge",
    ],
    "family": [
        "children and a stray calf finding a home",
        "a grandmother teaching festival recipes",
        "cousins on a summer holiday",
    ],
    "horror": [
        "a haunted well that whispers at night",
        "a shadow in an empty school",
        "a curse tied to an old mansion",
    ],
    "music": [
        "a street singer chasing a studio break",
        "a veena prodigy before the big concert",
        "a band rehearsing in a tin shed",
    ],
    "animation": [
        "a talking sparrow and a paper kite",
        "a clay elephant who learns to fly",
        "a cartoon monsoon and its puddle kingdom",
    ],
    "sci-fi": [
        "a lone engineer repairing a failing orbital station",
        "a time loop inside a lift",
        "androids learning to dream",
    ],
    "war": [
        "a platoon holding a mountain pass",
        "letters from the frontline trenches",
        "a medic crossing enemy lines",
    ],
    "western": [
        "a lone rider entering a dusty frontier town",
        "a showdown at the water tower",
        "outlaws and a stagecoach",
    ],
}
RARE_SHARE = 0.04


def synopsis(rng: random.Random, genre: str) -> str:
    if rng.random() < RARE_SHARE:
        picks = rng.sample(RARE[genre], 2)
        return f"{rng.choice(SYN['openers'])} {picks[0]} and {picks[1]}.".replace(
            ",", ""
        )
    kws = rng.sample(SYN["genres"][genre], 3)
    text = f"{rng.choice(SYN['openers'])} " + rng.choice(SYN["frames"]).format(
        k1=kws[0], k2=kws[1], k3=kws[2]
    )
    return text.replace(", ", " - ").replace(
        ",", ""
    )  # no commas: DuckDB's CSV detection is happier without quoted fields


def make_titles(
    rng: random.Random, n_films: int, n_dramas: int
) -> list[dict[str, Any]]:
    """Films first, then dramas: a drama is one series with several episodes."""
    langs = list(LANGUAGES)
    shares = [LANGUAGES[k][1] for k in langs]
    used: dict[str, set[str]] = {k: set() for k in LANGUAGES}
    rows: list[dict[str, Any]] = []

    def name(lang: str) -> tuple[str, str]:
        """Two words; when the pairs of this language are used up, a sequel number is added ("Rani Veera 2")."""
        for part in [""] + [f" {n}" for n in range(2, 10)]:
            for _ in range(60):
                picked = rng.sample(WORDS[lang], 2)
                roman = " ".join(w[0] for w in picked) + part
                if roman not in used[lang]:
                    used[lang].add(roman)
                    return roman, " ".join(w[1] for w in picked) + part
        raise RuntimeError(f"no unused title left for {lang}")

    def cast(lang: str) -> str:
        names = {
            f"{rng.choice(FIRST[lang])} {rng.choice(LAST[lang])}"
            for _ in range(rng.randint(1, 4))
        }
        return "|".join(sorted(names))

    for _ in range(n_films):
        lang = rng.choices(langs, weights=shares)[0]
        roman, native = name(lang)
        genre = rng.choices(GENRES, weights=GENRE_WEIGHTS)[0]
        rows.append({
            "kind": "film", "series_id": "", "episode_no": "", "title": roman, "title_native": native, "language": lang,
            "production_state": pick(rng, LANGUAGES[lang][2]), "release_year": rng.randint(YEAR_FROM, YEAR_TO), "genre": genre,
            "duration_min": rng.randint(82, 148), "cast": cast(lang), "synopsis": synopsis(rng, genre),
            "storage_tier": rng.choice(["cold", "cold", "warm"]),
        })  # fmt: skip
    for s in range(1, n_dramas + 1):
        lang = rng.choices(langs, weights=shares)[0]
        roman, native = name(lang)
        genre = rng.choices(GENRES, weights=GENRE_WEIGHTS)[0]
        state, year = pick(rng, LANGUAGES[lang][2]), rng.randint(YEAR_FROM, YEAR_TO - 2)
        members, minutes, tier = (
            cast(lang),
            rng.choice([22, 25, 30, 42, 45, 48, 55]),
            rng.choice(["cold", "cold", "warm"]),
        )
        for ep in range(1, rng.randint(8, 24) + 1):
            rows.append({
                "kind": "episode", "series_id": f"S{s:03d}", "episode_no": ep, "title": f"{roman} Ep {ep}", "title_native": f"{native} {ep}",
                "language": lang, "production_state": state, "release_year": min(YEAR_TO, year + (ep - 1) // 12), "genre": genre,
                "duration_min": min(60, max(22, minutes + rng.choice([-2, 0, 0, 1, 3]))), "cast": members,
                "synopsis": synopsis(rng, genre), "storage_tier": tier,
            })  # fmt: skip
    rng.shuffle(rows)
    for i, r in enumerate(rows, start=1):
        r["title_id"] = f"T{i:04d}"
    return rows


def make_holders(rng: random.Random, n: int) -> list[dict[str, Any]]:
    names: set[str] = set()
    rows: list[dict[str, Any]] = []
    langs = list(LANGUAGES)
    while len(rows) < n:
        name = f"{rng.choice(HOLDER_PREFIX)} {rng.choice(HOLDER_SUFFIX)} Pvt Ltd"
        if name in names:
            continue
        names.add(name)
        home = langs[len(rows) % len(langs)]
        spoken = sorted({home, *rng.sample(langs, rng.choice([0, 0, 1]))})
        rows.append(
            {
                "rights_holder": name,
                "home_state": STATES_BY_LANGUAGE[home][0],
                "languages": "|".join(spoken),
                "_home": home,
            }
        )
    return rows


def make_rights(
    rng: random.Random,
    titles: list[dict[str, Any]],
    holders: list[dict[str, Any]],
    as_of: date,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Contracts over batches of titles; each contract is one case the pipeline must get right.

    Returns contract rows, title-scope rows and the expected FAST answer for each title."""
    launch = (as_of + timedelta(days=7), as_of + timedelta(days=13))
    by_lang: dict[str, list[dict[str, Any]]] = {k: [] for k in LANGUAGES}
    for t in titles:
        by_lang[t["language"]].append(t)
    for batch in by_lang.values():
        # a film is one unit and a drama's episodes stay together, so a series is covered by one contract (or two at a chunk edge)
        units: dict[str, list[dict[str, Any]]] = {}
        for t in batch:
            units.setdefault(t["series_id"] or t["title_id"], []).append(t)
        groups = list(units.values())
        rng.shuffle(groups)
        batch[:] = [t for g in groups for t in g]

    contracts: list[dict[str, Any]] = []
    scope: list[dict[str, Any]] = []
    expected: list[dict[str, Any]] = []
    cid = 0
    cases = [c for c, _ in CASES]
    weights = [w for _, w in CASES]

    def add(
        case: str,
        lang: str,
        batch: list[dict[str, Any]],
        holder: dict[str, Any],
        amends: str = "",
        expect: bool = True,
        languages: list[str] | None = None,
    ) -> str:
        nonlocal cid
        cid += 1
        contract_id = f"C{cid:04d}"
        home_states = STATES_BY_LANGUAGE[lang]
        states, langs_ok, fast, excl = (
            list(ALL_STATES),
            languages or [lang],
            "yes",
            rng.choice(["yes", "no"]),
        )
        start, end, note = (
            as_of - timedelta(days=rng.randint(200, 900)),
            as_of + timedelta(days=rng.randint(120, 700)),
            "",
        )
        answer, answer_states = "cleared", list(ALL_STATES)
        if case == "ended":
            end, note, answer = (
                as_of - timedelta(days=rng.randint(10, 200)),
                "window ended before the launch week",
                "not_cleared",
            )
        elif case == "later":
            start, note, answer = (
                launch[1] + timedelta(days=rng.randint(10, 120)),
                "window starts after the launch week",
                "not_cleared",
            )
        elif case == "state_limited":
            states = (
                home_states[:1]
                if rng.random() < 0.6 or len(home_states) == 1
                else home_states
            )
            note, answer, answer_states = (
                f"rights only in {'|'.join(states)}",
                "cleared_for_states",
                states,
            )
        elif case == "language_limited":
            note = f"only the {LANGUAGES[lang][0]} version"
        elif case == "ott_exclusive":
            fast, note, answer = (
                "no",
                "exclusive to an OTT platform: FAST not allowed",
                "not_cleared",
            )
        elif case == "worded_oddly":
            # the terms are ordinary, only the wording is not: the answer follows the window
            variant = rng.choices(["valid", "ended", "later"], weights=[6, 2, 2])[0]
            if variant == "ended":
                end, answer = (
                    as_of - timedelta(days=rng.randint(10, 200)),
                    "not_cleared",
                )
            elif variant == "later":
                start, answer = (
                    launch[1] + timedelta(days=rng.randint(10, 120)),
                    "not_cleared",
                )
            note = f"wording the rules cannot read ({variant} window): a model must read it"
        elif case == "missing_date":
            end, note, answer = (
                None,
                "the end date is missing in the contract",
                "unclear",
            )
        elif case == "amended":
            note = "base contract; an amendment changes its window"
        elif case == "conflict":
            note, answer = (
                "overlaps another contract for the same titles with different terms",
                "unclear",
            )
        if case != "state_limited":
            answer_states = list(ALL_STATES) if answer == "cleared" else []
        contracts.append({
            "contract_id": contract_id, "rights_holder": holder["rights_holder"], "languages": "|".join(langs_ok),
            "states": "|".join(states) if states != ALL_STATES else "IN-ALL", "media": "FAST|AVOD" if fast == "yes" else "OTT",
            "exclusive": excl, "fast_allowed": fast, "window_start": start.isoformat(), "window_end": end.isoformat() if end else "",
            "amends": amends, "case": case, "note": note,
        })  # fmt: skip
        for t in batch:
            scope.append({
                "title_id": t["title_id"], "contract_id": contract_id, "language": t["language"],
                "states": contracts[-1]["states"], "fast_allowed": fast,
            })  # fmt: skip
            if expect:
                other = t["language"] not in langs_ok
                expected.append({
                    "title_id": t["title_id"], "contract_id": contract_id, "case": "language_not_covered" if other else case,
                    "expected_rights": "not_cleared" if other else answer, "expected_states": "" if other else "|".join(answer_states),
                })  # fmt: skip
        return contract_id

    order = list(by_lang)
    for pos, lang in enumerate(order):
        batch = by_lang[lang]
        owners = [h for h in holders if lang in h["languages"].split("|")] or holders
        i = 0
        while i < len(batch):
            chunk = batch[i : i + rng.randint(4, 18)]
            i += len(chunk)
            case = rng.choices(cases, weights=weights)[0]
            holder = rng.choice(owners)
            if case == "language_limited":
                # a contract that covers one language but also lists a few titles of another: those are not covered
                later = [k for k in order[pos + 1 :] if by_lang[k]]
                if later:
                    chunk = chunk + [
                        by_lang[rng.choice(later)].pop()
                        for _ in range(min(3, len(chunk)))
                    ]
                add("language_limited", lang, chunk, holder)
            elif case == "amended":
                # the base window has ended; its amendment lists the same titles and gives a window that covers the launch
                base = add("ended", lang, chunk, holder)
                contracts[-1]["case"] = "amended_base"
                amendment = add("clear", lang, chunk, holder, amends=base, expect=False)
                contracts[-1]["case"] = "amendment"
                contracts[-1]["note"] = "amendment: replaces the window of " + base
                for e in expected:
                    if e["contract_id"] == base:
                        e.update(
                            case="amended",
                            expected_rights="cleared",
                            expected_states="|".join(ALL_STATES),
                        )
                del amendment
            elif case == "conflict":
                add("conflict", lang, chunk, holder)
                add(
                    "ott_exclusive", lang, chunk, holder, expect=False
                )  # a second contract for the same titles says the opposite
                contracts[-1]["case"] = "conflict_other"
                contracts[-1]["note"] = (
                    "overlaps the contract before it for the same titles with different terms"
                )
            else:
                add(case, lang, chunk, holder)
    return contracts, scope, expected


def generate(
    seed: int, out: Path, as_of: date, films: int = 1600, dramas: int = 140
) -> dict[str, int]:
    rng = random.Random(seed)
    titles = make_titles(rng, films, dramas)
    holders = make_holders(rng, 24)
    contracts, scope, expected = make_rights(rng, titles, holders, as_of)
    t_cols = [
        "title_id",
        "kind",
        "series_id",
        "episode_no",
        "title",
        "title_native",
        "language",
        "production_state",
        "release_year",
        "genre",
        "duration_min",
        "cast",
        "synopsis",
        "storage_tier",
    ]
    write(
        out / "titles_regional.csv", t_cols, sorted(titles, key=lambda r: r["title_id"])
    )
    write(
        out / "rights_holders.csv",
        ["rights_holder", "home_state", "languages"],
        [{k: v for k, v in h.items() if not k.startswith("_")} for h in holders],
    )
    write(
        out / "contract_scope.csv",
        [
            "contract_id",
            "rights_holder",
            "languages",
            "states",
            "media",
            "exclusive",
            "fast_allowed",
            "window_start",
            "window_end",
            "amends",
            "case",
            "note",
        ],
        contracts,
    )
    write(
        out / "title_rights_scope.csv",
        ["title_id", "contract_id", "language", "states", "fast_allowed"],
        sorted(scope, key=lambda r: (r["title_id"], r["contract_id"])),
    )
    write(
        out / "_key" / "expected_rights.csv",
        ["title_id", "contract_id", "case", "expected_rights", "expected_states"],
        sorted(expected, key=lambda r: r["title_id"]),
    )
    return {
        "titles": len(titles),
        "holders": len(holders),
        "contracts": len(contracts),
        "scope_rows": len(scope),
    }


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=Path("data/out/constant/regional"))
    ap.add_argument(
        "--as-of",
        default="2026-12-06",
        help="YYYY-MM-DD: the contract windows are drawn around it",
    )
    ap.add_argument("--films", type=int, default=1600)
    ap.add_argument("--dramas", type=int, default=140)
    args = ap.parse_args()
    counts = generate(
        args.seed, args.out, date.fromisoformat(args.as_of), args.films, args.dramas
    )
    for k, v in counts.items():
        print(f"  {k:12} {v:>6,}")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
