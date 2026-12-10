/*
 * New use case: the start screen.
 *
 * 1 Start – the Media FAST launch, already set up, as the featured card (it opens the use case in the Studio and
 *   shows what the latest run found); below it, start a new Archive to FAST use case, or describe one in a sentence
 * 2 Define it – the business area that owns the outcome, then the fields the kind needs, each marked needed,
 *   proposed or default
 * Subject areas and the flow are set in the Studio's left panel and canvas.
 * The Assistant sits on the right, as in the Studio: it reads the setup (src/lib/setupAssistant.ts) and proposes the
 * kind, the area, field values or a draft from a description, which you apply.
 * Nothing runs from here: it only writes the spec, kept as a draft in this browser (src/lib/spec.ts).
 */
import { useState } from "react";
import { mediaStarter } from "@/components/studio/MediaStudio";

import { Badge } from "@/components/ui/badge";
import { Breadcrumb } from "@/components/ui/breadcrumb";
import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import { Select } from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { TextArea } from "@/components/ui/text-area";
import { Tooltip } from "@/components/ui/tooltip";
import { AssistantPanel, type AssistantEngine, type Message } from "@/components/studio/AssistantPanel";
import { Icon } from "@/components/studio/Icon";
import { FieldHead, SpecField } from "@/components/studio/SpecFields";
import { IconRail } from "@/components/studio/IconRail";
import { Logo } from "@/components/studio/Logo";
import { useCase as sampleUseCase } from "@/data/studio-mock";
import { areaOf, businessAreas, industry, kindOf, kinds, type IntakeValue, type Kind } from "@/data/taxonomy";
import { ArrowRightIcon, ChevronLeftIcon, ChevronRightIcon, MediaIcon, SparklesIcon } from "@/lib/icons";
import { countStates, draftFromText, fieldsFor, groupFields, resolvedValues, starterGraph, statusOf, suggestedSubjects, titleFrom, valueOf } from "@/lib/intake";
import { navigate } from "@/lib/router";
import { useRailOpen } from "@/lib/rail";
import { answerSetup, exampleDescription, setupSuggestions, type SetupAction } from "@/lib/setupAssistant";
import { useMedia } from "@/lib/useMedia";
import { useSession } from "@/lib/session";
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

/** The featured card: the Media FAST launch, already set up. The whole card opens it in the Studio; the purple
 *  "Open in Studio" pill on its right only shows that it's clickable */
function ReadyCard() {
  const open = () => {
    startUseCase(mediaStarter());
    navigate("/");
  };
  return (
    <button type="button" className="onb-hero" onClick={open} aria-label="Open the Media FAST launch in the Studio">
      <span className="onb-hero__main">
        <span className="onb-hero__top">
          <span className="onb-tile onb-tile--lg" data-kind="media">
            <Icon icon={MediaIcon} size={22} />
          </span>
          <Badge tone="success" dot>Ready to run</Badge>
        </span>
        <span className="onb-hero__title">Media FAST launch</span>
        <span className="onb-hero__line">
          Turn the archive into themed FAST channels. It finds trending themes, checks every title's rights, schedules
          and costs each channel, then asks the programming head to approve.
        </span>
      </span>
      <span className="onb-hero__cta">
        Open in Studio
        <Icon icon={ArrowRightIcon} size={16} />
      </span>
    </button>
  );
}

/** A secondary start card: start a new use case of this kind. The whole card goes on to Define it */
function NewCard({ kind, onOpen }: { kind: Kind; onOpen: () => void }) {
  return (
    <button type="button" className="onb-card" onClick={onOpen} aria-label={`Start a new ${kind.title} use case`}>
      <span className="onb-card__top">
        <span className="onb-tile" data-kind={kind.id}>
          <Icon icon={kind.icon} size={18} />
        </span>
        <Badge>New</Badge>
      </span>
      <span className="onb-card__title">{kind.title}</span>
      <span className="onb-card__line">{kind.oneLiner}</span>
      <span className="onb-card__facts">
        <span>
          <span className="onb-card__label">What it changes</span>
          {kind.sideEffect}
        </span>
        <span>
          <span className="onb-card__label">Switched on by</span>
          {kind.switchOn}
        </span>
      </span>
      <span className="onb-card__cta">
        Start from scratch
        <Icon icon={ArrowRightIcon} size={15} />
      </span>
    </button>
  );
}

/** This build offers one new use case: the Archive to FAST channel decision, on the Decision Intelligence kind */
const shownKinds: Kind[] = kinds
  .filter((k) => k.id === "decision")
  .map((k) => ({ ...k, title: "Archive to FAST channel", oneLiner: "Launch themed FAST channels from the archive; the programming head approves", sideEffect: "A local launch package, after approval" }));

