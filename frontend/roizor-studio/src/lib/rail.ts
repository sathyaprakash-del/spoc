/*
 * Whether the navigation rail is open (each place with its name) or closed (icons only). The toggle at the rail's
 * top sets it, and it's kept in this browser, so it stays as you left it across pages and visits. Until it's been
 * set, each page picks: the start screen opens it when there's room, the Studio keeps it closed for the canvas.
 */
import { useState } from "react";

const KEY = "roizor-rail";

const read = (): boolean | null => {
  try {
    const v = localStorage.getItem(KEY);
    return v == null ? null : v === "open";
  } catch {
    return null;
  }
};

export function useRailOpen(fallback: boolean, opts?: { remember?: boolean }): [open: boolean, toggle: () => void] {
  const remember = opts?.remember ?? true;
  // A page that doesn't remember (the studio) always opens with `fallback` and keeps a toggle to this visit
  const [saved, setSaved] = useState<boolean | null>(remember ? read : null);
  const open = saved ?? fallback;
  const toggle = () => {
    const next = !open;
    if (!remember) return setSaved(next);
    try {
      localStorage.setItem(KEY, next ? "open" : "closed");
    } catch {
      /* private mode: it still toggles for this visit */
    }
    setSaved(next);
  };
  return [open, toggle];
}
