"""Guard complete queue coverage and clearance provenance before selection."""

import re
from collections import Counter
from datetime import date
from typing import Any

from pydantic import BaseModel

from contract.block import Block, BlockContext, BlockResult


class Input(BaseModel):
    rights: list[dict[str, Any]]
    clauses: list[dict[str, Any]]
    contracts: list[dict[str, Any]]
    launch_start: date
    launch_end: date


class Output(BaseModel):
    results: list[dict[str, Any]]
    issues: list[str]
    summary: str


class VerifyRightsEvidence(Block[Input, Output]):
    name = "verify_rights_evidence"
    input_model = Input
    output_model = Output

    def run(self, inputs: Input, ctx: BlockContext) -> BlockResult[Output]:
        queue = {
            (str(r["title_id"]), str(r["territory"]))
            for r in ctx.store.query("SELECT * FROM raw.rights_queue")
        }
        counts = Counter((r["title_id"], r["territory"]) for r in inputs.rights)
        if set(counts) != queue or any(v != 1 for v in counts.values()):
            raise ValueError(
                "Rights must contain exactly one result for every queue pair"
            )
        clauses = {c["ref"]: c for c in inputs.clauses}
        documents = {d["id"]: d["text"] for d in ctx.store.documents("contracts")}
        document_titles = {
            cid: set(
                re.findall(r"\bT\d{4}\b", text.split("## Schedule A: Titles", 1)[1])
            )
            if "## Schedule A: Titles" in text
            else set()
            for cid, text in documents.items()
        }
        links = {
            (str(r["title_id"]), str(r["contract_id"]))
            for r in ctx.store.query("SELECT * FROM raw.title_contracts")
        }
        bases = {
            c["contract_id"]: c.get("amends") or c["contract_id"]
            for c in inputs.contracts
        }
        results, issues = [], []
        for original in inputs.rights:
            r = dict(original)
            invalid = []
            groups: dict[str, list[dict[str, Any]]] = {}
            for ref in r.get("clause_refs", []):
                clause = clauses.get(ref)
                cid = str(ref).split(" ")[0]
                if (
                    not clause
                    or (r["title_id"], cid) not in links
                    or r["title_id"] not in document_titles.get(cid, set())
                    or " ".join(clause["text"].split())
                    not in " ".join(documents.get(cid, "").split())
                ):
                    invalid.append(ref)
                    continue
                groups.setdefault(bases.get(cid, cid), []).append(
                    clause.get("inner") or clause
                )
            supported = False
            for group in groups.values():
                fast = any(
                    "FAST" in c.get("rights", [])
                    and not c.get("conditional")
                    and not c.get("ambiguous")
                    for c in group
                )
                territory = any(r["territory"] in c.get("codes", []) for c in group)
                starts = [
                    date.fromisoformat(str(c["start"])) for c in group if c.get("start")
                ]
                ends = [
                    date.fromisoformat(str(c["end"])) for c in group if c.get("end")
                ]
                supported |= bool(
                    fast
                    and territory
                    and starts
                    and ends
                    and min(starts) <= inputs.launch_start
                    and max(ends) >= inputs.launch_end
                )
            if r["rights"] == "cleared" and (invalid or not supported):
                r["rights"] = "unclear"
                r["reason"] = "Clearance held: missing or unsupported source proof"
                issues.append(f"{r['title_id']}|{r['territory']}: {r['reason']}")
            results.append(r)
        return ctx.result(
            Output(
                results=results,
                issues=issues,
                summary=f"Verified {len(results)} rights pairs; {len(issues)} held",
            )
        )
