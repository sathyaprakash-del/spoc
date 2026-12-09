/*
 * All the Studio's mock data, in one typed file: the block catalog and library groups, the stages, the steps
 * and connections of the use case as it opens, its KPIs, the signed-in user and the notifications.
 * Nothing here is fetched or saved; edit this file to change what the Studio shows.
 */
import {
  SparklesIcon,
  AlertIcon,
  CalendarIcon,
  ListChecksIcon,
  DatabaseIcon,
  DashboardIcon,
  FileTextIcon,
  GitCompareIcon,
  GitMergeIcon,
  PlugIcon,
  ShieldCheckIcon,
  SendIcon,
  SigmaIcon,
  TableIcon,
  UploadIcon,
  UserCheckIcon,
  InboxIcon,
} from "@/lib/icons";
import { allSubjectAreas, subjectBlockKinds, templates, type SubjectArea, type SubjectBlock, type SubjectBlockType } from "./taxonomy";
import type { IconData } from "@/lib/icons";
import type { Notice } from "@/components/ui/notification-stack";

export type StepKind = "trigger" | "automated" | "ai" | "check" | "approval" | "exception";

export type FieldDef =
  | { key: string; label: string; type: "select"; options: string[]; required?: boolean; placeholder?: string; hint?: string }
  | { key: string; label: string; type: "tags"; required?: boolean; placeholder?: string; hint?: string }
  | { key: string; label: string; type: "number"; unit?: string; min?: number; max?: number; step?: number; hint?: string }
  | { key: string; label: string; type: "text"; required?: boolean; placeholder?: string; hint?: string };

export type BlockType = {
  type: string;
  kind: StepKind;
  title: string;
  description: string;
  icon: IconData;
  fields: FieldDef[];
};

const scheduleOptions = ["Every Monday, 07:00", "Every weekday, 07:00", "First of the month, 07:00", "On demand"];

