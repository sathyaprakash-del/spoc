import { useEffect, useRef, useState } from "react";
import type { AssistantEngine } from "@/components/studio/AssistantPanel";
import type { Reply } from "./assistant";
import { AssistantRequestError, askAssistant, assistantSuggestions, groupCitations, readableSource, type AssistantSelection, type DraftPreview, type RagContext } from "./assistantApi";
import { areaOf } from "@/data/taxonomy";
import { useSession } from "./session";
import type { Graph } from "./flow";

export function draftPreview(title: string, graph: Graph | null, values: Record<string, unknown>): DraftPreview {
  return { title, nodes: (graph?.nodes ?? []).map(({ id, title, type, config, off }) => ({ id, title, type, config, off })),
    edges: (graph?.edges ?? []).map(({ from, to, port }) => ({ from, to, port })), values };
}

/** A fresh context version per request. crypto.randomUUID exists only in secure contexts (HTTPS or localhost). */
export function contextVersion(): string {
  const c = globalThis.crypto;
  if (typeof c?.randomUUID === "function") return c.randomUUID();
  const bytes = c.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

/** Network failures and 5xx responses mean the service is down: the local engine can still answer. */
function serviceDown(error: unknown): boolean {
  if (error instanceof AssistantRequestError) return error.status >= 500;
  return error instanceof TypeError;
}

const SUGGESTION_DELAY_MS = 400;

/**
 * Reuses the panel and keeps its local step navigation. The local guide can answer when the service is
 * unavailable or the user is signed out. All replies from this adapter are read-only.
 */
export function useRagAssistant<A extends { label: string }>(base: AssistantEngine<A>, selection: AssistantSelection, preview: DraftPreview | undefined, open: boolean, revision = ""): AssistantEngine<A> {
  const session = useSession();
  const email = session?.email ?? "";
  // The conversation's scope: who is asking, in which business area, about which saved use case. Moving between
  // screens, selecting steps and editing the draft keep the same conversation.
  const scopeKey = JSON.stringify([email, selection.business_area_id, selection.spec_id ?? ""]);
  // What suggestions depend on: the scope and the selection, not the draft's contents.
  const suggestionKey = JSON.stringify([email, selection, revision]);
  const scope = useRef(scopeKey);
  scope.current = scopeKey;
  const latestSelection = useRef(selection);
  latestSelection.current = selection;
  const conversation = useRef<{ scope: string; id?: string; sessionExpires?: number }>({ scope: scopeKey });
  if (conversation.current.scope !== scopeKey) conversation.current = { scope: scopeKey };
  const fallback = selection.step_id ? ["What does the selected step read and produce?", "How do workflow dependencies work?", "How can I verify an answer's sources?"]
    : ["What can this product help me do?", "How do business areas and subject areas relate?", "How can I verify an answer's sources?"];
  const [suggestions, setSuggestions] = useState<{ key: string; values: string[] }>({ key: "", values: [] });
  useEffect(() => {
    if (!open || !email) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void assistantSuggestions(email, { ...latestSelection.current, context_version: contextVersion() }, controller.signal).then((values) => {
        if (!controller.signal.aborted) setSuggestions({ key: suggestionKey, values });
      }).catch(() => { /* Asking still reports a real error; starter chips remain usable. */ });
    }, SUGGESTION_DELAY_MS);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [suggestionKey, open]);
  const questions = suggestions.key === suggestionKey && suggestions.values.length ? suggestions.values : fallback;
  return {
    ...base,
    areaLabel: areaOf(selection.business_area_id)?.name ?? "Product",
    contextKey: scopeKey,
    placeholder: "Ask about this business area, data, workflows or product",
    subtitle: "Answers from authorized business knowledge",
    intro: selection.business_area_id === "media" || selection.business_area_id === "product"
      ? "Ask about this product, business area or current selection. Answers use authorized knowledge and live records; source details are available with each answer."
      : "Ask about this business area's definitions and your draft. These screens are prototypes; live business records are not connected. Answers show their sources.",
    starters: questions.slice(0, 3), suggestions: questions,
    answer: async (question, options = {}) => {
      // The local engine reads the page as it is when the question is asked
      let local: Reply<A> | null = null;
      try {
        const value = base.answer(question);
        local = value instanceof Promise ? await value : value;
      } catch {
        local = null;
      }
      const offline = (reply: Reply<A>, reason: string): Reply<A> => ({
        ...reply,
        text: reply.actions.length
          ? "Use the Studio or setup controls to make changes. The Assistant can explain the current page and point you to relevant steps."
          : reply.text,
        actions: [],
        checks: [...reply.checks, { name: "Local guide", summary: reason }],
      });
      if (!email) {
        if (local) return offline(local, "Not signed in: answered from this page only, without business knowledge");
        throw new Error("Sign in before asking the assistant.");
      }
      const asked = scopeKey;
      const context: RagContext = { ...selection, context_version: contextVersion() };
      let answer;
      try {
        answer = await askAssistant(email, question, context, options, conversation.current.id, preview, conversation.current.sessionExpires);
      } catch (error) {
        if (options.signal?.aborted) throw error;
        if (local && serviceDown(error)) return offline(local, "The assistant service is unavailable: answered from this page only");
        throw error;
      }
      if (options.signal?.aborted || scope.current !== asked) throw new DOMException("Context changed", "AbortError");
      conversation.current = { scope: asked, id: answer.conversation_id, sessionExpires: answer.sessionExpires };
      const citations = groupCitations(answer.citations);
      return {
        intent: answer.status, text: answer.text, points: answer.points,
        steps: local?.steps ?? [], actions: [],
        checks: citations.map((source) => ({ name: source.live ? "Live business source" : "Knowledge source", summary: `${source.label ? `${source.label} · ` : ""}${source.title}`,
          result: [readableSource(source.excerpt), `Version: ${source.version}`, `Observed: ${source.observed_at}`, source.uri || "UI draft supplied with this question"].join("\n") })),
        followUps: answer.suggested_questions,
        // The service answers in words; a chart of the figures asked about is drawn here, from the page's own data
        chart: local?.chart,
        citations: citations.map((source) => ({ sourceId: source.source_id, title: `${source.label ? `${source.label} · ` : ""}${source.title}`, uri: source.uri, version: source.version, excerpt: source.excerpt })),
      };
    },
  };
}
