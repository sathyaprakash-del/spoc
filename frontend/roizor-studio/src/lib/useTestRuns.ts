/*
 * Test runs: walk the flow's steps in run order, one after another, timing each.
 *
 * The steps run for real: the backend (`make api`) runs the use case's blocks on the dataset and each step shows what
 * its block did and how long it took. A step that's off, still needs input, or is the failure path is skipped. If the
 * backend isn't running, every step says so, instead of showing made-up figures. Every run is kept, newest first.
 */
import { useEffect, useRef, useState } from "react";
import { api, type StepView } from "@/lib/api";
import { defOf, needsOf, runOrder, type FlowNode, type Graph, type StepKind } from "@/lib/flow";

export type StepRunStatus = "queued" | "running" | "done" | "skipped";

export type StepRun = {
  id: string;
  title: string;
  kind: StepKind;
  status: StepRunStatus;
  /** When it started, in ms from the start of the run */
  at?: number;
  /** How long it took, in ms */
  ms?: number;
  /** Why it was skipped */
  reason?: string;
};

export type TestRun = {
  n: number;
  startedAt: number;
  status: "running" | "passed" | "skipped";
  steps: StepRun[];
  /** Total time, once done */
  ms?: number;
};

/** A stable number from a step's id, so a step takes about the same time on every run */
const hash = (s: string) => [...s].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);

function durationOf(n: FlowNode): number {
  const k = defOf(n).kind;
  const wobble = (hash(n.id) % 100) / 100;
  if (k === "trigger") return 11;
  if (k === "ai") return Math.round(1300 + wobble * 300);
  if (k === "check") return Math.round(180 + wobble * 160);
  if (k === "approval") return Math.round(520 + wobble * 200);
  return Math.round(90 + wobble * 330);
}

function skipReason(n: FlowNode, g: Graph): string | null {
  if (n.off) return "Switched off";
  if (defOf(n).kind === "exception") return "Only runs on failure";
  // A test run starts from the sample payload, so the trigger fires even before its schedule is set
  if (defOf(n).kind === "trigger") return null;
  const needs = needsOf(n, g);
  return needs.length ? needs[0].replace(/^Set: /, "Needs ").replace(/^Connect it to the flow$/, "Not connected") : null;
}

export const fmtMs = (ms: number) => (ms < 1000 ? `${ms}ms` : `${(ms / 1000).toFixed(2)}s`);

export function useTestRuns(graph: Graph) {
  const [runs, setRuns] = useState<TestRun[]>([]);
  const timer = useRef<number | undefined>(undefined);
  /** The flow the last run ran on: once it changes, the canvas stops showing that run's results */
  const [ranOn, setRanOn] = useState<Graph | null>(null);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const running = runs[0]?.status === "running";

  const update = (n: number, f: (r: TestRun) => TestRun) => setRuns((rs) => rs.map((r) => (r.n === n ? f(r) : r)));

  const start = () => {
    if (running) return;
    const g = graph;
    const order = runOrder(g);
    const n = (runs[0]?.n ?? 0) + 1;
    const startedAt = Date.now();
    setRanOn(g);
    setRuns((rs) => [{ n, startedAt, status: "running", steps: order.map((s) => ({ id: s.id, title: s.title, kind: defOf(s).kind, status: "queued" })) }, ...rs]);
    api
      .run("d1", false)
      .then((res) => play(n, g, order, new Map(res.steps.map((s) => [s.id, s]))))
      .catch((e: Error) => play(n, g, order, null, e.message));
  };

  /** Show the run step by step, with each step's real time (a little shorter for the long ones) */
  const play = (n: number, g: Graph, order: FlowNode[], real: Map<string, StepView> | null, failure?: string) => {
    let clock = 0;
    let skipped = 0;
    const step = (i: number) => {
      if (i >= order.length) {
        update(n, (r) => ({ ...r, status: skipped ? "skipped" : "passed", ms: clock }));
        return;
      }
      const s = order[i];
      const rec = real?.get(s.id);
      let reason = skipReason(s, g);
      if (!reason && defOf(s).kind !== "trigger") {
        if (!real) reason = `The backend didn't answer (${failure}). Start it with “make api”.`;
        else if (!rec) reason = "Not part of the backend's use case";
        else if (rec.status === "pending") reason = "Waiting for the programming head: approve it in the Decision console";
        else if (rec.status !== "ok") reason = rec.error ?? rec.status;
      }
      if (reason) {
        if (defOf(s).kind !== "exception") skipped++;
        update(n, (r) => ({ ...r, steps: r.steps.map((x, j) => (j === i ? { ...x, status: "skipped", at: clock, ms: 0, reason } : x)) }));
        timer.current = window.setTimeout(() => step(i + 1), 120);
        return;
      }
      const ms = rec ? Math.max(1, Math.round(rec.seconds * 1000)) : durationOf(s);
      const note = rec?.summary || undefined;
      const at = clock;
      update(n, (r) => ({ ...r, steps: r.steps.map((x, j) => (j === i ? { ...x, status: "running", at } : x)) }));
      timer.current = window.setTimeout(() => {
        clock += ms;
        update(n, (r) => ({ ...r, steps: r.steps.map((x, j) => (j === i ? { ...x, status: "done", ms, reason: note } : x)) }));
        step(i + 1);
      }, Math.min(900, Math.max(140, ms)));
    };
    step(0);
  };

  const latest = runs[0];
  const current = latest && (latest.status === "running" || ranOn === graph) ? latest : null;
  /** Each step's state in the run the canvas shows */
  const stepState: Record<string, { status: StepRunStatus; ms?: number }> = {};
  for (const s of current?.steps ?? []) if (s.status !== "queued") stepState[s.id] = { status: s.status, ms: s.ms };

  return { runs, running, start, current, stepState, tested: !!current && current.status !== "running" };
}
