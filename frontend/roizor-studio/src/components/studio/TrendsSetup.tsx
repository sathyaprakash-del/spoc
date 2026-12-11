/*
 * The Trends finder's setup, read from the backend's real config files (config/scout_sources.yaml,
 * config/scout_mcp.yaml, the block settings and the state rule) and the files the pipeline reads and writes.
 * Shown in the Studio's Data tab. Nothing here is typed by hand.
 */
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { CodeBlock } from "@/components/ui/code-block";
import { trendsApi, type PipelineStep, type FileInfo, type TrendConfig, type TrendJob, type TrendRequest } from "@/lib/trendsApi";
import { PanelSection } from "./PropertiesPanel";

function useConfig() {
  const [config, setConfig] = useState<TrendConfig | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    trendsApi.config().then(setConfig).catch((e: Error) => setError(e.message));
  }, []);
  return { config, error };
}

const when = (iso: string) => (iso ? iso.replace("T", " ") : "");

function Files({ files }: { files: FileInfo[] }) {
  return (
    <ul className="setup__list">
      {files.map((f) => (
        <li key={f.path} className="setup__row">
          <code className="setup__path" title={f.path}>{f.path.replace("data/out/", "")}</code>
          {f.exists ? (
            <span className="muted small">{`${f.rows != null ? `${f.rows} rows · ` : ""}${when(f.modified)}`}</span>
          ) : (
            <Badge tone="warning">Not made yet</Badge>
          )}
        </li>
      ))}
    </ul>
  );
}

/** Each step with what it really uses: MCP server and tool by name, APIs, the model and the agents, and the calls the last run made */
function StepUses() {
  const [steps, setSteps] = useState<PipelineStep[] | null>(null);
  useEffect(() => {
    trendsApi.pipeline().then((p) => setSteps(p.steps)).catch(() => setSteps([]));
  }, []);
  if (!steps?.length) return null;
  return (
    <PanelSection title="What each step uses" aside={<Badge>{`${steps.filter((x) => x.uses.some((u) => u.kind === "MCP")).length} use MCP`}</Badge>}>
      <ul className="setup__list">
        {steps.filter((x) => x.uses.length).map((x) => (
          <li key={x.id} className="setup__item">
            <span className="setup__name">{x.title}</span>
            {x.uses.map((u) => {
              const last = x.mcp.find((m) => u.name.split(", ").some((n) => n === `${m.server}.${m.tool}` || n.endsWith(m.tool)));
              return (
                <span key={u.name} className="small">
                  <Badge tone={u.kind === "MCP" ? "info" : u.kind === "Agent" ? "success" : "neutral"}>{u.kind}</Badge>{" "}
                  <code>{u.name}</code>
                  <span className="muted">{` ${u.detail}`}</span>
                  {last && <span className="muted">{` · last run ${last.calls} call${last.calls === 1 ? "" : "s"}${last.cached ? `, ${last.cached} cached` : ""}`}</span>}
                </span>
              );
            })}
          </li>
        ))}
      </ul>
    </PanelSection>
  );
}

