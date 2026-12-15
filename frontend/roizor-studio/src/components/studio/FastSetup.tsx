/*
 * The FAST pipeline's setup, in the Data tab: the registered input, and every block with every setting it has.
 * A setting shows its type, bounds, unit, default and what it means; a changed one is marked and can be reset.
 * "Save settings" writes the changes into the draft; a run uses the saved draft.
 */
import { useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Icon } from "@/components/studio/Icon";
import { displayTitle } from "@/lib/blockInfo";
import { ChevronRightIcon } from "@/lib/icons";
import { mediaApi, type MediaObject } from "@/lib/mediaApi";
import { Placeholder } from "./Placeholder";

type Setting = {
  name: string;
  default: unknown;
  description: string;
  type: string | null;
  group: string | null;
  min: number | null;
  max: number | null;
  unit: string | null;
  choices: string[] | null;
};
type Step = { id: string; block: string; description: string; reads: string[]; writes: string[]; settings: Setting[] };
type Setup = {
  workflow: { steps: Step[] };
  dataset: { source: string; asOf: string; launchWeek: string[]; stale: boolean; inventory: Record<string, number> } | null;
  model: { enabled: boolean; provider: string; id: string; budgetUsd: string; role: string };
};
type Edits = Record<string, Record<string, unknown>>;

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
/** "2026-12-06" -> "6 Dec 2026" */
const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
/** The launch week as one short range: "13 – 19 Dec 2026" */
const week = ([a, b]: string[]) => {
  const [x, y] = [new Date(`${a}T00:00:00`), new Date(`${b}T00:00:00`)];
  const one = x.getMonth() === y.getMonth() && x.getFullYear() === y.getFullYear();
  return one ? `${x.getDate()} – ${day(b)}` : `${day(a)} – ${day(b)}`;
};

function Control({ s, value, onChange, disabled }: { s: Setting; value: unknown; onChange: (v: unknown) => void; disabled: boolean }) {
  const [text, setText] = useState(() => JSON.stringify(value));
  const [bad, setBad] = useState(false);
  if (s.type === "bool")
    return <input type="checkbox" checked={value === true} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />;
  if (s.type === "choice")
    return (
      <select value={String(value)} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        {(s.choices ?? []).map((c) => <option key={c} value={c}>{c}</option>)}
      </select>
    );
  if (s.type === "int" || s.type === "float")
    return (
      <input
        type="number"
        value={Number(value)}
        min={s.min ?? undefined}
        max={s.max ?? undefined}
        step={s.type === "int" ? 1 : "any"}
        disabled={disabled}
        onChange={(e) => e.target.value !== "" && onChange(Number(e.target.value))}
      />
    );
  if (s.type === "list" || s.type === "map")
    return (
      <textarea
        rows={Math.min(8, text.split("\n").length + 1)}
        value={text}
        disabled={disabled}
        aria-invalid={bad}
        className="fset__json"
        onChange={(e) => {
          setText(e.target.value);
          try {
            onChange(JSON.parse(e.target.value));
            setBad(false);
          } catch {
            setBad(true);
          }
        }}
      />
    );
  return <input type="text" value={String(value)} disabled={disabled} onChange={(e) => onChange(e.target.value)} />;
}

