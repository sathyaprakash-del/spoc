/*
 * The Trends finder's report: what the last real run found, read from the files it wrote (demo/api/trends.py).
 * Every figure here is real. It has the same sections as the other reports (cards, trend, breakdowns, narrative,
 * delivery) so they read the same way, but nothing is a sample.
 */
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Switch } from "@/components/ui/switch";
import type { Graph } from "@/lib/flow";
import { AlertIcon, ArrowRightIcon, ChartColumnIcon, CircleCheckIcon, DownloadIcon, SendIcon, SparklesIcon, WorkflowIcon } from "@/lib/icons";
import { trendsApi, type TrendReport } from "@/lib/trendsApi";
import { Insight, SectionLabel, TileIcon, TrendChart } from "./Dashboard";
import { HBarChart } from "./ReportCharts";
import { Icon } from "./Icon";
import { ThemesPanel } from "./ThemesPanel";

const when = (iso: string) => (iso ? iso.replace("T", " ").slice(0, 16) : "");
const num = (n: number) => n.toLocaleString("en-IN");
const BLUE = "var(--brand)";

/** The step on the canvas that makes a part of the report */
const STEPS: [string, string][] = [
  ["Finds the risers", "trend_risers"],
  ["Finds the reason", "trend_reasons"],
  ["Places it in a state", "trend_states"],
  ["Labels it for films", "trend_labels"],
  ["Checks the evidence", "check_web_trends"],
  ["Builds the trend files", "build_trend_files"],
];

