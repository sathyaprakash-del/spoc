/*
 * The Archive to FAST channel's report history: every run of this pipeline, newest first, with the numbers of its
 * report. Open a row to read that run's report. Runs the Trends finder started say so, and name the trend run they used.
 */
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { HistoryRow } from "@/lib/archiveApi";

const when = (t: number) => new Date(t * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
const usd = (v: number) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 1 }).format(v);
const TONE: Record<string, "success" | "danger" | "warning" | "info"> = { complete: "success", failed: "danger", cancelled: "warning", running: "info", queued: "info" };

export function ReportHistory({ rows, activeId, onOpen }: { rows: HistoryRow[]; activeId: string; onOpen: (id: string) => void }) {
  if (!rows.length) return null;
  return (
    <section className="mhist" aria-labelledby="mhist-title">
      <header className="mhist__head">
        <h2 id="mhist-title" className="mrep__h2">Report history</h2>
        <p className="mrep__lead">{`${rows.length} run${rows.length === 1 ? "" : "s"}, newest first. Open one to read its report.`}</p>
      </header>
      <div className="mhist__scroll">
        <table className="mrep__table mrep__table--compact">
          <thead>
            <tr>
              <th>Run</th>
              <th>Started by</th>
              <th>Trend run</th>
              <th className="num">Go channels</th>
              <th className="num">Rights cleared</th>
              <th className="num">Revenue</th>
              <th className="num">Model calls</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} data-selected={r.id === activeId || undefined}>
                <td>{when(r.at)}</td>
                <td>{r.started_by === "Trends finder" ? <Badge tone="info">Trends finder</Badge> : "By hand"}</td>
                <td className="mono">{r.trend_run || "–"}</td>
                <td className="num">{r.go_channels != null ? `${r.go_channels} of ${r.candidate_channels}` : "–"}</td>
                <td className="num">{r.rights_cleared != null && r.queue_pairs ? `${Math.round((100 * r.rights_cleared) / r.queue_pairs)}%` : "–"}</td>
                <td className="num">{r.revenue_usd != null ? usd(r.revenue_usd) : "–"}</td>
                <td className="num">{r.model_calls ?? "–"}</td>
                <td><Badge tone={TONE[r.state] ?? "neutral"}>{r.state}</Badge></td>
                <td>
                  <Button size="sm" variant={r.id === activeId ? "secondary" : "ghost"} disabled={r.state !== "complete"} onClick={() => onOpen(r.id)}>
                    {r.id === activeId ? "Shown" : "Open report"}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
