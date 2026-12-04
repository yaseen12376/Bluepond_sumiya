import { booleanAttribute, Component, computed, contentChildren, input, signal } from "@angular/core";
import { NgTemplateOutlet } from "@angular/common";
import { RouterLink } from "@angular/router";
import {
  LucideArrowRight,
  LucideChevronRight,
  LucideCopy,
  LucideFileText,
  LucideMapPinOff,
  LucideScanText,
  LucideTag,
  LucideTrendingUp,
  type LucideIconInput,
} from "@lucide/angular";
import { money, titleCase } from "../lib/format";
import type { CategoryAmountsT, FlagCategory } from "../lib/types";
import type { BridgeRowT, RowStatus } from "../lib/types/settlement";
import { injectMounted } from "../core/motion";
import { STATUS_LABEL, cx, type Tone } from "../ui/cx";
import { Slot, slotSet } from "../ui/slot";
import { SourceButton } from "./Evidence";
import { FindingActions, isOpenFinding } from "./review";

/* frontend/src/components/finance.tsx.
 *
 * Shared pieces of the money screens (estimate, invoices & financials, settlement).
 * Amounts arrive as exact decimal strings and are only formatted here: the browser never does money arithmetic. */

export const FLAG: Record<FlagCategory, { short: string; label: string; tone: Tone; color: string; icon: LucideIconInput }> = {
  quantity: { short: "Quantity ↑", label: "Quantity", tone: "amber", color: "#f59e0b", icon: LucideTrendingUp },
  price: { short: "Price ↑", label: "Unit price", tone: "teal", color: "#0d9488", icon: LucideTag },
  duplicate: { short: "Duplicate", label: "Duplicate", tone: "sky", color: "#0ea5e9", icon: LucideCopy },
  out_of_scope: { short: "Out of scope", label: "Scope", tone: "red", color: "#f43f5e", icon: LucideMapPinOff },
};

/** The words under a decided flag's chip (null while it is open or has no status). */
export function flagDecided(status: string | undefined): string | null {
  return status && !isOpenFinding(status) ? (STATUS_LABEL[status] ?? titleCase(status)) : null;
}

/** `title`: the tooltip, such as the flag's own title; a chip that opens its flag says so when none is given. `status`:
 * its finding's status. A decided flag is dimmed and says its status in words on a line under the chip, so it reads
 * where there is no tooltip (a phone, a screen reader). Under the label, not after it: after it, the line list's Flags
 * column grew from 120 to 183 px and the table scrolled sideways at 1280 px (30 Nov). `hit`: on a phone, a 44 px tap
 * area around a chip that opens its flag, without changing how it looks (index.css hit-44). Its button is drawn 36 px
 * tall there, so two chips 8 px apart never share a tap area.
 * <ui-flag-chip category="price" [onClick]="open" chipClass="…" title="…" status="…" hit />
 * React `onClick` is a function input (its presence makes the chip a button); React `className` is `chipClass`
 * (the chip's own span). Host: display: contents (the root is the chip, the button or the wrapper). */