export const blockTypes: Record<string, BlockType> = {
  /* Trigger */
  trigger: {
    type: "trigger",
    kind: "trigger",
    title: "Trigger",
    description: "Starts the flow",
    icon: CalendarIcon,
    fields: [
      { key: "when", label: "When it runs", type: "select", options: scheduleOptions, required: true, placeholder: "Choose a schedule" },
      { key: "tz", label: "Time zone", type: "select", options: ["Europe/London", "Asia/Kolkata", "America/New_York"], placeholder: "Choose a time zone" },
    ],
  },
  schedule: {
    type: "schedule",
    kind: "automated",
    title: "Runs",
    description: "Monday mornings, unattended",
    icon: CalendarIcon,
    fields: [{ key: "mode", label: "Mode", type: "select", options: ["Unattended", "Ask before each run"] }],
  },

  /* Sources */
  browse: {
    type: "browse",
    kind: "automated",
    title: "Browse existing data",
    description: "Tables already in ROIzor",
    icon: DatabaseIcon,
    fields: [{ key: "table", label: "Table", type: "select", options: [...new Set(["sales_daily", "margin_by_category", "channel_spend", ...allSubjectAreas.flatMap((a) => a.goldTables)])], required: true, placeholder: "Choose a table" }],
  },
  "read-kpis": {
    type: "read-kpis",
    kind: "automated",
    title: "Reads 2 KPIs",
    description: "Read-only, already computed",
    icon: DatabaseIcon,
    fields: [
      { key: "kpis", label: "KPIs", type: "tags", placeholder: "Add a KPI id", hint: "From the KPI registry." },
      { key: "window", label: "Window", type: "select", options: ["Last 7 days", "Last 30 days", "Last 90 days"] },
    ],
  },
  upload: {
    type: "upload",
    kind: "automated",
    title: "Upload a file",
    description: "CSV or Excel file",
    icon: UploadIcon,
    fields: [{ key: "file", label: "File name", type: "text", required: true, placeholder: "plan-2026.xlsx" }],
  },
  connect: {
    type: "connect",
    kind: "automated",
    title: "Connect a source",
    description: "Drive, SharePoint, DB",
    icon: PlugIcon,
    fields: [{ key: "source", label: "Source", type: "select", options: ["Google Drive", "SharePoint", "Postgres", "Snowflake"], required: true, placeholder: "Choose a source" }],
  },

  /* Understand */
  breakdown: {
    type: "breakdown",
    kind: "automated",
    title: "Computes the breakdown",
    description: "By site and device",
    icon: TableIcon,
    fields: [{ key: "by", label: "Break down by", type: "tags", placeholder: "Add a dimension", hint: "Press Enter after each one." }],
  },
  compare: {
    type: "compare",
    kind: "automated",
    title: "Compares",
    description: "Actuals against a baseline",
    icon: GitCompareIcon,
    fields: [{ key: "baseline", label: "Compare with", type: "select", options: ["Plan", "Last year", "Last 4 weeks"], required: true, placeholder: "Choose a baseline" }],
  },
  aggregate: {
    type: "aggregate",
    kind: "automated",
    title: "Aggregate",
    description: "Totals by store or week",
    icon: SigmaIcon,
    fields: [{ key: "grain", label: "Total by", type: "select", options: ["Store", "Week", "Store and week"], required: true, placeholder: "Choose a grain" }],
  },
  join: {
    type: "join",
    kind: "automated",
    title: "Join sources",
    description: "Link tables on a key",
    icon: GitMergeIcon,
    fields: [{ key: "key", label: "Join key", type: "text", required: true, placeholder: "store_id" }],
  },

  /* AI */
  explain: {
    type: "explain",
    kind: "ai",
    title: "Explains",
    description: "What moved and why. Never decides.",
    icon: SparklesIcon,
    fields: [
      { key: "audience", label: "Written for", type: "select", options: ["Finance team", "Leadership", "Store managers"] },
      { key: "length", label: "Length", type: "number", unit: "words", min: 50, max: 600, step: 50, hint: "The AI explains; it never decides or changes data." },
    ],
  },

  /* Check and approve */
  "check-narrative": {
    type: "check-narrative",
    kind: "check",
    title: "Checks the narrative",
    description: "Every figure must be in the numbers",
    icon: ShieldCheckIcon,
    fields: [{ key: "tolerance", label: "Rounding tolerance", type: "number", unit: "%", min: 0, max: 5, step: 0.5 }],
  },
  threshold: {
    type: "threshold",
    kind: "check",
    title: "Threshold rule",
    description: "Flag rows over a limit",
    icon: ListChecksIcon,
    fields: [{ key: "limit", label: "Flag when change is over", type: "number", unit: "%", min: 0, max: 100, step: 1 }],
  },
  freshness: {
    type: "freshness",
    kind: "check",
    title: "Freshness guard",
    description: "Stop on stale data",
    icon: ShieldCheckIcon,
    fields: [{ key: "hours", label: "Stop if data is older than", type: "number", unit: "hours", min: 1, max: 168, step: 1 }],
  },
  approval: {
    type: "approval",
    kind: "approval",
    title: "Approval",
    description: "A person signs off",
    icon: UserCheckIcon,
    fields: [{ key: "approver", label: "Approver", type: "text", required: true, placeholder: "Name or team" }],
  },
  exception: {
    type: "exception",
    kind: "exception",
    title: "If a figure isn't in the numbers",
    description: "The narrative is held back and the report goes out with the numbers only.",
    icon: AlertIcon,
    fields: [],
  },

  /* Report */
  provenance: {
    type: "provenance",
    kind: "automated",
    title: "Records provenance",
    description: "What was read, computed and said",
    icon: FileTextIcon,
    fields: [],
  },
  render: {
    type: "render",
    kind: "automated",
    title: "Renders the report",
    description: "Report plus a dashboard",
    icon: FileTextIcon,
    fields: [
      { key: "format", label: "Format", type: "select", options: ["PDF and dashboard", "Dashboard only", "PDF only"] },
      { key: "name", label: "Report title", type: "text", placeholder: "Weekly gross margin" },
    ],
  },
  deliver: {
    type: "deliver",
    kind: "automated",
    title: "Delivers the report",
    description: "Email to the people you choose",
    icon: SendIcon,
    fields: [{ key: "recipients", label: "Recipients", type: "tags", required: true, placeholder: "name@company.com", hint: "Press Enter after each address." }],
  },
  flag: {
    type: "flag",
    kind: "automated",
    title: "Send a flag",
    description: "Email or Teams",
    icon: SendIcon,
    fields: [
      { key: "channel", label: "Channel", type: "select", options: ["Email", "Microsoft Teams"], required: true, placeholder: "Choose a channel" },
      { key: "to", label: "Send to", type: "tags", required: true, placeholder: "Name, team or address" },
    ],
  },
  dashboard: {
    type: "dashboard",
    kind: "automated",
    title: "Dashboard",
    description: "Live view of results",
    icon: DashboardIcon,
    fields: [{ key: "name", label: "Dashboard name", type: "text", required: true, placeholder: "Weekly margin" }],
  },
};

