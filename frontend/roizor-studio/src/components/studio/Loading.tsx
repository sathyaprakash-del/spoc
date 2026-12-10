/*
 * One loading state for the whole app: a skeleton drawn in the shape of what is coming, with a spinner and what is
 * loading. Each `kind` copies the layout it stands in for, so nothing jumps when the content arrives:
 *   report     – the report: header with facts, KPI tiles, a table section
 *   studio     – the Design screen: blocks panel and the canvas's stage columns of step cards
 *   timeline   – the seven-day schedule: a row per day of programme blocks
 *   bars       – a horizontal bar chart: label, bar, value
 *   dashboard  – the demand dashboard: stat cards over a line chart
 *   table      – a table: header and rows of cells (`cols` columns)
 *   cards      – a grid of cards (the Decision console)
 *   inline     – the spinner and text alone
 */
import type { CSSProperties } from "react";
import { Spinner } from "@/components/ui/spinner";
import "@/styles/loading.css";

export type LoadingKind = "report" | "studio" | "timeline" | "bars" | "dashboard" | "table" | "cards" | "inline";

const Sk = ({ w, h, r, style }: { w?: number | string; h?: number | string; r?: number; style?: CSSProperties }) => (
  <span className="ld__sk" style={{ width: w, height: h, borderRadius: r, ...style }} />
);

/** Widths that vary but stay the same on every render */
const vary = (i: number, base = 60, spread = 35) => `${base + ((i * 37) % spread)}%`;

function Table({ rows = 6, cols = 4 }: { rows?: number; cols?: number }) {
  return (
    <div className="ld__table">
      <div className="ld__tr ld__tr--head" style={{ gridTemplateColumns: `2fr repeat(${cols - 1}, 1fr)` }}>
        {Array.from({ length: cols }, (_, c) => <Sk key={c} w={c ? "50%" : "35%"} h={12} />)}
      </div>
      {Array.from({ length: rows }, (_, r) => (
        <div key={r} className="ld__tr" style={{ gridTemplateColumns: `2fr repeat(${cols - 1}, 1fr)` }}>
          {Array.from({ length: cols }, (_, c) => <Sk key={c} w={c ? vary(r + c, 40, 40) : vary(r, 55, 35)} h={14} />)}
        </div>
      ))}
    </div>
  );
}

