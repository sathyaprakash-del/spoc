"""parse_contracts: read every contract's text into typed clauses.

Rules read the clause wording (grant, exclusion, music exception, amendment). A clause
that mentions FAST but matches none of the rules is marked `unknown`; if a model is
configured and `use_model` is on, up to `max_model_calls` of those are read by the model.
Anything still unknown is treated cautiously by the rights decision (never cleared).
"""

from __future__ import annotations

import contextlib
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult
from contract.model import ModelError

RIGHTS = ("FAST", "AVOD", "SVOD", "TVOD", "FREE_TV")
MONTH_NAMES = [
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
]  # fmt: skip
MONTHS = {name: i + 1 for i, name in enumerate(MONTH_NAMES)}
MONTHS.update({name[:3]: i + 1 for i, name in enumerate(MONTH_NAMES)})
MONTHS["sept"] = 9
_MONTH_WORDS = "|".join(sorted(MONTHS, key=len, reverse=True))
ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DAY_FIRST = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)? ({_MONTH_WORDS})\.? (\d{{4}})\b", re.I
)
MONTH_FIRST = re.compile(
    rf"\b({_MONTH_WORDS})\.? (\d{{1,2}})(?:st|nd|rd|th)?,? (\d{{4}})\b", re.I
)
CLAUSE_HEAD = re.compile(r"^(?:(A(\d+)) )?(§\d+\.\d+)\s+(.*)$")
AMBIGUOUS_WORDS = (
    "digital",
    "online platform",
    "streaming service",
    "electronic means",
)

ClauseKind = Literal[
    "grant",
    "rights",
    "territory",
    "period",
    "exclusion",
    "music",
    "amend",
    "other",
    "unknown",
]


class ParsedClause(BaseModel):
    contract_id: str
    label: str
    ref: str
    kind: ClauseKind
    text: str
    rights: list[str] = Field(default_factory=list)
    codes: list[str] = Field(default_factory=list)
    start: date | None = None
    end: date | None = None
    exclusive: bool = False
    ambiguous: bool = False
    conditional: bool = False
    all_rights: bool = False
    scope_type: Literal["all", "episodes", "titles"] | None = None
    scope_series: str = ""
    scope_episodes: list[int] = Field(default_factory=list)
    scope_titles: list[str] = Field(default_factory=list)
    amend_k: int | None = None
    amend_op: Literal["replace", "delete", "add"] | None = None
    amend_target: str = ""
    amend_base: str = ""
    inner: ParsedClause | None = None
    method: Literal["rules", "model"] = "rules"


class ParsedContract(BaseModel):
    contract_id: str
    amends: str
    titles: list[str]


class ParseContractsInput(BaseModel):
    """No inputs: contracts are read from the store."""


class ParseContractsOutput(BaseModel):
    clauses: list[ParsedClause]
    contracts: list[ParsedContract]
    unknown_clauses: int
    model_read: int
    summary: str


class ParseContractsSettings(BaseModel):
    folder: str = "contracts"
    use_model: bool = False
    max_model_calls: int = Field(default=40, ge=0)
    batch_size: int = Field(default=20, ge=1, le=100)


class _Extraction(BaseModel):
    """What the model returns for one clause the rules could not read."""

    index: int
    kind: Literal["grant", "exclusion", "music", "other"]
    rights: list[str] = Field(default_factory=list)
    codes: list[str] = Field(default_factory=list)
    start: str | None = None
    end: str | None = None
    ambiguous: bool = False
    all_rights: bool = False


class _Extractions(BaseModel):
    items: list[_Extraction]


