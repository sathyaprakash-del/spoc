/*
 * Small, dependency-free charts for the launch report, drawn in HTML so text stays crisp and wraps.
 *
 * Mark specs: bars at most 20px thick, 4px rounded at the data end and square at the baseline, a 2px surface gap
 * between stacked segments; hairline, recessive gridlines; one axis. Text uses the text inks, never a series
 * colour. Every bar has a hover and keyboard-focus tooltip, and an accessible name with its values, so nothing is
 * told by colour alone. Series colours are passed in as CSS variables (see .rchart in media.css).
 */
import { useState, type ReactNode } from "react";

export type Series = { key: string; name: string; color: string };

export function Legend({ series }: { series: Series[] }) {
  return (
    <ul className="rchart__legend" aria-label="Legend">
      {series.map((s) => (
        <li key={s.key}>
          <span className="rchart__swatch" style={{ background: s.color }} aria-hidden />
          {s.name}
        </li>
      ))}
    </ul>
  );
}

/** Clean axis ticks from 0 to just above max: 0, step, 2·step… with step 1, 2 or 5 × 10ⁿ */
function ticks(max: number, count = 4) {
  if (max <= 0) return { top: 1, list: [0, 1] };
  const raw = max / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const top = Math.ceil(max / step) * step;
  const list: number[] = [];
  for (let v = 0; v <= top + step / 2; v += step) list.push(Math.round(v * 1e6) / 1e6);
  return { top, list };
}

export type HBarRow = {
  id: string;
  label: string;
  sub?: string;
  /** One value per series key; a stacked bar when there are several */
  values: Record<string, number>;
  /** Overrides the series colour for a one-series bar (e.g. Go vs No go) */
  color?: string;
  /** Extra lines for the tooltip */
  detail?: string[];
};

/** Horizontal bars, one per row, stacked when there are several series. The total sits at the bar's end */
export function HBarChart({
  rows,
  series,
  fmt,
  axisFmt = fmt,
  label,
  onRow,
  activeId,
  labelWidth,
}: {
  rows: HBarRow[];
  series: Series[];
  fmt: (v: number) => string;
  axisFmt?: (v: number) => string;
  label: string;
  onRow?: (id: string) => void;
  activeId?: string;
  /** Width of the row-label column in px; long labels want more than the default 150 */
  labelWidth?: number;
}) {
  const [hover, setHover] = useState<string | null>(null);
  const total = (r: HBarRow) => series.reduce((a, s) => a + Math.max(0, r.values[s.key] ?? 0), 0);
  const { top, list } = ticks(Math.max(0, ...rows.map(total)));
  return (
    <div
      className="rchart rchart--h"
      role="list"
      aria-label={label}
      style={labelWidth ? ({ "--label-w": `${labelWidth}px` } as React.CSSProperties) : undefined}
    >
      <div className="rchart__grid" aria-hidden>
        {list.map((t) => (
          <span key={t} style={{ left: `${(t / top) * 100}%` }}>
            <i>{axisFmt(t)}</i>
          </span>
        ))}
      </div>
      {rows.map((r) => {
        const sum = total(r);
        const parts = series.filter((s) => (r.values[s.key] ?? 0) > 0);
        const name = `${r.label}: ${series.map((s) => `${s.name} ${fmt(r.values[s.key] ?? 0)}`).join(", ")}`;
        const Tag = onRow ? "button" : "div";
        return (
          <Tag
            key={r.id}
            type={onRow ? "button" : undefined}
            role="listitem"
            className="rchart__row"
            data-active={activeId === r.id || undefined}
            tabIndex={onRow ? undefined : 0}
            aria-label={name}
            onClick={onRow ? () => onRow(r.id) : undefined}
            onMouseEnter={() => setHover(r.id)}
            onMouseLeave={() => setHover((h) => (h === r.id ? null : h))}
            onFocus={() => setHover(r.id)}
            onBlur={() => setHover((h) => (h === r.id ? null : h))}
          >
            <span className="rchart__label">
              <span className="rchart__name">{r.label}</span>
              {r.sub && <span className="rchart__sub">{r.sub}</span>}
            </span>
            <span className="rchart__track">
              <span className="rchart__bar" style={{ width: `${(sum / top) * 100}%` }}>
                {parts.map((s) => (
                  <span
                    key={s.key}
                    className="rchart__seg"
                    style={{ flexGrow: r.values[s.key], background: parts.length === 1 && r.color ? r.color : s.color }}
                  />
                ))}
              </span>
              <span className="rchart__end">{fmt(sum)}</span>
            </span>
            {hover === r.id && (
              <span className="rchart__tip" role="tooltip">
                <strong>{r.label}</strong>
                {series.length > 1 &&
                  series.map((s) => (
                    <span key={s.key} className="rchart__tip-row">
                      <span className="rchart__swatch" style={{ background: s.color }} aria-hidden />
                      {s.name}
                      <b>{fmt(r.values[s.key] ?? 0)}</b>
                    </span>
                  ))}
                {r.detail?.map((d) => (
                  <span key={d} className="rchart__tip-row rchart__tip-row--muted">{d}</span>
                ))}
              </span>
            )}
          </Tag>
        );
      })}
    </div>
  );
}

