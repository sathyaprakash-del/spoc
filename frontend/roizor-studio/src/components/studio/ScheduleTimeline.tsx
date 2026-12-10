/*
 * The seven-day schedule chart for the launch report, built to the pattern of enterprise report visuals:
 * a KPI strip, a toolbar (interactive legend, colour-by, export), the chart itself, a drill-through detail panel and
 * a source footnote.
 *
 * Chart: one row per day on a 00:00–24:00 axis (top and bottom), hourly hairlines with a label every three hours and
 * the 19:00–23:00 prime-time band shaded. Each programme is a segment that carries its title (and genre when it
 * fits); neighbouring programmes are separated by a 2px gap, so identity never rests on colour alone.
 *
 * Colour: the validated categorical palette in media.css (--tl-c1…c4, checked for lightness band, chroma and
 * colour-blind separation in light and dark); a fifth or later category folds into "Other". Text on a segment uses
 * the ink chosen for its fill, never the fill colour.
 *
 * Interaction: hover or focus a programme for its details; choose one to trace every airing of that title through
 * the week (the rest dims) and open its detail panel; hover or choose a legend entry to bring one category forward.
 * Escape clears the selection.
 */
import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Icon } from "./Icon";
import { DownloadIcon, SearchIcon, XIcon } from "@/lib/icons";

export type TimelineBlock = {
  title_id: string;
  start_ts: string;
  end_ts: string;
  from_h: number;
  to_h: number;
  kind?: string;
  genre?: string;
  year?: string;
  series_id?: string;
  episode_no?: string;
};

type ColorBy = "genre" | "kind" | "airing";
type Day = { day: string; label: string; sub?: string; blocks: TimelineBlock[] };

