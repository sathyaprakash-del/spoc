"""What the blocks/fast_* blocks share: the run's workspace, the common input and output, and the work of each stage.

A FAST run has one workspace folder (`runs/fast/<run>/`) with its own copy of the input (`in/`, with the run's settings written
into the JSON files) and its results (`out/`). The first block makes the workspace from a dataset folder; each later block gets the
workspace path from the one before. A block only calls the stage functions below; the stage code itself is the scripts of this folder.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from contract.block import BlockContext, BlockResult

FAST = Path(__file__).resolve().parent
ROOT = FAST.parent

from fastlib import settings_spec  # noqa: E402
from fastlib.channels import pick  # noqa: E402

DATA = ROOT / "data" / "out"
RUNS = ROOT / "runs"


class FastIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace: str = ""


class FastPromptIn(FastIn):
    """The input of a block that asks an agent: the prompt texts of the load_prompts block."""

    prompts: dict[str, str] = {}


class FastOut(BaseModel):
    workspace: str
    channels: list[str]
    summary: str
    files: list[str]


# settings that belong to the run, not to a JSON input file
RUN_SETTINGS: dict[str, dict[str, Any]] = {
    "dataset_dir": {
        "type": str,
        "default": "data/out/in",
        "kind": "text",
        "description": "The input dataset folder copied into the run (first block only).",
    },
    "source": {
        "type": str,
        "default": "data/out",
        "kind": "text",
        "description": "The FAST workspace to read: data/out is the current data, or runs/fast/<run> for a finished run (predict only).",
    },
    "run_dir": {
        "type": str,
        "default": "runs/fast/run",
        "kind": "text",
        "description": "The run's workspace folder, under runs/ (first block only).",
    },
    "use_agent": {
        "type": bool,
        "default": True,
        "kind": "bool",
        "description": "Let the agent decide. Off: the rules decide alone and no model is called.",
    },
    "keep_saved": {
        "type": bool,
        "default": True,
        "kind": "bool",
        "description": "Keep a result already in the run's out folder instead of asking the agent again (it keeps a plan the same from run to run).",
    },
}


def settings_for(groups: set[str], run: tuple[str, ...] = ()) -> type[BaseModel]:
    """The settings model of a block: the spec variables of `groups` plus the run settings named in `run`."""
    base = settings_spec.model_for(groups)
    extra = {
        n: (
            RUN_SETTINGS[n]["type"],
            Field(
                default=RUN_SETTINGS[n]["default"],
                description=RUN_SETTINGS[n]["description"],
            ),
        )
        for n in run
    }
    from pydantic import create_model

    return create_model(
        "Settings_" + "_".join(sorted(groups | set(run))), __base__=base, **extra
    )


def manifest_settings(
    groups: set[str], run: tuple[str, ...] = ()
) -> dict[str, dict[str, Any]]:
    out = settings_spec.manifest_settings(groups)
    for n in run:
        r = RUN_SETTINGS[n]
        out[n] = {
            "default": r["default"],
            "description": r["description"],
            "type": r["kind"],
            "group": "run",
        }
    return out


def _inside(path: Path, current: bool = True) -> Path:
    """The path of a workspace: a folder under runs/, or (when `current`) the current data folder data/out itself."""
    p = path.resolve()
    if not (RUNS in p.parents or (current and p == DATA)):
        raise ValueError(
            f"{path} is not a workspace: use a folder under runs/ or data/out"
        )
    return p


def new_workspace(run_dir: str, dataset_dir: str = "data/out/in") -> Path:
    """A run folder with a copy of the dataset as its in/ and an empty out/ (an existing run folder is left as it is)."""
    run = _inside(ROOT / run_dir, current=False)
    if not (run / "in").exists():
        source = (ROOT / dataset_dir).resolve()
        if ROOT not in source.parents:
            raise ValueError(f"{dataset_dir} is outside the repository")
        shutil.copytree(source, run / "in")
    (run / "out").mkdir(parents=True, exist_ok=True)
    return run


def apply_settings(run: Path, values: dict[str, Any]) -> None:
    """Writes the values changed from the shipped default into the run's own copy of the input JSON files.

    Only a changed value is written: a later block's untouched default must not undo an earlier block's choice."""
    shipped = settings_spec.defaults()
    changed = {k: v for k, v in values.items() if k in shipped and v != shipped[k]}
    settings_spec.apply(run / "in", settings_spec.validate(changed))


def open_workspace(inputs: FastIn, s: BaseModel) -> Path:
    """The run's folder, made from the dataset when it does not exist yet, with the run's settings written into its input JSON files."""
    values = s.model_dump()
    if inputs.workspace:
        run = _inside(ROOT / inputs.workspace)
    else:
        run = new_workspace(values["run_dir"], values["dataset_dir"])
    if not (run / "in").exists():
        raise FileNotFoundError(f"no input in {run}")
    apply_settings(run, values)
    return run


def week_saved(out: Path, cid: str) -> bool:
    return (out / f"{cid}_schedule_stage6.csv").exists()


def week_valid(out: Path, cid: str) -> bool:
    import json

    p = out / f"{cid}_schedule_summary_stage6.json"
    if not p.exists():
        return False
    d = json.loads(p.read_text(encoding="utf-8"))
    return bool(d["all_days_ok"] and d["week_check"]["ok"])


# ------------------------------------------------------------------ the stages
# Each takes (src, out, channels, s, model, prompts) and returns (summary, files). `model` is None when no agent is wanted; `prompts` are the
# prompt texts the load_prompts block handed on (an agent stage uses its own; none given means the file in prompts/).


def stage_filter(src, out, channels, s, model, prompts):
    from fastlib import theme_filter

    rules_only = model is None
    saved = (out / "theme_filter_stage2.csv").exists() and s.keep_saved
    theme_filter.run(
        rules_only,
        only_new=saved,
        src=src,
        out=out,
        model=model,
        template=prompts.get("theme_filter_agent"),
    )
    if saved:
        theme_filter.sync_mapping(src, out)
    rows = list(__import__("csv").DictReader((out / "theme_filter_stage2.csv").open()))
    kept = [r["theme"] for r in rows if r["final"] == "keep"]
    return (
        f"{len(kept)} themes kept ({'agent' if model else 'rules only'}{', saved result kept' if saved else ''})",
        ["theme_filter_stage1.csv", "theme_filter_stage2.csv", "history.csv"],
    )


def stage_split(src, out, channels, s, model, prompts):
    from fastlib import split_movies

    rows = split_movies.main(src, out)
    return f"{len(rows)} theme-title rows", ["theme_movies_stage3.csv"]


def stage_slots(src, out, channels, s, model, prompts):
    from fastlib import time_slots

    time_slots.main(channels, src, out)
    return f"time slots for {len(channels)} channels", [
        f"{c}_time_slots_stage4.json" for c in channels
    ]


def stage_rights(src, out, channels, s, model, prompts):
    from fastlib import rights_split

    done = rights_split.main(channels, src, out)
    return ", ".join(
        f"{c} {sum(r['status'] == 'cleared' for r in rows)} usable"
        for c, rows in done.items()
    ), [f"{c}_theme_movies_stage5.csv" for c in channels]


def stage_status(src, out, channels, s, model, prompts):
    from fastlib import title_status

    notes = []
    for c in channels:
        rows = title_status.main(c, src, out)
        notes.append(f"{c} {sum(r['status'] != 'active' for r in rows)} not active")
    return "; ".join(notes), [f"{c}_title_status_stage6.csv" for c in channels]


def stage_pool(src, out, channels, s, model, prompts):
    from fastlib import film_tracker, schedule_pool

    notes, files = [], []
    for c in channels:
        _, plan = schedule_pool.main(c, src, out)
        if plan["accepted"]:
            film_tracker.main(c, src, out)
            files += [
                f"{c}_schedule_pool_stage6.csv",
                f"{c}_plan_themes_stage6.json",
                f"{c}_film_track_record_stage6.csv",
            ]
            notes.append(
                f"{c} themes {', '.join(a['theme'] for a in plan['accepted'])}"
            )
        else:
            notes.append(f"{c} no theme reaches the share of the week")
    return "; ".join(notes), files


def stage_week(src, out, channels, s, model, prompts):

    from fastlib import schedule_week

    notes, files = [], []
    for c in channels:
        if not (out / f"{c}_film_track_record_stage6.csv").exists():
            notes.append(f"{c} no pool, no week")
        elif week_saved(out, c) and s.keep_saved:
            notes.append(f"{c} saved week kept")
        else:
            doc = schedule_week.main(
                c,
                use_agent=model is not None,
                model=model,
                src=src,
                out=out,
                template=prompts.get("schedule_day_agent"),
            )
            notes.append(
                f"{c} week {'valid' if doc['all_days_ok'] and doc['week_check']['ok'] else 'NOT valid'}, {doc['days_by_agent']} days by agent"
            )
        if week_saved(out, c):
            files += [
                f"{c}_schedule_stage6.csv",
                f"{c}_schedule_breaks_stage6.csv",
                f"{c}_schedule_summary_stage6.json",
            ]
    return "; ".join(notes), files


def stage_ads(src, out, channels, s, model, prompts):
    from fastlib import ad_planner

    notes, files = [], []
    for c in channels:
        if not week_valid(out, c):
            notes.append(f"{c} no valid week, no ad plan")
        elif (out / f"{c}_ad_plan_stage7.csv").exists() and s.keep_saved:
            notes.append(f"{c} saved ad plan kept")
            files += [f"{c}_ad_plan_stage7.csv", f"{c}_ad_summary_stage7.json"]
        else:
            doc = ad_planner.main(
                c,
                use_agent=model is not None,
                model=model,
                src=src,
                out=out,
                template=prompts.get("ad_planner_agent"),
            )
            notes.append(f"{c} {doc['ads']} ads, {doc['promos']} promos")
            files += [f"{c}_ad_plan_stage7.csv", f"{c}_ad_summary_stage7.json"]
    return "; ".join(notes), files


STAGES = {
    "filter": stage_filter, "split": stage_split, "slots": stage_slots, "rights": stage_rights, "status": stage_status,
    "pool": stage_pool, "week": stage_week, "ads": stage_ads,
}  # fmt: skip


def run_stage(
    stage: str, inputs: FastIn, ctx: BlockContext, s: BaseModel
) -> BlockResult[FastOut]:
    """Opens the workspace, runs one stage for the channels of the chosen language, records what it did."""
    run = open_workspace(inputs, s)
    src, out = run / "in", run / "out"
    channels = pick(None, src)
    use_agent = bool(getattr(s, "use_agent", False))
    model = ctx.model if use_agent else None
    if use_agent and model is None:
        ctx.note("no model available: the rules decide alone")
    summary, files = STAGES[stage](
        src, out, channels, s, model, getattr(inputs, "prompts", {})
    )
    ctx.note(summary)
    return ctx.result(
        FastOut(
            workspace=str(run.relative_to(ROOT)),
            channels=channels,
            summary=summary,
            files=sorted(set(files)),
        )
    )
