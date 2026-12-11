/*
 * The FAST channel report: one page that takes a trend theme from idea to launch.
 *
 * 1 Header – run, revision and dataset date; Download and Request approval
 * 2 Step 1 – the Go themes to pick from, and the last 10 days of the picked theme
 * 3 Steps 2 to 7 – archive, rights, schedule, ad breaks, money, approval (ThemeFlow)
 * 4 How this report was made – the flow's steps with this run's figures
 *
 * Every figure comes from the saved run and the dataset's CSV files; nothing is estimated.
 */
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Popover } from "@/components/ui/popover";
import { Badge } from "@/components/ui/badge";
import type { RunTrends } from "@/lib/archiveApi";
import { Button } from "@/components/ui/button";
import { Icon } from "./Icon";

import { ChartCard, ColumnChart } from "./ReportCharts";

import { ThemeFlow } from "./ThemeFlow";
import type { ThemeMatch, ThemeRecord, ThemeRow } from "@/lib/trendsApi";
import { mediaApi } from "@/lib/mediaApi";
import { AlertIcon, BadgeCheckIcon, CalendarClockIcon, PackageCheckIcon, RocketIcon, TrendingUpIcon, CalendarIcon, ChevronDownIcon, ClockIcon, DatabaseIcon, FileSpreadsheetIcon, HistoryIcon, MediaIcon, PrinterIcon, UserCheckIcon, DownloadIcon, ShieldCheckIcon } from "@/lib/icons";

type Paged = { items: any[]; total: number };
export type Insights = {
  rights_by_territory: { territory: string; cleared: number; unclear: number; not_cleared: number }[];
  rights_by_reason: { label: string; reason: string; count: number }[];
  schedule_hours_by_day: Record<string, { day: string; hours: number }[]>;
};

export type MediaReportProps = {
  runId: string;
  /** Where each channel came from: its trend, language and state, and what the state rule left out */
  lineage?: RunTrends | null;
  run: { revision: number; datasetAsOf?: string; updated: number; modelCalls?: number; costUsd?: number };
  summary: any;
  channels: any[];
  rights: Paged;
  slots: Paged;
  /** The rights breakdowns behind the findings and the rights charts; null if they could not be loaded */
  insights: Insights | null;
  /** A new page or filter of the rights or slot table is on its way */
  rightsBusy?: boolean;
  slotsBusy?: boolean;
  channel: string;
  onChannel: (id: string) => void;
  label: string;
  onLabel: (label: string) => void;
  territory: string;
  onTerritory: (t: string) => void;
  offset: number;
  onOffset: (n: number) => void;
  slotOffset: number;
  onSlotOffset: (n: number) => void;
  rightsQuery: string;
  onRightsQuery: (q: string) => void;
  slotDay: string;
  onSlotDay: (day: string) => void;
  slotQuery: string;
  onSlotQuery: (q: string) => void;
  onEvidence: (e: any) => void;
  onStep: (id: string) => void;
  onManage: () => void;
  approve: { disabled: boolean; busy: boolean; onClick: () => void; why?: string };
};

/** Print rules for the PDF copy: light, A4 landscape, controls hidden, sections kept whole */
const PRINT_CSS = `
@page { size: A4 landscape; margin: 12mm; }
html, body { background: #fff !important; }
body.mrep-print { margin: 0; padding: 0; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body.mrep-print .mrep { max-width: none; margin: 0; padding: 0; gap: 28px; }
body.mrep-print .ui-button, body.mrep-print .ui-seg, body.mrep-print .mrep__section-action, body.mrep-print .mrep__filters,
body.mrep-print .mrep__foot, body.mrep-print .mrep__notice, body.mrep-print .rtl__tools, body.mrep-print .mrep__dl,
body.mrep-print .rtl__foot span:last-child, body.mrep-print .media-dashboard__bar .ui-button { display: none !important; }
body.mrep-print .mrep__print-meta { display: block !important; }
body.mrep-print .mrep__table-wrap { overflow: visible; }
body.mrep-print .mrep__section, body.mrep-print .rcard, body.mrep-print .mrep__kpis, body.mrep-print .rtl__chart, body.mrep-print tr, body.mrep-print .mrep__hero { break-inside: avoid; }
body.mrep-print .mrep__section { break-before: auto; }
`;
const usd = (v: number, compact = false) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: compact ? "compact" : "standard", maximumFractionDigits: compact ? 1 : 0 }).format(v);
const num = (v: number) => v.toLocaleString("en-US");
/** Territory codes are ISO 3166 (e.g. "MU"); shown as the country's name ("Mauritius"), the code if unknown */
const regionNames = typeof Intl !== "undefined" && "DisplayNames" in Intl ? new Intl.DisplayNames(["en"], { type: "region" }) : null;
export const place = (code: string) => {
  try {
    return (code && regionNames?.of(String(code).toUpperCase())) || code;
  } catch {
    return code;
  }
};