const PRIME = { from: 19, to: 23 };
const SLOTS = ["c1", "c2", "c3", "c4"];
const cap = (t?: string) => (t ? t.charAt(0).toUpperCase() + t.slice(1) : "Unknown");
const hm = (mins: number) => `${Math.floor(mins / 60)}h ${String(Math.round(mins % 60)).padStart(2, "0")}m`;
const minutes = (a: string, b: string) => Math.round((new Date(b).getTime() - new Date(a).getTime()) / 60000);
const dayName = (iso: string) =>
  new Date(`${iso.slice(0, 10)}T00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }).replace(",", "");

export function ScheduleTimeline({
  days,
  label,
  activeDay,
  onDay,
  onShowTitle,
  source,
  fileName,
}: {
  days: Day[];
  label: string;
  activeDay?: string;
  /** Choosing a day's label, e.g. to list it in the table */
  onDay?: (day: string) => void;
  /** "Show in table" from the detail panel */
  onShowTitle?: (titleId: string) => void;
  /** Footnote: where the figures come from */
  source: string;
  fileName: string;
}) {
  const [colorBy, setColorBy] = useState<ColorBy>("genre");
  const [selected, setSelected] = useState<string | null>(null);
  const [focus, setFocus] = useState<string | null>(null);
  const [peek, setPeek] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);

  // Each programme once (a slot past midnight is drawn as two pieces), in air order
  const programmes = useMemo(() => {
    const seen = new Map<string, TimelineBlock>();
    for (const d of days) for (const b of d.blocks) if (!seen.has(b.start_ts)) seen.set(b.start_ts, b);
    return [...seen.values()].sort((a, b) => a.start_ts.localeCompare(b.start_ts));
  }, [days]);
  const airings = useMemo(() => {
    const m = new Map<string, TimelineBlock[]>();
    for (const p of programmes) m.set(p.title_id, [...(m.get(p.title_id) ?? []), p]);
    return m;
  }, [programmes]);

  const catOf = (b: TimelineBlock) =>
    colorBy === "genre" ? b.genre || "unknown" : colorBy === "kind" ? b.kind || "unknown" : airings.get(b.title_id)?.[0]?.start_ts === b.start_ts ? "first" : "repeat";
  const catName = (c: string) => (colorBy === "airing" ? (c === "first" ? "First airing" : "Repeat") : c === "other" ? "Other" : cap(c));

  // Categories ordered by scheduled hours, so the dominant one takes the first colour; past four, "Other"
  const cats = useMemo(() => {
    const hours = new Map<string, number>();
    for (const d of days) for (const b of d.blocks) hours.set(catOf(b), (hours.get(catOf(b)) ?? 0) + (b.to_h - b.from_h));
    const order = colorBy === "airing" ? ["first", "repeat"].filter((c) => hours.has(c)) : [...hours.keys()].sort((a, b) => hours.get(b)! - hours.get(a)!);
    const count = new Map<string, number>();
    for (const p of programmes) count.set(catOf(p), (count.get(catOf(p)) ?? 0) + 1);
    return order.map((key, i) => ({ key, slot: i < SLOTS.length ? SLOTS[i] : "other", hours: hours.get(key) ?? 0, count: count.get(key) ?? 0 }));
  }, [days, programmes, colorBy, airings]);
  const slotOf = (c: string) => (colorBy === "airing" ? (c === "first" ? "c1" : "other") : cats.find((x) => x.key === c)?.slot ?? "other");

  // KPI strip
  const totalH = days.reduce((a, d) => a + d.blocks.reduce((x, b) => x + (b.to_h - b.from_h), 0), 0);
  const primeH = days.reduce(
    (a, d) => a + d.blocks.reduce((x, b) => x + Math.max(0, Math.min(b.to_h, PRIME.to) - Math.max(b.from_h, PRIME.from)), 0),
    0,
  );
  const avgMin = programmes.length ? programmes.reduce((a, p) => a + minutes(p.start_ts, p.end_ts), 0) / programmes.length : 0;
  const longest = programmes.reduce<TimelineBlock | null>((a, p) => (!a || minutes(p.start_ts, p.end_ts) > minutes(a.start_ts, a.end_ts) ? p : a), null);
  const kpis = [
    { label: "Programmes", value: programmes.length.toLocaleString("en-US"), note: `${airings.size} unique titles` },
    { label: "Scheduled", value: `${Math.round(totalH)}h`, note: `${Math.round((totalH / Math.max(1, days.length * 24)) * 100)}% of ${days.length * 24}h` },
    { label: "Repeat airings", value: String(programmes.length - airings.size), note: `${programmes.length ? Math.round(((programmes.length - airings.size) / programmes.length) * 100) : 0}% of programmes` },
    { label: "Average length", value: hm(avgMin), note: longest ? `Longest ${hm(minutes(longest.start_ts, longest.end_ts))} · ${longest.title_id}` : "—" },
    { label: "Prime time", value: `${Math.round(primeH)}h`, note: `${String(PRIME.from).padStart(2, "0")}:00–${PRIME.to}:00 across the week` },
  ];

  const lit = focus ?? peek;
  const dim = (b: TimelineBlock) => (selected ? b.title_id !== selected : lit ? catOf(b) !== lit : false);
  const sel = selected ? airings.get(selected) ?? [] : [];
  const selInfo = sel[0];

  const exportCsv = () => {
    const head = "day,start,end,title_id,type,genre,year,series_id,episode_no,length_min,airing";
    const rows = programmes.map((p) =>
      [p.start_ts.slice(0, 10), p.start_ts.slice(11, 16), p.end_ts.slice(11, 16), p.title_id, p.kind ?? "", p.genre ?? "", p.year ?? "", p.series_id ?? "", p.episode_no ?? "", minutes(p.start_ts, p.end_ts), airings.get(p.title_id)?.[0]?.start_ts === p.start_ts ? "first" : "repeat"].join(","),
    );
    const url = URL.createObjectURL(new Blob([[head, ...rows].join("\n")], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = fileName;
    a.click();
    URL.revokeObjectURL(url);
  };

  const hours = Array.from({ length: 25 }, (_, h) => h);
  const axis = (
    <div className="rtl__axis" aria-hidden>
      <i className="rtl__axis-prime" style={{ left: `${(PRIME.from / 24) * 100}%`, width: `${((PRIME.to - PRIME.from) / 24) * 100}%` }} />
      {hours
        .filter((h) => h % 3 === 0)
        .map((h) => (
          <span key={h} style={{ left: `${(h / 24) * 100}%` }}>
            {`${String(h).padStart(2, "0")}:00`}
          </span>
        ))}
    </div>
  );

  return (
    <div className="rtl" onKeyDown={(e) => e.key === "Escape" && (setSelected(null), setFocus(null))}>
      {/* KPI strip */}
      <dl className="rtl__kpis">
        {kpis.map((k) => (
          <div key={k.label} className="rtl__kpi">
            <dt>{k.label}</dt>
            <dd>{k.value}</dd>
            <dd className="rtl__kpi-note">{k.note}</dd>
          </div>
        ))}
      </dl>

      {/* Toolbar: what the colour means, right beside its key; export on the right */}
      <div className="rtl__bar">
        <div className="rtl__tools">
          <span className="rtl__tools-label">Colour shows</span>
          <SegmentedControl
            aria-label="Colour shows"
            size="sm"
            value={colorBy}
            onChange={(v) => {
              setColorBy(v);
              setFocus(null);
              setPeek(null);
            }}
            options={[
              { value: "genre", label: "Genre" },
              { value: "kind", label: "Film or episode" },
              { value: "airing", label: "First or repeat" },
            ]}
          />
        </div>
        <Button variant="secondary" size="sm" icon={<Icon icon={DownloadIcon} size={14} />} onClick={exportCsv}>
          Export CSV
        </Button>
        <ul className="rtl__legend rtl__key" aria-label="Colour key">
          {cats.map((c) => (
            <li key={c.key}>
              <button
                type="button"
                aria-pressed={focus === c.key}
                data-dim={(lit && lit !== c.key) || undefined}
                title={`Highlight ${catName(c.key).toLowerCase()} programmes`}
                onClick={() => {
                  setSelected(null);
                  setFocus((f) => (f === c.key ? null : c.key));
                }}
                onMouseEnter={() => setPeek(c.key)}
                onMouseLeave={() => setPeek(null)}
                onFocus={() => setPeek(c.key)}
                onBlur={() => setPeek(null)}
              >
                <span className="rtl__swatch" data-c={slotOf(c.key)} aria-hidden />
                <span>{catName(c.key)}</span>
                <span className="rtl__legend-n">{`${c.count} programme${c.count === 1 ? "" : "s"} · ${Math.round(c.hours)}h`}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>

      {/* The chart */}
      <div className="rtl__chart" role="list" aria-label={label}>
        {axis}
        <div className="rtl__rows">
          {days.map((d) => {
            const total = d.blocks.reduce((a, b) => a + (b.to_h - b.from_h), 0);
            return (
              <div key={d.day} className="rtl__row" role="listitem" data-active={activeDay === d.day || undefined}>
                <button type="button" className="rtl__day" onClick={onDay ? () => onDay(d.day) : undefined} disabled={!onDay} title={onDay ? `List ${d.label} ${d.sub ?? ""} in the table` : undefined}>
                  <span>{d.label}</span>
                  {d.sub && <small>{d.sub}</small>}
                </button>
                <div className="rtl__track">
                  <i className="rtl__prime" style={{ left: `${(PRIME.from / 24) * 100}%`, width: `${((PRIME.to - PRIME.from) / 24) * 100}%` }} aria-hidden />
                  {hours.map((h) => (
                    <i key={h} className="rtl__tick" data-major={h % 3 === 0 || undefined} style={{ left: `${(h / 24) * 100}%` }} aria-hidden />
                  ))}
                  {d.blocks.map((b, i) => {
                    const id = `${d.day}-${i}`;
                    const len = b.to_h - b.from_h;
                    const mins = minutes(b.start_ts, b.end_ts);
                    const list = airings.get(b.title_id) ?? [];
                    const nth = list.findIndex((x) => x.start_ts === b.start_ts) + 1;
                    const what = [cap(b.kind), cap(b.genre), b.year].filter(Boolean).join(" · ");
                    const time = `${b.start_ts.slice(11, 16)} – ${b.end_ts.slice(11, 16)}${b.end_ts.slice(0, 10) !== b.start_ts.slice(0, 10) ? " (+1 day)" : ""}`;
                    return (
                      <button
                        key={id}
                        type="button"
                        className="rtl__block"
                        data-c={slotOf(catOf(b))}
                        data-dim={dim(b) || undefined}
                        data-picked={selected === b.title_id || undefined}
                        data-narrow={len < 1.1 || undefined}
                        data-short={len < 1.7 || undefined}
                        style={{ left: `calc(${(b.from_h / 24) * 100}% + 1px)`, width: `calc(${(len / 24) * 100}% - 2px)` }}
                        aria-label={`${b.title_id}, ${what}, ${time}, airing ${nth} of ${list.length}`}
                        aria-pressed={selected === b.title_id}
                        onClick={() => {
                          setFocus(null);
                          setSelected((s) => (s === b.title_id ? null : b.title_id));
                        }}
                        onMouseEnter={() => setHover(id)}
                        onMouseLeave={() => setHover((h) => (h === id ? null : h))}
                        onFocus={() => setHover(id)}
                        onBlur={() => setHover((h) => (h === id ? null : h))}
                      >
                        <b>{b.title_id}</b>
                        <em>{colorBy === "genre" ? cap(b.genre) : colorBy === "kind" ? cap(b.kind) : nth === 1 ? "First airing" : `Repeat ${nth - 1}`}</em>
                        {hover === id && (
                          <span className="rtl__tip" role="tooltip" data-right={b.from_h > 15 || undefined}>
                            <strong>{b.title_id}</strong>
                            <span className="rtl__tip-sub">{what}</span>
                            {b.series_id && <span className="rtl__tip-row"><span>Series</span><b>{`${b.series_id}${b.episode_no ? ` · ep ${b.episode_no}` : ""}`}</b></span>}
                            <span className="rtl__tip-row"><span>Airs</span><b>{time}</b></span>
                            <span className="rtl__tip-row"><span>Length</span><b>{hm(mins)}</b></span>
                            <span className="rtl__tip-row"><span>Airing</span><b>{`${nth} of ${list.length} this week`}</b></span>
                            <span className="rtl__tip-hint">Choose to trace every airing</span>
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
                <span className="rtl__total" data-short={total < 23.9 || undefined} title={total < 23.9 ? "Gaps in the day" : "Day fully scheduled"}>
                  {`${Math.round(total * 10) / 10}h`}
                </span>
              </div>
            );
          })}
        </div>
        {axis}
        <div className="rtl__prime-key" aria-hidden>
          <span className="rtl__prime-swatch" /> Prime time {`${PRIME.from}:00–${PRIME.to}:00`}
        </div>
      </div>

      {/* Drill-through: every airing of the chosen title */}
      {selInfo && (
        <section className="rtl__detail" aria-label={`${selInfo.title_id} details`}>
          <div className="rtl__detail-head">
            <div>
              <span className="rtl__detail-id">{selInfo.title_id}</span>
              <span className="rtl__detail-meta">
                {[cap(selInfo.kind), cap(selInfo.genre), selInfo.year, selInfo.series_id && `${selInfo.series_id}${selInfo.episode_no ? ` · episode ${selInfo.episode_no}` : ""}`].filter(Boolean).join(" · ")}
              </span>
            </div>
            <div className="rtl__detail-stats">
              <span><b>{sel.length}</b> airings</span>
              <span><b>{hm(sel.reduce((a, p) => a + minutes(p.start_ts, p.end_ts), 0))}</b> on air</span>
              <span><b>{sel.filter((p) => +p.start_ts.slice(11, 13) >= PRIME.from && +p.start_ts.slice(11, 13) < PRIME.to).length}</b> in prime time</span>
            </div>
            <div className="rtl__detail-actions">
              {onShowTitle && (
                <Button variant="primary" size="sm" icon={<Icon icon={SearchIcon} size={14} />} onClick={() => onShowTitle(selInfo.title_id)}>
                  Show in table
                </Button>
              )}
              <Button variant="ghost" size="sm" icon={<Icon icon={XIcon} size={14} />} onClick={() => setSelected(null)} aria-label="Close details">
                Close
              </Button>
            </div>
          </div>
          <ol className="rtl__airings">
            {sel.map((p, i) => (
              <li key={p.start_ts}>
                <span className="rtl__airing-n">{i + 1}</span>
                <span>{dayName(p.start_ts)}</span>
                <span className="mono">{`${p.start_ts.slice(11, 16)}–${p.end_ts.slice(11, 16)}`}</span>
              </li>
            ))}
          </ol>
        </section>
      )}

      <footer className="rtl__foot">
        <span>{source}</span>
        <span>Click a programme to trace its repeats · click a day to list it in the table</span>
      </footer>
    </div>
  );
}
