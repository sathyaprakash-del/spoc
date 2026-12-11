"""data/regional.py: the dummy Indian films, dramas and their rights hang together."""

import csv
import importlib.util
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "regional", ROOT / "data" / "regional.py"
)
assert _spec is not None and _spec.loader is not None
regional = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(regional)

AS_OF = date(2026, 12, 6)
LAUNCH = (AS_OF + timedelta(days=7), AS_OF + timedelta(days=13))


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def out(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("regional")
    regional.generate(2, folder, AS_OF, films=300, dramas=30)
    return folder


def test_titles_are_valid_films_and_dramas_in_five_languages(out: Path) -> None:
    titles = rows(out / "titles_regional.csv")
    assert len({t["title_id"] for t in titles}) == len(titles) and all(
        len(t["title_id"]) == 5 for t in titles
    )
    assert {t["language"] for t in titles} == {"ta", "te", "ml", "kn", "hi"}
    assert {t["kind"] for t in titles} == {"film", "episode"}
    for t in titles:
        assert (
            1950 <= int(t["release_year"]) <= 2025
            and 1 <= len(t["cast"].split("|")) <= 4
        )
        assert (
            t["production_state"] in regional.ALL_STATES
            and t["genre"] in regional.GENRES
        )
        if t["kind"] == "film":
            assert 80 <= int(t["duration_min"]) <= 150 and not t["series_id"]
        else:
            assert (
                22 <= int(t["duration_min"]) <= 60
                and t["series_id"].startswith("S")
                and int(t["episode_no"]) >= 1
            )
    assert len({t["series_id"] for t in titles if t["series_id"]}) == 30


def test_a_title_name_is_unique_within_its_language(out: Path) -> None:
    films = [t for t in rows(out / "titles_regional.csv") if t["kind"] == "film"]
    names = [(t["language"], t["title"]) for t in films]
    assert len(set(names)) == len(names)


def test_the_files_have_no_commas_so_nothing_is_quoted(out: Path) -> None:
    for name in (
        "titles_regional.csv",
        "contract_scope.csv",
        "title_rights_scope.csv",
        "rights_holders.csv",
    ):
        assert '"' not in (out / name).read_text(encoding="utf-8")


def test_every_title_has_one_expected_answer_and_a_contract(out: Path) -> None:
    titles = {t["title_id"] for t in rows(out / "titles_regional.csv")}
    scope = rows(out / "title_rights_scope.csv")
    expected = rows(out / "_key" / "expected_rights.csv")
    contracts = {c["contract_id"] for c in rows(out / "contract_scope.csv")}
    assert {s["title_id"] for s in scope} == titles
    assert sorted(e["title_id"] for e in expected) == sorted(
        titles
    )  # exactly one answer per title
    assert {s["contract_id"] for s in scope} <= contracts


def test_the_cases_match_the_windows_and_flags(out: Path) -> None:
    by_id = {c["contract_id"]: c for c in rows(out / "contract_scope.csv")}
    cases = {c["case"] for c in by_id.values()}
    assert {
        "clear",
        "ended",
        "later",
        "state_limited",
        "ott_exclusive",
        "missing_date",
    } <= cases
    for c in by_id.values():
        if c["case"] == "ended":
            assert date.fromisoformat(c["window_end"]) < LAUNCH[0]
        if c["case"] == "later":
            assert date.fromisoformat(c["window_start"]) > LAUNCH[1]
        if c["case"] == "missing_date":
            assert c["window_end"] == ""
        if c["case"] == "ott_exclusive":
            assert c["fast_allowed"] == "no" and c["media"] == "OTT"
        if c["case"] == "clear":
            assert c["fast_allowed"] == "yes" and date.fromisoformat(
                c["window_start"]
            ) < LAUNCH[0] < date.fromisoformat(c["window_end"])
        if c["case"] == "state_limited":
            assert c["states"] != "IN-ALL"


def test_an_amendment_lists_the_same_titles_as_its_base_and_wins(out: Path) -> None:
    contracts = rows(out / "contract_scope.csv")
    scope = rows(out / "title_rights_scope.csv")
    expected = {e["title_id"]: e for e in rows(out / "_key" / "expected_rights.csv")}
    amendments = [c for c in contracts if c["case"] == "amendment"]
    assert amendments
    for a in amendments:
        base = {s["title_id"] for s in scope if s["contract_id"] == a["amends"]}
        assert base == {
            s["title_id"] for s in scope if s["contract_id"] == a["contract_id"]
        }
        assert all(
            expected[t]["expected_rights"] == "cleared"
            and expected[t]["case"] == "amended"
            for t in base
        )


def test_titles_of_a_language_a_contract_does_not_cover_are_not_cleared(
    out: Path,
) -> None:
    expected = rows(out / "_key" / "expected_rights.csv")
    other = [e for e in expected if e["case"] == "language_not_covered"]
    assert other and all(e["expected_rights"] == "not_cleared" for e in other)


def test_a_conflict_has_a_second_contract_for_the_same_titles(out: Path) -> None:
    contracts = rows(out / "contract_scope.csv")
    scope = rows(out / "title_rights_scope.csv")
    for i, c in enumerate(contracts):
        if c["case"] == "conflict":
            other = contracts[i + 1]
            assert other["case"] == "conflict_other"
            assert {
                s["title_id"] for s in scope if s["contract_id"] == c["contract_id"]
            } == {
                s["title_id"] for s in scope if s["contract_id"] == other["contract_id"]
            }


def test_the_same_seed_gives_the_same_files(tmp_path: Path) -> None:
    regional.generate(3, tmp_path / "a", AS_OF, films=40, dramas=5)
    regional.generate(3, tmp_path / "b", AS_OF, films=40, dramas=5)
    for name in (
        "titles_regional.csv",
        "contract_scope.csv",
        "title_rights_scope.csv",
        "_key/expected_rights.csv",
    ):
        assert (tmp_path / "a" / name).read_bytes() == (
            tmp_path / "b" / name
        ).read_bytes()


def test_oddly_worded_contracts_have_the_answer_their_window_gives(out: Path) -> None:
    odd = {
        c["contract_id"]: c
        for c in rows(out / "contract_scope.csv")
        if c["case"] == "worded_oddly"
    }
    assert odd
    key = {
        (e["title_id"], e["contract_id"]): e
        for e in rows(out / "_key" / "expected_rights.csv")
    }
    seen = 0
    for (_title, cid), e in key.items():
        if cid not in odd or e["case"] != "worded_oddly":
            continue
        c = odd[cid]
        covers = date.fromisoformat(c["window_start"]) <= LAUNCH[0] and LAUNCH[
            1
        ] <= date.fromisoformat(c["window_end"])
        assert e["expected_rights"] == ("cleared" if covers else "not_cleared")
        seen += 1
    assert seen


def test_a_few_titles_have_a_synopsis_with_unusual_wording(out: Path) -> None:
    rare = [
        t
        for t in rows(out / "titles_regional.csv")
        if any(p in t["synopsis"] for g in regional.RARE.values() for p in g)
    ]
    assert 0 < len(rare) < 0.15 * len(rows(out / "titles_regional.csv"))
