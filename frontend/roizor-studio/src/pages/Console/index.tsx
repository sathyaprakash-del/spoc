/*
 * The Decision Console: statement 7's use case on real data.
 *
 * Everything here comes from the Python backend (`make api`, demo/api/server.py), which runs the real blocks
 * through usecase/usecase.yaml. Nothing on this page is mock data. Six tabs:
 *   Opportunities – each trending theme, its forecast and the go or no-go
 *   Rights        – every title and territory in the rights queue, with the clause behind each decision
 *   Schedule      – a go channel's 7-day schedule
 *   Pipeline      – the blocks of the last run, step by step
 *   Scorecard     – the statement's pass test against the answer key
 *   Approve       – the programming head's approval, then the launch request files in the outbox
 */
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Select } from "@/components/ui/select";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Separator } from "@/components/ui/separator";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { TextField } from "@/components/ui/text-field";
import { place } from "@/components/studio/MediaReport";
import { Icon } from "@/components/studio/Icon";
import { Loading } from "@/components/studio/Loading";
import { IconRail } from "@/components/studio/IconRail";
import { Logo } from "@/components/studio/Logo";
import {
  api,
  useLoad,
  type Approval,
  type Opportunity,
  type RightsItem,
  type RightsLabel,
  type RunSaved,
  type RunView,
  type ScheduleView,
  type Scorecard,
} from "@/lib/api";
import { AlertIcon, CheckIcon, CircleCheckIcon, CircleXIcon, PlayIcon, RocketIcon, ShieldCheckIcon } from "@/lib/icons";
import { navigate } from "@/lib/router";
import { useRailOpen } from "@/lib/rail";
import { WalkthroughView } from "./Walkthrough";

type Tab = "walkthrough" | "opportunities" | "rights" | "schedule" | "pipeline" | "scorecard" | "approve" | "history";

const TABS: { value: Tab; label: string }[] = [
  { value: "walkthrough", label: "Walkthrough" },
  { value: "opportunities", label: "Opportunities" },
  { value: "rights", label: "Rights" },
  { value: "schedule", label: "Schedule" },
  { value: "pipeline", label: "Pipeline" },
  { value: "scorecard", label: "Scorecard" },
  { value: "approve", label: "Approve" },
  { value: "history", label: "History" },
];

const money = (n: number) => `₹${Math.round(n).toLocaleString("en-IN")}`;
const LABEL_TONE: Record<RightsLabel, BadgeTone> = { cleared: "success", not_cleared: "danger", unclear: "warning" };
const LABEL_TEXT: Record<RightsLabel, string> = { cleared: "Cleared", not_cleared: "Not cleared", unclear: "Unclear" };
const STEP_TONE: Record<string, BadgeTone> = { ok: "success", pending: "warning", failed: "danger", denied: "danger", skipped: "neutral" };

function Problem({ error }: { error: string }) {
  return (
    <EmptyState
      icon={<Icon icon={AlertIcon} size={20} />}
      title="The backend didn't answer"
      text={`${error}. Start it with “make api” in the repo, then reload.`}
    />
  );
}

/* ---------------------------------------------------------------- Opportunities */

/** The backend's reason, in plain words: "revenue 237,297 beats cost 139,740 (x1.70) and the schedule works" reads
 *  as "Earns 1.70× its cost, and the full week is scheduled" */
function plainReason(reason: string, ratio: number, go: boolean) {
  if (go && /beats cost/.test(reason)) return `Earns ${ratio.toFixed(2)}× its cost, and the full week is scheduled.`;
  if (/no complete seven-day schedule/i.test(reason)) return "Held back: its cleared titles don't fill a full seven-day week.";
  const t = reason.replace(/_/g, " ").trim();
  return t ? t.charAt(0).toUpperCase() + t.slice(1) : "";
}

