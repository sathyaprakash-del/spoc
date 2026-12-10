import { useEffect, useState } from "react";
import { Loading } from "./Loading";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Switch } from "@/components/ui/switch";
import {
  StatTabs,
  TrendChart,
  tabIdOf,
} from "./Dashboard";
import { mediaApi } from "@/lib/mediaApi";

type Point = {
  period: string;
  search_interest: number;
  fill_rate: number;
  cpm: number;
};
type History = {
  as_of_date: string;
  aggregation: string;
  series: Record<string, Point[]>;
};

/** The launch report's demand context: observed search interest, ad fill rate and CPM from the run's public
 *  inputs, as KPI tabs over one trend chart. The rest of the report lives in MediaReport. */
export function MediaDashboard({
  runId,
}: {
  runId: string;
  /** Kept for callers; the demand section no longer links to a step */
  onStep?: (id: string) => void;
}) {
  const [history, setHistory] = useState<History | null>(null);
  const [error, setError] = useState("");
  const [period, setPeriod] = useState<"week" | "month" | "quarter">("week");
  const [metric, setMetric] = useState("search_interest");
  const [chart, setChart] = useState<"area" | "bars">("area");
  const [compare, setCompare] = useState(false);
  useEffect(() => {
    let closed = false;
    setHistory(null);
    setError("");
    mediaApi<History>(`/runs/${runId}/dashboard`)
      .then((r) => !closed && setHistory(r))
      .catch((e) => !closed && setError(e.message));
    return () => {
      closed = true;
    };
  }, [runId]);
  if (error)
    return (
      <p role="alert">Observed dashboard inputs could not be loaded: {error}</p>
    );
  if (!history) return <Loading kind="dashboard" label="Loading the demand data…" />;
  const all = history.series[period] ?? [];
  const shown = compare && all.length <= 12 ? all.slice(1) : all.slice(-12);
  const offset = all.length - shown.length;
  const current = shown.at(-1);
  const previous = all.at(-2);
  const names: Record<string, string> = {
    search_interest: "Search interest",
    fill_rate: "Ad fill rate",
    cpm: "CPM",
  };
  const fmt = (value: number, key = metric) =>
    key === "fill_rate"
      ? `${(value * 100).toFixed(2)}%`
      : key === "cpm"
        ? `$${value.toFixed(2)}`
        : value.toFixed(2);
  const number = (p: Point, key: string) => p[key as keyof Point] as number;
  const before =
    offset > 0
      ? all.slice(offset - 1, all.length - 1)
      : all.length > 1
        ? all.slice(0, -1)
        : [];
  const exportCsv = () => {
    const rows = [
      "period,search_interest,fill_rate,cpm",
      ...shown.map((p) =>
        [p.period, p.search_interest, p.fill_rate, p.cpm].join(","),
      ),
    ];
    const url = URL.createObjectURL(
      new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8" }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = `media-observed-${period}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };
  return (
    <div className="report media-dashboard">
      <div className="media-dashboard__bar">
        <span className="muted small">
          Averages of the recorded public data, by week, month or quarter. Choose a card to chart it.
        </span>
        <span className="toolbar__group">
          <SegmentedControl
            aria-label="Report period"
            size="sm"
            value={period}
            onChange={setPeriod}
            options={[
              { value: "week", label: "Week" },
              { value: "month", label: "Month" },
              { value: "quarter", label: "Quarter" },
            ]}
          />
          <Button variant="secondary" size="sm" onClick={exportCsv}>
            Export
          </Button>
        </span>
      </div>
      <StatTabs
        label="Media dashboard KPIs"
        panelId="media-observed-trend"
        titleAs="h3"
        value={metric}
        onChange={setMetric}
        items={Object.keys(names).map((id) => ({
          id,
          label: names[id],
          value: current ? fmt(number(current, id), id) : "Unavailable",
          spark: shown.map((p) => number(p, id)),
          hint: history.aggregation,
          note: previous
            ? `${fmt(number(previous, id), id)} in previous observed period`
            : "No previous observation",
        }))}
      />
      <Card
        className="report__trend"
        id="media-observed-trend"
        role="tabpanel"
        aria-labelledby={tabIdOf("media-observed-trend", metric)}
      >
        <CardHeader
          title={`${names[metric]} trend`}
          titleAs="h3"
          description="Observed public inputs, grouped by the selected calendar period"
          action={
            <span className="report__chart-controls">
              <SegmentedControl
                aria-label="Chart type"
                size="sm"
                value={chart}
                onChange={setChart}
                options={[
                  { value: "area", label: "Area" },
                  { value: "bars", label: "Bars" },
                ]}
              />
              <Switch
                label="Compare"
                checked={compare}
                disabled={!before.length}
                onChange={(e) => setCompare(e.target.checked)}
              />
            </span>
          }
        />
        <CardContent>
          <TrendChart
            name={names[metric]}
            series={shown.map((p) => number(p, metric))}
            labels={shown.map((p) => p.period)}
            compare={
              compare && before.length
                ? before.map((p) => number(p, metric))
                : undefined
            }
            compareLabel="Previous observed period"
            fmt={(v) => fmt(v)}
            type={chart}
          />
        </CardContent>
      </Card>
    </div>
  );
}
