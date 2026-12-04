import { booleanAttribute, Component, computed, inject, input, output, signal, afterRenderEffect } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { injectQuery } from "@tanstack/angular-query";
import {
  LucideArrowRight,
  LucideChevronRight,
  LucideCircleCheck,
  LucideCircleMinus,
  LucideCircleX,
  LucideCopy,
  LucideExternalLink,
  LucideFileText,
  LucideGitCompareArrows,
  LucideHourglass,
  LucideLandmark,
  LucideListChecks,
  LucideTag,
} from "@lucide/angular";
import { injectSearch } from "../../core/router";
import { api } from "../../lib/api";
import { itemName, lineNo, lineTitle } from "../../lib/components/estimate/names";
import { date, money, plural, roomName, titleCase } from "../../lib/format";
import type {
  BriefLineT,
  CheckedPairT,
  DeltaChangeT,
  DeltaT,
  EstFlagT,
  EstimateVersionT,
  EstimateViewT,
  FindingT,
  PricedLineT,
  PriceRecordT,
  PublicPricesT,
  ScopeRowT,
  ScopeWaitsT,
  WhyChipT,
} from "../../lib/types";
import type { EstLineT, RuleHitT, RuleResultT } from "../../lib/types/estimate";
import { SourceButton } from "../../components/Evidence";
import { FindingActions, isOpenFinding, quoted } from "../../components/review";
import { byPerson, FindingHow, FindingProof, genericRow, ReviewList } from "../../components/reviewlist/ReviewList";
import { findingRow, firstSentence, quickOn, readingsGroup, stageProgress, type ReviewGroupVM, type ReviewRowVM } from "../../components/reviewlist/model";
import { injectCanStage, isDone, StageBar } from "../../components/StageControls";
import { NeedRow, scrollToDetails, StageScreen } from "../../components/StageScreen";
import { Amt, CategoryBreakdown, FLAG, FlagChip, Signed } from "../../components/finance";
import { btnClass, cx, type Tone } from "../../ui/cx";
import { UI } from "../../ui/index";
import { injectEstimateReview, injectSaveEstimateChanges } from "../../queries/estimate";
import { injectRooms } from "../../queries/rooms";
import { AllLines } from "../../components/estimate/AllLines";
import { AddFindingModal, EditLineModal, LineActions, SaveBar } from "../../components/estimate/ActionPanel";
import { Breakdown, isUnsure, ProofLine, UnsureLines } from "../../components/estimate/Breakdown";
import { ChangesOnly } from "../../components/estimate/ChangesOnly";
import { injectEstDraft, type EstDraftApi } from "../../components/estimate/draft";
import { EstimateHeader } from "../../components/estimate/EstimateHeader";
import { RoomsTab } from "../../components/estimate/RoomsTab";
import { RuleLedger } from "../../components/estimate/RuleResults";
import { injectClaim } from "./claim-context";

/* frontend/src/pages/claim/Estimate.tsx.
 *
 * React's panels of the review list (`panel: () => <Node/>`) are components drawn through `{ component, inputs }`
 * (RenderNode); a callback a panel needs (onEdit, open a tab) is a function input. React's `VersionBar` is not used by
 * the page (the review header replaced it) and is not ported. React `useSearchParams` is the URL's query string
 * (`injectSearch`) and `router.navigate` with `queryParamsHandling: "merge"`. */

type Tab = "lines" | "rooms" | "rules" | "discrepancies" | "duplicates" | "scope" | "prices" | "changes" | "totals";
const TABS: Tab[] = ["lines", "rooms", "rules", "discrepancies", "duplicates", "scope", "prices", "changes", "totals"];
const COLORS: Record<string, string> = Object.fromEntries(Object.entries(FLAG).map(([k, v]) => [k, v.color]));
const qty = (v: string | null) => (v === null ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }));
const BTN = btnClass("secondary", "sm");
/** A flag's anchor and list key, by its line's id: a line is the `line` of at most one flag of each category. Keyed by
 * code until 30 Nov, so two price flags on one item priced in two rooms, or a line without a code whose row number
 * matched another line's code, shared an id, and a chip could open the other line's card. */
const flagId = (f: EstFlagT) => `flag-${f.category}-${f.line.output_id}`;
/** How a title names an estimate line: "Line 12 · Remove drywall" (components/estimate/names.ts). A line read without a
 * code was titled "null on the estimate", and a recap row "Row 223" (30 Nov). */
const lineName = lineTitle;

/** One cached closure per object, so a chip's `onClick` input does not change on every pass. */
function memo<K extends object>(make: (k: K) => () => void): (k: K) => () => void {
  const cache = new WeakMap<K, () => void>();
  return (k) => {
    let f = cache.get(k);
    if (!f) cache.set(k, (f = make(k)));
    return f;
  };
}

@Component({
  selector: "ui-reconciliation",
  imports: [UI, Amt, SourceButton, LucideCircleCheck, LucideCircleX, LucideCircleMinus],
  host: { class: "block", "[attr.title]": "null" },
  template: `
    <div class="px-5 pt-4 pb-1">
      <h3 class="text-[13.5px] font-semibold text-fg">Printed totals against the lines</h3>
      <p class="mt-0.5 text-xs text-fg-3">Within {{ money(v().tolerances.total, true) }}. How this was found: rule set {{ v().rule_version }}.</p>
    </div>
    <ul class="divide-y divide-line">
      @for (c of v().reconciliation; track c.code; let i = $index) {
        <li class="reveal flex items-start gap-3 px-5 py-2.5" [style.--i]="i">
          @if (c.ok === true) {
            <svg lucideCircleCheck role="img" aria-label="Reconciles" class="mt-0.5 size-4 shrink-0 text-ok"></svg>
          } @else if (c.ok === false) {
            <svg lucideCircleX role="img" aria-label="Does not reconcile" class="mt-0.5 size-4 shrink-0 text-danger"></svg>
          } @else {
            <svg lucideCircleMinus role="img" aria-label="Not printed" class="mt-0.5 size-4 shrink-0 text-fg-3"></svg>
          }
          <div class="min-w-0 flex-1">
            <div class="text-[13.5px] font-medium text-fg">{{ c.label }}</div>
            <div class="mt-0.5 text-xs text-fg-3">{{ c.basis }}</div>
          </div>
          @if (c.printed !== null) {
            <div class="shrink-0 text-right text-xs">
              <span uiAmt [v]="c.printed" strong class="text-[13px]"></span>
              @if (c.ok === false) {
                <div class="text-danger">computed {{ money(c.computed, true) }}</div>
              }
            </div>
          }
          @if (c.refs.length > 0) {
            <ui-source-button [refs]="c.refs" [title]="c.label" [value]="money(c.printed, true)" />
          }
        </li>
      }
    </ul>
  `,
})
export class Reconciliation {
  readonly v = input.required<EstimateViewT>();
  protected readonly money = money;
}

