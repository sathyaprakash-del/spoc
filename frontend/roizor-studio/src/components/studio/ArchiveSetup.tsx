/*
 * The Archive to FAST channel's setup, in the Data tab: whether the Trends finder run it needs is ready, the files it
 * reads, every step's settings and the model. All of it is read from the real files and manifests (/api/media/setup).
 */
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { mediaApi } from "@/lib/mediaApi";
import type { ArchiveSetup as Setup } from "@/lib/archiveApi";
import { PanelSection } from "./PropertiesPanel";

const when = (iso?: string) => (iso ? iso.replace("T", " ").slice(0, 16) : "");
const show = (v: unknown) => (v === null || v === undefined ? "none" : typeof v === "boolean" ? (v ? "on" : "off") : String(v));

export function ArchiveSetup({ datasetId }: { datasetId: string }) {
  const [setup, setSetup] = useState<Setup | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setError(null);
    mediaApi<Setup>(`/setup${datasetId ? `?dataset_id=${encodeURIComponent(datasetId)}` : ""}`)
      .then(setSetup)
      .catch((e: Error) => setError(e.message));
  }, [datasetId]);
  if (error) return <p className="small panel__pad">{`The setup could not be read: ${error}`}</p>;
  if (!setup) return <p className="muted small panel__pad">Reading the setup…</p>;
  const d = setup.dataset;
  const gate = d?.gate;
  const rec = gate?.record ?? {};
  return (
    <>
      <PanelSection title="Trends finder run" aside={gate && <Badge tone={gate.verdict === "stopped" ? "danger" : "success"} dot>{gate.verdict === "stopped" ? "Would stop the run" : gate.verdict === "skipped" ? "Not needed" : "Ready"}</Badge>}>
        {!d && <p className="muted small">Register a dataset to see whether its trends are ready.</p>}
        {gate && <p className="small">{gate.summary}</p>}
        {gate?.reasons.length ? (
          <ul className="setup__list">
            {gate.reasons.map((r) => (
              <li key={r} className="small">{r}</li>
            ))}
          </ul>
        ) : null}
        {rec.run_id && (
          <dl className="setup__facts">
            <dt>Run</dt><dd>{rec.run_id}</dd>
            <dt>Collected</dt><dd>{when(rec.collected_at)}</dd>
            <dt>Checked</dt><dd>{when(rec.checked_at)}</dd>
            <dt>Built</dt><dd>{when(rec.built_at)}</dd>
            <dt>Trends passed</dt><dd>{`${rec.events_passed} of ${rec.events_found}`}</dd>
            <dt>Topics · events</dt><dd>{`${rec.topics_built} · ${rec.events_built}`}</dd>
          </dl>
        )}
        <p className="muted small">The first step of the run checks this record again and stops the run if the trends were not checked and built, or are too old.</p>
      </PanelSection>
      {d && (
        <PanelSection title="Dataset" aside={d.stale ? <Badge tone="warning">Changed since registered</Badge> : <Badge>{d.fingerprint}</Badge>}>
          <dl className="setup__facts">
            <dt>Source</dt><dd>{d.source}</dd>
            <dt>As of</dt><dd>{d.asOf}</dd>
            <dt>Launch week</dt><dd>{`${d.launchWeek[0]} to ${d.launchWeek[1]}`}</dd>
            <dt>Live trends</dt><dd>{d.live?.signals ?? "none"}</dd>
          </dl>
          <ul className="setup__list">
            {d.files.map((f) => (
              <li key={f.name} className="setup__row">
                <span className="setup__name"><code className="setup__path">{f.name}</code><Badge tone={f.group === "constant" ? "neutral" : "info"}>{f.group === "constant" ? "Constant" : "Rewritten by a run"}</Badge></span>
                <span className="muted small">{`${f.rows ?? 0} rows · ${when(f.modified)}`}</span>
              </li>
            ))}
          </ul>
        </PanelSection>
      )}
      <PanelSection title="Model" aside={<Badge tone={setup.model.enabled ? "success" : "warning"}>{setup.model.enabled ? setup.model.provider : "offline"}</Badge>}>
        {setup.model.enabled && <p className="small">{setup.model.id && <code>{setup.model.id}</code>}{setup.model.budgetUsd && ` · budget $${setup.model.budgetUsd} a run`}</p>}
        <p className="muted small">{setup.model.enabled ? setup.model.role : "No model: blocks use their offline rules."}</p>
      </PanelSection>
      <PanelSection title="Steps and settings" aside={<Badge>{`${setup.workflow.steps.length} steps`}</Badge>}>
        <ul className="setup__list">
          {setup.workflow.steps.map((s) => (
            <li key={s.id} className="setup__item">
              <span className="setup__name">{s.id.replaceAll("_", " ")}{s.block && <Badge>{s.block}</Badge>}{s.approval && <Badge tone="warning">Approval</Badge>}</span>
              {s.settings.length > 0 ? (
                <dl className="setup__facts">
                  {s.settings.map((x) => (
                    <div key={x.name} style={{ display: "contents" }} title={x.description}>
                      <dt>{x.name.replaceAll("_", " ")}</dt>
                      <dd>{show(x.value)}{x.set ? "" : " (default)"}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <span className="muted small">{s.approval ? s.description : "No settings"}</span>
              )}
            </li>
          ))}
        </ul>
      </PanelSection>
    </>
  );
}
