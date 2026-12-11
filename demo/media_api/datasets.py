"""Register immutable public-input snapshots; no evaluator key access."""

import csv
import errno
import hashlib
import json
import re
import secrets
import shutil
from datetime import date
from pathlib import Path

from contract.layout import constant_dir, find
from demo.media_api.validation import PublicValidation

ROOT = Path(__file__).resolve().parents[2]
COLUMNS = {
    "titles": "title_id series_id episode_no kind year genre cast duration_min synopsis storage_tier",
    "contracts": "contract_id rights_holder file amends",
    "title_contracts": "title_id contract_id",
    "territories": "territory_code region",
    "rights_queue": "title_id territory",
    "viewing_monthly": "title_id genre territory month viewing_hours",
    "topics": "topic genre year_from year_to cast_member",
    "trends_weekly": "topic territory week search_interest",
    "events": "event_id date territory kind description related_topic",
    "ad_demand_weekly": "genre territory week fill_rate cpm",
    "costs": "key value",
}
# Files beside the 11 that the Trends finder and the regional archive leave in data/out. They are copied into the
# snapshot when present, so a Studio run sees the same language, state and trend record as the command line does.
EXTENSIONS = (
    "trend_run.csv",
    "topic_region.csv",
    "trend_themes.csv",
    "trends.csv",
    "titles_regional.csv",
    "rights_holders.csv",
    "contract_scope.csv",
    "title_rights_scope.csv",
)
# Extra columns a team's generator may add; the pipeline ignores them
OPTIONAL = {"titles": {"language"}}


def public_files(folder: Path):
    folder = folder.resolve()
    files = [folder / "meta.json", *[find(folder, name + ".csv") for name in COLUMNS]]
    for file in files:
        if (
            not file.is_file()
            or not file.resolve().is_relative_to(folder)
            or "_key" in file.resolve().parts
        ):
            raise ValueError("Missing or escaped canonical public input")
    files += [find(folder, name) for name in EXTENSIONS if find(folder, name).is_file()]
    constant = constant_dir(folder)
    with find(folder, "contracts.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if not re.fullmatch(r"contracts/C\d{4}\.md", row["file"]):
                raise ValueError("Invalid contract path")
            file = constant / row["file"]
            if not file.is_file() or not file.resolve().is_relative_to(
                constant / "contracts"
            ):
                raise ValueError("Missing or escaped contract document")
            files.append(file)
    return sorted(set(files))


def fingerprint(folder: Path):
    folder = folder.resolve()
    digest = hashlib.sha256()
    for file in public_files(folder):
        digest.update(file.relative_to(folder).as_posix().encode())
        with file.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def code_fingerprint():
    digest = hashlib.sha256()
    files = [
        ROOT / "usecase/tools.py",
        ROOT / "usecase/usecase.yaml",
        ROOT / "usecase/run.py",
    ]
    files += sorted((ROOT / "blocks").glob("*/block.py")) + sorted(
        (ROOT / "blocks").glob("*/manifest.yaml")
    )
    files += (
        sorted((ROOT / "contract").glob("*.py"))
        + sorted((ROOT / "demo/media_api").glob("*.py"))
        + [ROOT / "uv.lock"]
    )
    for file in files:
        digest.update(file.relative_to(ROOT).as_posix().encode())
        digest.update(file.read_bytes())
    return digest.hexdigest()


def register(relative: str, state_dir: Path):
    state_dir = state_dir.resolve()
    folder = (ROOT / relative).resolve()
    if not folder.is_relative_to((ROOT / "data").resolve()) or "_key" in folder.parts:
        raise ValueError("Choose an existing public dataset under data/")
    files = public_files(folder)
    digest = fingerprint(folder)
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    if meta.get("statement") != 7:
        raise ValueError("Statement 7 metadata is required")
    date.fromisoformat(meta["as_of_date"])
    inventory = {}
    validation = PublicValidation(meta)
    for name, expected in COLUMNS.items():
        with find(folder, name + ".csv").open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            # The canonical columns, plus any optional extras a team's generator adds (ignored downstream)
            if (
                reader.fieldnames is None
                or len(reader.fieldnames) != len(set(reader.fieldnames))
                or not set(expected.split()) <= set(reader.fieldnames)
                or set(reader.fieldnames)
                - set(expected.split())
                - OPTIONAL.get(name, set())
            ):
                raise ValueError(f"{name}: expected the canonical columns")
            count = 0
            for number, row in enumerate(reader, start=2):
                try:
                    validation.row(name, row)
                except (ValueError, KeyError, TypeError) as exc:
                    raise ValueError(f"{name}.csv row {number}: {exc}") from exc
                count += 1
            inventory[name] = count
        if not inventory[name]:
            raise ValueError(f"{name} must not be empty")
    validation.finish(constant_dir(folder))
    for name in EXTENSIONS:
        extra = find(folder, name)
        if extra.is_file():
            with extra.open(encoding="utf-8", newline="") as stream:
                reader = csv.DictReader(stream)
                if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
                    raise ValueError(f"{name}: expected a header row with unique columns")
                inventory[name.removesuffix(".csv")] = sum(1 for _ in reader)
    if fingerprint(folder) != digest:
        raise ValueError("Source dataset changed during validation")
    snapshot = state_dir / "datasets" / digest
    if not snapshot.exists():
        staging = state_dir / "datasets" / (digest + ".staging-" + secrets.token_hex(4))
        for source in files:
            dest = staging / source.relative_to(folder)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        if fingerprint(staging) != digest:
            raise ValueError("Dataset changed during snapshot registration")
        try:
            staging.rename(snapshot)
        except OSError as exc:
            # Another request registered the same data first: the folder is there already (EEXIST on some systems,
            # ENOTEMPTY on macOS and Linux, which Python does not raise as FileExistsError). Use theirs if it is the same.
            if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY) or not snapshot.exists():
                raise
            if fingerprint(snapshot) != digest:
                raise ValueError(
                    "Concurrent registration produced a conflicting snapshot"
                ) from None
            shutil.rmtree(staging, ignore_errors=True)
    if fingerprint(snapshot) != digest:
        raise ValueError("Registered dataset snapshot changed")
    return {
        "fingerprint": digest,
        "path": str(snapshot),
        "source": relative,
        "meta": meta,
        "inventory": inventory,
        "schema_version": 1,
    }