/** The chips of a line in the old line table. Host: display: contents. */
@Component({
  selector: "ui-line-flags",
  imports: [FlagChip],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!flags().length) {
      <span class="text-slate-300">—</span>
    } @else {
      <div class="flex flex-wrap justify-end gap-1 max-md:gap-2">
        @for (f of flags(); track f.category + "-" + f.line.output_id) {
          <ui-flag-chip [category]="f.category" [onClick]="click(f)" [title]="f.title" [status]="f.finding?.status ?? 'open'" hit />
        }
      </div>
    }
  `,
})
export class LineFlags {
  readonly flags = input.required<EstFlagT[]>();
  readonly show = output<EstFlagT>();
  protected readonly click = memo<EstFlagT>((f) => () => this.show.emit(f));
}

function changeText(c: DeltaChangeT | undefined): { text: string; tone: string } | null {
  if (!c) return null;
  if (c.kind === "added") return { text: "New line", tone: "text-accent" };
  if (c.kind === "quantity") return { text: `${qty(c.before?.qty ?? null)} → ${qty(c.after?.qty ?? null)} ${c.after?.unit ?? ""}`, tone: "text-warn" };
  if (c.kind === "rate") return { text: `${money(c.before?.unit_price, true)} → ${money(c.after?.unit_price, true)}`, tone: "text-warn" };
  return { text: `Changed: ${c.fields.join(", ")}`, tone: "text-fg-2" };
}

/** The old line table, shown while the review view is not there. Host: block, scrolls sideways. */
@Component({
  selector: "ui-lines-table",
  imports: [Amt, SourceButton, LineFlags],
  host: { class: "block overflow-x-auto", "[attr.title]": "null" },
  template: `
    <table class="tbl tbl-hover w-full">
      <thead>
        <tr>
          <th class="w-14">Line</th>
          <th>Description</th>
          <th class="text-right">Qty</th>
          <th>Unit</th>
          <th class="text-right">Unit price</th>
          <th class="text-right">Total</th>
          <th class="text-right">Dep.</th>
          <th class="text-right">ACV</th>
          @if (delta()) {
            <th>vs {{ delta()!.from }}</th>
          }
          <th class="text-right">Flag</th>
          <th class="w-12"></th>
        </tr>
      </thead>
      <tbody>
        @for (l of version().lines; track l.output_id; let i = $index) {
          @let fl = flagsByLine().get(l.output_id) ?? [];
          @let ch = change(l);
          <tr [class]="rowCls(fl)" [style.--i]="min(i, 14)">
            <td>
              <span class="mono-id rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{{ l.code ?? l.row }}</span>
            </td>
            <td class="min-w-[240px]">
              <span class="text-ink">{{ l.description ?? "—" }}</span>
              @if (l.arith_ok === false) {
                <span class="ml-2 text-[11px] text-red-600">qty × price ≠ total</span>
              }
            </td>
            <td class="num text-right">{{ qty(l.qty) }}</td>
            <td class="whitespace-nowrap text-slate-500">{{ l.unit ?? "—" }}</td>
            <td class="text-right"><span uiAmt [v]="l.unit_price"></span></td>
            <td class="text-right"><span uiAmt [v]="l.total" strong></span></td>
            <td class="num text-right text-slate-500">{{ l.dep_pct !== null ? qty(l.dep_pct) + "%" : "—" }}</td>
            <td class="text-right"><span uiAmt [v]="l.acv" class="text-slate-700"></span></td>
            @if (delta()) {
              <td>
                @if (ch) {
                  <span [class]="'num text-[12px] font-medium whitespace-nowrap ' + ch.tone">{{ ch.text }}</span>
                } @else {
                  <span class="text-slate-300">—</span>
                }
              </td>
            }
            <td class="text-right"><ui-line-flags [flags]="fl" (show)="show.emit($event)" /></td>
            <td class="text-right">
              <ui-source-button [refs]="l.refs" [documentId]="l.document_id" [title]="(l.code ?? 'Row ' + l.row) + ': ' + (l.description ?? '')" [value]="money(l.total, true)" />
            </td>
          </tr>
        }
        @for (c of removed(); track c.code) {
          <tr class="bg-slate-50/70 text-slate-400">
            <td><span class="mono-id text-[11px] line-through">{{ c.code }}</span></td>
            <td class="line-through">{{ c.description }}</td>
            <td colspan="6" class="text-right text-xs">Removed since {{ delta()?.from }}</td>
            <td><span class="chip bg-slate-100 text-slate-500">Removed</span></td>
            <td colspan="2"></td>
          </tr>
        }
      </tbody>
      <tfoot>
        <tr class="border-t border-slate-200 bg-slate-50/60 text-[13px]">
          <td colspan="5" class="text-right text-slate-500">Line items</td>
          <td class="text-right"><span uiAmt [v]="version().line_total" strong></span></td>
          <td [attr.colspan]="delta() ? 5 : 4"></td>
        </tr>
        @if (version().header["overhead_profit"]?.value; as op) {
          <tr class="bg-slate-50/60 text-[13px]">
            <td colspan="5" class="text-right text-slate-500">Overhead &amp; profit</td>
            <td class="text-right"><span uiAmt [v]="op"></span></td>
            <td [attr.colspan]="delta() ? 5 : 4" class="text-xs text-slate-400">
              <ui-source-button [refs]="version().header['overhead_profit'].refs" title="Overhead & profit" [value]="money(op, true)" />
            </td>
          </tr>
        }
        <tr class="bg-slate-50/60 text-[13px]">
          <td colspan="5" class="text-right font-medium text-slate-700">Replacement cost value (printed)</td>
          <td class="text-right"><span uiAmt [v]="version().header['rcv']?.value" strong class="text-[14px]"></span></td>
          <td [attr.colspan]="delta() ? 5 : 4" class="text-xs text-slate-500">Taxes are inside the line pricing</td>
        </tr>
      </tfoot>
    </table>
  `,
})
export class LinesTable {
  readonly version = input.required<EstimateVersionT>();
  /** the current version's flags by line output id (Estimate: flagsByLine) */
  readonly flagsByLine = input.required<Map<string, EstFlagT[]>>();
  readonly delta = input<DeltaT | null>();
  readonly show = output<EstFlagT>();
  protected readonly money = money;
  protected readonly qty = qty;
  protected readonly min = Math.min;
  private readonly changes = computed(() => new Map((this.delta()?.changes ?? []).filter((c) => c.kind !== "removed").map((c) => [c.code ?? "", c])));
  protected readonly removed = computed(() => (this.delta()?.changes ?? []).filter((c) => c.kind === "removed"));
  protected change(l: PricedLineT) {
    return changeText(this.changes().get(l.code ?? ""));
  }
  protected rowCls(fl: EstFlagT[]) {
    return cx("reveal", fl.some((f) => isOpenFinding(f.finding?.status ?? "open")) && "bg-amber-50/40");
  }
}

/** One line of a pair (bills-v1, 1 Dec 2026): what it bills for first ("Paints the walls"), then its own words, its
 *  room as a chip (it was a tooltip), its amounts and its source. */
@Component({
  selector: "ui-line-mini",
  imports: [Amt, SourceButton],
  host: { class: "block min-w-0 flex-1 rounded-xl bg-surface-2 p-4 shadow-[0_0_0_1px_var(--bd)]", "[attr.title]": "null" },
  template: `
    <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span class="eyebrow">{{ label() }}</span>
      <span class="mono-id rounded-md bg-surface px-1.5 py-0.5 text-[11px] font-medium text-fg-2 ring-1 ring-line ring-inset">{{ lineNo(l()) }}</span>
      @if (roomName(l().room); as rn) {
        <span class="chip">{{ rn }}</span>
      }
    </div>
    <div class="mt-1.5 text-[14px] leading-snug font-medium text-pretty text-fg">{{ l().bills?.what ?? itemName(l()) }}</div>
    @if (l().bills?.what) {
      <div class="mt-0.5 truncate text-[12.5px] text-fg-3" [attr.title]="l().description ?? null">“{{ itemName(l()) }}”</div>
    }
    <div class="mt-2 flex items-baseline justify-between gap-3 text-[13px] text-fg-2">
      <span class="num">{{ qty(l().qty) }} {{ l().unit }} × {{ money(l().unit_price, true) }}</span>
      <span uiAmt [v]="l().total" strong></span>
    </div>
    <div class="mt-2">
      <ui-source-button [refs]="l().refs" [documentId]="l().document_id" [title]="lineTitle(l())" [value]="money(l().total, true)" />
    </div>
  `,
})
export class LineMini {
  readonly l = input.required<PricedLineT>();
  readonly label = input.required<string>();
  protected readonly lineNo = lineNo;
  protected readonly itemName = itemName;
  protected readonly lineTitle = lineTitle;
  protected readonly roomName = roomName;
  protected readonly qty = qty;
  protected readonly money = money;
}

/** Why the two lines read as one charge billed twice, between them: a tick where they agree, a cross where they
 *  differ, a dash where the estimate does not show it (no room or section). Beside the lines (md and up) the column
 *  must not wrap: a wrapping flex column sizes its line to the widest chip's text, not to the column, so a long room
 *  name ("WALLS, CEILING, CABINETS & TRIM") widened every chip past the column and under the next line (1 Dec). Held
 *  to the column, each detail truncates and the chip's title gives it in full. */
@Component({
  selector: "ul[uiWhyChips]",
  imports: [LucideCircleCheck, LucideCircleX, LucideCircleMinus],
  host: {
    "aria-label": "Why they may be one charge",
    class: "flex shrink-0 flex-wrap justify-center gap-1.5 self-center md:w-[168px] md:flex-col md:flex-nowrap md:items-stretch md:gap-1 lg:w-[184px]",
  },
  template: `
    @for (w of why(); track w.label) {
      <li [attr.title]="w.detail" [class]="liCls(w)">
        @if (w.ok === true) {
          <svg lucideCircleCheck class="mt-px size-3.5 shrink-0 text-warn" aria-hidden="true"></svg>
        } @else if (w.ok === false) {
          <svg lucideCircleX class="mt-px size-3.5 shrink-0" aria-hidden="true"></svg>
        } @else {
          <svg lucideCircleMinus class="mt-px size-3.5 shrink-0" aria-hidden="true"></svg>
        }
        <span class="min-w-0">
          <span class="font-medium">{{ w.label }}</span>
          <span class="sr-only">{{ w.ok === true ? ": yes" : w.ok === false ? ": no" : ": not shown" }}</span>
          <span class="block truncate text-[11px] text-fg-3 max-md:hidden">{{ w.detail }}</span>
        </span>
      </li>
    }
  `,
})
export class WhyChips {
  readonly why = input.required<WhyChipT[]>();
  protected liCls(w: WhyChipT) {
    return cx(
      "flex min-w-0 items-start gap-1.5 rounded-lg px-2 py-1 text-[11.5px] ring-1",
      w.ok === true ? "bg-warn-soft/60 text-fg ring-[color-mix(in_oklab,var(--am)_30%,transparent)]" : "bg-surface text-fg-3 ring-line",
    );
  }
}

/** The two lines of a possible repeat side by side, the reasons between them. Host: display: contents. */
@Component({
  selector: "ui-pair",
  imports: [LineMini, WhyChips, LucideCopy],
  host: { class: "flex flex-col items-stretch gap-3 md:flex-row md:items-center", "[attr.title]": "null" },
  template: `
    @if (f().other) {
      <ui-line-mini [l]="f().other!" label="Earlier line" />
    }
    @if (f().why?.length) {
      <ul uiWhyChips [why]="f().why!"></ul>
    } @else {
      <svg lucideCopy aria-hidden="true" class="size-4 shrink-0 self-center text-fg-3"></svg>
    }
    <ui-line-mini [l]="f().line" label="May repeat it" />
  `,
})
export class Pair {
  readonly f = input.required<EstFlagT>();
}

/** The five AC-037 fields as a list (submitted, reference, compared with). */
@Component({
  selector: "dl[uiFlagFacts]",
  host: { "[class]": "cls()" },
  template: `
    <div>
      <dt class="eyebrow">Submitted</dt>
      <dd class="num mt-0.5 text-fg">{{ f().submitted }}</dd>
    </div>
    <div>
      <dt class="eyebrow">Reference</dt>
      <dd class="num mt-0.5 text-fg">{{ f().reference ?? "—" }}</dd>
    </div>
    <div>
      <dt class="eyebrow">Compared with</dt>
      <dd class="mt-0.5 text-pretty text-fg-2">{{ f().source }}</dd>
    </div>
  `,
})
export class FlagFacts {
  readonly f = input.required<EstFlagT>();
  readonly boxClass = input("");
  protected readonly cls = computed(() => cx("grid gap-x-6 gap-y-2.5 text-[13px] sm:grid-cols-[minmax(0,0.8fr)_minmax(0,1fr)_minmax(0,1.3fr)]", this.boxClass()));
}

/** The lines a decision on a scope flag covers, as chips. */
@Component({
  selector: "ui-repeats",
  host: { "[attr.title]": "null", class: "contents" },
  template: `
    <span>Also on {{ plural(f().repeats!.length, "other line") }}, one decision for all:</span>
    @for (x of f().repeats!; track x.output_id) {
      <span class="mono-id rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2" [attr.title]="x.room ?? null">{{ lineNo(x) }}</span>
    }
  `,
})
export class Repeats {
  readonly f = input.required<EstFlagT>();
  protected readonly plural = plural;
  protected readonly lineNo = lineNo;
}

@Component({
  selector: "li[uiFlagCard]",
  imports: [UI, FindingActions, FlagChip, SourceButton, Repeats, FlagFacts],
  host: { "[class]": "cls()", "[attr.id]": "anchor() ? flagId(f()) : null", "[style.--i]": "min(i(), 8)" },
  template: `
    <div class="flex flex-wrap items-start gap-x-4 gap-y-3">
      <span aria-hidden="true" [class]="dotCls()"></span>
      <div class="min-w-[240px] flex-1">
        <div class="flex flex-wrap items-center gap-2">
          <ui-flag-chip [category]="f().category" />
          <span class="mono-id rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">{{ lineNo(f().line) }}</span>
          <span [class]="nameCls()">{{ itemName(f().line) }}</span>
          @if (f().line.room) {
            <span class="text-[12px] text-fg-3">{{ f().line.room }}</span>
          }
        </div>
        <p class="mt-1 text-[13px] text-pretty text-fg-2">{{ f().title }}</p>
        @if (f().repeats?.length) {
          <div class="mt-1.5 flex flex-wrap items-center gap-1 text-xs text-fg-3"><ui-repeats [f]="f()" /></div>
        }
        <dl uiFlagFacts [f]="f()" boxClass="mt-3"></dl>
        <div class="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-fg-3">
          <span class="chip">{{ f().rule }}</span>
          <ui-source-button [refs]="f().line.refs" [documentId]="f().line.document_id" [title]="lineName(f().line) + ' on the estimate'" [value]="f().submitted" label="Estimate line" />
          @if (otherRefs().length > 0) {
            <ui-source-button [refs]="otherRefs()" [title]="f().source" [value]="f().reference" label="Comparison source" />
          }
        </div>
        @if (f().finding?.disposition; as d) {
          <p class="mt-2 text-xs text-fg-3">{{ titleCase(f().finding!.status) }} by {{ d.by }}{{ quoted(d.reason) }}{{ d.amount ? " · " + money(d.amount, true) : "" }}</p>
        }
        @if (f().finding && canAct()) {
          <ui-finding-actions [f]="f().finding!" [claimId]="claimId()" />
        }
      </div>
      <div class="ml-auto shrink-0 text-right">
        <div [class]="impactCls()">{{ money(f().acv_impact, true) }}</div>
        <div class="mt-1 text-[11px] text-fg-3">ACV impact · {{ money(f().rcv_impact, true) }} RCV</div>
        <div class="mt-2">
          <span uiPill [status]="f().finding?.status ?? 'open'">{{ pillText() }}</span>
        </div>
      </div>
    </div>
  `,
})
export class FlagCard {
  readonly f = input.required<EstFlagT>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required({ transform: booleanAttribute });
  readonly lit = input.required({ transform: booleanAttribute });
  readonly i = input.required<number>();
  readonly anchor = input(true, { transform: booleanAttribute });
  protected readonly flagId = flagId;
  protected readonly lineNo = lineNo;
  protected readonly itemName = itemName;
  protected readonly lineName = lineName;
  protected readonly titleCase = titleCase;
  protected readonly quoted = quoted;
  protected readonly money = money;
  protected readonly min = Math.min;
  private readonly open = computed(() => isOpenFinding(this.f().finding?.status ?? "open"));
  protected readonly otherRefs = computed(() => {
    const lineRefs = new Set(this.f().line.refs.map((r) => JSON.stringify(r)));
    return this.f().refs.filter((r) => !lineRefs.has(JSON.stringify(r)));
  });
  protected readonly cls = computed(() => cx("reveal scroll-mt-12 px-5 py-4 transition-colors duration-700 sm:px-6", this.lit() && "bg-accent-soft/70"));
  protected readonly dotCls = computed(() => cx("mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px]", this.open() ? "bg-warn" : "bg-line-2"));
  protected readonly nameCls = computed(() => cx("font-medium", this.open() ? "text-fg" : "text-fg-2"));
  protected readonly impactCls = computed(() => cx("num text-xl leading-none font-semibold", this.open() ? "text-fg" : "text-fg-3"));
  protected readonly pillText = computed(() => {
    const fd = this.f().finding;
    return fd?.status === "confirmed" ? "Confirmed adjustment" : this.open() ? "Potential" : titleCase(fd?.status);
  });
}

/* ---------------------------------------------------------------- the calm review list (1 Dec 2026)
 * Every open item of the stage on one line (components/reviewlist): the flags by kind, with what a whole group shares
 * said once in its header; the printed totals that do not match; the rule checks; the other checks; the readings to
 * check. The rows add up to the server's count for the stage, which the tracker and the sign-off bar read too. */

const FLAG_GROUP: Record<string, string> = {
  out_of_scope: "Not in the adjuster's damage inventory",
  price: "Unit price above the price reference",
  quantity: "Quantity above the measured scope",
  duplicate: "Lines that may repeat each other",
};
const RULE_CODE = /^EST\.(L\d+|X|manual)/;
/** A rule's detail reads "Line 12 (the line's description): the facts. A caveat." The row's reason is the description,
 *  which tells the lines apart (the name already says what the rule found); the opened row shows the whole detail. */
function ruleReason(detail?: string | null): string | undefined {
  const t = detail?.trim() ?? "";
  const m = t.match(/^Line (?:row )?\S+ \(/);
  if (m) {
    let depth = 1;
    for (let i = m[0].length; i < t.length; i++) {
      if (t[i] === "(") depth++;
      else if (t[i] === ")" && --depth === 0) {
        const desc = t.slice(m[0].length, i).trim().replace(/[.\s]+$/, "");
        if (desc && desc !== "None") return desc;
        const facts = firstSentence(t.slice(i + 1).replace(/^:\s*/, ""));
        return facts && facts[0].toUpperCase() + facts.slice(1);
      }
    }
  }
  return firstSentence(t);
}
/** "Line 12" for a numbered line, the code itself otherwise ("B3"). */
const lineRef = (l: PricedLineT) => {
  const n = lineNo(l);
  return /^\d+$/.test(n) ? `Line ${n}` : n;
};

/** What every flag of a group shares (AC-037), said once in the header; each opened row still shows its own. */
function sharedOf(flags: EstFlagT[]): string | undefined {
  const same = (k: (f: EstFlagT) => string | null) => {
    const s = new Set(flags.map(k));
    return s.size === 1 ? [...s][0] : null;
  };
  const source = same((f) => (f.category === "duplicate" ? null : f.source));
  const rule = same((f) => f.rule);
  return [source && `Compared with ${source}`, rule && `Rule: ${rule}`].filter(Boolean).join(" · ") || undefined;
}

/** The row's one muted line: where the line is and, for a quantity or a price, the two numbers. */
function flagReason(f: EstFlagT): string {
  const at = [lineRef(f.line), roomName(f.line.room)].filter(Boolean).join(" · ");
  if (f.category === "quantity") return `${at} · ${f.submitted} billed, ${f.reference ?? "nothing measured"}`;
  if (f.category === "price") return `${at} · ${f.submitted}, reference ${f.reference ?? "none"}`;
  if (f.category === "duplicate") {
    // as the server words its rule: a "room" with no room name (a measurement read as the heading) is the same section
    const room = roomName(f.line.room) ?? (f.other ? roomName(f.other.room) : null);
    const where = f.within === "room" ? (room ? `both in ${room}` : "same section") : f.within ? `same ${f.within}` : null;
    return [f.other ? `${lineRef(f.other)} and ${lineRef(f.line)}` : lineRef(f.line), where].filter(Boolean).join(" · ");
  }
  return f.repeats?.length ? `${at} · and ${plural(f.repeats.length, "more line")}` : at;
}

/** The opened flag: the five AC-037 fields (submitted, reference, compared with, the rule, the impact), the two lines
 *  side by side for a possible repeat, and the sources. { component: EstFlagProof, inputs: { f } } */
@Component({
  selector: "ui-est-flag-proof",
  imports: [SourceButton, Pair, Repeats, FlagFacts],
  host: { class: "block space-y-3", "[attr.title]": "null" },
  template: `
    @if (f().category === "duplicate") {
      <ui-pair [f]="f()" />
    } @else {
      <dl uiFlagFacts [f]="f()" boxClass="max-w-[880px]"></dl>
    }
    @if (f().repeats?.length) {
      <p class="flex flex-wrap items-center gap-1 text-xs text-fg-3"><ui-repeats [f]="f()" /></p>
    }
    <p class="max-w-[90ch] text-[12.5px] text-pretty text-fg-3">
      {{ f().rule }}. Impact <span class="num font-medium text-fg-2">{{ money(f().acv_impact, true) }}</span> ACV,{{ " " }}
      <span class="num">{{ money(f().rcv_impact, true) }}</span> RCV.
    </p>
    @if (f().category !== "duplicate") {
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <ui-source-button [refs]="f().line.refs" [documentId]="f().line.document_id" [title]="lineName(f().line) + ' on the estimate'" [value]="f().submitted" label="Estimate line" />
        @if (otherRefs().length > 0) {
          <ui-source-button [refs]="otherRefs()" [title]="f().source" [value]="f().reference" label="Comparison source" />
        }
      </div>
    }
  `,
})
export class EstFlagProof {
  readonly f = input.required<EstFlagT>();
  protected readonly money = money;
  protected readonly lineName = lineName;
  protected readonly otherRefs = computed(() => {
    const lineRefs = new Set(this.f().line.refs.map((r) => JSON.stringify(r)));
    return this.f().refs.filter((r) => !lineRefs.has(JSON.stringify(r)));
  });
}

function estFlagRow(f: EstFlagT): ReviewRowVM {
  const fd = f.finding;
  const base = fd ? findingRow(fd) : undefined;
  const waiting = fd?.status === "under_review" || fd?.status === "evidence_requested";
  return {
    key: fd?.id ?? flagId(f),
    tone: "warn",
    name: f.category === "duplicate" ? (f.shared ?? itemName(f.line)) : itemName(f.line),
    full: f.title,
    reason: waiting ? base?.reason : flagReason(f),
    amount: f.acv_impact,
    open: isOpenFinding(fd?.status ?? "open"),
    finding: base?.finding,
    deduct: base?.deduct,
    decision: base?.decision,
    panel: { component: EstFlagProof, inputs: { f } },
    how: fd ? { component: FindingHow, inputs: { f: fd } } : undefined,
  };
}

/** The proof of a printed total that does not match: how it is worked out and where it is printed.
 * { component: ReconPanel, inputs: { x } } */
@Component({
  selector: "ui-recon-panel",
  imports: [SourceButton],
  host: { class: "block space-y-2", "[attr.title]": "null" },
  template: `
    <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{{ x().basis }}</p>
    @if (x().refs.length > 0) {
      <ui-source-button [refs]="x().refs" [title]="x().label" [value]="money(x().printed, true)" />
    }
  `,
})
export class ReconPanel {
  readonly x = input.required<EstimateViewT["reconciliation"][number]>();
  protected readonly money = money;
}

/** The printed totals that do not match the lines, by their finding (one per check), with the two numbers. */
function totalRows(v: EstimateViewT): ReviewRowVM[] {
  const used = new Set<string>();
  const rows = v.findings
    .filter((f) => f.code.startsWith("EST.reconcile.") && (isOpenFinding(f.status) || byPerson(f)))
    .map((f) => {
      const x = v.reconciliation.find((r) => `EST.reconcile.${r.code}` === f.code);
      if (x) used.add(x.code);
      const both = x && !(x.printed === null && x.computed === null);
      return genericRow(f, {
        tone: "danger",
        name: x ? (x.code === "lines" ? "Quantity × unit price does not give the total on some lines" : `${x.label} does not match the lines`) : f.title,
        reason: both ? `Printed ${money(x.printed, true)}, computed from the lines ${money(x.computed, true)}` : undefined,
        panel: x ? { component: ReconPanel, inputs: { x } } : undefined,
      });
    });
  // a check that fails without a finding (an older reading): shown, with nothing to decide
  for (const x of v.reconciliation.filter((r) => r.ok === false && !used.has(r.code)))
    rows.push({
      key: `recon-${x.code}`,
      tone: "danger",
      name: x.code === "lines" ? "Quantity × unit price does not give the total on some lines" : `${x.label} does not match the lines`,
      reason: x.printed === null && x.computed === null ? x.basis : `Printed ${money(x.printed, true)}, computed from the lines ${money(x.computed, true)}`,
      open: true,
      panel: { component: ReconPanel, inputs: { x } },
    });
  return rows;
}

@Component({
  selector: "ui-discrepancies",
  imports: [UI, FlagCard, LucideListChecks],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!flags().length) {
      <ui-empty title="No discrepancies">
        <svg slot="icon" lucideListChecks class="size-6"></svg>
        Quantities, prices and scope on the current version are within the RS-DEMO-1 checks.
      </ui-empty>
    } @else {
      <ul class="divide-y divide-line">
        @for (f of flags(); track flagId(f); let i = $index) {
          <li uiFlagCard [f]="f" [claimId]="claimId()" [canAct]="canAct()" [lit]="lit() === flagId(f)" [i]="i"></li>
        }
      </ul>
    }
  `,
})
export class Discrepancies {
  readonly flags = input.required<EstFlagT[]>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required({ transform: booleanAttribute });
  readonly lit = input<string | null>(null);
  protected readonly flagId = flagId;
}

