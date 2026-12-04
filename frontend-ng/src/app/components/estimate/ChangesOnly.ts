import { Component, computed, ElementRef, input, output, signal, viewChild } from "@angular/core";
import { LucideArrowRight, LucideGitCompareArrows } from "@lucide/angular";
import { date, money } from "../../lib/format";
import type { DiffChangeT, DiffLineT, EstDiffT } from "../../lib/types/estimate";
import type { Tone } from "../../ui/cx";
import { UI } from "../../ui/index";
import { Signed } from "../finance";

/* frontend/src/components/estimate/ChangesOnly.tsx. React's `onViewAll` is the output `viewAll`. */

const FIELD: Record<string, string> = {
  qty: "Quantity",
  unit: "Unit",
  unit_price: "Unit rate",
  total: "Total",
  description: "Description",
  room: "Room",
  tax: "Tax",
  op: "O&P",
  dep_pct: "Depreciation",
  depreciation: "Depreciation",
};
const MONEY = new Set(["unit_price", "total", "tax", "op", "depreciation"]);
const KIND: Record<DiffChangeT["kind"], { label: string; tone: Tone }> = {
  added: { label: "Added", tone: "sky" },
  removed: { label: "Removed", tone: "slate" },
  quantity: { label: "Quantity", tone: "amber" },
  rate: { label: "Rate", tone: "amber" },
  changed: { label: "Changed", tone: "purple" },
};

/** One cell of a changed line as the table shows it. */
export const show = (f: string, l: DiffLineT | null) => {
  const v = l ? (l as unknown as Record<string, string | null>)[f] : null;
  if (v === null || v === undefined || v === "") return "none";
  if (MONEY.has(f)) return money(v, true);
  if (f === "dep_pct") return `${Number(v)}%`;
  if (f === "qty") return Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 });
  return v;
};

/** A long diff opens folded (calm review, 2 Dec 2026: the rest folded). CLM-90009 has 633 changed lines, about 37,000 px
 *  of table under the review list. Folded, it keeps the FOLD changes that matter most: increases with no new evidence
 *  first, then the largest effect either way, still in line order. One click shows them all. */
const FOLD = 10;
/** Display order only: no money is calculated from this. */
const size = (c: DiffChangeT) => Math.abs(Number(c.delta) || 0);

/** Changes only between two estimate versions (PRD v2.1 §11.6): added, removed and modified lines, the net effect and
 * whether new evidence supports the increases. Unchanged lines are not shown here; "View All Line Items" has them.
 * <section uiChangesOnly [diff]="rv.diff" (viewAll)="…"></section> */
