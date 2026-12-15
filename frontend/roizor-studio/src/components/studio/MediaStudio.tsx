import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas } from "./Canvas";
import { MediaOperations } from "./MediaOperations";
import { FastSetup } from "./FastSetup";
import { FastReport } from "./FastReport";
import { PredictReport } from "./PredictReport";
import { TrendsReport } from "./TrendsReport";
import { Icon } from "./Icon";
import { displayTitle } from "@/lib/blockInfo";
import { Loading } from "./Loading";
import { Badge } from "@/components/ui/badge";
import { RunPanel, type RunTab } from "./RunPanel";
import { RunErrorsTab, RunPayloadTab, RunTimelineTab, RunTriggersTab } from "./MediaRunTabs";
import { TextField } from "@/components/ui/text-field";
import { Select } from "@/components/ui/select";
import { TopBar, type Mode } from "./TopBar";
import { LibraryPanel } from "./LibraryPanel";
import { PanelSection, PropertiesPanel } from "./PropertiesPanel";
import { MediaStudioFrame } from "./MediaStudioFrame";
import type { Template } from "@/data/taxonomy";
import { Button } from "@/components/ui/button";
import { ArrowRightIcon, CircleCheckIcon, CircleXIcon, ClockIcon, DatabaseIcon, ListChecksIcon, PlayIcon, RefreshCwIcon, ShieldCheckIcon } from "@/lib/icons";
import { blockTypes } from "@/data/studio-mock";
import { ScopeContext, scopeOf } from "@/lib/intake";
import { useFlow } from "@/lib/useFlow";
import { setSpec, type Spec } from "@/lib/spec";
import { useSession } from "@/lib/session";
import { contextVersion } from "@/lib/useRagAssistant";
import type { AssistantSelection } from "@/lib/assistantApi";
import type { AssistantEngine } from "./AssistantPanel";
import { mediaChartAnswer, mediaChartWanted } from "@/lib/mediaCharts";
import { ScopedAssistantPanel } from "@/components/studio/ScopedAssistantPanel";
import { draftPreview } from "@/lib/useRagAssistant";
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
import { Placeholder } from "./Placeholder";
export const mediaStarter = (): Spec => ({
  kind: "decision",
  area: "media",
  title: "FAST channels",
  owner: "",
  subjects: ["media-fast"],
  mediaSubjectVersion: 4,
  subjectsPicked: true,
  mediaFlowConfirmed: true,
  values: {
    goal: "Plan the week of the FAST channels of one language from the trending themes and the festival calendar, and plan the ads of every break.",
    decision:
      "Per channel: its themes, its seven-day schedule and the ads of every break.",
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
/** Predict: the coming festivals and ceremonies, and the themes each channel should lean on. A pipeline of its own */
export const predictStarter = (): Spec => ({
  pipeline: "predict",
  kind: "decision",
  area: "media",
  title: "Predict",
  owner: "",
  subjects: ["media-predict"],
  mediaSubjectVersion: 4,
  subjectsPicked: true,
  mediaFlowConfirmed: true,
  values: {
    goal: "Look ahead for festivals, ceremonies and national days, and suggest which themes each channel should lean on.",
    decision: "Per channel and event: the themes that fit, and whether the channel plans them.",
    kpis: ["Trend uplift"],
  },
  touched: ["goal", "decision", "kpis"],
  graph: null,
});
/** Trends: what the regions search, watch and read, as records with a theme (trends.csv). A pipeline of its own */
export const trendsStarter = (): Spec => ({
  pipeline: "trends",
  kind: "analytics",
  area: "media",
  title: "Trends",
  owner: "",
  subjects: ["media-trends"],
  mediaSubjectVersion: 4,
  subjectsPicked: true,
  mediaFlowConfirmed: true,
  values: {
    goal: "Build trends.csv: one record for each thing the regions searched, watched or read, from the news, Google searches, YouTube and Google's trending lists, each with a theme.",
    kpis: ["Trend uplift"],
    recipients: ["Programming team"],
    channel: "Dashboard only",
    frequency: "On demand",
  },
  touched: ["goal", "kpis"],
  graph: null,
});
/** A step's settings, for the properties panel: the block's own, with the value this template gives each (else its default) */
function settingsOf(descriptor: any): { name: string; value: unknown; description: string; set: boolean }[] {
  const given: Record<string, unknown> = descriptor?.settings ?? {};
  const own: Record<string, { default: unknown; description?: string }> = descriptor?.manifest?.settings ?? {};
  if (descriptor?.approval) return [{ name: "approver", value: "Programming head", description: "Who approves the launch", set: true }];
  return Object.entries(own).map(([name, spec]) => ({
    name,
    value: name in given ? given[name] : spec.default,
    description: spec.description ?? "",
    set: name in given,
  }));
}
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
    const col = ["prompts", "filter", "split", "slots", "rights", "events", "themes", "rules", "topics", "news", "searches", "videos", "trending"].includes(id) ? 1 : 2;
    const index = used[col] ?? 0;
    used[col] = index + 1;
    const type = `media-${id}`;
    const descriptor = catalog.blocks.find((b) => b.step_id === id);
    const title = (s.block as string).replace(/^(fast|predict|trends)_/, "").replaceAll("_", " ");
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
            : id.includes("valid") || id.includes("verif") || id === "theme_titles_checked"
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
  // One simple chain, in the order the steps run. What each step reads from the ones before it (the $step.field
  // references in the workflow) is protected by the server and is not drawn: those lines only crossed each other.
  steps.forEach((s, i) => {
    if (i > 0) connect(steps[i - 1].id, s.id);
  });
  return { nodes, edges };
}
export default function MediaStudio({ spec }: { spec: Spec }) {
  const pipeline = spec.pipeline ?? "fast";
  const pipelineTitle = { fast: "FAST channels", predict: "Predict", trends: "Trends" }[pipeline];
  const studioSession = useSession();
  const evidenceFocus = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (spec.mediaSubjectVersion !== 4)
      setSpec((s) => ({
        ...s,
        subjects: [`media-${pipeline}`],
        mediaSubjectVersion: 4,
      }));
  }, [spec.mediaSubjectVersion]);
  const [actor, setActor] = useState<any>(null);
  const [catalog, setCatalog] = useState<MediaCatalog | null>(null);
  const [draft, setDraft] = useState<MediaObject | null>(null);
  const [savedDraft, setSavedDraft] = useState<MediaObject | null>(null);
  const [datasets, setDatasets] = useState<MediaObject[]>([]);
  const [datasetId, setDatasetId] = useState("");
  const [datasetPath, setDatasetPath] = useState("data/out/in");
  const [jobs, setJobs] = useState<MediaObject[]>([]);
  const [activeId, setActiveId] = useState(
    localStorage.getItem("media-active-run") ?? "",
  );
  const [active, setActive] = useState<MediaObject | null>(null);
  const [events, setEvents] = useState<MediaEvent[]>([]);
  const proposals: MediaObject[] = [];
  const [evidence, setEvidence] = useState<any>(null);
  // In a pipeline the Assistant is open from the start, beside the canvas; the left menu starts collapsed
  // (MediaStudioFrame) to make room for it
  const [assistantOpen, setAssistantOpen] = useState(true);
  const [mode, setMode] = useState<Mode>("design");
  const [section, setSection] = useState("blocks");
  const [runOpen, setRunOpen] = useState(false);
  const [runTab, setRunTab] = useState<RunTab>("runs");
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
                "media-fast": ["prompts", "filter", "split", "slots", "rights", "status", "pool", "week", "ads"],
                "media-predict": ["prompts", "events", "themes", "rules", "agent", "decide", "write"],
                "media-trends": ["prompts", "topics", "news", "searches", "videos", "trending", "records", "tag", "check", "write"],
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
  const wrongPipeline = !!savedDraft && !!catalog && savedDraft.body.workflow?.name !== catalog.workflow.name;
  const dirty = !!savedDraft && !!draft && !!catalog && (
    wrongPipeline ||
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
  const workspaceLoad = useRef(0);
  const load = async () => {
    const generation = ++workspaceLoad.current;
    const who = await mediaApi("/session", "POST", {
      email: studioSession?.email ?? spec.owner,
    });
    let [cat, saved, data, runs] = await Promise.all([
      mediaApi<MediaCatalog>(`/catalog?pipeline=${pipeline}`),
      mediaApi<MediaObject[]>("/specs"),
      mediaApi<MediaObject[]>("/datasets"),
      mediaApi<MediaObject[]>("/runs"),
    ]);
    // The Studio opens the person's newest draft of this pipeline (the list is newest first). A shared link
    // (another person's draft) keeps its own id.
    const newestArchive = saved.find((s) => s.owner === who.email && s.body.title === pipelineTitle);
    const shared = !!spec.mediaSpecId && !saved.some((s) => s.id === spec.mediaSpecId);
    const current =
      (spec.mediaSpecId && (shared || !newestArchive)
        ? (saved.find((s) => s.id === spec.mediaSpecId) ??
          // A draft saved in this browser by someone else (or since deleted) is "not found": fall back to this person's own
          (await mediaApi<MediaObject>(
            `/specs/${encodeURIComponent(spec.mediaSpecId)}`,
          ).catch((e) => {
            if (e instanceof MediaApiError && e.status === 404) return newestArchive;
            throw e;
          })))
        : newestArchive) ??
      (await mediaApi<MediaObject>("/specs", "POST", {
        title: spec.title,
        workflow: cat.workflow,
        client_key: { fast: "fast-channels", predict: "predict-events", trends: "trends-pipeline" }[pipeline], // one spec per person and pipeline
        setup: definitionOf(spec),
      }));
    // A superseded/StrictMode load must not reset a selection made after the
    // current workspace became visible.
    if (generation !== workspaceLoad.current) return;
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
    const relevantRuns = runs.filter((r) => r.body.spec_id === current.id && (r.body.pipeline ?? "fast") === pipeline);
    // The pipeline's input is data/out/in: register it now (it is the same snapshot if nothing changed), so a run needs no manual step.
    // A failure here is not fatal: the Data tab still lets you register by hand and says why.
    let why = "";
    const auto = await mediaApi<MediaObject>("/datasets", "POST", { path: "data/out/in" }).catch((e: Error) => {
      why = e.message; // in development the screen loads twice at once: the second registration can lose the race, which is harmless
      return null;
    });
    if (generation !== workspaceLoad.current) return;
    if (!auto && why && !data.length) setNotice(`data/out/in was not registered: ${why}`);
    if (auto) {
      data = [auto, ...data.filter((d) => d.id !== auto.id)];
      localStorage.setItem(`media-dataset-${current.id}`, auto.id);
    }
    setDatasets(data);
    const rememberedDataset = localStorage.getItem(`media-dataset-${current.id}`);
    const previousDataset = runs.find((r) => r.id === activeId && r.body.spec_id === current.id)?.body.dataset_id;
    setDatasetId(data.find((d) => d.id === rememberedDataset)?.id ?? data.find((d) => d.id === previousDataset)?.id ?? data[0]?.id ?? "");
    setJobs(relevantRuns);
    // Opening the Studio shows the newest run of this draft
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
    const pending = load();
    const generation = workspaceLoad.current;
    pending.catch((e) => {
      if (generation !== workspaceLoad.current) return;
      if (!(e instanceof MediaApiError && e.status === 401))
        setError(e.message);
    });
    return () => { workspaceLoad.current += 1; };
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
        // A run saved in this browser by someone else (or since removed) is not found: forget it instead of retrying
        if (!closed && e instanceof MediaApiError && e.status === 404) {
          localStorage.removeItem("media-active-run");
          setActiveId("");
        } else if (!closed) setError((e as Error).message);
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
    setNotice("Starting test run…");
    const job = await mediaApi<MediaObject>(
      `/specs/${draft!.id}/runs`,
      "POST",
      {
        revision: draft!.revision,
        dataset_id: datasetId,
        request_key: contextVersion(),
      },
    );
    setNotice("");
    setJobs((list) => [job, ...list.filter((r) => r.id !== job.id)]);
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
    title: "FAST channels launch",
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
      "Show ad revenue by channel",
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
    answer: (q) => {
      // A question about the pipeline's figures is answered from its output, with a chart; otherwise the guide
      const want = mediaChartWanted(q);
      return want ? mediaChartAnswer(q, want).then((r) => r ?? help(q), () => help(q)) : help(q);
    },
  };
  function help(q: string) {
    return {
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
      followUps: ["Where is the dataset?", "How does approval work?", "Ad revenue by channel"],
    };
  }
  const assistantRun = mode === "report" || mode === "runs" ? active : currentExecution ? active : null;
  const assistantSelection: AssistantSelection = {
    business_area_id: "media", screen: mode === "design" && section === "data" ? "data" : mode,
    subject_ids: [`media-${pipeline}`],
    spec_id: (assistantRun?.body.spec_id as string | undefined) ?? draft?.id,
    run_id: assistantRun?.id,
    dataset_id: (assistantRun?.body.dataset_id as string | undefined) ?? (datasetId || undefined),
    step_id: mode === "design" ? selected?.id : undefined,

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
  const dataPanel = (
    <>
      {dataControls}
      <FastSetup pipeline={pipeline} datasetId={datasetId} draft={draft} workflow={catalog?.workflow} canEdit={canEdit} onSaved={(d) => { setDraft(d); setSavedDraft(d); }} />
    </>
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
  // The report is the FAST pipeline's: it reads the FAST out folder, not a run of the Archive pipeline.
  const reportView = (
    <main className="media-report surface">
      {pipeline === "trends" ? (
        <TrendsReport />
      ) : pipeline === "predict" ? (
        <PredictReport preferred={active?.state === "complete" && active.body.pipeline === "predict" ? (active.body.workspace ?? "") : ""} />
      ) : (
        <FastReport preferred={active?.state === "complete" && active.body.pipeline !== "predict" ? (active.body.workspace ?? "") : ""} />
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
  const stepsDone = Math.min(stepCount, runSteps.filter((x) => x.status && x.status !== "running").length);
  const runsView = (
    <main className="media-runs">
      <aside className="surface media-run-history">
        <h2>Run history</h2>
        <ol className="media-jobs">
          {jobs.map((job, i) => {
            const st = runState(job.state);
            const at = new Date(job.updated * 1000);
            const today = at.toDateString() === new Date().toDateString();
            return (
              <li key={job.id}>
                <button
                  className="media-job"
                  data-tone={st.tone}
                  aria-pressed={activeId === job.id}
                  title={`${st.label} · ${at.toLocaleString()}`}
                  onClick={() => {
                    setActiveId(job.id);
                  }}
                >
                  <span className="media-job__icon" aria-hidden><Icon icon={st.icon} size={14} /></span>
                  <span className="media-job__main">
                    <strong>{`Run ${jobs.length - i}`}</strong>
                    <span>{`Revision ${job.body.revision} · ${st.label}`}</span>
                  </span>
                  <span className="media-job__when">
                    <time dateTime={at.toISOString()}>{at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time>
                    <span>{today ? "Today" : at.toLocaleDateString([], { day: "numeric", month: "short" })}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
        {!jobs.length && !busy && <Placeholder icon={PlayIcon} size="sm" title="No runs yet" text="Press Test run on the canvas to start one." />}
      </aside>
      <section className="surface media-run-detail">
        {!active ? (
          <Placeholder icon={ListChecksIcon} title="No run selected" text="Choose a run on the left to see its steps." />
        ) : (
          <>
            <div className="media-run-head">
              <div>
                <h2>
                  {jobs.some((j) => j.id === active.id) ? `Run ${jobs.length - jobs.findIndex((j) => j.id === active.id)}` : `Revision ${active.body.revision}`} <Badge tone={runState(active.state).tone} icon={runState(active.state).icon}>{runState(active.state).label}</Badge>
                </h2>
                <p className="muted small">{`Revision ${active.body.revision} · ${new Date((events[0]?.at ?? active.updated) * 1000).toLocaleString()} · dry run, nothing is published`}</p>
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
              <div className="media-run-stats__steps">
                <dt>Steps finished</dt>
                <dd>{`${stepsDone} of ${stepCount}`}</dd>
                <progress className="media-run-progress" data-state={active.state} max={stepCount || 1} value={stepsDone} aria-label="Run progress" />
              </div>
              <div><dt>Time</dt><dd>{runSeconds ? `${runSeconds.toFixed(1)} s` : "–"}</dd></div>
              <div><dt>Model calls</dt><dd>{active.body.model_calls ?? "–"}</dd></div>
              <div><dt>Model cost</dt><dd>{active.body.cost_usd == null ? "–" : money(active.body.cost_usd)}</dd></div>
            </dl>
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
              <section className="media-log" aria-label="Run log">
                <header className="media-log__head">
                  <span>Run log</span>
                  <span className="media-log__count">{`${events.length} lines`}</span>
                </header>
                <ol className="media-events">
                  {events.map((event) => {
                    const { kind, text, step, status, state, seconds } = event.body;
                    const name = step ? displayTitle(flow.graph.nodes.find((n) => n.id === step)?.title ?? step) : "";
                    const tag = kind === "log" ? "Log" : step ? "Step" : "Run";
                    const line =
                      text != null
                        ? String(text).trim().replace(/\/[^\s,]*\/(runs\/media-studio\/)/g, "…/$1").replace(/([0-9a-f]{12})[0-9a-f]{20,}/g, "$1…")
                        : kind === "step_started"
                          ? `${name} started`
                          : kind === "step_finished"
                            ? `${name} ${status === "failed" ? "failed" : status === "skipped" ? "skipped" : "finished"}${seconds != null ? ` in ${seconds < 1 ? `${Math.round(seconds * 1000)} ms` : `${seconds.toFixed(2)} s`}` : ""}`
                            : `${String(kind ?? "event").replace(/_/g, " ").replace(/^./, (c: string) => c.toUpperCase())}${state ? ` · ${state}` : ""}`;
                    const tone = status === "failed" || state === "failed" ? "err" : kind === "step_finished" || state === "complete" ? "ok" : undefined;
                    return (
                      <li key={event.seq} data-tag={tag.toLowerCase()} data-tone={tone}>
                        <time>{new Date(event.at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</time>
                        <span className="media-events__tag">{tag}</span>
                        <span className="media-events__text" title={text != null ? String(text) : undefined}>{line}</span>
                      </li>
                    );
                  })}
                </ol>
              </section>
            )}
          </>
        )}
      </section>
    </main>
  );
  // None of the three pipelines has an approval step: a run writes only into its own folder.
  const output = {
    fast: { short: "A folder under runs/fast", text: "Each run of the FAST pipeline writes its schedule, ad plan and report into its own folder under runs/fast." },
    predict: { short: "A folder under runs/predict", text: "Each run of the Predict pipeline writes the coming events and the themes they suggest into its own folder under runs/predict." },
    trends: { short: "data/out/trends.csv", text: "Each run of the Trends pipeline collects the latest records and rewrites data/out/trends.csv, which the Trends report reads." },
  }[pipeline];
  const manageView = (
    <section className="mops__card" aria-labelledby="mops-output">
      <div className="mops__card-head">
        <div>
          <h2 id="mops-output">Where the output goes</h2>
          <p className="mops__card-sub">{`${output.text} Nothing leaves the workspace, so no approval is needed.`}</p>
        </div>
      </div>
    </section>
  );
  const view =
    mode === "report" ? (
      reportView
    ) : draft ? (
      <MediaOperations
        mode={mode === "runs" ? "runs" : "manage"}
        pipelineTitle={pipelineTitle}
        output={output.short}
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
          onAssistant={() => setAssistantOpen((open) => !open)}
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
                  ? "The selected run is complete."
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
          {wrongPipeline && <p role="alert">This draft has a different workflow. The owner must save the {pipelineTitle} draft before validating or running it.</p>}
          {notice && !error && (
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
                  dataContent={dataPanel}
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
                      settings: settingsOf(descriptor),
                      outputSchema: descriptor?.output_schema ?? {},
                      output: stepOutput,
                    }}
                  />
                )
              }
              assistant={assistantOpen && <ScopedAssistantPanel
                base={guide}
                selection={assistantSelection}
                preview={draftPreview(spec.title, flow.graph, spec.values)}
                revision={`${draft?.revision ?? ""}:${assistantRun?.state ?? ""}:${assistantRun?.body.revision ?? ""}`}
                onClose={() => setAssistantOpen(false)}
                onShowStep={(id) => { setMode("design"); flow.select(id); }}
              />}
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
                        <RunPayloadTab
                          facts={[
                            { label: "Flow", value: `${draft.body.title} · revision ${draft.revision}` },
                            { label: "Dataset", value: dataset?.body.source ?? datasetId ?? "None chosen", mono: true },
                            { label: "Data as of", value: dataset?.body.meta.as_of_date ?? "–" },
                            { label: "Mode", value: "Dry run · nothing is published" },
                          ]}
                          request={{
                            spec_id: draft.id,
                            revision: draft.revision,
                            dataset_id: datasetId,
                            as_of_date: dataset?.body.meta.as_of_date,
                            dry_run: true,
                          }}
                        />
                      ),
                      triggers: (
                        <RunTriggersTab
                          facts={[
                            { label: "Runs", value: `Saved revision ${draft.revision}` },
                            { label: "Data", value: dataset?.body.meta.as_of_date ? `Snapshot of ${dataset.body.meta.as_of_date}` : "Registered snapshot" },
                            { label: "Launch dates", value: "Dataset clock" },
                            { label: "Schedule", value: "None" },
                          ]}
                        />
                      ),
                      errors: (
                        <RunErrorsTab
                          error={active?.body.error || error || undefined}
                          runLabel={active ? `Revision ${active.body.revision} · ${runState(active.state).label}` : "No run selected"}
                          onReport={active?.state === "complete" ? () => setMode("report") : undefined}
                        />
                      ),
                      timeline: (
                        <RunTimelineTab
                          events={events}
                          titleOf={(id) => displayTitle(flow.graph.nodes.find((n) => n.id === id)?.title ?? id)}
                          onShowStep={(id) => flow.select(id)}
                        />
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