function Opportunities({ dataset, onSchedule }: { dataset: string; onSchedule: (channelId: string) => void }) {
  const { data, error, loading } = useLoad(() => api.opportunities(dataset), [dataset]);
  if (error) return <Problem error={error} />;
  if (loading || !data) return <Loading kind="cards" label="Loading the themes…" />;
  const go = data.filter((o) => o.decision === "go").length;
  return (
    <div className="cons__stack">
      <p className="muted small">{`${data.length} trending themes: ${go} to launch, ${data.length - go} held back. Revenue and cost are INR for the launch week.`}</p>
      <div className="cons__grid">
        {data.map((o) => (
          <OpportunityCard key={o.channelId} o={o} onSchedule={() => onSchedule(o.channelId)} />
        ))}
      </div>
    </div>
  );
}

function OpportunityCard({ o, onSchedule }: { o: Opportunity; onSchedule: () => void }) {
  const ratio = o.cost > 0 ? o.revenue / o.cost : 0;
  const width = Math.min(100, (Math.min(o.revenue, o.cost) / Math.max(o.revenue, o.cost, 1)) * 100);
  return (
    <Card>
      <CardHeader
        title={o.theme}
        description={`${place(o.territory)} · ${o.genres.join(", ")} · ${o.years[0]}–${o.years[1]}`}
        action={<Badge tone={o.decision === "go" ? "success" : "danger"} icon={o.decision === "go" ? CircleCheckIcon : CircleXIcon}>{o.decision === "go" ? "Go" : "No go"}</Badge>}
      />
      <CardContent>
        <dl className="cons__facts">
          <div><dt>Trend uplift</dt><dd>{`${o.uplift.toFixed(2)}×`}</dd></div>
          <div><dt>Cleared titles</dt><dd>{o.titles}</dd></div>
          <div><dt>Hours of slots</dt><dd>{o.slotHours.toFixed(1)}</dd></div>
          <div><dt>Revenue ÷ cost</dt><dd>{ratio.toFixed(2)}</dd></div>
        </dl>
        <div className="cons__bars" role="img" aria-label={`Revenue ${money(o.revenue)}, cost ${money(o.cost)}`}>
          <span className="cons__bar-label">Revenue</span>
          <span className="cons__bar-track"><span className="cons__bar cons__bar--rev" style={{ width: `${o.revenue >= o.cost ? 100 : width}%` }} /></span>
          <span className="cons__bar-value">{money(o.revenue)}</span>
          <span className="cons__bar-label">Cost</span>
          <span className="cons__bar-track"><span className="cons__bar cons__bar--cost" style={{ width: `${o.cost >= o.revenue ? 100 : width}%` }} /></span>
          <span className="cons__bar-value">{money(o.cost)}</span>
        </div>
        <p className="small muted">{plainReason(o.reason, ratio, o.decision === "go")}</p>
        {o.events.length > 0 && <p className="small muted">{`Because of event ${o.events.join(", ")}`}</p>}
        {o.skipped.length > 0 && <p className="small muted">{`Missing from the catalogue, skipped: ${o.skipped.map((x) => x.replace(" (missing from the catalogue)", "")).slice(0, 2).join("; ")}${o.skipped.length > 2 ? ` and ${o.skipped.length - 2} more` : ""}`}</p>}
        {o.scheduleOk && (
          <Button variant="secondary" size="sm" onClick={onSchedule}>
            View the schedule
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

/* ---------------------------------------------------------------- Rights */

function Rights({ dataset }: { dataset: string }) {
  const [label, setLabel] = useState<"all" | RightsLabel>("all");
  const [territory, setTerritory] = useState("");
  const [text, setText] = useState("");
  const [limit, setLimit] = useState(40);
  const [open, setOpen] = useState<string | null>(null);
  const { data, error, loading } = useLoad(
    () => api.rights(dataset, { label: label === "all" ? undefined : label, territory: territory || undefined, q: text || undefined, limit }),
    [dataset, label, territory, text, limit],
  );
  const counts = data?.counts ?? {};
  const total = (counts.cleared ?? 0) + (counts.not_cleared ?? 0) + (counts.unclear ?? 0);
  if (error) return <Problem error={error} />;
  return (
    <div className="cons__stack">
      <div className="cons__filters">
        <SegmentedControl
          size="sm"
          aria-label="Decision"
          value={label}
          onChange={(v) => {
            setLabel(v);
            setLimit(40);
          }}
          options={[
            { value: "all", label: "All", count: total },
            { value: "cleared", label: "Cleared", count: counts.cleared ?? 0 },
            { value: "not_cleared", label: "Not cleared", count: counts.not_cleared ?? 0 },
            { value: "unclear", label: "Unclear", count: counts.unclear ?? 0 },
          ]}
        />
        <Select
          size="sm"
          aria-label="Territory"
          placeholder="All territories"
          value={territory}
          onChange={(v) => {
            setTerritory(v);
            setLimit(40);
          }}
          options={[{ value: "", label: "All territories" }, ...(data?.territories ?? []).map((t) => ({ value: t, label: place(t) })).sort((a, b) => a.label.localeCompare(b.label))]}
        />
        <TextField size="sm" aria-label="Search" placeholder="Title id or reason" value={text} onChange={(e) => setText(e.target.value)} />
      </div>
      {loading && !data ? (
        <Loading kind="table" cols={5} rows={8} label="Loading the rights queue…" />
      ) : (
        <>
          <div className="cons__table" role="table" aria-label="Rights decisions">
            <div className="cons__row cons__row--head" role="row">
              <span role="columnheader">Title</span>
              <span role="columnheader">Territory</span>
              <span role="columnheader">Decision</span>
              <span role="columnheader">Why</span>
            </div>
            {(data?.items ?? []).map((r) => (
              <RightsRow key={`${r.titleId}|${r.territory}`} r={r} open={open === `${r.titleId}|${r.territory}`} onToggle={() => setOpen(open === `${r.titleId}|${r.territory}` ? null : `${r.titleId}|${r.territory}`)} />
            ))}
          </div>
          <p className="small muted">{`Showing ${data?.items.length ?? 0} of ${data?.total ?? 0}`}</p>
          {data && data.items.length < data.total && (
            <Button variant="secondary" size="sm" onClick={() => setLimit(limit + 40)}>
              Show more
            </Button>
          )}
        </>
      )}
    </div>
  );
}

function RightsRow({ r, open, onToggle }: { r: RightsItem; open: boolean; onToggle: () => void }) {
  const what = r.series ? `Episode ${r.episode} of ${r.series}` : "Film";
  return (
    <div className="cons__rowgroup" role="rowgroup">
      <button type="button" className="cons__row cons__row--btn" role="row" aria-expanded={open} onClick={onToggle}>
        <span role="cell"><strong>{r.titleId}</strong><span className="muted small">{` ${what}, ${r.year}`}</span></span>
        <span role="cell">{place(r.territory)}</span>
        <span role="cell"><Badge tone={LABEL_TONE[r.rights]}>{LABEL_TEXT[r.rights]}</Badge></span>
        <span role="cell" className="small muted">{r.reason}</span>
      </button>
      {open && (
        <div className="cons__detail">
          <p className="small"><span className="muted">Synopsis: </span>{r.synopsis}</p>
          <p className="small"><span className="muted">Clauses cited: </span>{r.clauseRefs.length ? r.clauseRefs.join(", ") : "none: no contract grants FAST here"}</p>
          {r.evidence.filter((e) => e.quote).map((e, i) => (
            <blockquote key={i} className="cons__quote small">{e.quote}</blockquote>
          ))}
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- Schedule */

const dayOf = (ts: string) => ts.slice(0, 10);
const timeOf = (ts: string) => ts.slice(11, 16);

function Schedule({ dataset, channels, channel, onChannel }: { dataset: string; channels: Opportunity[]; channel: string; onChannel: (id: string) => void }) {
  const ok = channels.filter((c) => c.scheduleOk);
  const { data, error, loading } = useLoad<ScheduleView | null>(() => (channel ? api.schedule(dataset, channel) : Promise.resolve(null)), [dataset, channel]);
  const days = useMemo(() => [...new Set((data?.slots ?? []).map((s) => dayOf(s.start)))], [data]);
  const [day, setDay] = useState("");
  useEffect(() => setDay(days[0] ?? ""), [days]);
  if (!ok.length) return <EmptyState title="No channel has a schedule" text="A channel needs at least 24 hours of cleared titles before it can be scheduled." />;
  return (
    <div className="cons__stack">
      <div className="cons__filters">
        <Select
          size="sm"
          aria-label="Channel"
          placeholder="Choose a channel"
          value={channel}
          onChange={onChannel}
          options={ok.map((c) => ({ value: c.channelId, label: `${c.theme} · ${place(c.territory)}` }))}
        />
      </div>
      {error ? (
        <Problem error={error} />
      ) : loading || !data ? (
        <Loading kind="table" cols={5} rows={10} label="Loading the schedule…" />
      ) : data.slots.length === 0 ? (
        <EmptyState title="No schedule" text={data.reason || "Pick a channel."} />
      ) : (
        <>
          <SegmentedControl size="sm" aria-label="Day" value={day} onChange={setDay} options={days.map((d, i) => ({ value: d, label: `Day ${i + 1}`, ariaLabel: d }))} />
          <p className="muted small">{`${day}: ${data.slots.filter((s) => dayOf(s.start) === day).length} slots, continuous, local time. Ad time that day: ${Math.round(data.slots.filter((s) => dayOf(s.start) === day).reduce((t, s) => t + s.adMinutes, 0))} min of ${data.slots.filter((s) => dayOf(s.start) === day).length} slots (ad_minutes_per_hour × started hours of each title).`}</p>
          <p className="muted small">Illustrative allocation: each slot's ad minutes are spread through the slot. The official schedule has title and time rows only, no ad rows.</p>
          <div className="cons__table" role="table" aria-label="Schedule">
            <div className="cons__row cons__row--sched cons__row--head" role="row">
              <span>Start</span><span>End</span><span>Title</span><span>What</span><span>Minutes</span>
            </div>
            {data.slots.filter((s) => dayOf(s.start) === day).map((s, i) => (
              <div key={i} className="cons__row cons__row--sched" role="row">
                <span>{timeOf(s.start)}</span>
                <span>{dayOf(s.end) === day ? timeOf(s.end) : `${timeOf(s.end)} (next day)`}</span>
                <span><strong>{s.titleId}</strong></span>
                <span className="muted small">{s.series ? `Episode ${s.episode} of ${s.series}` : "Film"}</span>
                <span>{s.minutes}</span>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- Pipeline */

/** Every run the API saved, newest first: it is still here after a refresh or a restart */
function History({ current }: { current: string }) {
  const h = useLoad<RunSaved[]>(() => api.history(), [current]);
  if (h.error) return <Problem error={h.error} />;
  if (h.loading) return <Loading kind="table" cols={6} label="Loading saved runs…" />;
  const rows = h.data ?? [];
  if (!rows.length) return <p className="muted small">No saved runs yet.</p>;
  return (
    <div className="cons__stack">
      <p className="muted small">{`${rows.length} saved run${rows.length === 1 ? "" : "s"}, newest first. Kept on the server in runs/console, so a refresh does not lose them.`}</p>
      <div className="cons__table" role="table" aria-label="Run history">
        <div className="cons__row cons__row--hist cons__row--head" role="row">
          <span>Saved</span><span>Data</span><span>Status</span><span>Time</span><span>Model calls</span><span>Results</span>
        </div>
        {rows.map((r) => (
          <div key={r.runId + r.savedAt} className="cons__row cons__row--hist" role="row">
            <span className="small">{r.savedAt.replace("T", " ")}</span>
            <span className="small">{r.label}</span>
            <span><Badge tone={r.status === "ok" ? "success" : "neutral"}>{r.status}</Badge></span>
            <span className="small">{`${r.seconds.toFixed(1)} s`}</span>
            <span className="small">{r.useModel ? `${r.modelCalls} (${r.model})` : "rules only"}</span>
            <span className="small muted">{Object.entries(r.counts).map(([k, v]) => `${v} ${k}`).join(" · ")}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function Pipeline({ run }: { run: RunView }) {
  const total = run.steps.reduce((t, s) => t + s.seconds, 0) || 1;
  return (
    <div className="cons__stack">
      <p className="muted small">
        {`Run ${run.runId}: ${run.status}, ${run.seconds.toFixed(1)} s, ${run.modelCalls} model calls${run.useModel ? ` (${run.model})` : ", rules only"}.`}
      </p>
      <div className="cons__table" role="table" aria-label="Pipeline">
        <div className="cons__row cons__row--pipe cons__row--head" role="row">
          <span>Step</span><span>Status</span><span>Time</span><span>What it did</span>
        </div>
        {run.steps.map((s) => (
          <div key={s.id} className="cons__row cons__row--pipe" role="row">
            <span><strong>{s.block ?? "approval"}</strong><span className="muted small">{` ${s.id}`}</span></span>
            <span><Badge tone={STEP_TONE[s.status] ?? "neutral"}>{s.status === "pending" ? "Waiting for approval" : s.status}</Badge></span>
            <span className="cons__time">
              <span className="cons__timebar" style={{ width: `${Math.max(2, (s.seconds / total) * 100)}%` }} />
              <span className="small">{`${s.seconds.toFixed(2)} s`}</span>
            </span>
            <span className="small muted">
              {s.error ?? (s.approval ? s.approval.question : s.summary)}
              {s.modelCalls > 0 && ` · ${s.modelCalls} model calls`}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- Scorecard */

function ScorecardView({ dataset }: { dataset: string }) {
  const { data, error, loading } = useLoad<Scorecard>(() => api.scorecard(dataset), [dataset]);
  if (error) return <Problem error={error} />;
  if (loading || !data) return <Loading kind="table" cols={3} rows={8} label="Loading the scorecard…" />;
  if (!data.available) return <EmptyState title="No scorecard" text={data.reason ?? "This dataset has no answer key."} />;
  return (
    <div className="cons__stack">
      <div className="cons__verdict">
        <Badge tone={data.overall === "PASS" ? "success" : "danger"} size="md">{`Pass test: ${data.overall}`}</Badge>
        <span className="muted small">Scored against the answer key. The system never reads it.</span>
      </div>
      <div className="cons__table" role="table" aria-label="Pass test">
        {data.checks.map((c) => (
          <div key={c.name} className="cons__row cons__row--check" role="row">
            <span><Badge tone={c.ok ? "success" : "danger"} icon={undefined}>{c.ok ? "Pass" : "Fail"}</Badge></span>
            <span>{c.name}</span>
            <span className="muted small">{c.value}</span>
          </div>
        ))}
      </div>
      {data.tags.length > 0 && (
        <Card>
          <CardHeader title="The cases the statement lists" description="How the system handled each planted case" />
          <CardContent>
            <div className="cons__table" role="table" aria-label="Cases">
              <div className="cons__row cons__row--tags cons__row--head" role="row"><span>Case</span><span>Pairs</span><span>Right</span><span>Wrongly cleared</span></div>
              {data.tags.map((t) => (
                <div key={t.tag} className="cons__row cons__row--tags" role="row">
                  <span>{t.tag.replace(/_/g, " ")}</span><span>{t.pairs}</span><span>{t.right}</span><span>{t.wronglyCleared}</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- Approve */

function ApproveView({ dataset, run, opps }: { dataset: string; run: RunView; opps: Opportunity[] }) {
  const [result, setResult] = useState<Approval | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const go = opps.filter((o) => o.decision === "go");
  const held = opps.filter((o) => o.decision !== "go");
  const approval = run.steps.find((s) => s.kind === "approval");
  const approve = () => {
    setBusy(true);
    setErr(null);
    api
      .approve(dataset, "Programming head")
      .then(setResult)
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  };
  return (
    <div className="cons__stack">
      <Card>
        <CardHeader
          title="Programming head's approval"
          description={approval?.approval?.question ?? "Approve the launch of the go channels."}
          action={<Badge tone={result ? "success" : "warning"}>{result ? "Approved" : "Approval pending"}</Badge>}
        />
        <CardContent>
          {!result && (
            <p className="small cons__preview">Preview only: approval pending; no outbox write. Nothing is written until you approve.</p>
          )}
          <p className="small">{`${go.length} go channels are ready for your decision. Approval cannot override a no go, a missing clause or an invalid schedule: only channels that passed every check are listed.`}</p>
          <div className="cons__table" role="table" aria-label="Channels to approve">
            <div className="cons__row cons__row--appr cons__row--head" role="row">
              <span>Channel</span><span>Launch week</span><span>Titles</span><span>Slot hours</span><span>Revenue / cost / profit</span><span>Checks</span>
            </div>
            {go.map((o) => (
              <div key={o.channelId} className="cons__row cons__row--appr" role="row">
                <span><strong>{o.channelId}</strong><span className="muted small">{` ${o.theme} · ${place(o.territory)}`}</span></span>
                <span className="small">{`${o.launch[0]} to ${o.launch[1]}`}</span>
                <span>{o.titles}</span>
                <span>{o.slotHours.toFixed(1)}</span>
                <span className="small">{`${money(o.revenue)} / ${money(o.cost)} / ${money(o.profit)}`}</span>
                <span><Badge tone="success">Rights, schedule and economics validated</Badge></span>
              </div>
            ))}
          </div>
          {held.length > 0 && (
            <p className="small muted">{`Not for approval (no go): ${held.map((o) => `${o.channelId} ${o.theme}`).join("; ")}.`}</p>
          )}
          <p className="small muted">Approving writes each channel's plan and schedule and one launch request to the local outbox folder, bound to this run. Nothing is sent to a streaming platform. If the data or code changes, approve again.</p>
          {err && <p className="small cons__err">{err}</p>}
          <Button icon={<Icon icon={result ? CheckIcon : RocketIcon} />} disabled={busy || !!result || go.length === 0} onClick={approve}>
            {busy ? "Writing the files…" : result ? "Approved" : "Approve and write the local launch package"}
          </Button>
        </CardContent>
      </Card>
      {result && (
        <Card>
          <CardHeader title="Written to the local outbox" description={result.summary} />
          <CardContent>
            <ul className="cons__list small">
              {result.files.map((f) => (
                <li key={f}><code>{f.split("/").slice(-2).join("/")}</code></li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- The page */

export default function ConsolePage() {
  const [railOpen, toggleRail] = useRailOpen(false);
  const [tab, setTab] = useState<Tab>("walkthrough");
  const [dataset, setDataset] = useState("d1");
  const [useModel, setUseModel] = useState(false);
  const [channel, setChannel] = useState("");
  const [wtChannel, setWtChannel] = useState("");
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const datasets = useLoad(() => api.datasets(), []);
  const last = useLoad<RunView | null>(() => api.lastRun(dataset), [dataset]);
  const [fresh, setFresh] = useState<RunView | null>(null);
  const run = fresh && fresh.dataset === dataset ? fresh : last.data;
  const opps = useLoad<Opportunity[]>(() => (run ? api.opportunities(dataset) : Promise.resolve([])), [dataset, run?.runId]);

  useEffect(() => setFresh(null), [dataset]);
  useEffect(() => {
    const first = (opps.data ?? []).find((o) => o.scheduleOk && o.decision === "go");
    if (first && !(opps.data ?? []).some((o) => o.channelId === channel)) setChannel(first.channelId);
  }, [opps.data, channel]);

  const start = () => {
    setRunning(true);
    setRunError(null);
    api
      .run(dataset, useModel)
      .then(setFresh)
      .catch((e: Error) => setRunError(e.message))
      .finally(() => setRunning(false));
  };

  let body: ReactNode;
  if (datasets.error) body = <Problem error={datasets.error} />;
  else if (!run && !last.loading)
    body = (
      <EmptyState
        icon={<Icon icon={PlayIcon} size={20} />}
        title="Nothing has run on this data yet"
        text="Run the use case: it loads the data, clears the rights, builds the channels and forecasts them."
        action={<Button icon={<Icon icon={PlayIcon} />} onClick={start} disabled={running}>{running ? "Running…" : "Run the use case"}</Button>}
      />
    );
  else if (!run) body = <Loading kind="cards" tabs label="Loading the last run…" />;
  else
    body = (
      <>
        <SegmentedControl kind="radio" variant="underline" aria-label="Console sections" value={tab} onChange={setTab} options={TABS} />
        <div className="cons__panel">
          {tab === "walkthrough" && (
            <WalkthroughView
              dataset={dataset}
              channels={opps.data ?? []}
              channel={wtChannel || (opps.data ?? []).find((o) => o.decision === "go")?.channelId || (opps.data ?? [])[0]?.channelId || ""}
              onChannel={setWtChannel}
              onTab={(t) => {
                if (t === "schedule") setChannel(wtChannel || channel);
                setTab(t);
              }}
            />
          )}
          {tab === "opportunities" && <Opportunities dataset={dataset} onSchedule={(id) => (setChannel(id), setTab("schedule"))} />}
          {tab === "rights" && <Rights dataset={dataset} />}
          {tab === "schedule" && <Schedule dataset={dataset} channels={opps.data ?? []} channel={channel} onChannel={setChannel} />}
          {tab === "pipeline" && <Pipeline run={run} />}
          {tab === "scorecard" && <ScorecardView dataset={dataset} />}
          {tab === "history" && <History current={run.runId} />}
          {tab === "approve" && <ApproveView dataset={dataset} run={run} opps={opps.data ?? []} />}
        </div>
      </>
    );

  return (
    <div className="studio">
      <header className="app-header">
        <div className="app-header__start">
          <a className="app-header__brand" href="/" onClick={(e) => (e.preventDefault(), navigate("/"))} aria-label="ROIzor Studio">
            <Logo />
          </a>
          <Separator orientation="vertical" className="app-header__sep" />
          <span className="cons__title">Decision console</span>
          <Badge tone="purple">Statement 7 · FAST channels</Badge>
        </div>
        <div />
        <div className="app-header__end">
          <Select
            size="sm"
            aria-label="Data"
            value={dataset}
            onChange={setDataset}
            options={(datasets.data ?? []).map((d) => ({ value: d.id, label: d.label, disabled: !d.exists }))}
          />
          <Switch checked={useModel} onChange={(e) => setUseModel(e.target.checked)} label="Model fallback" />
          <Button size="sm" variant={run ? "secondary" : "primary"} icon={running ? <Spinner size={14} /> : <Icon icon={ShieldCheckIcon} />} onClick={start} disabled={running}>
            {running ? "Running…" : run ? "Run again" : "Run the use case"}
          </Button>
        </div>
      </header>
      <div className="studio__page">
        <main className="surface dock studio__view">
          <IconRail active="console" onChange={(id) => id === "optimization" && navigate("/")} expanded={railOpen} onToggle={toggleRail} />
          <div className="cons">
            {runError && <p className="small cons__err">{runError}</p>}
            {body}
          </div>
        </main>
      </div>
    </div>
  );
}
