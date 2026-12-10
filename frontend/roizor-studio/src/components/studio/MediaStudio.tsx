import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas } from "./Canvas";
import { MediaOperations } from "./MediaOperations";
import { MediaReport, place, type Insights } from "./MediaReport";
import { Icon } from "./Icon";
import { displayTitle } from "@/lib/blockInfo";
import { Loading } from "./Loading";
import { Badge } from "@/components/ui/badge";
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
import { ArrowRightIcon, CircleCheckIcon, CircleXIcon, ClockIcon, CodeIcon, DatabaseIcon, PackageCheckIcon, RefreshCwIcon, ShieldCheckIcon, UserCheckIcon } from "@/lib/icons";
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
      // The block's own declaration: the tables it reads (column lists dropped) and writes, and whether it may
      // call a model (with its limit) or waits for a person
      io: {
        // Only named tables and documents count ("raw.titles (…)", "documents contracts/*.md"); a line of prose
        // such as "public Media tables and declared inputs" means it works on what the steps before it hand on
        reads: ((descriptor?.manifest?.data_needed ?? []) as string[])
          .map((t) => t.match(/^(?:documents\s+\S+|[a-z_]+\.[a-z_]+)/)?.[0])
          .filter((t): t is string => !!t),
        writes: (descriptor?.manifest?.writes ?? []) as string[],
        model: s.settings?.use_model ? (s.settings?.max_model_calls ?? true) : undefined,
        approval: s.type === "approval" || !!descriptor?.manifest?.needs_approval,
      },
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
  const [insights, setInsights] = useState<Insights | null>(null);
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
  const [label, setLabel] = useState("cleared"); // Rights decisions open on the cleared pairs
  const [territory, setTerritory] = useState("");
  const [offset, setOffset] = useState(0);
  const [slotOffset, setSlotOffset] = useState(0);
  const [rightsQuery, setRightsQuery] = useState("");
  const [slotDay, setSlotDay] = useState("");
  const [slotQuery, setSlotQuery] = useState("");
  // Typed searches reach the server once typing pauses, not on every key
  const rightsSearch = useDebounced(rightsQuery);
  const slotSearch = useDebounced(slotQuery);
  const [rightsBusy, setRightsBusy] = useState(false);
  const [slotsBusy, setSlotsBusy] = useState(false);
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
      // The report's findings and rights charts need these; without them it still opens
      mediaApi<Insights>(`/runs/${activeId}/insights`).catch(() => null),
    ]).then(([summary, r, ins]) => {
        if (!closed) {
          setSummary(summary);
          setInsights(ins);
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
    setRightsBusy(true);
    mediaApi(
      `/runs/${activeId}/records/rights?offset=${offset}&limit=25&label=${encodeURIComponent(label)}&territory=${encodeURIComponent(territory)}&q=${encodeURIComponent(rightsSearch)}`,
    )
      .then((r) => !closed && setRights(r))
      .catch((e) => !closed && setError(e.message))
      .finally(() => !closed && setRightsBusy(false));
    return () => {
      closed = true;
    };
  }, [activeId, active?.id, active?.state, offset, label, territory, rightsSearch]);
  useEffect(() => {
    if (
      !activeId ||
      active?.id !== activeId ||
      active?.state !== "complete" ||
      !channel
    )
      return;
    let closed = false;
    setSlotsBusy(true);
    mediaApi(
      `/runs/${activeId}/records/schedule?channel_id=${channel}&offset=${slotOffset}&limit=25&day=${slotDay}&q=${encodeURIComponent(slotSearch)}`,
    )
      .then((r) => !closed && setSlots(r))
      .catch((e) => !closed && setError(e.message))
      .finally(() => !closed && setSlotsBusy(false));
    return () => {
      closed = true;
    };
  }, [activeId, active?.id, active?.state, channel, slotOffset, slotDay, slotSearch]);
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
  /** Why Test run is off, in words (the first thing to fix); empty while it can be pressed or is only busy */
  const runWhy = !actor
    ? "the Media service isn't connected. Start it with make media-api."
    : !canEdit
      ? "only the draft's author can run it."
      : !flow.graph.nodes.length
        ? "compose the Media flow first."
        : !spec.subjectsPicked
          ? "pick the Media subject area first."
          : !datasetId
            ? "no dataset is registered. Open the Data tab and press Register dataset."
            : dirty
              ? "save the draft first: a run uses the saved revision."
              : running
                ? "a run is already in progress."
                : "";
  /** Why "Request approval" is off, in words; empty when it can be pressed */
  const approveWhy =
    active?.owner !== actor?.email
      ? "Only the person who ran it can request approval."
      : dirty
        ? "Save the draft first: approval needs the saved revision that ran."
        : !spec.subjectsPicked
          ? "Pick the Media subject area first."
          : draft?.id !== active?.body.spec_id || draft?.revision !== active?.body.revision
            ? "The flow has changed since this run. Run it again to request approval."
            : "";
  const reportView = (
    <main className="media-report surface">
      {active?.state !== "complete" ? (
        <div className="mrep-empty">
          <h2>No report yet</h2>
          <p>
            The report appears after a complete run. Register a dataset in the
            Data tab, save and validate the flow, then press Test run. Partial,
            failed and cancelled runs can't create a launch proposal.
          </p>
          <Button variant="secondary" size="sm" onClick={() => setMode("design")}>
            Back to the flow
          </Button>
        </div>
      ) : loadedReportId !== activeId ? (
        <Loading kind="report" label="Loading the report…" />
      ) : (
        <MediaReport
          runId={activeId}
          run={{
            revision: active.body.revision,
            datasetAsOf: active.body.dataset_as_of,
            updated: active.updated,
            modelCalls: active.body.model_calls,
            costUsd: active.body.cost_usd,
          }}
          summary={summary}
          channels={channels}
          rights={rights}
          insights={insights}
          rightsBusy={rightsBusy}
          slotsBusy={slotsBusy}
          slots={slots}
          channel={channel}
          onChannel={setChannel}
          label={label}
          onLabel={setLabel}
          territory={territory}
          onTerritory={setTerritory}
          offset={offset}
          onOffset={setOffset}
          slotOffset={slotOffset}
          onSlotOffset={setSlotOffset}
          rightsQuery={rightsQuery}
          onRightsQuery={setRightsQuery}
          slotDay={slotDay}
          onSlotDay={setSlotDay}
          slotQuery={slotQuery}
          onSlotQuery={setSlotQuery}
          onEvidence={showEvidence}
          onStep={(id) => {
            setMode("design");
            flow.select(id);
          }}
          onManage={() => setMode("manage")}
          approve={{
            busy,
            disabled: !!approveWhy,
            why: approveWhy,
            onClick: () =>
              action(async () => {
                await mediaApi(`/runs/${activeId}/proposals`, "POST", {
                  revision: draft!.revision,
                });
                setProposals(await mediaApi("/proposals"));
                setMode("manage");
              }),
          }}
        />
      )}
    </main>
  );
  const [showLog, setShowLog] = useState(false);
  const RUN_STATE: Record<string, { label: string; tone: "success" | "danger" | "info" | "warning" | "neutral"; icon: typeof ClockIcon }> = {
    complete: { label: "Complete", tone: "success", icon: CircleCheckIcon },
    failed: { label: "Failed", tone: "danger", icon: CircleXIcon },
    cancelled: { label: "Cancelled", tone: "neutral", icon: CircleXIcon },
    queued: { label: "Queued", tone: "info", icon: ClockIcon },
    running: { label: "Running", tone: "info", icon: RefreshCwIcon },
    cancel_requested: { label: "Cancelling", tone: "warning", icon: ClockIcon },
  };
  const runState = (state?: string) => RUN_STATE[state ?? ""] ?? { label: (state ?? "Unknown").replace(/^./, (c) => c.toUpperCase()), tone: "neutral" as const, icon: ClockIcon };
  // One row per step of the run, in the order it reached them, with how it ended and how long it took
  const runSteps: { id: string; status: string; seconds?: number }[] = [];
  events.forEach(({ body }) => {
    if (body.kind === "step_started" && !runSteps.some((x) => x.id === body.step)) runSteps.push({ id: body.step, status: "running" });
    if (body.kind === "step_finished") {
      const row = runSteps.find((x) => x.id === body.step) ?? (runSteps.push({ id: body.step, status: "" }), runSteps[runSteps.length - 1]);
      row.status = body.status ?? "ok";
      row.seconds = body.seconds;
    }
  });
  const runSeconds = runSteps.reduce((t, x) => t + (x.seconds ?? 0), 0);
  const stepCount = flow.graph.nodes.length;
  const runsView = (
    <main className="media-runs">
      <aside className="surface media-run-history">
        <h2>Run history</h2>
        {jobs.map((job) => {
          const st = runState(job.state);
          return (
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
              <span className="media-job__top">
                <strong>Revision {job.body.revision}</strong>
                <Badge tone={st.tone} icon={st.icon}>{st.label}</Badge>
              </span>
              <span>{new Date(job.updated * 1000).toLocaleString()}</span>
            </button>
          );
        })}
        {!jobs.length && <p className="muted small">No runs yet. Press Test run on the canvas to start one.</p>}
      </aside>
      <section className="surface media-run-detail">
        {!active ? (
          <p className="muted">Choose a run on the left to see its steps.</p>
        ) : (
          <>
            <div className="media-run-head">
              <div>
                <h2>
                  {`Revision ${active.body.revision}`} <Badge tone={runState(active.state).tone} icon={runState(active.state).icon}>{runState(active.state).label}</Badge>
                </h2>
                <p className="muted small">{`${new Date((events[0]?.at ?? active.updated) * 1000).toLocaleString()} · dry run, nothing is published`}</p>
              </div>
              <span className="media-spacer" />
              {running && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    action(async () => {
                      setActive(await mediaApi(`/runs/${activeId}/cancel`, "POST"));
                    })
                  }
                >
                  Cancel run
                </Button>
              )}
              {active.state === "complete" && (
                <Button variant="primary" size="sm" icon={<Icon icon={ArrowRightIcon} />} onClick={() => setMode("report")}>
                  Open report
                </Button>
              )}
            </div>
            {active.body.error && <p role="alert" className="media-run-error">{active.body.error}</p>}
            <dl className="media-run-stats">
              <div><dt>Steps finished</dt><dd>{`${runSteps.filter((x) => x.status && x.status !== "running").length} of ${stepCount}`}</dd></div>
              <div><dt>Time</dt><dd>{runSeconds ? `${runSeconds.toFixed(1)} s` : "–"}</dd></div>
              <div><dt>Model calls</dt><dd>{active.body.model_calls ?? "–"}</dd></div>
              <div><dt>Model cost</dt><dd>{active.body.cost_usd == null ? "–" : money(active.body.cost_usd)}</dd></div>
            </dl>
            {running && <progress className="media-run-progress" max={stepCount || 1} value={runSteps.filter((x) => x.status !== "running").length} aria-label="Run progress" />}
            <ol className="media-run-steps">
              {runSteps.map((x, i) => {
                const tone = x.status === "ok" ? "success" : x.status === "failed" ? "danger" : x.status === "running" ? "info" : "neutral";
                const label = x.status === "ok" ? "Done" : x.status === "failed" ? "Failed" : x.status === "running" ? "Running" : "Skipped";
                const icon = x.status === "ok" ? CircleCheckIcon : x.status === "failed" ? CircleXIcon : x.status === "running" ? RefreshCwIcon : ClockIcon;
                return (
                  <li key={x.id}>
                    <span className="media-run-steps__n">{i + 1}</span>
                    <button className="media-run-steps__name" onClick={() => { setMode("design"); flow.select(x.id); }} title="Show this step on the canvas">
                      {displayTitle(flow.graph.nodes.find((n) => n.id === x.id)?.title ?? x.id)}
                    </button>
                    <Badge tone={tone} icon={icon}>{label}</Badge>
                    <span className="media-run-steps__t">{x.seconds == null ? "" : x.seconds < 1 ? `${Math.round(x.seconds * 1000)} ms` : `${x.seconds.toFixed(2)} s`}</span>
                  </li>
                );
              })}
              {!runSteps.length && <li className="muted small">Waiting for the first step…</li>}
            </ol>
            <div className="media-run-foot">
              <Button variant="ghost" size="sm" aria-expanded={showLog} onClick={() => setShowLog((v) => !v)}>
                {showLog ? "Hide the full log" : `Show the full log (${events.length} lines)`}
              </Button>
              <span className="media-spacer" />
              {active.state === "complete" && (
                <>
                  <a className="ui-button" data-variant="secondary" data-size="sm" href={`/api/media/runs/${activeId}/artifacts/results.json`} download>
                    Download results
                  </a>
                  <a className="ui-button" data-variant="secondary" data-size="sm" href={`/api/media/runs/${activeId}/artifacts/record.json`} download>
                    Download run record
                  </a>
                </>
              )}
            </div>
            {showLog && (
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
            )}
          </>
        )}
      </section>
    </main>
  );
  const [openProposal, setOpenProposal] = useState<string | null>(null);
  const refreshProposals = () => action(async () => setProposals(await mediaApi("/proposals")));
  const PROPOSAL: Record<string, { label: string; tone: "warning" | "success" | "danger" | "purple"; icon: typeof ClockIcon }> = {
    pending: { label: "Waiting for approval", tone: "warning", icon: ClockIcon },
    approved: { label: "Approved", tone: "success", icon: CircleCheckIcon },
    rejected: { label: "Rejected", tone: "danger", icon: CircleXIcon },
    published: { label: "Package written", tone: "purple", icon: PackageCheckIcon },
  };
  const expiresIn = (t: number) => {
    const h = Math.round((t - Date.now() / 1000) / 3600);
    return h <= 0 ? "expired" : h < 48 ? `expires in ${h} h` : `expires in ${Math.round(h / 24)} days`;
  };
  const manageView = (
    <section className="mops__card" aria-labelledby="mops-approvals">
      <div className="mops__card-head">
        <div>
          <h2 id="mops-approvals">Approvals</h2>
          <p className="mops__card-sub">
            The programming head approves a run's exact channels, schedules and rights. Approval writes a local package only.
          </p>
        </div>
        <Button variant="ghost" size="sm" icon={<Icon icon={RefreshCwIcon} size={14} />} onClick={refreshProposals} disabled={busy}>
          Refresh
        </Button>
      </div>
      {!proposals.length && (
        <div className="mops__empty">
          <Icon icon={UserCheckIcon} size={22} />
          <strong>No approval requests yet</strong>
          <span>Run the flow, then choose Request approval in the report.</span>
        </div>
      )}
      {proposals.map((p) => {
        const st = PROPOSAL[p.state] ?? { label: p.state, tone: "warning" as const, icon: ClockIcon };
        const chans: any[] = p.body.snapshot.channels ?? [];
        const marginSum = chans.reduce((a, c) => a + (c.revenue - c.cost), 0);
        const canDecide = actor?.role === "programming_head" && actor?.email !== p.owner && p.state === "pending";
        const open = openProposal === p.id;
        return (
          <article className="mops__proposal" key={p.id} data-proposal-id={p.id}>
            <header className="mops__proposal-head">
              <Badge tone={st.tone} icon={st.icon}>{st.label}</Badge>
              <strong>{`Revision ${p.body.revision}`}</strong>
              <span className="mops__muted">{`Requested by ${p.owner}${p.state === "pending" ? ` · ${expiresIn(p.body.expires)}` : ""}`}</span>
            </header>
            <dl className="mops__stats">
              <div><dt>Go channels</dt><dd>{chans.length}</dd></div>
              <div><dt>Schedule slots</dt><dd>{(p.body.snapshot.schedule ?? []).length.toLocaleString("en-US")}</dd></div>
              <div><dt>Rights pairs</dt><dd>{(p.body.snapshot.rights ?? []).length.toLocaleString("en-US")}</dd></div>
              <div><dt>Launch-week margin</dt><dd>{new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 1 }).format(marginSum)}</dd></div>
            </dl>
            <ul className="mops__chips" aria-label="Channels in this request">
              {chans.map((c) => (
                <li key={c.channel_id}>
                  {c.topic}
                  <small>{place(c.territory)}</small>
                </li>
              ))}
            </ul>
            {(p.body.reason || p.body.status_reason) && <p className="mops__note">{p.body.reason || p.body.status_reason}</p>}
            {p.body.receipt && (
              <p className="mops__note mops__note--ok">
                <Icon icon={PackageCheckIcon} size={15} />
                {`Local package written to ${p.body.receipt.path} · ${Object.keys(p.body.receipt.files).length} files`}
              </p>
            )}
            {open && (
              <pre className="mops__json">
                {JSON.stringify(
                  { digest: p.body.digest, channels: chans.map((c) => c.channel_id), schedule_slots: (p.body.snapshot.schedule ?? []).length, rights_pairs: (p.body.snapshot.rights ?? []).length, dataset: p.body.snapshot.dataset_id },
                  null,
                  2,
                )}
              </pre>
            )}
            <footer className="mops__proposal-foot">
              <Button
                variant="secondary"
                size="sm"
                icon={<Icon icon={ArrowRightIcon} size={14} />}
                onClick={() => {
                  setActiveId(p.body.run_id);
                  setMode("report");
                }}
              >
                Open report
              </Button>
              <Button variant="ghost" size="sm" icon={<Icon icon={CodeIcon} size={14} />} aria-expanded={open} onClick={() => setOpenProposal(open ? null : p.id)}>
                {open ? "Hide exact proposal" : "Exact proposal"}
              </Button>
              <span className="media-spacer" />
              {canDecide && (
                <>
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={<Icon icon={CircleXIcon} size={14} />}
                    disabled={busy}
                    onClick={() =>
                      action(async () => {
                        const reason = window.prompt("Reason for rejection");
                        if (reason === null) return;
                        await mediaApi(`/proposals/${p.id}/decision`, "POST", { digest: p.body.digest, approve: false, reason });
                        setProposals(await mediaApi("/proposals"));
                      })
                    }
                  >
                    Reject
                  </Button>
                  <Button
                    size="sm"
                    icon={<Icon icon={CircleCheckIcon} size={14} />}
                    loading={busy}
                    onClick={() =>
                      action(async () => {
                        await mediaApi(`/proposals/${p.id}/decision`, "POST", { digest: p.body.digest, approve: true });
                        setProposals(await mediaApi("/proposals"));
                      })
                    }
                  >
                    Approve
                  </Button>
                </>
              )}
              {p.state === "pending" && !canDecide && (
                <span className="mops__muted">{actor?.email === p.owner ? "A programming head other than you approves this." : "Only a programming head can approve."}</span>
              )}
              {p.state === "approved" && (
                <Button
                  size="sm"
                  icon={<Icon icon={PackageCheckIcon} size={14} />}
                  loading={busy}
                  onClick={() =>
                    action(async () => {
                      const receipt = await mediaApi(`/proposals/${p.id}/emit`, "POST");
                      setNotice(`Approved local package ${receipt.state}: ${Object.keys(receipt.body.files ?? {}).length} files`);
                      setProposals(await mediaApi("/proposals"));
                    })
                  }
                >
                  Write launch package
                </Button>
              )}
            </footer>
          </article>
        );
      })}
    </section>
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
            error ? (
              <main className="media-entry" aria-label="Opening Media workspace">
                <Button variant="secondary" onClick={() => action(load)}>Retry opening workspace</Button>
              </main>
            ) : (
              <Loading kind="studio" label="Opening your Media workspace…" />
            )
          ) : !catalog || !draft ? (
            <Loading kind="studio" label="Loading your saved workspace…" />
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
                    runWhy={runWhy}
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

/** `value`, once it has stayed the same for `ms` */
function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = window.setTimeout(() => setV(value), ms);
    return () => window.clearTimeout(t);
  }, [value, ms]);
  return v;
}
