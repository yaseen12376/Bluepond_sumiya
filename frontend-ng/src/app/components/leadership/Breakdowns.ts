/* frontend/src/components/leadership/Breakdowns.tsx */
import { Component, computed, inject, input } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { LucideChevronRight } from "@lucide/angular";
import { injectLinkTree } from "../../core/router";
import { money } from "../../lib/format";
import type { LeadershipT, LeakSplit } from "../../lib/types/leadership";
import { cx } from "../../ui/cx";
import { Card } from "../../ui/surfaces";
import { SplitBar } from "./Leakage";

const n = (v: string) => Number(v) || 0;

const W = 560;
const H = 150;
const PAD = { l: 8, r: 8, t: 10, b: 24 };

/** Trend by month received: claims, identified and addressed. Plain SVG; each month links to its claims. */
@Component({
  selector: "ui-trend",
  imports: [Card],
  host: { class: "contents" },
  template: `
    <section uiCard title="Trend by month received" subtitle="Leakage identified and addressed on claims received each month">
      @if (rows().length) {
        <svg [attr.viewBox]="viewBox" class="h-auto w-full" role="img" aria-label="Leakage identified and addressed by month">
          <line [attr.x1]="pad.l" [attr.x2]="W - pad.r" [attr.y1]="H - pad.b" [attr.y2]="H - pad.b" stroke="var(--bd)" />
          @for (m of months(); track m.r.month) {
            <g role="link" tabindex="0" class="cursor-pointer outline-none" (click)="go(m.r.drill)" (keydown.enter)="go(m.r.drill)" [attr.aria-label]="m.aria">
              <title>{{ m.title }}</title>
              <rect [attr.x]="m.cx0 - slot() / 2" y="0" [attr.width]="slot()" [attr.height]="H" fill="transparent" />
              <rect [attr.x]="m.cx0 - bw() - 1" [attr.y]="m.ya" [attr.width]="bw()" [attr.height]="H - pad.b - m.ya" rx="3" fill="var(--ac)" opacity="0.85" />
              <rect [attr.x]="m.cx0 + 1" [attr.y]="m.yb" [attr.width]="bw()" [attr.height]="H - pad.b - m.yb" rx="3" fill="var(--gn)" />
              <text [attr.x]="m.cx0" [attr.y]="H - 8" text-anchor="middle" font-size="10.5" fill="var(--t3)">{{ m.label }}</text>
            </g>
          }
        </svg>
        <div class="mt-1 flex gap-4 text-[12px] text-fg-2">
          <span class="inline-flex items-center gap-1.5"><span class="size-2 rounded-sm bg-accent"></span> Identified</span>
          <span class="inline-flex items-center gap-1.5"><span class="size-2 rounded-sm bg-ok"></span> Addressed</span>
        </div>
      } @else {
        <p class="text-[13px] text-fg-3">No claims yet.</p>
      }
    </section>
  `,
})
export class Trend {
  readonly rows = input.required<LeadershipT["trend"]>();
  private readonly router = inject(Router);
  protected readonly W = W;
  protected readonly H = H;
  protected readonly pad = PAD;
  protected readonly viewBox = `0 0 ${W} ${H}`;
  protected readonly slot = computed(() => (W - PAD.l - PAD.r) / Math.max(1, this.rows().length));
  protected readonly bw = computed(() => Math.min(26, this.slot() / 2.6));
  protected readonly months = computed(() => {
    const rows = this.rows();
    const max = Math.max(1, ...rows.map((r) => n(r.identified)));
    const y = (v: number) => PAD.t + (H - PAD.t - PAD.b) * (1 - v / max);
    const slot = this.slot();
    return rows.map((r, i) => ({
      r,
      cx0: PAD.l + slot * i + slot / 2,
      ya: y(n(r.identified)),
      yb: y(n(r.addressed)),
      label: new Date(`${r.month}-01T00:00:00`).toLocaleDateString(undefined, { month: "short" }),
      aria: `${r.month}: ${r.claims} claims, ${money(r.identified)} identified, ${money(r.addressed)} addressed`,
      title: `${r.month}: ${r.claims} claims · identified ${money(r.identified, true)} · addressed ${money(r.addressed, true)}`,
    }));
  });
  protected go(to: string) {
    void this.router.navigateByUrl(to);
  }
}

const MIX_COLOR: Record<string, string> = {
  proceeding: "bg-ok",
  needs_review: "bg-warn",
  ineligible_hold: "bg-danger",
  processing_issues: "bg-fg-3",
};

