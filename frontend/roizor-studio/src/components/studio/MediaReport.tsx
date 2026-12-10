/*
 * The Media launch report: a high-level read of what a completed run decided, ordered for the programming head who
 * approves it. Each section is a title, one line on what it shows, then its content in a bordered box.
 *
 * 1 Header – run, revision and dataset date; Export and Request approval
 * 2 Executive summary – the recommendation, the key findings, and the headline figures
 * 3 Launch decisions – margin and trend uplift per channel, or the filterable table of every candidate channel
 * 4 Schedule – the chosen channel's week as a timeline of titled programmes, or the filterable slot table
 * 5 Rights – rights by territory and why pairs aren't cleared, or the filterable table of pairs with their evidence
 * 6 Demand context – observed search interest, ad fill rate and CPM (MediaDashboard)
 * 7 How this report was made – the flow's steps as an illustrated strip, with this run's figures
 *
 * Sections 3–5 switch between Chart and Table; choosing a bar or day in a chart opens the table filtered to it.
 *
 * Every figure comes from the saved run (summary, records, insights, dashboard endpoints); nothing is estimated.
 */
import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Popover } from "@/components/ui/popover";
import { Badge } from "@/components/ui/badge";
import type { RunTrends } from "@/lib/archiveApi";
import { Button } from "@/components/ui/button";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Select } from "@/components/ui/select";
import { TextField } from "@/components/ui/text-field";
import { Icon } from "./Icon";
import { Loading } from "./Loading";
import { MediaDashboard } from "./MediaDashboard";
import { ChartCard, HBarChart, Legend, type Series } from "./ReportCharts";
import { ThemesPanel } from "./ThemesPanel";
import type { ThemeMatch, ThemeRecord, ThemeRow } from "@/lib/trendsApi";
import { ScheduleTimeline, type TimelineBlock } from "./ScheduleTimeline";
import { mediaApi } from "@/lib/mediaApi";
import { ArrowRightIcon, ActivityIcon, AlertIcon, CalculatorIcon, BadgeCheckIcon, CalendarClockIcon, ListFilterIcon, PackageCheckIcon, ReceiptIcon, RocketIcon, TrendingUpIcon, WalletIcon, CalendarIcon, ChartColumnIcon, ChevronDownIcon, ClockIcon, DatabaseIcon, FileSpreadsheetIcon, HistoryIcon, MediaIcon, PrinterIcon, UserCheckIcon, ChevronLeftIcon, CircleCheckIcon, CircleXIcon, ClapperboardIcon, ShieldQuestionIcon, ShieldXIcon, ChevronRightIcon, DownloadIcon, SearchIcon, ShieldCheckIcon, SparklesIcon, TableIcon } from "@/lib/icons";

type Paged = { items: any[]; total: number };
export type Insights = {
  rights_by_territory: { territory: string; cleared: number; unclear: number; not_cleared: number }[];
  rights_by_reason: { label: string; reason: string; count: number }[];
  schedule_hours_by_day: Record<string, { day: string; hours: number }[]>;
};
type Timeline = { channel_id: string; days: { day: string; blocks: TimelineBlock[] }[] };
type View = "chart" | "table";
type SchedView = "chart" | "titles" | "table";
type TitleSort = "first" | "airings" | "hours";
type DecSort = "margin" | "revenue" | "uplift" | "hours";

/** Rights status colours (validated for colour-blind separation, light and dark, in media.css) */
const RIGHTS: Series[] = [
  { key: "cleared", name: "Cleared", color: "var(--rc-ok)" },
  { key: "unclear", name: "Unclear", color: "var(--rc-warn)" },
  { key: "not_cleared", name: "Not cleared", color: "var(--rc-bad)" },
];
const DECISION: Series[] = [
  { key: "go", name: "Go", color: "var(--rc-go)" },
  { key: "no_go", name: "No go", color: "var(--rc-held)" },
];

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

const PAGE = 25;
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
const cap = (t?: string) => (t ? t.charAt(0).toUpperCase() + t.slice(1) : "");
const hm = (mins: number) => `${Math.floor(mins / 60)}h ${String(Math.round(mins % 60)).padStart(2, "0")}m`;
/** Territory codes are ISO 3166 (e.g. "MU"); shown as the country's name ("Mauritius"), the code if unknown */
const regionNames = typeof Intl !== "undefined" && "DisplayNames" in Intl ? new Intl.DisplayNames(["en"], { type: "region" }) : null;
export const place = (code: string) => {
  try {
    return (code && regionNames?.of(String(code).toUpperCase())) || code;
  } catch {
    return code;
  }
};
const rightsName: Record<string, string> = { cleared: "Cleared", unclear: "Unclear", not_cleared: "Not cleared" };
const rightsTone: Record<string, "success" | "warning" | "danger"> = { cleared: "success", unclear: "warning", not_cleared: "danger" };
const rightsIcon: Record<string, typeof ShieldCheckIcon> = { cleared: ShieldCheckIcon, unclear: ShieldQuestionIcon, not_cleared: ShieldXIcon };

/** "2026-02-08T00:00" → { day: "Sun 8 Feb", time: "00:00" }: shown as written (territory-local), no time-zone shift */
function slotTime(ts: string) {
  const [d, t = ""] = ts.split("T");
  const date = new Date(`${d}T00:00:00Z`);
  const day = Number.isNaN(date.getTime())
    ? d
    : date.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
  return { day, time: t.slice(0, 5) };
}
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

function Pager({ offset, total, onOffset, noun }: { offset: number; total: number; onOffset: (n: number) => void; noun: string }) {
  if (total <= PAGE) return <span className="mrep__count">{`${num(total)} ${noun}`}</span>;
  return (
    <span className="mrep__pager">
      <span className="mrep__count">{`${num(offset + 1)}–${num(Math.min(total, offset + PAGE))} of ${num(total)} ${noun}`}</span>
      <Button variant="secondary" size="sm" icon={<Icon icon={ChevronLeftIcon} />} aria-label="Previous page" disabled={!offset} onClick={() => onOffset(Math.max(0, offset - PAGE))} />
      <Button variant="secondary" size="sm" icon={<Icon icon={ChevronRightIcon} />} aria-label="Next page" disabled={offset + PAGE >= total} onClick={() => onOffset(offset + PAGE)} />
    </span>
  );
}

