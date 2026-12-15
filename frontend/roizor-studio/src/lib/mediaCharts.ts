/**
 * Charts for the Media Studio's assistant: a question about the FAST pipeline's figures (ad revenue, open slots,
 * themes, channels per language) is answered from the same /api/media/fast/* files the FAST report reads, with a
 * bar chart under the answer. Anything else returns null and the guide answers as before.
 */
import type { Reply } from "./assistant";
import { mediaApi } from "./mediaApi";

type Card = { channel_id: string; name: string; open_slot_percent: number | null; ads: { revenue_usd_dummy: number; spots: number } | null };
type Overview = { as_of: string | null; channels: Card[] };
type Theme = { theme: string; score: number | null; source: string };

/** Asking for parts of a whole */
const SHARE = /\b(share|split|proportion|distribution|breakdown|percent(age)?|pie|donut|circle|mix|composition)\b/i;

const LANGUAGES: Record<string, string> = { ta: "Tamil", te: "Telugu", ml: "Malayalam", kn: "Kannada" };
const WS = "fast";

type Want = "revenue" | "slots" | "themes" | "languages";

/** What figures a question asks for; null when it isn't about figures */
export function mediaChartWanted(question: string): Want | null {
  const q = question.toLowerCase();
  if (/^(please |can you |could you )?(add|remove|delete|connect|set|change|make|turn|switch|run|approve|launch)\b/.test(q)) return null;
  if (/\b(per|by|each|every|all|across|compare) languages?\b|\blanguages? (compare|comparison|wise)\b|\bhow many channels\b/.test(q)) return "languages";
  if (/\b(themes?|trending|topics?|score)\b/.test(q)) return "themes";
  if (/\b(open slots?|slots?|fill|capacity|gaps?)\b/.test(q)) return "slots";
  if (/\b(revenue|ads?|advert\w*|money|earn\w*|income|spots?|profit)\b/.test(q)) return "revenue";
  if (/\b(chart|graph|plot|visuali[sz]e|figures|numbers|performance|performing|how (are|is) (the )?channels?)\b/.test(q)) return "revenue";
  return null;
}

const usd = (v: number) => (v >= 1e6 ? `$${(v / 1e6).toFixed(2)}M` : v >= 1e3 ? `$${(v / 1e3).toFixed(1)}K` : `$${Math.round(v)}`);
const languageIn = (q: string) => Object.entries(LANGUAGES).find(([, name]) => q.toLowerCase().includes(name.toLowerCase()))?.[0] ?? "ta";

const base = (r: Omit<Reply, "steps" | "actions">): Reply => ({ steps: [], actions: [], ...r });
const lookup = (path: string, summary: string, result: string[]) => ({ name: "read_fast_output", summary, args: { path }, result });

