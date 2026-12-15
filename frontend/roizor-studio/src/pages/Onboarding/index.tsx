/*
 * New use case: the start screen.
 *
 * 1 Start – the three FAST pipelines that are ready to run: FAST channels, the main pipeline, then Trends and Predict,
 *   the pipelines that feed it. Below them, describe a new use case in a sentence
 * 2 Define it – the business area that owns the outcome, then the fields the kind needs, each marked needed,
 *   proposed or default
 * Subject areas and the flow are set in the Studio's left panel and canvas.
 * The Assistant sits on the right, as in the Studio: it reads the setup (src/lib/setupAssistant.ts) and proposes the
 * kind, the area, field values or a draft from a description, which you apply.
 * Nothing runs from here: it only writes the spec, kept as a draft in this browser (src/lib/spec.ts).
 */
import { useEffect, useState } from "react";
import { mediaStarter, predictStarter, trendsStarter } from "@/components/studio/MediaStudio";

import { Badge } from "@/components/ui/badge";
import { Breadcrumb } from "@/components/ui/breadcrumb";
import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import { Select } from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { TextArea } from "@/components/ui/text-area";
import { Tooltip } from "@/components/ui/tooltip";
import { Icon } from "@/components/studio/Icon";
import { FieldHead, SpecField } from "@/components/studio/SpecFields";
import { IconRail } from "@/components/studio/IconRail";
import { Logo } from "@/components/studio/Logo";
import { useCase as sampleUseCase } from "@/data/studio-mock";
import { areaOf, businessAreas, industry, kindOf, type IntakeValue, type Kind } from "@/data/taxonomy";
import { ArrowRightIcon, CalendarIcon, CircleCheckIcon, CircleDashedIcon, CircleXIcon, ClockIcon, DatabaseIcon, MinusIcon, RefreshCwIcon, TrendingUpIcon, ChevronLeftIcon, ChevronRightIcon, MediaIcon, SparklesIcon } from "@/lib/icons";
import { countStates, draftFromText, fieldsFor, groupFields, resolvedValues, starterGraph, statusOf, suggestedSubjects, titleFrom, valueOf } from "@/lib/intake";
import { navigate } from "@/lib/router";
import { useRailOpen } from "@/lib/rail";
import { useMedia } from "@/lib/useMedia";
import { mediaApi, type MediaObject } from "@/lib/mediaApi";
import { useSession } from "@/lib/session";
import { ScopedAssistantPanel } from "@/components/studio/ScopedAssistantPanel";
import { draftPreview } from "@/lib/useRagAssistant";
import type { AssistantEngine } from "@/components/studio/AssistantPanel";
import { answerSetup, exampleDescription, setupSuggestions, type SetupAction } from "@/lib/setupAssistant";
import { emptyIntake, setIntake, startUseCase, useUseCase, type Intake, type Spec } from "@/lib/spec";

/** The sample use case: the weekly gross margin report, already composed */
export function sampleSpec(): Spec {
  return {
    kind: "analytics",
    area: "finance",
    values: { goal: sampleUseCase.goal, kpis: ["Gross margin %", "Margin vs plan"], recipients: ["Finance team"], frequency: "Every Monday, 07:00", compare: "Same period last year" },
    touched: ["goal", "kpis", "recipients"],
    subjects: ["margin-sales"],
    subjectsPicked: true,
    title: sampleUseCase.title,
    owner: "",
    graph: null,
  };
}

const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;

/** Starts the draft from a description: its kind, area and values, on to step 2 */
function startDraft(text: string) {
  const d = draftFromText(text);
  setIntake((i) => (i ? { ...i, step: 2, kind: d.kind, area: d.area ?? i.area, values: d.values, touched: [], described: text } : i));
}

/** Fills in the fields of this kind that a description names (and the area, if none is set); returns what it found */
function fillFrom(text: string, kind: Kind, hadArea: boolean) {
  const d = draftFromText(text);
  const keys = new Set(kind.fields.map((f) => f.key));
  const values = Object.fromEntries(Object.entries(d.values).filter(([k]) => keys.has(k)));
  setIntake((i) => (i ? { ...i, area: i.area ?? d.area, values: { ...i.values, ...values }, touched: i.touched.filter((k) => !(k in values)) } : i));
  return d.found.filter((f) => f !== "the business area" || !hadArea);
}

