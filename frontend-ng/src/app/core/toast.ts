import { ApiError } from "../lib/api";

/* The toast API of frontend/src/components/ui.tsx: `toast(text, kind, { ms, action })` from anywhere. The Toaster
 * (ui/toaster.ts, mounted once by the shell) registers itself as the sink. */

/** A toast's one action, e.g. "Undo" after a decision (disc-v1, 1 Dec 2026). */
export type ToastAction = { label: string; onClick: () => void };
export type ToastKind = "ok" | "error" | "info";
export type ToastInput = { kind: ToastKind; text: string; ms?: number; action?: ToastAction };

let push: (t: ToastInput) => void = () => {};

export function toast(text: string, kind: ToastKind = "ok", opts?: { ms?: number; action?: ToastAction }) {
  push({ text, kind, ...opts });
}

/** The Toaster's registration; returns the unregister function. */
export function setToastSink(fn: (t: ToastInput) => void): () => void {
  push = fn;
  return () => {
    if (push === fn) push = () => {};
  };
}

export function errText(e: unknown): string {
  if (e instanceof ApiError) return e.problems.length ? `${e.message}: ${e.problems.join("; ")}` : e.message;
  return e instanceof Error ? e.message : String(e);
}
