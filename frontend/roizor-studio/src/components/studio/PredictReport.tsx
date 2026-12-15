/*
 * The Predict report: the coming festivals, ceremonies and national days, and the themes each channel should lean on.
 * Read from a run of the predict pipeline (or the current data) through /api/media/predict/*.
 * Same report language as the FAST report: header, figures, numbered sections, tables; PDF and CSV downloads.
 */
import { Badge } from "@/components/ui/badge";
import { useEffect, useMemo, useRef, useState } from "react";
import { Select } from "@/components/ui/select";
import { displayTitle } from "@/lib/blockInfo";
import { CalendarIcon, CircleCheckIcon, ClapperboardIcon, HistoryIcon, HourglassIcon, SparklesIcon, TrendingUpIcon } from "@/lib/icons";
import { mediaApi } from "@/lib/mediaApi";
import { Icon } from "./Icon";
import { Loading } from "./Loading";
import { DownloadMenu, ReportKpi, ReportSection, downloadCsv, printReport, useStuck } from "./reportKit";
import { Placeholder } from "./Placeholder";

type EventRow = { event_id: string; event: string; kind: string; date: string; days_ahead: string; launch_week: string; theme: string; in_plan: string; hours_held: string; source: string; why: string };
type Result = { as_of: string | null; launch_week: string[] | null; channels: { channel_id: string; name: string; genres: string; events: EventRow[]; run: boolean }[] };
const LANGUAGES = [{ code: "ta", name: "Tamil" }, { code: "te", name: "Telugu" }, { code: "ml", name: "Malayalam" }, { code: "kn", name: "Kannada" }];
const dateText = (iso: string | null | undefined, year = true) =>
  iso ? new Date(`${iso.slice(0, 10)}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(year ? { year: "numeric" } : {}) }) : "";
const cap = (s: string) => (s ? displayTitle(s) : s);
const sentence = (s: string) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);
const num = (v: number) => v.toLocaleString("en-US");

function useGet<T>(path: string): { data: T | null; error: string } {
  const [state, setState] = useState<{ path: string; data: T | null; error: string }>({ path: "", data: null, error: "" });
  useEffect(() => {
    let live = true;
    mediaApi<T>(path)
      .then((data) => live && setState({ path, data, error: "" }))
      .catch((e: Error) => live && setState({ path, data: null, error: e.message }));
    return () => {
      live = false;
    };
  }, [path]);
  return state.path === path ? { data: state.data, error: state.error } : { data: null, error: "" };
}

export function PredictReport({ preferred = "" }: { preferred?: string }) {
  const workspaces = useGet<{ id: string; label: string }[]>("/predict/workspaces");
  const [picked, setPicked] = useState("");
  const [language, setLanguage] = useState("ta");
  const ws = picked || (workspaces.data?.some((w) => w.id === preferred) ? preferred : "fast");
  const result = useGet<Result>(`/predict/${ws}/events?language=${language}`);
  const langName = LANGUAGES.find((l) => l.code === language)?.name ?? language;
  const reportRef = useRef<HTMLDivElement>(null);
  const toolbarRef = useStuck<HTMLDivElement>();

  const channels = useMemo(() => result.data?.channels ?? [], [result.data]);
  const ran = channels.filter((c) => c.run);
  const events = useMemo(() => channels.flatMap((c) => c.events.map((e) => ({ ...e, channel_id: c.channel_id, channel: c.name }))), [channels]);
  const inPlan = events.filter((e) => e.in_plan === "yes").length;
  const hours = events.reduce((n, e) => n + (Number(e.hours_held) || 0), 0);
  const next = [...events].filter((e) => e.date).sort((a, b) => a.date.localeCompare(b.date))[0];
  const unique = new Set(events.map((e) => e.event_id || e.event)).size;

  return (
    <div className="fr" ref={reportRef}>
      <header className="fr-head">
        {ran.length > 0 && (
          <DownloadMenu
            items={[
              { kind: "pdf", title: "PDF report", text: "This report, ready to print or save as PDF", run: () => printReport(reportRef.current, `${langName} Predict report`) },
              { title: "Events (CSV)", text: `${events.length} event suggestions across ${ran.length} channels`, run: () =>
                downloadCsv(`predict-${language}-events-${ws}.csv`, [
                  ["Channel", "Channel name", "Event", "Kind", "Date", "Days ahead", "Launch week", "Theme", "In plan", "Hours held", "Source", "Why"],
                  ...events.map((e) => [e.channel_id, e.channel, e.event, e.kind, e.date, e.days_ahead, e.launch_week, e.theme, e.in_plan, e.hours_held, e.source, e.why]),
                ]) },
            ]}
          />
        )}
        <div className="fr-head__titles">
          <p className="fr-head__eyebrow">Predict report</p>
          <h1 className="fr-head__title">Coming events for the {langName} channels</h1>
          <p className="fr-head__meta">
            {result.data?.as_of && <span><Icon icon={HistoryIcon} size={14} />Data as of {dateText(result.data.as_of)}</span>}
            {result.data?.launch_week && <span><Icon icon={CalendarIcon} size={14} />Launch week {dateText(result.data.launch_week[0], false)} – {dateText(result.data.launch_week[1])}</span>}
          </p>
          {ran.length > 0 && (
            <p className="fr-verdict" data-tone="ok">
              <Icon icon={CircleCheckIcon} size={16} />
              {`${unique} coming ${unique === 1 ? "event" : "events"} suggest themes for ${ran.length} of ${channels.length} channels; ${inPlan} already ${inPlan === 1 ? "sits" : "sit"} in the plan.`}
            </p>
          )}
        </div>
      </header>

      <div className="fr-toolbar" ref={toolbarRef}>
        <div className="fr-langbar"><span className="fr-langbar__label" aria-hidden>Language</span><div className="fr-langs" role="tablist" aria-label="Language">
          {LANGUAGES.map((l) => (
            <button key={l.code} type="button" role="tab" aria-selected={l.code === language} className="fr-lang" onClick={() => setLanguage(l.code)}>
              <span>{l.name}</span>
              <small>{l.code === language ? (result.data ? `${channels.length} channels` : "…") : "Open"}</small>
            </button>
          ))}
        </div></div>
        {workspaces.data && workspaces.data.length > 1 && (
          <label className="fr-data">
            <span>Data</span>
            <Select size="sm" aria-label="Data" options={workspaces.data.map((w) => ({ value: w.id, label: w.label }))} value={ws} onChange={setPicked} />
          </label>
        )}
      </div>

      {result.error ? (
        <Placeholder kind="error" title="The predictions couldn't load" text={result.error} />
      ) : !result.data ? (
        <Loading kind="cards" label="Loading the events…" />
      ) : !ran.length ? (
        <Placeholder icon={ClapperboardIcon} title={`No ${langName} prediction yet`} text={`Run the Predict pipeline on a finished FAST run for the ${langName} channels. Its suggestions appear here.`} />
      ) : (
        <>
          <div className="fr-kpis">
            <ReportKpi icon={ClapperboardIcon} label="Channels predicted" value={String(ran.length)} of={` of ${channels.length}`} note={ran.length === channels.length ? "Every channel" : `${channels.length - ran.length} not yet`}>
              <span className="fr-segs" aria-hidden>{channels.map((c) => <i key={c.channel_id} data-state={c.run ? "ok" : "off"} />)}</span>
            </ReportKpi>
            <ReportKpi icon={SparklesIcon} label="Coming events" value={String(unique)} note={`${events.length} suggestions in all`} />
            <ReportKpi icon={CircleCheckIcon} label="Already in the plan" value={String(inPlan)} of={` of ${events.length}`} note="Suggestions the week holds">
              <span className="fr-pbar" aria-hidden><i style={{ width: `${events.length ? (100 * inPlan) / events.length : 0}%` }} /></span>
            </ReportKpi>
            <ReportKpi icon={HistoryIcon} label="Hours held" value={num(Math.round(hours))} note="Airtime kept for the events" />
            <ReportKpi icon={TrendingUpIcon} label="Next event" value={next ? dateText(next.date, false) : "–"} note={next ? next.event : "None ahead"} />
          </div>

          <ReportSection id="pred-channels" title="Events by channel" lead="For each channel: the coming events, the theme each one suggests, and whether the week already holds it.">
            <div className="fr-pred">
              {channels.map((c) => (
                <section key={c.channel_id} className="fr-pred__ch" aria-labelledby={`pred-${c.channel_id}`}>
                  <header className="fr-block__head">
                    <h3 id={`pred-${c.channel_id}`} className="fr-block__title">{c.channel_id} · {c.name}{c.run && <small>{c.events.length}</small>}</h3>
                    <p className="fr-block__lead">{c.genres.split("|").map(cap).join(" · ")}</p>
                  </header>
                  {!c.run ? (
                    <Placeholder icon={HourglassIcon} size="sm" title="Not predicted yet" text="Run Predict to see the events ahead for this channel." />
                  ) : !c.events.length ? (
                    <Placeholder icon={CalendarIcon} size="sm" title="No event ahead" text="Nothing on the calendar is coming up for this channel." />
                  ) : (
                    <div className="fr-table-wrap">
                      <table className="fr-table">
                        <thead>
                          <tr><th>Event</th><th>Date</th><th>Theme</th><th>In plan</th><th className="num">Hours held</th><th>Why</th></tr>
                        </thead>
                        <tbody>
                          {c.events.map((e, i) => (
                            <tr key={`${e.event_id}-${i}`}>
                              <td><div className="fr-theme"><b>{e.event}</b><small>{[cap(e.kind), e.source && `by ${e.source}`].filter(Boolean).join(" · ")}</small></div></td>
                              <td className="fr-when"><b>{dateText(e.date, false)}</b><small>{e.days_ahead ? `in ${e.days_ahead} days` : ""}{e.launch_week ? `${e.days_ahead ? " · " : ""}week ${e.launch_week}` : ""}</small></td>
                              <td>{e.theme ? <span className="fr-chips"><span>{cap(e.theme)}</span></span> : <span className="muted">None</span>}</td>
                              <td>
                                <Badge tone={e.in_plan === "yes" ? "success" : "neutral"} dot>{e.in_plan === "yes" ? "In plan" : e.in_plan && e.in_plan !== "no" ? sentence(e.in_plan) : "Not in plan"}</Badge>
                              </td>
                              <td className="num">{e.hours_held || "–"}</td>
                              <td className="fr-why">{sentence(e.why)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>
              ))}
            </div>
          </ReportSection>
          <footer className="fr-foot">{`Every figure comes from the Predict pipeline's files (${ws === "fast" ? "current data" : `run ${ws.slice(0, 8)}`}${result.data.as_of ? `, as of ${dateText(result.data.as_of)}` : ""}).`}</footer>
        </>
      )}
    </div>
  );
}