/* ---------- The checklist on the left ---------- */

/* ---------- Step 1: pick a kind ---------- */

/* The three pipelines that are ready to run, as cards of one style: what it is, what it does, how it connects, when
   it last ran, and a visible Open button (the whole card opens it too). FAST channels, the main pipeline, is the
   highlighted card (half width, lined up with the cards below); Trends and Predict, which feed it, sit below. Hovering a
   feed lights up its chip on the FAST card. */

type PipelineId = "fast" | "trends" | "predict";
type Pipe = { id: PipelineId; title: string; line: string; icon: typeof MediaIcon; open: () => void };
type Run = { id: string; pipeline: PipelineId; state: string; at: number };
/** The person's runs, newest first; undefined while loading, null if the Media service can't be reached */
type Runs = Run[] | undefined | null;

/** Loads the person's runs of the three pipelines (older runs of retired pipelines carry no pipeline and are left out) */
function useRuns(email: string | undefined): Runs {
  const [runs, setRuns] = useState<Runs>(undefined);
  useEffect(() => {
    if (!email) return;
    let live = true;
    (async () => {
      try {
        await mediaApi("/session", "POST", { email });
        const all = await mediaApi<MediaObject[]>("/runs");
        const mine = all
          .filter((r) => ["fast", "trends", "predict"].includes(r.body.pipeline))
          .map((r) => ({ id: r.id, pipeline: r.body.pipeline as PipelineId, state: r.state, at: r.updated * 1000 }))
          .sort((a, b) => b.at - a.at);
        if (live) setRuns(mine);
      } catch {
        if (live) setRuns(null);
      }
    })();
    return () => { live = false; };
  }, [email]);
  return runs;
}

