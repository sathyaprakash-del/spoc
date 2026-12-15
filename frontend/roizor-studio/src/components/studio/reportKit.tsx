/*
 * Shared pieces of the media reports (FAST, Predict, Trends): the Download menu, CSV export, print-to-PDF,
 * a numbered report section and a KPI tile. They draw with the .fr-* report styles in media.css.
 */
import { useEffect, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Popover } from "@/components/ui/popover";
import { ChevronDownIcon, DownloadIcon, FileTextIcon, PrinterIcon, type IconData } from "@/lib/icons";
import { Icon } from "./Icon";

type Cell = string | number | null | undefined;

/** Saves rows as a CSV file (UTF-8 with BOM so spreadsheets read non-Latin text). */
export function downloadCsv(name: string, rows: Cell[][]) {
  const cell = (v: Cell) => {
    const t = v == null ? "" : String(v);
    return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
  };
  const blob = new Blob(["﻿" + rows.map((r) => r.map(cell).join(",")).join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** The print document for a report: the app's styles plus a copy of the report, on its own, in light mode. */
export function printDocument(report: HTMLElement, title: string) {
  const styles = [...document.head.querySelectorAll('style, link[rel="stylesheet"]')].map((n) => n.outerHTML).join("\n");
  const clone = report.cloneNode(true) as HTMLElement;
  clone.querySelectorAll("[data-print-hide]").forEach((n) => n.remove());
  return `<!doctype html><html lang="en" class="fr-print-doc"><head><meta charset="utf-8"><title>${title.replace(/</g, "&lt;")}</title><base href="${location.origin}/">${styles}</head><body class="fr-print-body">${clone.outerHTML}</body></html>`;
}

/** Event a report listens to before it is printed, to open everything it folds away (lists, "show all"). */
export const PRINT_PREP = "fr:print-prep";

/** Prints a report from a hidden frame: only the report, full length, without the app around it. */
export function printReport(report: HTMLElement | null, title: string) {
  if (!report) return;
  window.dispatchEvent(new Event(PRINT_PREP));
  setTimeout(() => {
    const frame = Object.assign(document.createElement("iframe"), { title: "Print" });
    Object.assign(frame.style, { position: "fixed", right: "0", bottom: "0", width: "1200px", height: "800px", border: "0", opacity: "0", pointerEvents: "none" });
    document.body.appendChild(frame);
    const doc = frame.contentDocument!;
    doc.open();
    doc.write(printDocument(report, title));
    doc.close();
    const go = () => {
      frame.contentWindow?.focus();
      frame.contentWindow?.print();
      setTimeout(() => frame.remove(), 1000);
    };
    // Give the copied stylesheets a moment to apply before printing.
    if (doc.readyState === "complete") setTimeout(go, 400);
    else frame.addEventListener("load", () => setTimeout(go, 400), { once: true });
  }, 250);
}

export type DownloadItem = { title: string; text: string; kind?: "pdf" | "csv"; run: () => void };

/** The "Download" button and its menu of PDF and CSV options. */
export function DownloadMenu({ items }: { items: DownloadItem[] }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="fr-dl" data-print-hide>
      <Button variant="secondary" size="sm" icon={<Icon icon={DownloadIcon} size={14} />} iconRight={<Icon icon={ChevronDownIcon} size={14} />} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        Download
      </Button>
      <Popover open={open} onClose={() => setOpen(false)} side="bottom" align="end" width={290} unstyled className="fr-dl__menu" role="menu">
        {items.map((o) => (
          <button key={o.title} type="button" role="menuitem" className="fr-dl__item" onClick={() => { setOpen(false); o.run(); }}>
            <span className="fr-dl__icon"><Icon icon={o.kind === "pdf" ? PrinterIcon : FileTextIcon} size={15} /></span>
            <span className="fr-dl__text"><b>{o.title}</b><small>{o.text}</small></span>
          </button>
        ))}
      </Popover>
    </div>
  );
}

/** A numbered report section: number, title, a line under it, then the content. */
export function ReportSection({ id, title, lead, aside, children }: { id: string; title: string; lead?: string; aside?: ReactNode; children: ReactNode }) {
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

/** A figure in the KPI strip, with an optional small visual under the number. */
export function ReportKpi({ icon, label, value, of, note, tone, children, onClick, active }: {
  icon: IconData; label: string; value: string; of?: string; note?: string; tone?: "ok" | "warn"; children?: ReactNode; onClick?: () => void; active?: boolean;
}) {
  const body = (
    <>
      <span className="fr-kpi__label"><span className="fr-kpi__icon"><Icon icon={icon} size={15} /></span>{label}</span>
      <span className="fr-kpi__value">{value}{of && <small>{of}</small>}</span>
      {children && <span className="fr-kpi__viz">{children}</span>}
      {note && <span className="fr-kpi__note">{note}</span>}
    </>
  );
  return onClick ? (
    <button type="button" className="fr-kpi fr-kpi--btn" data-tone={tone} data-on={active || undefined} aria-pressed={active} onClick={onClick}>{body}</button>
  ) : (
    <div className="fr-kpi" data-tone={tone}>{body}</div>
  );
}

/** Marks a `position: sticky` bar with data-stuck while it is pinned to the top of its scroll area */
export function useStuck<T extends HTMLElement>() {
  // A callback ref: the bar may mount after the report loads, and the effect must follow it
  const [el, setEl] = useState<T | null>(null);
  useEffect(() => {
    if (!el) return;
    let box: HTMLElement | null = el.parentElement;
    while (box && !/(auto|scroll)/.test(getComputedStyle(box).overflowY)) box = box.parentElement;
    const target: HTMLElement | Window = box ?? window;
    const check = () => {
      const top = box ? box.getBoundingClientRect().top : 0;
      const stuck = el.getBoundingClientRect().top <= top + 1 && (box ? box.scrollTop : window.scrollY) > 0;
      if (stuck) el.setAttribute("data-stuck", "");
      else el.removeAttribute("data-stuck");
    };
    check();
    target.addEventListener("scroll", check, { passive: true });
    return () => target.removeEventListener("scroll", check);
  }, [el]);
  return setEl;
}