@Component({
  selector: "section[uiChangesOnly]",
  imports: [UI, Signed, LucideArrowRight, LucideGitCompareArrows],
  host: { class: "card overflow-hidden", "[attr.aria-label]": "'Changes from ' + diff().from + ' to ' + diff().to" },
  template: `
    <header class="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line px-5 py-3.5 sm:px-6">
      <svg lucideGitCompareArrows class="size-4 text-fg-3" aria-hidden="true"></svg>
      <h3 class="text-[14px] font-semibold text-fg">What changed, {{ diff().from }} → {{ diff().to }}</h3>
      <span class="text-[12.5px] text-fg-3">
        {{ diff().from_date ? date(diff().from_date) : diff().from_estimate_id }} → {{ diff().to_date ? date(diff().to_date) : diff().to_estimate_id }}
      </span>
      <button uiButton variant="secondary" size="sm" class="ml-auto" (click)="viewAll.emit()">View All Line Items</button>
    </header>

    <div
      class="grid grid-cols-2 divide-line border-b border-line sm:grid-cols-4 sm:divide-x [&>div]:px-5 [&>div]:py-3 max-sm:[&>div:nth-child(n+3)]:border-t max-sm:[&>div]:border-line"
    >
      @for (s of stats(); track s[0]) {
        <div>
          <div class="text-[12px] text-fg-3">{{ s[0] }}</div>
          <div [class]="s[0] === 'Net movement' ? 'text-[17px] font-semibold text-fg' : 'text-[17px] font-semibold'">
            <span uiSigned [v]="s[1]"></span>
          </div>
          <div class="text-[11.5px] text-fg-3">{{ s[2] }}</div>
        </div>
      }
    </div>

    @if (hdr().length > 0) {
      <p class="flex flex-wrap gap-x-5 gap-y-1 border-b border-line px-5 py-2.5 text-[12.5px] text-fg-2 sm:px-6">
        @for (h of hdr(); track h.key) {
          <span>
            {{ h.label }}: {{ money(h.before, true) }} → <span class="font-medium text-fg">{{ money(h.after, true) }}</span>{{ " " }}
            @if (h.delta) {
              <span uiSigned [v]="h.delta" class="text-[12px]"></span>
            }
          </span>
        }
      </p>
    }

    <div class="px-5 py-3 sm:px-6">
      <ui-notice [tone]="diff().rationale.unsupported ? 'warn' : 'info'"
        >{{ diff().rationale.text }}@if (diff().rationale.new_evidence.length > 0) { Newer: {{ newer() }}{{ diff().rationale.new_evidence.length > 4 ? "…" : "" }}.}</ui-notice
      >
    </div>

    @if (diff().changes.length === 0) {
      <p class="px-5 pb-4 text-[13.5px] text-fg-2 sm:px-6">No line changed between these versions.</p>
    } @else {
      <div #top class="scroll-mt-24 overflow-x-auto">
        <table class="tbl w-full">
          <thead>
            <tr>
              <th class="w-24">Change</th>
              <th class="w-12">Line</th>
              <th>Description</th>
              <th>What changed</th>
              <th class="text-right">Effect</th>
            </tr>
          </thead>
          <tbody>
            @for (r of shown(); track r.i) {
              @let c = r.c;
              <tr [class.text-fg-3]="c.kind === 'removed'">
                <td>
                  <span uiPill [tone]="KIND[c.kind].tone">{{ KIND[c.kind].label }}</span>
                </td>
                <td>
                  <span class="mono-id text-[11.5px]">{{ c.code ?? "" }}</span>
                </td>
                <td class="min-w-[220px]">
                  <span [class.line-through]="c.kind === 'removed'">{{ c.description }}</span>
                  @if (c.unsupported) {
                    <span class="mt-0.5 block text-[11.5px] text-warn">No new evidence on file for this increase</span>
                  }
                </td>
                <td class="min-w-[220px]">
                  @if (c.kind === "added" && c.after) {
                    <span class="text-fg-2"
                      >{{ c.after.room ? c.after.room + ": " : "" }}{{ show("qty", c.after) }} {{ c.after.unit ?? "" }} {{ c.after.unit_price ? "at " + money(c.after.unit_price, true) : "" }}</span
                    >
                  } @else if (c.kind === "removed" && c.before) {
                    <span class="text-fg-3">Was {{ money(c.before.total, true) }} in the earlier version</span>
                  } @else {
                    <ul class="space-y-0.5">
                      @for (f of c.fields; track f) {
                        <li class="text-[12.5px]">
                          <span class="text-fg-3">{{ FIELD[f] ?? f }}: </span>
                          <span class="text-fg-3 line-through decoration-fg-3/40">{{ show(f, c.before) }}</span>{{ " " }}<svg lucideArrowRight class="mx-0.5 inline size-3 text-fg-3" aria-hidden="true"></svg>{{ " " }}
                          <span class="font-medium text-warn">{{ show(f, c.after) }}</span>
                        </li>
                      }
                    </ul>
                  }
                </td>
                <td class="text-right">
                  <span uiSigned [v]="c.delta"></span>
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    }
    @if (many()) {
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line px-5 py-2.5 sm:px-6">
        <p class="text-[12.5px] text-fg-3">{{ foot() }}</p>
        <button uiButton variant="ghost" size="sm" class="ml-auto max-sm:h-11" [attr.aria-expanded]="all()" (click)="toggle()">
          {{ all() ? "Show the " + FOLD + " that matter most" : "Show all " + diff().changes.length + " changes" }}
        </button>
      </div>
    }
  `,
})
export class ChangesOnly {
  readonly diff = input.required<EstDiffT>();
  readonly viewAll = output<void>();
  protected readonly FIELD = FIELD;
  protected readonly KIND = KIND;
  protected readonly FOLD = FOLD;
  protected readonly money = money;
  protected readonly date = date;
  protected readonly show = show;
  protected readonly all = signal(false);
  private readonly top = viewChild<ElementRef<HTMLElement>>("top");

  protected readonly hdr = computed(() => this.diff().header.filter((h) => h.before !== null || h.after !== null));
  protected readonly many = computed(() => this.diff().changes.length > FOLD + 2); // folding away one or two rows would hide almost nothing
  protected readonly unsupported = computed(() => this.diff().changes.filter((c) => c.unsupported).length);
  protected readonly newer = computed(() =>
    this.diff()
      .rationale.new_evidence.slice(0, 4)
      .map((e) => e.name)
      .join(", "),
  );
  protected readonly stats = computed(() => {
    const n = this.diff().net;
    const l = (k: number) => `${k} line${k === 1 ? "" : "s"}`;
    return [
      ["Added", n.added, l(n.counts.added)],
      ["Removed", n.removed, l(n.counts.removed)],
      ["Modified", n.modified, l(n.counts.modified)],
      ["Net movement", n.net, "of the line items"],
    ] as const;
  });
  protected readonly shown = computed(() => {
    const rows = this.diff().changes.map((c, i) => ({ c, i }));
    if (!this.many() || this.all()) return rows;
    const keep = new Set(
      [...rows]
        .sort((a, b) => Number(b.c.unsupported) - Number(a.c.unsupported) || size(b.c) - size(a.c))
        .slice(0, FOLD)
        .map((r) => r.i),
    );
    return rows.filter((r) => keep.has(r.i));
  });
  protected readonly foot = computed(() =>
    this.all()
      ? `All ${this.diff().changes.length} changes, in line order.`
      : this.unsupported()
        ? `${FOLD} of ${this.diff().changes.length} changes: increases with no new evidence first, then the largest.`
        : `The ${FOLD} largest of ${this.diff().changes.length} changes, by their effect on the total.`,
  );

  protected toggle() {
    const was = this.all();
    this.all.set(!was);
    // folding up from the end of a long table: come back to where the table starts, not 37,000 px below it
    if (was) requestAnimationFrame(() => this.top()?.nativeElement.scrollIntoView({ block: "start" }));
  }
}
