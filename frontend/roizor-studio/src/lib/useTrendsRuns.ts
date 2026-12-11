/*
 * The Trends finder's test run is a real run: it starts the backend job (collect, check, build) with the settings
 * on the canvas, follows it until it ends, and shows the real step results. It has the same shape as useTestRuns,
 * so the Studio's run panel, timeline and canvas badges work unchanged.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { Graph } from "@/lib/flow";
import { useSession } from "@/lib/session";
import { requestOf, stepsOf, trendsApi, type TrendJob, type TrendRequest } from "@/lib/trendsApi";
import type { StepRun, TestRun } from "@/lib/useTestRuns";

const toRun = (g: Graph, job: TrendJob): TestRun => ({
  n: job.n,
  startedAt: Date.parse(job.started) || Date.now(),
  status: job.state === "running" ? "running" : job.state === "failed" ? "failed" : "passed",
  steps: stepsOf(g, job) as StepRun[],
  ms: job.total_ms,
});

export function useTrendsRuns(graph: Graph, enabled: boolean) {
  const session = useSession();
  const [mode, setMode] = useState<TrendRequest["mode"]>("rebuild");
  const [past, setPast] = useState<TrendJob[]>([]);
  const [job, setJob] = useState<TrendJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ranOn, setRanOn] = useState<Graph | null>(null);
  const timer = useRef<number | undefined>(undefined);

  const refresh = useCallback(() => {
    trendsApi.runs().then(setPast).catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!enabled) return;
    refresh();
    trendsApi.job().then((j) => j.state === "running" && setJob(j)).catch(() => undefined);
  }, [enabled, refresh]);

  useEffect(() => {
    if (!enabled || job?.state !== "running") return;
    timer.current = window.setInterval(() => {
      trendsApi.job().then((j) => {
        setJob(j);
        if (j.state !== "running") refresh();
      }).catch((e: Error) => setError(e.message));
    }, 1500);
    return () => window.clearInterval(timer.current);
  }, [enabled, job?.state, refresh]);

  const start = () => {
    if (job?.state === "running") return;
    setError(null);
    setRanOn(graph);
    trendsApi.run({ ...requestOf(graph, mode), owner: session?.email ?? "" }).then(setJob).catch((e: Error) => setError(e.message));
  };

  // the current run first, then the saved ones (the current one is saved too once it ends)
  const saved = past.filter((p) => !(job && p.n === job.n && p.started === job.started));
  const runs = [...(job ? [toRun(graph, job)] : []), ...saved.map((p) => toRun(graph, p))];
  const running = job?.state === "running";
  const current = job && (running || ranOn === graph) ? toRun(graph, job) : null;
  const stepState: Record<string, { status: StepRun["status"]; ms?: number }> = {};
  for (const s of current?.steps ?? []) if (s.status !== "queued") stepState[s.id] = { status: s.status, ms: s.ms };

  return { runs, running, start, current, stepState, tested: !!current && current.status !== "running", mode, setMode, error, job };
}