function Shape({ kind, rows, cols, tabs }: { kind: LoadingKind; rows?: number; cols?: number; tabs?: boolean }) {
  switch (kind) {
    case "report":
      // The report's opening screen at its measured geometry: header card, then the Executive summary
      return (
        <div className="ld__report">
          <div className="ld__hero">
            <div className="ld__col">
              <Sk w={250} h={13} />
              <Sk w={420} h={28} style={{ marginTop: 6 }} />
            </div>
            <div className="ld__row"><Sk w={134} h={34} r={8} /><Sk w={160} h={34} r={8} /></div>
            <div className="ld__facts">{[0, 1, 2, 3].map((i) => <div key={i} className="ld__col"><Sk w={96} h={13} /><Sk w={110} h={16} /></div>)}</div>
          </div>
          <div className="ld__section">
            <div className="ld__shead"><Sk w={36} h={36} r={10} /><div className="ld__col"><Sk w={190} h={20} /><Sk w={440} h={14} /></div></div>
            <div className="ld__summary">
              <div className="ld__box ld__col"><Sk w={150} h={12} /><Sk w="75%" h={22} style={{ marginTop: 6 }} /><Sk w="95%" h={14} style={{ marginTop: 10 }} /><Sk w="90%" h={14} /><Sk w="60%" h={14} /></div>
              <div className="ld__box ld__col"><Sk w={110} h={12} />{[0, 1, 2, 3].map((i) => <Sk key={i} w={vary(i, 70, 28)} h={14} style={{ marginTop: 10 }} />)}</div>
            </div>
            <div className="ld__tiles ld__tiles--6">{[0, 1, 2, 3, 4, 5].map((i) => <div key={i} className="ld__tile"><Sk w="65%" h={14} /><Sk w="45%" h={26} /><Sk w="80%" h={12} /></div>)}</div>
            <div className="ld__assume">{[0, 1, 2, 3].map((i) => <div key={i} className="ld__col"><Sk w={90} h={12} /><Sk w={70} h={18} /><Sk w={170} h={12} /></div>)}</div>
          </div>
        </div>
      );
    case "studio":
      // The Design screen at its real geometry (measured): rail + blocks panel in one card, then the canvas with
      // its stage columns 376px apart and 320 × 140 step cards every 220px
      return (
        <div className="ld__studio">
          <div className="ld__side">
            <div className="ld__rail">{[0, 1, 2].map((i) => <Sk key={i} w={28} h={28} r={8} />)}</div>
            <div className="ld__panel">
              <Sk w="100%" h={32} r={8} />
              <Sk w="80%" h={14} style={{ marginTop: 14 }} />
              <Sk w="100%" h={32} r={8} style={{ marginTop: 10 }} />
              <Sk w="60%" h={12} style={{ marginTop: 18 }} />
              <Sk w="55%" h={14} style={{ marginTop: 10 }} />
              {[0, 1, 2].map((i) => <Sk key={i} w="100%" h={40} r={8} style={{ marginTop: i ? 6 : 8 }} />)}
            </div>
          </div>
          <div className="ld__canvas">
            <div className="ld__chips">{[56, 64, 70, 66].map((w, i) => <Sk key={i} w={w} h={20} r={999} />)}</div>
            {[0, 1, 2, 3].map((c) => (
              <div key={c} className="ld__stage" style={{ left: 40 + c * 376 }}>
                <div className="ld__row ld__between"><Sk w={90} h={16} /><Sk w={52} h={18} r={999} /></div>
                {Array.from({ length: c < 2 ? 4 : 1 }, (_, i) => (
                  <div key={i} className="ld__node" style={{ top: 34 + i * 220 }}>
                    <div className="ld__row"><Sk w={32} h={32} r={8} /><div className="ld__col" style={{ flex: 1 }}><Sk w="60%" h={14} /><Sk w="35%" h={11} /></div></div>
                    <Sk w="92%" h={12} /><Sk w="70%" h={12} />
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>
      );
    case "timeline":
      // The seven-day schedule card's body at its measured heights: KPI strip 92, toolbar 72, chart 383, footer 32
      return (
        <div className="ld__timeline">
          <div className="ld__tl-kpis">{[0, 1, 2, 3, 4].map((i) => <div key={i} className="ld__col"><Sk w="60%" h={12} /><Sk w="45%" h={24} /><Sk w="70%" h={11} /></div>)}</div>
          <div className="ld__tl-bar"><div className="ld__row"><Sk w={90} h={12} /><Sk w={300} h={30} r={8} /><span style={{ flex: 1 }} /><Sk w={110} h={30} r={8} /></div><div className="ld__row">{[70, 84, 62, 90, 56].map((w, i) => <Sk key={i} w={w} h={14} />)}</div></div>
          <div className="ld__tl-chart">
            <div className="ld__tl-row"><span /><div className="ld__tl-axis">{Array.from({ length: 9 }, (_, i) => <Sk key={i} w={24} h={10} />)}</div></div>
            {Array.from({ length: 7 }, (_, d) => (
              <div key={d} className="ld__tl-row">
                <Sk w={56} h={13} />
                <div className="ld__tl-lane">
                  {[18, 9, 14, 7, 22, 11, 19].map((w, i) => <Sk key={i} w={`${((w + d * 3 + i * 5) % 17) + 6}%`} h="100%" r={4} />)}
                </div>
              </div>
            ))}
            <div className="ld__tl-row"><span /><div className="ld__tl-axis">{Array.from({ length: 9 }, (_, i) => <Sk key={i} w={24} h={10} />)}</div></div>
          </div>
          <div className="ld__row ld__between" style={{ height: 32 }}><Sk w={260} h={12} /><Sk w={180} h={12} /></div>
        </div>
      );
    case "bars":
      return (
        <div className="ld__bars">
          {Array.from({ length: rows ?? 6 }, (_, i) => (
            <div key={i} className="ld__bar-row"><Sk w={vary(i, 50, 45)} h={12} /><Sk w={vary(i * 3, 25, 70)} h={14} r={4} /><Sk w={36} h={12} /></div>
          ))}
        </div>
      );
    case "dashboard":
      return (
        <div className="ld__dash">
          <div className="ld__tiles">{[0, 1, 2, 3].map((i) => <div key={i} className="ld__tile"><Sk w="60%" h={12} /><Sk w="45%" h={24} /><Sk w="100%" h={22} r={4} /></div>)}</div>
          <div className="ld__box ld__chart">
            <svg viewBox="0 0 400 120" preserveAspectRatio="none" aria-hidden="true"><path d="M0 90 C40 80 60 50 100 58 S170 95 210 70 S290 30 330 44 S380 60 400 50" /></svg>
          </div>
        </div>
      );
    case "cards":
      // The Decision console's themes at their measured geometry: (its section tabs,) the summary line, then
      // 300px+ cards 435px tall in a grid with 18px gaps
      return (
        <div className="ld__cons">
          {tabs && <div className="ld__tabs">{[96, 44, 64, 56, 70, 54, 52].map((w, i) => <Sk key={i} w={w} h={16} />)}</div>}
          <div className="ld__cons-panel">
            <Sk w={460} h={14} style={{ margin: "17px 0 33px" }} />
            <div className="ld__cards">
              {Array.from({ length: rows ?? 8 }, (_, i) => (
                <div key={i} className="ld__card">
                  <div className="ld__row ld__between"><Sk w="55%" h={18} /><Sk w={48} h={20} r={999} /></div>
                  <Sk w="70%" h={14} />
                  <div className="ld__grid2">{[0, 1, 2, 3].map((j) => <div key={j} className="ld__col"><Sk w="70%" h={13} /><Sk w="40%" h={22} /></div>)}</div>
                  <div className="ld__col" style={{ gap: 12 }}><Sk w="100%" h={10} r={999} /><Sk w="100%" h={10} r={999} /></div>
                  <Sk w="90%" h={14} /><Sk w="60%" h={14} />
                  <Sk w={140} h={32} r={8} style={{ marginTop: "auto" }} />
                </div>
              ))}
            </div>
          </div>
        </div>
      );
    case "table":
      return <Table rows={rows} cols={cols} />;
    default:
      return null;
  }
}

export function Loading({ label, kind = "inline", rows, cols, tabs }: { label: string; kind?: LoadingKind; rows?: number; cols?: number; /** cards: draw the section tabs above too */ tabs?: boolean }) {
  return (
    <div className={`ld ld--${kind}`} role="status" aria-live="polite" aria-busy="true">
      <div aria-hidden="true" className="ld__shape"><Shape kind={kind} rows={rows} cols={cols} tabs={tabs} /></div>
      <span className="ld__status">
        <Spinner size={16} />
        <span>{label}</span>
      </span>
    </div>
  );
}