@Component({
  selector: "ui-flag-chip",
  imports: [NgTemplateOutlet],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (decided()) {
      <span class="inline-flex flex-col items-start">
        <ng-container *ngTemplateOutlet="chip" />
        <span class="text-[11.5px] text-fg-3">{{ decided() }}</span>
      </span>
    } @else {
      <ng-container *ngTemplateOutlet="chip" />
    }
    <ng-template #chip>
      @if (onClick()) {
        <button type="button" (click)="onClick()!()" [class]="btnCls()" [attr.title]="title() ?? 'Show this flag'">
          <ng-container *ngTemplateOutlet="body" />
        </button>
      } @else {
        <ng-container *ngTemplateOutlet="body" />
      }
    </ng-template>
    <ng-template #body>
      <span [class]="bodyCls()" [attr.title]="onClick() ? null : (title() ?? null)">
        <span aria-hidden="true" class="size-1.5 rounded-[1.5px]" [style.background]="f().color"></span>
        {{ f().short }}
      </span>
    </ng-template>
  `,
})
export class FlagChip {
  readonly category = input.required<FlagCategory>();
  readonly onClick = input<(() => void) | undefined>();
  readonly chipClass = input<string>();
  readonly title = input<string>();
  readonly status = input<string>();
  readonly hit = input(false, { transform: booleanAttribute });
  protected readonly f = computed(() => FLAG[this.category()]);
  protected readonly decided = computed(() => flagDecided(this.status()));
  protected readonly bodyCls = computed(() => cx("chip gap-1.5 whitespace-nowrap", this.decided() && "opacity-60", this.chipClass()));
  protected readonly btnCls = computed(() =>
    cx("press rounded-md focus-visible:outline-2 focus-visible:outline-accent", this.hit() && "max-md:hit-44 max-md:inline-flex max-md:min-h-9 max-md:items-center"),
  );
}

/** Amount with tabular figures; negatives in accounting brackets.
 * <span uiAmt [v]="x" [cents]="false" strong class="…"></span>  (React `Amt`; `className` is the host's class) */
@Component({
  selector: "span[uiAmt]",
  host: { "[class]": "cls()" },
  template: `{{ text() }}`,
})
export class Amt {
  readonly v = input<string | null | undefined>();
  readonly cents = input(true, { transform: booleanAttribute });
  readonly strong = input(false, { transform: booleanAttribute });
  protected readonly cls = computed(() => cx("num whitespace-nowrap", this.strong() && "font-semibold text-fg"));
  protected readonly text = computed(() => money(this.v(), this.cents()));
}

/** The text of a signed amount: "", "+" or "−" then the money; "—" for none. */
export function signedText(v: string | null | undefined, cents = true): string {
  if (v === null || v === undefined || v === "") return "—";
  const neg = v.startsWith("-");
  const zero = /^-?0*(\.0*)?$/.test(v);
  return (zero ? "" : neg ? "−" : "+") + money(neg ? v.slice(1) : v, cents);
}

/** A decimal string shown with an explicit sign, e.g. +$1,200.00 or −$788.00.
 * <span uiSigned [v]="x" [cents]="false"></span> */
@Component({
  selector: "span[uiSigned]",
  host: { "[class]": "cls()" },
  template: `{{ text() }}`,
})
export class Signed {
  readonly v = input<string | null | undefined>();
  readonly cents = input(true, { transform: booleanAttribute });
  protected readonly cls = computed(() => {
    const v = this.v();
    if (v === null || v === undefined || v === "") return "text-slate-400";
    const neg = v.startsWith("-");
    const zero = /^-?0*(\.0*)?$/.test(v);
    return cx("num whitespace-nowrap", zero ? "text-slate-400" : neg ? "text-emerald-700" : "text-amber-700");
  });
  protected readonly text = computed(() => signedText(this.v(), this.cents()));
}

/** How the rows of a document were read: the PDF text layer (exact), or the vision model (check against the page).
 * <ui-read-method [methods]="m" ocr />  Renders nothing when there are no rows. Host: display: contents. */
@Component({
  selector: "ui-read-method",
  imports: [LucideFileText, LucideScanText],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (n()) {
      <span [class]="cls()" [attr.title]="tip()">
        @if (exact()) {
          <svg lucideFileText class="size-3"></svg>
        } @else {
          <svg lucideScanText class="size-3"></svg>
        }
        {{ label() }}
      </span>
    }
  `,
})
export class ReadMethod {
  readonly methods = input.required<{ layout: number; model: number }>();
  readonly ocr = input(false, { transform: booleanAttribute });
  protected readonly n = computed(() => this.methods().layout + this.methods().model);
  protected readonly exact = computed(() => this.methods().layout === this.n());
  protected readonly cls = computed(() => cx("chip", !this.exact() && "bg-warn-soft text-warn"));
  protected readonly tip = computed(() =>
    this.exact()
      ? "Each row was parsed from the PDF's own text layer, then checked: quantity × unit price = total."
      : `${this.methods().model} row(s) were read by the local vision model${this.ocr() ? " from a scanned or photographed page" : ""}. Check them against the page.`,
  );
  protected readonly label = computed(() => (this.exact() ? `${this.n()} rows from the PDF text` : `${this.methods().model} of ${this.n()} rows read by AI`));
}