/** The second use case: opens the console, where the live Tamil and Telugu trends and the launchable channels are shown */
const trendScoutKind: Kind = {
  ...kinds.filter((k) => k.id === "analytics")[0],
  title: "Trend scout (India)",
  oneLiner: "An agent reads live Tamil and Telugu trends from the web and MCP tools, then shows which archive channels they point to",
  sideEffect: "Nothing: it only writes trend files",
  switchOn: "The programming team, any day",
};

function StepKind({ intake, onDraft, onNew }: { intake: Intake; onDraft: (text: string) => void; onNew: (kind: Kind["id"]) => void }) {
  const [text, setText] = useState(intake.described ?? "");
  const [busy, setBusy] = useState(false);
  const draft = () => {
    if (!text.trim() || busy) return;
    setBusy(true);
    window.setTimeout(() => {
      setBusy(false);
      onDraft(text);
    }, 700);
  };
  return (
    <div className="onb-start">
      <ReadyCard />
      <p className="onb-divider"><span>Or start something new</span></p>
      <div className="onb-start__new">
        {shownKinds.map((k) => (
          <NewCard key={k.id} kind={k} onOpen={() => onNew(k.id)} />
        ))}
        <NewCard kind={trendScoutKind} onOpen={() => navigate("/console")} />
        <div className="onb-describe">
          <div className="onb-describe__head">
            <span className="onb-tile" data-kind="assist">
              <Icon icon={SparklesIcon} size={18} />
            </span>
            <span className="onb-card__title">Describe it</span>
            <span className="onb-card__line">Write it in a sentence; the Assistant picks the kind and fills in what it can.</span>
          </div>
          <TextArea
            aria-label="Describe the use case"
            placeholder="e.g. Every Monday, explain gross margin to the Finance team"
            value={text}
            onChange={(e) => setText(e.target.value)}
            onSubmitShortcut={draft}
            minRows={3}
            maxRows={6}
          />
          <div className="onb-describe__foot">
            <span className="muted small">⌘ Enter drafts it</span>
            <Button variant="secondary" size="sm" icon={<Icon icon={SparklesIcon} />} loading={busy} disabled={!text.trim()} onClick={draft}>
              {busy ? "Drafting" : "Draft it"}
            </Button>
          </div>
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
  /** Narrow (or zoomed in), the Assistant opens over the page, and the rail starts closed (icons only) */
  const narrow = useMedia("(max-width: 1100px)");
  const [railOpen, toggleRail] = useRailOpen(!narrow);
  /** Open from the start when there's room for it beside the steps */
  const [assistantOpen, setAssistantOpen] = useState(() => window.matchMedia("(min-width: 1280px)").matches);
  const [chat, setChat] = useState<Message<SetupAction>[]>([]);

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
  const openSample = () => {
    startUseCase(sampleSpec());
    navigate("/");
  };

  const counts = kind ? countStates(kind, intake.values, intake.touched, area) : null;
  const neededCount = (counts?.needed ?? 0) + (area ? 0 : 1);

  /** Applies what the person picked from an answer */
  const applySetup = (a: SetupAction): boolean => {
    switch (a.type) {
      case "kind":
        setIntake((i) => (i ? { ...i, kind: a.kind } : i));
        return true;
      case "draft":
        if (a.mode === "fill" && kind) fillFrom(a.text, kind, !!area);
        else startDraft(a.text);
        return true;
      case "area":
        setIntake((i) => (i ? { ...i, area: a.area } : i));
        return true;
      case "field":
        setIntake((i) => (i ? { ...i, values: { ...i.values, [a.key]: a.value }, touched: [...new Set([...i.touched, a.key])] } : i));
        return true;
      case "accept": {
        if (!kind) return false;
        const keys = kind.fields.filter((f) => statusOf(f, intake.values, intake.touched, area) === "proposed").map((f) => f.key);
        setIntake((i) => (i ? { ...i, values: { ...i.values, ...Object.fromEntries(kind.fields.filter((f) => keys.includes(f.key)).map((f) => [f.key, valueOf(f, i.values, area)])) }, touched: [...new Set([...i.touched, ...keys])] } : i));
        return true;
      }
      case "step":
        if (a.step === 2 && !kind) return false;
        go(a.step);
        return true;
      case "finish":
        if (!kind || !area) return false;
        finish();
        return true;
      case "sample":
        openSample();
        return true;
    }
  };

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
      <AssistantPanel engine={engine} messages={chat} onMessages={setChat} onAction={applySetup} onClose={() => setAssistantOpen(false)} />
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
            <IconButton variant="ghost" icon={SparklesIcon} label="Assistant" aria-expanded={assistantOpen} pressed={assistantOpen} onClick={() => setAssistantOpen((o) => !o)} />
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
                  ? "Open the Media FAST launch that's ready to run, or start a new use case from scratch."
                  : "The business area that owns the outcome, then what this kind needs. Nothing runs from here – this only writes the spec."}
              </p>

              {intake.step === 1 ? (
                <StepKind
                  intake={intake}
                  onDraft={startDraft}
                  onNew={(id) => setIntake((i) => (i ? { ...i, kind: id, step: 2 } : i))}
                />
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