def parse_dates(text: str) -> list[tuple[int, date]]:
    """Every date in the text with its position: 2026-01-20, 20 January 2026, January 20, 2026."""
    found: list[tuple[int, date]] = []

    def add(pos: int, year: str, month: int, day: str) -> None:
        with contextlib.suppress(ValueError):
            found.append((pos, date(int(year), month, int(day))))

    for m in ISO_DATE.finditer(text):
        add(m.start(), m.group(1), int(m.group(2)), m.group(3))
    for m in DAY_FIRST.finditer(text):
        add(m.start(), m.group(3), MONTHS[m.group(2).lower()], m.group(1))
    for m in MONTH_FIRST.finditer(text):
        add(m.start(), m.group(3), MONTHS[m.group(1).lower()], m.group(2))
    return sorted(found)


def window_of(text: str) -> tuple[date | None, date | None]:
    """The (start, end) a grant states. One date alone is read from the words before it."""
    dates = parse_dates(text)
    if not dates:
        return None, None
    if len(dates) >= 2:
        values = [d for _, d in dates]
        return min(values[:2]), max(values[:2])
    pos, value = dates[0]
    before = text[max(0, pos - 40) : pos].lower()
    if re.search(r"until|ending|ends|expir|through|up to", before):
        return None, value
    return value, None


def rights_in(text: str) -> list[str]:
    return [r for r in RIGHTS if re.search(rf"\b{r}\b", text)]


def territories_in(text: str, regions: dict[str, list[str]]) -> list[str]:
    codes = {c for codes_ in regions.values() for c in codes_}
    found = {c for c in re.findall(r"\b[A-Z]{2}\b", text) if c in codes}
    for region, members in regions.items():
        if re.search(rf"\b{re.escape(region)}\b", text):
            found |= set(members)
    return sorted(found)


class Known(BaseModel):
    """Ids that exist in the data, so clause text can be read without a fixed id format."""

    titles: set[str] = Field(default_factory=set)
    series: set[str] = Field(default_factory=set)
    contracts: set[str] = Field(default_factory=set)


def words_in(text: str, known: set[str]) -> list[str]:
    """Known ids that appear in the text, in order of appearance."""
    out: list[str] = []
    for w in re.findall(r"[A-Za-z0-9_\-]+", text):
        if w in known and w not in out:
            out.append(w)
    return out


def episode_numbers(text: str) -> list[int]:
    """'3, 5 and 7' or '3-5' or '3 to 5' -> [3, 5, 7] / [3, 4, 5]."""
    out: list[int] = []
    consumed = 0
    for m in re.finditer(r"(\d+)\s*(?:-|–|to|through)\s*(\d+)", text):
        lo, hi = int(m.group(1)), int(m.group(2))
        if lo <= hi and hi - lo < 500:
            out += list(range(lo, hi + 1))
            consumed += 1
    if not consumed:
        out = [int(x) for x in re.findall(r"\d+", text)]
    return sorted(set(out))


