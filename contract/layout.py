"""Where a data folder keeps its files.

A data folder such as data/out has three parts:

    constant/   what does not change between runs: the archive (titles, contracts, rights, viewing, ad demand,
                costs, territories), its regional extension files, the regional lists and the answer key
    output/     what the Trends finder's build writes, in English only: topics, trends_weekly, events,
                topic_region, trend_run, build_report
    live/       the raw live trends, in the languages they were collected in (never read by the pipeline)
    (top level) meta.json, the dataset's clock and the live part

A folder without constant/ or output/ (the worked sample, or an older layout) keeps everything at the top level;
`find`, `constant_dir` and `output_dir` work for both.
"""

from __future__ import annotations

from pathlib import Path

CONSTANT = "constant"
OUTPUT = "output"
PARTS = (CONSTANT, OUTPUT)  # the sub-folders the store reads like the top level


def constant_dir(data_dir: Path) -> Path:
    """data_dir/constant when it exists, else data_dir itself."""
    inner = data_dir / CONSTANT
    return inner if inner.is_dir() else data_dir


def output_dir(data_dir: Path) -> Path:
    """data_dir/output when it exists, else data_dir itself (an older layout)."""
    inner = data_dir / OUTPUT
    return inner if inner.is_dir() else data_dir


def find(data_dir: Path, name: str) -> Path:
    """The file `name` at the top of the data folder, else in output/, else in constant/ (the top-level path if none)."""
    for folder in (data_dir, data_dir / OUTPUT, data_dir / CONSTANT):
        if (folder / name).exists():
            return folder / name
    return data_dir / name
