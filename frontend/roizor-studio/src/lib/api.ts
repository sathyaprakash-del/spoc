/*
 * The Decision Console's client for the SPOC backend (demo/api/server.py, started with `make api`).
 * Every number the console shows comes from here: the Studio's mock data is not used for it.
 */
import { useCallback, useEffect, useState } from "react";

export type Dataset = { id: string; label: string; path: string; exists: boolean; hasKey: boolean; ran: boolean };

export type StepView = {
  id: string;
  block: string | null;
  kind: "block" | "approval";
  status: "ok" | "failed" | "denied" | "pending" | "skipped";
  seconds: number;
  reads: number;
  writes: number;
  modelCalls: number;
  decisions: number;
  summary: string;
  approval: { question: string; approved: boolean | null; how: string } | null;
  error: string | null;
};

export type Walkthrough = {
  channelId: string;
  theme: string;
  decision: "go" | "no_go";
  trend: {
    topic: string; territory: string; uplift: number; latest: number | null; mean12: number | null;
    series: { week: string; interest: number }[];
    events: { id: string; date: string; kind: string; description: string }[];
    reason: string;
    live: null | {
      reason: string; category: string; eventKind: string; language: string; region: string; geoConfidence: number;
      score: number; confidence: number; recentViews: number; previousViews: number; window: string[]; telecast: string[];
      filmRelevance: string; evidence: { kind: string; title: string; url: string }[];
    };
  };
  archive: {
    genres: string[]; years: number[]; genreMatches: number; inYears: number; includedCount: number;
    leftOutYears: number; leftOutRights: number;
    included: TitleCard[]; leftOut: TitleCard[];
  };
  rights: {
    counts: Record<string, number>; total: number;
    examples: { titleId: string; rights: RightsLabel; refs: string[]; reason: string; quote: string | null }[];
  };
  schedule: { built: boolean; slots: number; feasible: boolean; slotHours: number; needHours: number; skipped: string[]; reason: string; start: string; end: string };
  ads: { adMinutesPerHour: number; slots: number; example: null | { titleId: string; duration: number; hours: number; adMinutes: number; slot: number } };
  money: {
    revenue: number; cost: number; profit: number; decision: "go" | "no_go"; reason: string; streamCostPerDay: number;
    impressionsPerHour: number; prepCold: number; prepWarm: number; adDemand: Record<string, number>;
  };
  approval: null | { question?: string; status?: string };
};

export type TitleCard = {
  id: string; kind: string; year: number; series: string; episode: string; duration: number; tier: string;
  catalogueGenre: string; trueGenre: string; labelWrong: boolean; synopsis: string; rights: string; why: string;
};

export type Compare = {
  files: { file: string; rows: number; updated: string }[];
  trends: { topic: string; language: string; region: string; score: number; status: "go" | "no_go" | "no_theme" | "not_converted"; note: string; titles: number; genre: string; years: string[] }[];
  counts: Record<string, number>;
  unusedGenres: string[];
  archiveGenres: Record<string, number>;
  signals: string;
};

export type RunSaved = Omit<RunView, "steps"> & { savedAt: string; label: string };

export type RunView = {
  dataset: string;
  runId: string;
  status: "ok" | "stopped" | "failed";
  model: string;
  useModel: boolean;
  seconds: number;
  costUsd: number;
  modelCalls: number;
  steps: StepView[];
  counts: Record<string, number>;
  error: string | null;
};

export type Opportunity = {
  channelId: string;
  theme: string;
  territory: string;
  decision: "go" | "no_go";
  reason: string;
  revenue: number;
  cost: number;
  profit: number;
  launch: string[];
  uplift: number;
  slotHours: number;
  titles: number;
  titleIds: string[];
  genres: string[];
  years: number[];
  events: string[];
  scheduleOk: boolean;
  skipped: string[];
};

export type RightsLabel = "cleared" | "not_cleared" | "unclear";

export type RightsItem = {
  titleId: string;
  territory: string;
  rights: RightsLabel;
  reason: string;
  clauseRefs: string[];
  evidence: { id: string; quote: string | null }[];
  kind: string;
  series: string;
  episode: string;
  year: string;
  synopsis: string;
  genre: string;
};

export type RightsPage = { total: number; counts: Record<string, number>; territories: string[]; items: RightsItem[] };

export type Slot = { start: string; end: string; titleId: string; kind: string; series: string; episode: string; minutes: string; adMinutes: number };
export type ScheduleView = { channelId: string; slots: Slot[]; reason: string };

export type Scorecard = {
  available: boolean;
  reason?: string;
  overall: "PASS" | "FAIL" | null;
  checks: { name: string; ok: boolean; value: string }[];
  tags: { tag: string; pairs: number; right: string; wronglyCleared: number }[];
  markdown?: string;
};

export type Approval = {
  status: string;
  approvedBy: string;
  approval: { question: string; approved: boolean | null; how: string } | null;
  launched: string[];
  files: string[];
  summary: string;
  runId: string;
};

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, { headers: { "Content-Type": "application/json" }, ...init });
  if (!res.ok) {
    const detail = await res.json().then((j: { detail?: string }) => j.detail).catch(() => undefined);
    throw new Error(detail ?? `${res.status} ${res.statusText}`);
  }
  return (await res.json()) as T;
}

const q = (params: Record<string, string | number | undefined>) => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "") s.set(k, String(v));
  return s.toString();
};

export const api = {
  datasets: () => call<Dataset[]>("/datasets"),
  walkthrough: (dataset: string, channelId: string) => call<Walkthrough>(`/walkthrough/${channelId}?${q({ dataset })}`),
  compare: (dataset: string) => call<Compare>(`/compare?${q({ dataset })}`),
  history: () => call<RunSaved[]>("/runs"),
  lastRun: (dataset: string) => call<RunView | null>(`/run?${q({ dataset })}`),
  run: (dataset: string, useModel: boolean) => call<RunView>("/run", { method: "POST", body: JSON.stringify({ dataset, use_model: useModel }) }),
  opportunities: (dataset: string) => call<Opportunity[]>(`/opportunities?${q({ dataset })}`),
  rights: (dataset: string, p: { label?: string; territory?: string; q?: string; limit?: number; offset?: number }) =>
    call<RightsPage>(`/rights?${q({ dataset, ...p })}`),
  schedule: (dataset: string, channelId: string) => call<ScheduleView>(`/channels/${channelId}/schedule?${q({ dataset })}`),
  scorecard: (dataset: string) => call<Scorecard>(`/scorecard?${q({ dataset })}`),
  approve: (dataset: string, approvedBy: string) => call<Approval>("/approve", { method: "POST", body: JSON.stringify({ dataset, approved_by: approvedBy }) }),
};

/** Load something from the API: re-runs when `deps` change, and says whether it is loading or failed */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]): { data: T | null; error: string | null; loading: boolean; reload: () => void } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const fn = useCallback(load, deps);
  useEffect(() => {
    let live = true;
    setLoading(true);
    fn()
      .then((d) => live && (setData(d), setError(null)))
      .catch((e: Error) => live && (setData(null), setError(e.message)))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [fn, tick]);
  return { data, error, loading, reload: () => setTick((t) => t + 1) };
}
