/*
 * Steps 2 to 7 of the launch flow for the theme picked in step 1, stacked on the report page (no tabs).
 * Everything comes from /runs/{id}/themes/{rank}/flow, which reads the dataset's CSV files and the run's saved records.
 */
import { useEffect, useState, type ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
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

type Title = { title: string; ids: string[]; territory: string; decision: string; cleared: number; refs: string[]; reason: string };
const ORDER = ["cleared", "partly cleared", "unclear", "not_cleared"];

/** One row per title: a show's episodes are folded into it. Cleared titles first, unclear and not cleared last. */
function byTitle(rows: RightsRow[]): Title[] {
  const by = new Map<string, Title>();
  for (const r of rows) {
    const t = by.get(r.title) ?? { title: r.title, ids: [], territory: r.territory, decision: "", cleared: 0, refs: [], reason: r.reason };
    t.ids.push(r.title_id);
    if (r.decision === "cleared") t.cleared++;
    t.refs.push(...r.refs.filter((x) => !t.refs.includes(x)));
    if (r.decision !== "cleared" && !t.decision.includes(r.decision)) t.decision += `${t.decision ? "|" : ""}${r.decision}`;
    by.set(r.title, t);
  }
  for (const t of by.values()) {
    const rest = t.decision.split("|").filter(Boolean);
    t.decision = t.cleared === t.ids.length ? "cleared" : t.cleared > 0 ? "partly cleared" : rest.includes("not_cleared") ? "not_cleared" : rest[0] ?? "unclear";
  }
  return [...by.values()].sort((a, b) => ORDER.indexOf(a.decision) - ORDER.indexOf(b.decision) || a.title.localeCompare(b.title));
}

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
  useEffect(() => {
    setError("");
    mediaApi<Flow>(`/runs/${runId}/themes/${rank}/flow`).then(setFlow).catch((e: Error) => setError(e.message));
  }, [runId, rank]);
  if (error) return <p className="muted small">{`The steps for this theme could not be loaded: ${error}`}</p>;
  if (!flow) return <p className="muted small">Loading the steps for this theme…</p>;

  const fit = flow.archive.filter((m) => m.fit);
  const titles = byTitle(flow.rights);
  const count = (d: string) => titles.filter((t) => t.decision === d).length;
  const s = flow.schedule;
  const m = flow.money;
  const short = 1440 - s.loop_minutes;
  // One bar per film or show: a show's episodes are added together
  const adRows = [...s.slots.reduce((m, x) => m.set(x.title, { title: x.title, n: (m.get(x.title)?.n ?? 0) + 1, dur: (m.get(x.title)?.dur ?? 0) + x.dur, ads: (m.get(x.title)?.ads ?? 0) + x.ads }), new Map<string, { title: string; n: number; dur: number; ads: number }>()).values()];
  const adMax = Math.max(1, ...adRows.map((x) => x.dur + x.ads));
  const stopped = !s.enough;

  return (
    <>
      <Step n={2} title="Search the archive" lead="Old titles that match the theme. The agent reads each story summary, because a catalogue label can be wrong.">
        <div className="mrep__kpis">
          <Kpi label="Looked at" value={`${flow.archive.length} titles`} />
          <Kpi label="Fit the theme" value={`${fit.length} titles`} />
          <Kpi label="Left out" value={`${flow.archive.length - fit.length} titles`} />
        </div>
        <div className="mflow__cards">
          {[...flow.archive].sort((x, y) => Number(y.fit) - Number(x.fit)).map((a) => (
            <div key={a.key} className={`mflow__card${a.fit ? "" : " mflow__card--out"}`} aria-disabled={!a.fit || undefined}>
              <b>{a.title}</b> <span className="muted">({a.year})</span>
              <p>{a.why}</p>
              <small>{`${a.kind}${a.episodes > 1 ? `, ${a.episodes} episodes` : ""} · ${a.genre}`}</small>
              <Badge tone={a.fit ? "success" : "neutral"}>{a.fit ? "Included" : "Left out"}</Badge>
              {!a.fit && <small className="mflow__why">{`Why: ${a.agent_note || "the checker did not accept it for this theme"}`}</small>}
            </div>
          ))}
        </div>
      </Step>

      <Step n={3} title="Check the rights" lead="May each title be shown on a free ad-supported channel (FAST) in India on every launch day? Cleared, not cleared or unclear, with the clause read.">
        <div className="mrep__kpis">
          <Kpi label="Cleared" value={count("cleared")} />
          <Kpi label="Not cleared" value={count("not_cleared")} />
          <Kpi label="Partly cleared" value={count("partly cleared")} />
          <Kpi label="Unclear" value={count("unclear")} />
        </div>
        {titles.length === 0 ? (
          <p className="muted small">No title fits this theme, so there is nothing to check.</p>
        ) : (
          <div className="mrep__table-wrap">
            <table className="mrep__table mrep__table--compact">
              <thead><tr><th>Title</th><th>Decision</th><th>Clauses the agent cites</th></tr></thead>
              <tbody>
                {titles.map((t) => (
                  <tr key={t.title}>
                    <td>{t.title}<br /><small className="muted">{t.ids.length > 1 ? `${t.ids.length} episodes · ${t.territory}` : `${t.ids[0]} · ${t.territory}`}</small></td>
                    <td><Badge tone={tone(t.decision)}>{label(t.decision)}</Badge>{t.ids.length > 1 && <small className="muted">{` ${t.cleared} of ${t.ids.length} episodes`}</small>}</td>
                    <td>{t.refs.length ? `${t.refs.slice(0, 3).join(", ")}${t.refs.length > 3 ? ` and ${t.refs.length - 3} more` : ""}` : t.reason || "–"}</td>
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

      <Step n={5} title="Add ad breaks" lead={`The channel is free, so ads pay for it. For every hour of film (rounded up) we add ${s.ad_minutes_per_hour} minutes of ads. So a 128-minute film counts as 3 hours, gets 3 × ${s.ad_minutes_per_hour} = ${3 * s.ad_minutes_per_hour} minutes of ads, and needs a ${128 + 3 * s.ad_minutes_per_hour}-minute slot.`}>
        <p className="mrep__formula">{`Slot = duration + ${s.ad_minutes_per_hour} × (duration ÷ 60, rounded up)`}</p>
        {adRows.length === 0 ? (
          <p className="muted small">No cleared title, so there is nothing to put ads around.</p>
        ) : (
          <div className="mflow__ads">
            {adRows.map((x) => (
              <div key={x.title} className="mflow__ad">
                <div className="mflow__ad-head">
                  <b>{x.title}</b>
                  <span>{`${x.n > 1 ? `${x.n} episodes: ` : ""}${Math.round(x.dur)} + ${Math.round(x.ads)} = `}<b>{`${Math.round(x.dur + x.ads)} min`}</b></span>
                </div>
                <div className="mflow__ad-track" role="img" aria-label={`${x.title}: ${Math.round(x.dur)} minutes of film and ${Math.round(x.ads)} minutes of ads`}>
                  <div className="mflow__ad-bar" style={{ width: `${((x.dur + x.ads) / adMax) * 100}%` }}>
                    <i className="mflow__ad-film" style={{ flex: x.dur }} />
                    <i className="mflow__ad-ads" style={{ flex: x.ads }} />
                  </div>
                </div>
              </div>
            ))}
            <div className="mflow__legend">
              <span><i className="mflow__ad-film" />Film</span>
              <span><i className="mflow__ad-ads" />Ads</span>
            </div>
          </div>
        )}
        <p>{`Total for one loop of all cleared titles: ${hm(s.loop_minutes)} ${s.enough ? "(more than 24h, good)" : "(less than 24h, too short)"}`}</p>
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
