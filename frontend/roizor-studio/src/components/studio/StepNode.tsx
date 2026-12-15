/*
 * A step on the canvas, and the header above each stage column. Built from affectUI's Card and Badge.
 */
import { fmtMs } from "@/lib/useTestRuns";
import { AlertIcon, ArrowDownToLineIcon, ArrowUpFromLineIcon, CircleCheckIcon, CircleDashedIcon, CircleXIcon, DatabaseIcon, MinusIcon, RefreshCwIcon, ShieldCheckIcon, SkipIcon, SparklesIcon } from "@/lib/icons";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader } from "@/components/ui/card";
import { blockTypes } from "@/data/studio-mock";
import { kindLabel, kindTone } from "@/lib/flow";
import { Icon } from "./Icon";
import { displayTitle } from "@/lib/blockInfo";

/**
 * A block's icon on a soft tile in its kind's colour: an icon-only affectUI Badge, so the pastel comes from
 * affectUI's own tones. Used on the canvas cards and in the library.
 */
export function KindTile({ type, small }: { type: string; small?: boolean }) {
  const def = blockTypes[type];
  return <Badge tone={kindTone[def?.kind ?? "automated"]} size="md" icon={def?.icon ?? DatabaseIcon} className={small ? "kind-tile kind-tile--sm" : "kind-tile"} aria-hidden />;
}

/** Stage heading: a round count Badge, the name and how many steps */
export function StageHeader({ number, title, steps }: { number: number; title: string; steps: number }) {
  return (
    <header className="stage__head">
      <Badge count={number} size="md" />
      <h3 className="stage__title">{title}</h3>
      <Badge>{steps === 1 ? "1 step" : `${steps} steps`}</Badge>
    </header>
  );
}

/** Where a step is in a test run */
export type RunState = "running" | "done" | "skipped" | "failed";

export type StepNodeProps = {
  type: string;
  title: string;
  description: string;
  /** Its settings as one mono line in the footer */
  summary?: string;
  /** What still has to be set – the first shows in the footer */
  needs?: string[];
  /** A required setting is empty (not just a missing connection) */
  unset?: boolean;
  off?: boolean;
  selected?: boolean;
  /** Set while a test run runs, and after it */
  run?: RunState;
  /** How long it took in that run, in ms */
  runMs?: number;
  /** Called by the title button and by the "Set: …" button */
  onSelect?: () => void;
  /** Nothing leads into it but it leads on: where the flow starts */
  start?: boolean;
};

/** A step's status, as its card and its properties show it */
export function StepStatus({ needs = [], unset, off, kind, run, runMs }: { needs?: string[]; unset?: boolean; off?: boolean; kind?: string; run?: RunState; runMs?: number }) {
  if (run === "running") return <Badge tone="info" dot>Running…</Badge>;
  if (run === "failed") return <Badge dot className="status-failed">Failed</Badge>;
  if (run === "done") return <Badge tone="success" dot>{runMs != null ? `Done · ${fmtMs(runMs)}` : "Done"}</Badge>;
  if (run === "skipped") return <Badge dot className="status-skipped">Skipped</Badge>;
  if (off) return <Badge>Off</Badge>;
  if (unset) return <Badge tone="danger">Not configured</Badge>;
  if (needs.length) return <Badge tone="warning">Not connected</Badge>;
  if (kind === "exception") return <Badge tone="danger">On failure</Badge>;
  return <Badge>Ready</Badge>;
}

/** The status as a ribbon pinned to the card's top-right corner: a coloured tag, with the run time once it ran */
export function StepRibbon({ needs = [], unset, off, kind, run, runMs }: { needs?: string[]; unset?: boolean; off?: boolean; kind?: string; run?: RunState; runMs?: number }) {
  const [tone, text, icon] =
    run === "running" ? ["running", "Running", RefreshCwIcon]
    : run === "failed" ? ["failed", "Failed", CircleXIcon]
    : run === "done" ? ["done", runMs != null ? `Done · ${fmtMs(runMs)}` : "Done", CircleCheckIcon]
    : run === "skipped" ? ["skipped", "Skipped", SkipIcon]
    : off ? ["off", "Off", MinusIcon]
    : unset ? ["failed", "Not configured", AlertIcon]
    : needs.length ? ["warn", "Not connected", AlertIcon]
    : kind === "exception" ? ["failed", "On failure", AlertIcon]
    : ["ready", "Ready", CircleDashedIcon];
  return (
    <span className="step__ribbon" data-tone={tone} role="status">
      <span className="step__ribbon-icon" aria-hidden><Icon icon={icon} size={10} /></span>
      {text}
    </span>
  );
}

