import { booleanAttribute, Component, computed, DestroyRef, inject, input, output, signal, type Signal } from "@angular/core";
import { Router } from "@angular/router";
import { LucideKeyboard } from "@lucide/angular";
import { Auth } from "../core/auth";
import { hotkey, presence } from "../core/motion";
import { listHref, plainKey, setShortcutsOn, shortcutsOn } from "../core/navstate";
import { injectPath } from "../core/router";
import { cx } from "../ui/cx";
import { Modal } from "../ui/overlays";
import { Slot } from "../ui/slot";

/* frontend/src/components/Shortcuts.tsx. Keyboard shortcuts (27 Nov 2026): "?" lists them, "/" opens search, G then a
 * letter goes to a page (Linear, GitHub, Gmail), J and K step through claims (ClaimPager). Single keys can be switched
 * off (WCAG 2.1.4); Ctrl/Cmd+K always works. Every shortcut is also a visible button or link: the keys only make it
 * faster. */

export const MAC = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.userAgent);
export const MOD = MAC ? "⌘" : "Ctrl";

export type GoTarget = { key: string; label: string; to: string; claim?: boolean };

/** Where G then a letter goes from here: the app's pages and, on a claim, its Brief, Documents and Photos. */
export function injectGoTargets(): Signal<GoTarget[]> {
  const auth = inject(Auth);
  const path = injectPath();
  return computed(() => {
    const m = path().match(/^\/claims\/([^/]+)/);
    const out: GoTarget[] = [];
    if (auth.can("portfolio.view")) out.push({ key: "l", label: "Leadership Dashboard", to: "/leadership" });
    out.push({ key: "w", label: "Workbench", to: listHref() });
    if (auth.can("claim.create")) out.push({ key: "i", label: "Claim Intake", to: "/intake" });
    out.push({ key: "t", label: "Audit Trail", to: "/audit" });
    if (auth.can("admin.manage")) out.push({ key: "a", label: "Admin", to: "/admin" });
    if (m) {
      const base = `/claims/${m[1]}`;
      out.push(
        { key: "b", label: "Brief", to: base, claim: true },
        { key: "d", label: "Documents", to: `${base}/documents`, claim: true },
        { key: "p", label: "Photos", to: `${base}/photos`, claim: true },
      );
    }
    return out;
  });
}

/** "?" and "/" and the G sequences. While a G waits for its letter (1.5 s), `going` is true and a hint shows. */
export function injectGlobalKeys({ openSearch, openSheet }: { openSearch: () => void; openSheet: () => void }) {
  const router = inject(Router);
  const targets = injectGoTargets();
  const going = signal(false);
  let timer = 0;
  const stop = () => {
    window.clearTimeout(timer);
    going.set(false);
  };
  inject(DestroyRef).onDestroy(() => window.clearTimeout(timer));

  hotkey(
    (e) => (e.key === "?" || e.key === "/") && plainKey(e),
    (e) => {
      e.preventDefault();
      stop();
      if (e.key === "?") openSheet();
      else openSearch();
    },
  );
  hotkey(
    (e) => (going() ? !e.ctrlKey && !e.metaKey && !e.altKey && e.key !== "Shift" : e.key === "g" && !e.shiftKey && plainKey(e)),
    (e) => {
      if (!going()) {
        e.preventDefault();
        going.set(true);
        window.clearTimeout(timer);
        timer = window.setTimeout(() => going.set(false), 1500);
        return;
      }
      const t = targets().find((x) => x.key === e.key.toLowerCase());
      stop();
      if (t) {
        e.preventDefault();
        void router.navigateByUrl(t.to);
      }
    },
  );
  return { going: going.asReadonly(), targets };
}

/** The small "G then …" card that shows while a G waits for its letter (React <GoHint>). */
@Component({
  selector: "ui-go-hint",
  host: { class: "contents" },
  template: `
    @if (p.mounted()) {
      <div
        role="status"
        [attr.data-state]="p.state()"
        class="ov-quick pointer-events-none fixed bottom-[calc(1rem+var(--bottom-nav,0px))] left-1/2 z-[85] w-max max-w-[calc(100vw-2rem)] -translate-x-1/2"
      >
        <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-xl bg-surface px-3.5 py-2.5 text-[12.5px] text-fg-2 shadow-[var(--shadow-pop)] ring-1 ring-line">
          <span class="flex items-center gap-1.5 text-fg-3"><span class="kbd">G</span> then</span>
          @for (t of targets(); track t.key) {
            <span class="inline-flex items-center gap-1.5"><span class="kbd">{{ t.key.toUpperCase() }}</span>{{ t.label }}</span>
          }
        </div>
      </div>
    }
  `,
})
export class GoHint {
  readonly show = input(false);
  readonly targets = input<GoTarget[]>([]);
  protected readonly p = presence(() => this.show(), 120);
}