/* Writes: only for kinds whose side effect changes a target system, and always after an approval */
blockTypes.outbox = {
  type: "outbox",
  kind: "automated",
  title: "Write to target system",
  description: "Dry run first; nothing is written without approval",
  icon: InboxIcon,
  fields: [
    { key: "target", label: "Target system", type: "select", options: ["Outbox", "ERP", "Pricing engine"], required: true, placeholder: "Choose a system" },
    { key: "dryRun", label: "Mode", type: "select", options: ["Dry run first", "Write for real"] },
  ],
};

/* Every subject area's own blocks, from src/data/taxonomy.ts, as block types the canvas can hold */
const subjectIcon: Record<SubjectBlockType, IconData> = {
  read: DatabaseIcon,
  aggregate: SigmaIcon,
  compare: GitCompareIcon,
  check: ShieldCheckIcon,
  ai: SparklesIcon,
  approval: UserCheckIcon,
  deliver: SendIcon,
};

function subjectFields(b: SubjectBlock, area: SubjectArea): FieldDef[] {
  switch (b.type) {
    case "read":
      return [{ key: "table", label: "Table", type: "select", options: area.goldTables, required: true, placeholder: "Choose a table" }];
    case "aggregate":
      return [{ key: "grain", label: "Total by", type: "select", options: ["Store", "Week", "Store and week", "Product × store"], required: true, placeholder: "Choose a grain" }];
    case "compare":
      return [{ key: "baseline", label: "Compare with", type: "select", options: ["Plan", "Last year", "Period before", "Control group"], required: true, placeholder: "Choose a baseline" }];
    case "check":
      return [{ key: "limit", label: "Flag when over", type: "number", min: 0, max: 100, step: 1, hint: "The limit this check holds every row to." }];
    case "ai":
      return [{ key: "audience", label: "Written for", type: "select", options: ["Finance team", "Leadership", "Store managers"], hint: "It recommends and explains; it never writes." }];
    case "approval":
      return [{ key: "approver", label: "Approver", type: "text", required: true, placeholder: "Name or role" }];
    case "deliver":
      return [{ key: "recipients", label: "Recipients", type: "tags", required: true, placeholder: "name@company.com" }];
  }
}

for (const area of allSubjectAreas)
  for (const b of area.blocks)
    blockTypes[b.id] = { type: b.id, kind: subjectBlockKinds[b.type], title: b.name, description: b.description, icon: subjectIcon[b.type], fields: subjectFields(b, area) };

/* Statement 7's own blocks (blocks/<name>/ in the repo): their titles, what they do and the settings worth showing.
   The Test run runs the real blocks through the backend (make api); these settings are shown, not yet sent. */
