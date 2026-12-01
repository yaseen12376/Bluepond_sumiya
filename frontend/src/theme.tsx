import { useSyncExternalStore } from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import { cx } from "./components/ui";

/* Light ("calm light") or Midnight. The choice is kept per browser; "system" follows the operating system.
 * index.html applies it before the first paint, so a page never flashes the other theme. The switch cross-fades the
 * whole page (View Transitions; index.css `:root.theme-vt`), unless the user asked for reduced motion. */

export type ThemePref = "light" | "dark" | "system";
export type ThemeMode = "light" | "dark";
const KEY = "pcr-theme";
const BG: Record<ThemeMode, string> = { light: "#f6f7f9", dark: "#0a0d13" };

const media = () => window.matchMedia("(prefers-color-scheme: dark)");

function readPref(): ThemePref {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

let pref: ThemePref = readPref();
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

function modeOf(p: ThemePref): ThemeMode {
  return p === "system" ? (media().matches ? "dark" : "light") : p;
}

type VT = { finished: Promise<void>; ready?: Promise<void>; updateCallbackDone?: Promise<void> };
function paint(mode: ThemeMode, animate: boolean) {
  const root = document.documentElement;
  if (root.dataset.theme === mode) return;
  const go = () => {
    root.dataset.theme = mode;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", BG[mode]);
  };
  const start = (document as unknown as { startViewTransition?: (cb: () => void) => VT }).startViewTransition;
  if (!animate || !start || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return go();
  root.classList.add("theme-vt");
  const done = () => root.classList.remove("theme-vt");
  const vt = start.call(document, go);
  // a busy page can time the transition out: the theme still changes (go ran), so the rejections are expected
  vt.ready?.catch(() => {});
  vt.updateCallbackDone?.catch(() => {});
  vt.finished.then(done, done);
}

function setPref(p: ThemePref) {
  pref = p;
  try {
    if (p === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, p);
  } catch {
    /* private window: the choice lasts until the page closes */
  }
  paint(modeOf(p), true);
  emit();
}

if (typeof window !== "undefined") {
  // follow the OS while the choice is "system", and another tab's choice
  media().addEventListener("change", () => {
    if (pref !== "system") return;
    paint(modeOf(pref), true);
    emit();
  });
  window.addEventListener("storage", (e) => {
    if (e.key !== KEY && e.key !== null) return;
    pref = readPref();
    paint(modeOf(pref), false);
    emit();
  });
}

function subscribe(l: () => void) {
  listeners.add(l);
  return () => {
    listeners.delete(l);
  };
}

export function useTheme() {
  const p = useSyncExternalStore(subscribe, () => pref);
  const mode = useSyncExternalStore(subscribe, () => modeOf(pref));
  return { pref: p, mode, setPref, toggle: () => setPref(modeOf(pref) === "dark" ? "light" : "dark") };
}

/** Header button: the current theme's icon; a click switches between light and Midnight. */
export function ThemeToggle({ className }: { className?: string }) {
  const { mode, toggle } = useTheme();
  const dark = mode === "dark";
  const label = dark ? "Switch to the light theme" : "Switch to Midnight, the dark theme";
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      title={label}
      className={cx(
        "press relative inline-flex size-8 items-center justify-center rounded-lg text-fg-3 hover:bg-surface-3 hover:text-fg",
        "focus-visible:outline-2 focus-visible:outline-accent",
        className,
      )}
    >
      <Sun className={cx("theme-ico size-[17px]", dark && "is-off")} aria-hidden />
      <Moon className={cx("theme-ico absolute size-[17px]", !dark && "is-off")} aria-hidden />
    </button>
  );
}

const CHOICES = [
  ["light", Sun, "Light"],
  ["dark", Moon, "Midnight"],
  ["system", Monitor, "System"],
] as const;

/** Light · Midnight · System, for the account menu. */
export function ThemeChoice() {
  const { pref: p, setPref: set } = useTheme();
  return (
    <div role="radiogroup" aria-label="Theme" className="grid grid-cols-3 gap-0.5 rounded-lg bg-surface-3 p-[3px] ring-1 ring-line ring-inset">
      {CHOICES.map(([v, Icon, label]) => (
        <button
          key={v}
          type="button"
          role="radio"
          aria-checked={p === v}
          onClick={() => set(v)}
          className={cx(
            "flex items-center justify-center gap-1 rounded-md py-1 text-[12px] font-medium transition-[color,background-color,box-shadow] duration-150",
            "focus-visible:outline-2 focus-visible:outline-accent",
            p === v ? "bg-surface text-fg shadow-[0_0_0_1px_var(--bd),0_1px_2px_rgb(14_20_32/0.08)]" : "text-fg-3 hover:text-fg",
          )}
        >
          <Icon className="size-3.5" aria-hidden />
          {label}
        </button>
      ))}
    </div>
  );
}