/** A line in the look-alike list: what it bills for, its words, room, amount and source. */
@Component({
  selector: "ui-brief-line",
  imports: [Amt, SourceButton],
  host: { class: "block min-w-0", "[attr.title]": "null" },
  template: `
    <div class="text-[13px] leading-snug font-medium text-pretty text-fg">{{ l().what ?? itemName(l()) }}</div>
    <div class="mt-0.5 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-fg-3">
      <span class="mono-id">{{ lineNo(l()) }}</span>
      @if (l().what) {
        <span class="min-w-0 truncate">“{{ itemName(l()) }}”</span>
      }
      @if (roomName(l().room); as rn) {
        <span class="chip">{{ rn }}</span>
      }
      <span uiAmt [v]="l().total"></span>
      <ui-source-button [refs]="l().refs" [documentId]="l().document_id" [title]="lineTitle(l())" [value]="money(l().total, true)" />
    </div>
  `,
})
export class BriefLine {
  readonly l = input.required<BriefLineT>();
  protected readonly lineNo = lineNo;
  protected readonly itemName = itemName;
  protected readonly lineTitle = lineTitle;
  protected readonly roomName = roomName;
  protected readonly money = money;
}

/** bills-v1: the pairs the old word check called repeats that bill for different things. Checked, not flagged, and
 *  folded: nothing to decide, but a reviewer can see why each one is not a repeat. */
