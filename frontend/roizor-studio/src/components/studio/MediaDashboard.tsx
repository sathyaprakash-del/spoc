import { useEffect, useState } from "react";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Switch } from "@/components/ui/switch";
import { ChangeSummary } from "@/components/ui/change-summary";
import {
  StatTabs,
  TrendChart,
  SectionLabel,
  Insight,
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

/** The same report dashboard primitives as the original templates, using saved public-run inputs. */
export function MediaDashboard({
  runId,
  summary,
  channels,
  onStep,
  onManage,
}: {
  runId: string;
  summary: any;
  channels: any[];
  onStep: (id: string) => void;
  onManage: () => void;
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
  if (!history) return <p role="status">Loading actual dashboard inputs…</p>;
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
    <div className="report__content media-dashboard">
      <header className="view__head">
        <div>
          <h1>Media launch report</h1>
          <p className="muted small">
            Media and Entertainment · Archive and FAST channel launch
          </p>
        </div>
        <div className="toolbar__group">
          <SegmentedControl
            aria-label="Report period"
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
        </div>
      </header>
      <div className="view__note" role="note">
        <Badge tone="success">Actual completed run</Badge>
        <span className="small">
          Dataset as of {history.as_of_date}. Period controls aggregate observed
          demand history; launch decisions retain their fixed seven-day
          schedule.
        </span>
      </div>
      <section className="report__section">
        <SectionLabel id="media-observed-kpis">
          Observed demand KPIs
        </SectionLabel>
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
      </section>
      <section className="report__section">
        <SectionLabel id="media-observed-label">Trend</SectionLabel>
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
            <Insight>
              Means across the recorded public dataset. No future observations
              or answer-key values are used.
            </Insight>
            <Button variant="ghost" size="sm" onClick={() => onStep("kpis")}>
              From load KPIs
            </Button>
          </CardContent>
        </Card>
      </section>
      <section className="report__section">
        <SectionLabel id="media-observed-summary">Narrative</SectionLabel>
        <div className="g12">
          <Card className="span-7">
            <CardHeader
              title="System summary"
              titleAs="h3"
              action={<Badge tone="success">Persisted run figures</Badge>}
            />
            <CardContent>
              <p>
                {summary?.go_channels ?? 0} of{" "}
                {summary?.candidate_channels ?? 0} candidates are GO.{" "}
                {summary?.rights_counts?.cleared ?? 0} of{" "}
                {summary?.queue_pairs ?? 0} queued rights pairs are cleared.
                Launch proposals require a different programming head's
                approval.
              </p>
              <p className="muted small">
                This summary is calculated from saved results. Contract-agent
                usage is recorded separately.
              </p>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => onStep("forecast")}
              >
                From forecast economics
              </Button>
            </CardContent>
          </Card>
          <ChangeSummary
            className="span-5"
            period="previous observed period"
            changes={Object.keys(names).map((id) => {
              const delta =
                current && previous
                  ? number(current, id) - number(previous, id)
                  : 0;
              return {
                label: names[id],
                change:
                  current && previous
                    ? `${delta >= 0 ? "+" : ""}${id === "fill_rate" ? (delta * 100).toFixed(2) + " pts" : delta.toFixed(2)}`
                    : "No comparison available",
                tone: "neutral" as const,
                direction: delta >= 0 ? ("up" as const) : ("down" as const),
              };
            })}
          />
        </div>
      </section>
      <section className="report__section">
        <SectionLabel id="media-provenance">
          Delivery &amp; provenance
        </SectionLabel>
        <div className="g12">
          <Card className="span-6">
            <CardHeader title="Where it goes" titleAs="h3" />
            <CardContent>
              <dl className="report__facts">
                <dt>Target</dt>
                <dd>Approved local outbox package</dd>
                <dt>Schedule</dt>
                <dd>Dataset-defined seven-day launch week</dd>
                <dt>Approval</dt>
                <dd>Programming head, different from author</dd>
                <dt>GO channels</dt>
                <dd>{channels.filter((c) => c.decision === "go").length}</dd>
              </dl>
              <Button variant="secondary" size="sm" onClick={onManage}>
                Review approvals
              </Button>
            </CardContent>
          </Card>
          <Card className="span-6">
            <CardHeader title="How the flow makes it" titleAs="h3" />
            <CardContent>
              <ol className="report__made">
                {[
                  ["kpis", "Load KPIs"],
                  ["verified_rights", "Verify rights evidence"],
                  ["validated_plan", "Validate schedule"],
                  ["forecast", "Forecast economics"],
                  ["programming_head_approval", "Programming-head approval"],
                  ["launch", "Local launch package"],
                ].map(([id, label]) => (
                  <li key={id}>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => onStep(id)}
                    >
                      {label}
                    </Button>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        </div>
      </section>
    </div>
  );
}
