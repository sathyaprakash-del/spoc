/*
 * Types for what the Archive to FAST channel pipeline reports about its setup and about where each channel came from
 * (demo/media_api/app.py: /setup and /runs/{id}/trends).
 */
export type StepSetting = { name: string; value: unknown; default: unknown; description: string; set: boolean };
export type SetupStep = { id: string; block: string | null; approval?: boolean; description: string; settings: StepSetting[]; reads: string[]; writes: string[] };
export type GatePreview = { verdict: "passed" | "skipped" | "stopped"; reasons: string[]; summary: string; record: Record<string, string> };
export type ArchiveSetup = {
  workflow: { name: string; steps: SetupStep[] };
  dataset: null | {
    id: string; source: string; asOf: string; launchWeek: string[]; fingerprint: string; stale: boolean;
    files: { name: string; group: "constant" | "run"; rows: number | null; modified: string }[];
    live: { signals?: string; topics?: string[] } | null;
    gate: GatePreview;
  };
  model: { enabled: boolean; provider: string; id: string; budgetUsd: string; role: string };
};
export type ChannelLineage = {
  channel_id: string; topic: string; language: string; state: string; uplift: number | null; candidates: number; titles: number;
  left_out: number; decision: string; reason: string; events: { date: string; kind: string; description: string }[];
};
export type RunTrends = {
  gate: { verdict: string; run_id: string; collected_at: string; checked_at: string; built_at: string; topics: number; events: number; summary: string } | null;
  channels: ChannelLineage[];
  totals: { channels: number; left_out: number; with_state: number };
};

export type HistoryRow = {
  id: string; state: string; at: number; revision?: number; spec_id?: string; dataset_as_of?: string;
  started_by: "Trends finder" | "By hand"; model_calls?: number; cost_usd?: number;
  trend_run?: string; go_channels?: number; candidate_channels?: number; rights_cleared?: number; queue_pairs?: number;
  revenue_usd?: number; cost_usd_forecast?: number;
};