export function FastSetup({
  pipeline,
  datasetId,
  draft,
  workflow,
  canEdit,
  onSaved,
}: {
  pipeline: string;
  datasetId: string;
  draft: MediaObject | null;
  workflow: any;
  canEdit: boolean;
  onSaved: (d: MediaObject) => void;
}) {
  const [setup, setSetup] = useState<Setup | null>(null);
  const [error, setError] = useState("");
  const [edits, setEdits] = useState<Edits>({});
  const [busy, setBusy] = useState(false);
  const saved: Edits = useMemo(
    () => Object.fromEntries(((draft?.body.workflow?.steps ?? []) as any[]).map((s) => [s.id, s.settings ?? {}])),
    [draft],
  );

  useEffect(() => {
    mediaApi<Setup>(`/setup?pipeline=${pipeline}${datasetId ? `&dataset_id=${encodeURIComponent(datasetId)}` : ""}`)
      .then((s) => {
        // the input folder and the run folder are set by the server for each run
        for (const st of s.workflow.steps) st.settings = st.settings.filter((x) => x.name !== "dataset_dir" && x.name !== "run_dir");
        setSetup(s);
        setError("");
      })
      .catch((e: Error) => setError(e.message));
  }, [datasetId, pipeline]);
  useEffect(() => setEdits({}), [draft?.id, draft?.revision]);

  if (error) return <Placeholder kind="error" size="sm" title="The FAST setup couldn't load" text={error} />;
  if (!setup) return <p className="muted small">Loading the FAST setup…</p>;

  const valueOf = (step: Step, s: Setting) => edits[step.id]?.[s.name] ?? saved[step.id]?.[s.name] ?? s.default;
  const changed = (step: Step, s: Setting) => !same(valueOf(step, s), s.default);
  const dirty = Object.keys(edits).some((id) => Object.keys(edits[id]).length);
  const set = (step: Step, s: Setting, v: unknown) => setEdits((e) => ({ ...e, [step.id]: { ...e[step.id], [s.name]: v } }));

  const save = async () => {
    if (!draft) return;
    setBusy(true);
    setError("");
    try {
      const steps = (workflow.steps as any[]).map((ws) => {
        const step = setup.workflow.steps.find((x) => x.id === ws.id);
        const next = Object.fromEntries((step?.settings ?? []).filter((s) => changed(step!, s)).map((s) => [s.name, valueOf(step!, s)]));
        return { ...ws, settings: next };
      });
      const checked = await Promise.all(
        steps.filter((s) => s.block && Object.keys(s.settings).length).map((s) => mediaApi<{ ok: boolean; errors?: string[] }>("/fast/settings/check", "POST", { block: s.block, values: s.settings })),
      );
      const bad = checked.flatMap((c) => c.errors ?? []);
      if (bad.length) throw new Error(bad.join("; "));
      const next = await mediaApi<MediaObject>(`/specs/${draft.id}`, "PUT", {
        title: draft.body.title,
        setup: draft.body.setup,
        layout: draft.body.layout,
        workflow: { ...workflow, steps },
        expected_revision: draft.revision,
      });
      onSaved(next);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const d = setup.dataset;
  return (
    <section className="fset" aria-label="Input and settings">
      <p className="palette-group__sub"><span>Input and agent</span></p>
      {/* Each fact as a label over its value: the panel is too narrow for two columns */}
      <dl className="fset__facts">
        <div className="fset__fact">
          <dt>Input</dt>
          <dd>
            {d ? (
              <>
                <code className="fset__mono">{d.source}</code>
                <span className="fset__sub">{`As of ${day(d.asOf)} · launch week ${week(d.launchWeek)}`}</span>
                {d.stale && <span className="fset__warn">Changed since it was registered</span>}
              </>
            ) : (
              "Not registered yet: use Register dataset above."
            )}
          </dd>
        </div>
        <div className="fset__fact">
          <dt>Agent</dt>
          <dd>
            <span className="fset__agent">
              <Badge tone={setup.model.enabled ? "success" : "neutral"} dot>{setup.model.enabled ? "On" : "Off"}</Badge>
              {setup.model.enabled ? `${setup.model.provider} ${setup.model.id} · budget $${setup.model.budgetUsd}` : "The rules decide alone"}
            </span>
            {!setup.model.enabled && <span className="fset__sub">Turn it on with <code>MEDIA_ENABLE_MODEL=1</code></span>}
            <span className="fset__sub">{`When on, ${setup.model.role}.`}</span>
          </dd>
        </div>
      </dl>
      <p className="palette-group__sub fset__head">
        <span>Step settings</span>
        <span className="palette-group__count">{setup.workflow.steps.length}</span>
        <span className="palette-group__drag">Open one to edit</span>
      </p>
      {setup.workflow.steps.map((step) => (
        <details key={step.id} className="fset__step">
          <summary>
            <span className="fset__chev"><Icon icon={ChevronRightIcon} size={14} /></span>
            <span className="fset__title">{displayTitle(step.block.replace(/^(fast|predict|trends)_/, "").replaceAll("_", " "))}</span>
            {step.settings.some((s) => changed(step, s)) && <Badge tone="info">Changed</Badge>}
            <span className="fset__count">{`${step.settings.length} ${step.settings.length === 1 ? "setting" : "settings"}`}</span>
          </summary>
          <p className="fset__desc">{step.description}</p>
          {step.settings.map((s) => (
            <label key={s.name} className="fset__row" data-changed={changed(step, s)}>
              <span className="fset__name">
                {displayTitle(s.name.replaceAll("_", " "))}
                {s.unit && <small> ({s.unit})</small>}
              </span>
              <Control s={s} value={valueOf(step, s)} disabled={!canEdit || busy} onChange={(v) => set(step, s, v)} />
              <span className="fset__help muted small">
                {s.description} Default {JSON.stringify(s.default)}{s.min !== null && s.max !== null ? `, from ${s.min} to ${s.max}` : ""}.
                {changed(step, s) && <button type="button" className="alert__link" disabled={!canEdit || busy} onClick={() => set(step, s, s.default)}> Reset</button>}
              </span>
            </label>
          ))}
        </details>
      ))}
      <div className="fset__actions">
        <Button size="sm" onClick={save} disabled={!canEdit || !dirty || busy || !draft}>Save settings</Button>
        {error && <span role="alert" className="muted small">{error}</span>}
      </div>
    </section>
  );
}