def parse_body(
    contract_id: str,
    label: str,
    text: str,
    regions: dict[str, list[str]],
    known: Known | None = None,
) -> ParsedClause:
    """Classify one clause text (not an amendment wrapper) by its wording."""
    lowered = text.lower()
    base = {
        "contract_id": contract_id,
        "label": label,
        "ref": f"{contract_id} {label}",
        "text": text,
    }
    known = known or Known()
    if "music" in lowered and re.search(r"\bnot (?:been )?cleared\b", lowered):
        codes = territories_in(text, regions)
        m_eps = re.search(r"episodes? ([\d,\s\-–]+(?:(?:and|to|through)\s+\d+)?)", text)
        series = words_in(text, known.series) or re.findall(r"\bS\d+\b", text)
        titles = words_in(text, known.titles) or re.findall(r"\bT\d+\b", text)
        if m_eps and series:
            return ParsedClause(
                **base,
                kind="music",
                codes=codes,
                scope_type="episodes",
                scope_series=series[0],
                scope_episodes=episode_numbers(m_eps.group(1)),
            )
        if titles:
            return ParsedClause(
                **base,
                kind="music",
                codes=codes,
                scope_type="titles",
                scope_titles=titles,
            )
        return ParsedClause(**base, kind="music", codes=codes, scope_type="all")
    if re.search(
        r"expressly excludes|no right is granted|not licensed to the licensee|reserved by the licensor and are excluded"
        r"|\bexcluded from\b|\bexcluded in\b|\bshall not exercise\b|\bnot granted\b|does not (?:include|grant|extend)|may not be exhibited|shall not be exhibited",
        lowered,
    ):
        codes = territories_in(text, regions)
        all_rights = lowered.startswith("all rights") or not rights_in(text)
        return ParsedClause(
            **base,
            kind="exclusion",
            rights=rights_in(text),
            codes=codes,
            all_rights=all_rights,
        )
    if re.search(
        r"\bgrants the licensee\b|\blicen[sc]es the titles\b|\bmay exhibit\b|exclusive licen[sc]e"
        r"|\bauthori[sz]es the licensee\b|\bright to (?:exhibit|stream|distribute|broadcast)\b|\bis licen[sc]ed to\b",
        lowered,
    ):
        rights = rights_in(text)
        codes = territories_in(text, regions)
        start, end = window_of(text)
        ambiguous = not rights and any(w in lowered for w in AMBIGUOUS_WORDS)
        exclusive = bool(re.search(r"(?<!non-)\bexclusive\b", lowered))
        if (rights or ambiguous) and codes:
            return ParsedClause(
                **base,
                kind="grant",
                rights=rights,
                codes=codes,
                start=start,
                end=end,
                exclusive=exclusive,
                ambiguous=ambiguous,
            )
    facet = parse_facet(base, text, lowered, regions)
    if facet is not None:
        return facet
    if "retains" in lowered or "remain with the licensor" in lowered:
        return ParsedClause(**base, kind="other")
    if re.search(r"\bFAST\b", text) or (
        "music" in lowered and "cleared" not in lowered
    ):
        return ParsedClause(**base, kind="unknown")
    return ParsedClause(**base, kind="other")


def parse_facet(
    base: dict[str, str],
    text: str,
    lowered: str,
    regions: dict[str, list[str]],
) -> ParsedClause | None:
    """A clause that states only one part of a grant: the rights, the territory or the period.

    Some contracts spread a grant over three clauses. The rights decision joins the parts
    that belong to the same contract.
    """
    rights = rights_in(text)
    codes = territories_in(text, regions)
    dates = parse_dates(text)
    if "music" in lowered:
        return None
    if dates and not codes and not rights:
        start, end = window_of(text)
        return ParsedClause(**base, kind="period", start=start, end=end)
    if (
        re.search(r"licen[sc]e period|licensed from|licensed until", lowered)
        and re.search(r"to be (?:agreed|confirmed)", lowered)
        and not codes
        and not rights
    ):
        return ParsedClause(**base, kind="period")  # both dates still to be agreed
    if codes and not dates and not rights:
        return ParsedClause(**base, kind="territory", codes=codes)
    if rights and not codes and not dates:
        conditional = bool(
            re.search(
                r"subject to|conditional|prior (?:written )?(?:approval|consent)",
                lowered,
            )
        )
        return ParsedClause(
            **base, kind="rights", rights=rights, conditional=conditional
        )
    if (
        not rights
        and not codes
        and not dates
        and re.search(
            r"\brights\b\.|free to (?:the )?viewers?|no charge|funded by advertising",
            lowered,
        )
    ):
        conditional = bool(
            re.search(
                r"subject to|conditional|prior (?:written )?(?:approval|consent)",
                lowered,
            )
        )
        return ParsedClause(
            **base, kind="rights", ambiguous=True, conditional=conditional
        )
    return None


