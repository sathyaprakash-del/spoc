import { useState, type ReactNode } from "react";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/text-field";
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
  const [manageTab, setManageTab] = useState("lifecycle");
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
              Actual Media worker history and local publication receipts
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
  return (
    <div className="view report">
      <header className="view__head">
        <div>
          <h1>Manage</h1>
          <p className="muted small">
            Saved Media definition, readiness, programming-head review and local
            output
          </p>
        </div>
      </header>
      <StatTabs
        label="Media management"
        panelId="media-manage-category"
        value={manageTab}
        onChange={setManageTab}
        items={[
          {
            id: "lifecycle",
            label: "Lifecycle",
            value: published.length
              ? "Published locally"
              : complete
                ? "Tested"
                : "Draft",
          },
          {
            id: "readiness",
            label: "Readiness",
            value: `${readiness.filter((r) => r.ready).length}/${readiness.length}`,
          },
          { id: "owner", label: "Owner", value: draft.owner },
          {
            id: "history",
            label: "History",
            value: String(jobs.length + proposals.length),
          },
        ]}
      />
      <section id="media-manage-category" role="tabpanel">
        {manageTab === "lifecycle" ? (
          <>
            <Card>
              <CardHeader title="What to do next" />
              <CardContent>
                <p>
                  {!hasDataset
                    ? "Register the existing dataset in Data."
                    : !complete
                      ? "Save, validate and run the Media template."
                      : "Review GO channels, request programming-head approval, then write the exact approved local package."}
                </p>
                <Button variant="secondary" size="sm" onClick={onDesign}>
                  Edit the spec
                </Button>{" "}
                <Button variant="secondary" size="sm" onClick={onRun} disabled={runDisabled}>
                  Start a test run
                </Button>
              </CardContent>
            </Card>
            {children}
          </>
        ) : manageTab === "readiness" ? (
          <Card>
            <CardHeader title="Readiness checks" />
            <CardContent>
              <ul>
                {readiness.map((r) => (
                  <li key={r.label}>
                    {r.ready ? "✓" : "○"} {r.label}
                  </li>
                ))}
              </ul>
              <p className="muted small">
                API validation and exact-digest approval remain authoritative at
                execution and publication.
              </p>
              <Button size="sm" onClick={onDesign}>
                Fix in Design
              </Button>
            </CardContent>
          </Card>
        ) : manageTab === "owner" ? (
          <Card>
            <CardHeader title="Owner and settings" />
            <CardContent>
              <TextField label="Author" value={draft.owner} readOnly />
              <dl className="report__facts">
                <dt>Cadence</dt>
                <dd>On demand</dd>
                <dt>Target</dt>
                <dd>Approved local outbox only</dd>
                <dt>Approver</dt>
                <dd>{draft.body.setup?.approver ?? "Programming head"}</dd>
                <dt>Version</dt>
                <dd>Saved revision {draft.revision}</dd>
              </dl>
              <Button variant="secondary" size="sm" onClick={onDesign}>
                Edit the spec
              </Button>
            </CardContent>
          </Card>
        ) : (
          <Card>
            <CardHeader title="Persisted history" />
            <CardContent>
              <p>
                Draft revision {draft.revision} saved{" "}
                {new Date(draft.updated * 1000).toLocaleString()}.
              </p>
              {jobs.map((j) => (
                <p key={j.id}>
                  Run revision {j.body.revision}: {j.state} ·{" "}
                  {new Date(j.updated * 1000).toLocaleString()}
                </p>
              ))}
              {proposals.map((p) => (
                <p key={p.id}>
                  Proposal revision {p.body.revision}: {p.state} ·{" "}
                  {new Date(p.updated * 1000).toLocaleString()}
                </p>
              ))}
            </CardContent>
          </Card>
        )}
      </section>
    </div>
  );
}