/** Potential vs confirmed amounts per category (AC-046: potential is never shown as savings).
 * <ui-category-breakdown [rows]="rows" [colors]="colors" [onPick]="pick">  (React `onPick`: a function input; its
 * presence makes each row a button). The `empty` slot is React's `empty` (default "Nothing flagged").
 * Host: display: contents (the root is the list or the empty line). */
@Component({
  selector: "ui-category-breakdown",
  imports: [NgTemplateOutlet, Amt],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!shown().length) {
      <p class="py-6 text-center text-sm text-slate-500">
        @if (s.has("empty")) {
          <ng-content select="[slot=empty]" />
        } @else {
          Nothing flagged
        }
      </p>
    } @else {
      <ul class="space-y-3.5">
        @for (r of shown(); track r.category; let i = $index) {
          @let total = r.counts.open + r.counts.confirmed + r.counts.closed;
          <li class="reveal" [style.--i]="i">
            @if (onPick()) {
              <button type="button" (click)="onPick()!(r.category)" class="group block w-full cursor-pointer text-left">
                <ng-container *ngTemplateOutlet="inner" />
              </button>
            } @else {
              <div class="group block w-full text-left">
                <ng-container *ngTemplateOutlet="inner" />
              </div>
            }
            <ng-template #inner>
              <div class="flex items-baseline justify-between gap-3 text-[13px]">
                <span class="flex min-w-0 items-center gap-2 text-slate-700 group-hover:text-ink">
                  <span class="size-2 shrink-0 rounded-full" [style.background]="colors()[r.category] ?? '#94a3b8'"></span>
                  <span class="truncate">{{ r.label }}</span>
                  <span class="text-[11px] text-slate-400 tabular">{{ total }}</span>
                </span>
                <span uiAmt [v]="r.under_review" strong></span>
              </div>
              <div class="mt-1.5 flex h-1.5 gap-px overflow-hidden rounded-full bg-slate-100">
                @for (g of segs(r); track g[0]) {
                  <span
                    class="h-full rounded-full"
                    [style.width]="mounted() ? (g[1] / total) * 100 + '%' : '0%'"
                    [style.background]="g[2]"
                    [style.opacity]="g[3]"
                    [style.transition]="'width 700ms var(--ease-expressive) ' + i * 60 + 'ms'"
                  ></span>
                }
              </div>
              <div class="mt-1 flex flex-wrap gap-x-3 text-[11px] text-slate-500">
                <span>{{ r.counts.open }} open</span>
                @if (r.counts.confirmed > 0) {
                  <span class="text-ink">{{ money(r.confirmed, true) }} confirmed</span>
                }
                @if (r.counts.closed > 0) {
                  <span>{{ money(r.dismissed, true) }} dismissed or waived</span>
                }
              </div>
            </ng-template>
          </li>
        }
      </ul>
    }
  `,
})
export class CategoryBreakdown {
  readonly rows = input.required<CategoryAmountsT[]>();
  readonly colors = input.required<Record<string, string>>();
  readonly onPick = input<((category: string) => void) | undefined>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly mounted = injectMounted();
  protected readonly money = money;
  protected readonly shown = computed(() => this.rows().filter((r) => r.counts.open + r.counts.confirmed + r.counts.closed > 0));
  protected segs(r: CategoryAmountsT): [string, number, string, number][] {
    const c = this.colors()[r.category] ?? "#94a3b8";
    return (
      [
        ["under", r.counts.open, c, 1],
        ["confirmed", r.counts.confirmed, "#0f172a", 0.75],
        ["closed", r.counts.closed, "#cbd5e1", 1],
      ] as [string, number, string, number][]
    ).filter((g) => g[1]);
  }
}

/* ---------- Statement of Loss bridge and settlement letter rows (PRD v2.1 §13, §14.1) ---------- */

const ROW: Record<RowStatus, { label: string; chip: string; mark: string }> = {
  pass: { label: "Pass", chip: "bg-ok-soft text-ok", mark: "bg-ok" },
  flag: { label: "Flag", chip: "bg-danger-soft text-danger", mark: "bg-danger" },
  review: { label: "Review", chip: "bg-warn-soft text-warn", mark: "bg-warn" },
  unable: { label: "Unable to verify", chip: "bg-surface-3 text-fg-2", mark: "bg-fg-3" },
  info: { label: "For review", chip: "bg-surface-3 text-fg-2", mark: "bg-fg-3" },
};

/** <span uiRowChip [status]="r.status"></span> */
@Component({
  selector: "span[uiRowChip]",
  host: { "[class]": "cls()" },
  template: `{{ label() }}`,
})
export class RowChip {
  readonly status = input.required<RowStatus>();
  protected readonly cls = computed(() => cx("inline-flex items-center rounded-md px-2 py-0.5 text-[11.5px] font-medium whitespace-nowrap", ROW[this.status()].chip));
  protected readonly label = computed(() => ROW[this.status()].label);
}

const isNumText = (v: string | null) => v !== null && /^-?[\d.]+$/.test(v);
/** A bridge cell's text: the money for a number, the text itself, or a dash. */
export const shownText = (v: string | null) => (v === null || v === "" ? "—" : isNumText(v) ? money(v, true) : v);
export { isNumText };

/** One figure of a bridge line. <ui-bridge-cell label="Document" [v]="r.sol" [strong]="bad" /> */
@Component({
  selector: "ui-bridge-cell",
  host: { class: "block min-w-0 sm:text-right" },
  template: `
    <span class="mr-2 text-[11px] text-fg-3 sm:hidden">{{ label() }}</span>
    <span [class]="cls()">{{ text() }}</span>
  `,
})
export class BridgeCell {
  readonly label = input.required<string>();
  readonly v = input.required<string | null>();
  readonly strong = input(false, { transform: booleanAttribute });
  protected readonly cls = computed(() => cx("text-[13px]", isNumText(this.v()) ? "num" : "text-pretty", this.strong() ? "font-semibold text-fg" : "text-fg-2"));
  protected readonly text = computed(() => shownText(this.v()));
}

/** <li uiBridgeLine [r]="r" [claimId]="id" [canAct]="a" [quiet]="false" [i]="i"></li> */
@Component({
  selector: "li[uiBridgeLine]",
  imports: [RouterLink, SourceButton, FindingActions, BridgeCell, RowChip, LucideChevronRight],
  host: { "[class]": "cls()", "[style.--i]": "ix()" },
  template: `
    <div class="grid grid-cols-[1fr_auto] items-start gap-x-4 gap-y-1 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,0.9fr)_auto]">
      <div class="flex min-w-0 items-start gap-2.5">
        <span aria-hidden="true" [class]="markCls()"></span>
        <span [class]="labelCls()">{{ r().label }}</span>
      </div>
      <div class="col-start-2 row-start-1 justify-self-end sm:order-last">
        <span uiRowChip [status]="r().status"></span>
      </div>
      <ui-bridge-cell label="Document" [v]="r().sol" />
      <ui-bridge-cell label="App" [v]="r().app" />
      <ui-bridge-cell label="Difference" [v]="r().difference" [strong]="bad()" />
    </div>
    @if (!quiet() || bad()) {
      <p [class]="reasonCls()">{{ r().reason }}</p>
    }
    <div class="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-fg-3 sm:pl-[19px]">
      @if (r().refs.length > 0) {
        <ui-source-button [refs]="r().refs" [title]="r().label" [value]="r().sol" />
      }
      @if (r().steps) {
        <button type="button" class="link inline-flex items-center gap-0.5" (click)="steps.set(!steps())" [attr.aria-expanded]="steps()">
          <svg lucideChevronRight [class]="chevCls()"></svg> How the app got there
        </button>
      }
      @if (r().link) {
        <a [routerLink]="['/claims', claimId(), r().link]" class="link">Open</a>
      }
    </div>
    @if (steps() && r().steps) {
      <ul class="mt-2 max-w-md space-y-1 rounded-lg bg-surface-2 px-3 py-2 text-[12.5px] sm:ml-[19px]">
        @for (x of r().steps; track x.label) {
          <li class="flex justify-between gap-3">
            <span class="text-fg-2">{{ x.label }}</span>
            <span class="num text-fg">{{ money(x.app, true) }}</span>
          </li>
        }
        <li class="flex justify-between gap-3 border-t border-line pt-1 font-medium">
          <span>Net rebuilt (participation as printed, not allocated)</span>
          <span class="num">{{ money(r().app, true) }}</span>
        </li>
      </ul>
    }
    @if (r().finding && canAct()) {
      <div class="sm:pl-[19px]"><ui-finding-actions [f]="r().finding!" [claimId]="claimId()" /></div>
    }
    @if (r().finding && !canAct() && r().finding!.status !== "open") {
      <p class="mt-1 text-[12px] text-fg-3 sm:pl-[19px]">Decided: {{ r().finding!.status.replace("_", " ") }}</p>
    }
  `,
})
export class BridgeLine {
  readonly r = input.required<BridgeRowT>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  readonly quiet = input.required<boolean>();
  readonly i = input.required<number>();
  protected readonly steps = signal(false);
  protected readonly money = money;
  protected readonly bad = computed(() => this.r().status === "flag" || this.r().status === "review");
  protected readonly ix = computed(() => Math.min(this.i(), 10));
  protected readonly cls = computed(() => cx("reveal block px-4 py-3 sm:px-5", this.bad() && "bg-warn-soft/30"));
  protected readonly markCls = computed(() => cx("mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px]", ROW[this.r().status].mark));
  protected readonly labelCls = computed(() => cx("text-[13.5px] leading-snug", this.bad() ? "font-medium text-fg" : "text-fg-2"));
  protected readonly reasonCls = computed(() =>
    cx("mt-1 max-w-[88ch] text-[12.5px] leading-snug text-pretty sm:pl-[19px]", this.bad() ? "text-fg-2" : "text-fg-3"),
  );
  protected readonly chevCls = computed(() => cx("size-3.5 transition-transform", this.steps() && "rotate-90"));
}

/** An open bridge line's proof in a review row (calm review, 2 Dec 2026): why it differs, the document (`doc`: the
 *  Statement of Loss, the settlement letter) and the app side by side with the difference, how the app got its figure,
 *  the source and the page the app's figure comes from.
 * <ui-bridge-proof [r]="row" [claimId]="id" doc="Statement of Loss" /> */
@Component({
  selector: "ui-bridge-proof",
  imports: [RouterLink, SourceButton, LucideArrowRight],
  host: { class: "block space-y-3", "[attr.title]": "null" },
  template: `
    <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{{ r().reason }}</p>
    <dl class="grid max-w-xl grid-cols-1 gap-2 sm:grid-cols-3">
      @for (c of cells(); track c[0]; let i = $index) {
        <div class="rounded-lg bg-surface-2 px-3 py-2">
          <dt class="text-[11.5px] text-fg-3">{{ c[0] }}</dt>
          <dd [class]="ddCls(c[1], i)">{{ shown(c[1]) }}</dd>
        </div>
      }
    </dl>
    @if (r().steps) {
      <div class="max-w-md">
        <div class="text-[12px] font-medium text-fg-2">How the app got there</div>
        <ul class="mt-1 space-y-1 rounded-lg bg-surface-2 px-3 py-2 text-[12.5px]">
          @for (x of r().steps; track x.label) {
            <li class="flex justify-between gap-3">
              <span class="text-fg-2">{{ x.label }}</span>
              <span class="num text-fg">{{ money(x.app, true) }}</span>
            </li>
          }
          <li class="flex justify-between gap-3 border-t border-line pt-1 font-medium">
            <span>Net rebuilt (participation as printed, not allocated)</span>
            <span class="num">{{ money(r().app, true) }}</span>
          </li>
        </ul>
      </div>
    }
    @if (r().refs.length > 0 || r().link) {
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs">
        @if (r().refs.length > 0) {
          <ui-source-button [refs]="r().refs" [title]="r().label" [value]="r().sol" />
        }
        @if (r().link) {
          <a [routerLink]="['/claims', claimId(), r().link]" class="link inline-flex items-center gap-1">
            Where the app's figure comes from <svg lucideArrowRight class="size-3.5" aria-hidden="true"></svg>
          </a>
        }
      </div>
    }
  `,
})
export class BridgeProof {
  readonly r = input.required<BridgeRowT>();
  readonly claimId = input.required<string>();
  readonly doc = input.required<string>();
  protected readonly money = money;
  protected readonly shown = shownText;
  protected readonly cells = computed<[string, string | null][]>(() => [
    [this.doc(), this.r().sol],
    ["The app", this.r().app],
    ["Difference", this.r().difference],
  ]);
  protected ddCls(v: string | null, i: number) {
    return cx("mt-0.5 text-[15px] text-fg", isNumText(v) ? "num" : "text-pretty", i === 2 && "font-semibold");
  }
}

/** The comparison as a compact table: only mismatches are shown; passed lines fold into one line you can open.
 * <ui-bridge-table [rows]="rows" [claimId]="id" [canAct]="a" passedLabel="lines pass" /> */
@Component({
  selector: "ui-bridge-table",
  imports: [BridgeLine, LucideChevronRight],
  host: { class: "block", "[attr.title]": "null" },
  template: `
    <div
      class="hidden grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,0.9fr)_auto] gap-x-4 border-b border-line px-5 py-2 text-[11.5px] font-medium tracking-wide text-fg-3 uppercase sm:grid"
    >
      <span>Line</span>
      <span class="text-right">Document</span>
      <span class="text-right">App</span>
      <span class="text-right">Difference</span>
      <span class="w-[104px]"></span>
    </div>
    <ul class="divide-y divide-line">
      @for (r of split().bad; track r.key; let i = $index) {
        <li uiBridgeLine [r]="r" [claimId]="claimId()" [canAct]="canAct()" [quiet]="false" [i]="i"></li>
      }
      @if (all()) {
        @for (r of split().ok; track r.key; let i = $index) {
          <li uiBridgeLine [r]="r" [claimId]="claimId()" [canAct]="canAct()" [quiet]="true" [i]="i"></li>
        }
      }
    </ul>
    @if (split().ok.length > 0) {
      <button
        type="button"
        (click)="all.set(!all())"
        [attr.aria-expanded]="all()"
        class="flex w-full items-center gap-2 border-t border-line px-5 py-2.5 text-left text-[13px] text-fg-2 hover:bg-surface-2"
      >
        <svg lucideChevronRight [class]="chevCls()"></svg>
        {{ split().ok.length }} {{ passedLabel() }}
        <span class="text-fg-3">{{ all() ? "Hide" : "View" }}</span>
      </button>
    }
  `,
})
export class BridgeTable {
  readonly rows = input.required<BridgeRowT[]>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  readonly passedLabel = input("lines pass");
  protected readonly all = signal(false);
  protected readonly split = computed(() => {
    const rows = this.rows();
    const bad = rows.filter((r) => r.status === "flag" || r.status === "review" || r.status === "unable");
    return { bad, ok: rows.filter((r) => !bad.includes(r)) };
  });
  protected readonly chevCls = computed(() => cx("size-4 transition-transform", this.all() && "rotate-90"));
}

