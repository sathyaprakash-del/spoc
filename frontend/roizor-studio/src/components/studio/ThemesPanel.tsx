/*
 * The top themes of the regions, in one table, and what is behind a chosen theme: its old archive movies and shows,
 * and the records (videos, articles, searches) that made it. Used by the Trends finder's report (movies and shows from
 * the archive alone) and by the Archive to FAST channel's report (they come with rights, slot and the checker's verdict).
 * A new film is only the reason a theme is trending ("in the news"); it is never listed as a title.
 */
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { SegmentedControl } from "@/components/ui/segmented-control";
import type { ThemeMatch, ThemeRecord, ThemeRow } from "@/lib/trendsApi";

const REGION: Record<string, string> = { "IN-TN": "Tamil Nadu", "IN-TG": "Telangana", "IN-AP": "Andhra Pradesh", "IN-KA": "Karnataka", "IN-KL": "Kerala", "IN-MH": "Maharashtra", "IN-DL": "Delhi", IN: "All India" };
const TONE: Record<string, "success" | "danger" | "warning" | "neutral" | "info"> = { cleared: "success", "partly cleared": "warning", unclear: "warning", not_cleared: "danger", "not queued": "neutral" };
const SLOT_TONE: Record<string, "success" | "danger" | "warning" | "neutral" | "info"> = { "in channel": "success", "ready for a slot": "info", "no slot: rights": "danger", "left out by the checker": "warning", "genre match only: not offered": "neutral" };
const list = (s: string) => s.split(";").map((x) => x.trim()).filter(Boolean);
const count = (v: string) => {
  const n = Number(v);
  return !v || !n ? "–" : n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1)}M` : n >= 10_000 ? `${Math.round(n / 1000)}K` : n.toLocaleString("en-IN");
};

export function ThemesPanel({
  themes,
  matchesOf,
  recordsOf,
  loadDetail,
  withRights,
  avoided,
}: {
  themes: ThemeRow[];
  /** What the avoid list removed in the last run: how many records each entry took out or changed */
  avoided?: { records: Record<string, number>; themes: Record<string, number> };
  /** Matches already in hand (the Archive run's records), by theme rank */
  matchesOf?: (rank: string) => ThemeMatch[];
  recordsOf?: (t: ThemeRow) => ThemeRecord[];
  /** Else fetched when a theme is opened */
  loadDetail?: (rank: string) => Promise<{ matches: ThemeMatch[]; records: ThemeRecord[] }>;
  withRights: boolean;
}) {
  const regions = [...new Set(themes.map((t) => t.region))];
  const [region, setRegion] = useState(regions[0] ?? "");
  const shown = themes.filter((t) => t.region === region);
  const [open, setOpen] = useState(shown[0]?.rank ?? "");
  const [kind, setKind] = useState<"movie" | "show">("movie");
  const [detail, setDetail] = useState<{ matches: ThemeMatch[]; records: ThemeRecord[] } | null>(null);
  const [error, setError] = useState("");
  const theme = themes.find((t) => t.rank === open);
  useEffect(() => {
    if (!shown.some((t) => t.rank === open)) setOpen(shown[0]?.rank ?? "");
  }, [region]);
  useEffect(() => {
    setDetail(null);
    setError("");
    if (!matchesOf && loadDetail && open) loadDetail(open).then(setDetail).catch((e: Error) => setError(e.message));
  }, [open]);
  if (!themes.length) return <p className="muted small">No themes yet: run the Trends finder.</p>;
  const matches = (matchesOf ? matchesOf(open) : detail?.matches) ?? [];
  const records = (theme && recordsOf ? recordsOf(theme) : detail?.records) ?? [];
  const movies = matches.filter((m) => m.kind === "movie");
  const shows = matches.filter((m) => m.kind === "show");
  const rows = kind === "movie" ? movies : shows;
  const dummies = shown.filter((t) => t.origin === "dummy").length;
  return (
    <div className="thm">
      <div className="thm__bar">
        {regions.length > 1 ? (
          <SegmentedControl<string> aria-label="Region" size="sm" value={region} onChange={setRegion} options={regions.map((r) => ({ value: r, label: REGION[r] ?? r }))} />
        ) : (
          <span className="small"><strong>{REGION[region] ?? region}</strong></span>
        )}
        <span className="muted small">{`${shown.length - dummies} real theme${shown.length - dummies === 1 ? "" : "s"}${dummies ? `, ${dummies} dummy` : ""}. Choose a row to see its movies, shows and evidence.`}</span>
      </div>
      {avoided && (Object.keys(avoided.records).length > 0 || Object.keys(avoided.themes).length > 0) && (
        <p className="muted small">
          {`Avoided (config/theme_avoid.json): ${[...Object.entries(avoided.records).map(([w, n]) => `${w} removed ${n} record${n === 1 ? "" : "s"}`), ...Object.entries(avoided.themes).map(([w, n]) => `${w} dropped from ${n} theme keyword${n === 1 ? "" : "s"}`)].join("; ")}.`}
        </p>
      )}
      <div className="thm__scroll">
        <table className="mrep__table mrep__table--compact thm__table">
          <thead>
            <tr><th className="num">#</th><th>Theme</th><th>What it is</th><th className="num">Views</th><th className="num">Search</th><th className="num">Trending</th><th className="num">Articles</th><th className="num">Score</th><th>Names</th><th>In the news</th></tr>
          </thead>
          <tbody>
            {shown.map((t) => (
              <tr key={t.rank} className={t.rank === open ? "thm__on" : undefined} onClick={() => setOpen(t.rank)} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && setOpen(t.rank)} aria-selected={t.rank === open}>
                <td className="num">{t.region_rank}</td>
                <td className="thm__name"><strong>{t.theme}</strong>{t.origin === "dummy" && <> <Badge tone="warning">Dummy</Badge></>}</td>
                <td className="thm__what">{t.description || "–"}</td>
                <td className="num">{count(t.views)}</td>
                <td className="num">{Number(t.search) ? t.search : "–"}</td>
                <td className="num">{count(t.trending)}</td>
                <td className="num">{count(t.articles)}</td>
                <td className="num"><strong>{t.score}</strong></td>
                <td>{list(t.names).join(", ") || "–"}</td>
                <td>{list(t.in_the_news).join(", ") || "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {theme && (
        <div className="thm__detail">
          <header className="thm__head">
            <h3 className="mrep__h2">{`${theme.theme}: old movies and shows`}</h3>
            <p className="mrep__lead">
              {theme.origin === "dummy" ? "An invented theme for the demo: it is not matched to archive titles." : `Looks for ${theme.archive_genres.replaceAll(";", ",")} titles and the words ${list(theme.story_words).slice(0, 8).join(", ")}.`}
            </p>
          </header>
          {theme.origin !== "dummy" && (
            <>
              <SegmentedControl<"movie" | "show"> aria-label="Movies or shows" size="sm" value={kind} onChange={setKind} options={[{ value: "movie", label: `Movies (${movies.length})` }, { value: "show", label: `Shows (${shows.length})` }]} />
              {error && <p className="small">{error}</p>}
              {!error && !rows.length && <p className="muted small">{matchesOf || detail ? "No old title fits this theme yet." : "Reading the archive…"}</p>}
              {!!rows.length && (
                <div className="mhist__scroll">
                  <table className="mrep__table mrep__table--compact">
                    <thead>
                      <tr><th>Title</th><th className="num">Year</th><th>Genre</th><th>Why it matched</th>{withRights && <th>Rights</th>}{withRights && <th>Slot</th>}{withRights && <th>Checker</th>}</tr>
                    </thead>
                    <tbody>
                      {rows.map((m) => (
                        <tr key={m.key}>
                          <td>{m.kind === "show" ? `${m.title} (${m.episodes} episodes)` : m.title}</td>
                          <td className="num">{m.year}</td>
                          <td>{m.genre}</td>
                          <td>{m.why}</td>
                          {withRights && <td><Badge tone={TONE[m.rights ?? ""] ?? "neutral"}>{m.rights ?? ""}</Badge></td>}
                          {withRights && <td><Badge tone={SLOT_TONE[m.slot ?? ""] ?? "neutral"}>{m.slot === "in channel" ? `in ${m.channel_id}` : (m.slot ?? "")}</Badge></td>}
                          {withRights && <td title={m.agent_note}>{m.agent_check ?? ""}</td>}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {!withRights && <p className="muted small">Rights and slots are decided by the Archive to FAST channel pipeline; open its report to see them for these titles.</p>}
            </>
          )}
          {!!records.length && (
            <>
              <h4 className="mrep__h2 thm__sub">Evidence behind this theme</h4>
              <div className="mhist__scroll">
                <table className="mrep__table mrep__table--compact">
                  <thead><tr><th>Source</th><th>Item</th><th className="num">Views</th><th className="num">Search</th><th>Date</th></tr></thead>
                  <tbody>
                    {records.map((r) => (
                      <tr key={r.record}>
                        <td className="thm__name">{r.source}</td>
                        <td>{r.title}{r.movie ? ` · ${r.movie}` : ""}</td>
                        <td className="num">{count(r.views)}</td>
                        <td className="num">{Number(r.interest) ? r.interest : count(r.searches)}</td>
                        <td>{r.date}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
