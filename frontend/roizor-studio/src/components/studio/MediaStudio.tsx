import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas } from "./Canvas";
import { MediaOperations } from "./MediaOperations";
import { MediaDashboard } from "./MediaDashboard";
import { RunPanel, type RunTab } from "./RunPanel";
import { TextField } from "@/components/ui/text-field";
import { Select } from "@/components/ui/select";
import { CodeBlock } from "@/components/ui/code-block";
import { TopBar, type Mode } from "./TopBar";
import { LibraryPanel } from "./LibraryPanel";
import { PanelSection, PropertiesPanel } from "./PropertiesPanel";
import {
  AssistantPanel,
  type Message,
  type AssistantEngine,
} from "./AssistantPanel";
import { MediaStudioFrame } from "./MediaStudioFrame";
import type { Template } from "@/data/taxonomy";
import { Button } from "@/components/ui/button";
import { DatabaseIcon, ShieldCheckIcon } from "@/lib/icons";
import { blockTypes } from "@/data/studio-mock";
import { ScopeContext, scopeOf } from "@/lib/intake";
import { useFlow } from "@/lib/useFlow";
import { setSpec, type Spec } from "@/lib/spec";
import { useSession } from "@/lib/session";
import {
  mediaApi,
  MediaApiError,
  type MediaCatalog,
  type MediaEvent,
  type MediaObject,
} from "@/lib/mediaApi";
import type { Graph } from "@/lib/flow";
import type { FlowKpi } from "@/lib/intake";
import type { RunState } from "./StepNode";
import "@/styles/media.css";
export const mediaStarter = (): Spec => ({
  kind: "decision",
  area: "media",
  title: "Archive to FAST channel",
  owner: "",
  subjects: ["media-archive"],
  mediaSubjectVersion: 3,
  subjectsPicked: true,
  mediaFlowConfirmed: true,
  values: {
    goal: "Decide which archive themes can launch a rights-cleared, profitable FAST channel next week.",
    decision:
      "Per theme and territory: GO or NO-GO; every queued title: cleared, not_cleared or unclear.",
    kpis: [
      "Rights clearance",
      "Trend uplift",
      "Slot hours",
      "Revenue",
      "Cost",
      "Margin",
    ],
  },
  touched: ["goal", "decision", "kpis"],
  graph: null,
});
function definitionOf(spec: Spec) {
  const v = spec.values;
  return {
    goal: String(v.goal ?? ""),
    decision: String(v.decision ?? ""),
    cadence: "On demand",
    approver: String(v.approver || "Programming head"),
    noResponse: "Hold for approval; expire after 24 hours",
    target: "Local outbox only · approval required",
    guardrails: Array.isArray(v.guardrails) ? v.guardrails : [],
    subjects: spec.subjects,
    kpis: Array.isArray(v.kpis) ? v.kpis : [],
  };
}
function graphOf(
  catalog: MediaCatalog,
  saved: Record<string, any> = {},
): Graph {
  const used: Record<number, number> = {};
  const steps = catalog.workflow.steps as any[];
  const nodes = steps.map((s, stepIndex) => {
    const id = s.id as string;
    const col =
      s.type === "approval"
        ? 3
        : id === "launch"
          ? 4
          : [
                "kpis",
                "genres",
                "corrected_kpis",
                "themes",
                "contracts",
                "media_graph",
              ].includes(id)
            ? 1
            : 2;
    const index = used[col] ?? 0;
    used[col] = index + 1;
    const type = `media-${id}`;
    const descriptor = catalog.blocks.find((b) => b.step_id === id);
    const title =
      id === "programming_head_approval"
        ? "Programming-head approval"
        : (s.block as string).replaceAll("_", " ");
    const description =
      descriptor?.manifest?.description ??
      descriptor?.description ??
      "Required Media stage";
    blockTypes[type] = {
      type,
      startsFlow: stepIndex === 0,
      kind:
        s.type === "approval"
          ? "approval"
          : id.includes("review")
            ? "ai"
            : id.includes("valid") || id.includes("verif")
              ? "check"
              : "automated",
      title,
      description,
      icon: s.type === "approval" ? ShieldCheckIcon : DatabaseIcon,
      fields: [],
    };
    return {
      id,
      type,
      title,
      description,
      x: saved[id]?.x ?? col * 376,
      y: saved[id]?.y ?? 40 + index * 220,
      config: {},
    };
  });
  const edges: Graph["edges"] = [];
  const connect = (from: string, to: string) => {
    if (!edges.some((e) => e.from === from && e.to === to))
      edges.push({ id: `${from}-${to}`, from, to, port: "out" });
  };
  steps.forEach((s, i) => {
    const refs = Object.values(s.inputs ?? {}).filter(
      (v): v is string => typeof v === "string" && v.startsWith("$"),
    );
    refs.forEach((ref) => connect(ref.slice(1).split(".")[0], s.id));
    if (!refs.length && i > 0) connect(steps[i - 1].id, s.id);
  });
  connect("genres", "corrected_kpis");
  connect("corrected_kpis", "themes");
  connect("genres", "channels");
  connect("final_outputs", "programming_head_approval");
  connect("programming_head_approval", "launch");
  return { nodes, edges };
}
export default function MediaStudio({ spec }: { spec: Spec }) {
  const studioSession = useSession();
  const evidenceFocus = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (spec.mediaSubjectVersion !== 3)
      setSpec((s) => ({
        ...s,
        subjects: s.subjects.slice(0, 1),
        mediaSubjectVersion: 3,
      }));
  }, [spec.mediaSubjectVersion]);
  const [summary, setSummary] = useState<any>(null);
  const [loadedReportId, setLoadedReportId] = useState("");
  const [actor, setActor] = useState<any>(null);
  const [catalog, setCatalog] = useState<MediaCatalog | null>(null);
  const [draft, setDraft] = useState<MediaObject | null>(null);
  const [savedDraft, setSavedDraft] = useState<MediaObject | null>(null);
  const [datasets, setDatasets] = useState<MediaObject[]>([]);
  const [datasetId, setDatasetId] = useState("");
  const [datasetPath, setDatasetPath] = useState("data/out");
  const [jobs, setJobs] = useState<MediaObject[]>([]);
  const [activeId, setActiveId] = useState(
    localStorage.getItem("media-active-run") ?? "",
  );
  const [active, setActive] = useState<MediaObject | null>(null);
  const [events, setEvents] = useState<MediaEvent[]>([]);
  const [channels, setChannels] = useState<any[]>([]);
  const [rights, setRights] = useState<{ items: any[]; total: number }>({
    items: [],
    total: 0,
  });
  const [slots, setSlots] = useState<{ items: any[]; total: number }>({
    items: [],
    total: 0,
  });
  const [channel, setChannel] = useState("");
  const [label, setLabel] = useState("");
  const [territory, setTerritory] = useState("");
  const [offset, setOffset] = useState(0);
  const [slotOffset, setSlotOffset] = useState(0);
  const [proposals, setProposals] = useState<MediaObject[]>([]);
  const [evidence, setEvidence] = useState<any>(null);
  const [mode, setMode] = useState<Mode>("design");
  const [section, setSection] = useState("blocks");
  const [runOpen, setRunOpen] = useState(false);
  const [runTab, setRunTab] = useState<RunTab>("runs");
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [messages, setMessages] = useState<Message<{ label: string }>[]>([]);
  const [stepOutput, setStepOutput] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const flow = useFlow({ nodes: [], edges: [] });
  const signatureOf = (graph: Graph) => JSON.stringify({
    nodes: graph.nodes.map((n) => [n.id, n.type, !!n.off]).sort(),
    edges: graph.edges.map((e) => [e.from, e.to, e.port]).sort(),
  });
  const graphSignature = signatureOf(flow.graph);
  const [validatedAt, setValidatedAt] = useState<{
    revision: number;
    signature: string;
  } | null>(null);
  const scope = useMemo(
    () => ({
      ...scopeOf(spec),
      needed: scopeOf(spec).needed,
      groups: scopeOf(spec).subjects.map((subject) => ({
        id: subject.id,
        title: subject.name,
        icon: subject.icon,
        tables: subject.goldTables,
        types: (catalog?.blocks ?? [])
          .filter((b) =>
            (
              ({
                "media-archive": ["kpis", "genres", "corrected_kpis"],
                "media-rights": [
                  "contracts",
                  "media_graph",
                  "reviewed",
                  "rights",
                  "verified_rights",
                ],
                "media-demand": ["themes"],
                "media-economics": ["forecast"],
                "media-programming": [
                  "channels",
                  "schedule",
                  "validated_plan",
                  "final_outputs",
                  "programming_head_approval",
                  "launch",
                ],
              })[subject.id] ?? []
            ).includes(b.step_id),
          )
          .map((b) => `media-${b.step_id}`),
      })),
    }),
    [spec, catalog],
  );
  const canEdit = !!actor && !!draft && draft.owner === actor?.email;
  const stable = (value: unknown) => JSON.stringify(value, (_key, v) =>
    v && typeof v === "object" && !Array.isArray(v)
      ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => a.localeCompare(b)))
      : v);
  const layoutOf = (graph: Graph) => Object.fromEntries(graph.nodes.map((n) => [n.id, { x: n.x, y: n.y }]));
  const dirty = !!savedDraft && !!draft && !!catalog && (
    draft.body.title !== savedDraft.body.title ||
    graphSignature !== signatureOf(graphOf(catalog, savedDraft.body.layout)) ||
    stable(definitionOf(spec)) !== stable(savedDraft.body.setup ?? {}) ||
    stable(layoutOf(flow.graph)) !== stable(layoutOf(graphOf(catalog, savedDraft.body.layout)))
  );
  const currentExecution = !!active && active.id === activeId && active.body.spec_id === draft?.id && active.body.revision === draft?.revision && active.body.dataset_id === datasetId && !dirty && spec.subjectsPicked;
  const validationCurrent = !dirty && spec.subjectsPicked &&
    validatedAt?.revision === draft?.revision && validatedAt?.signature === graphSignature;
  const running =
    active && ["queued", "running", "cancel_requested"].includes(active.state);
  const dataset = datasets.find((d) => d.id === datasetId);
  const stateMap: Record<string, RunState> = {};
  const runMs: Record<string, number> = {};
  events.forEach(({ body }) => {
    if (!currentExecution) return;
    if (body.kind === "step_started") stateMap[body.step] = "running";
    if (body.kind === "step_finished") {
      stateMap[body.step] =
        body.status === "ok"
          ? "done"
          : body.status === "failed"
            ? "failed"
            : "skipped";
      runMs[body.step] = body.seconds * 1000;
    }
  });
  const action = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
      if (e instanceof MediaApiError && e.status === 401) setActor(null);
    } finally {
      setBusy(false);
    }
  };
  const load = async () => {
    const who = await mediaApi("/session", "POST", {
      email: studioSession?.email ?? spec.owner,
    });
    const [cat, saved, data, runs, pending] = await Promise.all([
      mediaApi<MediaCatalog>("/catalog"),
      mediaApi<MediaObject[]>("/specs"),
      mediaApi<MediaObject[]>("/datasets"),
      mediaApi<MediaObject[]>("/runs"),
      mediaApi<MediaObject[]>("/proposals"),
    ]);
    const current =
      (spec.mediaSpecId
        ? (saved.find((s) => s.id === spec.mediaSpecId) ??
          (await mediaApi<MediaObject>(
            `/specs/${encodeURIComponent(spec.mediaSpecId)}`,
          )))
        : undefined) ??
      (await mediaApi<MediaObject>("/specs", "POST", {
        title: spec.title,
        client_key: String(spec.createdAt ?? "media-default"),
        setup: definitionOf(spec),
      }));
    setActor(who);
    setCatalog(cat);
    setDraft(current);
    setSavedDraft(current);
    const requiredGraph = graphOf(cat, current.body.layout);
    flow.replace(
      spec.subjectsPicked && spec.mediaFlowConfirmed !== false
        ? requiredGraph
        : { nodes: [], edges: [] },
    );
    const relevantRuns = runs.filter((r) => r.body.spec_id === current.id);
    setDatasets(data);
    const rememberedDataset = localStorage.getItem(`media-dataset-${current.id}`);
    const previousDataset = runs.find((r) => r.id === activeId && r.body.spec_id === current.id)?.body.dataset_id;
    setDatasetId(data.find((d) => d.id === rememberedDataset)?.id ?? data.find((d) => d.id === previousDataset)?.id ?? data[0]?.id ?? "");
    setJobs(relevantRuns);
    setProposals(pending);
    if (!relevantRuns.some((r) => r.id === activeId))
      setActiveId(relevantRuns[0]?.id ?? "");
    setSpec((s) =>
      s.createdAt === spec.createdAt && s.area === "media"
        ? {
            ...s,
            mediaSpecId: current.id,
            title: current.body.title,
            values: { ...s.values, ...current.body.setup },
            subjects: current.body.setup?.subjects?.length
              ? current.body.setup.subjects.slice(0, 1)
              : s.subjects,
          }
        : s,
    );
  };
  useEffect(() => {
    load().catch((e) => {
      if (!(e instanceof MediaApiError && e.status === 401))
        setError(e.message);
    });
  }, [studioSession?.email]);
  useEffect(() => {
    if (!actor || !activeId) {
      setActive(null);
      setEvents([]);
      return;
    }
    let closed = false,
      cursor = 0,
      polling = false;
    setEvents([]);
    setChannels([]);
    setSummary(null);
    setLoadedReportId("");
    setRights({ items: [], total: 0 });
    setSlots({ items: [], total: 0 });
    setOffset(0);
    setSlotOffset(0);
    setChannel("");
    localStorage.setItem("media-active-run", activeId);
    const update = async () => {
      if (polling) return;
      polling = true;
      try {
        const [job, delta] = await Promise.all([
          mediaApi<MediaObject>(`/runs/${activeId}`),
          mediaApi<MediaEvent[]>(`/runs/${activeId}/events?after=${cursor}`),
        ]);
        if (closed) return;
        setActive(job);
        if (delta.length) {
          cursor = delta.at(-1)!.seq;
          setEvents((e) => [...e, ...delta].slice(-500));
        }
        setJobs((list) => [job, ...list.filter((r) => r.id !== job.id)]);
      } catch (e) {
        if (!closed) setError((e as Error).message);
      } finally {
        polling = false;
      }
    };
    update();
    const timer = window.setInterval(update, 1500);
    return () => {
      closed = true;
      window.clearInterval(timer);
    };
  }, [actor?.email, activeId]);
  useEffect(() => {
    if (!activeId || active?.id !== activeId || active?.state !== "complete")
      return;
    let closed = false;
    Promise.all([
      mediaApi(`/runs/${activeId}/summary`),
      mediaApi(`/runs/${activeId}/records/channels?limit=200`),
    ]).then(([summary, r]) => {
        if (!closed) {
          setSummary(summary);
          setChannels(r.items);
          setLoadedReportId(activeId);
          setChannel((c) =>
            r.items.some((x: any) => x.channel_id === c)
              ? c
              : (r.items[0]?.channel_id ?? ""),
          );
        }
      })
      .catch((e) => !closed && setError(e.message));
    return () => {
      closed = true;
    };
  }, [activeId, active?.id, active?.state]);
  useEffect(() => {
    if (!activeId || active?.id !== activeId || active?.state !== "complete")
      return;
    let closed = false;
    mediaApi(
      `/runs/${activeId}/records/rights?offset=${offset}&limit=25&label=${encodeURIComponent(label)}&territory=${encodeURIComponent(territory)}`,
    )
      .then((r) => !closed && setRights(r))
      .catch((e) => !closed && setError(e.message));
    return () => {
      closed = true;
    };
  }, [activeId, active?.id, active?.state, offset, label, territory]);
  useEffect(() => {
    if (
      !activeId ||
      active?.id !== activeId ||
      active?.state !== "complete" ||
      !channel
    )
      return;
    let closed = false;
    mediaApi(
      `/runs/${activeId}/records/schedule?channel_id=${channel}&offset=${slotOffset}&limit=25`,
    )
      .then((r) => !closed && setSlots(r))
      .catch((e) => !closed && setError(e.message));
    return () => {
      closed = true;
    };
  }, [activeId, active?.id, active?.state, channel, slotOffset]);
  const checkGraph = () => {
    if (!catalog) throw new Error("Load the Media template first");
    const required = graphOf(catalog);
    if (
      flow.graph.edges.length !== required.edges.length ||
      flow.graph.nodes.length !== required.nodes.length ||
      required.nodes.some(
        (n) =>
          !flow.graph.nodes.some(
            (x) => x.id === n.id && x.type === n.type && !x.off,
          ),
      ) ||
      required.edges.some(
        (e) =>
          !flow.graph.edges.some((x) => x.from === e.from && x.to === e.to),
      )
    )
      throw new Error(
        "Restore required Media stages and connections before saving or running.",
      );
  };
  const save = async () => {
    checkGraph();
    const saved = await mediaApi<MediaObject>(`/specs/${draft!.id}`, "PUT", {
      title: draft!.body.title,
      expected_revision: draft!.revision,
      workflow: catalog!.workflow,
      setup: definitionOf(spec),
      layout: Object.fromEntries(
        flow.graph.nodes.map((n) => [n.id, { x: n.x, y: n.y }]),
      ),
    });
    setDraft(saved);
    setSavedDraft(saved);
    setNotice(`Saved revision ${saved.revision}`);
  };
  const run = async () => {
    checkGraph();
    if (dirty) throw new Error("Save your changes before starting a new run.");
    if (!datasetId) throw new Error("Register and choose a dataset first");
    const job = await mediaApi<MediaObject>(
      `/specs/${draft!.id}/runs`,
      "POST",
      {
        revision: draft!.revision,
        dataset_id: datasetId,
        request_key: crypto.randomUUID(),
      },
    );
    setActiveId(job.id);
    setActive(job);
    setRunOpen(true);
    setRunTab("runs");
    setMode("design");
  };
  const money = (v: number) =>
    new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
    }).format(v);
  useEffect(() => {
    if (evidence)
      document.querySelector<HTMLButtonElement>(".media-modal button")?.focus();
    else evidenceFocus.current?.focus();
  }, [evidence]);
  const showEvidence = (e: any) => {
    evidenceFocus.current = document.activeElement as HTMLElement;
    return action(async () => {
      setEvidence(
        await mediaApi(
          `/runs/${activeId}/evidence?source=${encodeURIComponent(e.source)}&evidence_id=${encodeURIComponent(e.id)}`,
        ),
      );
    });
  };
  const compose = () => {
    if (!catalog || !spec.subjectsPicked || spec.subjects.length !== 1) {
      setError(
        "Select a Media subject area in Blocks and show its blocks before composing the template.",
      );
      return;
    }
    flow.replace(graphOf(catalog, draft?.body.layout));
    setSpec((s) => ({ ...s, mediaFlowConfirmed: true }));
    setNotice(
      "Media flow composed. Review its settings, save and validate before running.",
    );
  };
  const selected = flow.graph.nodes.find((n) => n.id === flow.selected) ?? null;
  const descriptor = catalog?.blocks.find((b) => b.step_id === selected?.id);
  useEffect(() => {
    setStepOutput(null);
    if (
      !flow.selected ||
      !catalog?.workflow.steps.some((step: any) => step.id === flow.selected && step.type !== "approval") ||
      !activeId ||
      active?.id !== activeId ||
      active?.state !== "complete"
    )
      return;
    let closed = false;
    mediaApi(`/runs/${activeId}/steps/${flow.selected}/output`)
      .then((r) => {
        if (!closed) setStepOutput(r.output);
      })
      .catch(() => {});
    return () => {
      closed = true;
    };
  }, [flow.selected, activeId, active?.id, active?.state]);
  const mediaTemplate: Template = {
    id: "media-fast-launch",
    title: "Archive to FAST channel launch",
    description:
      "Rights-cleared, scheduled, profitable Media channels with programming-head approval.",
    kind: "decision",
    area: "media",
    subjectAreas: spec.subjects,
    steps: [],
    edges: [],
  };
  const guide: AssistantEngine<{ label: string }> = {
    intro:
      "Explore the Media template and the selected step. This local guide explains the current screen; runtime contract review is recorded separately in actual runs.",
    starters: [
      "Explain this flow",
      "How does approval work?",
      "Where is the dataset?",
    ],
    suggestions: ["Explain the selected step", "How does approval work?"],
    badges: (
      <span className="muted small">
        Media template guide · {active?.state ?? "No run"}
      </span>
    ),
    placeholder: "Ask about the Media flow",
    appliedNote: "",
    stepTitle: (id) => flow.graph.nodes.find((n) => n.id === id)?.title,
    answer: (q) => ({
      intent: "Media template help",
      text: /approv|launch|write/i.test(q)
        ? "A different programming head approves the exact completed run proposal. Only a current approved proposal can write a local package. Review the proposal in Manage."
        : /data|source|table/i.test(q)
          ? "Open Data in the library to register the existing public dataset and inspect its inventory. The System uses a frozen public snapshot; answer keys are excluded."
          : selected
            ? `${selected.title}: ${selected.description}`
            : "The Media template loads public data, corrects genres, identifies opportunities, checks rights, validates a seven-day schedule and forecasts economics before approval and local output.",
      points: [
        `Saved revision: ${draft?.revision ?? "not connected"}`,
        `Run: ${active?.state ?? "none selected"}`,
        "Use actual run reports for evidence and decisions.",
      ],
      steps: selected ? [selected.id] : [],
      actions: [],
      checks: [],
      followUps: ["Where is the dataset?", "How does approval work?"],
    }),
  };
  const dataKpis: FlowKpi[] = [
    ["Rights clearance", "rights_counts.cleared / queue_pairs", "Rights and contracts"],
    ["Trend uplift", "channels[].uplift", "Audience demand"],
    ["Slot hours", "channels[].slot_hours", "Channel programming and launch"],
    ["Revenue", "channels[].revenue", "Ad economics"],
    ["Cost", "channels[].cost", "Ad economics"],
    ["Margin", "channels[].revenue - channels[].cost", "Ad economics"],
  ].filter(([name]) => (spec.values.kpis as string[] ?? []).includes(name))
    .map(([name, id, from]) => ({ name, id, from, asked: true }));
  const showTableSource = (table: string) => {
    const step = table === "contracts" || table === "title_contracts" ? "contracts" : "kpis";
    if (!flow.graph.nodes.some((n) => n.id === step)) {
      setNotice("Compose the Media flow to inspect its source steps.");
      setSection("blocks");
      return;
    }
    flow.select(step);
  };
  const dataControls = (
    <PanelSection title="Dataset" aside={<span className="small muted">{dataset ? "Registered" : "Not registered"}</span>}>
      <div className="media-dataset-controls">
        <Select
          name="media-dataset"
          size="sm"
          label="Registered dataset"
          placeholder="Choose a dataset"
          value={datasetId || null}
          disabled={busy}
          onChange={(id) => { setDatasetId(id); if (draft) localStorage.setItem(`media-dataset-${draft.id}`, id); }}
          options={datasets.map((d) => ({ value: d.id, label: `${d.body.source} · seed ${d.body.meta.seed}` }))}
        />
        {dataset && <p className="muted small">As of {dataset.body.meta.as_of_date} · schema v1 · USD</p>}
        <details open={!datasets.length}>
          <summary>Register an existing dataset</summary>
          <div className="media-dataset-controls">
            <TextField size="sm" label="Existing dataset path" disabled={busy} value={datasetPath} onChange={(e) => setDatasetPath(e.target.value)} />
            <Button variant="secondary" size="sm" loading={busy} onClick={() => action(async () => {
              const d = await mediaApi<MediaObject>("/datasets", "POST", { path: datasetPath });
              setDatasets((list) => [d, ...list.filter((x) => x.id !== d.id)]);
              setDatasetId(d.id);
              if (draft) localStorage.setItem(`media-dataset-${draft.id}`, d.id);
              setNotice("Public dataset registered. Answer key excluded.");
            })}>Register dataset</Button>
          </div>
        </details>
        {dataset && <details>
          <summary>Source inventory · {Object.keys(dataset.body.inventory).length} tables</summary>
          <dl className="spec-facts small media-source-inventory">
            {Object.entries(dataset.body.inventory).map(([name, count]) => <div key={name}><dt>{name}</dt><dd>{Number(count).toLocaleString()}</dd></div>)}
          </dl>
        </details>}
        <p className="muted small">The launch flow reads all required public tables. Select a table above to inspect its source step. KPI values appear in Report after a completed run.</p>
      </div>
    </PanelSection>
  );
  const reportView = (
    <main className="media-report surface">
      {active?.state !== "complete" ? (
        <div className="media-empty">
          <h2>No completed Media report</h2>
          <p>
            Register a dataset and run the saved flow. Partial, failed and
            cancelled runs cannot create a launch proposal.
          </p>
        </div>
      ) : loadedReportId !== activeId ? (
        <p role="status">Loading the selected run report…</p>
      ) : (
        <>
          <MediaDashboard
            runId={activeId}
            summary={summary}
            channels={channels}
            onStep={(id) => {
              setMode("design");
              flow.select(id);
            }}
            onManage={() => setMode("manage")}
          />
          <div className="media-toolbar">
            <h2>Launch decisions</h2>
            <span className="muted small">
              Executed revision {active.body.revision} · dataset as of{" "}
              {active.body.dataset_as_of ?? "see run record"}
            </span>
            <span className="media-spacer" />
            <span>
              {channels.filter((c) => c.decision === "go").length} GO /{" "}
              {channels.length} candidates
            </span>
            <Button
              loading={busy}
              disabled={
                dirty || !spec.subjectsPicked || active?.owner !== actor?.email ||
                draft?.revision !== active.body.revision ||
                draft?.id !== active.body.spec_id
              }
              onClick={() =>
                action(async () => {
                  await mediaApi(`/runs/${activeId}/proposals`, "POST", {
                    revision: draft!.revision,
                  });
                  setProposals(await mediaApi("/proposals"));
                  setMode("manage");
                })
              }
            >
              Request programming-head approval
            </Button>
          </div>
          <div className="media-kpis">
            {summary &&
              Object.entries(summary.rights_counts).map(([key, value]) => (
                <section key={key}>
                  <span>{key.replaceAll("_", " ")}</span>
                  <strong>{Number(value).toLocaleString()}</strong>
                  <small>of {summary.queue_pairs} queue pairs</small>
                </section>
              ))}
          </div>
          <div className="media-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Theme / topic</th>
                  <th>Territory</th>
                  <th>Uplift</th>
                  <th>Slot hours</th>
                  <th>Revenue</th>
                  <th>Cost</th>
                  <th>Margin</th>
                  <th>Decision / reason</th>
                </tr>
              </thead>
              <tbody>
                {channels.map((c) => (
                  <tr key={c.channel_id}>
                    <td>
                      <button
                        className="media-link"
                        onClick={() => {
                          setChannel(c.channel_id);
                          setSlotOffset(0);
                        }}
                      >
                        {c.topic}
                      </button>
                    </td>
                    <td>{c.territory}</td>
                    <td>{c.uplift}×</td>
                    <td>{c.slot_hours}</td>
                    <td>{money(c.revenue)}</td>
                    <td>{money(c.cost)}</td>
                    <td>{money(c.revenue - c.cost)}</td>
                    <td>
                      <strong>{c.decision.toUpperCase()}</strong>
                      <p>{c.reason}</p>
                      <details>
                        <summary>Economics calculation</summary>
                        <pre>
                          {JSON.stringify(
                            {
                              currency: "USD",
                              stream_cost: c.stream_cost,
                              titles: c.economics,
                            },
                            null,
                            2,
                          )}
                        </pre>
                      </details>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h2>Seven-day schedule</h2>
          <select
            aria-label="Schedule channel"
            value={channel}
            onChange={(e) => {
              setChannel(e.target.value);
              setSlotOffset(0);
            }}
          >
            {channels.map((c) => (
              <option key={c.channel_id} value={c.channel_id}>
                {c.topic} · {c.territory} · {c.decision}
              </option>
            ))}
          </select>
          <p>
            {slots.total} exported slots · territory-local time. NO-GO channels
            export no schedule.
          </p>
          <div className="media-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Start</th>
                  <th>End</th>
                </tr>
              </thead>
              <tbody>
                {slots.items.map((s) => (
                  <tr key={`${s.channel_id}-${s.start_ts}`}>
                    <td>{s.title_id}</td>
                    <td>{s.start_ts}</td>
                    <td>{s.end_ts}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="media-toolbar">
            <Button
              variant="ghost"
              disabled={!slotOffset}
              onClick={() => setSlotOffset((n) => Math.max(0, n - 25))}
            >
              Earlier slots
            </Button>
            <Button
              variant="ghost"
              disabled={slotOffset + 25 >= slots.total}
              onClick={() => setSlotOffset((n) => n + 25)}
            >
              Later slots
            </Button>
          </div>
          <h2>Rights decisions</h2>
          <div className="media-toolbar">
            <label>
              Territory
              <input
                value={territory}
                placeholder="All territories"
                onChange={(e) => {
                  setTerritory(e.target.value.toUpperCase());
                  setOffset(0);
                }}
              />
            </label>
            <label>
              Rights label
              <select
                value={label}
                onChange={(e) => {
                  setLabel(e.target.value);
                  setOffset(0);
                }}
              >
                <option value="">All labels</option>
                {["cleared", "not_cleared", "unclear"].map((l) => (
                  <option key={l}>{l}</option>
                ))}
              </select>
            </label>
            <span>{rights.total} pairs</span>
          </div>
          <div className="media-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Territory</th>
                  <th>Rights</th>
                  <th>Reason</th>
                  <th>Source evidence</th>
                </tr>
              </thead>
              <tbody>
                {rights.items.map((r) => (
                  <tr key={`${r.title_id}-${r.territory}`}>
                    <td>{r.title_id}</td>
                    <td>{r.territory}</td>
                    <td>{r.rights}</td>
                    <td>{r.reason}</td>
                    <td>
                      {r.evidence.map((e: any, i: number) => (
                        <button
                          key={i}
                          className="media-link"
                          onClick={() => showEvidence(e)}
                        >
                          {e.id}
                        </button>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="media-toolbar">
            <Button
              variant="ghost"
              disabled={!offset}
              onClick={() => setOffset((n) => Math.max(0, n - 25))}
            >
              Previous pairs
            </Button>
            <Button
              variant="ghost"
              disabled={offset + 25 >= rights.total}
              onClick={() => setOffset((n) => n + 25)}
            >
              Next pairs
            </Button>
          </div>
        </>
      )}
    </main>
  );
  const runsView = (
    <main className="media-runs">
      <aside className="surface media-run-history">
        <h2>Actual runs</h2>
        {jobs.map((job) => (
          <button
            className="media-job"
            key={job.id}
            aria-pressed={activeId === job.id}
            onClick={() => {
              setActiveId(job.id);
              setOffset(0);
              setSlotOffset(0);
            }}
          >
            <strong>Revision {job.body.revision}</strong>
            <span>
              {job.state} · {new Date(job.updated * 1000).toLocaleString()}
            </span>
          </button>
        ))}
        {!jobs.length && <p>No runs yet.</p>}
      </aside>
      <section className="surface media-run-detail">
        <div className="media-toolbar">
          <h2>{active ? `Run ${active.state}` : "Choose a run"}</h2>
          <span className="media-spacer" />
          {running && (
            <Button
              variant="secondary"
              onClick={() =>
                action(async () => {
                  setActive(await mediaApi(`/runs/${activeId}/cancel`, "POST"));
                })
              }
            >
              Cancel run
            </Button>
          )}
          {active?.state === "complete" && (
            <Button onClick={() => setMode("report")}>Open report</Button>
          )}
        </div>
        {active?.body.error && <p role="alert">{active.body.error}</p>}
        <p>
          Model calls: {active?.body.model_calls ?? "pending"} · cost:{" "}
          {active?.body.cost_usd == null
            ? "pending"
            : money(active.body.cost_usd)}{" "}
          · rules with bounded review and safe fallback
        </p>
        <ol className="media-events">
          {events.map((event) => (
            <li key={event.seq}>
              <time>{new Date(event.at * 1000).toLocaleTimeString()}</time>
              <span>
                {event.body.text ??
                  `${event.body.step ?? "Run"}: ${event.body.kind} ${event.body.status ?? event.body.state ?? ""}`}
              </span>
            </li>
          ))}
        </ol>
        {active?.state === "complete" && (
          <div className="media-toolbar">
            <a href={`/api/media/runs/${activeId}/artifacts/results.json`}>
              Download results
            </a>
            <a href={`/api/media/runs/${activeId}/artifacts/record.json`}>
              Download run record
            </a>
          </div>
        )}
      </section>
    </main>
  );
  const manageView = (
    <main className="media-report surface">
      <div className="media-toolbar">
        <h2>Programming-head approvals</h2>
        <span className="media-spacer" />
        <Button
          variant="secondary"
          onClick={() =>
            action(async () => setProposals(await mediaApi("/proposals")))
          }
        >
          Refresh approvals
        </Button>
      </div>
      <p>
        Approval binds the exact rights, schedule, forecast, dataset, code and
        spec revision. It authorizes a local package only.
      </p>
      {!proposals.length && (
        <p>
          No proposals yet. Complete a run and request approval from its report.
        </p>
      )}
      {proposals.map((p) => (
        <article className="media-proposal" key={p.id} data-proposal-id={p.id}>
          <h3>
            Revision {p.body.revision} · {p.state}
          </h3>
          <p>
            {p.body.snapshot.channels.length} GO channels · expires{" "}
            {new Date(p.body.expires * 1000).toLocaleString()}
          </p>
          <details>
            <summary>Review exact proposal</summary>
            <pre>
              {JSON.stringify(
                {
                  digest: p.body.digest,
                  channels: p.body.snapshot.channels,
                  schedule: p.body.snapshot.schedule,
                  rights_pairs: p.body.snapshot.rights.length,
                },
                null,
                2,
              )}
            </pre>
          </details>
          {p.body.reason && <p>{p.body.reason}</p>}
          {p.body.status_reason && <p>{p.body.status_reason}</p>}
          {p.body.receipt && (
            <p>
              Published local package: {p.body.receipt.path} ·{" "}
              {Object.keys(p.body.receipt.files).length} files
            </p>
          )}
          <div className="media-toolbar">
            <Button
              variant="secondary"
              onClick={() => {
                setActiveId(p.body.run_id);
                setMode("report");
              }}
            >
              Open proposal run
            </Button>
            {actor?.role === "programming_head" &&
              actor?.email !== p.owner &&
              p.state === "pending" && (
                <>
                  <Button
                    loading={busy}
                    onClick={() =>
                      action(async () => {
                        await mediaApi(`/proposals/${p.id}/decision`, "POST", {
                          digest: p.body.digest,
                          approve: true,
                        });
                        setProposals(await mediaApi("/proposals"));
                      })
                    }
                  >
                    Approve exact proposal
                  </Button>
                  <Button
                    variant="secondary"
                    disabled={busy}
                    onClick={() =>
                      action(async () => {
                        const reason = window.prompt("Reason for rejection");
                        if (reason === null) return;
                        await mediaApi(`/proposals/${p.id}/decision`, "POST", {
                          digest: p.body.digest,
                          approve: false,
                          reason,
                        });
                        setProposals(await mediaApi("/proposals"));
                      })
                    }
                  >
                    Reject proposal
                  </Button>
                </>
              )}
            {p.state === "approved" && (
              <Button
                loading={busy}
                onClick={() =>
                  action(async () => {
                    const receipt = await mediaApi(
                      `/proposals/${p.id}/emit`,
                      "POST",
                    );
                    setNotice(
                      `Approved local package ${receipt.state}: ${Object.keys(receipt.body.files ?? {}).length} files`,
                    );
                  })
                }
              >
                Write approved local package
              </Button>
            )}
          </div>
        </article>
      ))}
    </main>
  );
  const view =
    mode === "report" ? (
      reportView
    ) : draft ? (
      <MediaOperations
        mode={mode === "runs" ? "runs" : "manage"}
        jobs={jobs}
        proposals={proposals}
        draft={draft}
        events={events}
        complete={
          currentExecution && active?.state === "complete"
        }
        currentRunId={currentExecution ? activeId : null}
        validated={
          validationCurrent
        }
        hasDataset={!!datasetId}
        onRun={() => action(run)}
        runDisabled={!canEdit || !datasetId || busy || !!running || dirty || !spec.subjectsPicked || !flow.graph.nodes.length}
        onDesign={() => {
          setMode("design");
          setSection("flow");
        }}
        onReport={(id) => {
          setActiveId(id);
          setMode("report");
        }}
        onManage={() => setMode("manage")}
      >
        {mode === "runs" ? runsView : manageView}
      </MediaOperations>
    ) : null;
  const validate = () =>
    action(async () => {
      checkGraph();
      if (dirty) throw new Error("Save your changes before validating the flow.");
      const result = await mediaApi(`/specs/${draft!.id}/validate`, "POST");
      setValidatedAt({ revision: result.revision, signature: graphSignature });
      setNotice(`Validated revision ${result.revision}`);
    });
  return (
    <ScopeContext.Provider value={scope}>
      <div className="studio media-connected-studio">
        <TopBar
          mode={mode}
          onModeChange={setMode}
          title={draft?.body.title ?? spec.title}
          version={draft?.revision}
          unsaved={dirty}
          renameDisabled={!canEdit}
          onRename={(title) => {
            if (!actor) return;
            if (!canEdit) {
              setError(
                "This shared draft is read-only for the programming head.",
              );
              return;
            }
            setDraft((d) => (d ? { ...d, body: { ...d.body, title } } : d));
            setSpec((s) => ({ ...s, title }));
          }}
          owner={draft?.owner ?? actor?.email ?? spec.owner}
          graph={flow.graph}
          spec={spec}
          stage="draft"
          onGoLive={() => setMode("manage")}
          onShowStep={(id) => {
            setMode("design");
            if (id.startsWith("spec:")) setSection("flow");
            else flow.select(id);
          }}
          assistantOpen={assistantOpen}
          onAssistant={() => setAssistantOpen((x) => !x)}
          share={
            draft
              ? {
                  url: `${window.location.origin}/?media-spec=${encodeURIComponent(draft.id)}`,
                  description:
                    "Saved Media draft. Only its author and authorized programming heads can open it after connecting to the local workspace.",
                }
              : undefined
          }
          publicationPanel={
            <div className="share">
              <strong>Media local launch</strong>
              <p className="muted small">
                Launch decisions and programming-head approval are reviewed in
                Manage. An approved exact proposal writes a local package only.
              </p>
              <p className="muted small">
                {active?.state === "complete"
                  ? `${summary?.go_channels ?? 0} GO channels in the selected run`
                  : "Complete a saved Media run before requesting approval."}
              </p>
              <Button size="sm" onClick={() => setMode("manage")}>
                Review approvals
              </Button>
            </div>
          }
          actions={
            <>
              {actor && (
                <>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={!draft || !canEdit || busy || !dirty}
                    onClick={() => action(save)}
                  >
                    Save draft
                  </Button>
                </>
              )}
            </>
          }
        />
        <div className="media-status-line">
          {error && (
            <div className="media-message media-error" role="alert">
              {error}
            </div>
          )}
          {notice && (
            <div className="media-message" role="status">
              {notice}
            </div>
          )}
        </div>
        <div className="studio__frame">
          {!actor ? (
            <main className="media-entry" aria-label="Opening Media workspace">
              {error ? (
                <Button variant="secondary" onClick={() => action(load)}>Retry opening workspace</Button>
              ) : (
                <p role="status">Opening your Media workspace…</p>
              )}
            </main>
          ) : !catalog || !draft ? (
            <p role="status">Loading the saved Media workspace…</p>
          ) : (
            <MediaStudioFrame
              mode={mode}
              onMode={setMode}
              flow={flow}
              library={
                <LibraryPanel
                  flow={flow}
                  onAdd={(type) => flow.addAfter(type, flow.selected)}
                  useCase={{
                    title: draft.body.title,
                    goal: String(spec.values.goal ?? ""),
                    owner: draft.owner,
                  }}
                  onUseCase={(u) => {
                    if (!canEdit) return;
                    setDraft((d) =>
                      d ? { ...d, body: { ...d.body, title: u.title } } : d,
                    );
                    setSpec((s) => ({
                      ...s,
                      title: u.title,
                      values: { ...s.values, goal: u.goal },
                    }));
                  }}
                  validated={validationCurrent}
                  section={section}
                  onSection={setSection}
                  spec={spec}
                  onSpec={setSpec}
                  readOnly={!canEdit}
                  dataContent={dataControls}
                  dataAdapter={{ onSelectTable: showTableSource, kpis: dataKpis }}
                  outlineOrder={catalog.workflow.steps.map((step: any) => step.id)}
                  ownerReadOnly
                />
              }
              canvas={
                <>
                  <Canvas
                    flow={flow}
                    run={stateMap}
                    runMs={runMs}
                    checks={
                      validationCurrent
                        ? { waiting: 0, text: "Media flow valid" }
                        : null
                    }
                    onValidate={validate}
                    onSimulate={() => action(run)}
                    runDisabled={
                      !canEdit ||
                      !datasetId ||
                      busy ||
                      !!running ||
                      dirty ||
                      !spec.subjectsPicked ||
                      !flow.graph.nodes.length
                    }
                    simulating={!!running}
                    simulated={currentExecution && active?.state === "complete"}
                    emptyState={{
                      title: spec.subjectsPicked
                        ? "Compose the Media flow"
                        : "Choose a Media subject area",
                      text: spec.subjectsPicked
                        ? "Start from the Media template to compose its required stages."
                        : "Choose a Media subject area in Blocks and review its tables and KPIs. The launch template includes all required data stages.",
                      label: spec.subjectsPicked
                        ? "Compose Media flow"
                        : "Choose a subject area",
                      onStart: spec.subjectsPicked
                        ? compose
                        : () => setSection("blocks"),
                    }}
                    onTemplate={compose}
                    availableTemplates={[mediaTemplate]}
                  />
                </>
              }
              properties={
                selected && (
                  <PropertiesPanel
                    key={selected.id}
                    flow={flow}
                    node={selected}
                    onClose={() => flow.select(null)}
                    runtime={{
                      settings: descriptor?.settings ?? {
                        approval: "Programming head",
                      },
                      inputSchema: descriptor?.input_schema ?? {},
                      outputSchema: descriptor?.output_schema ?? {},
                      output: stepOutput,
                    }}
                  />
                )
              }
              assistant={
                <AssistantPanel
                  engine={guide}
                  messages={messages}
                  onMessages={setMessages}
                  onAction={() => false}
                  onShowStep={(id) => {
                    setMode("design");
                    flow.select(id);
                  }}
                  onClose={() => setAssistantOpen(false)}
                />
              }
              assistantOpen={assistantOpen}
              view={view}
              runPanel={
                runOpen ? (
                  <RunPanel
                    graph={flow.graph}
                    title={draft.body.title}
                    spec={spec}
                    runs={[]}
                    running={!!running}
                    onStart={() => action(run)}
                    onShowStep={(id) => flow.select(id)}
                    onClose={() => setRunOpen(false)}
                    tab={runTab}
                    onTab={setRunTab}
                    startDisabled={!canEdit || !datasetId || busy || !!running || dirty || !spec.subjectsPicked || !flow.graph.nodes.length}
                    connected={{
                      payload: (
                        <div className="runpanel__pad">
                          <CodeBlock
                            code={JSON.stringify(
                              {
                                spec_id: draft.id,
                                revision: draft.revision,
                                dataset_id: datasetId,
                                as_of_date: dataset?.body.meta.as_of_date,
                                dry_run: true,
                              },
                              null,
                              2,
                            )}
                            language="json"
                            copyable
                          />
                        </div>
                      ),
                      triggers: (
                        <div className="runpanel__pad">
                          <h3>On-demand Media run</h3>
                          <p>
                            Test run explicitly starts the saved revision
                            against its registered snapshot. Launch dates come
                            from the dataset clock.
                          </p>
                        </div>
                      ),
                      errors: (
                        <div className="runpanel__pad">
                          <h3>Run errors and holds</h3>
                          <p>
                            {active?.body.error ||
                              error ||
                              "No worker error recorded for the selected run."}
                          </p>
                          <p>
                            NO-GO and unclear rights remain visible in Report.
                            They are business outcomes, not hidden run failures.
                          </p>
                        </div>
                      ),
                      timeline: (
                        <div className="runpanel__pad">
                          <ol>
                            {events
                              .filter(
                                (e) =>
                                  e.body.kind === "step_started" ||
                                  e.body.kind === "step_finished",
                              )
                              .map((e) => (
                                <li key={e.seq}>
                                  <button
                                    className="ui-button"
                                    onClick={() => flow.select(e.body.step)}
                                  >
                                    {e.body.step}
                                  </button>{" "}
                                  ·{" "}
                                  {e.body.kind === "step_started"
                                    ? "started"
                                    : e.body.status}
                                </li>
                              ))}
                          </ol>
                        </div>
                      ),
                      runs: runsView,
                    }}
                  />
                ) : null
              }
            />
          )}
        </div>
        {evidence && (
          <div
            className="media-modal"
            role="dialog"
            aria-modal="true"
            aria-label="Source evidence"
            onKeyDown={(event) => {
              if (event.key === "Escape") setEvidence(null);
              if (event.key === "Tab") {
                event.preventDefault();
                document
                  .querySelector<HTMLButtonElement>(".media-modal button")
                  ?.focus();
              }
            }}
          >
            <section className="surface">
              <div className="media-toolbar">
                <h2>{evidence.id}</h2>
                <span className="media-spacer" />
                <Button variant="secondary" onClick={() => setEvidence(null)}>
                  Close evidence
                </Button>
              </div>
              <p>{evidence.source}</p>
              <pre>
                {evidence.text ?? JSON.stringify(evidence.row, null, 2)}
              </pre>
            </section>
          </div>
        )}
      </div>
    </ScopeContext.Provider>
  );
}
