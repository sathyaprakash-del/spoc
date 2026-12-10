/*
 * The launch walkthrough: one channel, seven steps, from a trend to an approval. It follows the demo page
 * (agent-dashboard-v1.html) but every number comes from the last run of the real use case (demo/api/server.py).
 * Step 0 compares the input files with the live trends. Steps 1 to 7 are the ones on the demo page:
 *   1 Spot the trend   2 Search the archive   3 Check the rights   4 Build the 7-day schedule
 *   5 Add ad breaks    6 Money check          7 Approve and launch
 */
import { useState, type ReactNode } from "react";

import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Spinner } from "@/components/ui/spinner";
import { Icon } from "@/components/studio/Icon";
import { api, useLoad, type Compare, type Opportunity, type RightsLabel, type TitleCard, type Walkthrough } from "@/lib/api";
import { AlertIcon } from "@/lib/icons";

const STEPS = [
  "Compare the inputs",
  "Spot the trend",
  "Search the archive",
  "Check the rights",
  "Build the 7-day schedule",
  "Add ad breaks",
  "Money check",
  "Approve and launch",
];

const money = (n: number) => `₹${Math.round(n).toLocaleString("en-IN")}`;
const hm = (hours: number) => `${Math.floor(hours)}h ${String(Math.round((hours % 1) * 60)).padStart(2, "0")}m`;
const LABEL_TONE: Record<RightsLabel, BadgeTone> = { cleared: "success", not_cleared: "danger", unclear: "warning" };
const LABEL_TEXT: Record<RightsLabel, string> = { cleared: "Cleared", not_cleared: "Not cleared", unclear: "Unclear" };
const STATUS_TONE: Record<string, BadgeTone> = { go: "success", no_go: "danger", no_theme: "neutral", not_converted: "warning" };
const STATUS_TEXT: Record<string, string> = { go: "Go", no_go: "No go", no_theme: "No theme", not_converted: "Not converted" };

function Simple({ children }: { children: ReactNode }) {
  return (
    <p className="wt__simple">
      <strong>In simple words: </strong>
      {children}
    </p>
  );
}

function Verdict({ ok, children }: { ok: boolean; children: ReactNode }) {
  return <p className={`wt__verdict ${ok ? "wt__verdict--ok" : "wt__verdict--no"}`}>{children}</p>;
}

/* ---------------------------------------------------------------- step 0 */