export function TrendsSetup() {
  const { config: c, error } = useConfig();
  if (error) return <p className="small panel__pad">{`The setup could not be read: ${error}. Is \`make api\` running?`}</p>;
  if (!c) return <p className="muted small panel__pad">Reading the setup…</p>;
  return (
    <>
      <PanelSection title="Reads from" aside={<Badge>{`${c.sources.length} sources`}</Badge>}>
        <ul className="setup__list">
          {c.sources.map((s) => (
            <li key={s.name} className="setup__item">
              <span className="setup__name">{s.name}<Badge>{s.kind}</Badge></span>
              <span className="muted small">{s.detail}</span>
            </li>
          ))}
        </ul>
      </PanelSection>
      <PanelSection title="MCP servers" aside={<Badge>{`${c.mcp.length}`}</Badge>}>
        <ul className="setup__list">
          {c.mcp.map((m) => (
            <li key={m.name} className="setup__item">
              <span className="setup__name">
                {m.name}
                <Badge>{m.transport}</Badge>
                {m.key && <Badge tone={m.keySet ? "success" : "danger"}>{m.keySet ? "Key set" : "Key missing"}</Badge>}
              </span>
              <code className="setup__path">{m.runs}</code>
              <span className="muted small">{`Tools allowed: ${m.tools.join(", ")}`}</span>
              <span className="muted small">{`Answers cached ${m.cacheHours} h · call timeout ${m.callTimeout} s`}</span>
            </li>
          ))}
        </ul>
      </PanelSection>
      <StepUses />
      <PanelSection title="Words to avoid" aside={<Badge>{c.avoid.path}</Badge>}>
        <p className="small">{`Keywords dropped from a theme: ${c.avoid.themes.join(", ") || "none"}.`}</p>
        <p className="small">{`Phrases that remove a whole record: ${c.avoid.records.join(", ") || "none"}.`}</p>
        <p className="muted small">{`Edit ${c.avoid.path} and run the Trends finder again. No model call is needed, because the themes already read are kept.`}</p>
      </PanelSection>
      <PanelSection title="Model">
        <p className="small">
          <Badge tone={c.model.provider === "offline" ? "warning" : "success"}>{c.model.provider}</Badge>{" "}
          {c.model.id && <code>{c.model.id}</code>}
        </p>
        <p className="muted small">{c.model.provider === "offline" ? "No model: topics stay unlabelled." : c.model.role}</p>
      </PanelSection>
      <PanelSection title="Limits">
        <dl className="setup__facts">
          <dt>Web requests per run</dt><dd>{c.limits.fetchesPerRun}</dd>
          <dt>News items per feed</dt><dd>{c.limits.feedItems}</dd>
          <dt>Paid searches per run</dt><dd>{`${c.limits.apifyCallsPerRun} (and $${c.limits.apifyUsdPerRun.toFixed(2)})`}</dd>
          <dt>Apify monthly cap</dt><dd>{`$${c.limits.apifyMonthlyCapUsd}`}</dd>
          <dt>Answer cache</dt><dd>{`${c.cache.hours} h in ${c.cache.path}`}</dd>
        </dl>
        <p className="muted small">{`Allowed domains: ${c.limits.domains.join(", ")}`}</p>
      </PanelSection>
      <PanelSection title="State rule">
        <dl className="setup__facts">
          <dt>Starts from the language</dt><dd>{c.rules.stateStart}</dd>
          <dt>Google Trends adds up to</dt><dd>{c.rules.googleTrendsMax}</dd>
          <dt>State news adds</dt><dd>{c.rules.newsWeight}</dd>
          <dt>State trending list adds</dt><dd>{c.rules.trendingWeight}</dd>
          <dt>A state is named at</dt><dd>{c.rules.stateThreshold}</dd>
          <dt>Needed lead over the other</dt><dd>{c.rules.stateLead}</dd>
        </dl>
        <p className="muted small">Fixed in code (scout/signals.py). The check's own limit is set on the Check the evidence block.</p>
      </PanelSection>
      <PanelSection title="Files it reads" aside={<Badge>data/out/live</Badge>}>
        <Files files={c.inputs} />
      </PanelSection>
      <PanelSection title="Files it writes" aside={<Badge>data/out</Badge>}>
        <Files files={c.outputs} />
      </PanelSection>
    </>
  );
}

/** The Payload tab of a real run: the exact request the canvas settings give the backend, and the data it uses */
export function TrendsPayload({ request, mode, onMode, archive, onOpenArchive }: {
  request: TrendRequest;
  mode: TrendRequest["mode"];
  onMode: (m: TrendRequest["mode"]) => void;
  archive?: TrendJob["archive"];
  onOpenArchive: () => void;
}) {
  const { config } = useConfig();
  const collectedAt = config?.inputs.find((f) => f.path.endsWith("trend_events.csv"))?.modified ?? "";
  return (
    <div className="runpanel__pad">
      <p className="muted small runpanel__label">What a run does</p>
      <div className="setup__modes" role="radiogroup" aria-label="Run mode">
        <label className="setup__mode">
          <input type="radio" name="trend-mode" checked={mode === "rebuild"} onChange={() => onMode("rebuild")} />
          <span><strong>Use the trends collected earlier</strong><span className="muted small">{` Checks the evidence and rebuilds the trend files. Takes seconds.${collectedAt ? ` Collected ${when(collectedAt)}.` : ""}`}</span></span>
        </label>
        <label className="setup__mode">
          <input type="radio" name="trend-mode" checked={mode === "collect"} onChange={() => onMode("collect")} />
          <span><strong>Collect the live trends again</strong><span className="muted small"> Asks Wikipedia, the news feeds, Google Trends and the model again, then checks and builds. Takes minutes.</span></span>
        </label>
      </div>
      {archive && (
        <p className="small" role="status">
          {archive.state === "started" ? `The last run started the Archive run ${archive.job_id}. ` : `The last run could not start the Archive run: ${archive.error} `}
          {archive.state === "started" && <button type="button" className="alert__link small" onClick={onOpenArchive}>Open the Archive to FAST channel</button>}
        </p>
      )}
      <p className="muted small">{request.archive ? "The last block, Start the Archive to FAST channel, is on: when this run succeeds, the Archive pipeline starts on the new files (a dry run that waits for approval)." : "The Start the Archive to FAST channel block is off or set to Never: no Archive run will start."}</p>
      <p className="muted small runpanel__label">Request, from the settings on the canvas</p>
      <CodeBlock code={JSON.stringify({ ...request, mode }, null, 2)} language="json" copyable />
      <p className="muted small">This is a real run: it reads and writes the files listed in the Data tab.</p>
    </div>
  );
}