/** Vertical columns over a shared baseline, the value on each cap */
export function ColumnChart({
  data,
  color,
  fmt,
  label,
  guide,
}: {
  data: { label: string; sub?: string; value: number }[];
  color: string;
  fmt: (v: number) => string;
  label: string;
  /** A reference line, e.g. 24 hours in a day */
  guide?: { value: number; label: string };
}) {
  const [hover, setHover] = useState<number | null>(null);
  const { top, list } = ticks(Math.max(guide?.value ?? 0, ...data.map((d) => d.value)));
  return (
    <div className="rchart rchart--v" role="list" aria-label={label}>
      <div className="rchart__plot">
        <div className="rchart__vgrid" aria-hidden>
          {list.map((t) => (
            <span key={t} style={{ bottom: `${(t / top) * 100}%` }}>
              <i>{fmt(t)}</i>
            </span>
          ))}
          {guide && (
            <span className="rchart__guide" style={{ bottom: `${(guide.value / top) * 100}%` }}>
              <i>{guide.label}</i>
            </span>
          )}
        </div>
        {data.map((d, i) => (
          <div
            key={d.label}
            role="listitem"
            tabIndex={0}
            className="rchart__col"
            aria-label={`${d.label}: ${fmt(d.value)}`}
            onMouseEnter={() => setHover(i)}
            onMouseLeave={() => setHover((h) => (h === i ? null : h))}
            onFocus={() => setHover(i)}
            onBlur={() => setHover((h) => (h === i ? null : h))}
          >
            <span className="rchart__cap">{fmt(d.value)}</span>
            <span className="rchart__colbar" style={{ height: `${(d.value / top) * 100}%`, background: color }} />
            {hover === i && (
              <span className="rchart__tip rchart__tip--col" role="tooltip">
                <strong>{d.sub ? `${d.label} · ${d.sub}` : d.label}</strong>
                <span className="rchart__tip-row">{fmt(d.value)}</span>
              </span>
            )}
          </div>
        ))}
      </div>
      <div className="rchart__xaxis" aria-hidden>
        {data.map((d) => (
          <span key={d.label}>
            {d.label}
            {d.sub && <small>{d.sub}</small>}
          </span>
        ))}
      </div>
    </div>
  );
}

/** A chart panel: title, one line on what it shows, then the chart */
export function ChartCard({ title, desc, legend, children }: { title: string; desc?: string; legend?: ReactNode; children: ReactNode }) {
  return (
    <figure className="rcard">
      <figcaption className="rcard__head">
        <span className="rcard__title">{title}</span>
        {desc && <span className="rcard__desc">{desc}</span>}
        {legend}
      </figcaption>
      {children}
    </figure>
  );
}

