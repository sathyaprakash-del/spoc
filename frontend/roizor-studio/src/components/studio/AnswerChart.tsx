/**
 * A chart drafted with an assistant's answer. The answer picks the form, so there's no switch:
 * - "area" (or "bars" with no categories): a KPI over time, the Report page's TrendChart
 * - "bars" with categories: columns on a value axis (ticks, gridlines, a baseline, the average as a dashed line),
 *   one colour per category, each name under its column, a tooltip card on hover or focus
 * - "donut": parts of one whole: a circle with the total counting up in its middle, and a key with share bars
 * Every chart card leads with its headline figure and an insight chip, ends with one line saying what stands out,
 * and downloads its figures as CSV. Colours come from --chart-1…8 in tokens.css; every value is also written out
 * (labels, the key, aria labels), so colour is never the only cue.
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { IconButton } from "@/components/ui/icon-button";
import type { ReplyChart } from "@/lib/assistant";
import { DownloadIcon, SparklesIcon } from "@/lib/icons";
import { formatLike } from "@/lib/report";
import { TrendChart } from "./Dashboard";
import { Icon } from "./Icon";
import { downloadCsv } from "./reportKit";

const COLOURS = 8;
const colour = (i: number) => `var(--chart-${(i % COLOURS) + 1})`;
const reduced = () => typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** A tick step of 1, 2, 2.5 or 5 × 10ⁿ that splits the range into about `count` parts */
function niceStep(range: number, count = 4) {
  const raw = range / count || 1;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const f = raw / mag;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * mag;
}

/** Short figures for axes and headlines: $200K, 25%, 1.5M, 40 */
function compactFormat(unit: ReplyChart["unit"]) {
  const compact = (v: number) => {
    const a = Math.abs(v);
    const s = a >= 1e6 ? `${+(a / 1e6).toFixed(2)}M` : a >= 1e3 ? `${+(a / 1e3).toFixed(1)}K` : `${+a.toFixed(1)}`;
    return v < 0 ? `−${s}` : s;
  };
  switch (unit) {
    case "usd": return (v: number) => `$${compact(v)}`;
    case "gbp": return (v: number) => `£${compact(v)}`;
    case "pct": return (v: number) => `${+v.toFixed(1)}%`;
    case "pts": return (v: number) => `${v > 0 ? "+" : ""}${+v.toFixed(1)} pts`;
    case "ratio": return (v: number) => `${+v.toFixed(2)}×`;
    default: return compact;
  }
}

/** Labels that all start with the same word ("Kollywood Classics", "Kollywood Action Zone") drop it where room is
 *  short; tooltips, the CSV and aria labels keep the whole name */
function shortLabels(labels: string[]) {
  const first = labels[0]?.split(" ")[0];
  const shared = labels.length > 1 && first && labels.every((l) => l.startsWith(`${first} `));
  return shared ? labels.map((l) => l.slice(first.length + 1)) : labels;
}