const tables = (n: number) => (n === 1 ? "1 table" : `${n} tables`);

/** The step's inputs at a glance: how many tables it reads and writes (hover for their names) and its key setting */
function StepIO({ io, start }: { io: NonNullable<(typeof blockTypes)[string]["io"]>; start?: boolean }) {
  return (
    <div className="step__io">
      <span className="step__io-item" title={io.reads.length ? `Reads:\n${io.reads.join("\n")}` : start ? "The first step: the flow starts here" : "Works on what the steps before it hand on"}>
        <Icon icon={ArrowDownToLineIcon} size={14} />
        {io.reads.length ? `Reads ${tables(io.reads.length)}` : start ? "Starts the flow" : "Uses earlier steps"}
      </span>
      <span className="step__io-item" title={io.writes.length ? `Writes:\n${io.writes.join("\n")}` : "Hands its result to the next step"}>
        <Icon icon={ArrowUpFromLineIcon} size={14} />
        {io.writes.length ? `Writes ${tables(io.writes.length)}` : "Hands results on"}
      </span>
      {io.model != null ? (
        <span className="step__io-tag" data-kind="ai" title={`May ask a model${io.model === true ? "" : `, at most ${io.model} calls a run`}; falls back to rules when none is configured`}>
          <Icon icon={SparklesIcon} size={13} />
          {io.model === true ? "AI" : `AI ≤${io.model}`}
        </span>
      ) : io.approval ? (
        <span className="step__io-tag" data-kind="approval" title="Waits for a person to approve">
          <Icon icon={ShieldCheckIcon} size={13} />
          Sign-off
        </span>
      ) : null}
    </div>
  );
}

/**
 * One step on the canvas. In the white section: the icon, the title with its kind under it, and the status as a
 * ribbon in the top-right corner; then what it does, on two lines. On the tray under it: what still has to be set,
 * or the step's inputs (what it reads and writes, and its key setting). The tray is always there, so every card is
 * the same height and nothing jumps when its status changes or a run finishes.
 */
export function StepNode({ type, title, description, summary, needs = [], unset, off, selected, run, runMs, onSelect, start }: StepNodeProps) {
  const def = blockTypes[type];
  const kind = def?.kind ?? "automated";
  const label = `${kindLabel[kind]}: ${displayTitle(title)}${needs.length ? " – needs input" : ""}`;
  return (
    <div className="step" data-off={off || undefined} data-run={run}>
      <Card interactive selected={selected} as="article">
        <StepRibbon needs={needs} unset={unset} off={off} kind={kind} run={run} runMs={runMs} />
        <CardHeader
          icon={<KindTile type={type} />}
          title={
            <button type="button" aria-pressed={selected} aria-label={label} title={displayTitle(title)} onClick={onSelect}>
              {displayTitle(title)}
            </button>
          }
          description={kindLabel[kind]}
          titleAs="h4"
        />
        {description && (
          <CardContent className="step__task">
            <span title={description}>{description}</span>
          </CardContent>
        )}
        {(needs.length > 0 || def?.io || summary) && (
          <CardFooter className="step__foot">
            {needs.length > 0 ? (
              <Button variant="secondary" size="sm" icon={<Icon icon={AlertIcon} />} onClick={onSelect} data-no-drag>
                {needs[0]}
              </Button>
            ) : def?.io ? (
              <StepIO io={def.io} start={start} />
            ) : (
              <code className="step__summary" title={summary}>{summary}</code>
            )}
          </CardFooter>
        )}
      </Card>
    </div>
  );
}
