"""Build a runtime graph entirely from public Media inputs."""

from typing import Any

from pydantic import BaseModel

from contract.block import Block, BlockContext, BlockResult
from contract.graph import EdgeSpec, GraphFile, NodeSpec


class Input(BaseModel):
    clauses: list[dict[str, Any]]


class Output(BaseModel):
    graph: GraphFile
    summary: str


class BuildMediaGraph(Block[Input, Output]):
    name = "build_media_graph"
    input_model = Input
    output_model = Output

    def run(self, inputs: Input, ctx: BlockContext) -> BlockResult[Output]:
        nodes: dict[str, NodeSpec] = {}
        edges = []
        for table, field, kind in [
            ("titles", "title_id", "title"),
            ("contracts", "contract_id", "contract"),
            ("territories", "territory_code", "territory"),
        ]:
            for row in ctx.store.query(f"SELECT * FROM raw.{table}"):
                ident = str(row[field])
                nodes[ident] = NodeSpec(id=ident, type=kind, props=dict(row))
                if kind == "title" and row.get("series_id"):
                    series = str(row["series_id"])
                    nodes.setdefault(series, NodeSpec(id=series, type="series"))
                    edges.append(EdgeSpec(source=ident, target=series, type="part_of"))
                if kind == "contract":
                    holder = "holder:" + str(row["rights_holder"])
                    nodes.setdefault(
                        holder,
                        NodeSpec(
                            id=holder,
                            type="rights_holder",
                            props={"name": str(row["rights_holder"])},
                        ),
                    )
                    edges.append(EdgeSpec(source=ident, target=holder, type="held_by"))
                if kind == "territory":
                    region = "region:" + str(row["region"])
                    nodes.setdefault(
                        region,
                        NodeSpec(
                            id=region, type="region", props={"name": str(row["region"])}
                        ),
                    )
                    edges.append(
                        EdgeSpec(source=ident, target=region, type="belongs_to_region")
                    )
                if kind == "contract" and row.get("amends"):
                    edges.append(
                        EdgeSpec(source=ident, target=str(row["amends"]), type="amends")
                    )
        for c in inputs.clauses:
            nodes[c["ref"]] = NodeSpec(
                id=c["ref"],
                type="clause",
                props={"text": c["text"], "source": f"contracts/{c['contract_id']}.md"},
            )
            edges.append(
                EdgeSpec(
                    source=c["contract_id"], target=c["ref"], type="contains_clause"
                )
            )
        for c in inputs.clauses:
            target = f"{c.get('amend_base')} {c.get('amend_target')}"
            if c.get("amend_op") == "replace" and target in nodes:
                edges.append(EdgeSpec(source=c["ref"], target=target, type="replaces"))
            for territory in c.get("codes", []):
                if territory in nodes:
                    relation = (
                        "excludes_in"
                        if c["kind"] == "exclusion"
                        else "mentions_territory"
                    )
                    edges.append(
                        EdgeSpec(source=c["ref"], target=territory, type=relation)
                    )
        for row in ctx.store.query("SELECT * FROM raw.title_contracts"):
            edges.append(
                EdgeSpec(
                    source=str(row["title_id"]),
                    target=str(row["contract_id"]),
                    type="licensed_by",
                )
            )
        graph = GraphFile(nodes=list(nodes.values()), edges=edges)
        return ctx.result(
            Output(
                graph=graph,
                summary=f"Public graph: {len(nodes)} nodes, {len(edges)} edges",
            )
        )
