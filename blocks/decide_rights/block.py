"""decide_rights: cleared, not_cleared or unclear for every title and territory in the queue.

The question: may this title be streamed on a FAST channel in this territory on every
day of the launch week? Rules over parsed clauses, applied in this order:

  1. Amendments are applied in number order to the titles in their own Schedule A. They
     replace or delete only the clauses they name, or add a clause.
  2. not_cleared: an effective exclusion names the territory (for FAST or all rights), or
     a music exception covers the title in the territory.
  3. unclear: two exclusive FAST grants from different rights holders both reach the week,
     or two contracts grant FAST in the territory and one covers the week while the other does not.
  4. cleared: complete FAST grants for the territory together cover every launch day.
  5. unclear: a grant with a missing date that the known date does not rule out, or an
     ambiguous grant (no named right) that covers the whole week.
  6. otherwise not_cleared.

Anything not read with certainty (an `unknown` clause that mentions FAST) can only make a
pair less cleared: such a pair is never cleared. Every decision cites its clauses.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel

from contract.block import Block, BlockContext, BlockResult
from contract.scoring import Evidence

Label = Literal["cleared", "not_cleared", "unclear"]


class Clause(BaseModel):
    contract_id: str
    label: str
    ref: str
    kind: str
    text: str
    rights: list[str] = []
    codes: list[str] = []
    start: date | None = None
    end: date | None = None
    exclusive: bool = False
    ambiguous: bool = False
    conditional: bool = False
    all_rights: bool = False
    scope_type: str | None = None
    scope_series: str = ""
    scope_episodes: list[int] = []
    scope_titles: list[str] = []
    amend_k: int | None = None
    amend_op: str | None = None
    amend_target: str = ""
    amend_base: str = ""
    inner: Clause | None = None


class ContractIn(BaseModel):
    contract_id: str
    amends: str
    titles: list[str]


class DecideRightsInput(BaseModel):
    clauses: list[Clause]
    contracts: list[ContractIn]
    launch_start: date
    launch_end: date


class RightsResult(BaseModel):
    """One record of type "rights" in results.json."""

    title_id: str
    territory: str
    rights: Label
    clause_refs: list[str]
    reason: str
    evidence: list[Evidence]


class DecideRightsOutput(BaseModel):
    results: list[RightsResult]
    counts: dict[str, int]
    summary: str


class DecideRightsSettings(BaseModel):
    cite_amendment_changes: bool = True


@dataclass
class Eff:
    clause: Clause
    ref: str
    holder: str
    source: Clause  # the clause whose text is quoted: the amendment clause or the base clause
    cid: str = ""  # the base contract this clause is in force for
    extra: tuple[str, ...] = ()  # more clauses a composed grant stands on

    @property
    def refs(self) -> list[str]:
        return [self.ref, *self.extra]


def _refs(items: list[Eff]) -> set[str]:
    return {r for e in items for r in e.refs}


def compose_grants(eff: list[Eff]) -> list[Eff]:
    """Join rights, territory and period clauses of one contract into one grant.

    A clause that already states rights, territory and dates is a grant on its own. A contract
    that spreads them over several clauses has one composed grant: the rights named, the
    territories listed and the period given, citing all the clauses it stands on.
    """
    parts: dict[str, list[Eff]] = {}
    out: list[Eff] = []
    for e in eff:
        if e.clause.kind in ("rights", "territory", "period"):
            parts.setdefault(e.cid, []).append(e)
        else:
            out.append(e)
    for cid, items in parts.items():
        rights = [e for e in items if e.clause.kind == "rights"]
        terr = [e for e in items if e.clause.kind == "territory"]
        period = [e for e in items if e.clause.kind == "period"]
        if not rights or not terr:
            continue
        named = sorted({r for e in rights for r in e.clause.rights})
        last = period[-1].clause if period else None
        grant = Clause(
            contract_id=cid,
            label="grant",
            ref=rights[0].ref,
            kind="grant",
            text=" ".join(e.source.text for e in rights + terr + period),
            rights=named,
            codes=sorted({c for e in terr for c in e.clause.codes}),
            start=last.start if last else None,
            end=last.end if last else None,
            ambiguous=not named,
            conditional=any(e.clause.conditional for e in rights),
        )
        used = rights + terr + period
        out.append(
            Eff(
                grant,
                rights[0].ref,
                rights[0].holder,
                rights[0].source,
                cid,
                tuple(r for e in used for r in e.refs if r != rights[0].ref),
            )
        )
    return out


def _music_applies(
    c: Clause, series_id: str, episode_no: int | None, title_id: str
) -> bool:
    if c.scope_type == "episodes":
        return bool(
            series_id and series_id == c.scope_series and episode_no in c.scope_episodes
        )
    if c.scope_type == "titles":
        return title_id in c.scope_titles
    return True


def _touches(
    c: Clause | None, terr: str, series_id: str, episode_no: int | None, title_id: str
) -> bool:
    if c is None:
        return False
    if c.kind in ("grant",):
        return terr in c.codes
    if c.kind == "exclusion":
        return terr in c.codes
    if c.kind == "music":
        return _music_applies(c, series_id, episode_no, title_id) and (
            not c.codes or terr in c.codes
        )
    return False


class DecideRights(Block[DecideRightsInput, DecideRightsOutput]):
    name = "decide_rights"
    input_model = DecideRightsInput
    output_model = DecideRightsOutput
    settings_model = DecideRightsSettings

    def run(
        self, inputs: DecideRightsInput, ctx: BlockContext
    ) -> BlockResult[DecideRightsOutput]:
        settings = DecideRightsSettings.model_validate(ctx.settings)
        days = {
            inputs.launch_start + timedelta(days=i)
            for i in range((inputs.launch_end - inputs.launch_start).days + 1)
        }
        by_contract: dict[str, list[Clause]] = {}
        for cl in inputs.clauses:
            by_contract.setdefault(cl.contract_id, []).append(cl)
        meta = {c.contract_id: c for c in inputs.contracts}
        holders = {
            str(r["contract_id"]): str(r["rights_holder"])
            for r in ctx.store.query(
                "SELECT contract_id, rights_holder FROM raw.contracts"
            )
        }
        links: dict[str, set[str]] = {}
        for r in ctx.store.query(
            "SELECT title_id, contract_id FROM raw.title_contracts"
        ):
            links.setdefault(str(r["title_id"]), set()).add(str(r["contract_id"]))
        for c in inputs.contracts:
            for t in c.titles:
                links.setdefault(t, set()).add(c.contract_id)
        info = {
            str(r["title_id"]): (str(r["series_id"] or ""), r["episode_no"])
            for r in ctx.store.query(
                "SELECT title_id, series_id, episode_no FROM raw.titles"
            )
        }
        queue = ctx.store.query(
            "SELECT title_id, territory FROM raw.rights_queue ORDER BY title_id, territory"
        )

        results: list[RightsResult] = []
        counts: dict[str, int] = {"cleared": 0, "not_cleared": 0, "unclear": 0}
        effective_cache: dict[
            str, tuple[list[Eff], list[tuple[Clause, Clause | None, Clause | None]]]
        ] = {}
        for row in queue:
            tid, terr = str(row["title_id"]), str(row["territory"])
            series_id, ep = info.get(tid, ("", None))
            episode_no = int(ep) if ep is not None else None
            if tid not in effective_cache:
                effective_cache[tid] = self._effective(
                    sorted(links.get(tid, set())), by_contract, meta, holders
                )
            eff, touches = effective_cache[tid]
            label, refs, reason = self._decide(
                eff, touches, terr, series_id, episode_no, tid, days, inputs, settings
            )
            counts[label] += 1
            quotes = {r: e.source.text for e in eff for r in e.refs}
            for touch in touches:
                quotes.setdefault(touch[0].ref, touch[0].text)
            evidence = [
                Evidence(
                    source="contracts",
                    id=ref.split(" ")[0],
                    quote=quotes.get(ref, "")[:300] or None,
                )
                for ref in refs
            ]
            if not evidence:
                evidence = [
                    Evidence(source="rights_queue", id=f"{tid}/{terr}", quote=reason)
                ]
            results.append(
                RightsResult(
                    title_id=tid,
                    territory=terr,
                    rights=label,
                    clause_refs=refs,
                    reason=reason,
                    evidence=evidence,
                )
            )
            ctx.decide(f"{tid}/{terr}", label, reason)
        summary = f"{len(results)} pairs: {counts}"
        ctx.note(summary)
        return ctx.result(
            DecideRightsOutput(results=results, counts=counts, summary=summary)
        )

    @staticmethod
    def _effective(
        contract_ids: list[str],
        by_contract: dict[str, list[Clause]],
        meta: dict[str, ContractIn],
        holders: dict[str, str],
    ) -> tuple[list[Eff], list[tuple[Clause, Clause | None, Clause | None]]]:
        bases = [c for c in contract_ids if c in meta and not meta[c].amends]
        amendments = [c for c in contract_ids if c in meta and meta[c].amends in bases]
        amendments.sort(
            key=lambda c: (
                min(
                    (
                        cl.amend_k or 0
                        for cl in by_contract.get(c, [])
                        if cl.kind == "amend"
                    ),
                    default=0,
                ),
                c,
            )
        )
        replaced: dict[tuple[str, str], Clause] = {}
        added: list[tuple[Clause, str]] = []
        for aid in amendments:
            for cl in by_contract.get(aid, []):
                if cl.kind != "amend":
                    continue
                base = cl.amend_base if cl.amend_base in bases else meta[aid].amends
                if cl.amend_op in ("replace", "delete"):
                    replaced[(base, cl.amend_target)] = cl
                elif cl.amend_op == "add":
                    added.append((cl, base))
        eff: list[Eff] = []
        touches: list[tuple[Clause, Clause | None, Clause | None]] = []
        for bid in bases:
            for cl in by_contract.get(bid, []):
                if cl.kind == "amend":
                    continue
                am = replaced.get((bid, cl.label))
                if am is None:
                    eff.append(Eff(cl, cl.ref, holders.get(bid, bid), cl, bid))
                else:
                    touches.append((am, cl, am.inner))
                    if am.amend_op == "replace" and am.inner is not None:
                        eff.append(
                            Eff(am.inner, am.ref, holders.get(bid, bid), am, bid)
                        )
        for am, base in added:
            if am.inner is not None:
                touches.append((am, None, am.inner))
                eff.append(Eff(am.inner, am.ref, holders.get(base, base), am, base))
        return compose_grants(eff), touches

    @staticmethod
    def _decide(
        eff: list[Eff],
        touches: list[tuple[Clause, Clause | None, Clause | None]],
        terr: str,
        series_id: str,
        episode_no: int | None,
        tid: str,
        days: set[date],
        inputs: DecideRightsInput,
        settings: DecideRightsSettings,
    ) -> tuple[Label, list[str], str]:
        amend_refs = (
            sorted(
                {
                    am.ref
                    for am, old, new in touches
                    if _touches(old, terr, series_id, episode_no, tid)
                    or _touches(new, terr, series_id, episode_no, tid)
                }
            )
            if settings.cite_amendment_changes
            else []
        )
        blockers = [
            e.ref
            for e in eff
            if (
                e.clause.kind == "exclusion"
                and terr in e.clause.codes
                and (e.clause.all_rights or "FAST" in e.clause.rights)
            )
            or (
                e.clause.kind == "music"
                and _music_applies(e.clause, series_id, episode_no, tid)
                and (not e.clause.codes or terr in e.clause.codes)
            )
        ]
        if blockers:
            return (
                "not_cleared",
                sorted(set(blockers) | set(amend_refs)),
                "an exclusion or music exception applies",
            )
        unknown = [e.ref for e in eff if e.clause.kind == "unknown"]
        grants = [e for e in eff if e.clause.kind == "grant" and terr in e.clause.codes]
        complete = [
            e
            for e in grants
            if "FAST" in e.clause.rights
            and not e.clause.ambiguous
            and not e.clause.conditional
            and e.clause.start
            and e.clause.end
        ]

        def reaches(e: Eff) -> bool:
            assert e.clause.start and e.clause.end
            return (
                e.clause.start <= inputs.launch_end
                and e.clause.end >= inputs.launch_start
            )

        exclusive = [e for e in complete if e.clause.exclusive and reaches(e)]
        if len({e.holder for e in exclusive}) > 1:
            return (
                "unclear",
                sorted(_refs(exclusive)),
                "exclusive FAST grants from different rights holders conflict",
            )

        # Two contracts that both grant FAST in the territory but disagree about the launch
        # week (one covers it, the other, for example, ended earlier) conflict.
        def whole_week(e: Eff) -> bool:
            assert e.clause.start and e.clause.end
            return (
                e.clause.start <= inputs.launch_start
                and e.clause.end >= inputs.launch_end
            )

        full = [e for e in complete if whole_week(e)]
        short = [e for e in complete if not whole_week(e)]
        clash = [(f, o) for f in full for o in short if f.cid != o.cid]
        if clash:
            return (
                "unclear",
                sorted(_refs([e for pair in clash for e in pair])),
                "two contracts grant FAST in this territory but disagree about the launch week",
            )
        covered: set[date] = set()
        used: list[Eff] = []
        for e in complete:
            assert e.clause.start and e.clause.end
            window = {
                e.clause.start + timedelta(days=i)
                for i in range((e.clause.end - e.clause.start).days + 1)
            }
            if window & days:
                covered |= window & days
                used.append(e)
        if covered >= days:
            if unknown:
                return (
                    "unclear",
                    sorted(set(unknown) | _refs(used)),
                    "a clause that mentions FAST could not be read",
                )
            refs = _refs(used) | set(amend_refs)
            for e in eff:
                if e.clause.kind == "music" and (
                    e.clause.scope_type == "all"
                    or (
                        e.clause.scope_type == "episodes"
                        and series_id
                        and e.clause.scope_series == series_id
                    )
                    or (
                        e.clause.scope_type == "titles" and tid in e.clause.scope_titles
                    )
                ):
                    refs.add(e.ref)
            return "cleared", sorted(refs), "FAST grants cover every launch-week day"
        vague: list[str] = []
        for e in grants:
            c = e.clause
            if c.ambiguous or (c.conditional and "FAST" in c.rights):
                if (
                    c.start
                    and c.end
                    and c.start <= inputs.launch_start
                    and c.end >= inputs.launch_end
                ):
                    vague.extend(e.refs)
            elif "FAST" in c.rights and (c.start is None or c.end is None):
                ruled_out = (c.start is not None and c.start > inputs.launch_start) or (
                    c.end is not None and c.end < inputs.launch_end
                )
                if not ruled_out:
                    vague.extend(e.refs)
        if vague:
            return (
                "unclear",
                sorted(set(vague)),
                "the grant is ambiguous or has a missing date",
            )
        if unknown:
            return (
                "unclear",
                sorted(set(unknown)),
                "a clause that mentions FAST could not be read",
            )
        fast_refs = _refs([e for e in grants if "FAST" in e.clause.rights])
        return (
            "not_cleared",
            sorted(fast_refs | set(amend_refs)),
            "no contract grants FAST for every launch-week day",
        )


Clause.model_rebuild()
