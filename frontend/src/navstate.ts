import { useSyncExternalStore } from "react";
import { isTyping } from "./components/motion";

/* Moving between claims (27 Nov 2026). The patterns come from record navigation in Oracle and Zoho, J and K in Gmail
 * and Jira, and Baymard's "return users to the same place":
 * - the list a claim was opened from (per tab), so a claim can step to the next one in it (‹ 3 of 7 ›, J and K);
 * - the claims list's address with its filters (per tab), so "Claims" goes back to the list as you left it;
 * - the claims each user opened last (in this browser), for search and Home;
 * - the switch for single-key shortcuts (/ ? J K and G then a letter), which WCAG 2.1.4 asks to be able to turn off.
 * Storage can be missing (a private window); everything here then lasts until the page closes, or falls back. */

const WORK = "pcr-worklist";
const LIST = "pcr-list-href";
const RECENT = "pcr-recent:";
const KEYS = "pcr-keys";
const MAX_RECENT = 8;

const session = () => window.sessionStorage;
const local = () => window.localStorage;

function get(store: () => Storage, key: string): string | null {
  try {
    return store().getItem(key);
  } catch {
    return null;
  }
}

function put(store: () => Storage, key: string, value: string) {
  try {
    store().setItem(key, value);
  } catch {
    /* no storage: the app still works, it just forgets */
  }
}

export type WorkList = { ids: string[]; label: string };

/** Remembers the list claims are opened from: its claim numbers in order, and its name ("Needs you · Claim amount"). */
export function setWorkList(ids: string[], label: string) {
  put(session, WORK, JSON.stringify({ ids, label }));
}

export function getWorkList(): WorkList | null {
  try {
    const v = JSON.parse(get(session, WORK) ?? "null") as WorkList | null;
    return v && Array.isArray(v.ids) && typeof v.label === "string" ? v : null;
  } catch {
    return null;
  }
}

/** The claims list as you left it (filters and sort), for "Claims" in the sidebar, the breadcrumb and G then C. */
export const setListHref = (href: string) => put(session, LIST, href);
export function listHref(): string {
  const v = get(session, LIST);
  return v && /^\/workbench(\?.*)?$/.test(v) ? v : "/workbench";
}

/** Claims this user opened, newest first (kept per user, since the demo users share one browser). */
export function recentIds(userId: string): string[] {
  try {
    const v = JSON.parse(get(local, RECENT + userId) ?? "[]") as unknown;
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

export function pushRecent(userId: string, claimId: string) {
  const ids = [claimId, ...recentIds(userId).filter((x) => x !== claimId)].slice(0, MAX_RECENT);
  put(local, RECENT + userId, JSON.stringify(ids));
}

let keysOn = typeof window === "undefined" || get(local, KEYS) !== "off";
const listeners = new Set<() => void>();

export function setShortcutsOn(on: boolean) {
  keysOn = on;
  put(local, KEYS, on ? "on" : "off");
  listeners.forEach((l) => l());
}

/** Whether single-key shortcuts are on (Ctrl/Cmd+K always works). */
export function useShortcutsOn(): boolean {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => {
        listeners.delete(l);
      };
    },
    () => keysOn,
  );
}

/** A single-key shortcut meant for the app: shortcuts are on, no modifier, not typing, and no dialog or menu is open. */
export function plainKey(e: KeyboardEvent): boolean {
  if (!keysOn || e.defaultPrevented || e.repeat || e.ctrlKey || e.metaKey || e.altKey || isTyping(e)) return false;
  return !document.querySelector('[aria-modal="true"], [role="menu"]');
}
