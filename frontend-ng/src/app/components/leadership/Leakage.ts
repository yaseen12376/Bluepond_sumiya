/* frontend/src/components/leadership/Leakage.tsx */
import { Component, computed, input } from "@angular/core";
import { RouterLink } from "@angular/router";
import { LucideChevronRight } from "@lucide/angular";
import { injectMounted } from "../../core/motion";
import { injectLinkTree } from "../../core/router";
import { money } from "../../lib/format";
import type { LeadershipT, LeakSplit } from "../../lib/types/leadership";
import { Amount } from "../../ui/figures";
import { Card } from "../../ui/surfaces";

/* Leakage identified vs addressed (PRD v2.1 §15, §20). Identified is potential, never savings; only an accepted finding with
 * the "adjust" treatment is addressed. Widths use Number() for geometry only; amounts are formatted strings. */

const n = (v: string) => Number(v) || 0;

/** One stacked bar: addressed, still under review, accepted without an adjustment, dismissed. The host is React's root
 * div, so React's `className` is the host's own `class` (`<ui-split-bar [s]="x" class="mt-5" />`). */
@Component({
  selector: "ui-split-bar",
  host: { class: "flex h-2.5 overflow-hidden rounded-full bg-surface-3", role: "img", "[attr.aria-label]": "label()" },
  template: `
    @for (p of parts(); track p.t) {
      <span [class]="p.c" [title]="p.title" [style.width]="mounted() ? p.w : '0%'" style="transition: width 800ms var(--ease-expressive)"></span>
    }
  `,
})
export class SplitBar {
  readonly s = input.required<LeakSplit>();
  protected readonly mounted = injectMounted();
  protected readonly parts = computed(() => {
    const s = this.s();
    const total = Math.max(1, n(s.identified));
    return [
      { v: n(s.addressed), c: "bg-ok", t: "Addressed" },
      { v: n(s.under_review), c: "bg-warn", t: "Under review" },
      { v: n(s.accepted_no_adjustment), c: "bg-accent", t: "Accepted, no adjustment" },
      { v: n(s.dismissed), c: "bg-line-2", t: "Dismissed" },
    ].map((p) => ({ ...p, w: `${(p.v / total) * 100}%`, title: `${p.t}: ${money(String(p.v), true)}`, aria: `${p.t} ${money(String(p.v))}` }));
  });
  protected readonly label = computed(() => this.parts().map((p) => p.aria).join(", "));
}

@Component({
  selector: "ui-leakage-hero",
  imports: [RouterLink, Card, Amount, SplitBar],
  host: { class: "contents" },
  template: `
    @let l = d().leakage;
    <section
      uiCard
      title="Leakage identified vs addressed"
      subtitle="Identified is the potential amount flagged on findings. It is not savings until a reviewer accepts it with a settlement adjustment."
    >
      <div class="grid gap-5 sm:grid-cols-2">
        <a [routerLink]="link(l.drill)" class="group block rounded-lg p-1 -m-1 hover:bg-surface-2" title="Open the claims behind this figure">
          <div class="text-[12.5px] font-medium text-fg-2">Identified (potential)</div>
          <div class="num mt-1.5 text-[30px] leading-none font-semibold text-fg">
            <span uiAmount [value]="money(l.identified, true)"></span>
          </div>
          <div class="mt-1.5 text-[11.5px] text-fg-3">{{ l.counts.findings }} findings with an amount</div>
        </a>
        <a [routerLink]="link(l.drill_review)" class="group block rounded-lg p-1 -m-1 hover:bg-surface-2" title="Open the claims that still need a reviewer">
          <div class="text-[12.5px] font-medium text-fg-2">Addressed (accepted with adjustment)</div>
          <div class="num mt-1.5 text-[30px] leading-none font-semibold text-ok">
            <span uiAmount [value]="money(l.addressed, true)"></span>
          </div>
          <div class="mt-1.5 text-[11.5px] text-fg-3">{{ l.counts.addressed }} findings · {{ pctAddr() }}% of identified</div>
        </a>
      </div>
      <ui-split-bar [s]="l" class="mt-5" />
      <ul class="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[12px] text-fg-2">
        @for (k of keys(); track k.label) {
          <li class="inline-flex items-center gap-1.5">
            <span [class]="'size-2 rounded-full ' + k.c" aria-hidden="true"></span>
            {{ k.label }} <span class="num font-medium text-fg">{{ money(k.v) }}</span>
          </li>
        }
      </ul>
    </section>
  `,
})
export class LeakageHero {
  readonly d = input.required<LeadershipT>();
  protected readonly link = injectLinkTree();
  protected readonly money = money;
  protected readonly pctAddr = computed(() => {
    const l = this.d().leakage;
    return n(l.identified) ? Math.round((n(l.addressed) / n(l.identified)) * 100) : 0;
  });
  // React's <Key> rows, in its order
  protected readonly keys = computed(() => {
    const l = this.d().leakage;
    return [
      { c: "bg-ok", label: "Addressed", v: l.addressed },
      { c: "bg-warn", label: "Under review", v: l.under_review },
      { c: "bg-accent", label: "Accepted, no adjustment", v: l.accepted_no_adjustment },
      { c: "bg-line-2", label: "Dismissed", v: l.dismissed },
    ];
  });
}

/** Leakage by category: each row links to the claims that carry it. */
@Component({
  selector: "ui-by-category",
  imports: [RouterLink, Card, SplitBar, LucideChevronRight],
  host: { class: "contents" },
  template: `
    <section uiCard title="Leakage by category" subtitle="Select a category to open its claims in the Workbench" flush>
      @if (rows().length) {
        <ul class="divide-y divide-line">
          @for (x of bars(); track x.r.category) {
            <li>
              <a [routerLink]="link(x.r.drill)" class="group flex items-center gap-3 px-4 py-3 hover:bg-surface-2 sm:px-5">
                <div class="min-w-0 flex-1">
                  <div class="flex items-baseline justify-between gap-3">
                    <span class="truncate text-[13.5px] font-medium text-fg">{{ x.r.label }}</span>
                    <span class="num shrink-0 text-[13.5px] font-semibold text-fg">{{ money(x.r.identified) }}</span>
                  </div>
                  <div [style.width]="x.w" class="mt-1.5">
                    <ui-split-bar [s]="x.r" />
                  </div>
                  <div class="mt-1 text-[11.5px] text-fg-3">
                    {{ money(x.r.addressed) }} addressed · {{ money(x.r.under_review) }} under review · {{ x.r.open_findings }} open
                  </div>
                </div>
                <svg lucideChevronRight class="size-4 shrink-0 text-fg-3 transition-transform group-hover:translate-x-0.5" aria-hidden="true"></svg>
              </a>
            </li>
          }
        </ul>
      } @else {
        <p class="px-5 py-6 text-[13px] text-fg-3">No findings carry an amount yet.</p>
      }
    </section>
  `,
})
export class ByCategory {
  readonly rows = input.required<LeadershipT["by_category"]>();
  protected readonly link = injectLinkTree();
  protected readonly money = money;
  protected readonly bars = computed(() => {
    const rows = this.rows();
    const max = Math.max(1, ...rows.map((r) => n(r.identified)));
    return rows.map((r) => ({ r, w: `${Math.max(6, (n(r.identified) / max) * 100)}%` }));
  });
}
