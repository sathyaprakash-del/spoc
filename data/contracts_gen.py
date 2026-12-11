"""Contracts for statement 7: structured terms, text rendering, and the rights oracle.

The generator decides the truth from structured terms (the `Contract` objects), renders
them into contract text from the committed pool `data/templates/contracts.json`, and the
oracle in this file turns the same terms into the expected rights label and clause refs.
The system under test never sees these objects; it only reads the rendered text.

Semantics of the label (also written in data/SCHEMA.md):
  1. An effective clause is a base clause, unless an amendment (applied in amendment
     number order, only to the titles in its own Schedule A) replaced or deleted it;
     amendments may also add clauses.
  2. not_cleared if an effective exclusion (FAST or all rights) names the territory,
     or an effective music clause covers the title (and the territory).
  3. unclear if two exclusive FAST grants from different rights holders both overlap
     the launch week for the territory (conflict).
  4. cleared if complete FAST grants covering the territory together include every
     launch-week day.
  5. unclear if an ambiguous grant covers the whole week, or a FAST grant with a
     missing date could still cover the whole week (known date does not rule it out).
  6. otherwise not_cleared.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

POOL: dict[str, Any] = json.loads(
    (Path(__file__).parent / "templates" / "contracts.json").read_text(encoding="utf-8")
)

MONTHS = [
    "January", "February", "March", "April", "May", "June", "July",
    "August", "September", "October", "November", "December",
]  # fmt: skip


# Grants worded so the rules cannot read them (no "grants", "licenses", "may exhibit" or a similar verb), but a
# person or a model can: each names FAST, the territory and both dates.
ODD_GRANT = [
    "Carriage of the Titles on FAST channels in {terr} is permitted for the Licensee from {start} through {end}.",
    "It is agreed that the Licensee may place the Titles on FAST services in {terr}, the permission running from {start} to {end}.",
    "FAST distribution of the Titles in {terr} falls within the Licensee's remit between {start} and {end}.",
    "The Licensee will be entitled to programme the Titles on FAST in {terr}, starting {start} and finishing {end}.",
]


def fmt_date(d: date, style: int) -> str:
    if style == 0:
        return d.isoformat()
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def fmt_list(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


@dataclass
class Contract:
    key: int
    holder: str
    amends: Contract | None = None
    k: int | None = None
    titles: list[str] = field(default_factory=list)
    clauses: list[dict[str, Any]] = field(default_factory=list)
    cid: str = ""
    date_style: int = 0
    signed: date | None = None

    def add(self, section: int, clause: dict[str, Any]) -> dict[str, Any]:
        """Append a clause; the label is §section.n, or A<k> §1.n in an amendment."""
        prefix = f"A{self.k} " if self.amends is not None else ""
        n = sum(
            1
            for c in self.clauses
            if c["label"].split("§")[1].split(".")[0] == str(section)
        )
        clause = dict(clause)
        clause["label"] = f"{prefix}§{section}.{n + 1}"
        clause["contract"] = self
        self.clauses.append(clause)
        return clause


def clause_ref(cl: dict[str, Any]) -> str:
    return f"{cl['contract'].cid} {cl['label']}"


# --- clause constructors (structured terms) -------------------------------------


def grant(
    rights: list[str],
    spec: dict[str, Any],
    start: date | None,
    end: date | None,
    *,
    exclusive: bool = False,
    ambiguous: bool = False,
    odd: bool = False,
) -> dict[str, Any]:
    return {
        "odd": odd,
        "kind": "grant",
        "rights": rights,
        "spec": spec,
        "start": start,
        "end": end,
        "exclusive": exclusive,
        "ambiguous": ambiguous,
    }


def exclusion(
    codes: list[str], *, rights: list[str] | None = None, all_rights: bool = False
) -> dict[str, Any]:
    return {
        "kind": "exclusion",
        "rights": rights or ["FAST"],
        "codes": sorted(codes),
        "all_rights": all_rights,
    }


def music(scope: dict[str, Any], codes: list[str] | None = None) -> dict[str, Any]:
    return {"kind": "music", "scope": scope, "codes": sorted(codes) if codes else None}


def general(text: str) -> dict[str, Any]:
    return {"kind": "general", "text": text}


def amend_replace(target: str, new: dict[str, Any]) -> dict[str, Any]:
    return {"kind": "amend", "op": "replace", "target": target, "new": new}


def amend_delete(target: str) -> dict[str, Any]:
    return {"kind": "amend", "op": "delete", "target": target, "new": None}


def amend_add(new: dict[str, Any]) -> dict[str, Any]:
    return {"kind": "amend", "op": "add", "target": None, "new": new}


# --- rendering ------------------------------------------------------------------


def _terr_text(spec: dict[str, Any]) -> str:
    if "region" in spec:
        return str(spec["region"])
    return fmt_list(list(spec["codes"]))


def _rights_text(rng: Any, rights: list[str]) -> str:
    return " and ".join(rng.choice(POOL["rights_text"][r]) for r in rights)


def render_clause_text(rng: Any, cl: dict[str, Any], holder: str, style: int) -> str:
    kind = cl["kind"]
    if kind == "grant":
        spec = cl["spec"]
        terr = _terr_text(spec)
        start = fmt_date(cl["start"], style) if cl["start"] else ""
        end = fmt_date(cl["end"], style) if cl["end"] else ""
        if cl.get("odd"):
            # the same terms in wording none of the parser's patterns knows; a model has to read it
            return str(rng.choice(ODD_GRANT).format(terr=terr, start=start, end=end))
        if cl["ambiguous"]:
            key = "grant_ambiguous"
        elif cl["start"] is None:
            key = "grant_nostart"
        elif cl["end"] is None:
            key = "grant_noend"
        elif cl["exclusive"]:
            key = "grant_exclusive"
        else:
            key = "grant"
        template = rng.choice(POOL[key])
        return template.format(
            holder=holder,
            rights=_rights_text(rng, cl["rights"]),
            terr=terr,
            start=start,
            end=end,
        )
    if kind == "exclusion":
        key = "exclusion_all" if cl["all_rights"] else "exclusion"
        template = rng.choice(POOL[key])
        return template.format(
            rights=_rights_text(rng, cl["rights"]), terr=fmt_list(cl["codes"])
        )
    if kind == "music":
        scope = cl["scope"]
        if scope["type"] == "all":
            scope_text = "the Titles listed in Schedule A"
        elif scope["type"] == "episodes":
            scope_text = f"episodes {fmt_list([str(e) for e in scope['episodes']])} of series {scope['series']}"
        else:
            scope_text = "the following titles: " + ", ".join(scope["titles"])
        terr_part = f" in {fmt_list(cl['codes'])}" if cl["codes"] else ""
        template = rng.choice(POOL["music_titles"])
        return template.format(scope=scope_text, terr_part=terr_part)
    if kind == "general":
        return str(cl["text"])
    raise ValueError(kind)


def render_amend_text(
    rng: Any, cl: dict[str, Any], base_id: str, holder: str, style: int
) -> str:
    op = cl["op"]
    if op == "delete":
        return rng.choice(POOL["amend_delete"]).format(
            target=cl["target"], base=base_id
        )
    new_text = render_clause_text(rng, cl["new"], holder, style)
    if op == "replace":
        return rng.choice(POOL["amend_replace"]).format(
            target=cl["target"], base=base_id, new=new_text
        )
    return rng.choice(POOL["amend_add"]).format(base=base_id, new=new_text)


def render_contract(rng: Any, c: Contract) -> str:
    lines: list[str] = []
    if c.amends is None:
        lines.append(f"# Content Licence Agreement {c.cid}")
    else:
        lines.append(
            f"# Amendment {c.k} to Content Licence Agreement {c.amends.cid} (this file: {c.cid})"
        )
    lines.append("")
    lines.append(f"Rights holder: {c.holder}")
    lines.append("Licensee: Gradient Media Pvt Ltd")
    if c.signed:
        lines.append(f"Signed on {fmt_date(c.signed, c.date_style)}.")
    lines.append("")
    lines.append(rng.choice(POOL["recital"]).format(holder=c.holder))
    lines.append("")
    lines.append("## Clauses")
    lines.append("")
    for cl in sorted(c.clauses, key=_label_sort_key):
        if cl["kind"] == "amend":
            assert c.amends is not None
            text = render_amend_text(rng, cl, c.amends.cid, c.holder, c.date_style)
        else:
            text = render_clause_text(rng, cl, c.holder, c.date_style)
        lines.append(f"{cl['label']} {text}")
        lines.append("")
    lines.append("## Schedule A: Titles")
    lines.append("")
    lines.append(", ".join(c.titles))
    lines.append("")
    return "\n".join(lines)


def _label_sort_key(cl: dict[str, Any]) -> tuple[int, int]:
    m = re.search(r"§(\d+)\.(\d+)", cl["label"])
    assert m
    return int(m.group(1)), int(m.group(2))


def states_terms(text: str, cl: dict[str, Any], style: int) -> list[str]:
    """Return the terms of `cl` that are missing from the rendered `text` (empty = fine)."""
    missing: list[str] = []
    kind = cl["kind"]
    if kind == "amend":
        if cl["target"] and cl["target"] not in text:
            missing.append(cl["target"])
        if cl["new"] is not None:
            missing += states_terms(text, cl["new"], style)
        return missing
    if kind == "grant":
        spec = cl["spec"]
        if "region" in spec:
            if spec["region"] not in text:
                missing.append(spec["region"])
        else:
            missing += [c for c in spec["codes"] if not re.search(rf"\b{c}\b", text)]
        if not cl["ambiguous"]:
            missing += [r for r in cl["rights"] if r not in text]
        for d in (cl["start"], cl["end"]):
            if d is not None and fmt_date(d, style) not in text:
                missing.append(str(d))
    elif kind == "exclusion":
        missing += [c for c in cl["codes"] if not re.search(rf"\b{c}\b", text)]
        if not cl["all_rights"]:
            missing += [r for r in cl["rights"] if r not in text]
    elif kind == "music":
        scope = cl["scope"]
        if scope["type"] == "episodes":
            missing += [
                str(e) for e in scope["episodes"] if not re.search(rf"\b{e}\b", text)
            ]
            if scope["series"] not in text:
                missing.append(scope["series"])
        elif scope["type"] == "titles":
            missing += [t for t in scope["titles"] if t not in text]
        for c in cl["codes"] or []:
            if not re.search(rf"\b{c}\b", text):
                missing.append(c)
    return missing


# --- oracle ---------------------------------------------------------------------


def spec_codes(spec: dict[str, Any], regions: dict[str, list[str]]) -> list[str]:
    if "region" in spec:
        return list(regions[spec["region"]])
    return list(spec["codes"])


@dataclass
class Effective:
    clause: dict[
        str, Any
    ]  # the clause that is in force (base clause or amendment's new text)
    ref: str  # ref to cite: the base clause, or the amendment clause that carries it
    contract: Contract  # the base contract it belongs to (holder)


def effective_clauses(
    contracts: list[Contract],
) -> tuple[
    list[Effective], list[tuple[str, dict[str, Any] | None, dict[str, Any] | None]]
]:
    """Apply amendments in number order. Returns (effective clauses, amendment touches).

    Each touch is (amendment clause ref, old clause or None, new clause or None).
    """
    bases = {c.cid: c for c in contracts if c.amends is None}
    amendments = sorted(
        (c for c in contracts if c.amends is not None and c.amends.cid in bases),
        key=lambda c: (c.k or 0, c.cid),
    )
    replaced: dict[tuple[str, str], dict[str, Any]] = {}
    added: list[dict[str, Any]] = []
    for a in amendments:
        for cl in a.clauses:
            if cl["kind"] != "amend":
                continue
            if cl["op"] in ("replace", "delete"):
                assert a.amends is not None
                replaced[(a.amends.cid, cl["target"])] = cl
            else:
                added.append(cl)
    eff: list[Effective] = []
    touches: list[tuple[str, dict[str, Any] | None, dict[str, Any] | None]] = []
    for base in bases.values():
        for cl in base.clauses:
            am = replaced.get((base.cid, cl["label"]))
            if am is None:
                eff.append(Effective(cl, clause_ref(cl), base))
            else:
                touches.append((clause_ref(am), cl, am["new"]))
                if am["op"] == "replace":
                    eff.append(Effective(am["new"], clause_ref(am), base))
    for am in added:
        assert am["contract"].amends is not None
        touches.append((clause_ref(am), None, am["new"]))
        eff.append(Effective(am["new"], clause_ref(am), am["contract"].amends))
    return eff, touches


def music_applies(cl: dict[str, Any], title: dict[str, Any]) -> bool:
    scope = cl["scope"]
    if scope["type"] == "all":
        return True
    if scope["type"] == "episodes":
        return bool(
            title["series_id"] == scope["series"]
            and title["episode_no"] in scope["episodes"]
        )
    return bool(title["title_id"] in scope["titles"])


def _music_mentions_series(cl: dict[str, Any], title: dict[str, Any]) -> bool:
    scope = cl["scope"]
    if scope["type"] == "all":
        return True
    if scope["type"] == "episodes":
        return bool(title["series_id"] == scope["series"])
    return bool(title["title_id"] in scope["titles"])


def _touches(
    cl: dict[str, Any] | None,
    terr: str,
    title: dict[str, Any],
    regions: dict[str, list[str]],
) -> bool:
    if cl is None:
        return False
    if cl["kind"] == "grant":
        return terr in spec_codes(cl["spec"], regions)
    if cl["kind"] == "exclusion":
        return terr in cl["codes"]
    if cl["kind"] == "music":
        return music_applies(cl, title) and (cl["codes"] is None or terr in cl["codes"])
    return False


def evaluate(
    title: dict[str, Any],
    terr: str,
    contracts: list[Contract],
    regions: dict[str, list[str]],
    launch_start: date,
    launch_end: date,
) -> tuple[str, list[str], list[str]]:
    """Return (label, clause_refs, reason codes) for one title and territory."""
    days = {
        launch_start + timedelta(days=i)
        for i in range((launch_end - launch_start).days + 1)
    }
    eff, touches = effective_clauses(contracts)
    refs_amend = sorted(
        {
            ref
            for ref, old, new in touches
            if _touches(old, terr, title, regions)
            or _touches(new, terr, title, regions)
        }
    )
    blockers: list[str] = []
    for e in eff:
        cl = e.clause
        if (
            cl["kind"] == "exclusion"
            and terr in cl["codes"]
            and (cl["all_rights"] or "FAST" in cl["rights"])
        ) or (
            cl["kind"] == "music"
            and music_applies(cl, title)
            and (cl["codes"] is None or terr in cl["codes"])
        ):
            blockers.append(e.ref)
    if blockers:
        return "not_cleared", sorted(set(blockers) | set(refs_amend)), ["excluded"]

    grants = [
        e
        for e in eff
        if e.clause["kind"] == "grant" and terr in spec_codes(e.clause["spec"], regions)
    ]
    complete = [
        e
        for e in grants
        if "FAST" in e.clause["rights"]
        and not e.clause["ambiguous"]
        and e.clause["start"] is not None
        and e.clause["end"] is not None
    ]

    def overlap(e: Effective) -> bool:
        return bool(e.clause["start"] <= launch_end and e.clause["end"] >= launch_start)

    exclusive = [e for e in complete if e.clause["exclusive"] and overlap(e)]
    if len({e.contract.holder for e in exclusive}) > 1:
        return "unclear", sorted({e.ref for e in exclusive}), ["conflict"]

    covered: set[date] = set()
    used: list[Effective] = []
    for e in complete:
        window = {
            e.clause["start"] + timedelta(days=i)
            for i in range((e.clause["end"] - e.clause["start"]).days + 1)
        }
        if window & days:
            covered |= window & days
            used.append(e)
    if covered >= days:
        # canonical schema, section 8: a music exception that does not cover the title is not listed
        refs = {e.ref for e in used} | set(refs_amend)
        return "cleared", sorted(refs), ["granted"]

    unclear_refs: list[str] = []
    reasons: list[str] = []
    for e in grants:
        cl = e.clause
        if cl["ambiguous"]:
            if (
                cl["start"] is not None
                and cl["end"] is not None
                and cl["start"] <= launch_start
                and cl["end"] >= launch_end
            ):
                unclear_refs.append(e.ref)
                reasons.append("ambiguous_grant")
        elif "FAST" in cl["rights"] and (cl["start"] is None or cl["end"] is None):
            # canonical schema, U2: a FAST grant with a missing start or end date is unclear
            unclear_refs.append(e.ref)
            reasons.append("missing_date")
    if unclear_refs:
        return "unclear", sorted(set(unclear_refs)), sorted(set(reasons))
    return (
        "not_cleared",
        sorted(
            {e.ref for e in grants if "FAST" in e.clause["rights"]} | set(refs_amend)
        ),
        ["no_grant"],
    )
