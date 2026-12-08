"""Final-run rehearsal: generate fresh seeds, run the use case on each, apply the pass test.

    make sweep SEEDS="101 102 103 104 105" [EXTRA="/path/to/other/team/data ..."]

Judges generate data with secret seeds from both teams' generators and run the system on it
with the key removed. This does the same with seeds we have not tuned on, then scores with
research/eval.py and writes research/seed_sweep.md.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import tempfile
import time
from pathlib import Path

from research.eval import score
from usecase.run import ROOT, run_usecase


def load_generator() -> object:
    spec = importlib.util.spec_from_file_location("gen7", ROOT / "data" / "generate.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["gen7"] = module
    spec.loader.exec_module(module)
    return module


def check(data: Path, tmp: Path) -> dict[str, str]:
    results = tmp / "results.json"
    t0 = time.perf_counter()
    run_usecase(ROOT / "usecase" / "usecase.yaml", data_dir=data, unattended=True, results_out=results,
                write_record=False, model=None, log=lambda _l: None)  # fmt: skip
    secs = time.perf_counter() - t0
    text = "\n".join(score(results, data))
    rows = {
        m.group(1): m.group(2)
        for m in re.finditer(r"\| (.+?) \| (?:PASS|FAIL) \| (.+?) \|", text)
    }
    verdict = re.search(r"\*\*Overall: (PASS|FAIL)\*\*", text)
    wrong = re.search(r"Wrongly cleared \(.*?\): (\d+) in all", text)
    return {
        "verdict": verdict.group(1) if verdict else "?",
        "rights": next(
            (v for k, v in rows.items() if k.startswith("Rights-queue")), "?"
        ),
        "guarded": next(
            (v for k, v in rows.items() if k.startswith("No wrongly")), "?"
        ),
        "go": next((v for k, v in rows.items() if "5 of 6" in k), "?"),
        "traps": next((v for k, v in rows.items() if "traps" in k), "?"),
        "wrongly": wrong.group(1) if wrong else "?",
        "secs": f"{secs:.1f}",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--seeds", type=int, nargs="*", default=[101, 102, 103, 104, 105]
    )
    parser.add_argument(
        "--extra",
        type=Path,
        nargs="*",
        default=[],
        help="data dirs from the other team",
    )
    parser.add_argument("--out", type=Path, default=ROOT / "research" / "seed_sweep.md")
    args = parser.parse_args()
    gen = load_generator()
    lines = [
        "# Fresh-seed run",
        "",
        "| Data | Verdict | Rights right | Wrongly cleared (guarded) | Opportunities go | Traps go | Wrongly cleared (all) | Seconds |",
        "|---|---|---|---|---|---|---|---|",
    ]
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        for seed in args.seeds:
            d = tmp / f"seed{seed}"
            gen.generate(seed, d)  # type: ignore[attr-defined]
            r = check(d, tmp)
            lines.append(
                f"| our generator, seed {seed} | {r['verdict']} | {r['rights']} | {r['guarded']} | {r['go']} | {r['traps']} | {r['wrongly']} | {r['secs']} |"
            )
        for d in args.extra:
            key = (
                json.loads((d / "_key" / "answer_key.json").read_text())["seed"]
                if (d / "_key").exists()
                else "?"
            )
            r = check(d.resolve(), tmp)
            lines.append(
                f"| {d.name} (other team, seed {key}) | {r['verdict']} | {r['rights']} | {r['guarded']} | {r['go']} | {r['traps']} | {r['wrongly']} | {r['secs']} |"
            )
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