/** A report section: its title and one line on what it shows, then the content in a bordered box */
/** Chart or Table, for a section that has both */
function ViewSwitch({ label, value, onChange }: { label: string; value: View; onChange: (v: View) => void }) {
  return (
    <span className="mrep__view">
      <span className="mrep__view-label">View</span>
      <SegmentedControl
      aria-label={`${label} view`}
      size="sm"
      value={value}
      onChange={onChange}
      options={[
        { value: "chart", label: "Chart", icon: <Icon icon={ChartColumnIcon} size={14} /> },
        { value: "table", label: "Table", icon: <Icon icon={TableIcon} size={14} /> },
      ]}
      />
    </span>
  );
}

/** A labelled filter control: the label sits above, so every control says what it filters */
function Filter({ label, children, grow }: { label: string; children: ReactNode; grow?: boolean }) {
  return (
    <div className="mrep__filter" data-grow={grow || undefined}>
      <span className="mrep__filter-label">{label}</span>
      {children}
    </div>
  );
}

/** "Showing 6 of 9 channels" under a filter bar, with a way back to everything */
function Showing({ shown, total, noun, onClear }: { shown: number; total: number; noun: string; onClear?: () => void }) {
  return (
    <div className="mrep__showing" role="status">
      <Icon icon={ListFilterIcon} size={14} />
      <span>{shown === total ? `Showing all ${num(total)} ${noun}` : `Showing ${num(shown)} of ${num(total)} ${noun}`}</span>
      {onClear && shown !== total && (
        <button type="button" className="mrep__link" onClick={onClear}>
          Clear filters
        </button>
      )}
    </div>
  );
}

/** A small drawn illustration for empty states: a schedule card with a status mark */
function EmptyArt({ kind = "search", title, children }: { kind?: "search" | "held"; title: string; children?: ReactNode }) {
  return (
    <div className="mrep__emptyart">
      <svg width="120" height="88" viewBox="0 0 120 88" fill="none" aria-hidden>
        <rect x="14" y="10" width="78" height="62" rx="10" fill="var(--ea-paper)" stroke="var(--ea-line)" strokeWidth="1.5" />
        <rect x="14" y="10" width="78" height="14" rx="10" fill="var(--ea-tint)" />
        <rect x="14" y="18" width="78" height="6" fill="var(--ea-tint)" />
        <circle cx="30" cy="17" r="2.5" fill="var(--ea-accent)" />
        <circle cx="76" cy="17" r="2.5" fill="var(--ea-accent)" />
        <rect x="24" y="33" width="36" height="6" rx="3" fill="var(--ea-line)" />
        <rect x="24" y="45" width="52" height="6" rx="3" fill="var(--ea-line)" />
        <rect x="24" y="57" width="28" height="6" rx="3" fill="var(--ea-line)" />
        {kind === "search" ? (
          <g>
            <circle cx="88" cy="58" r="15" fill="var(--ea-paper)" stroke="var(--ea-accent)" strokeWidth="3" />
            <path d="M99 69l10 10" stroke="var(--ea-accent)" strokeWidth="4" strokeLinecap="round" />
            <path d="M82 58h12" stroke="var(--ea-accent)" strokeWidth="2.5" strokeLinecap="round" />
          </g>
        ) : (
          <g>
            <circle cx="90" cy="60" r="16" fill="var(--ea-warn-tint)" stroke="var(--ea-warn)" strokeWidth="2.5" />
            <path d="M84 54l12 12M96 54L84 66" stroke="var(--ea-warn)" strokeWidth="2.5" strokeLinecap="round" />
          </g>
        )}
      </svg>
      <strong>{title}</strong>
      {children && <span>{children}</span>}
    </div>
  );
}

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

/** The top trend themes of this run and the old movies and shows matched to them, with rights, slot and the checker's verdict */
function ThemesSection({ runId }: { runId: string }) {
  const [data, setData] = useState<RunThemes | null>(null);
  useEffect(() => {
    setData(null);
    mediaApi<RunThemes>(`/runs/${runId}/themes`).then(setData).catch(() => setData(null));
  }, [runId]);
  if (!data) return null;
  if (!data.themes.length)
    return (
      <Section id="mrep-themes" icon={TrendingUpIcon} title="Top themes and matched old titles" lead="This run has no trend themes: it ran before the theme steps existed, or on data without them. Run the Trends finder, or press Test run here, and open the new run from the report history.">
        <p className="muted small">Nothing to show for this run.</p>
      </Section>
    );
  const t = data.totals;
  return (
    <Section
      id="mrep-themes"
      icon={TrendingUpIcon}
      title="Top themes and matched old titles"
      lead={`${t.themes} trend themes, ${t.matches} old movies and shows matched. ${t.in_channel} already sit in a channel, ${t.ready} are cleared and ready for a slot, and the checker agent rejected ${t.rejected} that only shared a word. New films are never scheduled.`}
    >
      <ThemesPanel themes={data.themes} withRights matchesOf={(rank) => data.themes.find((x) => x.rank === rank)?.matches ?? []} recordsOf={(t) => data.records.filter((r) => r.region === t.region && r.theme.split(";").map((x) => x.trim()).includes(t.theme)).slice(0, 12)} />
    </Section>
  );
}