const own = (type: string, kind: StepKind, title: string, description: string, icon: IconData, fields: FieldDef[] = []): BlockType => ({ type, kind, title, description, icon, fields });
const yesNo = ["Yes", "No"];
Object.assign(blockTypes, {
  load_kpis: own("load_kpis", "automated", "Loads viewing, trends and ad demand", "KPI tables and the launch week", DatabaseIcon, [
    { key: "trending_threshold", label: "Trending when uplift is at least", type: "number", unit: "×", min: 1, max: 5, step: 0.1 },
    { key: "ignore_future_weeks", label: "Ignore weeks after the as-of date", type: "select", options: yesNo },
  ]),
  infer_genre: own("infer_genre", "automated", "Finds the real genre", "From the synopsis; the catalogue is sometimes wrong", SparklesIcon, [
    { key: "method", label: "Method", type: "select", options: ["Classifier from the synopsis", "Catalogue genre"] },
    { key: "min_confidence", label: "Overrule the catalogue at confidence", type: "number", min: 0.5, max: 1, step: 0.05 },
  ]),
  spot_themes: own("spot_themes", "automated", "Spots channel themes", "Trending topics by territory", GitCompareIcon, [
    { key: "min_uplift", label: "Minimum uplift", type: "number", unit: "×", min: 1, max: 5, step: 0.1 },
  ]),
  parse_contracts: own("parse_contracts", "ai", "Reads the contracts", "Rules first; a model only for clauses it can't read", FileTextIcon, [
    { key: "use_model", label: "Model fallback", type: "select", options: ["Off", "On, capped"], hint: "A clause the rules can't read is never treated as cleared." },
    { key: "max_model_calls", label: "Most model calls per run", type: "number", min: 0, max: 200, step: 5 },
  ]),
  decide_rights: own("decide_rights", "check", "Decides the rights", "Cleared, not cleared or unclear, with the clauses", ShieldCheckIcon, [
    { key: "cite_amendment_changes", label: "Cite amendment clauses", type: "select", options: yesNo },
  ]),
  build_channels: own("build_channels", "automated", "Builds the channels", "Cleared titles that fit each theme", ListChecksIcon, [
    { key: "max_titles", label: "Most titles per channel", type: "number", min: 10, max: 200, step: 10 },
  ]),
  schedule_channel: own("schedule_channel", "automated", "Schedules 7 days", "Continuous, with ad time, no title within 24 h", CalendarIcon, [
    { key: "min_cycle_minutes", label: "Shortest cycle", type: "number", unit: "min", min: 60, max: 2880, step: 60 },
  ]),
  forecast_economics: own("forecast_economics", "automated", "Forecasts revenue and cost", "Fixed formula; go or no go", SigmaIcon, [
    { key: "require_schedule", label: "Go only with a valid schedule", type: "select", options: yesNo },
  ]),
  launch_request: own("launch_request", "automated", "Writes the launch request", "Plan, schedule and request to the outbox", SendIcon, [
    { key: "prefix", label: "File name prefix", type: "text", placeholder: "launch" },
  ]),
} satisfies Record<string, BlockType>);

export type PaletteGroup = { id: string; title: string; types: string[] };

/** The library: blocks grouped under a heading */
export const libraryGroups: PaletteGroup[] = [
  { id: "sources", title: "Sources", types: ["browse", "upload", "connect"] },
  { id: "understand", title: "Understand", types: ["compare", "aggregate", "join"] },
  { id: "ai", title: "AI", types: ["explain"] },
  { id: "check", title: "Check and approve", types: ["threshold", "freshness", "approval"] },
  { id: "report", title: "Report", types: ["flag", "dashboard"] },
];

/** Library descriptions read as what the block does; once on the canvas a step can say more */
export const paletteDescription: Record<string, string> = {
  compare: "Actuals vs plan",
  explain: "Says why, never decides",
};


/* ---------- The flow ---------- */

export type ConfigValue = string | string[] | number | null;

export type FlowNode = {
  id: string;
  type: string;
  title: string;
  description: string;
  /** Top-left corner in canvas pixels */
  x: number;
  y: number;
  config: Record<string, ConfigValue>;
  /** Off steps stay on the canvas but are skipped when the flow runs */
  off?: boolean;
};

/** "fail" is the exception path out of a check */
export type FlowEdge = { id: string; from: string; to: string; port: "out" | "fail" };

export type Graph = { nodes: FlowNode[]; edges: FlowEdge[] };

/** The stages, left to right; a step's stage is the column it sits in (column 0 holds the trigger) */
export const stages = ["Intake", "Understand", "Check", "Report"] as const;

/** A step as the use case opens: its block type, its column and its height on the canvas, and its settings */
export type MockStep = { id: string; type: string; column: number; y: number; config?: Record<string, ConfigValue>; description?: string };

const step = (id: string, type: string, column: number, y: number, config: Record<string, ConfigValue> = {}, description?: string): MockStep => ({
  id,
  type,
  column,
  y,
  config,
  description,
});

/** The use case as it opens: Statement 7's chain, from the "Launch themed FAST channels" template */
const launch = templates.find((t) => t.id === "launch-fast-channel")!;

export const steps: MockStep[] = launch.steps.map((t) => step(t.id, t.type, t.column, t.y, t.config ?? {}, t.description));

export const connections: FlowEdge[] = launch.edges.map(([from, to, port], i) => ({ id: `e${i + 1}`, from, to, port: port ?? "out" }));