/** The answer with its chart, from the FAST pipeline's current output; null if those figures can't be read */
export async function mediaChartAnswer(question: string, want: Want): Promise<Reply | null> {
  const lang = languageIn(question);
  const language = LANGUAGES[lang];

  if (want === "languages") {
    const all = await Promise.all(Object.keys(LANGUAGES).map((code) => mediaApi<Overview>(`/fast/${WS}/overview?language=${code}`)));
    const names = Object.values(LANGUAGES);
    const revenue = /\b(revenue|ads?|money|earn\w*)\b/i.test(question);
    const series = all.map((o) => revenue ? o.channels.reduce((n, c) => n + (c.ads?.revenue_usd_dummy ?? 0), 0) : o.channels.length);
    const display = series.map((v) => (revenue ? usd(v) : `${v} channel${v === 1 ? "" : "s"}`));
    const top = series.indexOf(Math.max(...series));
    return base({
      intent: "chart",
      text: revenue
        ? `Planned ad revenue by language: **${names[top]}** is highest at ${display[top]}. Ad prices are dummy values.`
        : `The FAST pipeline plans **${series.reduce((a, b) => a + b, 0)} channels** across ${names.length} languages; **${names[top]}** has the most (${series[top]}).`,
      points: names.map((n, i) => `${n}: ${display[i]}`),
      checks: [lookup(`/fast/${WS}/overview`, `Read the channels of ${names.length} languages`, names.map((n, i) => `${n}: ${display[i]}`))],
      chart: { title: revenue ? "Ad revenue by language" : "Channels by language", description: "FAST pipeline, current data", kind: "donut", name: revenue ? "Ad revenue (dummy)" : "Channels", labels: names, series, sample: "", display, unit: revenue ? "usd" : "count" },
      followUps: [`Ad revenue by channel in ${names[top]}`, `Top themes in ${names[top]}`, "Open slots by channel"],
    });
  }

  if (want === "themes") {
    const themes = (await mediaApi<Theme[]>(`/fast/${WS}/themes?language=${lang}`)).filter((t) => t.score != null).slice(0, 8);
    if (!themes.length) return null;
    const display = themes.map((t) => t.score!.toFixed(1));
    return base({
      intent: "chart",
      text: `The top ${language} themes by trend score: **${themes[0].theme}** leads at ${display[0]}.`,
      points: themes.slice(0, 5).map((t, i) => `${t.theme}: ${display[i]} (${t.source})`),
      checks: [lookup(`/fast/${WS}/themes?language=${lang}`, `Read the ${language} themes`, themes.map((t, i) => `${t.theme}: ${display[i]}`))],
      chart: { title: `Top ${language} themes`, description: "Trend score, highest first", kind: "bars", name: "Trend score", labels: themes.map((t) => t.theme), series: themes.map((t) => t.score!), sample: "", display, unit: "score" },
      followUps: [`Ad revenue by channel in ${language}`, "Channels by language", `Open slots by channel in ${language}`],
    });
  }

  const o = await mediaApi<Overview>(`/fast/${WS}/overview?language=${lang}`);
  const rows = o.channels
    .map((c) => ({ name: c.name, v: want === "slots" ? c.open_slot_percent : c.ads?.revenue_usd_dummy ?? null }))
    .filter((r): r is { name: string; v: number } => r.v != null)
    .sort((a, b) => b.v - a.v);
  if (!rows.length) return null;
  const fmt = want === "slots" ? (v: number) => `${v.toFixed(1)}%` : usd;
  const display = rows.map((r) => fmt(r.v));
  const asOf = o.as_of ? `, as of ${o.as_of}` : "";
  const top = rows[0];
  const low = rows.at(-1)!;
  return base({
    intent: "chart",
    text: want === "slots"
      ? `Open slots on the ${language} channels' week: **${top.name}** has the most at ${display[0]}, **${low.name}** the fewest at ${display.at(-1)}.`
      : `Planned ad revenue for the ${language} channels: **${top.name}** leads at ${display[0]}, **${low.name}** is lowest at ${display.at(-1)}. Ad prices are dummy values.`,
    points: rows.map((r, i) => `${r.name}: ${display[i]}`),
    checks: [lookup(`/fast/${WS}/overview?language=${lang}`, `Read ${rows.length} ${language} channels`, rows.map((r, i) => `${r.name}: ${display[i]}`))],
    chart: {
      title: want === "slots" ? `Open slots by channel · ${language}` : `Ad revenue by channel · ${language}`,
      // A share of the whole ("revenue split", "share of revenue") is a circle; a comparison is columns
      description: `FAST pipeline, current data${asOf}`, kind: want === "revenue" && SHARE.test(question) ? "donut" : "bars", name: want === "slots" ? "Open slots" : "Ad revenue (dummy)",
      labels: rows.map((r) => r.name), series: rows.map((r) => r.v), sample: "", display, unit: want === "slots" ? "pct" : "usd",
    },
    followUps: [want === "slots" ? `Ad revenue by channel in ${language}` : `Open slots by channel in ${language}`, `Top themes in ${language}`, "Channels by language"],
  });
}
