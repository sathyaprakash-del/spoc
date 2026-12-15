/*
 * The Trends report: what the Trends pipeline wrote to data/out/trends.csv, from /api/media/trends/*.
 * Same report language as the FAST report: header, figures (sources double as filters), numbered sections with
 * the themes and the records; PDF and CSV downloads.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ChevronDownIcon, ChevronLeftIcon, ChevronRightIcon, FileTextIcon, HistoryIcon, SearchIcon, TrendingUpIcon, XIcon } from "@/lib/icons";
import { mediaApi } from "@/lib/mediaApi";
import { Icon } from "./Icon";
import { Loading } from "./Loading";
import { DownloadMenu, PRINT_PREP, ReportKpi, ReportSection, downloadCsv, printReport } from "./reportKit";
import { Placeholder } from "./Placeholder";

type Output = {
  exists: boolean;
  path: string;
  modified: string | null;
  rows: number;
  by_source: Record<string, number>;
  by_region: Record<string, number>;
  themes: { theme: string; records: number; views: number; sources: string[]; latest: string }[];
};
type Rec = { record: string; region: string; source: string; theme: string; title: string; movie: string; names: string; views: string; interest: string; searches: string; date: string; check: string };
const PAGE = 25;
const THEMES_SHOWN = 12;
const num = (v: number) => v.toLocaleString("en-US");
const short = (v: number) => (v >= 1e6 ? `${(v / 1e6).toFixed(1)}M` : v >= 1e3 ? `${(v / 1e3).toFixed(1)}K` : String(v));
const sentence = (s: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);
const SOURCE_NAME: Record<string, string> = { youtube: "YouTube", news: "News", search: "Google search", trending: "Trending list", "trending list": "Trending list" };
const sourceName = (s: string) => SOURCE_NAME[s.toLowerCase()] ?? sentence(s);
const themeList = (t: string) => [...new Set(t.split(";").map((x) => x.trim()).filter(Boolean))];
const dateText = (iso: string | null | undefined) =>
  iso ? new Date(iso.length > 10 ? iso : `${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
const reach = (r: Rec) => (r.views ? `${short(Number(r.views))} views` : r.interest ? `Interest ${r.interest}` : r.searches ? `${short(Number(r.searches))} searches` : "–");

export function TrendsReport() {
  const [out, setOut] = useState<Output | null>(null);
  const [error, setError] = useState("");
  const [source, setSource] = useState("");
  const [theme, setTheme] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [allThemes, setAllThemes] = useState(false);
  const [page, setPage] = useState<{ total: number; items: Rec[] } | null>(null);
  const reportRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    mediaApi<Output>("/trends/output").then(setOut).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(() => setOffset(0), [source, theme, q]);
  useEffect(() => {
    if (!out?.exists) return;
    let live = true;
    const query = new URLSearchParams({ source, theme, q, limit: String(PAGE), offset: String(offset) });
    mediaApi<{ total: number; items: Rec[] }>(`/trends/records?${query}`).then((p) => live && setPage(p)).catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [out, source, theme, q, offset]);
  useEffect(() => {
    const open = () => setAllThemes(true);
    window.addEventListener(PRINT_PREP, open);
    return () => window.removeEventListener(PRINT_PREP, open);
  }, []);

  const themes = useMemo(() => out?.themes ?? [], [out]);
  const maxRecords = Math.max(1, ...themes.map((t) => t.records));
  const totalViews = themes.reduce((n, t) => n + t.views, 0);
  const sources = Object.entries(out?.by_source ?? {}).sort((a, b) => b[1] - a[1]);
  const regions = Object.entries(out?.by_region ?? {}).sort((a, b) => b[1] - a[1]);

  const pickTheme = (t: string) => {
    setTheme(theme === t ? "" : t);
    requestAnimationFrame(() => document.getElementById("trends-records")?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };

  const exportRecords = async () => {
    const query = new URLSearchParams({ source, theme, q, limit: String(Math.max(page?.total ?? 0, 1)), offset: "0" });
    const all = await mediaApi<{ total: number; items: Rec[] }>(`/trends/records?${query}`);
    downloadCsv(`trends-records${theme ? `-${theme}` : ""}${source ? `-${source}` : ""}.csv`, [
      ["Record", "Region", "Source", "Theme", "Title", "Film", "Names", "Views", "Interest", "Searches", "Date", "Check"],
      ...all.items.map((r) => [r.record, r.region, r.source, r.theme, r.title, r.movie, r.names, r.views, r.interest, r.searches, r.date, r.check]),
    ]);
  };

  if (error) return <div className="fr"><Placeholder kind="error" title="The Trends report couldn't load" text={error} /></div>;
  if (!out) return <Loading kind="report" label="Loading the Trends report…" />;
  if (!out.exists)
    return (
      <div className="fr">
        <Placeholder icon={FileTextIcon} title="No trends yet" text={<>Run the Trends pipeline: it writes <code>{out.path}</code>, and the report appears here.</>} />
      </div>
    );

  const top = themes[0];
  const shownThemes = allThemes ? themes : themes.slice(0, THEMES_SHOWN);

  if (out.rows === 0)
    return (
      <div className="mrep-empty">
        <h2>No trend records</h2>
        <p>{out.path} contains no rows. Check the saved collection in data/out/live and the selected regions and sources, then run Trends again.</p>
      </div>
    );

  return (
    <div className="fr" ref={reportRef}>
      <header className="fr-head">
        <DownloadMenu
          items={[
            { kind: "pdf", title: "PDF report", text: "This report, ready to print or save as PDF", run: () => printReport(reportRef.current, "Trends report") },
            { title: "Themes (CSV)", text: `${themes.length} themes with records, views and sources`, run: () =>
              downloadCsv("trends-themes.csv", [["Theme", "Records", "Views", "Sources", "Latest"], ...themes.map((t) => [t.theme, t.records, t.views, t.sources.join(" / "), t.latest])]) },
            { title: "Records (CSV)", text: theme || source || q ? "The records that match the filters" : `All ${num(out.rows)} records`, run: () => void exportRecords() },
          ]}
        />
        <div className="fr-head__titles">
          <p className="fr-head__eyebrow">Trends report</p>
          <h1 className="fr-head__title">What the regions search, watch and read</h1>
          <p className="fr-head__meta">
            {out.modified && <span><Icon icon={HistoryIcon} size={14} />Written {dateText(out.modified)}</span>}
            <span><Icon icon={FileTextIcon} size={14} />{out.path}</span>
          </p>
          {top && (
            <p className="fr-verdict" data-tone="ok">
              <Icon icon={TrendingUpIcon} size={16} />
              {`${num(out.rows)} records across ${themes.length} themes. "${sentence(top.theme)}" leads with ${num(top.records)} records and ${short(top.views)} views.`}
            </p>
          )}
        </div>
      </header>

      <div className="fr-kpis fr-kpis--src">
        <ReportKpi icon={FileTextIcon} label="All records" value={num(out.rows)} note={regions.map(([r, n]) => `${r} ${num(n)}`).join(" · ") || "All regions"} active={!source} onClick={() => setSource("")} />
        {sources.map(([s, n]) => (
          <ReportKpi key={s} icon={TrendingUpIcon} label={sourceName(s)} value={num(n)} note={`${Math.round((100 * n) / Math.max(1, out.rows))}% of records`} active={source === s} onClick={() => setSource(source === s ? "" : s)}>
            <span className="fr-pbar" aria-hidden><i style={{ width: `${(100 * n) / Math.max(1, out.rows)}%` }} /></span>
          </ReportKpi>
        ))}
      </div>

      <ReportSection id="trends-themes" title="Themes" lead={`The themes the records fall into, by number of records; ${short(totalViews)} views in all. Pick one to see its records.`}>
        <div className="fr-table-wrap">
          <table className="fr-table fr-table--click">
            <thead>
              <tr><th className="fr-col-rank">#</th><th>Theme</th><th>Records</th><th className="num">Views</th><th>Sources</th><th>Latest</th></tr>
            </thead>
            <tbody>
              {shownThemes.map((t, i) => (
                <tr key={t.theme} data-selected={theme === t.theme || undefined} onClick={() => pickTheme(t.theme)} tabIndex={0} onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), pickTheme(t.theme))}>
                  <td className="fr-col-rank"><span className="fr-rank" data-top={i < 3 || undefined}>{i + 1}</span></td>
                  <td><b>{sentence(t.theme)}</b></td>
                  <td className="fr-score">
                    <span className="fr-meter" data-level={t.records / maxRecords >= 0.6 ? "high" : t.records / maxRecords >= 0.3 ? "mid" : "low"}>
                      <span className="fr-meter__n">{num(t.records)}</span>
                      <span className="fr-meter__bar"><i style={{ width: `${(100 * t.records) / maxRecords}%` }} /></span>
                    </span>
                  </td>
                  <td className="num">{short(t.views)}</td>
                  <td><span className="fr-chips">{t.sources.map((s) => <span key={s}>{sourceName(s)}</span>)}</span></td>
                  <td className="muted">{dateText(t.latest)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {themes.length > THEMES_SHOWN && (
          <Button className="fr-trends-more" variant="ghost" size="sm" icon={<Icon icon={ChevronDownIcon} className={allThemes ? "fr-flip" : undefined} />} onClick={() => setAllThemes((v) => !v)}>
            {allThemes ? "Show fewer" : `Show all ${themes.length}`}
          </Button>
        )}
      </ReportSection>

      <ReportSection id="trends-records" title="Records" lead="Each row is one video, article, search reading or trending line, with its theme.">
        <div className="fr-recbar" data-print-hide>
          <label className="fr-search">
            <Icon icon={SearchIcon} size={14} />
            <input type="search" placeholder="Search the titles" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search the titles" />
          </label>
          {source && <button type="button" className="fr-fchip" onClick={() => setSource("")}>Source: {sourceName(source)}<Icon icon={XIcon} size={12} /></button>}
          {theme && <button type="button" className="fr-fchip" onClick={() => setTheme("")}>Theme: {sentence(theme)}<Icon icon={XIcon} size={12} /></button>}
          {page && <span className="fr-recbar__n">{num(page.total)} {page.total === 1 ? "record" : "records"}</span>}
        </div>
        {!page ? <Loading kind="table" label="Loading the records…" /> : !page.items.length ? (
          <Placeholder kind="search" size="sm" title="No record matches these filters" text="Change the search or remove a filter to see more."
            action={(q || source || theme) ? <Button size="sm" variant="secondary" onClick={() => { setQ(""); setSource(""); setTheme(""); }}>Clear filters</Button> : undefined} />
        ) : (
          <>
            <div className="fr-table-wrap">
              <table className="fr-table">
                <thead><tr><th>Title</th><th>Source</th><th>Theme</th><th>Names</th><th className="num">Reach</th><th>Date</th></tr></thead>
                <tbody>
                  {page.items.map((r) => (
                    <tr key={r.record}>
                      <td><div className="fr-theme fr-rec"><b title={r.title}>{r.title}</b>{r.movie && r.movie !== r.title && <small>Film: {r.movie}</small>}</div></td>
                      <td><Badge tone="neutral">{sourceName(r.source)}</Badge></td>
                      <td>{r.theme ? <span className="fr-chips">{themeList(r.theme).map((t) => <span key={t}>{sentence(t)}</span>)}</span> : <span className="muted">–</span>}</td>
                      <td className="fr-why">{r.names}</td>
                      <td className="num">{reach(r)}</td>
                      <td className="muted" style={{ whiteSpace: "nowrap" }}>{r.date ? dateText(r.date.slice(0, 10)) : "–"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {page.total > PAGE && (
              <div className="fr-pg" data-print-hide>
                <span>{offset + 1}–{Math.min(offset + PAGE, page.total)} of {num(page.total)}</span>
                <button type="button" className="fr-pager__btn" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}><Icon icon={ChevronLeftIcon} size={14} />Previous</button>
                <button type="button" className="fr-pager__btn" disabled={offset + PAGE >= page.total} onClick={() => setOffset(offset + PAGE)}>Next<Icon icon={ChevronRightIcon} size={14} /></button>
              </div>
            )}
          </>
        )}
      </ReportSection>
      <footer className="fr-foot">{`Every figure comes from ${out.path}${out.modified ? `, written ${dateText(out.modified)}` : ""}.`}</footer>
    </div>
  );
}
