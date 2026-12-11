/*
 * The Trends finder's client for its backend (demo/api/trends.py, started with `make api`): the real run, its
 * history, and the setup the pipeline reads from its config files.
 */
import { defOf, runOrder, type FlowNode, type Graph } from "@/lib/flow";

export type TrendStepJob = { status: "running" | "done" | "skipped" | "failed"; at?: number; ms?: number; note?: string };
export type TrendRequest = {
  mode: "collect" | "rebuild";
  languages: ("ta" | "te")[];
  days: number;
  paid_search: boolean;
  google_trends: boolean;
  model: boolean;
  min_state_confidence: number;
  max_topics: number;
  relevance: "high" | "medium";
  interest: boolean;
  interest_topics: number;
  interest_timeframe: "today 1-m" | "today 3-m" | "today 12-m";
  regions: string[];
  fill_to: number;
  search: boolean;
  apify_calls: number;
  /** Start the Archive to FAST channel run for `owner` when this run succeeds */
  archive: boolean;
  owner: string;
};
export type TrendJob = {
  state: "idle" | "running" | "done" | "failed";
  n: number;
  mode: string;
  stage: string;
  started: string;
  finished: string;
  code: number | null;
  config: Partial<TrendRequest>;
  steps: Record<string, TrendStepJob>;
  total_ms?: number;
  archive?: { state: "started" | "failed"; job_id: string; error: string } | null;
  log: string[];
};
export type StepUse = { kind: string; name: string; detail: string };
export type PipelineStep = { id: string; title: string; block: string; what: string; tool: string; uses: StepUse[]; mcp: { server: string; tool: string; calls: number; cached: number }[]; stats: { label: string; value: string }[] };
export type ThemeRow = { rank: string; region: string; region_rank: string; theme: string; description: string; views: string; search: string; trending: string; articles: string; records: string; score: string; names: string; actors: string; in_the_news: string; archive_genres: string; story_words: string; evidence: string; checked: string; origin: string; go?: boolean };
/** One record behind a theme: a video, an article, a search or a trending-list line */
export type ThemeRecord = { record: string; region: string; source: string; theme: string; title: string; movie: string; names: string; views: string; interest: string; searches: string; date: string; check: string };
/** An old archive movie or show matched to a theme. rights, slot and the checker's answer are there once the Archive pipeline ran. */
export type ThemeMatch = { theme_rank: number; theme: string; kind: "movie" | "show"; key: string; title: string; year: number; genre: string; cast: string; episodes: number; score: number; why: string; rights?: string; slot?: string; channel_id?: string; agent_check?: string; agent_note?: string };
export type TrendReport = {
  ready: boolean;
  collectedAt: string;
  window: string[];
  cards: { id: string; label: string; value: string; note: string }[];
  trend: { labels: string[]; series: Record<"all" | "ta" | "te", number[]>; compare: Record<"all" | "ta" | "te", number[]> };
  byState: { label: string; trends: number; score: number; views: number; built: number }[];
  byLanguage: { label: string; trends: number; score: number; views: number; built: number }[];
  byGenre: { label: string; topics: number }[];
  top: { topic: string; language: string; state: string; score: number; growth: number; views: number; reason: string; outcome: string }[];
  topTrends: { rank: string; topic: string; language: string; state: string; trend_score: string; interest: string; interest_direction: string; interest_source: string; growth_pct: string; recent_views: string; top_search: string; top_search_traffic: string; search_score: string; search_basis: string; youtube_views: string; what: string }[];
  topThemes: ThemeRow[];
  themeRun: { records?: number; themes?: number; dummy?: number; verified?: number; corrected?: number; regions?: string[]; avoided?: { records: Record<string, number>; themes: Record<string, number> } } | null;
  topSearches: { date: string; region: string; rank: string; search: string; traffic: string; headline: string; our_topic: string }[];
  narrative: string[];
  sources: Record<string, number>;
  check: { passed: number | null; rejected: { subject: string; reasons: string[] }[]; warnings: string[]; summary: string; minStateConfidence: number | null; checkedAfterCollect: boolean };
  files: FileInfo[];
  lastRun: { n: number; mode: string; state: string; started: string; finished: string; total_ms: number } | null;
};
export type FileInfo = { path: string; exists: boolean; rows: number | null; modified: string };
export type TrendConfig = {
  sources: { name: string; kind: string; detail: string; key: boolean }[];
  mcp: { name: string; transport: string; runs: string; tools: string[]; cacheHours: number; callTimeout: number; key: boolean; keySet: boolean }[];
  limits: { domains: string[]; fetchesPerRun: number; agentFetchesPerRun: number; feedItems: number; apifyCallsPerRun: number; apifyUsdPerRun: number; apifyMonthlyCapUsd: number };
  avoid: { path: string; themes: string[]; records: string[] };
  model: { provider: string; id: string; role: string };
  rules: Record<string, number>;
  inputs: FileInfo[];
  outputs: FileInfo[];
  cache: { path: string; hours: number };
};

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api/trends${path}`, { headers: { "Content-Type": "application/json" }, ...init });
  if (!res.ok) {
    const detail = await res.json().then((j: { detail?: string }) => j.detail).catch(() => undefined);
    throw new Error(detail ?? `${res.status} ${res.statusText}`);
  }
  return (await res.json()) as T;
}

export const trendsApi = {
  job: () => call<TrendJob>("/job"),
  runs: () => call<TrendJob[]>("/runs"),
  config: () => call<TrendConfig>("/config"),
  pipeline: () => call<{ steps: PipelineStep[] }>("/pipeline"),
  report: () => call<TrendReport>("/report"),
  themeTitles: (rank: string) => call<{ theme: ThemeRow; matches: ThemeMatch[]; records: ThemeRecord[] }>(`/themes/${encodeURIComponent(rank)}`),
  run: (req: TrendRequest) => call<TrendJob>("/run", { method: "POST", body: JSON.stringify(req) }),
};

/** Region names on the canvas to the Google Trends geo codes the backend takes; a name it does not know is left out */
const REGION_CODES: Record<string, string> = { "tamil nadu": "IN-TN", telangana: "IN-TG", "andhra pradesh": "IN-AP", karnataka: "IN-KA", kerala: "IN-KL", maharashtra: "IN-MH", delhi: "IN-DL", "all india": "IN" };
export const regionsOf = (value: unknown): string[] => {
  const names = Array.isArray(value) ? value.map(String) : typeof value === "string" ? [value] : [];
  const codes = names.map((n) => REGION_CODES[n.trim().toLowerCase()]).filter(Boolean);
  return codes.length ? [...new Set(codes)] : ["IN-TN"];
};

const byType = (g: Graph, type: string): FlowNode | undefined => g.nodes.find((n) => n.type === type && !n.off);
const cfg = (n: FlowNode | undefined, key: string): unknown => n?.config[key];

/** What a run will do, read from the settings on the canvas. Each setting is one the backend really uses. */
export function requestOf(g: Graph, mode: TrendRequest["mode"]): TrendRequest {
  const lang = String(cfg(byType(g, "trend_risers"), "languages") ?? "Tamil");
  const num = (n: FlowNode | undefined, key: string, d: number) => (typeof cfg(n, key) === "number" ? (cfg(n, key) as number) : d);
  return {
    mode,
    languages: lang === "Tamil" ? ["ta"] : lang === "Telugu" ? ["te"] : ["ta", "te"],
    days: num(byType(g, "trend_risers"), "days", 10),
    paid_search: String(cfg(byType(g, "trend_reasons"), "search") ?? "Off").startsWith("Up to"),
    google_trends: cfg(byType(g, "trend_states"), "lookups") !== "Off",
    model: cfg(byType(g, "trend_labels"), "model") !== "Off",
    min_state_confidence: num(byType(g, "check_web_trends"), "limit", 0.7),
    max_topics: num(byType(g, "build_trend_files"), "max", 25),
    relevance: cfg(byType(g, "build_trend_files"), "relevance") === "High only" ? "high" : "medium",
    interest: !!byType(g, "trend_interest"),
    interest_topics: num(byType(g, "trend_interest"), "topics", 25),
    interest_timeframe: ({ "Last month": "today 1-m", "Last 12 months": "today 12-m" } as const)[String(cfg(byType(g, "trend_interest"), "timeframe"))] ?? "today 3-m",
    regions: regionsOf(cfg(byType(g, "trend_search"), "regions")),
    fill_to: num(byType(g, "trend_themes"), "fill_to", 10),
    search: !!byType(g, "trend_search"),
    apify_calls: cfg(byType(g, "trend_search"), "apify") === "Off" ? 0 : num(byType(g, "trend_search"), "apify_runs", 6),
    // the Start block on the canvas: switched off, or set to Never, means no Archive run is started
    archive: !!byType(g, "start_archive_run") && cfg(byType(g, "start_archive_run"), "when") !== "Never",
    owner: "",
  };
}

/** Every step of a run, in the canvas's run order, with what the backend says about it */
export function stepsOf(g: Graph, job: Pick<TrendJob, "steps" | "state">) {
  return runOrder(g).map((n) => {
    const kind = defOf(n).kind;
    const real = job.steps[n.type];
    if (n.off) return { id: n.id, title: n.title, kind, status: "skipped" as const, reason: "Switched off", at: 0, ms: 0 };
    if (kind === "trigger") return { id: n.id, title: n.title, kind, status: "done" as const, at: 0, ms: 0 };
    if (!real) return { id: n.id, title: n.title, kind, status: job.state === "running" ? ("queued" as const) : ("skipped" as const), reason: job.state === "running" ? undefined : "Not part of the real run" };
    return { id: n.id, title: n.title, kind, status: real.status, at: real.at, ms: real.ms ?? 0, reason: real.note };
  });
}