/** On/off for single-key shortcuts: in the account menu and in the shortcut list (React <ShortcutSwitch>). */
@Component({
  selector: "button[uiShortcutSwitch]",
  host: {
    type: "button",
    role: "switch",
    "[attr.aria-checked]": "on()",
    "(click)": "toggle()",
    class: "flex w-full items-center gap-3 rounded-lg px-1.5 py-1 text-left focus-visible:outline-2 focus-visible:outline-accent",
  },
  template: `
    <span class="min-w-0 flex-1">
      <span class="block text-[13px] font-medium text-fg">Single-key shortcuts</span>
      <span class="block text-[11.5px] leading-snug text-fg-3">/ ? J K and G then a letter. {{ MOD }} K always works.</span>
    </span>
    <span aria-hidden="true" [class]="track()">
      <span [class]="knob()"></span>
    </span>
  `,
})
export class ShortcutSwitch {
  protected readonly MOD = MOD;
  protected readonly on = shortcutsOn;
  protected readonly track = computed(() => cx("relative h-5 w-9 shrink-0 rounded-full transition-colors duration-200", this.on() ? "bg-accent-solid" : "bg-line-2"));
  protected readonly knob = computed(() =>
    cx(
      "absolute top-0.5 left-0.5 size-4 rounded-full bg-[#fff] shadow-[0_1px_2px_rgb(0_0_0/0.25)] transition-transform duration-200 ease-out-soft",
      this.on() && "translate-x-4",
    ),
  );
  protected toggle() {
    setShortcutsOn(!this.on());
  }
}

type Row = { keys: string[][]; text: string; single?: boolean; sep?: string };

/** "?": every shortcut for where you are, grouped; single-key ones dim while they are switched off (React <ShortcutSheet>). */
@Component({
  selector: "ui-shortcut-sheet",
  imports: [Modal, Slot, ShortcutSwitch, LucideKeyboard],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="open()" (close)="close.emit()" title="Keyboard shortcuts" width="max-w-2xl">
      <svg slot="icon" lucideKeyboard class="size-4"></svg>
      <div class="grid gap-x-8 gap-y-5 sm:grid-cols-2 sm:grid-rows-[auto_auto_1fr]">
        @for (g of groups(); track g.title; let gi = $index) {
          <section [class]="gi === 0 ? 'sm:row-span-3' : ''">
            <h4 class="mb-1.5 text-[12px] font-medium text-fg-3">{{ g.title }}</h4>
            <dl class="divide-y divide-line">
              @for (r of g.rows; track r.text) {
                <div [class]="r.single && !on() ? 'flex items-center gap-3 py-1.5 opacity-45' : 'flex items-center gap-3 py-1.5'">
                  <dt class="min-w-0 flex-1 text-[13px] text-fg-2">{{ r.text }}</dt>
                  <dd class="flex shrink-0 items-center gap-1 text-[11px] text-fg-3">
                    @for (combo of r.keys; track $index; let i = $index) {
                      @if (i > 0 && r.sep) {<span class="px-0.5">{{ r.sep }}</span>}
                      @for (k of combo; track k) {<kbd class="kbd min-w-6 py-0.5 text-[11px]">{{ k }}</kbd>}
                    }
                  </dd>
                </div>
              }
            </dl>
          </section>
        }
      </div>
      <div class="mt-5 rounded-xl bg-surface-2 p-2 ring-1 ring-line ring-inset"><button uiShortcutSwitch></button></div>
    </ui-modal>
  `,
})
export class ShortcutSheet {
  readonly open = input(false, { transform: booleanAttribute });
  readonly close = output<void>();
  protected readonly on = shortcutsOn;
  private readonly targets = injectGoTargets();
  protected readonly groups = computed<{ title: string; rows: Row[] }[]>(() => [
    {
      title: "Anywhere",
      rows: [
        { keys: [[MOD, "K"]], text: "Search claims, stages, documents and actions" },
        { keys: [["/"]], text: "Search", single: true },
        { keys: [["?"]], text: "This list", single: true },
        ...this.targets()
          .filter((t) => !t.claim)
          .map((t) => ({ keys: [["G"], [t.key.toUpperCase()]], sep: "then", text: `Go to ${t.label}`, single: true })),
        { keys: [["Esc"]], text: "Close a dialog, menu or search" },
      ],
    },
    {
      title: "On a claim",
      rows: [
        { keys: [["J"]], text: "Next claim in your list", single: true },
        { keys: [["K"]], text: "Previous claim in your list", single: true },
        { keys: [["G"], ["B"]], sep: "then", text: "Brief", single: true },
        { keys: [["G"], ["D"]], sep: "then", text: "Documents", single: true },
        { keys: [["G"], ["P"]], sep: "then", text: "Photos", single: true },
      ],
    },
    {
      title: "Photos and documents",
      rows: [{ keys: [["←"], ["→"]], text: "Previous or next photo, or page" }],
    },
    {
      // calm review (1 Dec 2026): once an item in a stage's review list has the focus (clicked or tabbed to)
      title: "Review lists",
      rows: [
        { keys: [["N"]], text: "Go to the next open item", single: true },
        { keys: [["J"], ["K"]], text: "Next or previous item, once an item is selected", single: true },
        { keys: [["O"]], text: "Open or close the item's proof", single: true },
        { keys: [["A"]], text: "Accept (Undo shows for 10 seconds)", single: true },
        { keys: [["R"]], text: "Reject, with a reason", single: true },
        { keys: [["I"]], text: "Request information", single: true },
        { keys: [["U"]], text: "Reopen a decided item", single: true },
      ],
    },
    {
      // disc-v1 (1 Dec 2026): J and K keep stepping through claims until a card has the focus
      title: "Discrepancies on Supporting",
      rows: [
        { keys: [["J"], ["K"]], text: "Next or previous card, once a card is selected", single: true },
        { keys: [["O"]], text: "Open the selected card's photo or page", single: true },
      ],
    },
  ]);
}