function CompareStep({ dataset }: { dataset: string }) {
  const { data, error, loading } = useLoad<Compare>(() => api.compare(dataset), [dataset]);
  if (error) return <EmptyState icon={<Icon icon={AlertIcon} size={20} />} title="Could not compare" text={error} />;
  if (loading || !data) return <Spinner label="Comparing" />;
  return (
    <div className="cons__stack">
      <Simple>
        The archive (the input files) and the live trends are two separate sets of files. This step puts them side by
        side: for every live trend, can the archive serve it? Data mode: <strong>{data.signals || "unknown"}</strong>.
      </Simple>
      <div className="wt__counts">
        {(["go", "no_go", "no_theme", "not_converted"] as const).map((k) => (
          <div key={k} className="wt__count">
            <Badge tone={STATUS_TONE[k]}>{STATUS_TEXT[k]}</Badge>
            <strong>{data.counts[k] ?? 0}</strong>
          </div>
        ))}
      </div>
      <Card>
        <CardHeader title="Live trends against the archive" description="Highest trend score first. 'Not converted' means the trend could not become a pipeline topic, and why." />
        <CardContent>
          <div className="cons__table" role="table" aria-label="Live trends against the archive">
            <div className="cons__row wt__row--cmp cons__row--head" role="row">
              <span>Trend</span><span>Language · region</span><span>Score</span><span>Result</span><span>Why</span>
            </div>
            {data.trends.slice(0, 40).map((t) => (
              <div key={t.topic + t.language} className="cons__row wt__row--cmp" role="row">
                <span><strong>{t.topic}</strong><span className="muted small">{` ${t.genre || ""} ${t.years[0] !== "0" ? t.years.join("–") : ""}`}</span></span>
                <span className="small">{t.language} · {t.region}</span>
                <span className="small">{t.score}</span>
                <span><Badge tone={STATUS_TONE[t.status]}>{STATUS_TEXT[t.status]}</Badge>{t.titles ? <span className="muted small">{` ${t.titles} titles`}</span> : null}</span>
                <span className="small muted">{t.note}</span>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardHeader title="The files used" description="Inputs and live files, with their row counts and when they were written." />
        <CardContent>
          <div className="cons__table" role="table" aria-label="Files used">
            <div className="cons__row wt__row--files cons__row--head" role="row"><span>File</span><span>Rows</span><span>Updated</span></div>
            {data.files.map((f) => (
              <div key={f.file} className="cons__row wt__row--files" role="row">
                <span><code>{f.file}</code></span><span className="small">{f.rows.toLocaleString("en-IN")}</span><span className="small muted">{f.updated.replace("T", " ")}</span>
              </div>
            ))}
          </div>
          {data.unusedGenres.length > 0 && (
            <p className="small muted">{`Archive genres no live trend asks for: ${data.unusedGenres.join(", ")}.`}</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

/* ---------------------------------------------------------------- steps 1 to 7 */

function TrendStep({ w }: { w: Walkthrough }) {
  const t = w.trend;
  const top = Math.max(1, ...t.series.map((p) => p.interest));
  return (
    <div className="cons__stack">
      <Simple>
        The agent watches what people are searching for. When searches jump well above normal, often because of a news
        event, that is a chance to launch a channel. Searches for “{t.topic}” in {t.territory} are{" "}
        <strong>{t.uplift.toFixed(2)} times</strong> their 12-week average.
      </Simple>
      <div className="wt__bars" role="img" aria-label="Weekly search interest">
        {t.series.map((p, i) => (
          <span key={p.week} className="wt__barcol" title={`${p.week}: ${p.interest}`}>
            <span className={`wt__bar ${i >= t.series.length - 12 ? "wt__bar--recent" : ""}`} style={{ height: `${Math.max(3, (p.interest / top) * 100)}%` }} />
          </span>
        ))}
      </div>
      <dl className="cons__facts">
        <div><dt>Latest week</dt><dd>{t.latest ?? "–"}</dd></div>
        <div><dt>12-week average</dt><dd>{t.mean12 === null ? "–" : t.mean12.toFixed(1)}</dd></div>
        <div><dt>Uplift</dt><dd>{t.uplift.toFixed(2)}×</dd></div>
        <div><dt>Threshold</dt><dd>1.50×</dd></div>
      </dl>
      {t.events.map((e) => (
        <p key={e.id} className="small"><Badge tone="info">{e.kind}</Badge> {e.date}: {e.description}</p>
      ))}
      {t.live ? (
        <Card>
          <CardHeader
            title="Why it is trending (the trend scout)"
            description={`${t.live.language === "ta" ? "Tamil" : "Telugu"} readers · ${t.live.window[0]} to ${t.live.window[1]} · telecast ${t.live.telecast[0]} to ${t.live.telecast[1]}`}
            action={<Badge tone={t.live.region.startsWith("IN-") && !t.live.region.includes("|") ? "success" : "neutral"}>{t.live.region}</Badge>}
          />
          <CardContent>
            <p>{t.live.reason}</p>
            <p className="small muted">{`${t.live.category}${t.live.eventKind ? " · " + t.live.eventKind : ""} · trend score ${t.live.score} · confidence ${t.live.confidence} · place confidence ${t.live.geoConfidence}`}</p>
            <ul className="cons__list small">
              {t.live.evidence.map((e) => (
                <li key={e.url}>
                  <Badge tone="neutral">{e.kind.replace(/_/g, " ")}</Badge>{" "}
                  <a href={e.url} target="_blank" rel="noreferrer">{e.title}</a>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : (
        <p className="small muted">This is a trend from the generated test data, so the trend scout has no evidence for it.</p>
      )}
    </div>
  );
}

function TitleChip({ x }: { x: TitleCard }) {
  return (
    <div className={`wt__title ${x.why.startsWith("Left out") ? "wt__title--out" : ""}`}>
      <div><strong>{x.id}</strong> <span className="muted small">{x.kind === "film" ? "film" : `episode ${x.episode} of ${x.series}`} · {x.year}</span></div>
      <div className="small">{x.synopsis}</div>
      <div className="small muted">
        Catalogue says <strong>{x.catalogueGenre}</strong>
        {x.labelWrong ? <> · story says <strong className="wt__warn">{x.trueGenre}</strong></> : null} · {x.duration} min · {x.tier} storage
      </div>
      <div className={`small wt__why ${x.why.startsWith("Left out") ? "wt__why--no" : "wt__why--ok"}`}>{x.why}</div>
    </div>
  );
}

function ArchiveStep({ w }: { w: Walkthrough }) {
  const a = w.archive;
  return (
    <div className="cons__stack">
      <Simple>
        The archive is full of old titles. The agent reads each synopsis, works out the real genre (the catalogue label is
        sometimes wrong) and keeps the titles of the right genre and years: {a.genres.join(", ")}, {a.years[0]} to {a.years[1]}.
      </Simple>
      <dl className="cons__facts">
        <div><dt>Titles of the right genre</dt><dd>{a.genreMatches}</dd></div>
        <div><dt>Of those, in the years</dt><dd>{a.inYears}</dd></div>
        <div><dt>Kept for this channel</dt><dd>{a.includedCount}</dd></div>
        <div><dt>Left out (rights or episodes)</dt><dd>{a.leftOutRights}</dd></div>
      </dl>
      <div className="wt__titles">
        {a.included.map((x) => <TitleChip key={x.id} x={x} />)}
        {a.leftOut.map((x) => <TitleChip key={x.id} x={x} />)}
      </div>
    </div>
  );
}

function RightsStep({ w }: { w: Walkthrough }) {
  const r = w.rights;
  const bad = (r.counts.not_cleared ?? 0) + (r.counts.unclear ?? 0);
  return (
    <div className="cons__stack">
      <Simple>
        Owning a film does not mean we can show it everywhere. For each title the agent reads the contract and asks: may it be
        shown on a free ad-supported channel (FAST) in {w.trend.territory} on every day of the launch week? It answers cleared,
        not cleared or unclear, and always shows the clause it read. A missing date is never a yes.
      </Simple>
      <div className="wt__counts">
        {(["cleared", "not_cleared", "unclear"] as const).map((k) => (
          <div key={k} className="wt__count"><Badge tone={LABEL_TONE[k]}>{LABEL_TEXT[k]}</Badge><strong>{r.counts[k] ?? 0}</strong></div>
        ))}
      </div>
      {r.total > 0 && bad / r.total > 0.5 && <Verdict ok={false}>Warning: most of this theme is blocked by rights ({bad} of {r.total} titles).</Verdict>}
      <div className="cons__table" role="table" aria-label="Rights examples">
        <div className="cons__row wt__row--rights cons__row--head" role="row"><span>Title</span><span>Answer</span><span>Clause</span><span>What it says</span></div>
        {r.examples.map((e) => (
          <div key={e.titleId} className="cons__row wt__row--rights" role="row">
            <span><strong>{e.titleId}</strong></span>
            <span><Badge tone={LABEL_TONE[e.rights]}>{LABEL_TEXT[e.rights]}</Badge></span>
            <span className="small">{e.refs.join(", ") || "–"}</span>
            <span className="small muted">{e.quote ?? e.reason}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function ScheduleStep({ w, onTab }: { w: Walkthrough; onTab: () => void }) {
  const s = w.schedule;
  return (
    <div className="cons__stack">
      <Simple>
        A channel must play non-stop for 7 days, and no title may start again within 24 hours. So the cleared titles must add
        up to at least 24 hours. Missing episodes are skipped and written to a log.
      </Simple>
      {s.built ? (
        <>
          <Verdict ok>{`Built: ${s.slots} slots from ${s.start.replace("T", " ")} to ${s.end.replace("T", " ")}, non-stop.`}</Verdict>
          <Button variant="secondary" size="sm" onClick={onTab}>Open the day-by-day schedule</Button>
        </>
      ) : (
        <Verdict ok={false}>{`Cannot build: only ${hm(s.slotHours)} of cleared programming, need ${hm(s.needHours)}. ${s.reason}`}</Verdict>
      )}
      {s.skipped.length > 0 && (
        <ul className="cons__list small">{s.skipped.map((x) => <li key={x}>{x}</li>)}</ul>
      )}
    </div>
  );
}

function AdsStep({ w }: { w: Walkthrough }) {
  const a = w.ads;
  return (
    <div className="cons__stack">
      <Simple>
        The channel is free, so ads pay for it. For every started hour of programme we add {a.adMinutesPerHour} minutes of ads.
        A 128-minute film counts as 3 hours, gets 3 × {a.adMinutesPerHour} = {3 * a.adMinutesPerHour} minutes of ads and needs a{" "}
        {128 + 3 * a.adMinutesPerHour}-minute slot.
      </Simple>
      <p className="wt__formula">slot = duration + ad minutes per hour × started hours</p>
      {a.example ? (
        <p>{`In this schedule: ${a.example.titleId} runs ${a.example.duration} min, counts as ${a.example.hours} hours, gets ${a.example.adMinutes} ad minutes: slot ${a.example.slot} min.`}</p>
      ) : (
        <p className="muted">No schedule was built for this channel, so there are no slots to add ads to.</p>
      )}
    </div>
  );
}

function MoneyStep({ w }: { w: Walkthrough }) {
  const m = w.money;
  const top = Math.max(m.revenue, m.cost, 1);
  return (
    <div className="cons__stack">
      <Simple>
        A channel only goes live if ad revenue beats the cost of preparing the titles and running the stream for 7 days:
        {" "}{money(m.streamCostPerDay)} a day for the stream, plus {money(m.prepCold)} per hour of cold-storage title and {money(m.prepWarm)} per hour of warm.
      </Simple>
      <div className="cons__bars">
        <span className="cons__bar cons__bar--rev" style={{ width: `${(m.revenue / top) * 100}%` }} />
        <span className="cons__bar cons__bar--cost" style={{ width: `${(m.cost / top) * 100}%` }} />
      </div>
      <p className="cons__money">Revenue <strong>{money(m.revenue)}</strong> · cost <strong>{money(m.cost)}</strong> · profit <strong>{money(m.profit)}</strong></p>
      <Verdict ok={m.decision === "go"}>{m.decision === "go" ? "Go" : "No go"}: {m.reason}</Verdict>
    </div>
  );
}

function ApproveStep({ w, onTab }: { w: Walkthrough; onTab: () => void }) {
  return (
    <div className="cons__stack">
      <Simple>
        Nothing goes live without a human. The programming head sees the plan and presses Approve or Reject. Approval writes the
        plan, the schedule and the launch request to the local outbox. Nothing is sent to a streaming platform.
      </Simple>
      <p className="wt__question">{w.approval?.question ?? "The approval question appears after a run."}</p>
      {w.decision === "go" ? (
        <Button size="sm" onClick={onTab}>Open the approval</Button>
      ) : (
        <Verdict ok={false}>This channel is a no go, so there is nothing to approve. Pick a go channel above to see the approval.</Verdict>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- the page */

export function WalkthroughView({
  dataset, channels, channel, onChannel, onTab,
}: {
  dataset: string;
  channels: Opportunity[];
  channel: string;
  onChannel: (id: string) => void;
  onTab: (tab: "schedule" | "approve") => void;
}) {
  const [step, setStep] = useState(0);
  const w = useLoad<Walkthrough | null>(() => (channel ? api.walkthrough(dataset, channel) : Promise.resolve(null)), [dataset, channel]);
  const launch = channels[0]?.launch ?? [];
  const shown = channels.slice(0, 24);

  let body: ReactNode;
  if (step === 0) body = <CompareStep dataset={dataset} />;
  else if (w.error) body = <EmptyState icon={<Icon icon={AlertIcon} size={20} />} title="Could not load this channel" text={w.error} />;
  else if (!w.data) body = <Spinner label="Loading" />;
  else
    body = [null,
      <TrendStep key="1" w={w.data} />, <ArchiveStep key="2" w={w.data} />, <RightsStep key="3" w={w.data} />,
      <ScheduleStep key="4" w={w.data} onTab={() => onTab("schedule")} />, <AdsStep key="5" w={w.data} />,
      <MoneyStep key="6" w={w.data} />, <ApproveStep key="7" w={w.data} onTab={() => onTab("approve")} />,
    ][step];

  return (
    <div className="cons__stack">
      <div>
        <h2 className="wt__h">From a trend to a live TV channel, in 7 steps</h2>
        <p className="muted small">
          Real data from the last run, not a demo. Launch week {launch[0] ?? "–"} to {launch[1] ?? "–"}. Pick a trend, then step through.
        </p>
      </div>
      <div className="wt__picker" role="radiogroup" aria-label="Pick a trend">
        {shown.map((c) => (
          <button key={c.channelId} type="button" role="radio" aria-checked={c.channelId === channel} className={`wt__chip ${c.channelId === channel ? "wt__chip--on" : ""}`} onClick={() => onChannel(c.channelId)}>
            <span>{c.theme}</span>
            <Badge tone={c.decision === "go" ? "success" : "danger"}>{c.decision === "go" ? "Go" : "No go"}</Badge>
          </button>
        ))}
      </div>
      <ol className="wt__track" aria-label="Steps">
        {STEPS.map((label, i) => (
          <li key={label}>
            <button type="button" className={`wt__step ${i === step ? "wt__step--on" : ""} ${i < step ? "wt__step--done" : ""}`} aria-current={i === step ? "step" : undefined} onClick={() => setStep(i)}>
              <span className="wt__num">{i}</span>
              <span>{label}</span>
            </button>
          </li>
        ))}
      </ol>
      <section className="surface wt__panel" aria-live="polite">
        <h3 className="wt__stage">{step === 0 ? "Step 0: Compare the inputs with the live trends" : `Step ${step}: ${STEPS[step]}`}</h3>
        {body}
      </section>
      <div className="wt__nav">
        <Button variant="secondary" size="sm" disabled={step === 0} onClick={() => setStep(step - 1)}>Previous</Button>
        <Button size="sm" disabled={step === STEPS.length - 1} onClick={() => setStep(step + 1)}>Next</Button>
      </div>
    </div>
  );
}

