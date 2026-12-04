import { afterNextRender, computed, DestroyRef, effect, inject, signal, type Signal } from "@angular/core";

/* frontend/src/components/motion.tsx, the non-visual half: reduced motion, presence (keep an overlay mounted while its
 * exit animation plays), "mounted one frame later" for CSS transitions, typing detection and global hotkeys. The
 * visual half (CountUp, Skeleton, Ring, Donut, BarList) is in ui/motion.ts. */

export const prefersReducedMotion = (): boolean =>
  typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

export function isTyping(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null;
  return !!t && (t.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName));
}

export type Presence = { mounted: Signal<boolean>; state: Signal<"open" | "closed"> };

/** Keeps an overlay mounted while its exit animation plays (React `usePresence`). Call in an injection context. */
export function presence(open: () => boolean, exitMs = 180): Presence {
  const kept = signal(open());
  effect((onCleanup) => {
    if (open()) {
      kept.set(true);
      return;
    }
    const t = window.setTimeout(() => kept.set(false), prefersReducedMotion() ? 0 : exitMs);
    onCleanup(() => window.clearTimeout(t));
  });
  return { mounted: computed(() => open() || kept()), state: computed(() => (open() ? "open" : "closed")) };
}

/** True one frame after the first render, so CSS transitions can run from their initial state (React `useMounted`). */
export function injectMounted(): Signal<boolean> {
  const m = signal(false);
  const destroy = inject(DestroyRef);
  afterNextRender(() => {
    const r = requestAnimationFrame(() => m.set(true));
    destroy.onDestroy(() => cancelAnimationFrame(r));
  });
  return m.asReadonly();
}

/** Global keyboard shortcut (React `useHotkey`): `match` decides which key events trigger `handler`. Call in an
 * injection context; the listener goes away with the component. */
export function hotkey(match: (e: KeyboardEvent) => boolean, handler: (e: KeyboardEvent) => void, enabled: () => boolean = () => true) {
  const fn = (e: KeyboardEvent) => {
    if (enabled() && match(e)) handler(e);
  };
  window.addEventListener("keydown", fn);
  inject(DestroyRef).onDestroy(() => window.removeEventListener("keydown", fn));
}

/** A window event listener that goes away with the component. */
export function listen<K extends keyof WindowEventMap>(type: K, fn: (e: WindowEventMap[K]) => void, opts?: boolean | AddEventListenerOptions) {
  window.addEventListener(type, fn, opts);
  inject(DestroyRef).onDestroy(() => window.removeEventListener(type, fn, opts));
}
