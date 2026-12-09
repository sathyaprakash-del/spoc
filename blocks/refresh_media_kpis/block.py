"""Materialize clean viewing and genre-corrected monthly KPIs."""

from datetime import date

from pydantic import BaseModel

from contract.block import Block, BlockContext, BlockResult


class Input(BaseModel):
    as_of_date: date


class Output(BaseModel):
    rows: int
    summary: str


class RefreshMediaKpis(Block[Input, Output]):
    name = "refresh_media_kpis"
    input_model = Input
    output_model = Output

    def run(self, inputs: Input, ctx: BlockContext) -> BlockResult[Output]:
        end = inputs.as_of_date.replace(day=1)
        start = end.replace(year=end.year - 1)
        rows = ctx.store.write_query(
            "clean.viewing_monthly",
            "SELECT v.title_id, g.genre, v.territory, v.month, v.viewing_hours "
            "FROM raw.viewing_monthly v JOIN clean.title_genre g USING(title_id) "
            f"WHERE CAST(v.month || '-01' AS DATE) >= DATE '{start}' "
            f"AND CAST(v.month || '-01' AS DATE) < DATE '{end}'",
        )
        ctx.store.write_query(
            "kpi.viewing_genre_month",
            "SELECT genre, territory, month, sum(viewing_hours) AS viewing_hours, "
            "count(DISTINCT title_id) AS titles FROM clean.viewing_monthly "
            "GROUP BY genre, territory, month",
        )
        return ctx.result(
            Output(rows=rows, summary=f"{rows} clean viewing rows with inferred genre")
        )