const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: "auto", style: "short" });
/** "5 minutes ago", "yesterday", "3 days ago" */
function ago(at: number) {
  const s = (at - Date.now()) / 1000;
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [["second", 60], ["minute", 60], ["hour", 24], ["day", 7], ["week", 4.35], ["month", 12], ["year", Infinity]];
  let v = s;
  for (const [unit, size] of steps) {
    if (Math.abs(v) < size) return unit === "second" ? "just now" : rtf.format(Math.round(v), unit);
    v /= size;
  }
  return "";
}
const when = (at: number) => new Date(at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

const stateLook: Record<string, { label: string; tone: string; icon: typeof MediaIcon }> = {
  complete: { label: "Complete", tone: "good", icon: CircleCheckIcon },
  failed: { label: "Failed", tone: "bad", icon: CircleXIcon },
  cancelled: { label: "Cancelled", tone: "muted", icon: MinusIcon },
  running: { label: "Running", tone: "busy", icon: RefreshCwIcon },
  queued: { label: "Queued", tone: "busy", icon: ClockIcon },
};
const lookOf = (state: string) => stateLook[state] ?? { label: state, tone: "muted", icon: CircleDashedIcon };

/** A card's last-run line: its state icon, "Last run 2 hours ago" (the exact time on hover), and the run count */
function LastRun({ pipe, runs }: { pipe: Pipe; runs: Runs }) {
  if (runs === undefined) return <span className="onb-pc__run onb-pc__run--loading" aria-label="Loading the last run" />;
  if (runs === null) return <span className="onb-pc__run" data-tone="muted">Run history unavailable</span>;
  const mine = runs.filter((r) => r.pipeline === pipe.id);
  if (!mine.length)
    return (
      <span className="onb-pc__run" data-tone="muted">
        <Icon icon={CircleDashedIcon} size={14} />
        Not run yet
      </span>
    );
  const last = mine[0];
  const look = lookOf(last.state);
  return (
    <span className="onb-pc__run" data-tone={look.tone} title={`${look.label} · ${when(last.at)} · ${mine.length} ${mine.length === 1 ? "run" : "runs"}`}>
      <Icon icon={look.icon} size={14} />
      <span>
        Last run <strong>{ago(last.at)}</strong>
      </span>
      <span className="onb-pc__runs">{`· ${mine.length} ${mine.length === 1 ? "run" : "runs"}`}</span>
    </span>
  );
}

/** The card every pipeline shares; `children` is what sits between the description and the footer */
function PipeCard({ pipe, runs, main, onHover, children }: { pipe: Pipe; runs: Runs; main?: boolean; onHover?: (id: PipelineId | null) => void; children: React.ReactNode }) {
  return (
    <article
      className={main ? "onb-pc onb-pc--main" : "onb-pc"}
      aria-labelledby={`onb-pc-${pipe.id}`}
      onClick={pipe.open}
      onMouseEnter={() => onHover?.(pipe.id)}
      onMouseLeave={() => onHover?.(null)}
    >
      <header className="onb-pc__head">
        <span className="onb-pc__icon">
          <Icon icon={pipe.icon} size={18} />
        </span>
        <h4 id={`onb-pc-${pipe.id}`} className="onb-pc__title">{pipe.title}</h4>
      </header>
      <p className="onb-pc__line">{pipe.line}</p>
      {children}
      <footer className="onb-pc__foot">
        <LastRun pipe={pipe} runs={runs} />
        <Button
          variant={main ? "primary" : "secondary"}
          size="sm"
          iconRight={<Icon icon={ArrowRightIcon} />}
          onClick={(e) => { e.stopPropagation(); pipe.open(); }}
          onFocus={() => onHover?.(pipe.id)}
          onBlur={() => onHover?.(null)}
          aria-label={`Open ${pipe.title} in the Studio`}
        >
          Open
        </Button>
      </footer>
    </article>
  );
}

function StepKind({ intake, onDraft }: { intake: Intake; onDraft: (text: string) => void }) {
  const [text, setText] = useState(intake.described ?? "");
  const [busy, setBusy] = useState(false);
  const [lit, setLit] = useState<PipelineId | null>(null);
  const runs = useRuns(useSession()?.email);
  const draft = () => {
    if (!text.trim() || busy) return;
    setBusy(true);
    window.setTimeout(() => {
      setBusy(false);
      onDraft(text);
    }, 700);
  };
  const open = (s: Spec) => () => { startUseCase(s); navigate("/"); };
  const main: Pipe = { id: "fast", title: "FAST channels", line: "Plans a 7-day schedule and the ad breaks for every channel of one language.", icon: MediaIcon, open: open(mediaStarter()) };
  const feeds: Pipe[] = [
    { id: "trends", title: "Trends", line: "Collects trending topics from news, Google and YouTube, and tags each one with a theme.", icon: TrendingUpIcon, open: open(trendsStarter()) },
    { id: "predict", title: "Predict", line: "Finds upcoming festivals and events, and the themes each channel should lean on.", icon: CalendarIcon, open: open(predictStarter()) },
  ];
  return (
    <div className="onb-start">
      <section className="onb-sec" aria-labelledby="onb-main-title">
        <h3 id="onb-main-title" className="onb-sec__title">Main pipeline</h3>
        <div className="onb-sec__grid">
          <PipeCard pipe={main} runs={runs} main>
            <span className="onb-pc__chips" aria-label="Takes in">
              <span className="onb-pc__chips-label">Uses</span>
              {feeds.map((f) => (
                <span key={f.id} className="onb-pc__chip onb-pc__chip--plain" data-lit={lit === f.id || undefined}>
                  <Icon icon={f.icon} size={13} />
                  {f.title}
                </span>
              ))}
              <span className="onb-pc__chip onb-pc__chip--plain">
                <Icon icon={DatabaseIcon} size={13} />
                Catalog
              </span>
            </span>
          </PipeCard>
        </div>
      </section>
      <section className="onb-sec" aria-labelledby="onb-feeds-title">
        <h3 id="onb-feeds-title" className="onb-sec__title">Feeds into FAST channels</h3>
        <div className="onb-sec__grid">
          {feeds.map((f) => (
            <PipeCard key={f.id} pipe={f} runs={runs} onHover={setLit}>
              <span className="onb-pc__chips">
                <span className="onb-pc__chip onb-pc__chip--plain">
                  <Icon icon={ArrowRightIcon} size={13} />
                  Feeds FAST channels
                </span>
              </span>
            </PipeCard>
          ))}
        </div>
      </section>

      <p className="onb-divider"><span>Or start something new</span></p>
      <div className="onb-describe onb-describe--wide">
        <div className="onb-describe__head">
          <span className="onb-tile" data-kind="assist">
            <Icon icon={SparklesIcon} size={18} />
          </span>
          <span>
            <span className="onb-card__title">Describe it</span>
            <span className="onb-card__line">Write it in a sentence; the Assistant picks the kind and fills in what it can.</span>
          </span>
        </div>
        <TextArea
          aria-label="Describe the use case"
          placeholder="e.g. Every Monday, explain gross margin to the Finance team"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onSubmitShortcut={draft}
          minRows={2}
          maxRows={6}
        />
        <div className="onb-describe__foot">
          <span className="muted small">⌘ Enter drafts it</span>
          <Button variant="primary" size="sm" icon={<Icon icon={SparklesIcon} />} loading={busy} disabled={!text.trim()} onClick={draft}>
            {busy ? "Drafting" : "Draft it"}
          </Button>
        </div>
      </div>
    </div>
  );
}

/* ---------- Step 2: define it ---------- */

/** The Goal field's own prompt: the kind's example already sits in "Describe it in one go" above it */
const goalPrompt = "In a sentence or two: what it does, for whom, and how often";

/** `showErrors`: Continue was pressed, so what blocks it says so on the field itself */
function StepDefine({ intake, kind, showErrors }: { intake: Intake; kind: Kind; showErrors: boolean }) {
  const area = areaOf(intake.area);
  const [text, setText] = useState("");
  const [filled, setFilled] = useState<string | null>(null);
  const set = (key: string, v: IntakeValue) => setIntake((i) => (i ? { ...i, values: { ...i.values, [key]: v }, touched: [...new Set([...i.touched, key])] } : i));
  const accept = (key: string) => setIntake((i) => (i ? { ...i, values: { ...i.values, [key]: valueOf(fieldsFor(kind, area).find((f) => f.key === key)!, i.values, area) }, touched: [...new Set([...i.touched, key])] } : i));
  const fill = () => {
    if (!text.trim()) return;
    setFilled(`Filled in ${fillFrom(text, kind, !!intake.area).join(", ")}. Check what's marked proposed.`);
    setText("");
  };

  return (
    <div className="onb-define">
      <div className="onb-describe">
        <div className="onb-describe__head">
          <Icon icon={SparklesIcon} />
          <span className="onb-row__title">Describe it in one go</span>
          <span className="muted small">– whatever it recognises fills the fields below</span>
        </div>
        <TextArea aria-label="Describe it in one go" placeholder={kind.fields[0].placeholder} value={text} onChange={(e) => setText(e.target.value)} onSubmitShortcut={fill} minRows={1} maxRows={4} />
        <div className="onb-describe__foot">
          <span className="muted small" aria-live="polite">{filled ?? "⌘ Enter fills them in."}</span>
          <Button variant="secondary" size="sm" disabled={!text.trim()} onClick={fill}>
            Fill in
          </Button>
        </div>
      </div>

      <fieldset className="onb-group">
        <legend className="eyebrow onb-group__legend">Who owns it</legend>
        <div className="onb-field" data-field="area">
          <FieldHead label="Business area" status={area ? "set" : "needed"} htmlFor="onb-area" />
          <Select
            id="onb-area"
            size="sm"
            placeholder="Choose the function that owns the outcome"
            value={intake.area}
            onChange={(v) => setIntake((i) => (i ? { ...i, area: v } : i))}
            options={businessAreas.map((a) => ({
              value: a.id,
              label: a.name,
              icon: <Icon icon={a.icon} />,
              description: a.subjectAreas.length ? `${plural(a.subjectAreas.length, "subject area")} · approved by the ${a.approverRole}` : "Subject areas coming soon",
              disabled: !a.subjectAreas.length,
            }))}
            error={showErrors && !area ? "Choose a business area to continue." : undefined}
            hint={
              area
                ? `Approvals go to the ${area.approverRole}, the ROI is credited to ${area.name}, and its subject areas come next.`
                : `It decides who approves, where the ROI is credited, and which subject areas you can pick (${industry} workspace).`
            }
          />
        </div>
      </fieldset>
      {groupFields(fieldsFor(kind, area)).map(({ group, title, fields }) => (
        <fieldset key={group} className="onb-group">
          <legend className="eyebrow onb-group__legend">{title}</legend>
          {fields.map((f) => (
            <SpecField
              key={f.key}
              field={f.key === "goal" ? { ...f, placeholder: goalPrompt } : f}
              area={area}
              status={statusOf(f, intake.values, intake.touched, area)}
              value={valueOf(f, intake.values, area)}
              onChange={(v) => set(f.key, v)}
              onAccept={() => accept(f.key)}
            />
          ))}
        </fieldset>
      ))}
    </div>
  );
}

/* ---------- The page ---------- */

export default function OnboardingPage() {
  const { intake: saved, spec } = useUseCase();
  const session = useSession();
  const intake = saved ?? emptyIntake();
  const kind = intake.kind ? kindOf(intake.kind) : null;
  const area = areaOf(intake.area);
  const [tried, setTried] = useState(false);
  const first = session?.name.split(" ")[0];
  /** Narrow (or zoomed in), the Assistant opens over the page */
  const narrow = useMedia("(max-width: 1100px)");
  /** The landing page opens with the left menu open (icons and names) and the Assistant closed: it's one click away
   *  on the sparkle button. Only a phone-sized window starts with the menu closed, so it doesn't cover the page */
  const [railOpen, toggleRail] = useRailOpen(!window.matchMedia("(max-width: 700px)").matches, { remember: false });
  const [assistantOpen, setAssistantOpen] = useState(false);

  const go = (step: 1 | 2) => setIntake((i) => (i ? { ...i, step } : i));
  const finish = () => {
    if (!kind || !area) {
      // The field says what's missing; the keyboard goes to it
      setTried(true);
      requestAnimationFrame(() => document.getElementById("onb-area")?.focus());
      return;
    }
    if (area.id === "media" && (kind.id !== "decision" || countStates(kind, intake.values, intake.touched, area).needed > 0)) { setTried(true); return; }
    const values = resolvedValues(kind, intake.values, area);
    const goal = typeof values.goal === "string" ? values.goal : "";
    startUseCase({
      kind: kind.id,
      area: area.id,
      values,
      touched: intake.touched,
      // The subject area that covers the KPIs asked for starts picked; the left panel still asks to confirm it
      subjects: area.id === "media" ? [] : suggestedSubjects(area.id, values).slice(0, 1),
      mediaSubjectVersion: area.id === "media" ? 3 : undefined,
      subjectsPicked: false,
      title: titleFrom(goal, kind),
      owner: session?.email ?? "",
      mediaFlowConfirmed: area.id === "media" ? false : undefined,
      graph: starterGraph({ kind: kind.id, values }),
    });
    navigate("/");
  };
  const counts = kind ? countStates(kind, intake.values, intake.touched, area) : null;
  const neededCount = (counts?.needed ?? 0) + (area ? 0 : 1);

  const engine: AssistantEngine<SetupAction> = {
    answer: (q) => answerSetup(q, intake),
    suggestions: setupSuggestions(intake),
    intro: "Not sure which kind fits, or what a field means? Ask in your own words, or describe the use case in a sentence and I'll draft it. I suggest; you apply.",
    starters: ["What's on this page?", "Which kind fits?", "How does setup work?", exampleDescription],
    badges: (
      <>
        <Badge tone="purple">Reads the setup</Badge>
        <Badge>{`Step ${intake.step} of 4`}</Badge>
        {kind && <Badge dot>{kind.title}</Badge>}
      </>
    ),
    placeholder: "Ask, or describe the use case in a sentence",
    sameChoice: (x, y) => (x.type === "field" && y.type === "field" && x.key === y.key) || (x.type === "kind" && y.type === "kind") || (x.type === "area" && y.type === "area"),
    appliedNote: "Applied. You can change it on the left.",
  };
  const assistant = assistantOpen && (
    <aside className={narrow ? "surface onb__assistant studio__overlay" : "surface onb__assistant"} aria-label="Assistant">
      <ScopedAssistantPanel
        base={engine}
        selection={{ business_area_id: intake.area ?? "product", screen: "setup" }}
        preview={draftPreview("New use case", null, { ...intake.values, kind: intake.kind, description: intake.described })}
        onClose={() => setAssistantOpen(false)}
      />
    </aside>
  );

  return (
    <div className="studio onb">
      <header className="app-header">
        <div className="app-header__start">
          <a href="/new" className="app-header__brand" aria-label="ROIzor Studio home">
            <Logo height={26} />
            <Badge tone="warning" className="app-header__studio">STUDIO</Badge>
          </a>
          <Separator orientation="vertical" className="app-header__sep" />
          <Breadcrumb className="app-header__crumbs" separator="slash" items={[{ label: "Optimization studio", href: "/new" }, { label: "New use case" }]} />
        </div>
        <span />
        <div className="app-header__end">
          <Tooltip content={assistantOpen ? "Close the assistant" : "Assistant"} side="bottom" delay={400}>
            <IconButton variant="ghost" icon={SparklesIcon} label="Assistant" aria-expanded={assistantOpen} pressed={assistantOpen} onClick={() => setAssistantOpen((open) => !open)} />
          </Tooltip>
          {spec && (
            <Button variant="ghost" size="sm" iconRight={<Icon icon={ArrowRightIcon} />} onClick={() => navigate("/")}>
              {`Back to “${spec.title}”`}
            </Button>
          )}
        </div>
      </header>

      <div className="onb__body" data-assistant={(assistantOpen && !narrow) || undefined} data-rail={railOpen || undefined}>
        <aside className="surface onb__rail" aria-label="Sections">
          {/* ROIzor's navigation; this is the Optimization studio. Its other places open once the use case is set up */}
          <IconRail expanded={railOpen} onToggle={toggleRail} active="optimization" onChange={() => spec && navigate("/")} locked={!spec} />
        </aside>
        <main className="surface onb__main">
          <div className="onb__grid">
            <section className="onb__content" aria-labelledby="onb-title">
              <p className="onb__eyebrow">{intake.step === 1 ? "New use case" : "Step 2 of 4 · Define it"}</p>
              <h2 id="onb-title" className="onb__title">
                {intake.step === 1 ? (first ? `Where would you like to start, ${first}?` : "Where would you like to start?") : `Define your ${kind?.title ?? "use case"}`}
              </h2>
              <p className="muted onb__lead">
                {intake.step === 1
                  ? "Open one of the FAST pipelines that are ready to run, or describe a new use case in a sentence."
                  : "The business area that owns the outcome, then what this kind needs. Nothing runs from here – this only writes the spec."}
              </p>

              {intake.step === 1 ? (
                <StepKind intake={intake} onDraft={startDraft} />
              ) : (
                kind && <StepDefine intake={intake} kind={kind} showErrors={tried} />
              )}

              {intake.step === 2 && (
                <footer className="onb__foot">
                  <span className="small onb__tally" aria-live="polite">
                    {counts && (
                      <>
                        <Badge tone="warning">{`${neededCount} needed`}</Badge>
                        <Badge tone="purple">{`${counts.proposed} proposed`}</Badge>
                        <Badge>{`${counts.default} default`}</Badge>
                      </>
                    )}
                  </span>
                  <span className="onb__nav">
                    <Button variant="secondary" size="sm" icon={<Icon icon={ChevronLeftIcon} />} onClick={() => go(1)}>
                      Back
                    </Button>
                    <Button variant="primary" size="sm" iconRight={<Icon icon={ChevronRightIcon} />} onClick={finish}>
                      Continue to the Studio
                    </Button>
                  </span>
                </footer>
              )}
              {intake.step === 2 && neededCount > 0 && (
                <p className="muted small onb__later">Needed fields can wait: the use case won't validate until they're filled, and you can fill them in the Studio.</p>
              )}
            </section>
          </div>
        </main>
        {assistant}
      </div>
    </div>
  );
}