function minutesBetween(a: string, b: string) {
  const m = (Date.parse(`${b}:00Z`) - Date.parse(`${a}:00Z`)) / 60000;
  return Number.isFinite(m) ? m : null;
}
function ago(seconds: number) {
  const s = Math.max(0, Date.now() / 1000 - seconds);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

/** A report section: its title and one line on what it shows, then the content in a bordered box */
function Section({ id, title, lead, action, children, plain, icon }: { id: string; title: string; lead?: string; action?: ReactNode; children: ReactNode; plain?: boolean; icon?: typeof ShieldCheckIcon }) {
  return (
    <section className="mrep__section" aria-labelledby={id}>
      <header className="mrep__section-head">
        {icon && (
          <span className="mrep__section-icon" aria-hidden>
            <Icon icon={icon} size={18} />
          </span>
        )}
        <div>
          <h2 id={id} className="mrep__h2">{title}</h2>
          {lead && <p className="mrep__lead">{lead}</p>}
        </div>
        {action && <div className="mrep__section-action">{action}</div>}
      </header>
      {plain ? children : <div className="mrep__box">{children}</div>}
    </section>
  );
}

type RunThemes = { themes: (ThemeRow & { matches: ThemeMatch[] })[]; records: ThemeRecord[]; totals: { themes: number; matches: number; in_channel: number; ready: number; rejected: number } };

export function MediaReport(p: MediaReportProps) {
  const s = p.summary ?? {};
  const go = p.channels.filter((c) => c.decision === "go");
  const sorted = useMemo(
    () => [...p.channels].sort((a, b) => (a.decision === b.decision ? b.revenue - b.cost - (a.revenue - a.cost) : a.decision === "go" ? -1 : 1)),
    [p.channels],
  );
  // Step 1 lists the run's trend themes that have a description, strongest first (a theme is a kind of film, a person is not)
  const [themeData, setThemeData] = useState<RunThemes | null>(null);
  useEffect(() => {
    mediaApi<RunThemes>(`/runs/${p.runId}/themes`).then(setThemeData).catch(() => setThemeData(null));
  }, [p.runId]);
  const [pickedTheme, setPickedTheme] = useState("");
  const topThemes = useMemo(() => (themeData?.themes ?? []).filter((t) => t.description && t.go).sort((x, y) => Number(y.score) - Number(x.score)).slice(0, 10), [themeData]);
  // The picked theme's records from the run's data, counted per day over the 10 days up to the newest record
  const picked = topThemes.find((t) => t.rank === pickedTheme) ?? topThemes[0];
  const pickedView = useMemo(() => {
    if (!picked || !themeData) return null;
    const recs = themeData.records.filter((r) => r.region === picked.region && r.theme.split(";").map((x) => x.trim()).includes(picked.theme));
    const day = (r: ThemeRecord) => r.date.slice(0, 10);
    const end = themeData.records.map(day).filter(Boolean).sort().pop();
    if (!end) return null;
    const days = Array.from({ length: 10 }, (_, i) => new Date(new Date(`${end}T00:00:00Z`).getTime() - (9 - i) * 864e5).toISOString().slice(0, 10));
    const per = days.map((d) => ({ d, n: recs.filter((r) => day(r) === d).length, views: recs.filter((r) => day(r) === d).reduce((a, r) => a + Number(r.views || 0), 0) }));
    const recent = recs.filter((r) => day(r) >= days[0]).sort((a, b) => b.date.localeCompare(a.date));
    return { recs, per, recent, from: days[0], end };
  }, [picked, themeData]);
  // Downloads: the whole report as a print-ready PDF, and the run's records as CSV
  const reportRef = useRef<HTMLDivElement>(null);
  const [dlOpen, setDlOpen] = useState(false);
  const [dlBusy, setDlBusy] = useState("");
  const [dlError, setDlError] = useState("");
  const week = useMemo(() => {
    const span: [string, string] | null = s.launch_week ?? null;
    if (!span) return "";
    const f = new Date(`${span[0]}T00:00`);
    const l = new Date(`${span[1]}T00:00`);
    const sameMonth = f.getMonth() === l.getMonth();
    return `${f.getDate()}${sameMonth ? "" : ` ${f.toLocaleDateString("en-GB", { month: "short" })}`}–${l.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}`;
  }, [s.launch_week]);
  const saveCsv = (name: string, head: string[], rows: (string | number)[][]) => {
    const cell = (v: string | number) => (/[",\n]/.test(String(v)) ? `"${String(v).replaceAll('"', '""')}"` : String(v));
    const url = URL.createObjectURL(new Blob([[head, ...rows].map((r) => r.map(cell).join(",")).join("\n")], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
  };
  const fetchAll = async (kind: string) => {
    const out: any[] = [];
    for (let offset = 0; ; offset += 200) {
      const page = await mediaApi<Paged>(`/runs/${p.runId}/records/${kind}?offset=${offset}&limit=200`);
      out.push(...page.items);
      if (!page.items.length || out.length >= page.total) return out;
    }
  };
  const chanOf = (id: string) => p.channels.find((c) => c.channel_id === id);
  const download = async (what: "pdf" | "decisions" | "schedule" | "rights") => {
    setDlError("");
    setDlBusy(what);
    try {
      if (what === "pdf") printReport();
      if (what === "decisions")
        saveCsv(
          `media-launch-decisions-${p.runId}.csv`,
          ["channel_id", "theme", "territory", "country", "decision", "uplift", "slot_hours", "revenue_usd", "cost_usd", "margin_usd", "reason"],
          sorted.map((c) => [c.channel_id, c.topic, c.territory, place(c.territory), c.decision, c.uplift, c.slot_hours, c.revenue, c.cost, c.revenue - c.cost, String(c.reason)]),
        );
      if (what === "schedule") {
        const rows = await fetchAll("schedule");
        saveCsv(
          `media-schedules-${p.runId}.csv`,
          ["channel_id", "theme", "country", "start", "end", "title_id", "length_min"],
          rows.map((r) => [r.channel_id, chanOf(r.channel_id)?.topic ?? "", place(chanOf(r.channel_id)?.territory ?? ""), r.start_ts, r.end_ts, r.title_id, minutesBetween(r.start_ts, r.end_ts) ?? ""]),
        );
      }
      if (what === "rights") {
        const rows = await fetchAll("rights");
        saveCsv(
          `media-rights-${p.runId}.csv`,
          ["title_id", "territory", "country", "rights", "reason", "evidence"],
          rows.map((r) => [r.title_id, r.territory, place(r.territory), r.rights, r.reason ?? "", (r.evidence ?? []).map((e: any) => e.id).join("; ")]),
        );
      }
      setDlOpen(false);
    } catch (e: any) {
      setDlError(e?.message ?? "The download failed. Try again.");
    } finally {
      setDlBusy("");
    }
  };
  // A clean copy of the report in its own window, with the app's styles and print rules, for Print or Save as PDF
  const printReport = () => {
    const root = reportRef.current;
    if (!root) return;
    const w = window.open("", "_blank");
    if (!w) throw new Error("Allow pop-ups for this site to save the report as PDF.");
    const styles = [...document.querySelectorAll('style, link[rel="stylesheet"]')].map((n) => n.outerHTML).join("\n");
    const stamp = new Date().toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
    w.document.write(
      `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>FAST channel report · ${p.runId.slice(0, 8)}</title><base href="${location.origin}/">${styles}<style>${PRINT_CSS}</style></head><body class="mrep-print">${root.outerHTML.replace("__GENERATED__", stamp)}</body></html>`,
    );
    w.document.close();
    const go = () => {
      w.focus();
      w.print();
    };
    if (w.document.readyState === "complete") setTimeout(go, 500);
    else w.addEventListener("load", () => setTimeout(go, 300));
  };
  const dlItems: { id: "pdf" | "decisions" | "schedule" | "rights"; icon: typeof PrinterIcon; label: string; desc: string }[] = [
    { id: "pdf", icon: PrinterIcon, label: "Full report (PDF)", desc: "Every section as shown, ready to print or save as PDF" },
    { id: "decisions", icon: FileSpreadsheetIcon, label: "Launch decisions (CSV)", desc: `${p.channels.length} channels with economics and reasons` },
    { id: "schedule", icon: FileSpreadsheetIcon, label: "Schedules (CSV)", desc: `${num(s.schedule_slots ?? 0)} slots across every Go channel` },
    { id: "rights", icon: FileSpreadsheetIcon, label: "Rights decisions (CSV)", desc: `${num(s.queue_pairs ?? 0)} title–territory pairs with evidence` },
  ];
  const facts = [
    { icon: CalendarIcon, label: "Launch week", value: week || "—" },
    { icon: DatabaseIcon, label: "Data as of", value: p.run.datasetAsOf ?? "—" },
    { icon: HistoryIcon, label: "Revision", value: `Revision ${p.run.revision}` },
    { icon: ClockIcon, label: "Last run", value: ago(p.run.updated) },
  ];

  return (
    <div className="mrep" ref={reportRef}>
      {/* 1 Header */}
      <header className="mrep__hero">
        <div className="mrep__hero-main">
          <div className="mrep__titles">
            <p className="mrep__eyebrow">
              <Icon icon={MediaIcon} size={14} /> Launch report · FAST channels
            </p>
            <div className="mrep__title-row">
              <h1 className="mrep__h1">FAST channel report</h1>
              <Badge tone="success" icon={BadgeCheckIcon}>Complete</Badge>
            </div>
          </div>
          <div className="mrep__actions">
            <span className="mrep__dl">
              <Button
                variant="secondary"
                size="sm"
                icon={<Icon icon={DownloadIcon} />}
                iconRight={<Icon icon={ChevronDownIcon} size={14} />}
                aria-haspopup="menu"
                aria-expanded={dlOpen}
                onClick={() => setDlOpen((o) => !o)}
              >
                Download
              </Button>
              <Popover open={dlOpen} onClose={() => setDlOpen(false)} side="bottom" align="end" width={320} title="Download report" description="Files use this run's saved results.">
                <div className="mrep__dl-menu" role="menu">
                  {dlItems.map((d) => (
                    <button key={d.id} type="button" role="menuitem" className="mrep__dl-item" disabled={!!dlBusy} onClick={() => download(d.id)}>
                      <span className="mrep__dl-icon">
                        <Icon icon={d.icon} size={16} />
                      </span>
                      <span className="mrep__dl-text">
                        <b>{dlBusy === d.id ? "Preparing…" : d.label}</b>
                        <small>{d.desc}</small>
                      </span>
                    </button>
                  ))}
                  {dlError && <p className="mrep__dl-error">{dlError}</p>}
                </div>
              </Popover>
            </span>
            <Button variant="primary" size="sm" icon={<Icon icon={ShieldCheckIcon} />} loading={p.approve.busy} disabled={p.approve.disabled} onClick={p.approve.onClick} title={p.approve.disabled ? p.approve.why : undefined}>
              Request approval
            </Button>
          </div>
        </div>
        <dl className="mrep__hero-facts">
          {facts.map((f) => (
            <div key={f.label} className="mrep__hero-fact">
              <dt>
                <Icon icon={f.icon} size={14} />
                {f.label}
              </dt>
              <dd>{f.value}</dd>
            </div>
          ))}
        </dl>
        {p.approve.disabled && p.approve.why && (
          <div className="mrep__notice" role="note">
            <Icon icon={AlertIcon} size={15} />
            <span>{p.approve.why}</span>
          </div>
        )}
        <p className="mrep__print-meta">Generated __GENERATED__ · Roizor Studio · every figure comes from the saved run.</p>
      </header>

      {/* Step 1, Spot the trend: the ten strongest trends whose channel is a Go, highest uplift first. Choosing one sets the channel the sections below show. */}
      <Section id="mrep-trends" icon={TrendingUpIcon} title="From a trend to a live TV channel, in 7 steps" lead="The agent notices what people want right now, finds matching old titles in the archive, checks we may show them, builds a week of TV, checks it will make money, and asks the boss before going live. Pick a trend to start.">
        <div className="mrep__trends">
          {topThemes.map((t) => (
            <button key={t.rank} type="button" className="mrep__trend" aria-pressed={t.rank === picked?.rank} onClick={() => setPickedTheme(t.rank)}>
              <span className="mrep__trend-tag">{`${t.region} · score ${Number(t.score).toFixed(1)}`}</span>
              <b>{t.theme.charAt(0).toUpperCase() + t.theme.slice(1)}</b>
              <span className="mrep__trend-why">{t.description}</span>
            </button>
          ))}
          {topThemes.length === 0 && <p className="mrep__lead">No trend theme in this run has a description and a Go.</p>}
        </div>
        {picked && pickedView && (
          <div className="mrep__tdetail">
            <div className="mrep__tdetail-head">
              <h3>{picked.theme.charAt(0).toUpperCase() + picked.theme.slice(1)}</h3>
              <p className="mrep__lead">{`Last 10 days, ${pickedView.from} to ${pickedView.end}. ${picked.description}`}</p>
            </div>
            <div className="mrep__kpis">
              <div className="mrep__kpi"><span className="mrep__kpi-label">Theme score</span><span className="mrep__kpi-value">{Number(picked.score).toFixed(1)}</span></div>
              <div className="mrep__kpi"><span className="mrep__kpi-label">Records, last 10 days</span><span className="mrep__kpi-value">{pickedView.recent.length}</span><span className="mrep__kpi-note">{`${pickedView.recs.length} in all`}</span></div>
              <div className="mrep__kpi"><span className="mrep__kpi-label">Views</span><span className="mrep__kpi-value">{Number(picked.views).toLocaleString("en-IN")}</span></div>
              <div className="mrep__kpi"><span className="mrep__kpi-label">In the news</span><span className="mrep__kpi-note">{picked.in_the_news || picked.names || "–"}</span></div>
            </div>
            <div className="mrep__charts">
              <ChartCard title="Records per day" desc="News, video and search records for this theme, last 10 days">
                <ColumnChart label="Records per day" color="var(--rc-go)" fmt={(v) => num(Math.round(v))} data={pickedView.per.map((x) => ({ label: x.d.slice(8), sub: new Date(`${x.d}T00:00`).toLocaleDateString("en-GB", { month: "short" }), value: x.n }))} />
              </ChartCard>
              <ChartCard title="Views per day" desc="Views on the videos recorded each day, last 10 days">
                <ColumnChart label="Views per day" color="var(--rc-go)" fmt={(v) => new Intl.NumberFormat("en-IN", { notation: "compact" }).format(v)} data={pickedView.per.map((x) => ({ label: x.d.slice(8), sub: new Date(`${x.d}T00:00`).toLocaleDateString("en-GB", { month: "short" }), value: x.views }))} />
              </ChartCard>
            </div>
            <ul className="mrep__recs">
              {pickedView.recent.slice(0, 6).map((r) => (
                <li key={r.record}><span>{r.date.slice(0, 10)} · {r.source}</span> {r.title}{r.views ? ` · ${Number(r.views).toLocaleString("en-IN")} views` : ""}</li>
              ))}
            </ul>
          </div>
        )}
        <p className="mrep__lead">{`Only themes with a description that pass the money check (Go), strongest first (${topThemes.length} of ${themeData?.themes.length ?? 0}).${p.run.datasetAsOf ? ` Today (as of date) is ${new Date(`${p.run.datasetAsOf}T00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}${week ? `, so the launch week is ${week}` : ""}.` : ""}`}</p>
      </Section>

      {picked && <ThemeFlow runId={p.runId} rank={picked.rank} />}

      {/* 7 Delivery and provenance */}
      <Section id="mrep-delivery" icon={PackageCheckIcon} title="How this report was made" lead="The flow's steps from data to launch, with what each did in this run. Choose a step to open it in the flow.">
        <ol className="mrep__flow">
          {[
            { id: "kpis", icon: DatabaseIcon, label: "Load KPIs", note: "Viewing, demand and search history", stat: `${p.channels.length} trending themes` },
            { id: "verified_rights", icon: ShieldCheckIcon, label: "Verify rights", note: "Every pair backed by a clause or row", stat: `${num(s.queue_pairs ?? 0)} pairs checked` },
            { id: "validated_plan", icon: CalendarClockIcon, label: "Build schedules", note: "Seven continuous days per channel", stat: `${num(s.schedule_slots ?? 0)} slots` },
            { id: "forecast", icon: TrendingUpIcon, label: "Forecast economics", note: "Revenue against cost, per channel", stat: `${go.length} of ${p.channels.length} go` },
            { id: "programming_head_approval", icon: UserCheckIcon, label: "Approval", note: "The programming head signs off, not the author", stat: p.approve.disabled ? "Not requested" : "Ready to request" },
            { id: "launch", icon: RocketIcon, label: "Launch package", note: "Written to the local outbox once approved", stat: "After approval" },
          ].map((st, i) => (
            <li key={st.id}>
              <button type="button" className="mrep__flow-step" onClick={() => p.onStep(st.id)}>
                <span className="mrep__flow-icon" aria-hidden>
                  <Icon icon={st.icon} size={20} />
                  <span className="mrep__flow-n">{i + 1}</span>
                </span>
                <span className="mrep__flow-name">{st.label}</span>
                <span className="mrep__flow-stat">{st.stat}</span>
                <span className="mrep__flow-note">{st.note}</span>
              </button>
            </li>
          ))}
        </ol>
        <footer className="mrep__flow-foot">
          <span>
            {p.run.modelCalls ? `${p.run.modelCalls} model calls${p.run.costUsd ? ` · ${usd(p.run.costUsd)} model cost` : ""} · ` : ""}
            Delivered as an approved local outbox package.
          </span>
          <Button variant="secondary" size="sm" onClick={p.onManage}>
            Review approvals
          </Button>
        </footer>
      </Section>
    </div>
  );
}

