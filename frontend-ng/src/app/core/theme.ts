import { computed, Injectable, signal } from "@angular/core";

/* frontend/src/theme.tsx: Light ("calm light") or Midnight. The choice is kept per browser; "system" follows the
 * operating system. index.html applies it before the first paint, so a page never flashes the other theme. The switch
 * cross-fades the whole page (View Transitions; index.css `:root.theme-vt`), unless the user asked for reduced motion. */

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

type VT = { finished: Promise<void>; ready?: Promise<void>; updateCallbackDone?: Promise<void> };
function paint(mode: ThemeMode, animate: boolean) {
  const root = document.documentElement;
  if (root.dataset["theme"] === mode) return;
  const go = () => {
    root.dataset["theme"] = mode;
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

@Injectable({ providedIn: "root" })
export class Theme {
  private readonly prefSig = signal<ThemePref>(readPref());
  /** the OS preference, kept live so "system" follows it */
  private readonly osDark = signal(media().matches);

  readonly pref = this.prefSig.asReadonly();
  readonly mode = computed<ThemeMode>(() => {
    const p = this.prefSig();
    return p === "system" ? (this.osDark() ? "dark" : "light") : p;
  });

  constructor() {
    // follow the OS while the choice is "system", and another tab's choice
    media().addEventListener("change", (e) => {
      this.osDark.set(e.matches);
      if (this.prefSig() !== "system") return;
      paint(this.mode(), true);
    });
    window.addEventListener("storage", (e) => {
      if (e.key !== KEY && e.key !== null) return;
      this.prefSig.set(readPref());
      paint(this.mode(), false);
    });
  }

  setPref(p: ThemePref) {
    this.prefSig.set(p);
    try {
      if (p === "system") localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, p);
    } catch {
      /* private window: the choice lasts until the page closes */
    }
    paint(this.mode(), true);
  }

  toggle() {
    this.setPref(this.mode() === "dark" ? "light" : "dark");
  }
}
