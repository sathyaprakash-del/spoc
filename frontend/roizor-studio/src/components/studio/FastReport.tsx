/*
 * The FAST channel report, read from the FAST pipeline's out folder through /api/media/fast/*.
 *
 * Outcome first, inputs last:
 * 1 Header         language, which data (current or a run), as of and the launch week
 * 2 Summary        channels with a valid week, themes kept, ads, revenue, titles resting
 * 3 Needs action   each open issue with the one action that addresses it
 * 4 Channels       one comparable row per channel; picking one opens its detail
 * 5 Channel        tabs: Themes (the 20% rule), Week (7 days on a 24-hour axis), Ads (by daypart), Ladder
 * 6 Trends         the themes the pipeline started from and what the filters decided
 *
 * Every figure comes from the files of the chosen workspace; nothing is estimated here.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { displayTitle } from "@/lib/blockInfo";
import { AlertIcon, ArrowRightIcon, CalendarClockIcon, CalendarIcon, ChevronDownIcon, ChevronLeftIcon, ChevronRightIcon, CircleCheckIcon, ClapperboardIcon, HistoryIcon, ListFilterIcon, MegaphoneIcon, TrendingUpIcon, WalletIcon, type IconData } from "@/lib/icons";
import { mediaApi } from "@/lib/mediaApi";
import { Icon } from "./Icon";
import { Loading } from "./Loading";
import { DownloadMenu, PRINT_PREP, downloadCsv, printReport, useStuck } from "./reportKit";
import { Placeholder } from "./Placeholder";

// Theme colours: bright violet, tangerine, royal iris, lavender (then peach, slate, taupe). Clear, slightly bright
// tones that sit with the purple brand; no blue, pink, green, red or yellow (status keeps those). Dark and light
// tones alternate so the first four stay clearly apart, also for colour-blind readers.
const PALETTE = ["#9466ff", "#ff9a52", "#5e3fd6", "#cbbcff", "#ffc48f", "#8f98ab", "#b9967a"];
const LIGHT_INK = new Set(["#ff9a52", "#cbbcff", "#ffc48f"]);
const inkOn = (c: string) => (LIGHT_INK.has(c) ? "#1d1530" : "#ffffff");
// Dayparts as the pipeline defines them (fastlib/defaults.json), in hours.
const DAYPART_HOURS: { name: string; short: string; from: number; to: number }[] = [
  { name: "late night", short: "Late night", from: 0, to: 5 },
  { name: "early morning", short: "Early morning", from: 5, to: 9 },
  { name: "morning", short: "Morning", from: 9, to: 12 },
  { name: "afternoon", short: "Afternoon", from: 12, to: 16 },
  { name: "evening", short: "Evening", from: 16, to: 19 },
  { name: "prime time", short: "Prime time", from: 19, to: 23 },
  { name: "night", short: "Night", from: 23, to: 24 },
];
const DAY_MIN = 1440;

type Lang = { code: string; name: string };
type Card = {
  channel_id: string;
  name: string;
  language_name: string;
  state: string;
  genres: string;
  description: string;
  planned_themes: string[];
  open_slot_percent: number | null;
  week: { ok: boolean; shares: Record<string, number>; days_by_agent: number } | null;
  ads: { breaks: number; spots: number; ads: number; promos: number; tiers: Record<string, number>; revenue_usd_dummy: number } | null;
  ladder: Record<string, number> | null;
};
type Overview = { as_of: string | null; launch_week: string[] | null; channels: Card[] };
type Theme = {
  rank: number;
  theme: string;
  source: string;
  region: string;
  score: number | null;
  people: string;
  latest_event_date: string;
  windows: string;
  description: string;
  stage1: string;
  stage1_reason: string;
  stage2: string;
  stage2_reason: string;
  final: string;
  planned_on: string[];
};
type Airing = Record<string, string>;
type Detail = {
  plan: { accepted: { theme: string; on_air_hours: number; share_percent: number }[]; skipped: { theme: string; reason: string }[]; open_slot_percent: number; min_share_percent?: number; break_rule?: { name: string } } | null;
  week: { weekend_peak_films: { date: string; title_id: string | null; title: string | null; theme: string | null; starts: string | null }[]; days: { day: number; date: string; source: string; ok: boolean }[]; week_check: { ok: boolean; errors?: string[]; share_percent: Record<string, number> } } | null;
  slots: { movies: { all: { best_slot: string } }; episodes: { all: { best_slot: string } } } | null;
  ads: { by_daypart: Record<string, { ads: number; gold: number; silver: number; bronze: number; revenue: number }>; tiers: Record<string, number>; ads: number; promos: number; revenue_usd_dummy: number } | null;
};
type LadderRow = { key: string; title: string; kind: string; status: string; strikes: string; paused_until: string; airings: string; judged_score: string; reason: string };
type DetailTab = "themes" | "week" | "ads" | "ladder";

const STATUS_TONE: Record<string, BadgeTone> = { retired: "danger", paused: "warning", retry: "neutral", active: "neutral" };
const DAYPARTS = ["late night", "early morning", "morning", "afternoon", "evening", "prime time", "night"];
const pct = (v: number, of: number) => (of ? Math.round((100 * v) / of) : 0);
const money = (v: number) => `$${Math.round(v).toLocaleString("en-US")}`;
const num = (v: number) => v.toLocaleString("en-US");
const cap = (s: string) => displayTitle(s);
/** "2026-12-17" → "17 Dec" inside free text; "a..b" ranges → "a – b" */
const readable = (s: string) => s.replace(/(\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2})/g, "$1 – $2").replace(/\d{4}-\d{2}-\d{2}/g, (m) => new Date(`${m}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" }));
const dateText = (iso: string | null | undefined, year = true) =>
  iso ? new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(year ? { year: "numeric" } : {}) }) : "";

function useGet<T>(path: string | null): { data: T | null; error: string } {
  const [state, setState] = useState<{ path: string | null; data: T | null; error: string }>({ path: null, data: null, error: "" });
  useEffect(() => {
    if (!path) return;
    let live = true;
    mediaApi<T>(path)
      .then((data) => live && setState({ path, data, error: "" }))
      .catch((e: Error) => live && setState({ path, data: null, error: e.message }));
    return () => {
      live = false;
    };
  }, [path]);
  // data of an older request is not shown for a new path
  return state.path === path ? { data: state.data, error: state.error } : { data: null, error: "" };
}

function BlockHead({ title, count, lead }: { title: string; count?: string | number | null; lead?: string }) {
  return (
    <header className="fr-block__head">
      <h3 className="fr-block__title">{title}{count != null && <small>{count}</small>}</h3>
      {lead && <p className="fr-block__lead">{lead}</p>}
    </header>
  );
}

function Section({ id, title, lead, aside, children }: { id: string; title: string; lead?: string; aside?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="fr-sec" aria-labelledby={id}>
      <header className="fr-sec__head">
        <div>
          <h2 id={id} className="fr-sec__title">{title}</h2>
          {lead && <p className="fr-sec__lead">{lead}</p>}
        </div>
        {aside}
      </header>
      {children}
    </section>
  );
}

function Kpi({ icon, label, value, of, note, tone, children }: { icon: IconData; label: string; value: string; of?: string; note?: string; tone?: "ok" | "warn"; children?: React.ReactNode }) {
  return (
    <div className="fr-kpi" data-tone={tone}>
      <span className="fr-kpi__label"><span className="fr-kpi__icon"><Icon icon={icon} size={15} /></span>{label}</span>
      <span className="fr-kpi__value">{value}{of && <small>{of}</small>}</span>
      {children && <span className="fr-kpi__viz">{children}</span>}
      {note && <span className="fr-kpi__note">{note}</span>}
    </div>
  );
}

type Issue = { id: string; tone: "danger" | "warning" | "info"; title: string; text: string; who?: string; name?: string; tag?: string; icon?: IconData; action?: { label: string; run: () => void } };

export function FastReport({ preferred = "" }: { preferred?: string }) {
  const workspaces = useGet<{ id: string; label: string }[]>("/fast/workspaces");
  const [picked, setPicked] = useState("");
  const reportRef = useRef<HTMLDivElement>(null);
  const toolbarRef = useStuck<HTMLDivElement>();
  const WS = picked || (workspaces.data?.some((w) => w.id === preferred) ? preferred : "fast");
  const setup = useGet<{ languages: Lang[] }>("/fast/setup");
  const languages = setup.data?.languages ?? [];
  const [language, setLanguage] = useState("ta");
  const [channelId, setChannelId] = useState("");
  const [tab, setTab] = useState<DetailTab>("themes");
  const [trendFilter, setTrendFilter] = useState<"all" | "planned" | "kept" | "dropped">("all");
  const detailRef = useRef<HTMLDivElement>(null);
  const trendsRef = useRef<HTMLDivElement>(null);

  // one small request for each language, so a tab can say whether it has data
  const ta = useGet<Overview>(`/fast/${WS}/overview?language=ta`);
  const te = useGet<Overview>(`/fast/${WS}/overview?language=te`);
  const ml = useGet<Overview>(`/fast/${WS}/overview?language=ml`);
  const kn = useGet<Overview>(`/fast/${WS}/overview?language=kn`);
  const overviews: Record<string, Overview | null> = { ta: ta.data, te: te.data, ml: ml.data, kn: kn.data };
  const overview = overviews[language];
  const errors: Record<string, string> = { ta: ta.error, te: te.error, ml: ml.error, kn: kn.error };
  const hasData = (code: string) => !!overviews[code]?.channels.some((c) => c.planned_themes.length > 0);

  const themes = useGet<Theme[]>(`/fast/${WS}/themes?language=${language}`);
  const langName = languages.find((l) => l.code === language)?.name ?? language;

  useEffect(() => {
    setChannelId("");
    setTrendFilter("all");
  }, [language]);
  useEffect(() => {
    if (!channelId && overview) setChannelId(overview.channels.find((c) => c.week)?.channel_id ?? overview.channels[0]?.channel_id ?? "");
  }, [overview, channelId]);

  const channels = overview?.channels ?? [];
  const all = themes.data ?? [];
  const kept = all.filter((t) => t.final === "keep");
  const totals = useMemo(() => {
    const valid = channels.filter((c) => c.week?.ok).length;
    const ads = channels.reduce((s, c) => s + (c.ads?.ads ?? 0), 0);
    const promos = channels.reduce((s, c) => s + (c.ads?.promos ?? 0), 0);
    const revenue = channels.reduce((s, c) => s + (c.ads?.revenue_usd_dummy ?? 0), 0);
    const paused = channels.reduce((s, c) => s + (c.ladder?.paused ?? 0), 0);
    const retired = channels.reduce((s, c) => s + (c.ladder?.retired ?? 0), 0);
    const resting = paused + retired;
    return { valid, ads, promos, revenue, resting, paused, retired };
  }, [channels]);

  const openChannel = (id: string, t: DetailTab = "themes") => {
    setChannelId(id);
    setTab(t);
    // Scroll to the part asked for once the channel has loaded (up to ~3 s); the top of the detail otherwise
    let tries = 0;
    const go = () => {
      const el = t === "themes" ? null : document.getElementById(`fr-b-${id}-${t}`);
      if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
      else if (t !== "themes" && tries++ < 30) setTimeout(go, 100);
      else detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    };
    requestAnimationFrame(go);
  };

  const issues: Issue[] = [];
  for (const c of channels) {
    if (c.week && !c.week.ok) {
      const top = Object.entries(c.week.shares).sort((a, b) => b[1] - a[1])[0];
      issues.push({ id: `${c.channel_id}-invalid`, tone: "danger", who: c.channel_id, name: c.name, tag: "Blocks launch", title: "The week isn't valid", text: top ? `${cap(top[0])} fills ${top[1]}% of the week, so the week check fails and no ads are planned.` : "The week check fails, so no ads are planned.", action: { label: `Open ${c.channel_id}`, run: () => openChannel(c.channel_id, "themes") } });
    } else if (!c.week) {
      issues.push({ id: `${c.channel_id}-noweek`, tone: "warning", who: c.channel_id, name: c.name, tag: "Not scheduled", title: "No week planned", text: `No theme reaches the 20% of the week it needs${c.open_slot_percent ? `; ${c.open_slot_percent}% of the week stays open` : ""}.`, action: { label: `Open ${c.channel_id}`, run: () => openChannel(c.channel_id, "themes") } });
    } else if ((c.open_slot_percent ?? 0) > 0) {
      issues.push({ id: `${c.channel_id}-open`, tone: "info", who: c.channel_id, name: c.name, icon: CalendarClockIcon, title: `${c.open_slot_percent}% of the week is open`, text: "The planned themes don't fill the week; the rest is left for other titles.", action: { label: `Open ${c.channel_id}`, run: () => openChannel(c.channel_id, "themes") } });
    }
  }
  const ladders = channels.filter((c) => c.ladder && (c.ladder.retired ?? 0) + (c.ladder.paused ?? 0) > 0);
  if (ladders.length) {
    const retired = ladders.reduce((n, c) => n + (c.ladder!.retired ?? 0), 0);
    const paused = ladders.reduce((n, c) => n + (c.ladder!.paused ?? 0), 0);
    const worst = [...ladders].sort((a, b) => (b.ladder!.retired ?? 0) + (b.ladder!.paused ?? 0) - ((a.ladder!.retired ?? 0) + (a.ladder!.paused ?? 0)))[0];
    issues.push({ id: "ladder", tone: "info", icon: HistoryIcon, title: `${retired} ${retired === 1 ? "title" : "titles"} retired and ${paused} paused`, text: `Across ${ladders.map((c) => c.channel_id).join(", ")}: titles that kept performing poorly are resting or retired.`, action: { label: `See ${worst.channel_id}'s ladder`, run: () => openChannel(worst.channel_id, "ladder") } });
  }
  const dropped = all.filter((t) => t.final !== "keep").length;
  if (dropped) issues.push({ id: "dropped", tone: "info", icon: ListFilterIcon, title: `${dropped} of ${all.length} trends were dropped`, text: "The filters removed them; each one says why.", action: { label: "Review", run: () => { setTrendFilter("dropped"); requestAnimationFrame(() => trendsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })); } } });

  if (setup.error) return <div className="mrep-empty"><h2>The FAST report is unavailable</h2><p>{setup.error}</p></div>;
  if (!setup.data) return <Loading kind="report" label="Loading the FAST channel report…" />;

  const blocking = channels.filter((c) => !c.week || !c.week.ok);
  const verdict = !channels.length ? "" : blocking.length
    ? `${totals.valid} of ${channels.length} channels are ready for the launch week. ${blocking.map((c) => c.channel_id).join(" and ")} ${blocking.length === 1 ? "needs" : "need"} a fix before going live.`
    : `All ${channels.length} channels have a valid week and are ready to go live.`;
  const wsOptions = (workspaces.data ?? []).map((w) => ({ value: w.id, label: w.id === "fast" ? "Current data" : `Run ${w.id.slice(0, 8)}`, description: w.id === "fast" ? "The pipeline's latest out folder" : "A saved test run" }));

  return (
    <div className="fr" ref={reportRef}>
      <header className="fr-head">
        {hasData(language) && channels.length > 0 && (
          <DownloadMenu
            items={[
              { kind: "pdf", title: "PDF report", text: "This report, ready to print or save as PDF", run: () => printReport(reportRef.current, `${langName} FAST channels report`) },
              { title: "Channels (CSV)", text: `${channels.length} channels: week, themes, ads, revenue`, run: () =>
                downloadCsv(`fast-${language}-channels-${WS}.csv`, [
                  ["Channel", "Name", "Genres", "Week", "Planned by agent (days)", "Themes", "Ads", "Promos", "Gold", "Silver", "Bronze", "Revenue (USD, dummy)", "Open slot %", "Active", "Retry", "Paused", "Retired"],
                  ...channels.map((c) => [c.channel_id, c.name, c.genres.split("|").map(cap).join(" / "), c.week ? (c.week.ok ? "Valid" : "Not valid") : "No week", c.week?.days_by_agent ?? "", c.planned_themes.map(cap).join(" / "), c.ads?.ads ?? "", c.ads?.promos ?? "", c.ads?.tiers.gold ?? "", c.ads?.tiers.silver ?? "", c.ads?.tiers.bronze ?? "", c.ads?.revenue_usd_dummy ?? "", c.open_slot_percent ?? "", c.ladder?.active ?? "", c.ladder?.retry ?? "", c.ladder?.paused ?? "", c.ladder?.retired ?? ""]),
                ]) },
              { title: "Trends (CSV)", text: `${all.length} trends with the filters' decisions`, run: () =>
                downloadCsv(`fast-${language}-trends-${WS}.csv`, [
                  ["Rank", "Theme", "Source", "Trend score", "Outcome", "Planned on", "Reason", "People", "Description"],
                  ...all.map((t) => [t.rank, cap(t.theme), cap(t.source), t.score ?? "", t.final === "keep" ? (t.planned_on.length ? "Planned" : "Kept, not planned") : `Dropped at stage ${t.stage1 === "drop" ? 1 : 2}`, t.planned_on.join(" / "), t.final === "keep" ? "" : cap(t.stage1 === "drop" ? t.stage1_reason : t.stage2_reason), t.people.split("; ").map((x) => x.split(":")[0]).join(" / "), t.description]),
                ]) },
            ]}
          />
        )}
        <div className="fr-head__titles">
          <p className="fr-head__eyebrow">FAST channel report</p>
          <h1 className="fr-head__title">{langName} FAST channels</h1>
          <p className="fr-head__meta">
            {overview?.as_of && <span><Icon icon={HistoryIcon} size={14} />Data as of {dateText(overview.as_of)}</span>}
            {overview?.launch_week && <span><Icon icon={CalendarIcon} size={14} />Launch week {dateText(overview.launch_week[0], false)} – {dateText(overview.launch_week[1])}</span>}
          </p>
          {hasData(language) && verdict && (
            <p className="fr-verdict" data-tone={blocking.length ? "warn" : "ok"}>
              <Icon icon={blocking.length ? AlertIcon : CircleCheckIcon} size={16} />
              {verdict}
            </p>
          )}
        </div>
      </header>

      <div className="fr-toolbar" ref={toolbarRef}>
        <div className="fr-langbar"><span className="fr-langbar__label" aria-hidden>Language</span><div className="fr-langs" role="tablist" aria-label="Language">
          {languages.map((l) => (
            <button key={l.code} type="button" role="tab" aria-selected={l.code === language} className="fr-lang" data-empty={!hasData(l.code) || undefined} onClick={() => setLanguage(l.code)}>
              <span>{l.name}</span>
              <small>{errors[l.code] ? "Unavailable" : !overviews[l.code] ? "Loading…" : hasData(l.code) ? `${overviews[l.code]?.channels.length ?? 0} channels` : "No data"}</small>
            </button>
          ))}
        </div></div>
        {wsOptions.length > 1 && (
          <label className="fr-data">
            <span>Data</span>
            <Select size="sm" aria-label="Data" options={wsOptions} value={WS} onChange={(v) => { setPicked(v); setChannelId(""); }} />
          </label>
        )}
      </div>

      {errors[language] ? <Placeholder kind="error" title={`The ${langName} report couldn't load`} text={errors[language]} /> : !hasData(language) && overview ? (
        <Placeholder icon={ClapperboardIcon} title={`No ${langName} data yet`} text={`The FAST pipeline hasn't been run for ${langName}. When it is, its channels, weeks and trends appear here.`} />
      ) : (
        <>

          <div className="fr-kpis">
            <Kpi icon={CalendarIcon} label="Weeks ready" value={String(totals.valid)} of={` of ${channels.length}`} note={totals.valid === channels.length ? "Ready for the launch week" : "Need a fix before going live"} tone={totals.valid === channels.length ? "ok" : "warn"}>
              <span className="fr-kpi__chips">
                {totals.valid === channels.length
                  ? <span>All ready</span>
                  : channels.filter((c) => !c.week?.ok).map((c) => <span key={c.channel_id} data-tone="warn">{c.channel_id}</span>)}
              </span>
            </Kpi>
            <Kpi icon={TrendingUpIcon} label="Themes kept" value={String(kept.length)} of={` of ${all.length}`} note={`${all.length - kept.length} set aside`}>
              <span className="fr-kpi__chip">{`${kept.filter((t) => t.planned_on.length).length} planned on a channel`}</span>
            </Kpi>
            <Kpi icon={MegaphoneIcon} label="Ads planned" value={num(totals.ads)} note="Across the launch week">
              <span className="fr-kpi__chip">{`+ ${num(totals.promos)} promos`}</span>
            </Kpi>
            <Kpi icon={WalletIcon} label="Revenue" value={money(totals.revenue)} note="Dummy prices">
              <span className="fr-kpi__chip">{totals.ads ? `${money(totals.revenue / totals.ads)} per ad` : "–"}</span>
            </Kpi>
            <Kpi icon={HistoryIcon} label="Titles resting" value={String(totals.resting)} note="Titles that performed poorly">
              <span className="fr-kpi__chips"><span>{totals.paused} paused</span><span>{totals.retired} retired</span></span>
            </Kpi>
          </div>

          {(() => {
            const fix = issues.filter((i) => i.tone !== "info").sort((a, b) => (a.tone === "danger" ? 0 : 1) - (b.tone === "danger" ? 0 : 1));
            const know = issues.filter((i) => i.tone === "info");
            const lead = !issues.length ? undefined : fix.length ? `${fix.length} ${fix.length === 1 ? "channel needs" : "channels need"} a fix before going live${know.length ? `, and ${know.length} ${know.length === 1 ? "thing is" : "things are"} worth a look` : ""}.` : "Nothing blocks the launch. A few things are worth a look.";
            return (
              <Section id="fr-actions" title="Needs attention" lead={lead}>
                {!issues.length ? (
                  <Placeholder kind="done" size="sm" title="Nothing needs attention" text="Every channel has a valid week." />
                ) : (
                  <div className="fr-attn">
                    {fix.length > 0 && (
                      <div className="fr-attn__group" data-group="fix">
                        <h3 className="fr-sub">Fix before launch<small>{fix.length}</small></h3>
                        <ul className="fr-blockers">
                          {fix.map((i) => (
                            <li key={i.id} className="fr-blocker" data-tone={i.tone}>
                              <div className="fr-blocker__top">
                                <span className="fr-blocker__tag"><Icon icon={AlertIcon} size={13} />{i.tag}</span>
                                {i.who && <span className="fr-blocker__who">{i.who}</span>}
                              </div>
                              <div className="fr-blocker__body">
                                <strong>{i.title}</strong>
                                {i.name && <span className="fr-blocker__name">{i.name}</span>}
                                <p>{i.text}</p>
                              </div>
                              {i.action && <Button variant="secondary" size="sm" iconRight={<Icon icon={ArrowRightIcon} size={14} />} onClick={i.action.run}>{i.action.label}</Button>}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {know.length > 0 && (
                      <div className="fr-attn__group" data-group="know">
                        <h3 className="fr-sub">Good to know<small>{know.length}</small></h3>
                        <ul className="fr-knows">
                          {know.map((i) => (
                            <li key={i.id} className="fr-know">
                              <span className="fr-know__icon"><Icon icon={i.icon ?? AlertIcon} size={15} /></span>
                              <span className="fr-know__text">
                                <strong>{i.who && <span className="fr-blocker__who">{i.who}</span>}{i.title}</strong>
                                <span>{i.name ? `${i.name}. ` : ""}{i.text}</span>
                              </span>
                              {i.action && <button type="button" className="fr-link" onClick={i.action.run}>{i.action.label}<Icon icon={ArrowRightIcon} size={13} /></button>}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                )}
              </Section>
            );
          })()}

          <Section id="fr-channels" title="Channels" lead="One row per channel. Pick one to see its themes, week, ads and ladder.">
            {!overview ? <Loading kind="table" label="Loading the channels…" /> : (
              <div className="fr-table-wrap">
                <table className="fr-table fr-table--click">
                  <thead>
                    <tr><th>Channel</th><th>Week</th><th>Themes</th><th className="num">Ads</th><th className="num">Revenue</th><th className="num">Open slot</th><th className="num">Resting</th><th aria-label="Open" /></tr>
                  </thead>
                  <tbody>
                    {channels.map((c) => (
                      <tr key={c.channel_id} data-selected={c.channel_id === channelId || undefined} onClick={() => openChannel(c.channel_id, tab)}>
                        <td>
                          <span className="fr-chan"><b>{c.channel_id} · {c.name}</b><small>{c.genres.split("|").map(cap).join(" · ")}</small></span>
                        </td>
                        <td>{c.week ? <Badge tone={c.week.ok ? "success" : "danger"} dot>{c.week.ok ? "Valid" : "Not valid"}</Badge> : <Badge tone="warning" dot>No week</Badge>}</td>
                        <td className="fr-chan__themes">{c.planned_themes.length ? c.planned_themes.map(cap).join(", ") : <span className="muted">None reach 20%</span>}</td>
                        <td className="num">{c.ads ? num(c.ads.ads) : "–"}</td>
                        <td className="num">{c.ads ? money(c.ads.revenue_usd_dummy) : "–"}</td>
                        <td className="num">{c.open_slot_percent ? `${c.open_slot_percent}%` : "–"}</td>
                        <td className="num">{c.ladder ? (c.ladder.retired ?? 0) + (c.ladder.paused ?? 0) : "–"}</td>
                        <td className="fr-row-go">
                          <button type="button" className="fr-go" aria-label={`Open ${c.channel_id}`} onClick={(e) => { e.stopPropagation(); openChannel(c.channel_id, tab); }}>
                            <Icon icon={ArrowRightIcon} size={14} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>

          <div ref={detailRef} className="fr-anchor">
            {channelId && <Section id="fr-detail-sec" title="Channel detail" lead="Themes, week, ads and ladder for one channel. Pick a row above, or step through with the arrows.">
              <ChannelDetail key={`${WS}-${channelId}`} WS={WS} id={channelId} card={channels.find((c) => c.channel_id === channelId)} tab={tab} onTab={setTab} siblings={channels.map((c) => c.channel_id)} onGo={(x) => openChannel(x, "themes")} />
            </Section>}
          </div>

          <div ref={trendsRef} className="fr-anchor">
            <Section
              id="fr-trends"
              title={`${langName} trends`}
              lead="The themes the pipeline started from, what the filters decided, and the channels that plan them."
              aside={
                <div className="fr-filter" role="radiogroup" aria-label="Show trends">
                  {([
                    ["all", "All", all.length],
                    ["planned", "Planned", kept.filter((t) => t.planned_on.length).length],
                    ["kept", "Kept, not planned", kept.filter((t) => !t.planned_on.length).length],
                    ["dropped", "Dropped", dropped],
                  ] as const).map(([k, label, n]) => (
                    <button key={k} type="button" role="radio" aria-checked={trendFilter === k} className="fr-filter__opt" onClick={() => setTrendFilter(k)}>
                      {label}<small>{n}</small>
                    </button>
                  ))}
                </div>
              }
            >
              {themes.error ? <Placeholder kind="error" size="sm" title="The trends couldn't load" text={themes.error} /> : !themes.data ? <Loading kind="table" label="Loading the trends…" /> : (
                <Trends rows={all} filter={trendFilter} />
              )}
            </Section>
          </div>
          <footer className="fr-foot">
            {`Every figure comes from the FAST pipeline's files (${WS === "fast" ? "current data" : `run ${WS.slice(0, 8)}`}${overview?.as_of ? `, as of ${dateText(overview.as_of)}` : ""}). Nothing here is estimated; ad prices and fill rates are dummy values.`}
          </footer>
        </>
      )}
    </div>
  );
}

function Trends({ rows, filter }: { rows: Theme[]; filter: "all" | "planned" | "kept" | "dropped" }) {
  const [more, setMore] = useState(false);
  useEffect(() => {
    const before = () => setMore(true);
    window.addEventListener("beforeprint", before);
    window.addEventListener(PRINT_PREP, before);
    return () => {
      window.removeEventListener("beforeprint", before);
      window.removeEventListener(PRINT_PREP, before);
    };
  }, []);
  const shown = rows.filter((t) => filter === "all" || (filter === "dropped" ? t.final !== "keep" : t.final === "keep" && (filter === "planned" ? t.planned_on.length > 0 : t.planned_on.length === 0)));
  const max = Math.max(1, ...rows.map((t) => t.score ?? 0));
  const list = more ? shown : shown.slice(0, 10);
  if (!shown.length) return <Placeholder kind="search" size="sm" title="No trends here" text="No trend matches this filter. Pick another one above." />;
  return (
    <>
      <div className="fr-table-wrap">
        <table className="fr-table fr-table--trends">
          <thead>
            <tr><th className="fr-col-rank">#</th><th>Theme</th><th>Source</th><th>Trend score</th><th>Outcome</th></tr>
          </thead>
          <tbody>
            {list.map((t, n) => {
              const keep = t.final === "keep";
              const people = t.people ? t.people.split("; ").map((p) => p.split(":")[0].trim()).filter(Boolean) : [];
              const level = t.score == null ? null : t.score / max >= 0.8 ? "high" : t.score / max >= 0.55 ? "mid" : "low";
              return (
                <tr key={t.theme} data-muted={!keep || undefined}>
                  <td className="fr-col-rank"><span className="fr-rank" data-top={(t.rank ?? n + 1) <= 3 || undefined}>{t.rank ?? n + 1}</span></td>
                  <td>
                    <div className="fr-theme">
                      <b>{cap(t.theme)}</b>
                      <small className="fr-theme__desc" title={t.description}>{readable(t.description)}</small>
                      {people.length > 0 && (
                        <span className="fr-people" title={people.join(", ")}>
                          {people.slice(0, 3).map((p) => (
                            <span key={p} className="fr-person"><i aria-hidden>{p.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase()}</i>{p}</span>
                          ))}
                          {people.length > 3 && <span className="fr-person fr-person--more">+{people.length - 3}</span>}
                        </span>
                      )}
                    </div>
                  </td>
                  <td><Badge tone={t.source === "trends" ? "purple" : "neutral"}>{cap(t.source)}</Badge></td>
                  <td className="fr-score">
                    {t.score !== null ? (
                      <span className="fr-meter" data-level={level}>
                        <span className="fr-meter__n">{t.score}</span>
                        <span className="fr-meter__bar"><i style={{ width: `${(100 * t.score) / max}%` }} /></span>
                      </span>
                    ) : t.windows ? (
                      <span className="fr-live"><i aria-hidden />{`Live ${readable(t.windows.split("; ")[0])}`}</span>
                    ) : (
                      <span className="muted">–</span>
                    )}
                  </td>
                  <td className="fr-outcome">
                    {keep ? (
                      t.planned_on.length ? (
                        <span className="fr-out" data-out="planned">
                          <Badge tone="success" dot>Planned on</Badge>
                          <span className="fr-chips">{t.planned_on.map((c) => <span key={c}>{c}</span>)}</span>
                        </span>
                      ) : (
                        <span className="fr-out" data-out="kept">
                          <Badge tone="neutral" dot>Kept</Badge>
                          <span className="fr-out__why">Not planned this week</span>
                        </span>
                      )
                    ) : (
                      <span className="fr-out fr-out--stack" data-out="dropped">
                        <Badge tone="danger" dot>{`Dropped · stage ${t.stage1 === "drop" ? 1 : 2}`}</Badge>
                        <span className="fr-out__why">{cap(t.stage1 === "drop" ? t.stage1_reason : t.stage2_reason)}</span>
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {shown.length > 10 && (
        <Button className="fr-trends-more" variant="ghost" size="sm" icon={<Icon icon={ChevronDownIcon} className={more ? "fr-flip" : undefined} />} onClick={() => setMore((v) => !v)}>
          {more ? "Show fewer" : `Show all ${shown.length}`}
        </Button>
      )}
    </>
  );
}

/** The week by theme as a donut: each planned theme's share of the week (what the week schedules, or what's
 *  available when there's no week), the open rest in gray; a legend with the figures beside it. */
function ThemeDonut({ accepted, skipped, scheduled, open, minShare, colour }: {
  accepted: { theme: string; on_air_hours: number; share_percent: number }[];
  skipped: { theme: string; reason: string }[];
  scheduled?: Record<string, number>;
  open: number;
  minShare: number;
  colour: (t: string) => string;
}) {
  const [hot, setHot] = useState<string | null>(null);
  const rows = accepted.map((a) => ({ key: a.theme, label: cap(a.theme), value: scheduled?.[a.theme] ?? a.share_percent, avail: a.share_percent, hours: a.on_air_hours, sched: scheduled?.[a.theme], color: colour(a.theme) }));
  const used = rows.reduce((n, r) => n + r.value, 0);
  const rest = Math.max(0, 100 - used, scheduled ? 0 : open);
  const slices = [...rows, ...(rest > 0.5 ? [{ key: "__open", label: "Open", value: rest, avail: 0, hours: 0, sched: undefined, color: "var(--details-bg)" }] : [])];
  const total = slices.reduce((n, r) => n + r.value, 0) || 1;
  const R = 70, W = 24, C = 2 * Math.PI * R;
  let at = 0;
  const hotRow = slices.find((r) => r.key === hot);
  if (!rows.length) return <Placeholder icon={ListFilterIcon} size="sm" title="No theme planned" text={`No theme reaches the ${minShare}% of the week it needs, so none is planned.`} />;
  return (
    <div className="fr-donut">
      <div className="fr-donut__chart">
        <svg viewBox="0 0 180 180" role="img" aria-label={`Share of the week by theme: ${rows.map((r) => `${r.label} ${r.value}%`).join(", ")}`}>
          <circle cx="90" cy="90" r={R} fill="none" stroke="var(--details-bg)" strokeWidth={W} />
          {slices.map((r) => {
            const len = (r.value / total) * C;
            const el = (
              <circle
                key={r.key}
                cx="90" cy="90" r={R} fill="none"
                stroke={r.color}
                strokeWidth={hot === r.key ? W + 6 : W}
                strokeDasharray={`${Math.max(0, len - 2)} ${C}`}
                strokeDashoffset={-at}
                transform="rotate(-90 90 90)"
                opacity={hot && hot !== r.key ? 0.35 : 1}
                onMouseEnter={() => setHot(r.key)}
                onMouseLeave={() => setHot(null)}
                className="fr-donut__slice"
              >
                <title>{`${r.label}: ${r.value}% of the week`}</title>
              </circle>
            );
            at += len;
            return el;
          })}
        </svg>
        <div className="fr-donut__center" aria-hidden>
          {hotRow ? (<><b>{`${hotRow.value}%`}</b><span>{hotRow.label}</span></>) : (<><b>{rows.length}</b><span>{rows.length === 1 ? "theme" : "themes"}</span></>)}
        </div>
      </div>
      <div className="fr-donut__side">
        <ul className="fr-donut__keys">
          {slices.map((r) => (
            <li key={r.key} data-hot={hot === r.key || undefined} data-open={r.key === "__open" || undefined} onMouseEnter={() => setHot(r.key)} onMouseLeave={() => setHot(null)}>
              <i style={{ background: r.color }} />
              <span className="fr-donut__k">{r.label}</span>
              <b data-over={(r.sched != null && r.sched > r.avail + 0.5) || undefined}>{`${r.value}%`}</b>
              <small>{r.key === "__open" ? "not planned" : r.sched != null && r.sched > r.avail + 0.5 ? `over ${r.avail}% available` : `of ${r.avail}% available · ${r.hours} h`}</small>
            </li>
          ))}
        </ul>
        {skipped.length > 0 && (
          <div className="fr-donut__skipped">
            <span className="fr-sub">{`Skipped · under ${minShare}%`}</span>
            <ul>{skipped.map((x) => <li key={x.theme}><b>{cap(x.theme)}</b><span>{x.reason}</span></li>)}</ul>
          </div>
        )}
      </div>
    </div>
  );
}

type WeekDay = { date: string; weekday: string; rows: Airing[] };
function WeekChart({ days, meta, peaks, peakFilms, themes, colour, sameSource, loading, error, breaks, adRows }: {
  days: WeekDay[]; meta: { date: string; source: string; ok: boolean }[]; peaks: Set<string | null>;
  peakFilms: { date: string; title_id: string | null; title: string | null; theme: string | null; starts: string | null }[];
  themes: string[]; colour: (t: string) => string; sameSource: string | null; loading: boolean; error?: string | null;
  breaks: Airing[]; adRows: Airing[];
}) {
  const box = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<{ r: Airing; x: number; y: number; peak: boolean; below: boolean } | null>(null);
  const show = (e: React.MouseEvent<HTMLElement> | React.FocusEvent<HTMLElement>, r: Airing, peak: boolean) => {
    const b = box.current?.getBoundingClientRect();
    const t = e.currentTarget.getBoundingClientRect();
    if (!b) return;
    const x = Math.min(Math.max(t.left + t.width / 2 - b.left, 150), b.width - 150);
    const below = t.top < 330;
    setTip({ r, x, y: below ? t.bottom - b.top : t.top - b.top, peak, below });
  };
  const pct = (h: number) => `${(100 * h) / 24}%`;
  const hhmm = (v: string) => v.slice(-5);
  const hours = (m: number) => (m >= 60 ? `${(m / 60).toFixed(m % 60 ? 1 : 0)} h` : `${Math.round(m)} min`);
  const peakList = peakFilms.filter((p) => p.title);

  return (
    <div className="fr-week" ref={box} onMouseLeave={() => setTip(null)}>
      <div className="fr-legend">
        {themes.map((t) => <span key={t}><i style={{ background: colour(t) }} />{cap(t)}</span>)}
        <span className="fr-legend__sep" aria-hidden />
        <span><i className="fr-legend__film" />Film</span>
        <span><i className="fr-legend__ep" />Episode</span>
        <span><i className="fr-legend__open" />Open</span>
        {peakList.length > 0 && <span><i className="fr-legend__peak">★</i>Weekend prime-time film</span>}
      </div>

      <div className="fr-wk" data-one={sameSource || undefined}>
        <span />
        <div className="fr-wk__band" aria-hidden>
          {DAYPART_HOURS.map((p) => (
            <span key={p.name} data-prime={p.name === "prime time" || undefined} style={{ left: pct(p.from), width: pct(p.to - p.from) }} title={`${p.short}: ${String(p.from).padStart(2, "0")}:00 to ${String(p.to).padStart(2, "0")}:00`}>
              {p.to - p.from >= 3 ? p.short : ""}
            </span>
          ))}
        </div>
        <span className="fr-wk__colhead">On air</span>
        <span />
        <div className="fr-wk__axis" aria-hidden>
          {[0, 3, 6, 9, 12, 15, 18, 21, 24].map((h) => <span key={h} style={{ left: pct(h) }}>{String(h).padStart(2, "0")}:00</span>)}
        </div>
        <span />

        {error ? <Placeholder kind="error" size="sm" title="The week couldn't load" text={error} /> : loading ? <Loading kind="timeline" label="Loading the week…" /> : days.map((day) => {
          const m = meta.find((x) => x.date === day.date);
          let aired = 0;
          const titles = new Set<string>();
          const weekend = /^(Sat|Sun)/.test(day.weekday);
          return (
            <div key={day.date} className="fr-wk__day" data-weekend={weekend || undefined}>
              <span className="fr-wk__label"><b>{day.weekday.slice(0, 3)}</b><span>{dateText(day.date, false)}</span></span>
              <div className="fr-wk__track" role="img" aria-label={`${day.weekday} ${day.date}: ${day.rows.length} airings`}>
                {day.rows.map((r) => {
                  const from = Number(r.start) - Number(r.day) * DAY_MIN;
                  const len = Math.min(Number(r.end) - Number(r.start), DAY_MIN - from);
                  aired += len;
                  titles.add(r.title_id);
                  const c = colour(r.theme);
                  const peak = r.kind === "film" && peaks.has(r.title_id);
                  const wide = len / DAY_MIN >= 0.075;
                  return (
                    <div
                      key={r.start}
                      className="fr-wk__seg"
                      data-kind={r.kind}
                      data-peak={peak || undefined}
                      data-on={tip?.r === r || undefined}
                      style={{ left: `${(100 * from) / DAY_MIN}%`, width: `${(100 * len) / DAY_MIN}%`, ["--c" as string]: c, color: inkOn(c) }}
                      onMouseEnter={(e) => show(e, r, peak)}
                    >
                      {wide && <span>{peak ? "★ " : ""}{r.title}</span>}
                    </div>
                  );
                })}
              </div>
              <span className="fr-wk__sum">
                <b>{titles.size} titles</b>
                <span>{aired >= DAY_MIN - 1 ? "Full day" : `${hours(DAY_MIN - aired)} open`}</span>
                {!sameSource && m && <Badge tone={m.ok ? (m.source === "agent" ? "purple" : "neutral") : "danger"}>{m.ok ? (m.source === "agent" ? "Agent" : "Rules") : "Not valid"}</Badge>}
              </span>
            </div>
          );
        })}
      </div>

      {tip && (() => {
        const r = tip.r;
        const st = Number(r.start), en = Number(r.end);
        const brk = breaks.filter((x) => x.title_id === r.title_id && Number(x.start) >= st && Number(x.start) < en);
        const clocks = new Set(brk.map((x) => x.start_clock));
        const ads = adRows.filter((x) => x.title_id === r.title_id && clocks.has(x.start_clock));
        const sum = (k: string) => ads.reduce((n, x) => n + Number(x[k] || 0), 0);
        const runtime = Math.round(en - st);
        const day = days.find((x) => x.date === r.date);
        const kind = r.kind === "film" ? "Film" : `Episode ${r.episode_no || ""}`.trim();
        return (
          <div className="fr-wk__tip" data-below={tip.below || undefined} style={{ left: tip.x, top: tip.y }} role="tooltip">
            <div className="fr-wk__tip-head">
              <b>{r.title}</b>
              {tip.peak && <span className="fr-wk__tip-star">★ Weekend prime time</span>}
            </div>
            <div className="fr-wk__tip-sub">
              <span className="fr-wk__tip-theme"><i style={{ background: colour(r.theme) }} />{cap(r.theme)}</span>
              <span>{kind}</span>
              <span>{r.source === "agent" ? "Planned by the agent" : "Planned by the rules"}</span>
            </div>
            <dl>
              <div><dt>When</dt><dd>{day ? `${day.weekday.slice(0, 3)} ${dateText(r.date, false)} · ` : ""}{hhmm(r.start_clock)} – {hhmm(r.end_clock)}</dd></div>
              <div><dt>Daypart</dt><dd>{cap(r.daypart)}</dd></div>
              <div><dt>Runtime</dt><dd>{runtime} min <small>({Math.round(Number(r.content_min))} show + {Math.round(Number(r.ad_min))} ads)</small></dd></div>
              <div><dt>Ad breaks</dt><dd>{r.breaks}{brk.length > 1 ? <small>{` · first ${hhmm(brk[0].start_clock)}, about every ${Math.round((Number(brk[brk.length - 1].start) - Number(brk[0].start)) / (brk.length - 1))} min`}</small> : brk.length === 1 ? <small>{` · at ${hhmm(brk[0].start_clock)}`}</small> : null}</dd></div>
              {ads.length > 0 && <div><dt>Spots</dt><dd>{num(sum("ads"))} ads · {num(sum("promos"))} promos</dd></div>}
              {ads.length > 0 && sum("ads") > 0 && <div><dt>Ad tiers</dt><dd>{num(sum("gold"))} gold · {num(sum("silver"))} silver · {num(sum("bronze"))} bronze</dd></div>}
              {ads.length > 0 && <div><dt>Revenue</dt><dd>{money(sum("revenue"))}</dd></div>}
            </dl>
          </div>
        );
      })()}

      {peakList.length > 0 && (
        <div className="fr-peaks">
          <h3 className="fr-sub">Weekend prime-time films</h3>
          <ul>
            {peakList.map((p) => (
              <li key={p.date}>
                <span className="fr-peaks__star" aria-hidden>★</span>
                <span className="fr-peaks__when">{p.starts}</span>
                <b>{p.title}</b>
                {p.theme && <span className="fr-peaks__theme"><i style={{ background: colour(p.theme) }} />{cap(p.theme)}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function ChannelDetail({ id, card, WS, tab, onTab, siblings, onGo }: { id: string; card?: Card; WS: string; tab: DetailTab; onTab: (t: DetailTab) => void; siblings: string[]; onGo: (id: string) => void }) {
  const detail = useGet<Detail>(`/fast/${WS}/channels/${id}`);
  const week = useGet<{ airings: Airing[]; breaks?: Airing[] }>(`/fast/${WS}/channels/${id}/week`);
  const adPlan = useGet<Airing[]>(`/fast/${WS}/channels/${id}/ads`);
  const ladder = useGet<LadderRow[]>(`/fast/${WS}/channels/${id}/ladder`);
  const d = detail.data;
  const themes = useMemo(() => (d?.plan?.accepted ?? []).map((a) => a.theme), [d]);
  const colour = (t: string) => PALETTE[Math.max(0, themes.indexOf(t)) % PALETTE.length];
  const peaks = new Set((d?.week?.weekend_peak_films ?? []).map((p) => p.title_id));
  const days = useMemo(() => {
    const out: { date: string; weekday: string; rows: Airing[] }[] = [];
    for (const r of week.data?.airings ?? []) {
      let day = out.find((x) => x.date === r.date);
      if (!day) out.push((day = { date: r.date, weekday: r.weekday, rows: [] }));
      day.rows.push(r);
    }
    return out;
  }, [week.data]);
  const resting = (ladder.data ?? []).filter((r) => r.status !== "active");
  const daysMeta = d?.week?.days ?? [];
  const sameSource = daysMeta.length && daysMeta.every((x) => x.ok && x.source === daysMeta[0].source) ? (daysMeta[0].source === "agent" ? "agent" : "rules") : null;

  if (detail.error) return <Placeholder kind="error" title="The channel couldn't load" text={detail.error} />;
  if (!d) return <Loading kind="cards" label="Loading the channel…" />;

  const tabs: { id: DetailTab; label: string; count?: number; off?: boolean }[] = [
    { id: "themes", label: "Themes", count: d.plan?.accepted.length },
    { id: "week", label: "Week", off: !d.week },
    { id: "ads", label: "Ads", off: !d.ads },
    { id: "ladder", label: "Ladder", count: ladder.data ? resting.length : undefined },
  ];
  const minShare = d.plan?.min_share_percent ?? 20;

  return (
    <section className="fr-detail" aria-labelledby="fr-detail-title">
      <header className="fr-detail__head">
        <div className="fr-detail__titles">
          <p className="fr-head__eyebrow">Channel</p>
          <h2 id="fr-detail-title" className="fr-detail__title">
            {id} · {card?.name ?? ""}
            {card?.week ? <Badge tone={card.week.ok ? "success" : "danger"} dot>{card.week.ok ? "Week valid" : "Week not valid"}</Badge> : <Badge tone="warning" dot>No week</Badge>}
          </h2>
          {card && <p className="fr-detail__sub">{card.genres.split("|").map(cap).join(" · ")}{card.description ? ` — ${card.description}` : ""}</p>}
        </div>
        <div className="fr-detail__side">
          <div className="fr-pager" aria-label="Other channels">
            {(() => {
              const at = siblings.indexOf(id);
              const prev = at > 0 ? siblings[at - 1] : null;
              const next = at >= 0 && at < siblings.length - 1 ? siblings[at + 1] : null;
              return (
                <>
                  <button type="button" className="fr-pager__btn" disabled={!prev} onClick={() => prev && onGo(prev)} aria-label={prev ? `Previous channel, ${prev}` : "No previous channel"}><Icon icon={ChevronLeftIcon} size={14} />{prev ?? ""}</button>
                  <span className="fr-pager__pos">{`${at + 1} of ${siblings.length}`}</span>
                  <button type="button" className="fr-pager__btn" disabled={!next} onClick={() => next && onGo(next)} aria-label={next ? `Next channel, ${next}` : "No next channel"}>{next ?? ""}<Icon icon={ChevronRightIcon} size={14} /></button>
                </>
              );
            })()}
          </div>
          <dl className="fr-facts">
            <div><dt>Planned by</dt><dd>{card?.week ? (card.week.days_by_agent >= 7 ? "Agent" : card.week.days_by_agent === 0 ? "Rules" : `Agent ${card.week.days_by_agent} d · Rules ${7 - card.week.days_by_agent} d`) : "–"}</dd></div>
            <div><dt>Promos</dt><dd>{d.ads ? num(d.ads.promos) : "–"}</dd></div>
            <div><dt>Best daypart</dt><dd>{d.slots ? `Films ${d.slots.movies.all.best_slot} · Episodes ${d.slots.episodes.all.best_slot}` : "–"}</dd></div>
            {d.plan?.break_rule && <div><dt>Break rule</dt><dd title="Minutes of programme between breaks / minutes of each break">{d.plan.break_rule.name}</dd></div>}
          </dl>
        </div>
      </header>

      <nav className="fr-jump" aria-label={`Jump to a part of ${id}`}>
        <span className="fr-jump__label">Jump to</span>
        {tabs.map((t) => (
          <button key={t.id} type="button" className="fr-jump__link" data-active={tab === t.id || undefined} data-off={t.off || undefined} onClick={() => { onTab(t.id); document.getElementById(`fr-b-${id}-${t.id}`)?.scrollIntoView({ behavior: "smooth", block: "start" }); }}>
            {t.label}
            {t.count != null && <small>{t.count}</small>}
          </button>
        ))}
      </nav>

      <div className="fr-detail__body">
        <section id={`fr-b-${id}-themes`} className="fr-block" aria-label="Themes">
          <BlockHead title="Themes" count={d.plan?.accepted.length} lead={`A theme is planned when its titles can fill at least ${minShare}% of the week. The ring shows how the week is split between them.`} />
          <ThemeDonut
            accepted={d.plan?.accepted ?? []}
            skipped={d.plan?.skipped ?? []}
            scheduled={d.week?.week_check.share_percent}
            open={d.plan?.open_slot_percent ?? 0}
            minShare={minShare}
            colour={colour}
          />
        </section>
        <section id={`fr-b-${id}-week`} className="fr-block" aria-label="Week">
          <BlockHead title="Week" lead={`Each row is one day, from midnight to midnight. Each block is one film or episode, coloured by its theme; point at a block for its time and ad breaks.${sameSource ? (sameSource === "agent" ? " Every day was planned by the agent." : " Every day was planned by the rules; the agent is off.") : ""}`} />
          {d.week ? (
          <WeekChart
            days={days}
            meta={d.week.days}
            peaks={peaks}
            peakFilms={d.week.weekend_peak_films}
            themes={themes}
            colour={colour}
            sameSource={sameSource}
            breaks={week.data?.breaks ?? []}
            adRows={adPlan.data ?? []}
            loading={!week.data}
            error={week.error}
          />
          ) : <Placeholder icon={CalendarIcon} size="sm" title="No week planned" text="No theme reaches the share of the week it needs." />}
        </section>
        <section id={`fr-b-${id}-ads`} className="fr-block" aria-label="Ads">
          <BlockHead title="Ads" count={d.ads ? num(d.ads.ads) : null} lead="Ads by daypart and price tier: gold sells highest, bronze lowest. The highest count in each tier is highlighted; prices and fill rates are dummy values." />
          {d.ads ? (
          <div className="fr-ads">
            <div className="fr-table-wrap">
              {(() => {
                const ads = d.ads!;
                const parts = DAYPARTS.filter((p) => ads.by_daypart[p]);
                const totalRev = parts.reduce((n, x) => n + (ads.by_daypart[x]?.revenue ?? 0), 0);
                const TIERS = ["gold", "silver", "bronze"] as const;
                const best = Object.fromEntries(TIERS.map((k) => [k, Math.max(...parts.map((p) => ads.by_daypart[p][k]))])) as Record<(typeof TIERS)[number], number>;
                const topRev = Math.max(...parts.map((p) => ads.by_daypart[p].revenue));
                const hours = (p: string) => { const h = DAYPART_HOURS.find((x) => x.name === p); return h ? `${String(h.from).padStart(2, "0")}:00 – ${String(h.to).padStart(2, "0")}:00` : ""; };
                const mix = (g: number, si: number, b: number, n: number) => (
                  <span className="fr-mixbar" role="img" aria-label={`Gold ${pct(g, n)}%, silver ${pct(si, n)}%, bronze ${pct(b, n)}%`}>
                    {([["gold", g], ["silver", si], ["bronze", b]] as const).map(([k, v]) => v > 0 && <i key={k} data-tier={k} style={{ flexGrow: v }} title={`${cap(k)}: ${num(v)} ads (${pct(v, n)}%)`} />)}
                  </span>
                );
                return (
              <table className="fr-table fr-table--tiers">
                <thead>
                  <tr>
                    <th>Daypart</th>
                    <th className="num">Ads</th>
                    <th className="fr-mixcol">Tier mix</th>
                    {TIERS.map((k) => <th key={k} className="num"><span className="fr-coinhead" data-tier={k}><i className="fr-coin" />{cap(k)}</span></th>)}
                    <th className="num">Revenue</th>
                  </tr>
                </thead>
                <tbody>
                  {parts.map((p) => {
                    const r = ads.by_daypart[p];
                    const top = r.revenue === topRev;
                    return (
                      <tr key={p} data-top={top || undefined}>
                        <td>
                          <span className="fr-dp"><b>{cap(p)}</b>{top && <span className="fr-dp__top">Top earner</span>}</span>
                          <small className="fr-dp__h">{hours(p)}</small>
                        </td>
                        <td className="num"><b>{num(r.ads)}</b></td>
                        <td className="fr-mixcol">{mix(r.gold, r.silver, r.bronze, r.ads)}</td>
                        {TIERS.map((k) => (
                          <td key={k} className="num fr-tval" data-tier={k} data-best={(r[k] === best[k] && r[k] > 0) || undefined}>
                            <span>{num(r[k])}</span><small>{`${pct(r[k], r.ads)}%`}</small>
                          </td>
                        ))}
                        <td className="num"><div className="fr-revc">
                          <b>{money(r.revenue)}</b>
                          <span className="fr-revc__bar"><i style={{ width: `${(100 * r.revenue) / topRev}%` }} /></span>
                          <small>{`${pct(r.revenue, totalRev)}% of revenue`}</small>
                        </div></td>
                      </tr>
                    );
                  })}
                </tbody>
                <tfoot>
                  <tr>
                    <td>Week total</td>
                    <td className="num">{num(ads.ads)}</td>
                    <td className="fr-mixcol">{mix(ads.tiers.gold ?? 0, ads.tiers.silver ?? 0, ads.tiers.bronze ?? 0, ads.ads)}</td>
                    {TIERS.map((k) => (
                      <td key={k} className="num fr-tval" data-tier={k}><span>{num(ads.tiers[k] ?? 0)}</span><small>{`${pct(ads.tiers[k] ?? 0, ads.ads)}%`}</small></td>
                    ))}
                    <td className="num"><div className="fr-revc"><b>{money(ads.revenue_usd_dummy)}</b><small>{`plus ${num(ads.promos)} promos`}</small></div></td>
                  </tr>
                </tfoot>
              </table>
                );
              })()}
            </div>
          </div>
          ) : <Placeholder icon={MegaphoneIcon} size="sm" title="No ads planned" text={card?.week ? "The week isn't valid, so no breaks are planned." : "There is no week to place them in."} />}
        </section>
        <section id={`fr-b-${id}-ladder`} className="fr-block" aria-label="Ladder">
          <BlockHead title="Ladder" count={ladder.data ? resting.length : null} lead="A title that performs poorly rests, gets another try, and is retired if it is still poor. Titles not active are listed below." />
          <div className="fr-ladder">
            {card?.ladder && (
              <div className="fr-ladder__sum">
                {(["active", "retry", "paused", "retired"] as const).map((k) => (
                  <span key={k}><Badge tone={STATUS_TONE[k]} dot>{cap(k)}</Badge><b>{card.ladder![k] ?? 0}</b></span>
                ))}
              </div>
            )}
            {ladder.error ? <Placeholder kind="error" size="sm" title="The ladder couldn't load" text={ladder.error} /> : !ladder.data ? <Loading kind="table" label="Loading the ladder…" /> : !resting.length ? <Placeholder kind="done" size="sm" title="Every title is active" text="None is paused, retried or retired." /> : (
              <div className="fr-table-wrap">
                <table className="fr-table">
                  <thead><tr><th>Title</th><th>Status</th><th className="num">Strikes</th><th className="num">Airings</th><th className="num">Score</th><th>Why</th></tr></thead>
                  <tbody>
                    {resting.map((r) => (
                      <tr key={r.key}>
                        <td><b>{r.title}</b>{r.kind !== "film" && <small className="muted"> · Series</small>}</td>
                        <td><Badge tone={STATUS_TONE[r.status] ?? "neutral"} dot>{cap(r.status)}</Badge></td>
                        <td className="num">{r.strikes}</td>
                        <td className="num">{r.airings}</td>
                        <td className="num">{r.judged_score}</td>
                        <td className="fr-why">{(() => { const t = readable(r.reason); return t.charAt(0).toUpperCase() + t.slice(1); })()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      </div>
    </section>
  );
}
