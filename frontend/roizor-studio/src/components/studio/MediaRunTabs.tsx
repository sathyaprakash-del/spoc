/*
 * The Payload, Triggers, Errors and Timeline tabs of the run panel for a real Media run. Each one leads with
 * label–value facts, then the detail (request JSON, notes, a bar per step).
 */
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CodeBlock } from "@/components/ui/code-block";
import { EmptyState } from "@/components/ui/empty-state";
import { Spinner } from "@/components/ui/spinner";
import { AlertIcon, ArrowRightIcon, ChevronRightIcon, CircleCheckIcon, ClockIcon, CircleXIcon, ShieldQuestionIcon, ZapIcon } from "@/lib/icons";
import type { MediaEvent } from "@/lib/mediaApi";
import { Icon } from "./Icon";

export type Fact = { label: string; value: ReactNode; mono?: boolean };

export function RunFacts({ rows }: { rows: Fact[] }) {
  return (
    <dl className="mrt-facts">
      {rows.map((r) => (
        <div key={r.label}>
          <dt>{r.label}</dt>
          <dd className={r.mono ? "mono" : undefined}>{r.value}</dd>
        </div>
      ))}
    </dl>
  );
}

const fmt = (s: number) => (s < 1 ? `${Math.round(s * 1000)} ms` : `${s.toFixed(2)} s`);

export function RunPayloadTab({ facts, request }: { facts: Fact[]; request: object }) {
  return (
    <div className="mrt">
      <RunFacts rows={facts} />
      <details className="mrt-more">
        <summary>
          <Icon icon={ChevronRightIcon} className="mrt-more__chev" />
          Request sent to the worker
        </summary>
        <CodeBlock code={JSON.stringify(request, null, 2)} language="json" copyable />
      </details>
    </div>
  );
}

export function RunTriggersTab({ facts }: { facts: Fact[] }) {
  return (
    <div className="mrt">
      <div className="mrt-row">
        <span className="mrt-row__icon"><Icon icon={ZapIcon} /></span>
        <span className="mrt-row__text">
          <strong>On demand</strong>
          <span className="muted small">Starts when you press Test run. There is no schedule.</span>
        </span>
        <Badge tone="info" dot>Manual</Badge>
      </div>
      <RunFacts rows={facts} />
    </div>
  );
}

export function RunErrorsTab({ error, runLabel, onReport }: { error?: string; runLabel: string; onReport?: () => void }) {
  return (
    <div className="mrt">
      {error ? (
        <div className="mrt-row" data-tone="danger" role="alert">
          <span className="mrt-row__icon"><Icon icon={CircleXIcon} /></span>
          <span className="mrt-row__text">
            <strong>{`The worker stopped · ${runLabel}`}</strong>
            <span className="small mrt-row__msg">{error}</span>
          </span>
          <Badge tone="danger">Error</Badge>
        </div>
      ) : (
        <div className="mrt-row" data-tone="ok">
          <span className="mrt-row__icon"><Icon icon={CircleCheckIcon} /></span>
          <span className="mrt-row__text">
            <strong>No worker errors</strong>
            <span className="muted small">{runLabel}</span>
          </span>
          <Badge tone="success" dot>Clean</Badge>
        </div>
      )}
      <div className="mrt-row">
        <span className="mrt-row__icon"><Icon icon={ShieldQuestionIcon} /></span>
        <span className="mrt-row__text">
          <strong>NO-GO and unclear rights</strong>
          <span className="muted small">These are business outcomes, not run failures. The report lists them.</span>
        </span>
        {onReport && (
          <Button variant="secondary" size="sm" icon={<Icon icon={ArrowRightIcon} />} onClick={onReport}>
            Open report
          </Button>
        )}
      </div>
    </div>
  );
}

type Bar = { id: string; start: number; secs?: number; status: string };

export function RunTimelineTab({ events, titleOf, onShowStep }: { events: MediaEvent[]; titleOf: (id: string) => string; onShowStep: (id: string) => void }) {
  const bars: Bar[] = [];
  const t0 = events[0]?.at ?? 0;
  for (const { at, body } of events) {
    if (body.kind === "step_started" && !bars.some((b) => b.id === body.step)) bars.push({ id: body.step, start: at - t0, status: "running" });
    if (body.kind === "step_finished") {
      const b = bars.find((x) => x.id === body.step) ?? (bars.push({ id: body.step, start: at - t0, status: "" }), bars[bars.length - 1]);
      b.status = body.status ?? "ok";
      b.secs = body.seconds ?? Math.max(0, at - t0 - b.start);
    }
  }
  if (!bars.length) return <EmptyState bare icon={ClockIcon} title="No steps yet" text="Start a test run to see how long each step takes." />;
  const end = Math.max(0.001, ...bars.map((b) => b.start + (b.secs ?? 0)));
  const slowest = bars.reduce((m, b) => ((b.secs ?? 0) > (m.secs ?? 0) ? b : m), bars[0]);
  return (
    <div className="mrt">
      <RunFacts
        rows={[
          { label: "Steps", value: `${bars.filter((b) => b.status !== "running").length} of ${bars.length}` },
          { label: "Total", value: fmt(end) },
          { label: "Slowest", value: slowest.secs != null ? `${titleOf(slowest.id)} · ${fmt(slowest.secs)}` : "–" },
        ]}
      />
      <div className="timeline mrt-timeline" role="table" aria-label="Time spent in each step">
        {bars.map((b) => (
          <div key={b.id} className="timeline__row" role="row" data-status={b.status === "ok" ? "done" : b.status}>
            <span className="timeline__label" role="cell">
              {b.status === "running" ? (
                <Spinner size={14} label="Running" />
              ) : (
                <Icon icon={b.status === "ok" ? CircleCheckIcon : b.status === "failed" ? AlertIcon : ClockIcon} className={b.status === "ok" ? "runs__ok" : b.status === "failed" ? "runs__err" : "runs__skip"} />
              )}
              <button type="button" className="timeline__name mrt-link" onClick={() => onShowStep(b.id)} title="Show this step on the canvas">
                {titleOf(b.id)}
              </button>
            </span>
            <span className="timeline__track" role="cell">
              <span
                className="timeline__bar"
                data-slowest={b === slowest || undefined}
                style={{ left: `${(b.start / end) * 100}%`, width: b.secs != null ? `max(4px, ${(b.secs / end) * 100}%)` : "24px" }}
              />
            </span>
            <span className="muted small mono timeline__ms" role="cell">
              {b.secs != null ? fmt(b.secs) : "Running…"}
            </span>
          </div>
        ))}
        <div className="timeline__row timeline__axis" aria-hidden>
          <span />
          <span className="timeline__ticks">
            <span>0 s</span>
            <span>{fmt(end / 2)}</span>
            <span>{fmt(end)}</span>
          </span>
          <span />
        </div>
      </div>
    </div>
  );
}
