/*
 * The Assistant, docked on the right: beside the canvas, the Report, Runs and Manage pages, and the new use case
 * setup. What it knows comes from an engine: flowEngine for a use case's flow, setupEngine (src/lib/setupAssistant.ts)
 * while one is being set up.
 *
 * Ask in plain words. It works out what you mean (src/lib/assistant.ts), shows that it's thinking and which parts
 * of the flow it checked (affectUI's ThinkingLoader and ToolCallCard), then answers. Steps it names are "Go to"
 * buttons; changes it suggests are buttons you apply – it never changes the flow by itself, and ⌘Z undoes any
 * change you applied. Copy and feedback sit under each answer (MessageActions).
 */
import { useEffect, useRef, useState, type ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import { MessageActions } from "@/components/ui/message-actions";
import { ScrollArea } from "@/components/ui/scroll-area";
import { TextArea } from "@/components/ui/text-area";
import { ThinkingLoader } from "@/components/ui/thinking-loader";
import { Tooltip } from "@/components/ui/tooltip";
import { ToolCallCard, ToolCallGroup } from "@/components/ui/tool-call-card";
import { answer, capabilities, suggestionsFor, type AssistantAction, type AssistantContext, type Reply } from "@/lib/assistant";
import { AnswerChart } from "./AnswerChart";
import { CheckIcon, SparklesIcon, XIcon } from "@/lib/icons";
import { Icon } from "./Icon";
import { readableSource, sourceHref, type AskOptions } from "@/lib/assistantApi";
import { PanelHead } from "./PropertiesPanel";
import { AssistantReply, ReplyInline } from "./AssistantReply";

/** What the Assistant knows and offers on a page */
export type AssistantEngine<A extends { label: string }> = {
  answer: (question: string, options?: AskOptions) => Reply<A> | Promise<Reply<A>>;
  contextKey?: string;
  areaLabel?: string;
  subtitle?: string;
  /** Questions that fit now, best first */
  suggestions: string[];
  /** Before the first question: what it's for, and questions to start with */
  intro: string;
  starters: string[];
  /** What it's reading, as Badges above the conversation */
  badges: ReactNode;
  placeholder: string;
  /** The title of a step an answer names, for its "Go to" button */
  stepTitle?: (id: string) => string | undefined;
  /** Actions that pick one value for the same thing: once one is applied, the others step back */
  sameChoice?: (a: A, b: A) => boolean;
  /** Shown once a change is applied */
  appliedNote: string;
};

/** The engine for a use case's flow: it reads the steps, the selected one and the page it's open on */
export function flowEngine(context: AssistantContext): AssistantEngine<AssistantAction> {
  return {
    answer: (q) => answer(q, context),
    suggestions: suggestionsFor(context),
    intro: `Ask anything about “${context.title}” in your own words: what it does, what's missing, or to change something. I check the flow as it is now and suggest changes you apply with one click.`,
    starters: ["What's on this page?", ...capabilities.slice(0, 5)],
    badges: (
      <>
        <Badge tone="purple">Reads the flow</Badge>
        {context.selected && <Badge dot>{`About: ${context.selected.title}`}</Badge>}
        {context.page && context.page !== "design" && <Badge>{`On: ${context.page[0].toUpperCase()}${context.page.slice(1)}`}</Badge>}
      </>
    ),
    placeholder: "Ask anything, e.g. “send it to finance@acme.com”",
    stepTitle: (id) => context.graph.nodes.find((n) => n.id === id)?.title,
    sameChoice: (a, b) => a.type === "setConfig" && b.type === "setConfig" && a.step === b.step && a.key === b.key,
    appliedNote: "Applied. ⌘Z undoes it.",
  };
}

/** One question and its answer. The page keeps these, so closing the Assistant doesn't lose them */
export type Message<A = AssistantAction> = {
  contextKey?: string;
  /** The request still bringing its answer (see inflight) */
  request?: string;
  pending?: boolean;
  progress?: string;
  id: number;
  question: string;
  reply: Reply<A>;
  /** When the "thinking" ends and the answer shows (ms since the epoch) */
  readyAt: number;
  /** How long it "thought", in ms */
  took: number;
  /** Which of its actions were applied, by index */
  applied: number[];
};

/** Pending answers belong to the mounted panel and are cancelled when it closes. */
const inflight = new Map<string, { promise: Promise<unknown>; controller: AbortController; started: number; owner: object | null; progress?: (message: string) => void }>();
let requests = 0;

const things = (n: number) => (n === 1 ? "1 thing" : `${n} things`);

function SourceText({ text }: { text: string }) {
  const display = readableSource(text);
  return <>
    <p>{display}</p>
    {display !== text && <details><summary>Original data</summary><pre className="assistant__full-source">{text}</pre></details>}
  </>;
}

/** Read the full source in place, with fresh authorization and no popup dependency. */
export function CitationSource({ citation }: { citation: { title: string; uri: string; version: string; excerpt?: string } }) {
  const [full, setFull] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [sourceError, setSourceError] = useState("");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const href = sourceHref(citation.uri, citation.version);
  const read = async () => {
    if (!href || pending) return;
    if (full !== null) { setFull(null); return; }
    const controller = new AbortController();
    active.current = controller;
    setPending(true); setSourceError("");
    try {
      const response = await fetch(href, { credentials: "same-origin", signal: controller.signal });
      if (response.status === 409) {
        if (!controller.signal.aborted) setSourceError("This source changed after the answer was generated. The original excerpt is shown here.");
        return;
      }
      if (!response.ok) throw new Error("Source unavailable");
      const source = await response.json();
      if (typeof source.text !== "string") throw new Error("Unsupported source");
      if (source.version !== citation.version) {
        if (!controller.signal.aborted) setSourceError("This source changed after the answer was generated. The original excerpt is shown here.");
        return;
      }
      if (!controller.signal.aborted) setFull(source.text);
    } catch {
      if (!controller.signal.aborted) setSourceError("This source is unavailable in the current context. Sign in or refresh the selection to check again.");
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  };
  return <>
    <span className="assistant__source-title">{citation.title}</span>
    {href && <a href={href} aria-expanded={full !== null} aria-busy={pending} onClick={(event) => { event.preventDefault(); void read(); }}>{pending ? "Loading full source…" : full !== null ? "Hide full source" : "Open full source"}</a>}
    {citation.excerpt ? <SourceText text={citation.excerpt} /> : <p className="muted">See the checked knowledge above for this source's evidence.</p>}
    {sourceError && <p role="alert">{sourceError}</p>}
    {full !== null && <div role="region" aria-label={`Full source: ${citation.title}`}><SourceText text={full} /></div>}
  </>;
}

/** The shortest time an answer "thinks" before it shows, behind the skeleton */
const MIN_THINKING_MS = 1000;

/** Grey lines where the answer will be, while it's on its way */
function AnswerSkeleton() {
  return (
    <div className="assistant__skeleton" aria-hidden="true">
      <span /><span /><span />
    </div>
  );
}

/** A fresh answer types out at least this fast (characters a millisecond)… */
const TYPE_MIN_RATE = 0.09;
/** …and never takes longer than this, however long it is */
const TYPE_MAX_MS = 1500;

/** A half-typed `**bold` or `code` would show its markers until it closes: close it for now */
function closeMarkup(text: string) {
  let out = text;
  if ((out.split("**").length - 1) % 2) out += "**";
  if ((out.replace(/\*\*/g, "").split("`").length - 1) % 2) out += "`";
  return out;
}

/** The answer's text and its points, typed out fast when the answer has just arrived; what comes after it (the
 *  changes to apply, links, sources) shows once the typing is done. An answer seen before shows whole */
function TypedAnswer({ text, points, ordered, fresh, onType, after }: {
  text: string; points: string[]; ordered: boolean; fresh: boolean; onType: () => void; after: ReactNode;
}) {
  const total = text.length + points.reduce((n, p) => n + p.length, 0);
  const [animate] = useState(() => fresh && total > 0 && !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
  const [n, setN] = useState(animate ? 0 : total);
  const typed = useRef(onType);
  typed.current = onType;
  useEffect(() => {
    if (!animate) return;
    const rate = Math.max(TYPE_MIN_RATE, total / TYPE_MAX_MS);
    const start = performance.now();
    let frame = requestAnimationFrame(function step(t) {
      const next = Math.min(total, Math.round((t - start) * rate));
      setN(next);
      typed.current();
      if (next < total) frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, []);

  const typing = n < total;
  let left = Math.max(0, n - text.length);
  const shownPoints = points.map((p) => { const part = p.slice(0, left); left = Math.max(0, left - p.length); return part; }).filter(Boolean);
  const List = ordered ? "ol" : "ul";
  return (
    <>
      <div className="assistant__answer" data-typing={typing || undefined}>
        <AssistantReply text={closeMarkup(text.slice(0, n))} />
      </div>
      {shownPoints.length > 0 && (
        <List className="assistant__points" aria-label={ordered ? "Steps" : "Answer details"}>
          {shownPoints.map((p, i) => <li key={i}><ReplyInline text={closeMarkup(p)} /></li>)}
        </List>
      )}
      {!typing && <div className="assistant__after">{after}</div>}
    </>
  );
}

export function AssistantPanel<A extends { label: string } = AssistantAction>({ engine, messages, onMessages, onAction, onShowStep, onClose, headerActions, history }: {
  engine: AssistantEngine<A>;
  messages: Message<A>[];
  onMessages: (m: Message<A>[]) => void;
  /** Applies a change the person picked; returns false if it no longer fits */
  onAction: (a: A) => boolean;
  onShowStep?: (id: string) => void;
  onClose?: () => void;
  headerActions?: ReactNode;
  history?: ReactNode;
}) {
  const [text, setText] = useState("");
  const [, tick] = useState(0);
  const end = useRef<HTMLDivElement>(null);
  /** Every message, from every context: changes are made to this list, so hidden ones are never dropped */
  const all = useRef(messages);
  all.current = messages;
  const shown = engine.contextKey ? messages.filter((m) => m.contextKey === engine.contextKey) : messages;
  const change = useRef(onMessages);
  change.current = onMessages;
  const commit = (next: Message<A>[]) => { all.current = next; change.current(next); };
  const now = Date.now();
  const thinking = shown.some((m) => m.pending || m.readyAt > now);
  /** This mounted panel: an answer in flight is delivered by the panel that owns it */
  const self = useRef({});
  const busy = () => all.current.some((m) => (!engine.contextKey || m.contextKey === engine.contextKey) && (m.pending || m.readyAt > Date.now()));

  /** Delivers an answer that arrived, if this panel still owns its request */
  const settle = (requestId: string, reply: Reply<A>) => {
    const entry = inflight.get(requestId);
    if (!entry || entry.owner !== self.current) return;
    inflight.delete(requestId);
    // A fast answer still waits out the skeleton, so it doesn't flash in
    commit(all.current.map((m) => m.request === requestId && m.pending ? { ...m, reply, pending: false, progress: "Writing the answer", readyAt: Math.max(Date.now(), entry.started + MIN_THINKING_MS), took: Date.now() - entry.started } : m));
  };
  /** Takes over a request in flight: its progress and answer now land in this panel */
  const attach = (requestId: string) => {
    const entry = inflight.get(requestId);
    if (!entry) return;
    entry.owner = self.current;
    entry.progress = (progress) => {
      if (inflight.get(requestId)?.owner === self.current) commit(all.current.map((m) => m.request === requestId ? { ...m, progress } : m));
    };
    void entry.promise.then((reply) => settle(requestId, reply as Reply<A>), (error: unknown) => settle(requestId, {
      intent: "unavailable", text: error instanceof Error ? error.message : "The assistant could not complete this request. Please try again.", steps: [], actions: [], checks: [], followUps: [],
    }));
  };
  /** Stops questions in flight and marks them cancelled. Every message is kept: one from another context is only
   *  hidden until that context is back */
  const cancel = (which: (m: Message<A>) => boolean) => {
    const stopped = all.current.filter((m) => m.pending && which(m));
    if (!stopped.length) return;
    for (const m of stopped) {
      if (!m.request) continue;
      inflight.get(m.request)?.controller.abort();
      inflight.delete(m.request);
    }
    commit(all.current.map((m) => stopped.includes(m) ? {
      ...m, pending: false, progress: undefined, readyAt: Date.now(), took: m.took,
      reply: { intent: "cancelled", text: "The request was cancelled. Ask again when you are ready.", steps: [], actions: [], checks: [], followUps: [] },
    } : m));
  };
  // Attach pending messages while mounted. Closing the panel ends its requests.
  useEffect(() => {
    for (const m of all.current) if (m.pending && m.request) attach(m.request);
    cancel((m) => !m.request || !inflight.has(m.request));
    return () => {
      for (const [requestId, entry] of inflight) {
        if (entry.owner !== self.current) continue;
        entry.controller.abort();
        inflight.delete(requestId);
      }
    };
  }, []);
  // A question asked in another scope (another account, business area or use case) no longer applies
  useEffect(() => { if (engine.contextKey) cancel((m) => m.contextKey !== engine.contextKey); }, [engine.contextKey]);

  // Re-render when the next answer is due. The timing lives in the message, so it survives closing the panel
  useEffect(() => {
    const due = shown.filter((m) => Number.isFinite(m.readyAt) && m.readyAt > Date.now()).map((m) => m.readyAt);
    if (!due.length) return;
    const t = window.setTimeout(() => tick((n) => n + 1), Math.min(...due) - Date.now() + 20);
    return () => window.clearTimeout(t);
  });

  // The newest message scrolls into view, and again when its answer arrives
  const lastReady = shown.length > 0 && shown[shown.length - 1].readyAt <= now;
  useEffect(() => {
    if (shown.length) end.current?.scrollIntoView({ block: "nearest" });
  }, [shown.length, lastReady]);

  const ask = (q: string) => {
    const question = q.trim();
    if (!question || busy()) return;
    const id = Math.max(0, ...all.current.map((m) => m.id)) + 1;
    const key = engine.contextKey;
    const requestId = `${Date.now().toString(36)}-${++requests}`;
    const controller = new AbortController();
    const started = Date.now();
    const empty: Reply<A> = { intent: "pending", text: "", steps: [], actions: [], checks: [], followUps: [] };
    try {
      const reply = engine.answer(question, { signal: controller.signal, onProgress: (progress) => inflight.get(requestId)?.progress?.(progress) });
      if (reply instanceof Promise) {
        inflight.set(requestId, { promise: reply, controller, started, owner: null });
        commit([...all.current, { id, request: requestId, question, reply: empty, pending: true, progress: "Checking the authorized business context", contextKey: key, readyAt: Infinity, took: 0, applied: [] }]);
        attach(requestId);
      } else {
        const took = Math.min(2400, Math.max(MIN_THINKING_MS, 700 + reply.checks.length * 320));
        commit([...all.current, { id, question, reply, contextKey: key, readyAt: Date.now() + took, took, applied: [] }]);
      }
    } catch (error) {
      commit([...all.current, { id, question, contextKey: key, reply: { ...empty, intent: "unavailable", text: error instanceof Error ? error.message : "The assistant is unavailable. Please try again." }, readyAt: Date.now(), took: 0, applied: [] }]);
    }
    setText("");
  };

  const apply = (m: Message<A>, i: number) => {
    if (!onAction(m.reply.actions[i])) return;
    commit(all.current.map((x) => (x.id === m.id ? { ...x, applied: [...x.applied, i] } : x)));
  };

  const titleOf = (id: string) => engine.stepTitle?.(id);
  const last = shown.at(-1);
  // What fits now (the selected step first), then what the last answer led to
  const chips = [...new Set(shown.length === 0 ? engine.suggestions : (last && last.readyAt <= now ? last.reply.followUps : []))].slice(0, shown.length === 0 ? 5 : 2);

  return (
    <div className="panel panel--assistant" role="region" aria-label="Assistant">
      <PanelHead
        icon={SparklesIcon}
        title="Assistant"
        titleBadge={engine.areaLabel && <Badge className="assistant-area-label" tone="purple">{engine.areaLabel}</Badge>}
        subtitle={engine.subtitle ?? "Suggests changes; you apply them"}
        actions={<>{headerActions}{onClose && <Tooltip content="Close the assistant" side="bottom" delay={300}><IconButton variant="ghost" size="sm" icon={XIcon} label="Close the assistant" onClick={onClose} /></Tooltip>}</>}
      />
      <ScrollArea className="panel__body" fade>
        {history ?? <div className="assistant">
          <div className="assistant__context">{engine.badges}</div>
          {shown.length === 0 && (
            <div className="assistant__intro">
              <p className="muted small">{engine.intro}</p>
              <div className="assistant__links">
                {engine.starters.map((c) => (
                  <Button key={c} variant="ghost" size="sm" onClick={() => ask(c)}>
                    {c}
                  </Button>
                ))}
              </div>
            </div>
          )}
          <ol className="assistant__log">
            {shown.map((m) => {
              const ready = !m.pending && m.readyAt <= now;
              const r = m.reply;
              const plain = [r.text, ...(r.points ?? []).map((p) => `• ${p}`)].join("\n");
              const steps = [...new Set(r.steps)].filter(titleOf);
              return (
                <li key={m.id} className="assistant__msg">
                  <p className="assistant__q">{m.question}</p>
                  <div className="assistant__a" aria-live="polite" aria-busy={!ready}>
                    {/* While it thinks; once done, the checks below say what it looked at */}
                    {!ready && (
                      <ThinkingLoader
                        size="sm"
                        variant="plain"
                        phases={m.request ? [m.progress ?? "Reading authorized knowledge"] : ["Reading the flow", r.checks.length > 1 ? `Checking ${things(r.checks.length)}` : "Checking the flow", "Writing the answer"]}
                        phase={m.request ? 0 : undefined}
                        interval={Math.max(240, Math.round(m.took / 3))}
                      />
                    )}
                    {!ready && <AnswerSkeleton />}
                    {ready && (
                      <>
                        {r.checks.length > 0 && (
                          <ToolCallGroup label={`Checked ${things(r.checks.length)}`} duration={m.took}>
                            {r.checks.map((c, i) => (
                              <ToolCallCard key={i} name={c.name} summary={c.summary} status="success" args={c.args} result={c.result} duration={engine.contextKey ? undefined : Math.round(m.took / r.checks.length)} />
                            ))}
                          </ToolCallGroup>
                        )}
                        <TypedAnswer
                          text={r.text}
                          points={r.points ?? []}
                          ordered={/\b(step[ -]by[ -]step|steps|how (do|can|should) i|walk me through)\b/i.test(m.question)}
                          fresh={now - m.readyAt < 1000}
                          onType={() => end.current?.scrollIntoView({ block: "nearest" })}
                          after={<>
                        {r.chart && <AnswerChart chart={r.chart} />}
                        {r.actions.length > 0 && (
                          <div className="assistant__apply" role="group" aria-label="Suggested changes">
                            {r.actions.map((a, i) => {
                              const done = m.applied.includes(i);
                              const settled = !done && m.applied.some((j) => engine.sameChoice?.(r.actions[j], a));
                              return (
                                <Button
                                  key={i}
                                  variant={done ? "ghost" : r.actions.length === 1 ? "primary" : "secondary"}
                                  size="sm"
                                  icon={done ? <Icon icon={CheckIcon} /> : undefined}
                                  disabled={done || settled}
                                  onClick={() => apply(m, i)}
                                >
                                  {a.label}
                                </Button>
                              );
                            })}
                          </div>
                        )}
                        {m.applied.length > 0 && <p className="muted small assistant__note">{engine.appliedNote}</p>}
                        {steps.length > 0 && onShowStep && (
                          <div className="assistant__links">
                            {steps.map((id) => (
                              <Button key={id} variant="ghost" size="sm" onClick={() => onShowStep?.(id)}>
                                {`Go to ${titleOf(id)}`}
                              </Button>
                            ))}
                          </div>
                        )}
                        {!!r.citations?.length && (
                          <details className="assistant__sources">
                            <summary>{`Sources (${r.citations.length})`}</summary>
                            <ul>
                              {r.citations.map((c) => (
                                <li key={`${c.sourceId}:${c.version}`}>
                                  <CitationSource citation={c} />
                                </li>
                              ))}
                            </ul>
                          </details>
                        )}
                        <MessageActions text={plain} actions={["copy", "feedback"]} label="Answer actions" />
                          </>}
                        />
                      </>
                    )}
                  </div>
                </li>
              );
            })}
          </ol>
          <div ref={end} />
        </div>}
      </ScrollArea>
      {!history && <footer className="assistant__composer">
        {chips.length > 0 && !thinking && <div className="assistant__chips" role="group" aria-label={shown.length ? "Continue the conversation" : "Suggested questions"}>
          {chips.map((s) => (
            <Button key={s} variant="secondary" size="sm" disabled={thinking} onClick={() => ask(s)}>
              {s}
            </Button>
          ))}
        </div>}
        <TextArea
          aria-label="Ask the assistant"
          placeholder={engine.placeholder}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            // Enter asks (⌘/Ctrl + Enter too); Shift + Enter is a new line; Enter that confirms an IME composition is left alone
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              ask(text);
            }
          }}
          minRows={2}
          maxRows={5}
        />
        <div className="assistant__foot">
          <span className="muted small assistant__keys" aria-live="polite">
            {thinking ? (
              "Answering… you can ask again in a moment"
            ) : (
              <>
                <kbd>Enter</kbd> to ask · <kbd>Shift</kbd> + <kbd>Enter</kbd> for a new line
              </>
            )}
          </span>
          <Button variant="primary" size="sm" disabled={!text.trim() || thinking} onClick={() => ask(text)}>
            Ask
          </Button>
        </div>
      </footer>}
    </div>
  );
}
