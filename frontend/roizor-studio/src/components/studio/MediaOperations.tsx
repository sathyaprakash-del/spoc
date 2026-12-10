import { useState, type ReactNode } from "react";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Icon } from "./Icon";
import { ArrowRightIcon, CircleCheckIcon, CircleDashedIcon, FlaskConicalIcon, PackageCheckIcon, PencilIcon, PlayIcon, SaveIcon, UserCheckIcon } from "@/lib/icons";

const cap = (t?: string) => (t ? t.charAt(0).toUpperCase() + t.slice(1) : "");
import { StatTabs, SectionLabel, TrendChart } from "./Dashboard";
import type { MediaObject, MediaEvent } from "@/lib/mediaApi";

/** Shared Metrics Dashboard cards used by the starter's Runs and Manage screens. */
export function MediaOperations({
  mode,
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
  onManage,
}: {
  mode: "runs" | "manage";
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
  onManage: () => void;
}) {
  const [runsTab, setRunsTab] = useState("tests");
  const published = proposals.filter((p) => p.state === "published");
  const finished = jobs.filter((j) => j.state === "complete");
  const time = events.filter((e) => e.body.kind === "step_finished");
  const readiness = [
    {
      label: "Use-case definition saved",
      ready: !!draft.body.setup?.goal && !!draft.body.setup?.decision,
    },
    {
      label: "Media subjects confirmed",
      ready: (draft.body.setup?.subjects?.length ?? 0) > 0,
    },
    { label: "Dataset registered", ready: hasDataset },
    { label: "Current flow validated", ready: validated },
    { label: "Completed backend run", ready: complete },
    {
      label: "Programming-head approval",
      ready: proposals.some(
        (p) => p.body.spec_id === draft.id && p.body.revision === draft.revision &&
          p.body.run_id === currentRunId &&
          (p.state === "published" || (p.state === "approved" && p.body.expires > Date.now() / 1000)),
      ),
    },
  ];
  if (mode === "runs")
    return (
      <div className="view report">
        <header className="view__head">
          <div>
            <h1>Runs</h1>
            <p className="muted small">
              Every test run of this flow, step by step. Open one to see its report.
            </p>
          </div>
          <Button size="sm" onClick={onRun} disabled={runDisabled}>
            Start test run
          </Button>
        </header>
        <StatTabs
          label="Media run categories"
          panelId="media-run-category"
          value={runsTab}
          onChange={setRunsTab}
          items={[
            {
              id: "tests",
              label: "Test runs",
              value: String(jobs.length),
              note: "Persisted worker jobs",
            },
            {
              id: "sandbox",
              label: "Sandbox runs",
              value: String(finished.length),
              note: "Completed dry runs; no launch writes",
            },
            {
              id: "live",
              label: "Live runs",
              value: String(published.length),
              note: "Published local packages; no external scheduler",
            },
          ]}
        />
        <section id="media-run-category" role="tabpanel">
          {runsTab === "tests" ? (
            children
          ) : runsTab === "sandbox" ? (
            <Card>
              <CardHeader title="Completed sandbox runs" />
              <CardContent>
                {finished.length ? (
                  finished.map((j) => (
                    <p key={j.id}>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => onReport(j.id)}
                      >
                        Revision {j.body.revision} ·{" "}
                        {new Date(j.updated * 1000).toLocaleString()}
                      </Button>
                    </p>
                  ))
                ) : (
                  <p>No completed dry runs yet.</p>
                )}
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardHeader title="Published local packages" />
              <CardContent>
                <p>
                  Media runs on demand. These are approved local package
                  receipts, not externally scheduled streaming runs.
                </p>
                {published.length ? (
                  published.map((p) => (
                    <p key={p.id}>
                      {p.body.receipt.path} ·{" "}
                      {Object.keys(p.body.receipt.files).length} files
                    </p>
                  ))
                ) : (
                  <p>No approved package has been published yet.</p>
                )}
                <Button variant="secondary" size="sm" onClick={onManage}>
                  Go to Manage
                </Button>
              </CardContent>
            </Card>
          )}
        </section>
        {time.length > 0 && (
          <section className="report__section">
            <SectionLabel id="media-runtime-label">
              Where the time goes
            </SectionLabel>
            <Card>
              <CardHeader title="Actual step duration" />
              <CardContent>
                <TrendChart
                  name="Seconds"
                  series={time.map((e) => e.body.seconds ?? 0)}
                  labels={time.map((e) => e.body.step)}
                  fmt={(v) => `${v.toFixed(2)} s`}
                  type="bars"
                />
              </CardContent>
            </Card>
          </section>
        )}
      </div>
    );
  // Manage: one page – what state the use case is in, what's left before launch, the approvals, and what happened
  const done = readiness.filter((r) => r.ready).length;
  const lifecycle = published.length ? "Launched locally" : complete ? "Tested" : "Draft";
  const next = !hasDataset
    ? { text: "Register the dataset in Data, then run the flow.", label: "Open the flow", icon: PencilIcon, onClick: onDesign, disabled: false }
    : !validated
      ? { text: "Validate the flow in Design before running it.", label: "Open the flow", icon: PencilIcon, onClick: onDesign, disabled: false }
      : !complete
        ? { text: "Run the flow to produce the launch report.", label: "Start a test run", icon: PlayIcon, onClick: onRun, disabled: runDisabled }
        : !readiness[5].ready && currentRunId
          ? { text: "Review the report and request the programming head's approval.", label: "Open the report", icon: ArrowRightIcon, onClick: () => onReport(currentRunId), disabled: false }
          : { text: "Approved: write the launch package from the approval below.", label: "", icon: PlayIcon, onClick: () => {}, disabled: true };
  const fixes: (() => void)[] = [onDesign, onDesign, onDesign, onDesign, onRun, () => currentRunId && onReport(currentRunId)];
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
          <p className="mops__eyebrow">Manage</p>
          <div className="mops__title-row">
            <h1>Archive to FAST channel</h1>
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
                    <button type="button" className="mops__link" onClick={fixes[i]}>
                      {i === 4 ? "Run now" : i === 5 ? "Open report" : "Fix in Design"}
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
            <div><dt>Approver</dt><dd>{draft.body.setup?.approver ?? "Programming head"}</dd></div>
            <div><dt>Runs</dt><dd>On demand</dd></div>
            <div><dt>Output</dt><dd>Approved local package</dd></div>
            <div><dt>Revision</dt><dd>{`Saved revision ${draft.revision}`}</dd></div>
            <div><dt>Last saved</dt><dd>{new Date(draft.updated * 1000).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</dd></div>
          </dl>
        </section>
      </div>

      {children}

      <section className="mops__card" aria-labelledby="mops-activity">
        <div className="mops__card-head">
          <h2 id="mops-activity">Activity</h2>
          <span className="mops__count">{`${activity.length} events`}</span>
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