@Component({
  selector: "ui-look-alikes",
  imports: [UI, BriefLine],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (count()) {
      <div class="border-t border-line px-5 py-2">
        <section uiDisclosure plain title="Look alike, different work" [summary]="plural(count(), 'pair') + ', not flagged'">
          <p class="text-[12.5px] text-pretty text-fg-3">
            Their words are close, so the earlier word check called them repeats. Each pair bills for different work or a different item, so neither line is flagged.
          </p>
          <ul class="mt-2.5 divide-y divide-line rounded-xl ring-1 ring-line">
            @for (p of pairs(); track p.other.output_id + "-" + p.line.output_id) {
              <li class="grid gap-x-4 gap-y-2 px-3.5 py-3 md:grid-cols-2">
                <ui-brief-line [l]="p.other" />
                <ui-brief-line [l]="p.line" />
                <p class="text-[12.5px] text-pretty text-fg-2 md:col-span-2">
                  <span class="font-medium text-fg">Not a repeat: </span>
                  {{ p.reason }}
                </p>
              </li>
            }
          </ul>
          @if (count() > pairs().length) {
            <p class="mt-2 text-[12px] text-fg-3">The first {{ pairs().length }} of {{ count() }} are listed.</p>
          }
        </section>
      </div>
    }
  `,
})
export class LookAlikes {
  readonly pairs = input.required<CheckedPairT[]>();
  readonly count = input.required<number>();
  protected readonly plural = plural;
}

/** `lit`: the pair a flag chip in the line list opened, outlined for a moment: 4 px out, so the outline clears the two
 * line boxes and the buttons under them. `anchor`: off where the same pairs are listed twice on the page ("Needs you"),
 * so each id stays unique. Each pair leads with what both lines bill for (its title), then the two lines with the
 * reasons between them (bills-v1). */
@Component({
  selector: "ui-duplicates",
  imports: [UI, Pair, LookAlikes, FindingActions, LucideCopy],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!flags().length) {
      <ui-empty title="No duplicate lines">
        <svg slot="icon" lucideCopy class="size-6"></svg>
        No two lines of this version bill for the same work on the same item.
      </ui-empty>
    } @else {
      <ul class="space-y-6 p-5">
        @for (f of flags(); track flagId(f); let i = $index) {
          <li [attr.id]="anchor() ? flagId(f) : null" [class]="liCls(f)" [style.--i]="i">
            <div class="mb-2.5 flex flex-wrap items-start justify-between gap-x-3 gap-y-1 px-1">
              <h4 class="min-w-0 flex-1 basis-[260px] text-[14px] leading-snug font-medium text-pretty text-fg">{{ f.title }}</h4>
              @if (f.finding) {
                <span uiPill [status]="f.finding.status"></span>
              }
            </div>
            <ui-pair [f]="f" />
            <div class="mt-2.5 px-1 text-xs text-fg-3">{{ f.rule }}. Potential impact <b class="text-fg">{{ money(f.acv_impact, true) }}</b> ACV.</div>
            @if (f.finding && canAct()) {
              <ui-finding-actions [f]="f.finding" [claimId]="claimId()" />
            }
          </li>
        }
      </ul>
    }
    @if (checked() && checkedCount() > 0) {
      <ui-look-alikes [pairs]="checked()!" [count]="checkedCount()" />
    }
  `,
})
export class Duplicates {
  readonly flags = input.required<EstFlagT[]>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required({ transform: booleanAttribute });
  readonly lit = input<string | null>(null);
  readonly anchor = input(true, { transform: booleanAttribute });
  readonly checked = input<CheckedPairT[]>();
  readonly checkedCount = input(0);
  protected readonly flagId = flagId;
  protected readonly money = money;
  protected liCls(f: EstFlagT) {
    return cx(
      "reveal scroll-mt-12 rounded-xl outline-2 outline-offset-4 transition-[outline-color] duration-700",
      this.lit() === flagId(f) ? "outline-accent/50" : "outline-transparent",
    );
  }
}

const SCOPE: Record<ScopeRowT["status"], { label: string; tone: Tone }> = {
  in_scope: { label: "In the adjuster's scope", tone: "green" },
  general: { label: "General conditions", tone: "slate" },
  no_match: { label: "No matching damage item", tone: "red" },
  pre_existing_only: { label: "Pre-existing damage only", tone: "amber" },
  not_covered: { label: "Decided not covered", tone: "red" },
};