/** The step that's selected when the Studio opens */
export const initialSelection = "trigger";

/** What each block hands to the next step in an example run (field: [type, example value]) */
export const outputExamples: Record<string, Record<string, [string, unknown]>> = {
  trigger: { scheduled_for: ["datetime", "2026-12-07T07:00:00Z"] },
  load_kpis: { launch_start: ["date", "2026-02-08"], launch_end: ["date", "2026-02-14"], trending_pairs: ["number", 9] },
  infer_genre: { titles_total: ["number", 5000], changed: ["number", 431] },
  spot_themes: { themes: ["array<theme>", [{ topic: "80s devotional", territory: "NP", uplift: 2.4 }]] },
  parse_contracts: { clauses: ["number", 2463], unknown_clauses: ["number", 0] },
  decide_rights: { counts: ["object", { cleared: 624, not_cleared: 483, unclear: 452 }] },
  build_channels: { channels: ["number", 9], titles: ["number", 171] },
  schedule_channel: { scheduled: ["number", 6], slots: ["number", 643] },
  forecast_economics: { go: ["number", 6], no_go: ["number", 3] },
  launch_request: { launched: ["array<string>", ["CH001", "CH003"]], written: ["boolean", false] },
  schedule: { mode: ["string", "unattended"] },
  "read-kpis": { kpis: ["array<kpi>", [{ id: "abb__k03_gross_margin_pct_weekly", value: 0.384 }, { id: "abb__k04_margin_vs_plan_weekly", value: -0.009 }]] },
  browse: { table: ["string", "sales_daily"], rows: ["number", 18240] },
  upload: { file: ["string", "plan-2026.xlsx"], rows: ["number", 1204] },
  connect: { source: ["string", "Snowflake"], tables: ["number", 12] },
  breakdown: { by: ["array<string>", ["category", "channel"]], cells: ["number", 48] },
  compare: { baseline: ["string", "Plan"], deltas: ["array<delta>", [{ kpi: "gross_margin_pct", change: -0.009 }]] },
  aggregate: { grain: ["string", "Store"], rows: ["number", 312] },
  join: { key: ["string", "store_id"], matched: ["number", 18190] },
  explain: { narrative: ["string", "Gross margin fell 0.9 pts against plan, mostly from deeper discounts on Outerwear online."], figures: ["number", 6] },
  "check-narrative": { passed: ["boolean", true], unmatched: ["array<string>", []] },
  threshold: { flagged: ["number", 3] },
  freshness: { age_hours: ["number", 6], fresh: ["boolean", true] },
  approval: { approved_by: ["string", "Finance lead"], approved: ["boolean", true] },
  exception: { held_back: ["boolean", true] },
  provenance: { record_id: ["string", "prov_7f3a2c"] },
  render: { report_url: ["string", "https://studio.roizor.com/r/weekly-margin"], format: ["string", "PDF and dashboard"] },
  deliver: { sent_to: ["array<string>", ["finance@company.com"]], sent: ["boolean", true] },
  flag: { channel: ["string", "Email"], sent: ["boolean", true] },
  dashboard: { url: ["string", "https://studio.roizor.com/d/weekly-margin"] },
};

/* ---------- The use case ---------- */

export const useCase = {
  title: "Launch themed FAST channels from the archive",
  goal: "Find trending themes, clear the rights from the contracts, build a 7-day schedule, forecast it, and send a launch request once the programming head approves.",
  owner: "",
};

export const kpis = [
  { id: "trend_uplift", title: "Trend uplift · by topic and territory · weekly" },
  { id: "cleared_hours", title: "Hours of cleared slots · by channel" },
];

/* ---------- The person and their notifications ---------- */

/** A placeholder person */
export const user = { name: "Priya Sharma", email: "priya.sharma@roizor.com" };

/** Sample notices for the bell */
export const notices: Notice[] = [
  {
    id: "api",
    badge: "Backend",
    title: "Test run uses the real blocks",
    text: "Start the API with “make api” in the repo. Test run then runs the use case on real data.",
    pattern: "grid",
  },
  {
    id: "console",
    badge: "Console",
    title: "See the decisions in the Decision console",
    text: "Opportunities, rights with their clauses, schedules, the scorecard and the approval step are under Run & prove.",
    pattern: "orbit",
  },
];
