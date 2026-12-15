import { useEffect, useRef, useState } from "react";
import { CitationSource } from "./AssistantPanel";
import { AssistantReply, ReplyInline } from "./AssistantReply";
import { Button } from "@/components/ui/button";
import {
  listConversations, readConversation, type ConversationPage, type ConversationSummary, type SavedTurn,
} from "@/lib/assistantApi";
import { HistoryIcon, MessageIcon } from "@/lib/icons";
import { Placeholder } from "./Placeholder";

export function AssistantHistory({ id, email, area, onClose }: { id: string; email: string; area: string; onClose: () => void }) {
  const [page, setPage] = useState<ConversationPage | null>(null);
  const [selected, setSelected] = useState<ConversationSummary | null>(null);
  const [turns, setTurns] = useState<SavedTurn[] | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const request = useRef<AbortController | null>(null);

  async function load(read: (signal: AbortSignal) => Promise<void>) {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setError("");
    setLoading(true);
    try {
      await read(controller.signal);
    } catch (error) {
      if (!controller.signal.aborted) setError(error instanceof Error ? error.message : "History is unavailable.");
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  function list(offset: number) {
    void load(async (signal) => {
      const result = await listConversations(email, area, offset, signal);
      if (signal.aborted) return;
      setPage((previous) => offset && previous ? {
        ...result,
        conversations: [...new Map([...previous.conversations, ...result.conversations].map((item) => [item.id, item])).values()],
      } : result);
    });
  }

  function open(item: ConversationSummary) {
    setSelected(item);
    setTurns(null);
    void load(async (signal) => {
      const result = await readConversation(email, area, item.id, signal);
      if (!signal.aborted) setTurns(result.messages);
    });
  }

  useEffect(() => {
    list(0);
    return () => request.current?.abort();
  }, [email, area]);

  return (
    <aside id={id} className="assistant-history" aria-label="Assistant history" aria-busy={loading}>
      <header className="assistant-history__header">
        <h2>History</h2>
        <Button size="sm" variant="ghost" onClick={onClose}>Close</Button>
      </header>
      {error && (
        <Placeholder kind="unavailable" icon={HistoryIcon} size="sm"
          title="Chat history isn't available yet"
          text="Saved chats need the assistant service, which isn't connected in this workspace. Your current chat still works."
          action={<>
            <Button size="sm" variant="secondary" onClick={() => (selected && turns === null ? open(selected) : list(0))}>Try again</Button>
            <Button size="sm" variant="ghost" onClick={onClose}>Back to chat</Button>
          </>} />
      )}
      {loading && <p className="muted small assistant-history__loading" role="status">Loading history…</p>}
      {selected ? (
        <>
          <Button variant="ghost" size="sm" onClick={() => {
            request.current?.abort();
            setSelected(null);
            setError("");
            setLoading(false);
          }}>Back to conversations</Button>
          <h3>{selected.title}</h3>
          <ol className="assistant__log">
            {turns?.map((turn, index) => <li key={index} className="assistant__msg">
              <p className="assistant__q">{turn.question}</p>
              <AssistantReply text={turn.answer} />
              {!!turn.points?.length && <ul>{turn.points.map((point, i) => <li key={i}><ReplyInline text={point} /></li>)}</ul>}
              {!!turn.citations?.length && <details className="assistant__sources">
                <summary>Sources</summary>
                <ul>{turn.citations.map((citation, i) => <li key={i}><CitationSource citation={citation} /></li>)}</ul>
              </details>}
            </li>)}
          </ol>
        </>
      ) : (
        <>
          {page?.conversations.length === 0 && (
            <Placeholder icon={MessageIcon} size="sm" title="No saved chats yet"
              text="Chats you have with the assistant in this area are saved here."
              action={<Button size="sm" variant="secondary" onClick={onClose}>Start a chat</Button>} />
          )}
          <ul className="assistant-history__list">
            {page?.conversations.map((item) => <li key={item.id}>
              <button type="button" onClick={() => open(item)}>
                <span>{item.title}</span>
                <time dateTime={item.updated}>{new Date(item.updated).toLocaleString()}</time>
              </button>
            </li>)}
          </ul>
          {page?.next_offset != null && <Button size="sm" variant="secondary" disabled={loading} onClick={() => list(page.next_offset!)}>Load earlier chats</Button>}
        </>
      )}
    </aside>
  );
}