@Component({
  selector: "ui-scope-check",
  imports: [UI, Amt, LucideHourglass],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (waits(); as w) {
      <div class="flex items-start gap-3 px-5 py-5">
        <span aria-hidden="true" class="mt-px grid size-6 shrink-0 place-items-center rounded-full bg-surface-3 text-fg-3">
          <svg lucideHourglass class="size-3.5"></svg>
        </span>
        <div class="min-w-0">
          <p class="text-[14px] font-medium text-fg">{{ w.title }}</p>
          <p class="mt-0.5 text-[13px] text-pretty text-fg-2">{{ w.detail }}</p>
        </div>
      </div>
    } @else {
      <div class="flex flex-wrap items-center gap-2 border-b border-slate-100 px-5 py-3 text-xs text-slate-500">
        Each line is matched to the adjuster's damage inventory and the coverage decisions.
        <span uiPill [tone]="out() ? 'red' : 'green'">{{ out() ? out() + " line" + (out() === 1 ? "" : "s") + " outside the scope" : "All lines in scope" }}</span>
      </div>
      <div class="overflow-x-auto">
        <table class="tbl tbl-hover w-full">
          <thead>
            <tr>
              <th class="w-14">Line</th>
              <th>Description</th>
              <th class="text-right">Total</th>
              <th>Damage items</th>
              <th>Result</th>
            </tr>
          </thead>
          <tbody>
            @for (r of rows(); track $index; let i = $index) {
              <tr [class]="rowCls(r)" [style.--i]="min(i, 14)">
                <td>
                  <span class="mono-id rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{{ r.code }}</span>
                </td>
                <td class="min-w-[220px] text-ink">{{ r.description }}</td>
                <td class="text-right"><span uiAmt [v]="r.total"></span></td>
                <td class="min-w-[200px]">
                  @if (r.items.length) {
                    <div class="flex flex-wrap gap-1">
                      @for (it of r.items; track it.item_id + "-" + it.component) {
                        <span [class]="itemCls(it)" [attr.title]="itemTip(it)"
                          ><span class="mono-id">{{ it.item_id }}</span> {{ it.component }}</span
                        >
                      }
                    </div>
                  } @else {
                    <span class="text-xs text-slate-400">{{ r.note ?? "—" }}</span>
                  }
                </td>
                <td>
                  <span uiPill [tone]="SCOPE[r.status].tone" dot>{{ SCOPE[r.status].label }}</span>
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    }
  `,
})
export class ScopeCheck {
  readonly rows = input.required<ScopeRowT[]>();
  readonly waits = input<ScopeWaitsT | null>();
  protected readonly SCOPE = SCOPE;
  protected readonly min = Math.min;
  protected readonly out = computed(() => this.rows().filter((r) => r.status !== "in_scope" && r.status !== "general").length);
  protected rowCls(r: ScopeRowT) {
    return cx("reveal", (r.status === "no_match" || r.status === "not_covered") && "bg-red-50/40");
  }
  protected itemCls(it: ScopeRowT["items"][number]) {
    return cx("chip", it.pre_existing ? "bg-amber-50 text-amber-800" : it.coverage === "not_covered" ? "bg-red-50 text-red-700" : "bg-slate-100 text-slate-600");
  }
  protected itemTip(it: ScopeRowT["items"][number]) {
    return [it.component, it.pre_existing && "pre-existing", it.coverage && `coverage: ${it.coverage.replace("_", " ")}`].filter(Boolean).join(" · ");
  }
}

const STATE_NAME: Record<string, string> = {
  AL: "Alabama", AK: "Alaska", AZ: "Arizona", AR: "Arkansas", CA: "California", CO: "Colorado", CT: "Connecticut", DE: "Delaware",
  DC: "District of Columbia", FL: "Florida", GA: "Georgia", HI: "Hawaii", ID: "Idaho", IL: "Illinois", IN: "Indiana", IA: "Iowa",
  KS: "Kansas", KY: "Kentucky", LA: "Louisiana", ME: "Maine", MD: "Maryland", MA: "Massachusetts", MI: "Michigan", MN: "Minnesota",
  MS: "Mississippi", MO: "Missouri", MT: "Montana", NE: "Nebraska", NV: "Nevada", NH: "New Hampshire", NJ: "New Jersey",
  NM: "New Mexico", NY: "New York", NC: "North Carolina", ND: "North Dakota", OH: "Ohio", OK: "Oklahoma", OR: "Oregon",
  PA: "Pennsylvania", RI: "Rhode Island", SC: "South Carolina", SD: "South Dakota", TN: "Tennessee", TX: "Texas", UT: "Utah",
  VT: "Vermont", VA: "Virginia", WA: "Washington", WV: "West Virginia", WI: "Wisconsin", WY: "Wyoming",
};
const stateName = (s: string | null | undefined) => (s ? (STATE_NAME[s] ?? s) : "this state");

/** Why a line's public records may or may not flag it, in a few words. */
function recordsNote(p: PublicPricesT, lossState: string | null, months: number): string {
  if (p.applicable) return `${p.applicable} of ${p.n} apply to this loss`;
  if (!lossState) return "context: the loss's state is not known";
  if (p.records.every((r) => r.region.state !== lossState)) return p.sources === 1 ? "context: another state" : "context: other states";
  return `context: not within ${months} months of the loss`;
}

/** One chip per public source of a line: state, cited pages and year, linking to the PDF at the first cited page. */
@Component({
  selector: "ui-record-chips",
  imports: [LucideExternalLink],
  host: { class: "mt-1.5 flex flex-wrap gap-1", "[attr.title]": "null" },
  template: `
    @for (g of groups(); track g.r.source) {
      <a [href]="g.r.url + '#page=' + g.pages[0]" target="_blank" rel="noreferrer" [attr.title]="g.tip" [class]="chipCls(g.r)"
        >{{ g.r.region.state }} · p. {{ g.pages.join(", ") }} · {{ g.r.effective.slice(0, 4) }}<svg lucideExternalLink class="size-3 opacity-60" aria-hidden="true"></svg
      ></a>
    }
  `,
})
export class RecordChips {
  readonly recs = input.required<PriceRecordT[]>();
  protected readonly groups = computed(() => {
    const by = new Map<string, PriceRecordT[]>();
    this.recs().forEach((r) => by.set(r.source, [...(by.get(r.source) ?? []), r]));
    return [...by.values()].map((rs) => {
      const r = rs[0];
      const pages = [...new Set(rs.map((x) => x.page))].sort((a, b) => a - b);
      const printed = rs.map((x) => `p. ${x.page}, ${x.vendor}: "${x.printed}" ${x.price_printed} (${x.unit_printed})`).join("\n");
      const tip = `${r.issuer}\n${r.title}\nEffective ${r.effective}\n${printed}\n${r.applicable ? "Applies to this loss." : `Context only: ${r.why}.`}`;
      return { r, pages, tip };
    });
  });
  protected chipCls(r: PriceRecordT) {
    return cx("chip transition-colors", r.applicable ? "bg-brand-50 text-brand-700 hover:bg-brand-100" : "hover:bg-slate-200/70");
  }
}

const STATE_FROM: Record<string, string> = { fnol: "the FNOL", adjuster_report: "the adjuster report" };

@Component({
  selector: "ui-prices",
  imports: [UI, SourceButton, FlagChip, RecordChips, LucideChevronRight, LucideExternalLink, LucideLandmark, LucideTag],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <div class="border-b border-slate-100 px-5 py-3">
      <ui-notice tone="warn"
        ><b>Public records, not an approved pricing source (PRD 14.3).</b> {{ status() }}{{ from() ? " The loss's state (" + stateName(ls()) + ") was read from " + from() + "." : "" }} A price above the
        checked price by more than {{ v().tolerances.price_pct }}% is a potential variance for review, not a finding of overcharging.</ui-notice
      >
      @if (v().price_coverage; as cov) {
        @if (cov.priced > 0) {
          <div class="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
            <span>
              Of {{ plural(cov.priced, "priced line") }}: <b class="font-semibold text-slate-700">{{ cov.applicable }}</b> with an applicable public record, {{ cov.context }} with context records only,
              {{ cov.none }} with no public record{{ cov.demo ? ", " + cov.demo + " checked against the " + demoName() : "" }}.
            </span>
            @if (from() && v().loss_state_refs.length > 0) {
              <ui-source-button [refs]="v().loss_state_refs" title="Loss location" label="Loss state source" />
            }
          </div>
        }
      }
    </div>
    @if (v().benchmarks.length) {
      <div class="overflow-x-auto">
        <table class="tbl tbl-hover w-full">
          <thead>
            <tr>
              <th class="w-14">Line</th>
              <th>Description</th>
              <th class="text-right">Estimate</th>
              <th>Public records</th>
              <th>Checked against</th>
              <th>Result</th>
            </tr>
          </thead>
          <tbody>
            @for (b of rows(); track $index; let i = $index) {
              @let p = b.public;
              <tr [class]="rowCls(b.within)" [style.--i]="min(i, 14)">
                <td>
                  <span class="mono-id rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{{ b.code }}</span>
                </td>
                <td class="min-w-[190px]">
                  <div class="text-ink">{{ b.description }}</div>
                  <div class="mt-0.5 text-xs text-slate-500">Matched: {{ b.reference_label }}</div>
                </td>
                <td class="num text-right whitespace-nowrap">{{ money(b.unit_price, true) }} <span class="text-slate-400">/ {{ b.unit }}</span></td>
                <td class="min-w-[220px]">
                  @if (p) {
                    <div class="num whitespace-nowrap text-slate-700">
                      {{ money(p.low, true) }}@if (p.low !== p.high) {
                        {{ " – " + money(p.high, true) }}
                      }
                      <span class="text-slate-400">/ {{ p.unit }}</span>
                    </div>
                    <div class="text-xs text-slate-500">{{ plural(p.n, "record") }}, {{ plural(p.sources, "source") }} · {{ recordsNote(p) }}</div>
                    <ui-record-chips [recs]="p.records" />
                  } @else {
                    <span class="text-xs text-slate-500">No public record for this item</span>
                  }
                </td>
                <td class="whitespace-nowrap">
                  @if (b.basis === "context" || !b.reference) {
                    <span class="text-xs text-slate-500">No applicable record</span>
                  } @else {
                    <div class="num text-slate-700">{{ money(b.reference, true) }} <span class="text-slate-400">/ {{ b.unit }}</span></div>
                    <div class="text-xs text-slate-500">{{ b.basis === "public" ? "Highest " + stateName(ls()) + " record" : "Demo reference (made up)" }}</div>
                  }
                </td>
                <td>
                  @if (b.within === null) {
                    <span uiPill tone="slate">Not checked</span>
                  } @else if (b.within) {
                    <span uiPill tone="green" dot>Within tolerance</span>
                  } @else {
                    <div class="space-y-1">
                      <ui-flag-chip category="price" />
                      <div class="num text-xs whitespace-nowrap text-slate-600">{{ overText(b) }}{{ impact().get(b.code ?? '') ? " · " + money(impact().get(b.code ?? ''), true) + " potential variance" : "" }}</div>
                    </div>
                  }
                </td>
              </tr>
            }
            @if (none().length > 0) {
              <tr class="bg-slate-50/70">
                <td colspan="6" class="py-2">
                  <button
                    type="button"
                    (click)="showNone.set(!showNone())"
                    [attr.aria-expanded]="showNone()"
                    class="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 transition-colors hover:text-ink"
                  >
                    <svg lucideChevronRight [class]="chevCls()" aria-hidden="true"></svg>
                    {{ plural(none().length, "line") }} with no public record · not price-checked
                  </button>
                </td>
              </tr>
            }
            @if (showNone()) {
              @for (b of none(); track $index; let i = $index) {
                <tr class="reveal align-top" [style.--i]="min(i, 14)">
                  <td>
                    <span class="mono-id rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{{ b.code }}</span>
                  </td>
                  <td class="min-w-[190px] text-ink">{{ b.description }}</td>
                  <td class="num text-right whitespace-nowrap">{{ money(b.unit_price, true) }} <span class="text-slate-400">/ {{ b.unit }}</span></td>
                  <td><span class="text-xs text-slate-500">No public record</span></td>
                  <td><span class="text-xs text-slate-500">Not checked</span></td>
                  <td><span uiPill tone="slate">Not checked</span></td>
                </tr>
              }
            }
          </tbody>
        </table>
      </div>
    } @else {
      <ui-empty title="No priced lines to check">
        <svg slot="icon" lucideTag class="size-6"></svg>
        The public records cover drying equipment (air movers, dehumidifiers, air scrubbers), antimicrobial and dumpsters{{ v().demo_list ? ", and the demo list covers the demo claim's items" : "" }}. Lines
        without a match are not price-checked.
      </ui-empty>
    }
    <div class="space-y-2 border-t border-slate-100 px-5 py-3">
      <div class="flex flex-wrap items-center gap-1.5">
        <span class="mr-0.5 text-xs font-medium text-slate-500">Sources</span>
        @for (s of v().pricing_sources; track s.id) {
          <a [href]="s.url" target="_blank" rel="noreferrer" [attr.title]="srcTip(s)" class="chip transition-colors hover:bg-slate-200/70">
            <svg lucideLandmark class="size-3" aria-hidden="true"></svg> {{ s.short }} · effective {{ date(s.effective) }} · {{ s.region.state }}<svg lucideExternalLink class="size-3 opacity-60" aria-hidden="true"></svg>
          </a>
        }
        @if (v().demo_list) {
          <span class="chip" [attr.title]="v().pricing_source.note">{{ v().pricing_source.name }} · {{ v().pricing_source.region }}</span>
        }
      </div>
      <p class="text-xs text-slate-500">Region policy: {{ v().region_policy.text }} Price records {{ v().pricing_version }}.</p>
    </div>
  `,
})
export class Prices {
  readonly v = input.required<EstimateViewT>();
  protected readonly showNone = signal(false);
  protected readonly money = money;
  protected readonly plural = plural;
  protected readonly date = date;
  protected readonly stateName = stateName;
  protected readonly min = Math.min;
  protected readonly demoName = computed(() => {
    const n = this.v().pricing_source.name;
    return n.charAt(0).toLowerCase() + n.slice(1);
  });
  protected readonly ls = computed(() => this.v().loss_state);
  private readonly months = computed(() => this.v().region_policy.months);
  protected readonly rows = computed(() => this.v().benchmarks.filter((b) => b.basis !== "none"));
  protected readonly none = computed(() => this.v().benchmarks.filter((b) => b.basis === "none"));
  protected readonly impact = computed(() => new Map(this.v().flags.filter((f) => f.category === "price").map((f) => [f.code ?? "", f.rcv_impact])));
  protected readonly from = computed(() => {
    const f = this.v().loss_state_from;
    return f && f !== "claim" ? STATE_FROM[f] : null;
  });
  protected readonly chevCls = computed(() => cx("size-3.5 transition-transform duration-200", this.showNone() && "rotate-90"));
  protected readonly status = computed(() => {
    const v = this.v();
    const ls = v.loss_state;
    const months = this.months();
    const demoName = this.demoName();
    const nPublic = this.rows().filter((b) => b.basis === "public").length;
    const nDemo = this.rows().filter((b) => b.basis === "demo").length;
    return v.demo_list
      ? nPublic
        ? `${plural(nPublic, "line is", "lines are")} checked against ${stateName(ls)} public records${nDemo ? `, and ${plural(nDemo, "line")} against the ${demoName}` : ""}.`
        : ls
          ? `There is no ${stateName(ls)} record within ${months} months of the loss yet, so the ${demoName} checks these lines and the public records are context.`
          : `The loss's state is not known, so the public records are context and the ${demoName} checks these lines.`
      : nPublic
        ? `${plural(nPublic, "line is", "lines are")} checked against ${stateName(ls)} public records. A line with no applicable record is not price-checked.`
        : ls
          ? `No ${stateName(ls)} public record within ${months} months of the loss covers these lines, so no unit price is checked. Records from other states or years are shown as context.`
          : "The loss's state is not known, so no unit price is checked. Public records are shown as context.";
  });
  protected rowCls(within: boolean | null) {
    return cx("reveal align-top", within === false && "bg-warn-soft/40");
  }
  protected recordsNote(p: PublicPricesT) {
    return recordsNote(p, this.ls(), this.months());
  }
  protected overText(b: EstimateViewT["benchmarks"][number]) {
    const over = b.within === false && b.reference ? (Number(b.unit_price) / Number(b.reference) - 1) * 100 : null;
    return over !== null ? `+${over.toFixed(1)}%` : "";
  }
  protected srcTip(s: EstimateViewT["pricing_sources"][number]) {
    return `${s.issuer}\n${s.title}\n${s.note}${s.effective_note ? `\n${s.effective_note}` : ""}\nRetrieved ${s.retrieved} · sha256 ${s.sha256.slice(0, 12)}…`;
  }
}

const KIND: Record<DeltaChangeT["kind"], { label: string; tone: Tone }> = {
  added: { label: "Added", tone: "sky" },
  removed: { label: "Removed", tone: "slate" },
  quantity: { label: "Quantity", tone: "amber" },
  rate: { label: "Rate", tone: "amber" },
  changed: { label: "Changed", tone: "slate" },
};

@Component({
  selector: "ui-changes",
  imports: [UI, Amt, Signed, LucideArrowRight, LucideGitCompareArrows],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!deltas().length) {
      <ui-empty title="Only one version on file">
        <svg slot="icon" lucideGitCompareArrows class="size-6"></svg>
        When a revised estimate is uploaded, its changes against the earlier version show here, with the earlier values kept.
      </ui-empty>
    } @else {
      <div class="divide-y divide-slate-100">
        @for (d of deltas(); track d.from + "-" + d.to) {
          <section class="p-5">
            <div class="flex flex-wrap items-center justify-between gap-3">
              <h3 class="flex items-center gap-2 font-semibold text-ink">{{ d.from }} <svg lucideArrowRight class="size-4 text-slate-400"></svg> {{ d.to }}</h3>
              <span class="text-xs text-slate-500">Line items changed by <span uiSigned [v]="d.lines_delta"></span></span>
            </div>
            <div class="mt-3 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
              @for (h of d.header; track h.key; let i = $index) {
                <div class="reveal rounded-xl bg-slate-50/80 px-3.5 py-3 ring-1 ring-slate-200/70" [style.--i]="i">
                  <div class="eyebrow">{{ h.label }}</div>
                  <div class="mt-1 flex items-baseline justify-between gap-2">
                    <span uiAmt [v]="h.after" strong class="text-[15px]"></span>
                    <span uiSigned [v]="h.delta" class="text-xs"></span>
                  </div>
                  <div class="mt-0.5 text-[11px] text-slate-500">was {{ money(h.before, true) }}</div>
                </div>
              }
            </div>
            <div class="mt-4 overflow-x-auto rounded-xl ring-1 ring-slate-200/80">
              <table class="tbl w-full">
                <thead>
                  <tr>
                    <th>Change</th>
                    <th class="w-14">Line</th>
                    <th>Description</th>
                    <th class="text-right">Before</th>
                    <th class="text-right">After</th>
                    <th class="text-right">Effect</th>
                  </tr>
                </thead>
                <tbody>
                  @for (c of d.changes; track $index) {
                    <tr>
                      <td><span uiPill [tone]="KIND[c.kind].tone">{{ KIND[c.kind].label }}</span></td>
                      <td><span class="mono-id text-[11px] text-slate-600">{{ c.code }}</span></td>
                      <td class="min-w-[200px] text-ink">{{ c.description }}</td>
                      <td class="num text-right text-slate-500">{{ c.before ? qty(c.before.qty) + " " + (c.before.unit ?? "") + " × " + money(c.before.unit_price, true) : "—" }}</td>
                      <td class="num text-right text-slate-700">{{ c.after ? qty(c.after.qty) + " " + (c.after.unit ?? "") + " × " + money(c.after.unit_price, true) : "—" }}</td>
                      <td class="text-right"><span uiSigned [v]="c.delta"></span></td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </section>
        }
      </div>
    }
  `,
})
export class Changes {
  readonly deltas = input.required<DeltaT[]>();
  protected readonly KIND = KIND;
  protected readonly money = money;
  protected readonly qty = qty;
}

/** The proof and line actions of a rule check: with a finding its proof; with none (an older run) the hit's own detail
 * and source. { component: RulePanel, inputs: { f, hit, lines, canEdit, draft, onEdit } } */
@Component({
  selector: "ui-rule-panel",
  imports: [FindingProof, SourceButton, LineActions],
  host: { class: "block space-y-2.5", "[attr.title]": "null" },
  template: `
    @if (f(); as f) {
      <ui-finding-proof [f]="f" />
    } @else if (hit(); as h) {
      @if (h.detail) {
        <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{{ h.detail }}</p>
      }
      <ui-source-button [refs]="h.refs" [title]="h.title" [value]="h.value ? money(h.value, true) : undefined" />
    }
    @if (line(); as l) {
      <span uiLineActions [line]="draft().view(l)" [refs]="hit()!.refs" [canEdit]="canEdit()" [draft]="draft()" (edit)="onEdit()($event)"></span>
    }
  `,
})
export class RulePanel {
  readonly f = input<FindingT>();
  readonly hit = input<RuleHitT>();
  readonly lines = input.required<EstLineT[]>();
  readonly canEdit = input.required({ transform: booleanAttribute });
  readonly draft = input.required<EstDraftApi>();
  readonly onEdit = input.required<(l: EstLineT) => void>();
  protected readonly money = money;
  protected readonly line = computed(() => {
    const id = this.hit()?.output_id;
    return id ? this.lines().find((x) => x.output_id === id) : undefined;
  });
}

/** "How this was found" of a rule check: the rule, then the finding's own. { component: RuleHow, inputs: { rule, f } } */
@Component({
  selector: "ui-rule-how",
  imports: [FindingHow],
  host: { "[class]": "f() ? 'block space-y-1.5' : 'block'", "[attr.title]": "null" },
  template: `
    @if (rule(); as r) {
      <p class="text-xs text-fg-3">Rule {{ r.no }} · {{ r.name }}</p>
    }
    @if (f(); as f) {
      <ui-finding-how [f]="f" />
    }
  `,
})
export class RuleHow {
  readonly rule = input<RuleResultT>();
  readonly f = input<FindingT>();
}

/** The proof of a room flag, with a way into the Rooms tab. { component: RoomPanel, inputs: { f, rooms, openRooms } } */
@Component({
  selector: "ui-room-panel",
  imports: [FindingProof, LucideArrowRight],
  host: { class: "block space-y-2.5", "[attr.title]": "null" },
  template: `
    <ui-finding-proof [f]="f()" />
    @if (rooms()) {
      <button type="button" [class]="btn" (click)="openRooms()()">Open in Rooms <svg lucideArrowRight class="size-3.5" aria-hidden="true"></svg></button>
    }
  `,
})
export class RoomPanel {
  readonly f = input.required<FindingT>();
  readonly rooms = input.required<boolean>();
  readonly openRooms = input.required<() => void>();
  protected readonly btn = BTN;
}

/** The readings of one document that do not add up, to correct in place. { component: UnsurePanel, inputs: {…} } */
@Component({
  selector: "ui-unsure-panel",
  imports: [RouterLink, UnsureLines, LucideArrowRight],
  host: { class: "block space-y-3", "[attr.title]": "null" },
  template: `
    <p class="max-w-[80ch] text-[13px] text-pretty text-fg-2">{{ text() }}</p>
    <div class="overflow-hidden rounded-xl ring-1 ring-line">
      <ui-unsure-lines [lines]="lines()" [canEdit]="canEdit()" [draft]="draft()" (edit)="onEdit()($event)" />
    </div>
    <a [routerLink]="['/claims', claimId(), 'documents', docId()]" [class]="btn">Open the document <svg lucideArrowRight class="size-3.5" aria-hidden="true"></svg></a>
  `,
})
export class UnsurePanel {
  readonly lines = input.required<EstLineT[]>();
  readonly proofOk = input<boolean | null | undefined>();
  readonly reads = input.required<number>();
  readonly claimId = input.required<string>();
  readonly docId = input.required<string>();
  readonly canEdit = input.required({ transform: booleanAttribute });
  readonly draft = input.required<EstDraftApi>();
  readonly onEdit = input.required<(l: EstLineT) => void>();
  protected readonly btn = BTN;
  protected readonly text = computed(() => {
    const n = this.lines().length;
    return `${plural(n, "line")} below ${n === 1 ? "was" : "were"} read with doubt${this.proofOk() ? ", and the lines still add up to the printed total" : ""}. Correct ${n === 1 ? "it" : "them"} here, or open the document to check ${this.reads() > 1 ? `all ${this.reads()} readings` : "the reading"}.`;
  });
}

@Component({
  selector: "app-estimate",
  imports: [
    UI,
    RouterLink,
    AddFindingModal,
    AllLines,
    Breakdown,
    CategoryBreakdown,
    ChangesOnly,
    EditLineModal,
    EstimateHeader,
    NeedRow,
    ProofLine,
    ReviewList,
    RoomsTab,
    RuleLedger,
    SaveBar,
    StageBar,
    StageScreen,
    Changes,
    Discrepancies,
    Duplicates,
    LinesTable,
    Prices,
    Reconciliation,
    ScopeCheck,
    LucideFileText,
  ],
  host: { class: "contents" },
  template: `
    @if (q.isPending()) {
      <div class="space-y-5">
        <div class="space-y-2">
          <div uiSkeleton class="h-6 w-44"></div>
          <div uiSkeleton class="h-4 w-[30rem] max-w-full"></div>
        </div>
        <div uiSkeleton class="h-56"></div>
        <div uiSkeleton class="h-[92px]"></div>
      </div>
    } @else if (m(); as m) {
      <ui-stage-screen
        title="Estimate"
        [status]="m.v.stage.status"
        [lead]="m.lead"
        [needsCount]="m.needsCount"
        [progress]="m.progress"
        [allClear]="m.done ? null : 'Nothing here needs you. Every flag is decided and the totals match the lines.'"
        [detailsSummary]="m.version ? 'Every line, every flag, the scope and price checks, version changes and the totals' : undefined"
        [detailsOpen]="detailsOpen()"
        (detailsOpenChange)="detailsOpen.set(!!$event)"
      >
        @if (m.version) {
          <a slot="aside" [routerLink]="['/claims', m.c.id, 'documents', m.version.document_id]" [class]="btn"><svg lucideFileText class="size-3.5" aria-hidden="true"></svg> Estimate</a>
        }
        @if (!m.version) {
          <ul slot="needs">
            <li
              uiNeedRow
              tone="accent"
              title="No estimate yet"
              detail="Upload the repair estimate in Documents. When it is read, its line items are checked against the adjuster's scope, a price reference and any earlier version."
            >
              <a slot="actions" [routerLink]="['/claims', m.c.id, 'documents']" [class]="btn">Open documents</a>
            </li>
          </ul>
        }
        <ng-container slot="list">
          <ui-review-list [claimId]="m.c.id" [groups]="m.groups" [canAct]="m.canAct" [quick]="m.quick" />
        </ng-container>
        @if (m.rv && m.rv.versions.length > 0) {
          <ng-container slot="before">
            <ui-estimate-header [d]="m.rv" (version)="onVersion($event)" (compare)="set({ cmp: $event || 'none' })" />
            <ui-proof-line [proof]="m.rv.proof" [setAside]="m.rv.set_aside" [waits]="m.v.scope_waits" />
          </ng-container>
        }
        @if (m.rv && (m.rv.breakdown || m.rv.diff)) {
          <ng-container slot="after">
            @if (m.rv.breakdown) {
              <section uiBreakdown [b]="m.rv.breakdown" [lines]="m.rv.lines"></section>
            }
            @if (m.rv.diff) {
              <section uiChangesOnly [diff]="m.rv.diff" (viewAll)="viewAll()"></section>
            }
          </ng-container>
        }
        @if (m.version) {
          <ng-container slot="details">
            <section class="card overflow-hidden">
              <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
                <div uiTabs [tabs]="m.tabs" [value]="m.tab" (valueChange)="setTab($event)"></div>
                @if (!m.version.current && m.tab !== "lines" && m.tab !== "changes") {
                  <span class="text-xs text-warn">Checks run on the current version ({{ m.current?.label }})</span>
                }
              </div>
              @for (k of [m.tab]; track k) {
                <div class="anim-fade">
                  @switch (m.tab) {
                    @case ("lines") {
                      @if (m.rv; as rv) {
                        <ui-all-lines
                          [lines]="rv.lines"
                          [canEdit]="m.canEdit"
                          [draft]="draft"
                          [context]="rv.context"
                          [flagsByLine]="flagsByLine()"
                          [onShowFlag]="show"
                          (edit)="editing.set($event)"
                          (addFinding)="adding.set(true)"
                        />
                      } @else {
                        <ui-lines-table [version]="m.version" [flagsByLine]="flagsByLine()" [delta]="m.delta" (show)="show($event)" />
                      }
                    }
                    @case ("rooms") {
                      <ui-rooms-tab [claimId]="m.c.id" [canAct]="m.canAct" (openTab)="setTab($event)" />
                    }
                    @case ("rules") {
                      @if (m.rv; as rv) {
                        <ul uiRuleLedger [rules]="rv.rules"></ul>
                      }
                    }
                    @case ("discrepancies") {
                      <ui-discrepancies [flags]="m.others" [claimId]="m.c.id" [canAct]="m.canAct" [lit]="lit()" />
                    }
                    @case ("duplicates") {
                      <ui-duplicates [flags]="m.dups" [claimId]="m.c.id" [canAct]="m.canAct" [lit]="lit()" [checked]="m.v.checked" [checkedCount]="m.v.checked_count ?? 0" />
                    }
                    @case ("scope") {
                      <ui-scope-check [rows]="m.v.scope" [waits]="m.v.scope_waits" />
                    }
                    @case ("prices") {
                      <ui-prices [v]="m.v" />
                    }
                    @case ("changes") {
                      <ui-changes [deltas]="m.v.deltas" />
                    }
                    @case ("totals") {
                      <div class="grid divide-line lg:grid-cols-12 lg:divide-x max-lg:divide-y">
                        <div class="lg:col-span-7">
                          <ui-reconciliation [v]="m.v" />
                        </div>
                        <div class="p-5 lg:col-span-5">
                          <h3 class="text-[13.5px] font-semibold text-fg">Variance by category</h3>
                          <p class="mt-0.5 mb-4 text-xs text-fg-3">ACV impact on the current version. Only confirmed amounts reach the settlement.</p>
                          <ui-category-breakdown [rows]="m.v.summary.by_category" [colors]="COLORS" [onPick]="pick">
                            <ng-container slot="empty">No flags on the current version</ng-container>
                          </ui-category-breakdown>
                        </div>
                      </div>
                    }
                  }
                </div>
              }
            </section>
          </ng-container>
        }
        <ng-container slot="bar">
          @if (m.rv; as rv) {
            <ui-save-bar [draft]="draft" [lines]="rv.lines" [busy]="save.isPending()" [error]="save.error()" (save)="onSave($event)" />
            <ui-edit-line-modal [line]="editing()" [draft]="draft" (close)="editing.set(null)" />
            <ui-add-finding-modal [open]="adding()" [lines]="rv.lines" (close)="adding.set(false)" (add)="draft.addFinding($event)" />
          }
          <ui-stage-bar
            [claimId]="m.c.id"
            stage="estimate"
            [status]="m.v.stage.status"
            [completedAt]="m.v.stage.completed_at"
            [note]="m.v.stage.note"
            [locked]="m.c.locked"
            [progress]="m.progress"
          >
            <span slot="hint" [class]="m.hintCls">{{ m.hintText }}</span>
          </ui-stage-bar>
        </ng-container>
      </ui-stage-screen>
    } @else {
      <ui-error-box [error]="q.error()" />
    }
  `,
})
export class Estimate {
  private readonly router = inject(Router);
  private readonly search = injectSearch();
  protected readonly claim = injectClaim();
  private readonly canStage = injectCanStage(() => "estimate");
  protected readonly btn = BTN;
  protected readonly COLORS = COLORS;
  private readonly params = computed(() => new URLSearchParams(this.search()));
  protected readonly tab = computed<Tab>(() => {
    const t = this.params().get("tab") as Tab;
    return TABS.includes(t) ? t : "lines";
  });
  protected readonly lit = signal<string | null>(null);
  protected readonly detailsOpen = signal(new URLSearchParams(this.search()).has("tab"));
  protected readonly q = injectQuery(() => {
    const id = this.claim().id;
    return { queryKey: ["claim", id, "estimate"], queryFn: () => api.get<EstimateViewT>(`/api/claims/${id}/estimate`) };
  });
  // PRD v2.1 §11: the review view (legacy rules, changes only, action panel) beside the existing checks below
  protected readonly rvq = injectEstimateReview(
    () => this.claim().id,
    () => this.params().get("v"),
    () => this.params().get("cmp"),
  );
  // rooms-v1 (2 Dec 2026): the estimate against the adjuster report, room by room; no tab while ROOMS is off
  private readonly roomsQ = injectRooms(() => this.claim().id);
  private readonly rooms = computed(() => {
    const r = this.roomsQ.data();
    return r?.enabled ? r : null;
  });
  protected readonly draft = injectEstDraft(() => this.rvq.data()?.lines ?? []);
  protected readonly save = injectSaveEstimateChanges(() => this.claim().id);
  protected readonly editing = signal<EstLineT | null>(null);
  protected readonly adding = signal(false);

  private readonly current = computed(() => {
    const v = this.q.data();
    return v?.versions.find((x) => x.current) ?? v?.versions.at(-1);
  });
  private readonly version = computed(() => {
    const v = this.q.data();
    return v?.versions.find((x) => x.label === this.params().get("v")) ?? this.current();
  });
  // each flag on the lines it covers, by line id: a scope flag also covers its item's repeats in the other rooms, and a
  // duplicate both lines of its pair. Keyed by code until 30 Nov, when every line without a code shared the key "" and
  // so showed every flag of every other such line. The flags are the current version's, like "Needs you".
  protected readonly flagsByLine = computed(() => {
    const m = new Map<string, EstFlagT[]>();
    if (this.version()?.current)
      for (const f of this.q.data()?.flags ?? []) {
        const ids = [f.line.output_id, ...(f.repeats ?? []).map((x) => x.output_id)];
        if (f.category === "duplicate" && f.other) ids.push(f.other.output_id);
        for (const id of new Set(ids)) m.set(id, [...(m.get(id) ?? []), f]);
      }
    return m;
  });

  constructor() {
    afterRenderEffect((onCleanup) => {
      const l = this.lit();
      this.tab();
      if (!l) return;
      const t = window.setTimeout(() => this.lit.set(null), 2200);
      document.getElementById(l)?.scrollIntoView({ behavior: "smooth", block: "center" });
      onCleanup(() => window.clearTimeout(t));
    });
  }

  protected set(patch: Record<string, string | null>) {
    void this.router.navigate([], { queryParams: patch, queryParamsHandling: "merge", replaceUrl: true });
  }
  protected setTab(k: string) {
    this.set({ tab: k === "lines" ? null : k });
  }
  private openTab(k: Tab) {
    this.set({ tab: k === "lines" ? null : k });
    this.detailsOpen.set(true);
    scrollToDetails();
  }
  protected viewAll() {
    this.set({ tab: null });
    this.detailsOpen.set(true);
    scrollToDetails();
  }
  protected onVersion(l: string) {
    this.set({ v: l === this.current()?.label ? null : l, cmp: null });
  }
  protected readonly show = (f: EstFlagT): void => {
    this.set({ tab: f.category === "duplicate" ? "duplicates" : "discrepancies" });
    this.detailsOpen.set(true);
    this.lit.set(flagId(f));
  };
  protected readonly pick = (key: string): void => this.set({ tab: key === "duplicate" ? "duplicates" : key === "out_of_scope" ? "scope" : "discrepancies" });
  protected onSave(reason: string) {
    this.save.mutate({ draft: this.draft.draft(), reason }, { onSuccess: () => this.draft.clear() });
  }
  private readonly onEdit = (l: EstLineT): void => this.editing.set(l);

  /** Everything the page works out from the view (React computes these in the render body). Null while there is no view. */
  protected readonly m = computed(() => {
    const v = this.q.data();
    if (this.q.error() || !v) return null;
    const c = this.claim();
    const params = this.params();
    const rv = this.rvq.data();
    const rooms = this.rooms();
    const tab = this.tab();
    const current = this.current();
    const version = this.version();
    const draft = this.draft;
    const vIdx = version ? v.versions.indexOf(version) : -1;
    const compareLabel = params.has("cmp") ? (params.get("cmp") ?? "") : vIdx > 0 ? v.versions[vIdx - 1].label : "";
    const delta = version ? (v.deltas.find((d) => d.from === compareLabel && d.to === version.label) ?? null) : null;

    const canAct = this.canStage() && v.can_review && !c.locked;
    const isOpen = (f: EstFlagT) => isOpenFinding(f.finding?.status ?? "open");
    const dups = v.flags.filter((f) => f.category === "duplicate");
    const others = v.flags.filter((f) => f.category !== "duplicate");
    const openOthers = others.filter(isOpen);
    const openDups = dups.filter(isOpen);
    const openFlags = openOthers.length + openDups.length;
    // lines-v1: only what is not sure needs a person. The lines whose reading is in doubt (qty × price ≠ total, an amount
    // not printed where the line points), each kind of flag as one group with its money, the legacy rule exceptions last
    const unsure = rv && version?.current !== false ? rv.lines.filter(isUnsure) : [];
    const scopeOut = v.scope.filter((r) => r.status !== "in_scope" && r.status !== "general").length;
    const h = version?.header;
    const t = v.summary.total;
    const done = isDone(v.stage.status);

    const canEdit = canAct && !!rv?.can_edit;
    const potential = (cat: string) => v.summary.by_category.find((x) => x.category === cat)?.under_review ?? null;

    // calm review (1 Dec 2026): one list, one count (the server's, which the tracker and the sign-off bar read too)
    const st = c.stages.find((x) => x.key === "estimate");
    const progress = stageProgress(c.stages, "estimate");
    const counted = !!progress && progress.total > 0;
    const listed = (f: EstFlagT) => isOpen(f) || (!!f.finding && byPerson(f.finding));
    const flagGroups: ReviewGroupVM[] = (["out_of_scope", "price", "quantity", "duplicate"] as const)
      .map((cat) => {
        const fs = v.flags.filter((f) => f.category === cat && listed(f));
        return { key: `flags-${cat}`, label: FLAG_GROUP[cat], shared: sharedOf(fs), total: potential(cat), totalNote: "potential", rows: fs.map(estFlagRow), bulk: true };
      })
      .filter((g) => g.rows.length > 0)
      .sort((a, b) => Number(b.total ?? 0) - Number(a.total ?? 0));
    const flagIds = new Set(v.flags.map((f) => f.finding?.id).filter(Boolean));
    const decidable = (f: FindingT) => !flagIds.has(f.id) && (isOpenFinding(f.status) || byPerson(f));
    // the rule checks: each with its rule and, when it points at a line, that line's actions (correct, set aside)
    const hitOf = new Map<string, { r: RuleResultT; h: RuleHitT }>();
    for (const r of rv?.rules ?? []) for (const x of r.hits) if (x.finding) hitOf.set(x.finding.id, { r, h: x });
    const rvLines = rv?.lines ?? [];
    const ruleRows: ReviewRowVM[] = [
      ...v.findings
        .filter((f) => RULE_CODE.test(f.code) && decidable(f))
        .map((f) => {
          const hit = hitOf.get(f.id);
          return genericRow(f, {
            ...(f.status === "open" ? { reason: ruleReason(f.detail) } : {}),
            panel: { component: RulePanel, inputs: { f, hit: hit?.h, lines: rvLines, canEdit, draft, onEdit: this.onEdit } },
            how: { component: RuleHow, inputs: { rule: hit?.r, f } },
          });
        }),
      // a rule hit without a finding (an older run): shown with its line's actions, nothing to decide
      ...(rv?.rules ?? []).flatMap((r) =>
        r.hits
          .filter((x) => !x.finding)
          .map(
            (x): ReviewRowVM => ({
              key: `hit-${r.id}-${x.output_id ?? x.line ?? ""}-${x.title}`,
              tone: x.severity === "low" ? "muted" : "warn",
              name: x.title,
              reason: ruleReason(x.detail),
              open: true,
              panel: { component: RulePanel, inputs: { hit: x, lines: rvLines, canEdit, draft, onEdit: this.onEdit } },
              how: { component: RuleHow, inputs: { rule: r } },
            }),
          ),
      ),
    ];
    const totals = totalRows(v);
    // rooms-v1: the room flags as one group, each a click away from its room's two sides
    const isRoom = (f: FindingT) => f.code.startsWith("ROOM.");
    const openRooms = () => this.openTab("rooms");
    const roomRows = v.findings
      .filter((f) => isRoom(f) && decidable(f))
      .map((f) => genericRow(f, { panel: { component: RoomPanel, inputs: { f, rooms: !!rooms, openRooms } } }));
    const otherRows = v.findings.filter((f) => decidable(f) && !isRoom(f) && !f.code.startsWith("EST.reconcile.") && !RULE_CODE.test(f.code)).map((f) => genericRow(f));
    // the readings to check, by document; the current version's row opens its lines read with doubt, to correct in place
    // the server counts every reading of the document that waits for a person; the lines below are the ones whose numbers
    // do not agree, which can be corrected here: the sentence says both, so the row's count and the panel never disagree
    const docReads = (docId: string) => (st?.readings ?? []).find((d) => d.document_id === docId)?.n ?? 0;
    const reads = readingsGroup(c.id, st, (docId) =>
      rv && unsure.length > 0 && docId === version?.document_id
        ? {
            component: UnsurePanel,
            inputs: { lines: unsure, proofOk: rv.proof?.ok, reads: docReads(docId), claimId: c.id, docId, canEdit, draft, onEdit: this.onEdit },
          }
        : undefined,
    );
    const groups: ReviewGroupVM[] = [
      ...(totals.length ? [{ key: "totals", label: "Printed totals that do not match the lines", shared: "Each printed total against the sum of the lines it covers", rows: totals }] : []),
      ...flagGroups,
      ...(roomRows.length ? [{ key: "rooms", label: "Room by room", shared: "The estimate against the adjuster report. An amount is at stake, not a saving", rows: roomRows }] : []),
      ...(ruleRows.length ? [{ key: "rules", label: "Rule checks", shared: "The estimate rules a person confirms by hand", rows: ruleRows }] : []),
      ...(otherRows.length ? [{ key: "other", label: "Other checks", rows: otherRows }] : []),
      ...(reads ? [reads] : []),
    ];
    const openKeys = new Set(groups.flatMap((g) => g.rows.filter((r) => r.open).map((r) => r.key)));
    const openN = progress ? progress.open : openKeys.size;
    const readN = (st?.readings ?? []).reduce((n, d) => n + d.n, 0);
    const todo = [openN - readN > 0 && `${plural(openN - readN, "item")} to decide`, readN > 0 && `${plural(readN, "reading")} to check`].filter(Boolean).join(" and ");
    const lead = !version
      ? "No estimate on this claim yet. When a repair estimate is uploaded and read, its line items, totals and version changes appear here."
      : [
          `${version.label}${version.current ? "" : " (an earlier version)"}: ${h?.acv?.value ? `${money(h.acv.value)} ACV` : "no ACV printed"} on ${plural(version.lines.length, "line")}.`,
          openN > 0
            ? `${todo}${openFlags ? `, including ${money(t.under_review)} of potential variance. It is not savings until a reviewer confirms it` : ""}.`
            : `All decided, ${money(t.confirmed)} confirmed for the settlement.${done ? "" : " Ready to sign off."}`,
        ]
          .filter(Boolean)
          .join(" ");
    const needsCount = !version ? 1 : openKeys.size;

    const tabs = [
      { key: "lines", label: "All line items", count: rv?.lines.length ?? version?.lines.length },
      ...(rooms ? [{ key: "rooms", label: "Rooms", count: rooms.stats.open_flags || undefined }] : []),
      ...(rv ? [{ key: "rules", label: "Rule results", count: rv.rules.length }] : []),
      { key: "discrepancies", label: "Discrepancies", count: others.length || undefined },
      { key: "duplicates", label: "Duplicates", count: dups.length || undefined },
      { key: "scope", label: "Scope", count: scopeOut || undefined },
      { key: "prices", label: "Prices" },
      { key: "changes", label: v.deltas.length ? `Changes ${v.deltas.at(-1)?.from} → ${v.deltas.at(-1)?.to}` : "Changes" },
      { key: "totals", label: "Totals" },
    ];
    const hintCls = counted ? "text-fg-3" : cx(openFlags ? "text-warn" : "text-fg-2");
    const hintText = counted
      ? `· ${openFlags ? `${money(t.under_review, true)} potential` : `${money(t.confirmed, true)} confirmed`}`
      : openFlags
        ? `${plural(openFlags, "flag")} to decide · ${money(t.under_review, true)} potential`
        : `All flags decided · ${money(t.confirmed, true)} confirmed for the settlement`;
    return { v, c, rv, tab, current, version, delta, canAct, canEdit, others, dups, groups, progress, lead, needsCount, done, tabs, hintCls, hintText, quick: quickOn(c.stages) };
  });
}