/** Review-status mix: where open claims stand, one segment per Workbench queue. */
@Component({
  selector: "ui-review-mix",
  imports: [RouterLink, Card],
  host: { class: "contents" },
  template: `
    <section uiCard title="Review status" subtitle="Open claims by Workbench queue (Processing Issues can overlap another queue)">
      <div class="flex h-3 overflow-hidden rounded-full bg-surface-3">
        @for (x of segs(); track x.r.queue) {
          <a [routerLink]="link(x.r.drill)" [title]="x.r.label + ': ' + x.r.count" [class]="x.bar" [style.width]="x.w"></a>
        }
      </div>
      <ul class="mt-3 grid grid-cols-2 gap-2">
        @for (x of segs(); track x.r.queue) {
          <li>
            <a [routerLink]="link(x.r.drill)" class="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-[13px] hover:bg-surface-2">
              <span class="inline-flex items-center gap-2 text-fg-2">
                <span [class]="x.dot" aria-hidden="true"></span>
                {{ x.r.label }}
              </span>
              <span class="num font-semibold text-fg">{{ x.r.count }}</span>
            </a>
          </li>
        }
      </ul>
    </section>
  `,
})
export class ReviewMix {
  readonly rows = input.required<LeadershipT["review_mix"]>();
  protected readonly link = injectLinkTree();
  protected readonly segs = computed(() => {
    const rows = this.rows();
    const total = Math.max(1, rows.reduce((s, r) => s + r.count, 0));
    return rows.map((r) => {
      const c = MIX_COLOR[r.queue] ?? "bg-accent";
      return { r, w: `${(r.count / total) * 100}%`, bar: cx(c, "transition-[width] duration-700"), dot: cx("size-2 rounded-full", c) };
    });
  });
}

@Component({
  selector: "ui-by-adjuster",
  imports: [RouterLink, Card, SplitBar, LucideChevronRight],
  host: { class: "contents" },
  template: `
    <section uiCard title="By adjuster" subtitle="Open workload and leakage on each adjuster's claims" flush>
      @if (rows().length) {
        <div class="overflow-x-auto">
          <table class="tbl tbl-hover">
            <thead>
              <tr>
                <th>Adjuster</th>
                <th class="text-right">Open</th>
                <th class="text-right">Needs review</th>
                <th class="text-right">Flags</th>
                <th class="min-w-[160px]">Identified / addressed</th>
                <th class="text-right">Median days to close</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              @for (x of lines(); track x.r.name) {
                <tr>
                  <td class="font-medium text-fg">{{ x.r.name }}</td>
                  <td class="text-right tabular">
                    <a [routerLink]="link(x.r.drill)" class="text-accent hover:underline">{{ x.r.open }}</a>
                  </td>
                  <td class="text-right tabular">
                    @if (x.r.needs_review) {
                      <a [routerLink]="link(x.r.drill_review)" class="font-medium text-warn hover:underline">{{ x.r.needs_review }}</a>
                    } @else {
                      <span class="text-fg-3">0</span>
                    }
                  </td>
                  <td class="text-right tabular">{{ x.r.flags }}</td>
                  <td>
                    <div class="num text-[12.5px] text-fg">
                      {{ money(x.r.identified) }} <span class="text-fg-3">/</span>&ngsp;<span class="text-ok">{{ money(x.r.addressed) }}</span>
                    </div>
                    <ui-split-bar class="mt-1 !h-1.5" [s]="x.s" />
                  </td>
                  <td class="text-right tabular">
                    @if (x.r.median_cycle_days != null) {
                      {{ x.r.median_cycle_days }}
                    } @else {
                      <span class="text-fg-3">—</span>
                    }
                  </td>
                  <td class="text-right">
                    <a [routerLink]="link(x.r.drill)" [attr.aria-label]="'Open ' + x.r.name + '\\'s claims'">
                      <svg lucideChevronRight class="inline size-4 text-fg-3"></svg>
                    </a>
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      } @else {
        <p class="px-5 py-6 text-[13px] text-fg-3">No claims yet.</p>
      }
    </section>
  `,
})
export class ByAdjuster {
  readonly rows = input.required<LeadershipT["by_adjuster"]>();
  protected readonly link = injectLinkTree();
  protected readonly money = money;
  // each row's bar: addressed, and the rest of what was identified as under review (React built this inline)
  protected readonly lines = computed(() =>
    this.rows().map((r) => ({
      r,
      s: {
        identified: r.identified,
        addressed: r.addressed,
        under_review: String(n(r.identified) - n(r.addressed)),
        accepted_no_adjustment: "0",
        dismissed: "0",
        counts: { findings: 0, under_review: 0, addressed: 0 },
      } satisfies LeakSplit,
    })),
  );
}

function hours(h: number | null): string {
  if (h == null) return "—";
  return h < 48 ? `${h} h` : `${Math.round(h / 24)} d`;
}

/** Cycle time by module: median hours to complete and how many claims wait there now. */
@Component({
  selector: "ui-cycle-time",
  imports: [RouterLink, Card],
  host: { class: "contents" },
  template: `
    <section uiCard title="Cycle time" [subtitle]="'Median time to complete each module. Reviews are due ' + c().review_sla_days + ' days after the oldest open item.'">
      <ul class="divide-y divide-line">
        @for (s of c().stages; track s.stage) {
          <li>
            <a [routerLink]="link(s.drill)" class="flex items-center justify-between gap-3 py-2 text-[13px] hover:text-accent">
              <span class="text-fg-2">{{ s.label }}</span>
              <span class="flex items-baseline gap-4">
                <span class="text-[12px] text-fg-3">{{ s.waiting }} waiting</span>
                <span class="num w-14 text-right font-semibold text-fg">{{ hours(s.median_hours) }}</span>
              </span>
            </a>
          </li>
        }
      </ul>
    </section>
  `,
})
export class CycleTime {
  readonly c = input.required<LeadershipT["cycle"]>();
  protected readonly link = injectLinkTree();
  protected readonly hours = hours;
}