/** Counts up to a figure over ~700ms when it first shows */
function useCountUp(target: number) {
  const [v, setV] = useState(() => (reduced() ? target : 0));
  useEffect(() => {
    if (reduced()) { setV(target); return; }
    const start = performance.now();
    let frame = requestAnimationFrame(function step(t) {
      const k = Math.min(1, Math.max(0, (t - start) / 700));
      setV(target * (1 - (1 - k) ** 3));
      if (k < 1) frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [target]);
  return v;
}

const pctOf = (part: number, whole: number) => (whole ? (part / whole) * 100 : 0);
const pctText = (p: number) => `${p < 10 ? p.toFixed(1) : Math.round(p)}%`;
const signed = (p: number) => `${p >= 0 ? "+" : "−"}${Math.abs(p) < 10 ? Math.abs(p).toFixed(1) : Math.round(Math.abs(p))}%`;

export function AnswerChart({ chart }: { chart: ReplyChart }) {
  const fmt = formatLike(chart.sample);
  const read = (i: number) => chart.display?.[i] ?? fmt(chart.series[i]);
  const categories = chart.kind === "donut" || (chart.kind === "bars" && !chart.compare && !!chart.display);
  const csv = () => downloadCsv(`${chart.title.replace(/[^\w]+/g, "-").replace(/^-|-$/g, "").toLowerCase() || "chart"}.csv`,
    [[chart.labels.length && categories ? "Name" : "Period", chart.name, ...(chart.compare ? [chart.compareLabel ?? "Compare"] : [])],
      ...chart.labels.map((l, i) => [l, chart.series[i], ...(chart.compare ? [chart.compare[i]] : [])])]);

  return (
    <figure className="answer-card">
      <figcaption className="answer-card__head">
        <span className="answer-card__titles">
          <span className="answer-card__title">{chart.title}</span>
          {chart.description && <span className="answer-card__sub">{chart.description}</span>}
        </span>
        <IconButton variant="ghost" size="sm" icon={DownloadIcon} label="Download the figures (CSV)" onClick={csv} />
      </figcaption>
      {!categories ? (
        <TrendChart name={chart.name} series={chart.series} labels={chart.labels} compare={chart.compare} compareLabel={chart.compareLabel}
          fmt={fmt} type={chart.kind === "bars" ? "bars" : "area"} ariaLabel={chart.title} />
      ) : chart.kind === "donut" ? (
        <Donut chart={chart} read={read} />
      ) : (
        <Columns chart={chart} read={read} />
      )}
    </figure>
  );
}

/** The card's lead: the figure that matters, what it is, and a chip that puts it in context */
function Headline({ value, label, chip, tone = "neutral" }: { value: ReactNode; label: string; chip?: string; tone?: "up" | "neutral" }) {
  return (
    <div className="answer-card__headline">
      <span className="answer-card__figure">{value}</span>
      <span className="answer-card__figure-label">{label}</span>
      {chip && <span className="answer-card__chip" data-tone={tone}>{chip}</span>}
    </div>
  );
}

function Insight({ children }: { children: ReactNode }) {
  return (
    <p className="answer-card__insight">
      <Icon icon={SparklesIcon} size={13} />
      <span>{children}</span>
    </p>
  );
}

function Columns({ chart, read }: { chart: ReplyChart; read: (i: number) => string }) {
  const [active, setActive] = useState<number | null>(null);
  const values = chart.series;
  const short = compactFormat(chart.unit);
  const dataMax = Math.max(...values, 0);
  const dataMin = Math.min(...values, 0);
  const capped = chart.unit === "pct" && dataMax <= 100 && dataMin >= 0;
  const step = niceStep(capped ? Math.max(dataMax, 20) : dataMax - dataMin || 1);
  const top = capped ? Math.min(100, Math.ceil(dataMax / step) * step || step) : Math.ceil(dataMax / step) * step || step;
  const bottom = Math.floor(dataMin / step) * step;
  const range = top - bottom || 1;
  const ticks: number[] = [];
  for (let t = bottom; t <= top + step / 1000; t += step) ticks.push(+t.toFixed(6));
  const at = (v: number) => ((v - bottom) / range) * 100;
  const zero = at(0);
  const names = shortLabels(chart.labels);
  const avg = values.reduce((a, b) => a + b, 0) / (values.length || 1);
  const lead = values.indexOf(dataMax);
  const low = values.indexOf(Math.min(...values));
  const labelsAbove = values.length <= 5;

  // Names that don't fit under their columns (a word wider than a column, or more than two lines) tilt instead,
  // so no word is ever split
  const plot = useRef<HTMLDivElement>(null);
  const [slot, setSlot] = useState(0);
  useEffect(() => {
    const el = plot.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setSlot(e.contentRect.width / values.length));
    ro.observe(el);
    return () => ro.disconnect();
  }, [values.length]);
  const CHAR = 6.2; // px per character at 11px
  const room = slot - 6;
  const tilt = slot > 0 && names.some((l) => Math.max(...l.split(" ").map((w) => w.length)) * CHAR > room || l.length * CHAR > room * 2);
  const vsAvg = (i: number) => pctOf(values[i] - avg, Math.abs(avg));
  const spread = pctOf(dataMax - values[low], Math.abs(values[low]) || 1);

  return (
    <>
      <Headline value={read(lead)} label={`${chart.labels[lead]} leads`} chip={values.length > 1 && avg ? `${signed(vsAvg(lead))} vs average` : undefined} tone="up" />
      <div className="col-chart" data-tilt={tilt || undefined} data-active={active != null || undefined} style={{ ["--cols" as string]: values.length }}>
        <div className="col-chart__body">
          <div className="col-chart__y" aria-hidden="true">
            {ticks.map((t) => <span key={t} style={{ bottom: `${at(t)}%` }}>{short(t)}</span>)}
          </div>
          <div className="col-chart__plot" ref={plot} role="list" aria-label={`${chart.title}, ${chart.name}`} onMouseLeave={() => setActive(null)}>
            {ticks.map((t) => <span key={t} className="col-chart__grid" data-zero={t === 0 || undefined} style={{ bottom: `${at(t)}%` }} aria-hidden="true" />)}
            {values.length > 2 && (
              <span className="col-chart__avg" style={{ bottom: `${at(avg)}%` }} aria-hidden="true" />
            )}
            {values.map((v, i) => {
              const h = (Math.abs(v) / range) * 100;
              const b = v >= 0 ? zero : zero - h;
              const edge = i === 0 ? "start" : i === values.length - 1 ? "end" : undefined;
              return (
                <div key={i} className="col-chart__slot" role="listitem" tabIndex={0} data-on={active === i || undefined} data-dim={active != null && active !== i || undefined}
                  aria-label={`${chart.labels[i]}: ${read(i)}, ${signed(vsAvg(i))} against the average`} onMouseEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(null)}>
                  <span className="col-chart__bar" style={{ bottom: `${b}%`, height: `${Math.max(h, 0.8)}%`, ["--c" as string]: colour(i), ["--i" as string]: i }} />
                  {labelsAbove && active !== i && (
                    <span className="col-chart__value" style={{ bottom: `calc(${v >= 0 ? b + h : b}% + 5px)` }} aria-hidden="true">{read(i)}</span>
                  )}
                  {active === i && (
                    <span className="col-chart__tip" data-edge={edge} style={{ bottom: `calc(${v >= 0 ? b + h : b}% + 8px)` }} aria-hidden="true">
                      <span className="col-chart__tip-name"><span className="col-chart__swatch" style={{ background: colour(i) }} />{chart.labels[i]}</span>
                      <span className="col-chart__tip-value">{read(i)}</span>
                      {values.length > 1 && avg !== 0 && <span className="col-chart__tip-meta" data-tone={vsAvg(i) >= 0 ? "up" : "down"}>{`${signed(vsAvg(i))} vs average`}</span>}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
        <div className="col-chart__x" aria-hidden="true">
          {names.map((l, i) => <span key={i} title={chart.labels[i]} data-on={active === i || undefined}><span>{l}</span></span>)}
        </div>
        {values.length > 2 && (
          <p className="col-chart__key"><span className="col-chart__key-line" aria-hidden="true" />{`Average ${short(avg)}`}</p>
        )}
      </div>
      {values.length > 1 && (
        <Insight>
          {spread < 5
            ? <>All {values.length} are close: within {pctText(spread)} of each other.</>
            : <><b>{chart.labels[lead]}</b> is {pctText(spread)} ahead of <b>{chart.labels[low]}</b>{chart.unit === "score" ? " on trend score" : ""}.</>}
        </Insight>
      )}
    </>
  );
}

function Donut({ chart, read }: { chart: ReplyChart; read: (i: number) => string }) {
  const [active, setActive] = useState<number | null>(null);
  const total = chart.series.reduce((a, b) => a + Math.max(0, b), 0);
  const share = (v: number) => pctOf(Math.max(0, v), total);
  const R = 54;
  const C = 2 * Math.PI * R;
  const gap = chart.series.filter((v) => v > 0).length > 1 ? 2.5 : 0;
  let start = 0;
  const arcs = chart.series.map((v, i) => {
    const len = total ? (Math.max(0, v) / total) * C : 0;
    const arc = { i, len, offset: -start };
    start += len;
    return arc;
  });
  const short = compactFormat(chart.unit);
  const counted = useCountUp(total);
  const totalText = chart.unit === "count" ? String(Math.round(counted)) : short(counted);
  const names = shortLabels(chart.labels);
  const lead = chart.series.indexOf(Math.max(...chart.series));
  const even = Math.max(...chart.series) - Math.min(...chart.series) <= total * 0.02;
  const unitWord = chart.name.toLowerCase().includes("channel") ? "channels" : "in total";
  const on = (i: number) => ({ onMouseEnter: () => setActive(i), onMouseLeave: () => setActive(null), onFocus: () => setActive(i), onBlur: () => setActive(null) });

  return (
    <>
      <div className="donut-chart" data-active={active != null || undefined}>
        <svg className="donut-chart__svg" viewBox="6 6 138 138" role="img"
          aria-label={`${chart.title}: ${chart.labels.map((l, i) => `${l} ${read(i)}, ${pctText(share(chart.series[i]))}`).join("; ")}`}>
          <circle cx="75" cy="75" r={R} className="donut-chart__ring" />
          <g transform="rotate(-90 75 75)">
            {arcs.map((a) => a.len > 0 && (
              <circle key={a.i} cx="75" cy="75" r={R} fill="none" stroke={colour(a.i)} className="donut-chart__arc"
                strokeDasharray={`${Math.max(0.5, a.len - gap)} ${C}`} strokeDashoffset={a.offset}
                data-on={active === a.i || undefined} data-dim={active != null && active !== a.i || undefined} {...on(a.i)} />
            ))}
          </g>
          <text x="75" y="73" textAnchor="middle" className="donut-chart__total">{active != null ? pctText(share(chart.series[active])) : totalText}</text>
          <text x="75" y="90" textAnchor="middle" className="donut-chart__caption">{active != null ? names[active].slice(0, 18) : unitWord}</text>
        </svg>
        <ul className="donut-chart__key" aria-label="Key">
          {chart.series.map((v, i) => (
            <li key={i} tabIndex={0} data-on={active === i || undefined} {...on(i)} style={{ ["--c" as string]: colour(i), ["--share" as string]: `${share(v)}%`, ["--i" as string]: i }}>
              <span className="donut-chart__swatch" aria-hidden="true" />
              <span className="donut-chart__name" title={chart.labels[i]}>{names[i]}</span>
              <span className="donut-chart__value">{read(i)}</span>
              <span className="donut-chart__pct">{pctText(share(v))}</span>
              <span className="donut-chart__share" aria-hidden="true"><span /></span>
            </li>
          ))}
        </ul>
      </div>
      <Insight>
        {even
          ? <>An even split: each of the {chart.series.length} has {pctText(100 / chart.series.length)}.</>
          : <><b>{chart.labels[lead]}</b> has the largest share at {pctText(share(chart.series[lead]))}, {read(lead)} of {short(total)}.</>}
      </Insight>
    </>
  );
}