export function TrendsReport({ graph, onShowStep }: { graph: Graph; onShowStep: (id: string) => void }) {
  const [r, setR] = useState<TrendReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lang, setLang] = useState<"all" | "ta" | "te">("all");
  const [compare, setCompare] = useState(true);
  const [chart, setChart] = useState<"area" | "bars">("area");
  useEffect(() => {
    trendsApi.report().then(setR).catch((e: Error) => setError(e.message));
  }, []);
  const node = (type: string) => graph.nodes.find((n) => n.type === type);

  if (error) return <p className="small view__inner">{`The report could not be read: ${error}. Is \`make api\` running?`}</p>;
  if (!r) return <p className="muted small view__inner">Reading the last run…</p>;
  if (!r.ready)
    return (
      <div className="view__inner">
        <p>No trends have been collected yet. Start a real run in Design and choose "Collect the live trends again".</p>
      </div>
    );

  const series = r.trend.series[lang];
  const week = series[series.length - 1];
  const exportCsv = () => {
    const rows = [["topic", "language", "state", "score", "growth %", "views", "outcome", "reason"], ...r.top.map((t) => [t.topic, t.language, t.state, t.score, t.growth, t.views, t.outcome, t.reason])];
    const csv = rows.map((row) => row.map((c) => `"${String(c).replaceAll('"', '""')}"`).join(",")).join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "trends-finder-top-trends.csv";
    a.click();
  };

  return (
    <ScrollArea className="view" fade>
      <div className="view__inner report">
        <header className="view__head">
          <div className="view__title">
            <h1>
              <TileIcon icon={ChartColumnIcon} />
              Trends finder
            </h1>
            <p className="muted small">{`Media and Entertainment · Archive catalogue · window ${r.window[0]} to ${r.window[1]}`}</p>
          </div>
          <div className="view__actions">
            <Button variant="secondary" size="sm" icon={<Icon icon={DownloadIcon} />} onClick={exportCsv}>Export</Button>
          </div>
        </header>

        <div className="view__note" role="note">
          <Badge tone="success" dot>Real data</Badge>
          <span className="small">{`Collected ${when(r.collectedAt)}${r.lastRun?.finished ? `; last run ${when(r.lastRun.finished)} (${r.lastRun.mode === "collect" ? "collected again" : "used the trends collected earlier"}, ${((r.lastRun.total_ms ?? 0) / 1000).toFixed(1)} s)` : ""}.`}</span>
        </div>

        {!r.check.checkedAfterCollect && (
          <div className="alert" data-tone="attention" role="status">
            <Icon icon={AlertIcon} size={16} className="alert__icon" />
            <div className="alert__body">
              <h2 className="alert__title">These trends were not checked yet</h2>
              <p className="small">Start a real run: the evidence check runs before the trend files are built.</p>
            </div>
          </div>
        )}

        <section className="report__section" aria-labelledby="tr-cards">
          <SectionLabel id="tr-cards" aside="From the last collection">What was found</SectionLabel>
          <div className="tr__cards">
            {r.cards.map((c) => (
              <Card key={c.id} className="report__stat">
                <CardContent>
                  <p className="muted small">{c.label}</p>
                  <p className="tr__big">{c.value}</p>
                  <p className="muted small">{c.note}</p>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>

        <section className="report__section" aria-labelledby="tr-trend">
          <SectionLabel id="tr-trend">Page views of the rising pages</SectionLabel>
          <Card className="report__trend">
            <CardHeader
              icon={<TileIcon icon={ChartColumnIcon} active />}
              title="Weekly page views"
              description={`Wikipedia views of the pages that rose: the last 12 weeks${compare ? " and the 12 before them" : ""}`}
              titleAs="h3"
              action={
                <span className="report__chart-controls">
                  <SegmentedControl<"all" | "ta" | "te">
                    aria-label="Language"
                    size="sm"
                    value={lang}
                    onChange={setLang}
                    options={[{ value: "all", label: "Both" }, { value: "ta", label: "Tamil" }, { value: "te", label: "Telugu" }]}
                  />
                  <SegmentedControl<"area" | "bars">
                    aria-label="Chart type"
                    size="sm"
                    value={chart}
                    onChange={setChart}
                    options={[{ value: "area", label: "Area" }, { value: "bars", label: "Bars" }]}
                  />
                  <Switch size="sm" label="Compare" checked={compare} onChange={(e) => setCompare(e.target.checked)} />
                </span>
              }
            />
            <CardContent className="report__trend-body">
              <TrendChart name="Page views" series={series} labels={r.trend.labels} compare={compare ? r.trend.compare[lang] : undefined} compareLabel="The 12 weeks before" fmt={(v) => num(Math.round(v))} type={chart} />
              <Insight>{`${num(week)} views in the latest week (week of ${r.trend.labels[r.trend.labels.length - 1]}); the highest of the 12 shown is ${num(Math.max(...series))}.`}</Insight>
            </CardContent>
          </Card>
        </section>

        <section className="report__section" aria-labelledby="tr-by">
          <SectionLabel id="tr-by" aside="Trends found, by what places them">Breakdowns</SectionLabel>
          <div className="g12">
            <Card className="span-6">
              <CardHeader icon={<TileIcon icon={ChartColumnIcon} />} title="By state" description="Where the evidence places each trend" titleAs="h3" />
              <CardContent className="report__fill">
                <HBarChart
                  label="Trends by state"
                  series={[{ key: "n", name: "Trends", color: BLUE }]}
                  fmt={(v) => String(v)}
                  rows={r.byState.map((s) => ({ id: s.label, label: s.label, sub: `${s.built} became topics`, values: { n: s.trends }, detail: [`Average score ${s.score}`, `${num(s.views)} views in the window`] }))}
                />
              </CardContent>
            </Card>
            <Card className="span-6">
              <CardHeader icon={<TileIcon icon={ChartColumnIcon} />} title="By language" description="Tamil and Telugu Wikipedia" titleAs="h3" />
              <CardContent className="report__fill">
                <HBarChart
                  label="Trends by language"
                  series={[{ key: "n", name: "Trends", color: BLUE }]}
                  fmt={(v) => String(v)}
                  rows={r.byLanguage.map((s) => ({ id: s.label, label: s.label, sub: `${s.built} became topics`, values: { n: s.trends }, detail: [`Average score ${s.score}`, `${num(s.views)} views in the window`] }))}
                />
                <p className="muted small">{`Archive genres of the topics built: ${r.byGenre.map((g) => `${g.label} ${g.topics}`).join(", ") || "none"}.`}</p>
              </CardContent>
            </Card>
          </div>
        </section>

        <section className="report__section" aria-labelledby="tr-themes">
          <SectionLabel id="tr-themes" aside="From output/trend_themes.csv and trends.csv; an agent checked the themes of each record against its text">Top 10 themes</SectionLabel>
          <Card>
            <CardContent>
              <ThemesPanel themes={r.topThemes ?? []} avoided={r.themeRun?.avoided} withRights={false} loadDetail={(rank) => trendsApi.themeTitles(rank)} />
            </CardContent>
          </Card>
        </section>

        <section className="report__section" aria-labelledby="tr-top">
          <SectionLabel id="tr-top" aside="Most searched first; the same rows as output/top_trends.csv">Top trends</SectionLabel>
          <Card>
            <CardContent>
              <div className="tr__table" role="table" aria-label="Top trends">
                <div className="tr__row tr__row--top tr__row--head" role="row">
                  <span>#</span><span>Topic</span><span>Language</span><span>State</span><span>Search</span><span>Trend</span><span>Interest</span><span>Based on</span>
                </div>
                {r.topTrends.map((t) => (
                  <div key={t.rank} className="tr__row tr__row--top" role="row" title={t.what}>
                    <span>{t.rank}</span>
                    <span className="tr__topic">{t.topic}</span>
                    <span>{t.language}</span>
                    <span>{t.state}</span>
                    <span title="0 to 100: Google interest, YouTube views, trending lists, Wikipedia views and news articles together"><strong>{t.search_score || "–"}</strong></span>
                    <span>{t.trend_score}</span>
                    <span title={t.interest_direction ? `Google says: ${t.interest_direction}` : "Google gave no answer"}>{t.interest === "" ? "–" : `${t.interest}${t.interest_direction === "rising" || t.interest_direction === "new" ? " ↑" : t.interest_direction === "falling" ? " ↓" : ""}`}</span>
                    <span title={t.search_basis}>{t.search_basis || "–"}</span>
                  </div>
                ))}
              </div>
              <p className="muted small">Search score: 0 to 100, how much the region searches for the topic, from every signal that exists for it (Google interest, YouTube views, Google's trending-now list, Wikipedia views, news articles); "Based on" lists the ones it used. Trend score: how strongly the topic is trending (page-view growth, search interest, news, discussion, regional fit). Interest: Google Trends over the last 7 days in the chosen region, the most searched topic is 100.</p>
            </CardContent>
          </Card>
        </section>

        <section className="report__section" aria-labelledby="tr-search">
          <SectionLabel id="tr-search" aside={r.topSearches[0] ? `Google trending now, ${r.topSearches[0].date}; the same rows as output/top_searches.csv` : ""}>What India is searching now</SectionLabel>
          <Card>
            <CardContent>
              <div className="tr__table" role="table" aria-label="Top searches">
                <div className="tr__row tr__row--search tr__row--head" role="row">
                  <span>Region</span><span>#</span><span>Search</span><span>Traffic</span><span>Headline</span><span>Our topic</span>
                </div>
                {r.topSearches.map((t) => (
                  <div key={`${t.region}-${t.rank}`} className="tr__row tr__row--search" role="row" title={t.headline}>
                    <span>{t.region}</span>
                    <span>{t.rank}</span>
                    <span className="tr__topic">{t.search}</span>
                    <span>{t.traffic}</span>
                    <span>{t.headline}</span>
                    <span>{t.our_topic || "–"}</span>
                  </div>
                ))}
              </div>
              {r.topSearches.every((t) => !t.our_topic) && <p className="muted small">None of today's top searches is one of our topics: they come from Wikipedia page views, and the top-search lists hold only the ten biggest searches per region.</p>}
            </CardContent>
          </Card>
        </section>

        <section className="report__section" aria-labelledby="tr-narr">
          <SectionLabel id="tr-narr">Narrative</SectionLabel>
          <div className="g12">
            <Card className="report__summary span-7">
              <CardHeader icon={<TileIcon icon={SparklesIcon} />} title="Summary" titleAs="h3" action={r.check.checkedAfterCollect ? <Badge tone="success" icon={CircleCheckIcon}>Every figure checked</Badge> : <Badge tone="warning">Not checked</Badge>} />
              <CardContent className="report__fill">
                {r.narrative.map((p) => (
                  <p key={p} className="report__para">{p}</p>
                ))}
                <p className="muted small">Written from the numbers by code. The model only labels topics.</p>
              </CardContent>
            </Card>
            <Card className="span-5">
              <CardHeader icon={<TileIcon icon={CircleCheckIcon} />} title="The evidence check" description={r.check.summary} titleAs="h3" />
              <CardContent className="report__fill">
                {r.check.rejected.map((x) => (
                  <p key={x.subject} className="small"><strong>{x.subject}</strong>{`: ${x.reasons.join("; ")}`}</p>
                ))}
                {r.check.warnings.length > 0 && (
                  <ul className="report__gap-list">
                    {r.check.warnings.slice(0, 6).map((w) => (
                      <li key={w} className="small muted">{w}</li>
                    ))}
                  </ul>
                )}
                <Button variant="ghost" size="sm" iconRight={<Icon icon={ArrowRightIcon} />} onClick={() => node("check_web_trends") && onShowStep(node("check_web_trends")!.id)}>Check the evidence</Button>
              </CardContent>
            </Card>
          </div>
        </section>

        <section className="report__section" aria-labelledby="tr-del">
          <SectionLabel id="tr-del">Delivery &amp; provenance</SectionLabel>
          <div className="g12">
            <Card className="span-6">
              <CardHeader icon={<TileIcon icon={SendIcon} />} title="Where it goes" description="The Archive to FAST channel pipeline reads these files" titleAs="h3" />
              <CardContent className="report__fill">
                <ul className="setup__list">
                  {r.files.map((f) => (
                    <li key={f.path} className="setup__row">
                      <code className="setup__path">{f.path}</code>
                      <span className="muted small">{`${f.rows ?? 0} rows · ${when(f.modified)}`}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
            <Card className="span-6">
              <CardHeader icon={<TileIcon icon={WorkflowIcon} />} title="How the flow makes it" description="Each part of this report comes from a step on the canvas" titleAs="h3" />
              <CardContent>
                <ol className="report__made">
                  {STEPS.map(([verb, type]) => {
                    const n = node(type);
                    return (
                      <li key={type}>
                        <span className="muted small report__made-verb">{verb}</span>
                        {n ? (
                          <Button variant="ghost" size="sm" iconRight={<Icon icon={ArrowRightIcon} />} onClick={() => onShowStep(n.id)}>{n.title}</Button>
                        ) : (
                          <span className="muted small">No step yet</span>
                        )}
                      </li>
                    );
                  })}
                </ol>
              </CardContent>
            </Card>
          </div>
        </section>
      </div>
    </ScrollArea>
  );
}