def parse_clause(
    contract_id: str,
    head: re.Match[str],
    body: str,
    regions: dict[str, list[str]],
    known: Known | None = None,
) -> ParsedClause:
    k = int(head.group(2)) if head.group(2) else None
    label = f"{head.group(1)} {head.group(3)}" if head.group(1) else head.group(3)
    if k is None:
        return parse_body(contract_id, label, body, regions, known)
    known = known or Known()
    ref = f"{contract_id} {label}"
    base = {
        "contract_id": contract_id,
        "label": label,
        "ref": ref,
        "text": body,
        "amend_k": k,
    }
    target = re.search(r"§\d+\.\d+", body)
    owners = [c for c in words_in(body, known.contracts) if c != contract_id] or [
        c for c in re.findall(r"\bC\d+\b", body) if c != contract_id
    ]
    lowered = body.lower()
    inner_text = body.split(": ", 1)[1] if ": " in body else ""
    if "replace" in lowered or "shall read as follows" in lowered:
        op: Literal["replace", "delete", "add"] = "replace"
    elif "deleted" in lowered:
        op = "delete"
    elif "added" in lowered or "addition" in lowered:
        op = "add"
    else:
        return ParsedClause(**base, kind="unknown")
    inner = (
        parse_body(contract_id, label, inner_text, regions, known)
        if inner_text
        else None
    )
    return ParsedClause(
        **base,
        kind="amend",
        amend_op=op,
        amend_target=target.group(0) if target and op != "add" else "",
        amend_base=owners[0] if owners else "",
        inner=inner,
    )


def split_clauses(text: str) -> list[tuple[re.Match[str], str]]:
    """The clause lines of a contract, with continuation lines joined on."""
    body = re.split(
        r"^#*\s*Schedule A\b",
        text.split("## Clauses", 1)[-1],
        maxsplit=1,
        flags=re.M | re.I,
    )[0]
    out: list[tuple[re.Match[str], str]] = []
    for line in body.splitlines():
        stripped = line.strip()
        m = CLAUSE_HEAD.match(stripped)
        if m:
            out.append((m, m.group(4)))
        elif stripped and out and not stripped.startswith("#"):
            head, previous = out[-1]
            out[-1] = (head, f"{previous} {stripped}")
    return out


def schedule_titles(text: str, known: Known | None = None) -> list[str]:
    """Title ids in the final Schedule A section: bullet lines, or any known id in the section."""
    match = re.search(r"^#*\s*Schedule A\b.*$", text, re.M | re.I)
    if match is None:
        return []
    part = text[match.end() :]
    listed = [m.group(1) for m in re.finditer(r"^\s*[-*]\s*(\S+)\s*$", part, re.M)]
    if known and known.titles:
        return [t for t in words_in(part, known.titles)]
    return listed