export function MediaReport(p: MediaReportProps) {
  const [show, setShow] = useState<"all" | "go" | "no_go">("all");
  const [open, setOpen] = useState<string | null>(null);
  const s = p.summary ?? {};
  const counts = s.rights_counts ?? { cleared: 0, unclear: 0, not_cleared: 0 };
  const pairs = Math.max(1, s.queue_pairs ?? 0);
  const go = p.channels.filter((c) => c.decision === "go");
  const revenue = s.go_revenue_usd ?? go.reduce((a, c) => a + c.revenue, 0);
  const cost = s.go_cost_usd ?? go.reduce((a, c) => a + c.cost, 0);
  const margin = revenue - cost;
  const sorted = useMemo(
    () => [...p.channels].sort((a, b) => (a.decision === b.decision ? b.revenue - b.cost - (a.revenue - a.cost) : a.decision === "go" ? -1 : 1)),
    [p.channels],
  );
  const [decView, setDecView] = useState<View>("table");
  const [schedView, setSchedView] = useState<SchedView>("chart");
  const [titleQuery, setTitleQuery] = useState("");
  const [titleSort, setTitleSort] = useState<TitleSort>("first");
  const [openTitle, setOpenTitle] = useState<string | null>(null);
  const [rightsView, setRightsView] = useState<View>("table");
  const [decQuery, setDecQuery] = useState("");
  const [decSort, setDecSort] = useState<DecSort>("margin");
  const shown = useMemo(() => {
    const q = decQuery.trim().toLowerCase();
    const metric: Record<DecSort, (c: any) => number> = {
      margin: (c) => c.revenue - c.cost,
      revenue: (c) => c.revenue,
      uplift: (c) => Number(c.uplift),
      hours: (c) => Number(c.slot_hours),
    };
    const list = sorted.filter(
      (c) => (show === "all" || c.decision === show) && (!q || [c.topic, c.territory, place(c.territory), c.channel_id].some((v) => String(v).toLowerCase().includes(q))),
    );
    return decSort === "margin" ? list : [...list].sort((a, b) => metric[decSort](b) - metric[decSort](a));
  }, [sorted, show, decQuery, decSort]);
  const chosen = p.channels.find((c) => c.channel_id === p.channel);
  // Loaded with the summary, so the report opens whole instead of growing as parts arrive
  const insights = p.insights;

  // The forecast's inputs, from the Go channels' saved economics (nothing assumed here)
  const assumptions = useMemo(() => {
    const ecos = go.flatMap((c) => (Array.isArray(c.economics) ? c.economics : []));
    if (!ecos.length) return null;
    const mean = (k: string) => ecos.reduce((a: number, e: any) => a + Number(e[k] ?? 0), 0) / ecos.length;
    const stream = [...new Set(go.map((c) => Number(c.stream_cost ?? 0)).filter(Boolean))];
    const prep = ecos.reduce((a: number, e: any) => a + Number(e.prep_cost_usd ?? 0), 0);
    return [
      { label: "Ad fill rate", value: `${Math.round(mean("fill_rate") * 100)}%`, note: "Share of ad slots sold, from ad demand" },
      { label: "CPM", value: usd(mean("cpm_usd")), note: "Average revenue per 1,000 ad views" },
      { label: "Streaming cost", value: stream.length === 1 ? usd(stream[0], true) : `${usd(Math.min(...stream), true)}–${usd(Math.max(...stream), true)}`, note: "Per channel for the launch week" },
      { label: "Title preparation", value: usd(prep, true), note: `One-off, ${ecos.length} titles on Go channels` },
    ];
  }, [go]);

  // Key findings, worked out from the saved figures
  const best = sorted.find((c) => c.decision === "go");
  const heldReasons = [...new Set(p.channels.filter((c) => c.decision !== "go").map((c) => String(c.reason)))];
  const worstTerritory = insights?.rights_by_territory
    .map((t) => ({ ...t, share: t.not_cleared / Math.max(1, t.cleared + t.unclear + t.not_cleared) }))
    .sort((a, b) => b.share - a.share)[0];
  const topBlock = insights?.rights_by_reason.find((r) => r.label !== "cleared");
  const findings = [
    best && `${best.topic} (${place(best.territory)}) is the strongest channel: ${usd(best.revenue - best.cost)} margin on a ${Number(best.uplift).toFixed(2)}× trend uplift.`,
    heldReasons.length > 0 && `${p.channels.length - go.length} channel${p.channels.length - go.length === 1 ? " is" : "s are"} held back: ${heldReasons.join("; ").toLowerCase()}.`,
    `${Math.round((counts.not_cleared / pairs) * 100)}% of title–territory pairs are not cleared and ${Math.round((counts.unclear / pairs) * 100)}% are unclear${topBlock ? `; the most common block is "${topBlock.reason}"` : ""}.`,
    worstTerritory && `${place(worstTerritory.territory)} has the highest share of blocked rights (${Math.round(worstTerritory.share * 100)}% not cleared).`,
  ].filter(Boolean) as string[];

  const [timeline, setTimeline] = useState<Timeline | null>(null);
  useEffect(() => {
    if (!p.channel) return;
    let closed = false;
    // The chart on screen stays (dimmed) until the next channel's week arrives, so nothing jumps
    mediaApi<Timeline>(`/runs/${p.runId}/timeline?channel_id=${encodeURIComponent(p.channel)}`)
      .then((r) => !closed && setTimeline(r))
      .catch(() => !closed && setTimeline({ channel_id: p.channel, days: [] }));
    return () => {
      closed = true;
    };
  }, [p.runId, p.channel]);
  const timelineBusy = !!timeline && timeline.channel_id !== p.channel;
  // Each title once, with every airing of it in the week (a slot past midnight is drawn as two pieces; count it once)
  const titles = useMemo(() => {
    const seen = new Map<string, TimelineBlock>();
    for (const d of timeline?.days ?? []) for (const b of d.blocks) if (!seen.has(b.start_ts)) seen.set(b.start_ts, b);
    const by = new Map<string, TimelineBlock[]>();
    for (const b of [...seen.values()].sort((x, y) => x.start_ts.localeCompare(y.start_ts))) by.set(b.title_id, [...(by.get(b.title_id) ?? []), b]);
    return [...by.entries()].map(([id, airs]) => {
      const len = minutesBetween(airs[0].start_ts, airs[0].end_ts) ?? 0;
      return {
        id,
        info: airs[0],
        airs,
        len,
        total: airs.reduce((a, b) => a + (minutesBetween(b.start_ts, b.end_ts) ?? 0), 0),
        prime: airs.filter((b) => +b.start_ts.slice(11, 13) >= 19 && +b.start_ts.slice(11, 13) < 23).length,
      };
    });
  }, [timeline]);
  const titleRows = useMemo(() => {
    const q = titleQuery.trim().toLowerCase();
    const list = titles.filter((t) => !q || [t.id, t.info.genre, t.info.kind, t.info.series_id, t.info.year].some((v) => String(v ?? "").toLowerCase().includes(q)));
    if (titleSort === "airings") return [...list].sort((a, b) => b.airs.length - a.airs.length || a.id.localeCompare(b.id));
    if (titleSort === "hours") return [...list].sort((a, b) => b.total - a.total || a.id.localeCompare(b.id));
    return list;
  }, [titles, titleQuery, titleSort]);
  const pickChannel = (id: string) => {
    p.onChannel(id);
    p.onSlotOffset(0);
    p.onSlotDay("");
    p.onSlotQuery("");
  };
  // Step 1 lists the run's trend themes that have a description, strongest first (a theme is a kind of film, a person is not)
  const [themeData, setThemeData] = useState<RunThemes | null>(null);
  useEffect(() => {
    mediaApi<RunThemes>(`/runs/${p.runId}/themes`).then(setThemeData).catch(() => setThemeData(null));
  }, [p.runId]);
  const [pickedTheme, setPickedTheme] = useState("");
  const topThemes = useMemo(() => (themeData?.themes ?? []).filter((t) => t.description).sort((x, y) => Number(y.score) - Number(x.score)).slice(0, 10), [themeData]);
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
    return { recs, per, max: Math.max(1, ...per.map((x) => x.n)), recent, from: days[0], end };
  }, [picked, themeData]);
  const openSchedule = (id: string) => {
    pickChannel(id);
    requestAnimationFrame(() => document.getElementById("mrep-schedule")?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };
  // Downloads: the whole report as a print-ready PDF, and the run's records as CSV
  const reportRef = useRef<HTMLDivElement>(null);
  const [dlOpen, setDlOpen] = useState(false);
  const [dlBusy, setDlBusy] = useState("");
  const [dlError, setDlError] = useState("");
  const week = useMemo(() => {
    // The run's own launch week; a channel's timeline only stands in for runs saved before it was recorded
    const d = timeline?.days;
    const span: [string, string] | null = s.launch_week ?? (d?.length ? [d[0].day, d[d.length - 1].day] : null);
    if (!span) return "";
    const f = new Date(`${span[0]}T00:00`);
    const l = new Date(`${span[1]}T00:00`);
    const sameMonth = f.getMonth() === l.getMonth();
    return `${f.getDate()}${sameMonth ? "" : ` ${f.toLocaleDateString("en-GB", { month: "short" })}`}–${l.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}`;
  }, [timeline, s.launch_week]);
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
          {topThemes.length === 0 && <p className="mrep__lead">No trend theme in this run has a description.</p>}
        </div>
        {picked && pickedView && (
          <div className="mrep__tdetail">
            <div className="mrep__tdetail-head">
              <h3>{`${picked.theme.charAt(0).toUpperCase() + picked.theme.slice(1)}: the last 10 days`}</h3>
              <p className="mrep__lead">{`${pickedView.from} to ${pickedView.end}. ${picked.description}`}</p>
            </div>
            <div className="mrep__kpis">
              <div className="mrep__kpi"><span className="mrep__kpi-label">Theme score</span><span className="mrep__kpi-value">{Number(picked.score).toFixed(1)}</span></div>
              <div className="mrep__kpi"><span className="mrep__kpi-label">Records, last 10 days</span><span className="mrep__kpi-value">{pickedView.recent.length}</span><span className="mrep__kpi-note">{`${pickedView.recs.length} in all`}</span></div>
              <div className="mrep__kpi"><span className="mrep__kpi-label">Views</span><span className="mrep__kpi-value">{Number(picked.views).toLocaleString("en-IN")}</span></div>
              <div className="mrep__kpi"><span className="mrep__kpi-label">In the news</span><span className="mrep__kpi-note">{picked.in_the_news || picked.names || "–"}</span></div>
            </div>
            <div className="mrep__days" role="img" aria-label="Records per day, last 10 days">
              {pickedView.per.map((x) => (
                <div key={x.d} className="mrep__day" title={`${x.d}: ${x.n} records`}>
                  <span className="mrep__day-n">{x.n}</span>
                  <i style={{ height: `${(x.n / pickedView.max) * 100}%` }} />
                  <span className="mrep__day-d">{x.d.slice(8)}</span>
                </div>
              ))}
            </div>
            <div className="mrep__line">
              <span className="mrep__kpi-label">Views per day (from the records' views)</span>
              <svg viewBox="0 0 300 80" preserveAspectRatio="none" role="img" aria-label="Views per day, last 10 days">
                <polyline fill="none" stroke="var(--brand-select)" strokeWidth="2" vectorEffect="non-scaling-stroke" points={pickedView.per.map((x, i) => `${(i / 9) * 300},${78 - (x.views / Math.max(1, ...pickedView.per.map((y) => y.views))) * 74}`).join(" ")} />
              </svg>
              <span className="mrep__kpi-note">{`Peak ${Math.max(...pickedView.per.map((x) => x.views)).toLocaleString("en-IN")} views in a day`}</span>
            </div>
            <ul className="mrep__recs">
              {pickedView.recent.slice(0, 6).map((r) => (
                <li key={r.record}><span>{r.date.slice(0, 10)} · {r.source}</span> {r.title}{r.views ? ` · ${Number(r.views).toLocaleString("en-IN")} views` : ""}</li>
              ))}
            </ul>
            <Button variant="secondary" size="sm" onClick={() => document.getElementById("mrep-themes")?.scrollIntoView({ behavior: "smooth", block: "start" })}>See the old titles matched to this theme</Button>
          </div>
        )}
        <p className="mrep__lead">{`Only themes with a description, strongest first (${topThemes.length} of ${themeData?.themes.length ?? 0}).${p.run.datasetAsOf ? ` Today (as of date) is ${new Date(`${p.run.datasetAsOf}T00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}${week ? `, so the launch week is ${week}` : ""}.` : ""}`}</p>
      </Section>

      {/* 2 Executive summary */}
      <Section id="mrep-exec" icon={SparklesIcon} title="Executive summary" lead="The recommendation, what the run found, and the figures behind it." plain>
        <div className="mrep__exec">
          <div className="mrep__box mrep__reco">
            <span className="mrep__reco-label">
              <Icon icon={SparklesIcon} size={14} /> Recommendation
            </span>
            <p className="mrep__reco-text">
              {go.length
                ? `Launch ${go.length} of ${p.channels.length} themed channels.`
                : "Hold every channel: none clears the bar this week."}
            </p>
            <p className="mrep__reco-sub">
              {go.length
                ? `Every title on them is cleared for FAST and each has a complete seven-day schedule. ${p.channels.length - go.length} channel${p.channels.length - go.length === 1 ? " is" : "s are"} held back; the figures are below.`
                : "No channel has both a profitable forecast and a complete seven-day schedule."}
            </p>
          </div>
          <div className="mrep__box mrep__findings">
            <span className="mrep__reco-label">Key findings</span>
            <ol>
              {findings.map((f) => (
                <li key={f}>{f}</li>
              ))}
            </ol>
          </div>
        </div>
        <div className="mrep__kpis">
        <div className="mrep__kpi mrep__kpi--lead">
          <span className="mrep__kpi-label">
            <span className="mrep__kpi-icon" aria-hidden>
              <Icon icon={MediaIcon} size={15} />
            </span>
            Go channels
          </span>
          <span className="mrep__kpi-value">
            {go.length}
            <span className="mrep__kpi-of">{` / ${p.channels.length}`}</span>
          </span>
          <span className="mrep__kpi-note">{`${p.channels.length - go.length} held back`}</span>
        </div>
        <div className="mrep__kpi">
          <span className="mrep__kpi-label">
            <span className="mrep__kpi-icon" aria-hidden>
              <Icon icon={WalletIcon} size={15} />
            </span>
            Revenue
          </span>
          <span className="mrep__kpi-value">{usd(revenue, true)}</span>
          <span className="mrep__kpi-note">Go channels, launch week</span>
        </div>
        <div className="mrep__kpi">
          <span className="mrep__kpi-label">
            <span className="mrep__kpi-icon" aria-hidden>
              <Icon icon={ReceiptIcon} size={15} />
            </span>
            Cost
          </span>
          <span className="mrep__kpi-value">{usd(cost, true)}</span>
          <span className="mrep__kpi-note">Streaming and licences</span>
        </div>
        <div className="mrep__kpi">
          <span className="mrep__kpi-label">
            <span className="mrep__kpi-icon" aria-hidden>
              <Icon icon={TrendingUpIcon} size={15} />
            </span>
            Margin
          </span>
          <span className="mrep__kpi-value" data-tone={margin >= 0 ? "up" : "down"}>{usd(margin, true)}</span>
          <span className="mrep__kpi-note">{revenue ? `${Math.round((margin / revenue) * 100)}% of revenue` : "No go channels"}</span>
        </div>
        <div className="mrep__kpi">
          <span className="mrep__kpi-label">
            <span className="mrep__kpi-icon" aria-hidden>
              <Icon icon={ShieldCheckIcon} size={15} />
            </span>
            Rights cleared
          </span>
          <span className="mrep__kpi-value">{`${Math.round((counts.cleared / pairs) * 100)}%`}</span>
          <span className="mrep__kpi-note">{`${num(counts.cleared)} of ${num(s.queue_pairs ?? 0)} pairs`}</span>
        </div>
        <div className="mrep__kpi">
          <span className="mrep__kpi-label">
            <span className="mrep__kpi-icon" aria-hidden>
              <Icon icon={CalendarClockIcon} size={15} />
            </span>
            Schedule slots
          </span>
          <span className="mrep__kpi-value">{num(s.schedule_slots ?? 0)}</span>
          <span className="mrep__kpi-note">Seven-day schedules</span>
        </div>
      </div>
      {assumptions && (
        <div className="mrep__assume">
          <span className="mrep__assume-title">
            <Icon icon={CalculatorIcon} size={15} /> How the forecast is built
          </span>
          <dl>
            {assumptions.map((a) => (
              <div key={a.label}>
                <dt>{a.label}</dt>
                <dd>{a.value}</dd>
                <dd className="mrep__assume-note">{a.note}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      </Section>

      {/* 3 Launch decisions: chart or table */}
      <ThemesSection runId={p.runId} />

      <Section
        id="mrep-decisions"
        icon={RocketIcon}
        title="Launch decisions"
        lead={
          decView === "chart"
            ? "What each candidate channel earns and how strongly its theme trends. Choose a bar to open the channel's schedule."
            : "Every candidate channel with its economics and the reason for its decision. Open a row for the figures behind it."
        }
        plain={decView === "chart"}
        action={<ViewSwitch label="Launch decisions" value={decView} onChange={setDecView} />}
      >
        {decView === "chart" ? (
          <div className="mrep__charts">
            <ChartCard title="Margin by channel" desc="Launch-week revenue minus cost" legend={<Legend series={DECISION} />}>
              <HBarChart
                label="Margin by channel"
                series={[{ key: "margin", name: "Margin", color: "var(--rc-go)" }]}
                rows={sorted.map((c) => ({
                  id: c.channel_id,
                  label: c.topic,
                  sub: place(c.territory),
                  values: { margin: Math.max(0, c.revenue - c.cost) },
                  color: c.decision === "go" ? "var(--rc-go)" : "var(--rc-held)",
                  detail: [
                    c.decision === "go" ? "Go" : "No go",
                    `Revenue ${usd(c.revenue)} · Cost ${usd(c.cost)}`,
                    `Revenue ÷ cost ${c.cost ? (c.revenue / c.cost).toFixed(2) : "—"}×`,
                  ],
                }))}
                fmt={(v) => usd(v, true)}
                onRow={(id) => {
                  if (p.channels.find((c) => c.channel_id === id)?.decision === "go") openSchedule(id);
                  else {
                    setOpen(id);
                    setDecView("table");
                  }
                }}
                activeId={p.channel}
              />
            </ChartCard>
            <ChartCard title="Trend uplift by channel" desc="Latest week's search interest against its 12-week mean; 1.5× or more counts as trending" legend={<Legend series={DECISION} />}>
              <HBarChart
                label="Trend uplift by channel"
                series={[{ key: "uplift", name: "Uplift", color: "var(--rc-go)" }]}
                rows={[...p.channels]
                  .sort((a, b) => b.uplift - a.uplift)
                  .map((c) => ({
                    id: c.channel_id,
                    label: c.topic,
                    sub: place(c.territory),
                    values: { uplift: Number(c.uplift) },
                    color: c.decision === "go" ? "var(--rc-go)" : "var(--rc-held)",
                    detail: [c.decision === "go" ? "Go" : "No go", `${Number(c.slot_hours).toFixed(1)} slot hours`],
                  }))}
                fmt={(v) => `${v.toFixed(2)}×`}
                axisFmt={(v) => `${v}×`}
              />
            </ChartCard>
          </div>
        ) : (
          <>
            <div className="mrep__filters">
              <Filter label="Search" grow>
                <TextField
                  aria-label="Search channels"
                  size="sm"
                  placeholder="Channel name, country or ID"
                  prefix={<Icon icon={SearchIcon} size={14} />}
                  value={decQuery}
                  onChange={(e) => setDecQuery(e.target.value)}
                />
              </Filter>
              <Filter label="Decision">
                <SegmentedControl
                  aria-label="Decision"
                  size="sm"
                  value={show}
                  onChange={setShow}
                  options={[
                    { value: "all", label: `All (${p.channels.length})` },
                    { value: "go", label: `Go (${go.length})` },
                    { value: "no_go", label: `No go (${p.channels.length - go.length})` },
                  ]}
                />
              </Filter>
              <Filter label="Sort by">
                <Select
                  aria-label="Sort channels by"
                  size="sm"
                  value={decSort}
                  onChange={(v) => setDecSort(v as DecSort)}
                  options={[
                    { value: "margin", label: "Margin, high to low" },
                    { value: "revenue", label: "Revenue, high to low" },
                    { value: "uplift", label: "Trend uplift, high to low" },
                    { value: "hours", label: "Slot hours, most first" },
                  ]}
                />
              </Filter>
            </div>
            <Showing
              shown={shown.length}
              total={p.channels.length}
              noun="channels"
              onClear={() => {
                setDecQuery("");
                setShow("all");
              }}
            />
            <div className="mrep__table-wrap">
              <table className="mrep__table">
                <thead>
                  <tr>
                    <th>Channel</th>
                    <th>Decision</th>
                    <th className="num">Uplift</th>
                    <th className="num">Slot hours</th>
                    <th className="num">Revenue</th>
                    <th className="num">Cost</th>
                    <th className="num">Margin</th>
                    <th>Reason</th>
                    <th aria-label="Actions" />
                  </tr>
                </thead>
                <tbody>
                  {shown.map((c) => {
                    const m = c.revenue - c.cost;
                    const expanded = open === c.channel_id;
                    return (
                      <Fragment key={c.channel_id}>
                        <tr data-selected={p.channel === c.channel_id || undefined} data-held={c.decision !== "go" || undefined}>
                          <td>
                            <button type="button" className="mrep__expand" aria-expanded={expanded} onClick={() => setOpen(expanded ? null : c.channel_id)}>
                              <Icon icon={ChevronRightIcon} size={14} />
                              <span className="mrep__chan">
                                <span className="mrep__chan-name">{c.topic}</span>
                                <span className="mrep__chan-sub">{`${place(c.territory)} · ${c.channel_id}`}</span>
                              </span>
                            </button>
                          </td>
                          <td>
                            <Badge tone={c.decision === "go" ? "success" : "danger"} icon={c.decision === "go" ? CircleCheckIcon : CircleXIcon}>
                              {c.decision === "go" ? "Go" : "No go"}
                            </Badge>
                          </td>
                          <td className="num">{`${Number(c.uplift).toFixed(2)}×`}</td>
                          <td className="num">{Number(c.slot_hours).toFixed(1)}</td>
                          <td className="num">{usd(c.revenue)}</td>
                          <td className="num">{usd(c.cost)}</td>
                          <td className="num" data-tone={m >= 0 ? "up" : "down"}>{usd(m)}</td>
                          <td className="mrep__reason">
                            {c.decision === "go" ? `Earns ${c.cost ? (c.revenue / c.cost).toFixed(2) : "—"}× its cost; the full week is scheduled` : c.reason}
                          </td>
                          <td className="mrep__row-action">
                            {c.decision === "go" && (
                              <Button variant="primary" size="sm" iconRight={<Icon icon={ArrowRightIcon} />} onClick={() => openSchedule(c.channel_id)}>
                                Schedule
                              </Button>
                            )}
                          </td>
                        </tr>
                        {expanded && (
                          <tr className="mrep__detail-row">
                            <td colSpan={9}>
                              <Economics c={c} />
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                  {!shown.length && (
                    <tr>
                      <td colSpan={9}>
                        <EmptyArt title="No channels match these filters">Try another search, or clear the filters.</EmptyArt>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Section>

      {/* 4 Schedule: timeline or table */}
      <Section
        id="mrep-schedule"
        icon={CalendarClockIcon}
        title="Seven-day schedule"
        lead={chosen ? `${chosen.topic} · ${place(chosen.territory)}. Times are local to ${place(chosen.territory)}. No-go channels export no schedule.` : "Choose a channel."}
        plain={schedView === "chart"}
        action={
          <span className="mrep__head-actions">
            <Select
              aria-label="Schedule channel"
              size="sm"
              value={p.channel || null}
              onChange={(v) => pickChannel(v)}
              options={sorted.map((c) => ({ value: c.channel_id, label: `${c.topic} · ${place(c.territory)}`, description: c.decision === "go" ? "Go" : "No go" }))}
            />
            <span className="mrep__view">
            <span className="mrep__view-label">View</span>
            <SegmentedControl
              aria-label="Schedule view"
              size="sm"
              value={schedView}
              onChange={setSchedView}
              options={[
                { value: "chart", label: "Chart", icon: <Icon icon={ChartColumnIcon} size={14} /> },
                { value: "titles", label: "Titles", icon: <Icon icon={ClapperboardIcon} size={14} /> },
                { value: "table", label: "All slots", icon: <Icon icon={TableIcon} size={14} /> },
              ]}
            />
            </span>
          </span>
        }
      >
        {schedView === "chart" ? (
          <ChartCard title="Programme timeline">
            {timeline?.days.length ? (
              <div className="mrep__stale" aria-busy={timelineBusy || undefined}>
              <ScheduleTimeline
                label={`Programme timeline for ${chosen?.topic ?? p.channel}`}
                days={timeline.days.map((d) => {
                  const t = slotTime(`${d.day}T00:00`);
                  return { day: d.day, label: t.day.split(" ")[0], sub: t.day.split(" ").slice(1).join(" "), blocks: d.blocks };
                })}
                activeDay={p.slotDay}
                onDay={(day) => {
                  p.onSlotDay(day);
                  p.onSlotQuery("");
                  p.onSlotOffset(0);
                  setSchedView("table");
                }}
                onShowTitle={(title) => {
                  p.onSlotDay("");
                  p.onSlotQuery(title);
                  p.onSlotOffset(0);
                  setSchedView("table");
                }}
                source={`Source: run ${p.runId.slice(0, 8)} schedule output, channel ${p.channel}`}
                fileName={`media-schedule-${p.channel}-${p.runId}.csv`}
              />
              </div>
            ) : (
              timeline ? (
                <EmptyArt kind="held" title="No schedule for this channel">It's held back: its cleared titles don't fill a full week.</EmptyArt>
              ) : (
                <Loading kind="timeline" label="Loading the schedule…" />
              )
            )}
          </ChartCard>
        ) : schedView === "titles" ? (
          <>
            <div className="mrep__filters">
              <Filter label="Search titles" grow>
                <TextField
                  aria-label="Search titles"
                  size="sm"
                  placeholder="Title ID, genre or series"
                  prefix={<Icon icon={SearchIcon} size={14} />}
                  value={titleQuery}
                  onChange={(e) => setTitleQuery(e.target.value)}
                />
              </Filter>
              <Filter label="Sort by">
                <Select
                  aria-label="Sort titles by"
                  size="sm"
                  value={titleSort}
                  onChange={(v) => setTitleSort(v as TitleSort)}
                  options={[
                    { value: "first", label: "First airing, earliest first" },
                    { value: "airings", label: "Airings, most first" },
                    { value: "hours", label: "Time on air, most first" },
                  ]}
                />
              </Filter>
            </div>
            <Showing shown={titleRows.length} total={titles.length} noun={`titles · each listed once (${titles.reduce((a, t) => a + t.airs.length, 0)} airings in all)`} onClear={() => setTitleQuery("")} />
            {timeline ? (
              <div className="mrep__table-wrap" aria-busy={timelineBusy || undefined}>
                <table className="mrep__table">
                  <thead>
                    <tr>
                      <th>Title</th>
                      <th>Type · genre</th>
                      <th className="num">Airings</th>
                      <th>First airing</th>
                      <th>Last airing</th>
                      <th className="num">Length</th>
                      <th className="num">On air</th>
                      <th className="num">Prime time</th>
                    </tr>
                  </thead>
                  <tbody>
                    {titleRows.map((t) => {
                      const expanded = openTitle === t.id;
                      const first = slotTime(t.airs[0].start_ts);
                      const last = slotTime(t.airs[t.airs.length - 1].start_ts);
                      return (
                        <Fragment key={t.id}>
                          <tr>
                            <td>
                              <button type="button" className="mrep__expand" aria-expanded={expanded} onClick={() => setOpenTitle(expanded ? null : t.id)}>
                                <Icon icon={ChevronRightIcon} size={14} />
                                <span className="mrep__chan">
                                  <span className="mrep__chan-name mono">{t.id}</span>
                                  <span className="mrep__chan-sub">{t.info.series_id ? `${t.info.series_id} · episode ${t.info.episode_no}` : t.info.year ? `Released ${t.info.year}` : ""}</span>
                                </span>
                              </button>
                            </td>
                            <td>{[cap(t.info.kind), cap(t.info.genre)].filter(Boolean).join(" · ")}</td>
                            <td className="num">{t.airs.length}</td>
                            <td>{`${first.day} · ${first.time}`}</td>
                            <td>{t.airs.length > 1 ? `${last.day} · ${last.time}` : "—"}</td>
                            <td className="num">{hm(t.len)}</td>
                            <td className="num">{hm(t.total)}</td>
                            <td className="num">{t.prime}</td>
                          </tr>
                          {expanded && (
                            <tr className="mrep__detail-row">
                              <td colSpan={8}>
                                <ol className="mrep__airings">
                                  {t.airs.map((a, i) => {
                                    const x = slotTime(a.start_ts);
                                    const y = slotTime(a.end_ts);
                                    return (
                                      <li key={a.start_ts}>
                                        <span className="mrep__airing-n">{i + 1}</span>
                                        <span>{x.day}</span>
                                        <span className="mono">{`${x.time}–${y.time}`}</span>
                                      </li>
                                    );
                                  })}
                                </ol>
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })}
                    {!titleRows.length && (
                      <tr>
                        <td colSpan={8}>
                          {titles.length ? (
                            <EmptyArt title="No titles match this search">Try a title ID such as T0428, or a genre.</EmptyArt>
                          ) : (
                            <EmptyArt kind="held" title="No schedule for this channel">It's held back: its cleared titles don't fill a full week.</EmptyArt>
                          )}
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            ) : (
              <Loading kind="table" cols={5} rows={8} label="Loading the titles…" />
            )}
          </>
        ) : (
          <>
            <div className="mrep__filters">
              <Filter label="Day">
                <Select
                  aria-label="Day"
                  size="sm"
                  value={p.slotDay || "all"}
                  onChange={(v) => {
                    p.onSlotDay(v === "all" ? "" : v);
                    p.onSlotOffset(0);
                  }}
                  options={[{ value: "all", label: "Whole week" }, ...(timeline?.days ?? []).map((d) => ({ value: d.day, label: slotTime(`${d.day}T00:00`).day }))]}
                />
              </Filter>
              <Filter label="Title ID" grow>
                <TextField
                  aria-label="Title ID"
                  size="sm"
                  placeholder="e.g. T0428"
                  prefix={<Icon icon={SearchIcon} size={14} />}
                  value={p.slotQuery}
                  onChange={(e) => {
                    p.onSlotQuery(e.target.value);
                    p.onSlotOffset(0);
                  }}
                />
              </Filter>
            </div>
            <Showing
              shown={p.slots.total}
              total={p.slotDay || p.slotQuery ? Math.max(p.slots.total, titles.reduce((a, t) => a + t.airs.length, 0)) : p.slots.total}
              noun="slots"
              onClear={() => {
                p.onSlotDay("");
                p.onSlotQuery("");
                p.onSlotOffset(0);
              }}
            />
            {p.slots.total ? (
              <>
                <div className="mrep__table-wrap" aria-busy={p.slotsBusy || undefined}>
                  <table className="mrep__table mrep__table--compact">
                    <thead>
                      <tr>
                        <th>Day</th>
                        <th>Time</th>
                        <th>Title</th>
                        <th className="num">Length</th>
                      </tr>
                    </thead>
                    <tbody>
                      {p.slots.items.map((x) => {
                        const a = slotTime(x.start_ts);
                        const b = slotTime(x.end_ts);
                        const mins = minutesBetween(x.start_ts, x.end_ts);
                        return (
                          <tr key={`${x.channel_id}-${x.start_ts}`}>
                            <td>{a.day}</td>
                            <td className="mono">{`${a.time} – ${b.time}${b.day === a.day ? "" : " (+1 day)"}`}</td>
                            <td className="mono">{x.title_id}</td>
                            <td className="num">{mins == null ? "—" : `${Math.floor(mins / 60)}h ${String(mins % 60).padStart(2, "0")}m`}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
{p.slots.total > PAGE && (
                <footer className="mrep__foot">
                  <Pager offset={p.slotOffset} total={p.slots.total} onOffset={p.onSlotOffset} noun="slots" />
                </footer>
)}
              </>
            ) : (
              p.slotDay || p.slotQuery ? (
                <EmptyArt title="No slots match these filters">Pick another day, or clear the title search.</EmptyArt>
              ) : chosen?.decision === "go" ? (
                <Loading kind="table" cols={4} rows={8} label="Loading the schedule…" />
              ) : (
                <EmptyArt kind="held" title="No schedule for this channel">It's held back: its cleared titles don't fill a full week.</EmptyArt>
              )
            )}
          </>
        )}
      </Section>

      {/* 5 Rights: charts or table */}
      <Section
        id="mrep-rights"
        icon={ShieldCheckIcon}
        title="Rights decisions"
        lead={
          rightsView === "chart"
            ? "Where titles are cleared for FAST, and why the rest aren't. Choose a bar to list those pairs in the table."
            : "Each title–territory pair with its rights decision and the contract clause or catalogue row behind it."
        }
        plain={rightsView === "chart"}
        action={<ViewSwitch label="Rights" value={rightsView} onChange={setRightsView} />}
      >
        {rightsView === "chart" ? (
          <div className="mrep__charts">
            <ChartCard title="Rights by territory" desc="Queued title–territory pairs, by outcome" legend={<Legend series={RIGHTS} />}>
              {insights ? (
                <HBarChart
                  label="Rights by territory"
                  series={RIGHTS}
                  rows={insights.rights_by_territory.map((t) => ({ id: t.territory, label: place(t.territory), sub: t.territory, values: { cleared: t.cleared, unclear: t.unclear, not_cleared: t.not_cleared } }))}
                  fmt={(v) => num(Math.round(v))}
                  onRow={(id) => {
                    p.onTerritory(id);
                    p.onOffset(0);
                    setRightsView("table");
                  }}
                  activeId={p.territory}
                />
              ) : (
                <EmptyArt title="This chart couldn't be loaded">Reload the page to try again. The table view lists every pair.</EmptyArt>
              )}
            </ChartCard>
            <ChartCard title="Why pairs aren't cleared" desc="Reasons behind every unclear and not cleared pair" legend={<Legend series={RIGHTS.slice(1)} />}>
              {insights ? (
                <HBarChart
                  label="Why pairs aren't cleared"
                  labelWidth={210}
                  series={[{ key: "count", name: "Pairs", color: "var(--rc-bad)" }]}
                  rows={insights.rights_by_reason
                    .filter((r) => r.label !== "cleared")
                    .map((r) => ({
                      id: `${r.label}:${r.reason}`,
                      label: r.reason.charAt(0).toUpperCase() + r.reason.slice(1),
                      sub: rightsName[r.label],
                      values: { count: r.count },
                      color: r.label === "unclear" ? "var(--rc-warn)" : "var(--rc-bad)",
                    }))}
                  fmt={(v) => num(Math.round(v))}
                  onRow={(id) => {
                    const [label, ...reason] = id.split(":");
                    p.onLabel(label);
                    p.onRightsQuery(reason.join(":"));
                    p.onOffset(0);
                    setRightsView("table");
                  }}
                />
              ) : (
                <EmptyArt title="This chart couldn't be loaded">Reload the page to try again. The table view lists every pair.</EmptyArt>
              )}
            </ChartCard>
          </div>
        ) : (
          <>
            <div className="mrep__filters">
              <Filter label="Rights status">
                <SegmentedControl
                  aria-label="Rights status"
                  size="sm"
                  value={p.label || "all"}
                  onChange={(v) => {
                    p.onLabel(v === "all" ? "" : v);
                    p.onOffset(0);
                  }}
                  options={[
                    { value: "all", label: `All (${num(s.queue_pairs ?? 0)})` },
                    { value: "cleared", label: `Cleared (${num(counts.cleared)})` },
                    { value: "unclear", label: `Unclear (${num(counts.unclear)})` },
                    { value: "not_cleared", label: `Not cleared (${num(counts.not_cleared)})` },
                  ]}
                />
              </Filter>
              <Filter label="Country">
                <Select
                  aria-label="Country"
                  size="sm"
                  value={p.territory || "all"}
                  onChange={(v) => {
                    p.onTerritory(v === "all" ? "" : v);
                    p.onOffset(0);
                  }}
                  options={[
                    { value: "all", label: "All countries" },
                    ...[...(insights?.rights_by_territory ?? [])].sort((a, b) => place(a.territory).localeCompare(place(b.territory))).map((t) => ({ value: t.territory, label: place(t.territory), description: t.territory })),
                  ]}
                />
              </Filter>
              <Filter label="Search" grow>
                <TextField
                  aria-label="Search rights"
                  size="sm"
                  placeholder="Title ID or reason"
                  prefix={<Icon icon={SearchIcon} size={14} />}
                  value={p.rightsQuery}
                  onChange={(e) => {
                    p.onRightsQuery(e.target.value);
                    p.onOffset(0);
                  }}
                />
              </Filter>
            </div>
            <Showing
              shown={p.rights.total}
              total={s.queue_pairs ?? p.rights.total}
              noun="title–country pairs"
              onClear={() => {
                p.onLabel("");
                p.onTerritory("");
                p.onRightsQuery("");
                p.onOffset(0);
              }}
            />
            <div className="mrep__table-wrap" aria-busy={p.rightsBusy || undefined}>
              <table className="mrep__table">
                <thead>
                  <tr>
                    <th>Title</th>
                    <th>Territory</th>
                    <th>Rights</th>
                    <th>Reason</th>
                    <th>Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {p.rights.items.map((r) => (
                    <tr key={`${r.title_id}-${r.territory}`}>
                      <td className="mono">{r.title_id}</td>
                      <td>
                        <span className="mrep__place">
                          {place(r.territory)}
                          <small>{r.territory}</small>
                        </span>
                      </td>
                      <td>
                        <Badge tone={rightsTone[r.rights] ?? "neutral"} icon={rightsIcon[r.rights]}>{rightsName[r.rights] ?? r.rights}</Badge>
                      </td>
                      <td className="mrep__reason">{r.reason}</td>
                      <td>
                        <span className="mrep__evidence">
                          {r.evidence.map((e: any, i: number) => (
                            <button key={i} type="button" className="mrep__chip" onClick={() => p.onEvidence(e)} title={e.quote ?? undefined}>
                              {e.id}
                            </button>
                          ))}
                        </span>
                      </td>
                    </tr>
                  ))}
                  {!p.rights.items.length && (
                    <tr>
                      <td colSpan={5}>
                        <EmptyArt title="No pairs match these filters">Try another country or status, or clear the filters.</EmptyArt>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
{p.rights.total > PAGE && (
            <footer className="mrep__foot">
              <Pager offset={p.offset} total={p.rights.total} onOffset={p.onOffset} noun="pairs" />
            </footer>
)}
          </>
        )}
      </Section>

      {/* 6 Demand context */}
      <Section id="mrep-demand" icon={ActivityIcon} title="Demand context" lead="The observed demand behind the trending themes: search interest, ad fill rate and CPM.">
        <MediaDashboard runId={p.runId} onStep={p.onStep} />
      </Section>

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

/** One channel's economics, laid out as figures instead of raw JSON */
function Economics({ c }: { c: any }) {
  const titles: any[] = Array.isArray(c.economics) ? c.economics : [];
  return (
    <div className="mrep__econ">
      <dl className="mrep__econ-figs">
        <div><dt>Revenue</dt><dd>{usd(c.revenue)}</dd></div>
        <div><dt>Cost</dt><dd>{usd(c.cost)}</dd></div>
        <div><dt>Revenue ÷ cost</dt><dd>{c.cost ? `${(c.revenue / c.cost).toFixed(2)}×` : "—"}</dd></div>
        {c.stream_cost != null && <div><dt>Streaming cost</dt><dd>{usd(c.stream_cost)}</dd></div>}
        <div><dt>Titles</dt><dd>{(c.title_ids ?? titles).length}</dd></div>
      </dl>
      {titles.length > 0 && (
        <details className="mrep__raw">
          <summary>{`Per-title calculation (${titles.length} titles)`}</summary>
          <pre>{JSON.stringify(titles, null, 2)}</pre>
        </details>
      )}
    </div>
  );
}
