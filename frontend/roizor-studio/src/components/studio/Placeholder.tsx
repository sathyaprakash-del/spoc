/**
 * The one way the Studio says "there's nothing here", "nothing matches", "this isn't available" or "something went
 * wrong": an icon on a soft tile, then a title, then one line of what it means or what to do, then a button when
 * there is a next step. Built on affectUI's EmptyState, so every placeholder across the app looks and reads the same.
 *
 * - empty: nothing yet (no runs, no saved chats)          → inbox
 * - search: nothing matches a search or filters           → magnifier
 * - unavailable: not supported or not connected here yet  → dashed circle
 * - error: a request failed                               → alert, announced
 * - done: nothing left to do (every title is active)      → check, in green
 */
import type { ReactNode } from "react";
import { EmptyState } from "@/components/ui/empty-state";
import { AlertIcon, CircleCheckIcon, CircleDashedIcon, InboxIcon, SearchIcon, type IconData } from "@/lib/icons";
import { Icon } from "./Icon";

export type PlaceholderKind = "empty" | "search" | "unavailable" | "error" | "done";

const ICONS: Record<PlaceholderKind, IconData> = {
  empty: InboxIcon,
  search: SearchIcon,
  unavailable: CircleDashedIcon,
  error: AlertIcon,
  done: CircleCheckIcon,
};

export function Placeholder({ kind = "empty", icon, title, text, action, size = "md", className }: {
  kind?: PlaceholderKind;
  /** Overrides the kind's icon with one that names the thing (a calendar for a week, a megaphone for ads) */
  icon?: IconData;
  title: ReactNode;
  /** One line: what it means, or how to get past it */
  text?: ReactNode;
  /** The next step, when there is one: a small Button, or a few in a row */
  action?: ReactNode;
  /** sm inside a card, table or panel section; md where it is the page's or panel's only content */
  size?: "sm" | "md";
  className?: string;
}) {
  return (
    <EmptyState
      bare
      className={["placeholder", className].filter(Boolean).join(" ")}
      data-kind={kind}
      data-size={size}
      role={kind === "error" ? "alert" : "status"}
      icon={<Icon icon={icon ?? ICONS[kind]} size={size === "sm" ? 18 : 20} />}
      title={title}
      text={text}
      action={action}
    />
  );
}