class ParseContracts(Block[ParseContractsInput, ParseContractsOutput]):
    name = "parse_contracts"
    input_model = ParseContractsInput
    output_model = ParseContractsOutput
    settings_model = ParseContractsSettings

    def run(
        self, inputs: ParseContractsInput, ctx: BlockContext
    ) -> BlockResult[ParseContractsOutput]:
        settings = ParseContractsSettings.model_validate(ctx.settings)
        regions: dict[str, list[str]] = {}
        for row in ctx.store.query(
            "SELECT territory_code, region FROM raw.territories"
        ):
            regions.setdefault(str(row["region"]), []).append(
                str(row["territory_code"])
            )
        amends = {
            str(r["contract_id"]): str(r["amends"] or "")
            for r in ctx.store.query("SELECT contract_id, amends FROM raw.contracts")
        }
        known = Known(
            titles={
                str(r["title_id"])
                for r in ctx.store.query("SELECT title_id FROM raw.titles")
            },
            series={
                str(r["series_id"])
                for r in ctx.store.query(
                    "SELECT DISTINCT series_id FROM raw.titles WHERE series_id IS NOT NULL"
                )
            },
            contracts=set(amends),
        )
        docs = {d["id"]: d["text"] for d in ctx.store.documents(settings.folder)}
        clauses: list[ParsedClause] = []
        contracts: list[ParsedContract] = []
        for cid in sorted(docs):
            text = docs[cid]
            contracts.append(
                ParsedContract(
                    contract_id=cid,
                    amends=amends.get(cid, ""),
                    titles=schedule_titles(text, known),
                )
            )
            for head, body in split_clauses(text):
                clauses.append(parse_clause(cid, head, body, regions, known))
        model_read = self._read_unknown_with_model(clauses, regions, settings, ctx)
        unknown = sum(
            1
            for c in clauses
            if c.kind == "unknown" or (c.inner and c.inner.kind == "unknown")
        )
        kinds: dict[str, int] = {}
        for c in clauses:
            kinds[c.kind] = kinds.get(c.kind, 0) + 1
        summary = f"{len(contracts)} contracts, {len(clauses)} clauses {kinds}; {unknown} unknown, {model_read} read by model"
        ctx.note(summary)
        return ctx.result(
            ParseContractsOutput(
                clauses=clauses,
                contracts=contracts,
                unknown_clauses=unknown,
                model_read=model_read,
                summary=summary,
            )
        )

    @staticmethod
    def _read_unknown_with_model(
        clauses: list[ParsedClause],
        regions: dict[str, list[str]],
        settings: ParseContractsSettings,
        ctx: BlockContext,
    ) -> int:
        todo = [c for c in clauses if c.kind == "unknown"]
        if not settings.use_model or not todo:
            return 0
        if ctx.model is None:
            ctx.note(
                "use_model is on but no model is configured: unknown clauses stay unknown"
            )
            return 0
        done = 0
        for call, start in enumerate(range(0, len(todo), settings.batch_size)):
            if call >= settings.max_model_calls:
                ctx.note(
                    f"model call cap reached ({settings.max_model_calls}): the rest stay unknown"
                )
                break
            batch = todo[start : start + settings.batch_size]
            numbered = "\n".join(f"{i}\t{c.text}" for i, c in enumerate(batch))
            try:
                response = ctx.model.complete(
                    [
                        {
                            "role": "system",
                            "content": "Each line is one clause of a content licence: an index, a tab, the clause. "
                            "For every index say whether the clause grants a right, excludes a right, is a music "
                            "exception, or is something else. List the rights (FAST, AVOD, SVOD, TVOD, FREE_TV), "
                            "territory codes and the start and end dates (YYYY-MM-DD, null if not stated). "
                            "Use ambiguous=true when a right is granted without naming it (for example "
                            "'digital platforms'). Answer for every index.",
                        },
                        {"role": "user", "content": numbered},
                    ],
                    schema=_Extractions,
                    max_tokens=4000,
                    purpose=f"read {len(batch)} clauses",
                )
            except ModelError as exc:
                ctx.note(f"model stopped at clause batch {call + 1}: {exc}")
                break
            for got in response.parsed.items:
                if not 0 <= got.index < len(batch):
                    continue
                clause = batch[got.index]
                if ParseContracts._apply(clause, got, regions):
                    done += 1
                    ctx.decide(
                        clause.ref,
                        clause.kind,
                        "read by the model after the rules could not",
                    )
        return done

    @staticmethod
    def _apply(
        clause: ParsedClause, got: _Extraction, regions: dict[str, list[str]]
    ) -> bool:
        codes = sorted(set(got.codes) | set(territories_in(clause.text, regions)))
        try:
            start = date.fromisoformat(got.start) if got.start else None
            end = date.fromisoformat(got.end) if got.end else None
        except ValueError:
            return False
        if got.kind == "other" or not codes:
            clause.kind = "other"
        else:
            clause.kind = got.kind
            clause.rights = [r for r in got.rights if r in RIGHTS]
            clause.codes = codes
            clause.start, clause.end = start, end
            clause.ambiguous = got.ambiguous
            clause.all_rights = got.all_rights
            if got.kind == "music":
                clause.scope_type = "all"
        clause.method = "model"
        return True


ParsedClause.model_rebuild()
