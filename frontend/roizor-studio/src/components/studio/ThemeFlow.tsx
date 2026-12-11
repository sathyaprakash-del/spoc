/*
 * Steps 2 to 7 of the launch flow for the theme picked in step 1, stacked on the report page (no tabs).
 * Everything comes from /runs/{id}/themes/{rank}/flow, which reads the dataset's CSV files and the run's saved records.
 */
import { useEffect, useState, type ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { mediaApi } from "@/lib/mediaApi";
import { ScheduleTimeline, type TimelineBlock } from "./ScheduleTimeline";

type Match = { kind: string; key: string; title: string; year: number; genre: string; cast: string; episodes: number; why: string; agent_note?: string; fit: boolean };
type RightsRow = { title_id: string; title: string; territory: string; decision: string; refs: string[]; reason: string };
type Slot = { title_id: string; title: string; dur: number; ads: number };
type MoneyRow = { title_id: string; title: string; genre: string; weekly_hours: number; fill: number; cpm: number; revenue: number; prep: number };
export type Flow = {
  theme: string;
  launch: string[];
  archive: Match[];
  rights: RightsRow[];
  schedule: { enough: boolean; loop_minutes: number; titles: number; slots: Slot[]; days: { day: string; blocks: TimelineBlock[] }[]; ad_minutes_per_hour: number };
  money: { uplift: number; uplift_from: Record<string, number>; titles: MoneyRow[]; revenue: number; cost: number; stream_cost: number; go: boolean };
};

const usd = (v: number) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(v);
const hm = (m: number) => `${Math.floor(m / 60)}h ${String(Math.round(m % 60)).padStart(2, "0")}m`;
const tone = (d: string) => (d === "cleared" ? "success" : d === "not_cleared" ? "danger" : "warning");
const label = (d: string) => d.replaceAll("_", " ");

function Step({ n, title, lead, children }: { n: number; title: string; lead: string; children: ReactNode }) {
  return (
    <section className="mrep__section" aria-labelledby={`mflow-${n}`}>
      <header className="mrep__section-head">
        <span className="mrep__section-icon" aria-hidden>{n}</span>
        <div>
          <h2 id={`mflow-${n}`} className="mrep__h2">{`Step ${n}: ${title}`}</h2>
          <p className="mrep__lead">{lead}</p>
        </div>
      </header>
      <div className="mrep__box">{children}</div>
    </section>
  );
}

const Kpi = ({ label: l, value, note }: { label: string; value: ReactNode; note?: string }) => (
  <div className="mrep__kpi">
    <span className="mrep__kpi-label">{l}</span>
    <span className="mrep__kpi-value">{value}</span>
    {note && <span className="mrep__kpi-note">{note}</span>}
  </div>
);

export function ThemeFlow({ runId, rank }: { runId: string; rank: string }) {
  const [flow, setFlow] = useState<Flow | null>(null);
  const [error, setError] = useState("");
  const [showOut, setShowOut] = useState(false);
  useEffect(() => {
    setError("");
    mediaApi<Flow>(`/runs/${runId}/themes/${rank}/flow`).then(setFlow).catch((e: Error) => setError(e.message));
  }, [runId, rank]);
  if (error) return <p className="muted small">{`The steps for this theme could not be loaded: ${error}`}</p>;
  if (!flow) return <p className="muted small">Loading the steps for this theme…</p>;

  const fit = flow.archive.filter((m) => m.fit);
  const count = (d: string) => flow.rights.filter((r) => r.decision === d).length;
  const s = flow.schedule;
  const m = flow.money;
  const short = 1440 - s.loop_minutes;
  const stopped = !s.enough;

  return (
    <>
      <Step n={2} title="Search the archive" lead="Old titles that match the theme. The agent reads each story summary, because a catalogue label can be wrong.">
        <div className="mrep__kpis">
          <Kpi label="Looked at" value={`${flow.archive.length} titles`} />
          <Kpi label="Fit the theme" value={`${fit.length} titles`} />
          <Kpi label="Left out" value={`${flow.archive.length - fit.length} titles`} />
        </div>
        {flow.archive.length > fit.length && (
          <div>
            <Button variant="secondary" size="sm" onClick={() => setShowOut((v) => !v)}>
              {showOut ? "Hide the titles left out" : `Show the ${flow.archive.length - fit.length} titles left out`}
            </Button>
          </div>
        )}
        <div className="mflow__cards">
          {flow.archive.filter((a) => a.fit || showOut).map((a) => (
            <div key={a.key} className={`mflow__card${a.fit ? "" : " mflow__card--out"}`}>
              <b>{a.title}</b> <span className="muted">({a.year})</span>
              <p>{a.why}</p>
              <small>{`${a.kind}${a.episodes > 1 ? `, ${a.episodes} episodes` : ""} · ${a.genre}`}</small>
              <Badge tone={a.fit ? "success" : "neutral"}>{a.fit ? "Included" : `Left out${a.agent_note ? `: ${a.agent_note}` : ""}`}</Badge>
            </div>
          ))}
        </div>
      </Step>

      <Step n={3} title="Check the rights" lead="May each title be shown on a free ad-supported channel (FAST) in India on every launch day? Cleared, not cleared or unclear, with the clause read.">
        <div className="mrep__kpis">
          <Kpi label="Cleared" value={count("cleared")} />
          <Kpi label="Not cleared" value={count("not_cleared")} />
          <Kpi label="Unclear" value={count("unclear")} />
        </div>
        {flow.rights.length === 0 ? (
          <p className="muted small">No title fits this theme, so there is nothing to check.</p>
        ) : (
          <div className="mrep__table-wrap">
            <table className="mrep__table mrep__table--compact">
              <thead><tr><th>Title</th><th>Decision</th><th>Clauses the agent cites</th></tr></thead>
              <tbody>
                {flow.rights.map((r) => (
                  <tr key={`${r.title_id}-${r.territory}`}>
                    <td>{r.title}<br /><small className="muted">{`${r.title_id} · ${r.territory}`}</small></td>
                    <td><Badge tone={tone(r.decision)}>{label(r.decision)}</Badge></td>
                    <td>{r.refs.join(", ") || r.reason || "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Step>

      <Step n={4} title="Build the 7-day schedule" lead={`A channel plays non-stop for 7 days (${flow.launch[0]} to ${flow.launch[1]}) and no title restarts within 24 hours, so the cleared titles must fill at least 24 hours.`}>
        {stopped ? (
          <div className="mrep__notice" role="note">
            <span>{`Cannot build: ${s.titles} cleared title${s.titles === 1 ? "" : "s"} give ${hm(s.loop_minutes)} of programming with ads, ${hm(Math.max(0, short))} short of the 24h needed. The agent stops here and flags the theme.`}</span>
          </div>
        ) : (
          <ScheduleTimeline
            label={`Schedule for ${flow.theme}`}
            source="Source: the theme flow, built from the dataset's CSV files"
            fileName={`media-schedule-${flow.theme}.csv`}
            days={s.days.map((d) => {
              const dt = new Date(`${d.day}T00:00`);
              return { day: d.day, label: dt.toLocaleDateString("en-GB", { weekday: "short" }), sub: dt.toLocaleDateString("en-GB", { day: "numeric", month: "short" }), blocks: d.blocks };
            })}
          />
        )}
      </Step>

      <Step n={5} title="Add ad breaks" lead={`The channel is free, so ads pay for it. Each hour of film, rounded up, gets ${s.ad_minutes_per_hour} minutes of ads.`}>
        {s.slots.length === 0 ? (
          <p className="muted small">No cleared title, so no ad breaks.</p>
        ) : (
          <div className="mrep__table-wrap">
            <table className="mrep__table mrep__table--compact">
              <thead><tr><th>Title</th><th className="num">Film</th><th className="num">Ads</th><th className="num">Slot</th></tr></thead>
              <tbody>
                {s.slots.map((x) => (
                  <tr key={x.title_id}>
                    <td>{x.title}</td>
                    <td className="num">{hm(x.dur)}</td>
                    <td className="num">{`${x.ads} min`}</td>
                    <td className="num">{hm(x.dur + x.ads)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Step>

      <Step n={6} title="Money check" lead="Forecast revenue from viewing hours, ad fill rate and CPM, against preparing the titles and a week of streaming.">
        <div className="mrep__kpis">
          <Kpi label="Revenue" value={usd(m.revenue)} />
          <Kpi label="Cost" value={usd(m.cost)} note={`${usd(m.stream_cost)} streaming`} />
          <Kpi label="Margin" value={usd(m.revenue - m.cost)} />
          <Kpi label="Trend uplift" value={`${m.uplift.toFixed(2)}×`} note={Object.keys(m.uplift_from).length ? Object.keys(m.uplift_from).join(", ") : "no weekly search interest for this theme's names"} />
        </div>
        {m.titles.length > 0 && (
          <div className="mrep__table-wrap">
            <table className="mrep__table mrep__table--compact">
              <thead><tr><th>Title</th><th className="num">Weekly hours</th><th className="num">Fill</th><th className="num">CPM</th><th className="num">Revenue</th><th className="num">Prep</th></tr></thead>
              <tbody>
                {m.titles.map((t) => (
                  <tr key={t.title_id}>
                    <td>{t.title}</td>
                    <td className="num">{Math.round(t.weekly_hours).toLocaleString("en-IN")}</td>
                    <td className="num">{`${Math.round(t.fill * 100)}%`}</td>
                    <td className="num">{usd(t.cpm)}</td>
                    <td className="num">{usd(t.revenue)}</td>
                    <td className="num">{usd(t.prep)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Step>

      <Step n={7} title="Approve and launch" lead="The agent never goes live alone: the programming head approves first, and only a Go goes forward.">
        <p><Badge tone={m.go ? "success" : "danger"}>{m.go ? "Go" : "No go"}</Badge>{" "}{m.go ? "The schedule works and revenue beats cost." : stopped ? "No complete 7-day schedule for this theme." : "Revenue does not beat cost."}</p>
        <p className="muted small">Approval of this run's channels is requested with the button at the top of the report.</p>
      </Step>
    </>
  );
}
