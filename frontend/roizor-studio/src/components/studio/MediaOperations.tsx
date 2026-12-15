import { type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Icon } from "./Icon";
import { ArrowRightIcon, CircleCheckIcon, CircleDashedIcon, CircleXIcon, FlaskConicalIcon, HistoryIcon, PackageCheckIcon, PencilIcon, PlayIcon, RefreshCwIcon, SaveIcon, UserCheckIcon } from "@/lib/icons";
import { ReportKpi } from "./reportKit";

const cap = (t?: string) => (t ? t.charAt(0).toUpperCase() + t.slice(1) : "");
/** "5 min ago", "3 h ago", "2 days ago" from a unix time in seconds */
const ago = (at: number) => {
  const m = Math.max(0, Math.round((Date.now() / 1000 - at) / 60));
  return m < 1 ? "Just now" : m < 60 ? `${m} min ago` : m < 60 * 24 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`;
};
import { TrendChart } from "./Dashboard";
import type { MediaObject, MediaEvent } from "@/lib/mediaApi";

/** Shared Metrics Dashboard cards used by the starter's Runs and Manage screens. */
export function MediaOperations({
  mode,
  pipelineTitle,
  output,
  children,
  jobs,
  proposals,
  draft,
  events,
  complete,
  currentRunId,
  validated,
  hasDataset,
  onRun,
  runDisabled = false,
  onDesign,
  onReport,
}: {
  mode: "runs" | "manage";
  /** The pipeline's name, shown above the page title */
  pipelineTitle: string;
  /** Where a run writes, in plain words */
  output: string;
  children: ReactNode;
  jobs: MediaObject[];
  proposals: MediaObject[];
  draft: MediaObject;
  events: MediaEvent[];
  complete: boolean;
  currentRunId: string | null;
  validated: boolean;
  hasDataset: boolean;
  onRun: () => void;
  runDisabled?: boolean;
  onDesign: () => void;
  onReport: (id: string) => void;
}) {
  const published = proposals.filter((p) => p.state === "published");
  const finished = jobs.filter((j) => j.state === "complete");
  const time = events.filter((e) => e.body.kind === "step_finished");
  // Only a pipeline with an approval step sends proposals; the others are ready once a run completes
  const needsApproval = proposals.length > 0;
  const approved = proposals.some(
    (p) => p.body.spec_id === draft.id && p.body.revision === draft.revision &&
      p.body.run_id === currentRunId &&
      (p.state === "published" || (p.state === "approved" && p.body.expires > Date.now() / 1000)),
  );
  const readiness = [
    { label: "Use-case definition saved", ready: !!draft.body.setup?.goal && !!draft.body.setup?.decision, fix: "Fix in Design", onFix: onDesign },
    { label: "Media subjects confirmed", ready: (draft.body.setup?.subjects?.length ?? 0) > 0, fix: "Fix in Design", onFix: onDesign },
    { label: "Dataset registered", ready: hasDataset, fix: "Fix in Design", onFix: onDesign },
    { label: "Current flow validated", ready: validated, fix: "Validate in Design", onFix: onDesign },
    { label: "Completed test run", ready: complete, fix: "Run now", onFix: onRun },
    ...(needsApproval
      ? [{ label: "Programming-head approval", ready: approved, fix: "Open report", onFix: () => currentRunId && onReport(currentRunId) }]
      : []),
  ];
  if (mode === "runs") {
    const failed = jobs.filter((j) => j.state === "failed").length;
    const ongoing = jobs.filter((j) => j.state !== "complete" && j.state !== "failed" && j.state !== "cancelled").length;
    const last = jobs.reduce<MediaObject | null>((a, j) => (!a || j.updated > a.updated ? j : a), null);
    const okShare = jobs.length ? (100 * finished.length) / jobs.length : 0;
    return (
      <div className="view report media-runs-page mruns">
        <header className="mops__head mruns__head">
          <div className="mops__titles">
            <p className="mops__eyebrow">{pipelineTitle}</p>
            <div className="mops__title-row">
              <h1>Runs</h1>
              {ongoing > 0 && <Badge tone="info" icon={RefreshCwIcon}>Running</Badge>}
            </div>
            <p className="mops__sub">Each test run of this flow, step by step. Pick one to see its steps, or open its report.</p>
          </div>
          {jobs.length > 0 && (
            <Button icon={<Icon icon={PlayIcon} size={15} />} onClick={onRun} disabled={runDisabled}>
              Start test run
            </Button>
          )}
        </header>
        {jobs.length > 0 ? (
          <>
            <div className="fr-kpis mruns__kpis">
              <ReportKpi icon={FlaskConicalIcon} label="Test runs" value={String(jobs.length)} note={ongoing ? `${ongoing} running now` : "On the sample data"} />
              <ReportKpi icon={CircleCheckIcon} label="Completed" value={String(finished.length)} of={` of ${jobs.length}`} note="Each has a report">
                <span className="fr-pbar" aria-hidden><i style={{ width: `${okShare}%` }} /></span>
              </ReportKpi>
              <ReportKpi icon={CircleXIcon} label="Failed" value={String(failed)} tone={failed ? "warn" : undefined} note={failed ? "Open one to see the error" : "None failed"} />
              <ReportKpi icon={HistoryIcon} label="Last run" value={last ? ago(last.updated) : "–"} note={last ? new Date(last.updated * 1000).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : ""} />
            </div>
            {children}
          </>
        ) : (
          <section className="mops__card mruns__empty">
            <span className="mruns__empty-icon" aria-hidden><Icon icon={FlaskConicalIcon} size={22} /></span>
            <h2>No test runs yet</h2>
            <p>A test run uses the sample data and writes only to its own folder. When it finishes, its steps and its report open from here.</p>
            <Button icon={<Icon icon={PlayIcon} size={15} />} onClick={onRun} disabled={runDisabled}>Start test run</Button>
            {runDisabled && <p className="mruns__hint">Save and validate the flow in Design first.</p>}
          </section>
        )}
        {time.length > 0 && (
          <section className="mops__card" aria-labelledby="media-runtime-label">
            <div className="mops__card-head">
              <div>
                <h2 id="media-runtime-label">Where the time goes</h2>
                <p className="mops__card-sub">How long each step took in the selected run.</p>
              </div>
            </div>
            <TrendChart name="Seconds" series={time.map((e) => e.body.seconds ?? 0)} labels={time.map((e) => e.body.step)} fmt={(v) => `${v.toFixed(2)} s`} type="bars" />
          </section>
        )}
      </div>
    );
  }
  // Manage: one page – what state the use case is in, what's left before launch, the approvals, and what happened
  const done = readiness.filter((r) => r.ready).length;
  const lifecycle = published.length ? "Launched locally" : done === readiness.length ? "Ready" : complete ? "Tested" : "Draft";
  const next = !hasDataset
    ? { text: "Register the dataset in Data, then run the flow.", label: "Open the flow", icon: PencilIcon, onClick: onDesign, disabled: false }
    : !validated
      ? { text: "Validate the flow in Design before running it.", label: "Open the flow", icon: PencilIcon, onClick: onDesign, disabled: false }
      : !complete
        ? { text: "Run the flow to produce the launch report.", label: "Start a test run", icon: PlayIcon, onClick: onRun, disabled: runDisabled }
        : needsApproval && !approved && currentRunId
          ? { text: "Review the report and request the programming head's approval.", label: "Open the report", icon: ArrowRightIcon, onClick: () => onReport(currentRunId), disabled: false }
          : needsApproval
            ? { text: "Approved: write the launch package from the approval below.", label: "", icon: PlayIcon, onClick: () => {}, disabled: true }
            : { text: "The last test run finished. Its report is ready to review.", label: "Open the report", icon: ArrowRightIcon, onClick: () => currentRunId && onReport(currentRunId), disabled: !currentRunId };
  const activity = [
    { id: `draft-${draft.id}`, at: draft.updated, icon: SaveIcon, title: `Saved revision ${draft.revision}`, state: "", tone: "neutral" as const, onClick: undefined as undefined | (() => void) },
    ...jobs.map((j) => ({
      id: j.id,
      at: j.updated,
      icon: FlaskConicalIcon,
      title: `Test run · revision ${j.body.revision}`,
      state: j.state === "complete" ? "Complete" : j.state === "failed" ? "Failed" : cap(j.state),
      tone: (j.state === "complete" ? "success" : j.state === "failed" ? "danger" : "info") as "success" | "danger" | "info",
      onClick: j.state === "complete" ? () => onReport(j.id) : undefined,
    })),
    ...proposals.map((p) => ({
      id: p.id,
      at: p.updated,
      icon: UserCheckIcon,
      title: `Approval request · revision ${p.body.revision}`,
      state: cap(p.state),
      tone: (p.state === "pending" ? "warning" : p.state === "rejected" ? "danger" : "success") as "warning" | "danger" | "success",
      onClick: undefined,
    })),
  ].sort((a, b) => b.at - a.at);

  return (
    <div className="view report mops">
      <header className="mops__head">
        <div className="mops__titles">
          <p className="mops__eyebrow">{`${pipelineTitle} · Manage`}</p>
          <div className="mops__title-row">
            <h1>Lifecycle</h1>
            <Badge tone={published.length ? "success" : complete ? "info" : "neutral"} icon={published.length ? PackageCheckIcon : complete ? CircleCheckIcon : PencilIcon}>
              {lifecycle}
            </Badge>
          </div>
          <p className="mops__sub">{next.text}</p>
        </div>
        {next.label && (
          <Button icon={<Icon icon={next.icon} size={15} />} onClick={next.onClick} disabled={next.disabled}>
            {next.label}
          </Button>
        )}
      </header>

      <div className="mops__grid">
        <section className="mops__card" aria-labelledby="mops-ready">
          <div className="mops__card-head">
            <h2 id="mops-ready">Launch readiness</h2>
            <span className="mops__count">{`${done} of ${readiness.length} done`}</span>
          </div>
          <div className="mops__progress" role="progressbar" aria-valuemin={0} aria-valuemax={readiness.length} aria-valuenow={done} aria-label="Launch readiness">
            <span style={{ width: `${(done / readiness.length) * 100}%` }} />
          </div>
          <ol className="mops__checks">
            {readiness.map((r, i) => {
              const first = !r.ready && readiness.findIndex((x) => !x.ready) === i;
              return (
                <li key={r.label} data-ready={r.ready || undefined} data-next={first || undefined}>
                  <Icon icon={r.ready ? CircleCheckIcon : CircleDashedIcon} size={18} />
                  <span>{r.label}</span>
                  {first && (
                    <button type="button" className="mops__link" onClick={r.onFix}>
                      {r.fix}
                    </button>
                  )}
                </li>
              );
            })}
          </ol>
        </section>

        <section className="mops__card" aria-labelledby="mops-details">
          <div className="mops__card-head">
            <h2 id="mops-details">Use case</h2>
            <Button variant="ghost" size="sm" icon={<Icon icon={PencilIcon} size={14} />} onClick={onDesign}>
              Edit
            </Button>
          </div>
          <dl className="mops__facts">
            <div><dt>Owner</dt><dd>{draft.owner}</dd></div>
            <div><dt>Approval</dt><dd>{needsApproval ? (draft.body.setup?.approver ?? "Programming head") : "Not needed"}</dd></div>
            <div><dt>Runs</dt><dd>On demand</dd></div>
            <div><dt>Output</dt><dd>{output}</dd></div>
            <div><dt>Revision</dt><dd>{`Saved revision ${draft.revision}`}</dd></div>
            <div><dt>Last saved</dt><dd>{new Date(draft.updated * 1000).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</dd></div>
          </dl>
        </section>
      </div>

      {children}

      <section className="mops__card" aria-labelledby="mops-activity">
        <div className="mops__card-head">
          <h2 id="mops-activity">Activity</h2>
          <span className="mops__count">{`${activity.length} ${activity.length === 1 ? "event" : "events"}`}</span>
        </div>
        <ol className="mops__timeline">
          {activity.map((a) => (
            <li key={a.id}>
              <span className="mops__tl-icon" aria-hidden>
                <Icon icon={a.icon} size={15} />
              </span>
              <span className="mops__tl-title">
                {a.onClick ? (
                  <button type="button" className="mops__link" onClick={a.onClick}>
                    {a.title}
                  </button>
                ) : (
                  a.title
                )}
              </span>
              {a.state ? <Badge tone={a.tone}>{a.state}</Badge> : <span />}
              <time className="mops__tl-time">{new Date(a.at * 1000).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</time>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
