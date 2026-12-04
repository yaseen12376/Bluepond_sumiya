import { booleanAttribute, Component, computed, contentChildren, effect, inject, input, output, signal, untracked } from "@angular/core";
import { RouterLink, Router } from "@angular/router";
import { injectMutation, injectQuery } from "@tanstack/angular-query";
import {
  LucideArrowRight,
  LucideBadgeCheck,
  LucideBanknote,
  LucideCircleCheck,
  LucideCircleX,
  LucideCopy,
  LucideFileText,
  LucideGitCompareArrows,
  LucideHandCoins,
  LucideLoaderCircle,
  LucideReceipt,
  LucideSigma,
} from "@lucide/angular";
import { injectSearch } from "../../core/router";
import { errText, toast } from "../../core/toast";
import { api } from "../../lib/api";
import { date, money, plural, todayIso } from "../../lib/format";
import type { FindingT, FinFlagT, FinancialsViewT, InvoiceT, LeakGroupT, PaymentEvidenceT, ReconRowT } from "../../lib/types";
import { Amt, FLAG, FlagChip, ReadMethod } from "../../components/finance";
import { CompareDrawer, PrintedMark } from "../../components/Compare";
import { SourceButton } from "../../components/Evidence";
import { FindingActions, FindingList, isOpenFinding, quoted } from "../../components/review";
import { injectCanStage, isDone, StageBar } from "../../components/StageControls";
import { scrollToDetails, StageScreen } from "../../components/StageScreen";
import { byPerson, FindingHow, genericRow, ReviewList } from "../../components/reviewlist/ReviewList";
import {
  decisionOf,
  firstSentence,
  quickOn,
  readingsGroup,
  stageProgress,
  type ReviewGroupVM,
  type ReviewRowVM,
  type WaitingVM,
} from "../../components/reviewlist/model";
import { injectRefreshClaim } from "../../hooks";
import { Amount } from "../../ui/figures";
import { btnClass, cx, type Tone } from "../../ui/cx";
import { UI } from "../../ui/index";
import { Slot, slotSet } from "../../ui/slot";
import { injectClaim } from "./claim-context";

/* frontend/src/pages/claim/Financials.tsx.
 *
 * The invoices & financials screen. Supporting Reports & Invoices (Supporting.ts) reuses it and adds its report blocks.
 * Not routed (React redirects /financials to /supporting). React's props `before`, `after` and `extraNeeds` are the slots
 * `before`, `after` and `needs` of <app-financials>. */

export type Tab = "invoices" | "recon" | "summary" | "leakage" | "payments";
export const TABS: Tab[] = ["invoices", "recon", "summary", "leakage", "payments"];
export const TOTAL = { short: "Total mismatch", label: "Invoice total", tone: "red" as Tone, color: "#ef4444" };
/** The review groups' names, as the server gives them to open groups (api/settlement.py LEAK_GROUP). */
const LEAK_NAME: Record<string, string> = {
  quantity: "Quantity above the estimate",
  price: "Price above the estimate",
  out_of_scope: "Not in the estimate",
  duplicate: "Possible duplicates",
  total: "Invoice totals that do not add up",
};
export const qty = (v: string | null | undefined) => (v === null || v === undefined ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }));
/** A deduction in accounting brackets, e.g. ($25,000.00). Display only. */
export const less = (v: string | null | undefined) => (v === null || v === undefined ? "—" : /^-?0*(\.0*)?$/.test(v) ? money("0", true) : `(${money(v, true)})`);
export const open = (f: { finding: { status: string } | null }) => isOpenFinding(f.finding?.status ?? "open");

export const INVOICE_STATUS: Record<InvoiceT["status"] | "pending", { label: string; tone: Tone }> = {
  pending: { label: "Pending reconciliation", tone: "slate" },
  matched: { label: "Matches estimate", tone: "green" },
  variance: { label: "Variances", tone: "amber" },
  duplicate: { label: "Possible duplicate", tone: "sky" },
  total_mismatch: { label: "Total does not add up", tone: "red" },
  unread: { label: "Not read yet", tone: "slate" },
};

const RECON: Record<ReconRowT["status"] | "pending", { label: string; tone: Tone }> = {
  pending: { label: "Pending estimate", tone: "slate" },
  match: { label: "Matches", tone: "green" },
  variance: { label: "Variance", tone: "amber" },
  not_in_estimate: { label: "Not in estimate", tone: "red" },
  separate_scope: { label: "Separate scope", tone: "slate" },
  duplicate: { label: "Duplicate", tone: "sky" },
};

const flagColor = (category: string) => FLAG[category as keyof typeof FLAG]?.color ?? "#94a3b8";
const ATTR = "bg-surface shadow-[0_0_0_1px_var(--bd)]";

/* ---------- financial summary ---------- */

/** <li uiSummaryRow [i]="0" label="…" sub="…" [value]="…" [refs]="…" [documentId]="…" strong tone="less"></li>
 * Slot `sub` is React's rich `sub`. */
@Component({
  selector: "li[uiSummaryRow]",
  imports: [SourceButton],
  host: { "[class]": "cls()", "[style.--i]": "i()" },
  template: `
    <div class="min-w-0 flex-1">
      <div [class]="labelCls()">{{ label() }}</div>
      @if (sub() || s.has("sub")) {
        <div class="mt-0.5 text-xs text-pretty text-fg-3">{{ sub() }}<ng-content select="[slot=sub]" /></div>
      }
    </div>
    <span [class]="valCls()">{{ value() }}</span>
    <span class="w-12 shrink-0 text-right">
      @if (refs() && refs()!.length > 0) {
        <ui-source-button [refs]="refs()" [documentId]="documentId()" [title]="label()" [value]="value()" />
      }
    </span>
  `,
})
export class SummaryRow {
  readonly label = input.required<string>();
  readonly sub = input<string | null>();
  readonly value = input.required<string>();
  readonly refs = input<FinancialsViewT["summary"]["estimate"]["refs"]>();
  readonly documentId = input<string | null>();
  readonly strong = input(false, { transform: booleanAttribute });
  readonly tone = input<"less" | "net">();
  readonly i = input.required<number>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly cls = computed(() => cx("reveal flex items-center gap-3 px-5 py-3", this.tone() === "net" && "border-t border-line-2 bg-surface-2 py-3.5"));
  protected readonly labelCls = computed(() => cx("text-[13.5px]", this.strong() ? "font-semibold text-fg" : "text-fg-2"));
  protected readonly valCls = computed(() =>
    cx("num whitespace-nowrap", this.tone() === "net" ? "text-lg font-semibold text-fg" : this.tone() === "less" ? "text-fg-2" : "font-semibold text-fg"),
  );
}

/** <ui-fin-summary [v]="v" [claimId]="id" (tab)="setTab($event)" />  Host: the grid. */
@Component({
  selector: "ui-fin-summary",
  imports: [UI, RouterLink, SummaryRow, Amt, LucideArrowRight, LucideCircleCheck],
  host: { class: "grid gap-5 p-5 lg:grid-cols-12 *:min-w-0", "[attr.title]": "null" },
  template: `
    <section class="lg:col-span-7">
      <h3 class="font-semibold text-fg">Financial summary</h3>
      <p class="mt-0.5 text-xs text-slate-500">Live figures from the estimate, policy and verified payments. Open variances are never deducted.</p>
      <ul class="mt-3 overflow-hidden rounded-xl bg-surface shadow-[0_0_0_1px_var(--bd)] [&>li+li:not(:last-child)]:border-t [&>li+li:not(:last-child)]:border-line">
        <li
          uiSummaryRow
          [i]="0"
          label="Total estimate (RCV)"
          [sub]="'Estimate ' + (s().estimate.label ?? '—') + ' · ' + s().estimate.basis.toLowerCase()"
          [value]="money(s().estimate.rcv, true)"
          [refs]="s().estimate.refs"
          [documentId]="s().estimate.document_id"
          strong
        ></li>
        <li
          uiSummaryRow
          [i]="1"
          label="Total invoiced amount"
          [sub]="s().invoiced.count + ' invoice' + (s().invoiced.count === 1 ? '' : 's') + ' · ' + money(s().invoiced.under_review, true) + ' under review'"
          [value]="money(s().invoiced.submitted, true)"
        ></li>
        <li uiSummaryRow [i]="2" label="Deductible" sub="Applied once, from the policy declarations" [value]="less(st().deductible)" tone="less"></li>
        <li
          uiSummaryRow
          [i]="3"
          label="Depreciation held back"
          sub="Recoverable: released when repairs are completed and documented"
          [value]="less(st().recoverable_depreciation_held)"
          tone="less"
        ></li>
        <li
          uiSummaryRow
          [i]="4"
          label="Prior payments"
          [sub]="pendingPay().length ? null : 'Verified payments already made on this claim'"
          [value]="less(st().prior_payments)"
          tone="less"
        >
          @if (pendingPay().length) {
            <span slot="sub" class="text-amber-700">
              {{ payText() }} on file, not verified, so not deducted.
              <button type="button" class="link" (click)="tab.emit('payments')">Verify</button>
            </span>
          }
        </li>
        <li uiSummaryRow [i]="5" label="Confirmed estimate adjustments" sub="Estimate variances a reviewer confirmed" [value]="less(st().adjustments)" tone="less"></li>
        <li
          uiSummaryRow
          [i]="6"
          label="Net settlement consideration"
          sub="Before approval. The settlement screen holds the full derivation."
          [value]="money(st().net, true)"
          tone="net"
          strong
        ></li>
      </ul>
      <div class="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
        <span>How this was found: demo methodology, pending carrier approval · rule set {{ v().rule_version }}. Amounts are exact; nothing is rounded in the browser.</span>
        <a [routerLink]="['/claims', claimId(), 'settlement']" class="link inline-flex items-center gap-1">
          Open settlement &amp; approval <svg lucideArrowRight class="size-3.5"></svg>
        </a>
      </div>
    </section>

    <section class="lg:col-span-5">
      <h3 class="font-semibold text-fg">Potential leakage</h3>
      <p class="mt-0.5 text-xs text-slate-500">Invoice amounts above the estimate. Not savings until a reviewer confirms them.</p>
      <div class="@container mt-3 rounded-xl bg-surface p-5 shadow-[0_0_0_1px_var(--bd)]">
        @if (segs().length) {
          <div class="flex flex-col items-center gap-5 @[34rem]:flex-row">
            <ui-donut [segs]="segs()" [size]="176" [stroke]="22" [active]="active()" (activeChange)="active.set($event)">
              <div class="text-center">
                <div class="num text-[22px] leading-none font-semibold text-ink">{{ money(shown() ? shown()!.under_review : v().leakage.total.under_review) }}</div>
                <div class="mt-1 text-[11px] text-slate-500">{{ shown() ? shown()!.label : pct() ? pct() + "% of RCV" : "under review" }}</div>
              </div>
            </ui-donut>
            <ul class="w-full min-w-0 flex-1 space-y-2">
              @for (c of v().leakage.by_category; track c.category; let i = $index) {
                <li class="reveal" [style.--i]="i">
                  <button
                    type="button"
                    (mouseenter)="active.set(c.category)"
                    (mouseleave)="active.set(null)"
                    (focus)="active.set(c.category)"
                    (blur)="active.set(null)"
                    (click)="tab.emit('leakage')"
                    [class]="rowCls(c.category)"
                  >
                    <span class="size-2.5 shrink-0 rounded-full" [style.background]="color(c.category)"></span>
                    <span class="min-w-0 flex-1 truncate text-slate-700">{{ c.label }}</span>
                    <span uiAmt [v]="c.under_review" strong></span>
                  </button>
                </li>
              }
            </ul>
          </div>
        } @else {
          <div class="flex items-center gap-3 py-4 text-sm text-slate-600">
            <svg lucideCircleCheck class="size-5 text-emerald-600"></svg> No open invoice variances.
          </div>
        }
        <dl class="mt-5 grid grid-cols-2 gap-x-4 gap-y-3 border-t border-line pt-4 text-[13px]">
          @for (x of stats(); track x[0]) {
            <div>
              <dt class="text-[11px] text-slate-500">{{ x[0] }}</dt>
              <dd [class]="'num mt-0.5 font-semibold ' + x[2]">{{ money(x[1], true) }}</dd>
            </div>
          }
        </dl>
      </div>
    </section>
  `,
})
export class FinSummary {
  readonly v = input.required<FinancialsViewT>();
  readonly claimId = input.required<string>();
  readonly tab = output<Tab>();
  protected readonly active = signal<string | null>(null);
  protected readonly money = money;
  protected readonly less = less;
  protected readonly color = flagColor;
  protected readonly s = computed(() => this.v().summary);
  protected readonly st = computed(() => this.v().summary.settlement);
  protected readonly pct = computed(() => this.v().summary.invoiced.under_review_pct_of_rcv);
  protected readonly pendingPay = computed(() => this.v().payment_evidence.filter((p) => p.status === "unverified"));
  protected readonly payText = computed(() => this.pendingPay().map((p) => `${p.payment_ref ?? p.filename} (${money(p.amount, true)})`).join(", "));
  protected readonly segs = computed(() =>
    this.v()
      .leakage.by_category.filter((c) => c.counts.open > 0)
      .map((c) => ({ key: c.category, label: c.label, value: Number(c.under_review), color: flagColor(c.category) })),
  );
  protected readonly shown = computed(() => {
    const a = this.active();
    return a ? this.v().leakage.by_category.find((c) => c.category === a) : null;
  });
  protected readonly stats = computed<[string, string, string][]>(() => {
    const i = this.v().summary.invoiced;
    return [
      ["Submitted", i.submitted, "text-ink"],
      ["Under review", i.under_review, "text-amber-700"],
      ["Confirmed leakage", i.confirmed_leakage, "text-ink"],
      ["Accepted", i.accepted, "text-emerald-700"],
      ["Paid", i.paid, "text-slate-700"],
      ["Dismissed", this.v().leakage.total.dismissed, "text-slate-500"],
    ];
  });
  protected rowCls(category: string) {
    return cx("flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-left text-[13px] transition-colors", this.active() === category ? "bg-slate-50" : "hover:bg-slate-50");
  }
}

/* ---------- invoices (master / detail) ---------- */

const SECONDARY_SM = btnClass("secondary", "sm");

/** <ui-fin-invoices [v]="v" [claimId]="id" [flags]="v.flags" (show)="show($event)" />  Host: display: contents (the root
 * is the empty state or the grid). `show` is React's onShow. */
@Component({
  selector: "ui-fin-invoices",
  imports: [UI, RouterLink, SourceButton, Amt, ReadMethod, FlagChip, LucideReceipt, LucideFileText, LucideCircleCheck, LucideCircleX, LucideSigma, LucideCopy],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!inv()) {
      <ui-empty title="No invoices on this claim yet">
        <svg lucideReceipt slot="icon" class="size-6"></svg>
        Upload contractor or vendor invoices; each is read line by line and checked against the estimate.
      </ui-empty>
    } @else {
      @let cur = inv()!;
      <div class="grid lg:grid-cols-12 *:min-w-0">
        <ul class="space-y-2 border-b border-line p-4 lg:col-span-4 lg:border-r lg:border-b-0">
          @for (x of v().invoices; track x.document_id; let i = $index) {
            <li class="reveal" [style.--i]="i">
              <button type="button" (click)="sel.set(x.document_id)" [attr.aria-pressed]="x.document_id === cur.document_id" [class]="itemCls(x.document_id === cur.document_id)">
                <div class="flex items-center justify-between gap-2">
                  <span class="mono-id text-[12.5px] font-semibold text-ink">{{ x.number ?? x.filename }}</span>
                  <span uiPill [tone]="status(x.status).tone" dot>{{ status(x.status).label }}</span>
                </div>
                <div class="mt-1 truncate text-[13px] text-slate-600">{{ x.vendor ?? "Vendor not read" }}</div>
                <div class="mt-2 flex items-baseline justify-between gap-2 text-xs text-slate-500">
                  <span>{{ date(x.date) }}</span>
                  <span uiAmt [v]="x.total" strong class="text-[14px]"></span>
                </div>
                @if (x.flags > 0) {
                  <div class="mt-1.5 text-[11.5px] text-amber-700">{{ x.flags }} flag{{ x.flags === 1 ? "" : "s" }} · {{ money(x.flag_amount, true) }} potential</div>
                }
              </button>
            </li>
          }
        </ul>

        @for (k of [cur.document_id]; track k) {
          <div class="anim-fade min-w-0 lg:col-span-8">
            <div class="flex flex-wrap items-start justify-between gap-3 px-5 pt-4">
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-2">
                  <h3 class="mono-id text-[15px] font-semibold text-ink">{{ cur.number ?? cur.filename }}</h3>
                  <span uiPill [tone]="status(cur.status).tone" dot>{{ status(cur.status).label }}</span>
                </div>
                <p class="mt-0.5 text-[13px] text-slate-600">
                  {{ cur.vendor ?? "Vendor not read" }} · {{ date(cur.date) }}{{ fields().get("reference")?.value ? " · Ref " + fields().get("reference")?.value : "" }}
                </p>
              </div>
              <div class="flex flex-wrap items-center gap-2">
                <ui-read-method [methods]="cur.methods" [ocr]="cur.ocr" />
                <a [routerLink]="['/claims', claimId(), 'documents', cur.document_id]" [class]="SECONDARY_SM">
                  <svg lucideFileText class="size-3.5"></svg> {{ cur.filename }}
                </a>
              </div>
            </div>

            <div class="mx-5 mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5 rounded-xl bg-surface-2 px-4 py-2.5 text-[13px] shadow-[0_0_0_1px_var(--bd)]">
              @if (cur.total_ok === true) {
                <svg lucideCircleCheck class="size-4 text-emerald-600"></svg>
              } @else if (cur.total_ok === false) {
                <svg lucideCircleX class="size-4 text-red-500"></svg>
              } @else {
                <svg lucideSigma class="size-4 text-slate-400"></svg>
              }
              <span class="text-slate-600">Lines total <span uiAmt [v]="cur.lines_total" strong></span></span>
              <span class="text-slate-600">Printed total <span uiAmt [v]="cur.total" strong></span></span>
              <span [class]="'text-xs ' + (cur.total_ok === false ? 'text-red-600' : 'text-slate-500')">
                {{ cur.total_ok === true ? "Adds up" : cur.total_ok === false ? "Does not add up" : "Not checked" }}
              </span>
              @if (fields().get("total")?.refs?.length) {
                <ui-source-button [refs]="fields().get('total')?.refs" title="Invoice total" [value]="money(cur.total, true)" btnClass="ml-auto" />
              }
            </div>

            @if (cur.duplicate; as dup) {
              <div class="mx-5 mt-3 flex items-start gap-2.5 rounded-xl bg-sky-50 px-4 py-3 text-[13px] text-sky-900 ring-1 ring-sky-200">
                <svg lucideCopy class="mt-0.5 size-4 shrink-0"></svg>
                <span>May duplicate <b class="mono-id">{{ dup.of }}</b> ({{ dup.match }}). Review it under Leakage &amp; exceptions.</span>
              </div>
            }

            <div class="mt-3 overflow-x-auto">
              <table class="tbl tbl-hover w-full">
                <thead>
                  <tr>
                    <th class="w-10">#</th>
                    <th>Description</th>
                    <th class="text-right">Qty</th>
                    <th>Unit</th>
                    <th class="text-right">Unit price</th>
                    <th class="text-right">Total</th>
                    <th class="text-right">Flag</th>
                    <th class="w-12"></th>
                  </tr>
                </thead>
                <tbody>
                  @for (l of cur.lines; track l.output_id; let i = $index) {
                    @let fl = flagsOf(cur.document_id, l.row);
                    <tr [class]="rowCls(fl)" [style.--i]="min(i, 14)">
                      <td class="num text-xs text-slate-400">{{ l.row }}</td>
                      <td class="min-w-[220px] text-ink">
                        {{ l.description ?? "—" }}@if (l.arith_ok === false) {
                          <span class="ml-2 text-[11px] text-red-600">qty × price ≠ total</span>
                        }
                      </td>
                      <td class="num text-right">{{ qty(l.qty) }}</td>
                      <td class="whitespace-nowrap text-slate-500">{{ l.unit ?? "—" }}</td>
                      <td class="text-right"><span uiAmt [v]="l.unit_price"></span></td>
                      <td class="text-right"><span uiAmt [v]="l.total" strong></span></td>
                      <td class="text-right">
                        @if (fl.length) {
                          <div class="flex flex-wrap justify-end gap-1">
                            @for (f of fl; track f.category) {
                              @if (f.category === "total") {
                                <span uiPill tone="red">{{ TOTAL.short }}</span>
                              } @else {
                                <ui-flag-chip [category]="$any(f.category)" [onClick]="pick(f)" [chipClass]="open(f) ? '' : 'opacity-60'" />
                              }
                            }
                          </div>
                        } @else {
                          <span class="text-slate-300">—</span>
                        }
                      </td>
                      <td class="text-right">
                        <ui-source-button [refs]="l.refs" [documentId]="l.document_id" [title]="(cur.number ?? '') + ' line ' + l.row + ': ' + (l.description ?? '')" [value]="money(l.total, true)" />
                      </td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
        }
      </div>
    }
  `,
})
export class FinInvoices {
  readonly v = input.required<FinancialsViewT>();
  readonly claimId = input.required<string>();
  readonly flags = input.required<FinFlagT[]>();
  readonly show = output<FinFlagT>();
  protected readonly sel = signal("");
  protected readonly money = money;
  protected readonly date = date;
  protected readonly qty = qty;
  protected readonly open = open;
  protected readonly TOTAL = TOTAL;
  protected readonly SECONDARY_SM = SECONDARY_SM;
  protected readonly min = Math.min;
  protected readonly inv = computed(() => this.v().invoices.find((x) => x.document_id === this.sel()) ?? this.v().invoices[0]);
  protected readonly fields = computed(() => new Map((this.inv()?.fields ?? []).map((f) => [f.name, f])));
  private readonly byRow = computed(() => {
    const m = new Map<string, FinFlagT[]>();
    for (const f of this.flags()) if (f.row !== null) m.set(`${f.document_id}:${f.row}`, [...(m.get(`${f.document_id}:${f.row}`) ?? []), f]);
    return m;
  });
  private readonly handlers = new WeakMap<FinFlagT, () => void>();
  protected status(s: string) {
    return INVOICE_STATUS[s as keyof typeof INVOICE_STATUS];
  }
  protected flagsOf(documentId: string, row: number): FinFlagT[] {
    return this.byRow().get(`${documentId}:${row}`) ?? [];
  }
  protected pick(f: FinFlagT): () => void {
    let h = this.handlers.get(f);
    if (!h) this.handlers.set(f, (h = () => this.show.emit(f)));
    return h;
  }
  protected itemCls(on: boolean) {
    return cx(
      "press w-full rounded-xl px-3.5 py-3 text-left ring-1 transition-[box-shadow,background-color]",
      on ? "bg-accent-soft/60 ring-accent/35" : "bg-surface ring-line hover:bg-surface-2",
    );
  }
  protected rowCls(fl: FinFlagT[]) {
    return cx("reveal", fl.some(open) && "bg-amber-50/40");
  }
}

/* ---------- invoice vs estimate ---------- */

type ReconFilter = "all" | "issues" | "match";

/** <ui-fin-recon [rows]="v.reconciliation" [estimateLabel]="v.estimate_label" />  Host: display: contents. */
@Component({
  selector: "ui-fin-recon",
  imports: [UI, Amt, SourceButton, LucideGitCompareArrows],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!rows().length) {
      <ui-empty title="Nothing to compare yet">
        <svg lucideGitCompareArrows slot="icon" class="size-6"></svg>
        Invoice lines are matched to the estimate once both have been read.
      </ui-empty>
    } @else {
      <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
        <p class="text-xs text-slate-500">Each invoice line is matched to a line of estimate {{ estimateLabel() ?? "—" }} by description, then quantity and unit price are compared.</p>
        <div uiTabs variant="segment" [value]="filter()" (valueChange)="filter.set($any($event))" [tabs]="tabs()"></div>
      </div>
      <div class="overflow-x-auto">
        <table class="tbl tbl-hover w-full">
          <thead>
            <tr>
              <th>Invoice</th>
              <th>Invoice line</th>
              <th class="text-right">Billed</th>
              <th>Estimate line</th>
              <th class="text-right">Estimate</th>
              <th>Result</th>
              <th class="w-12"></th>
            </tr>
          </thead>
          <tbody>
            @for (r of shown(); track $index; let i = $index) {
              @let st = status(r.status);
              <tr [class]="rowCls(r.status)" [style.--i]="min(i, 14)">
                <td><span class="mono-id text-[12px] text-slate-600">{{ r.invoice ?? "—" }}</span></td>
                <td class="min-w-[220px]">
                  <div class="text-ink">{{ r.line.description ?? "—" }}</div>
                  @if (r.line.qty !== null) {
                    <div class="num text-[11.5px] text-slate-500">{{ qty(r.line.qty) }} {{ r.line.unit }} × {{ money(r.line.unit_price, true) }}</div>
                  }
                </td>
                <td class="text-right"><span uiAmt [v]="r.line.total" strong></span></td>
                <td class="min-w-[200px]">
                  @if (r.estimate; as est) {
                    <div class="flex items-start gap-2">
                      @if (est.code) {
                        <span class="mono-id mt-px rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{{ est.code }}</span>
                      }
                      <div>
                        <div class="text-slate-700">{{ est.description }}</div>
                        @if (est.qty !== undefined && est.qty !== null) {
                          <div class="num text-[11.5px] text-slate-500">{{ qty(est.qty) }} {{ est.unit }} × {{ money(est.unit_price, true) }}</div>
                        }
                      </div>
                    </div>
                  } @else {
                    <span class="text-xs text-slate-400">No matching estimate line</span>
                  }
                </td>
                <td class="text-right">
                  @if (r.estimate) {
                    <span uiAmt [v]="r.estimate.total"></span>
                  } @else {
                    <span class="text-slate-300">—</span>
                  }
                </td>
                <td>
                  <div class="flex flex-wrap items-center gap-1">
                    <span uiPill [tone]="st.tone" dot>{{ st.label }}</span>
                    @for (k of r.variance ?? []; track k) {
                      <span class="chip text-[11px]">{{ k === "quantity" ? "Quantity" : k === "price" ? "Unit price" : k }}</span>
                    }
                  </div>
                </td>
                <td class="text-right">
                  <ui-source-button [refs]="r.line.refs" [documentId]="r.document_id" [title]="(r.invoice ?? '') + ': ' + (r.line.description ?? '')" [value]="money(r.line.total, true)" />
                </td>
              </tr>
            }
          </tbody>
        </table>
        @if (!shown().length) {
          <p class="py-10 text-center text-sm text-slate-500">Nothing here.</p>
        }
      </div>
    }
  `,
})
export class FinRecon {
  readonly rows = input.required<ReconRowT[]>();
  readonly estimateLabel = input.required<string | null>();
  protected readonly filter = signal<ReconFilter>("issues");
  protected readonly money = money;
  protected readonly qty = qty;
  protected readonly min = Math.min;
  private readonly issues = computed(() => this.rows().filter((r) => r.status !== "match"));
  protected readonly shown = computed(() =>
    this.filter() === "all" ? this.rows() : this.filter() === "match" ? this.rows().filter((r) => r.status === "match") : this.issues(),
  );
  protected readonly tabs = computed(() => [
    { key: "issues", label: "Needs a look", count: this.issues().length, tone: this.issues().length ? ("amber" as const) : undefined },
    { key: "match", label: "Matches", count: this.rows().length - this.issues().length },
    { key: "all", label: "All", count: this.rows().length },
  ]);
  protected status(s: string) {
    return RECON[s as keyof typeof RECON];
  }
  protected rowCls(status: string) {
    return cx("reveal", status !== "match" && "bg-amber-50/30");
  }
}

/* ---------- leakage & exceptions ---------- */

export const flagKey = (f: FinFlagT) => `fin-${f.category}-${f.document_id}-${f.row ?? "doc"}`;

/** <li uiFinFlagCard [f]="f" [claimId]="id" [canAct]="a" [lit]="l" [i]="i" [anchor]="true" [onCompare]="fn"></li> */
@Component({
  selector: "li[uiFinFlagCard]",
  imports: [UI, RouterLink, SourceButton, FlagChip, FindingActions, PrintedMark, LucideGitCompareArrows, LucideFileText],
  host: { "[class]": "cls()", "[attr.id]": "anchor() ? key() : null", "[style.--i]": "ix()" },
  template: `
    <div class="flex flex-wrap items-start gap-x-4 gap-y-3">
      <span aria-hidden="true" [class]="markCls()"></span>
      <div class="min-w-[240px] flex-1">
        <div class="flex flex-wrap items-center gap-2">
          @if (f().category === "total") {
            <span class="chip gap-1.5">
              <span aria-hidden="true" class="size-1.5 rounded-[1.5px] bg-danger"></span>
              {{ TOTAL.short }}
            </span>
          } @else {
            <ui-flag-chip [category]="$any(f().category)" />
          }
          @if (f().invoice) {
            <span class="mono-id rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">{{ f().invoice }}</span>
          }
          @if (f().estimate_code) {
            <span class="mono-id text-[11px] text-fg-3">estimate {{ f().estimate_code }}</span>
          }
        </div>
        <p [class]="titleCls()">{{ f().title }}</p>
        <p class="mt-0.5 text-[13px] text-pretty text-fg-2">{{ f().detail }}</p>
        <div class="mt-2.5 flex flex-wrap items-center gap-2 text-xs">
          @if (f().compare && onCompare()) {
            <button
              type="button"
              (click)="onCompare()!(f())"
              title="The charge beside what it is checked against, on their pages, with the math"
              class="press inline-flex items-center gap-1.5 rounded-md bg-accent-soft px-2 py-1 text-[12px] font-medium text-accent transition-[filter] hover:brightness-95 focus-visible:outline-2 focus-visible:outline-accent"
            >
              <svg lucideGitCompareArrows class="size-3.5" aria-hidden="true"></svg> Compare sources
            </button>
          } @else {
            <ui-source-button [refs]="f().refs" [documentId]="f().document_id" [title]="f().title" [value]="money(f().amount, true)" label="Sources" />
          }
          @if (f().other && f().other_document_id) {
            <a [routerLink]="['/claims', claimId(), 'documents', f().other_document_id]" class="chip transition-colors hover:text-fg">
              <svg lucideFileText class="size-3" aria-hidden="true"></svg> {{ f().other }}
            </a>
          }
        </div>
        @if (f().finding?.disposition; as d) {
          <p class="mt-2 text-xs text-fg-3">{{ decidedText() }} by {{ d.by }}{{ quoted(d.reason) }}{{ d.amount ? " · " + money(d.amount, true) : "" }}</p>
        }
        @if (f().finding && canAct()) {
          <ui-finding-actions [f]="f().finding!" [claimId]="claimId()" />
        }
      </div>
      <div class="ml-auto shrink-0 text-right">
        <div [class]="amtCls()">{{ money(f().amount, true) }}</div>
        <div class="mt-1 text-[11px] text-fg-3">{{ f().finding?.status === "confirmed" ? "Confirmed leakage" : "Potential leakage" }}</div>
        @if (f().amount_printed === false) {
          <ui-printed-mark [printed]="false" compact markClass="mt-1.5" />
        }
        @if (f().finding; as fd) {
          @if (fd.status !== "open" && fd.status !== "confirmed") {
            <div class="mt-2"><span uiPill [status]="fd.status"></span></div>
          }
        }
      </div>
    </div>
  `,
})
export class FinFlagCard {
  readonly f = input.required<FinFlagT>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  readonly lit = input.required<boolean>();
  readonly i = input.required<number>();
  readonly anchor = input(true);
  readonly onCompare = input<((f: FinFlagT) => void) | undefined>();
  protected readonly money = money;
  protected readonly quoted = quoted;
  protected readonly TOTAL = TOTAL;
  protected readonly key = computed(() => flagKey(this.f()));
  protected readonly ix = computed(() => Math.min(this.i(), 8));
  private readonly isOpen = computed(() => open(this.f()));
  protected readonly cls = computed(() => cx("reveal block scroll-mt-12 px-5 py-4 transition-colors duration-700 sm:px-6", this.lit() && "bg-accent-soft/70"));
  protected readonly markCls = computed(() =>
    cx("mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px]", !this.isOpen() ? "bg-line-2" : this.f().category === "total" ? "bg-danger" : "bg-warn"),
  );
  protected readonly titleCls = computed(() => cx("mt-1.5 font-medium text-pretty", this.isOpen() ? "text-fg" : "text-fg-2"));
  protected readonly amtCls = computed(() => cx("num text-xl leading-none font-semibold", this.isOpen() ? "text-fg" : "text-fg-3"));
  protected readonly decidedText = computed(() => {
    const st = this.f().finding?.status;
    return st === "confirmed" ? "Confirmed" : st === "evidence_requested" ? "Evidence requested" : "Closed";
  });
}

/** <ui-fin-leakage [v]="v" [flags]="v.flags" [claimId]="id" [canAct]="a" [lit]="lit" [onCompare]="fn" /> */
@Component({
  selector: "ui-fin-leakage",
  imports: [UI, FinFlagCard, FindingList, LucideBadgeCheck],
  host: { class: "block", "[attr.title]": "null" },
  template: `
    @if (sorted().length) {
      <ul class="divide-y divide-line">
        @for (f of sorted(); track key(f); let i = $index) {
          <li uiFinFlagCard [f]="f" [claimId]="claimId()" [canAct]="canAct()" [lit]="lit() === key(f)" [i]="i" [onCompare]="onCompare()"></li>
        }
      </ul>
    } @else {
      <ui-empty title="No invoice variances">
        <svg lucideBadgeCheck slot="icon" class="size-6"></svg>
        Every invoice line matches the estimate, and no charge repeats another.
      </ui-empty>
    }
    @if (other().length > 0) {
      <section class="border-t border-line p-5">
        <h3 class="text-[13px] font-semibold text-fg">Other exceptions</h3>
        <div class="mt-2"><ui-finding-list [findings]="other()" [claimId]="claimId()" [canAct]="canAct()" /></div>
      </section>
    }
  `,
})
export class FinLeakage {
  readonly v = input.required<FinancialsViewT>();
  readonly flags = input.required<FinFlagT[]>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  readonly lit = input.required<string | null>();
  readonly onCompare = input<((f: FinFlagT) => void) | undefined>();
  protected readonly key = flagKey;
  protected readonly other = computed(() => {
    const ids = new Set(this.flags().map((f) => f.finding?.id).filter(Boolean));
    return this.v().findings.filter((f) => !ids.has(f.id));
  });
  protected readonly sorted = computed(() => [...this.flags()].sort((a, b) => Number(open(b)) - Number(open(a))));
}

/* ---------- leak-v1 helpers ---------- */

const SHOW = 5; // flags of a group listed before "Show all"
const chargeName = (f: FinFlagT) => f.compare?.left.lines[0]?.name ?? f.title.replace(/: not in the estimate$/, "");

/* ---------- the calm review list (1 Dec 2026) ---------- */

/** What every flag of a kind is checked against, said once in its group's header (AC-037: each open row still shows
 *  its own sources, values and amount). */
export function sharedFor(category: string, estimateLabel: string | null): string | undefined {
  if (category === "price" || category === "quantity") return `Each charge against the estimate${estimateLabel ? ` ${estimateLabel}` : ""}`;
  if (category === "duplicate") return "Each charge against the other invoice lines";
  if (category === "out_of_scope") return "No line of the estimate matches these charges";
  if (category === "total") return "The lines of each invoice against its printed total";
  return undefined;
}

/** <button uiCompareButton [f]="f" [onCompare]="fn"></button> */
@Component({
  selector: "button[uiCompareButton]",
  imports: [LucideGitCompareArrows],
  host: {
    type: "button",
    title: "The charge beside what it is checked against, on their pages, with the math",
    class: "press inline-flex items-center gap-1.5 rounded-md bg-accent-soft px-2 py-1 text-[12px] font-medium text-accent transition-[filter] hover:brightness-95 focus-visible:outline-2 focus-visible:outline-accent max-md:hit-44",
    "(click)": "onCompare()?.(f())",
  },
  template: `<svg lucideGitCompareArrows class="size-3.5" aria-hidden="true"></svg> Compare sources`,
})
export class CompareButton {
  readonly f = input.required<FinFlagT>();
  readonly onCompare = input<((f: FinFlagT) => void) | undefined>();
}

/** An open flag's proof: what was found, and its two sources side by side one click away.
 * { component: FlagProof, inputs: { f, onCompare, claimId } } */
@Component({
  selector: "ui-flag-proof",
  imports: [RouterLink, SourceButton, CompareButton, PrintedMark, LucideFileText],
  host: { class: "block space-y-2", "[attr.title]": "null" },
  template: `
    <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{{ f().detail }}</p>
    <div class="flex flex-wrap items-center gap-2 text-xs">
      @if (f().compare) {
        <button uiCompareButton [f]="f()" [onCompare]="onCompare()"></button>
      } @else {
        <ui-source-button [refs]="f().refs" [documentId]="f().document_id" [title]="f().title" [value]="money(f().amount, true)" label="Sources" />
      }
      @if (f().other && f().other_document_id) {
        <a [routerLink]="['/claims', claimId(), 'documents', f().other_document_id]" class="chip transition-colors hover:text-fg">
          <svg lucideFileText class="size-3" aria-hidden="true"></svg> {{ f().other }}
        </a>
      }
      @if (f().amount_printed === false) {
        <ui-printed-mark [printed]="false" compact />
      }
    </div>
  `,
})
export class FlagProof {
  readonly f = input.required<FinFlagT>();
  readonly claimId = input.required<string>();
  readonly onCompare = input<((f: FinFlagT) => void) | undefined>();
  protected readonly money = money;
}

/** "How this was found" of a flag. { component: FlagHow, inputs: { f } }  Host: display: contents. */
@Component({
  selector: "ui-flag-how",
  imports: [FindingHow],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (f().finding; as fd) {
      <ui-finding-how [f]="fd" />
    }
    <p>Potential leakage: it is not savings until a reviewer accepts it. Once accepted it counts as confirmed leakage.</p>
  `,
})
export class FlagHow {
  readonly f = input.required<FinFlagT>();
}

const rowFinding = (fd: FindingT, amount?: string | null) => ({
  id: fd.id,
  title: fd.title,
  status: fd.status,
  amount: fd.amount ?? amount ?? null,
  category: fd.category,
  code: fd.code,
});

/** One flag, one line: the charge, its invoice and what is off, the potential leakage. */
export function flagRow(f: FinFlagT, onCompare: (f: FinFlagT) => void, claimId: string): ReviewRowVM {
  const fd = f.finding;
  const many = f.category === "out_of_scope" && f.group && f.group.lines > 1;
  return {
    key: fd?.id ?? flagKey(f),
    tone: f.category === "total" ? "danger" : "warn",
    name: f.category === "total" ? `Invoice ${f.invoice ?? ""}`.trim() : many ? `${plural(f.group!.lines, "charge")} on ${f.invoice ?? "one invoice"}` : chargeName(f),
    full: f.title,
    reason: [f.category !== "total" && f.invoice && !many ? f.invoice : null, firstSentence(f.detail)].filter(Boolean).join(" · "),
    amount: many ? f.group!.amount : f.amount,
    open: open(f),
    finding: fd ? rowFinding(fd, f.amount) : undefined,
    // no "Accept and deduct" on an invoice: its accept is what confirms the leakage, and the settlement deducts
    // estimate findings only (review.settlesFromEstimate)
    deduct: false,
    decision: fd ? decisionOf(fd) : undefined,
    panel: { component: FlagProof, inputs: { f, onCompare, claimId } },
    how: { component: FlagHow, inputs: { f } },
  };
}

/** <ui-charge-list [items]="items" [onCompare]="fn" /> */
@Component({
  selector: "ui-charge-list",
  imports: [PrintedMark, LucideGitCompareArrows],
  host: { class: "block", "[attr.title]": "null" },
  template: `
    <ul class="divide-y divide-line overflow-hidden rounded-xl bg-surface ring-1 ring-line">
      @for (f of shown(); track key(f)) {
        <li class="flex items-center gap-2.5 px-3 py-2">
          <span class="min-w-0 flex-1 truncate text-[13px] text-fg" [attr.title]="f.title">{{ name(f) }}</span>
          @if (f.amount_printed === false) {
            <ui-printed-mark [printed]="false" compact markClass="max-sm:hidden" />
          }
          <span class="num shrink-0 text-[13px] text-fg">{{ money(f.amount, true) }}</span>
          @if (f.compare) {
            <button
              type="button"
              (click)="onCompare()?.(f)"
              class="press inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-1 text-[12px] font-medium text-accent hover:bg-accent-soft max-md:hit-44"
              title="Compare with the nearest estimate lines"
            >
              <svg lucideGitCompareArrows class="size-3.5" aria-hidden="true"></svg>
              <span class="max-sm:sr-only">Compare</span>
            </button>
          }
        </li>
      }
    </ul>
    @if (items().length > SHOW) {
      <button type="button" class="link mt-2 text-[12.5px]" (click)="all.set(!all())">{{ all() ? "Show fewer" : "Show all " + items().length + " charges" }}</button>
    }
  `,
})
export class ChargeList {
  readonly items = input.required<FinFlagT[]>();
  readonly onCompare = input<((f: FinFlagT) => void) | undefined>();
  protected readonly all = signal(false);
  protected readonly money = money;
  protected readonly SHOW = SHOW;
  protected readonly key = flagKey;
  protected readonly name = chargeName;
  protected readonly shown = computed(() => (this.all() ? this.items() : this.items().slice(0, SHOW)));
}

/** The panel of a charges-not-in-the-estimate row: one decision covers them all. */
@Component({
  selector: "ui-scope-panel",
  imports: [ChargeList],
  host: { class: "block space-y-2", "[attr.title]": "null" },
  template: `
    <p class="text-[13px] text-pretty text-fg-2">
      One decision covers {{ items().length === 1 ? "it" : "all " + items().length }}.
      @if (unprintedItems() > 0) {
        {{ " " + money(unprinted(), true) }} of it is the model's reading: not printed on the invoice.
      }
    </p>
    <ui-charge-list [items]="items()" [onCompare]="onCompare()" />
  `,
})
export class ScopePanel {
  readonly items = input.required<FinFlagT[]>();
  readonly unprinted = input.required<string>();
  readonly unprintedItems = input.required<number>();
  readonly onCompare = input<((f: FinFlagT) => void) | undefined>();
  protected readonly money = money;
}

/** The charges of one invoice that match no estimate line: one finding, one decision, each charge in its panel. */
export function scopeRow(s: NonNullable<LeakGroupT["findings"]>[number], flags: FinFlagT[], onCompare: (f: FinFlagT) => void): ReviewRowVM {
  const items = s.items.map((i) => flags[i]);
  const fd = items[0]?.finding;
  const n = items.length;
  return {
    key: fd?.id ?? s.key,
    tone: "warn",
    name: n === 1 ? chargeName(items[0]) : `${plural(n, "charge")} on ${s.invoice ?? "one invoice"}`,
    full: n === 1 ? items[0].title : undefined,
    reason: n === 1 ? (s.invoice ?? undefined) : items.slice(0, 3).map(chargeName).join(", ") + (n > 3 ? ", …" : ""),
    amount: s.amount,
    open: true,
    finding: fd ? rowFinding(fd, s.amount) : undefined,
    deduct: false, // as flagRow: the accept confirms the leakage
    panel: { component: ScopePanel, inputs: { items, unprinted: s.unprinted, unprintedItems: s.unprinted_items, onCompare } },
    how: items[0] ? { component: FlagHow, inputs: { f: items[0] } } : undefined,
  };
}

/** The name of a payment row: "Payment <ref>". { component: PayName, inputs: { ref } } */
@Component({
  selector: "ui-pay-name",
  host: { class: "contents", "[attr.title]": "null" },
  template: `Payment <span class="mono-id">{{ ref() }}</span>`,
})
export class PayName {
  readonly ref = input.required<string>();
}

/** The panel of a payment to verify. { component: PayPanel, inputs: { p } } */
@Component({
  selector: "ui-pay-panel",
  imports: [SourceButton],
  host: { class: "flex flex-wrap items-center gap-2 text-[13px] text-fg-2", "[attr.title]": "null" },
  template: `
    <span>It is on file, so it is not deducted until a person checks it against the record.</span>
    <ui-source-button [refs]="p().refs" [documentId]="p().document_id" title="Payment record" [value]="money(p().amount, true)" />
  `,
})
export class PayPanel {
  readonly p = input.required<PaymentEvidenceT>();
  protected readonly money = money;
}

/** The Supporting review list: payments to verify, then the leakage groups the server built (largest first), then the
 *  page's own groups (expert invoices), then the other checks of the stage. Decided items fold into each group.
 *  (React's version took no claim id; the proof panels link to the claim's documents, so it is passed in.) */
export function financialGroups(
  v: FinancialsViewT,
  onCompare: (f: FinFlagT) => void,
  onVerify: (p: PaymentEvidenceT) => void,
  extra: ReviewGroupVM[],
  claimId: string,
  exclude?: Set<string>,
): ReviewGroupVM[] {
  const nd = v.needs;
  const flagged = new Set(v.flags.map((f) => f.finding?.id).filter(Boolean));
  // payments on file: verifying one is its "accept"; its finding keeps the other decisions
  const payFinding = (p: PaymentEvidenceT) =>
    v.findings.find((f) => f.code === "FIN.payment_unverified" && f.refs.some((r) => r.document_id === p.document_id));
  const payIds = new Set(v.findings.filter((f) => f.code === "FIN.payment_unverified").map((f) => f.id));
  const pay: ReviewGroupVM = {
    key: "payments",
    label: "Payments on file to verify",
    shared: "Not deducted until a person checks each against the payment record",
    rows: [
      // open while its finding is (a person may reject or waive the finding without verifying; it then folds away)
      ...v.payment_evidence
        .filter((p) => p.status === "unverified" && isOpenFinding(payFinding(p)?.status ?? "open"))
        .map((p): ReviewRowVM => {
          const pf = payFinding(p);
          return {
            key: pf?.id ?? `pay-${p.document_id}`,
            tone: "warn",
            name: { component: PayName, inputs: { ref: p.payment_ref ?? p.filename } },
            full: `Payment ${p.payment_ref ?? p.filename}`,
            reason: [p.sender, date(p.date)].filter(Boolean).join(" · ") || "Not verified",
            amount: p.amount,
            open: true,
            finding: pf ? rowFinding(pf) : undefined,
            own: { accept: () => onVerify(p), acceptLabel: "Verify payment" },
            panel: { component: PayPanel, inputs: { p } },
            how: pf ? { component: FindingHow, inputs: { f: pf } } : undefined,
          };
        }),
      ...v.findings.filter((f) => payIds.has(f.id) && !isOpenFinding(f.status) && byPerson(f)).map((f) => genericRow(f)),
    ],
  };

  const leak = new Map<string, ReviewGroupVM>();
  // a group keeps the server's name (api/settlement.py LEAK_GROUP) once every row in it is decided, not the rule's name
  const groupOf = (category: string, label: string, total?: string | null) => {
    const key = `leak-${category}`;
    if (!leak.has(key))
      leak.set(key, { key, label: LEAK_NAME[category] ?? label, total, totalNote: total ? "potential" : undefined, shared: sharedFor(category, v.estimate_label), rows: [], bulk: true });
    return leak.get(key)!;
  };
  if (nd)
    for (const g of nd.groups) {
      const grp = groupOf(g.category, g.label, g.category === "total" ? null : g.amount);
      if (g.unprinted_items > 0) grp.shared = `${grp.shared ?? ""}. ${money(g.unprinted, true)} of it is the model's reading: not printed on the invoice.`;
      grp.rows.push(
        ...(g.category === "out_of_scope" && g.findings
          ? g.findings.map((s) => scopeRow(s, v.flags, onCompare))
          : g.items.map((i) => flagRow(v.flags[i], onCompare, claimId))),
      );
    }
  else for (const f of v.flags.filter(open)) groupOf(f.category, f.category === "total" ? TOTAL.label : f.category_label).rows.push(flagRow(f, onCompare, claimId));
  // decided flags, one row per finding (the charges of an invoice that match no estimate line share one)
  const seen = new Set<string>();
  for (const f of v.flags.filter((x) => !open(x) && (!x.finding || byPerson(x.finding)))) {
    const id = f.finding?.id ?? flagKey(f);
    if (seen.has(id)) continue;
    seen.add(id);
    groupOf(f.category, f.category === "total" ? TOTAL.label : f.category_label).rows.push(flagRow(f, onCompare, claimId));
  }

  // the stage's other checks (standards, invoice checks without a flag): grouped by family
  const other = new Map<string, ReviewGroupVM>();
  for (const f of v.findings) {
    if (flagged.has(f.id) || payIds.has(f.id) || exclude?.has(f.id) || !(isOpenFinding(f.status) || byPerson(f))) continue;
    const std = f.code?.startsWith("STD.");
    const key = std ? "standards" : "other";
    if (!other.has(key))
      other.set(key, {
        key,
        label: std ? "Industry standards checks" : "Other checks",
        shared: std ? "Evidence the industry standards expect for this kind of loss" : undefined,
        rows: [],
      });
    other.get(key)!.rows.push(genericRow(f));
  }
  return [pay, ...leak.values(), ...extra, ...other.values()];
}

/* ---------- payments ---------- */

/** A payment amount as typed, without commas, spaces, a dollar sign, leading or trailing zeros: for comparing two. */
export const norm = (s: string) =>
  s
    .replace(/[,\s$]/g, "")
    .replace(/^0+(?=\d)/, "")
    .replace(/(\.\d*?)0+$/, "$1")
    .replace(/\.$/, "");

/** <ui-verify-payment [ev]="verify()" [claimId]="id" (close)="verify.set(null)" />  The modal floats in an overlay. */
@Component({
  selector: "ui-verify-payment",
  imports: [UI, SourceButton, LucideHandCoins, LucideBadgeCheck, LucideBanknote],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="!!ev()" title="Verify a prior payment" (close)="close.emit()">
      <svg lucideHandCoins slot="icon" class="size-5"></svg>
      <ng-container slot="footer">
        <button uiButton variant="ghost" (click)="close.emit()">Cancel</button>
        <button uiButton variant="primary" [disabled]="!ok()" [loading]="m.isPending()" (click)="m.mutate()"><svg lucideBadgeCheck class="size-4"></svg> Verify payment</button>
      </ng-container>
      @if (ev(); as ev) {
        <div class="space-y-4">
          <div class="flex items-start gap-3 rounded-xl bg-slate-50 px-4 py-3 text-[13px] ring-1 ring-slate-200/80">
            <svg lucideBanknote class="mt-0.5 size-4 shrink-0 text-slate-500"></svg>
            <div class="min-w-0 flex-1 text-slate-600">
              Read from <b class="text-ink">{{ ev.filename }}</b
              >: {{ money(ev.amount, true) }}{{ ev.sender ? " from " + ev.sender : "" }}{{ ev.date ? " on " + date(ev.date) : "" }}, reference
              {{ ev.payment_ref ?? "not read" }}. Check it against the payment ledger before it is deducted.
            </div>
            <ui-source-button [refs]="ev.refs" [documentId]="ev.document_id" title="Payment record" [value]="money(ev.amount, true)" />
          </div>
          <div class="grid gap-4 sm:grid-cols-2">
            <ui-field label="Payment reference" hint="As shown in the payment ledger">
              <input class="input mono-id" [value]="ref()" (input)="ref.set($any($event.target).value)" placeholder="e.g. PAY-77105" />
            </ui-field>
            <ui-field label="Amount" required [hint]="differs() ? 'Differs from the document: explain why in the note' : 'As read from the document'">
              <input class="input num" inputmode="decimal" [value]="amount()" (input)="amount.set($any($event.target).value)" />
            </ui-field>
            <ui-field label="Paid on">
              <input class="input" type="date" [value]="paidOn()" [attr.max]="today" (input)="paidOn.set($any($event.target).value)" />
            </ui-field>
          </div>
          <ui-field label="How did you verify it?" required [hint]="'At least ' + minNote() + ' characters. Stored in the audit trail.'">
            <textarea
              class="input min-h-[84px] py-2"
              [value]="note()"
              (input)="note.set($any($event.target).value)"
              placeholder="e.g. Matched to the carrier payment ledger, cleared 20 Mar"
            ></textarea>
          </ui-field>
        </div>
      }
    </ui-modal>
  `,
})
export class VerifyPayment {
  readonly ev = input.required<PaymentEvidenceT | null>();
  readonly claimId = input.required<string>();
  readonly close = output<void>();
  private readonly refresh = injectRefreshClaim(() => this.claimId());
  protected readonly ref = signal("");
  protected readonly amount = signal("");
  protected readonly paidOn = signal("");
  protected readonly note = signal("");
  private seen: string | null = null;
  protected readonly money = money;
  protected readonly date = date;
  protected readonly today = todayIso();
  protected readonly differs = computed(() => {
    const ev = this.ev();
    return !!ev && norm(this.amount()) !== norm(ev.amount);
  });
  protected readonly minNote = computed(() => (this.differs() ? 15 : 5));
  protected readonly ok = computed(() => !!this.ev() && /^\d+(\.\d{1,2})?$/.test(this.amount().replace(/[,\s$]/g, "")) && this.note().trim().length >= this.minNote());
  protected readonly m = injectMutation(() => ({
    mutationFn: () =>
      api.post(`/api/claims/${this.claimId()}/payments/verify`, {
        document_id: this.ev()?.document_id,
        amount: this.amount().replace(/[,\s$]/g, ""),
        payment_ref: this.ref().trim() || null,
        paid_on: this.paidOn() || null,
        note: this.note().trim(),
      }),
    onSuccess: () => {
      this.refresh();
      toast("Payment verified. It is now deducted as a prior payment.");
      this.close.emit();
    },
    onError: (e: unknown) => toast(errText(e), "error"),
  }));

  constructor() {
    // a new payment to verify starts the form again from what was read
    effect(() => {
      const ev = this.ev();
      if (ev && untracked(() => this.seen) !== ev.document_id) {
        this.seen = ev.document_id;
        untracked(() => {
          this.ref.set(ev.payment_ref ?? "");
          this.amount.set(ev.amount);
          this.paidOn.set(ev.date ?? "");
          this.note.set("");
        });
      }
    });
  }
}

/** <ui-fin-payments [v]="v" [claimId]="id" [canAct]="a" />  Host: the grid. */
@Component({
  selector: "ui-fin-payments",
  imports: [UI, Amt, SourceButton, VerifyPayment, LucideBadgeCheck],
  host: { class: "grid gap-5 p-5 lg:grid-cols-2", "[attr.title]": "null" },
  template: `
    <section>
      <h3 class="font-semibold text-fg">Payment records in the file</h3>
      <p class="mt-0.5 text-xs text-slate-500">Read from correspondence. A person verifies each one before it is deducted.</p>
      @if (v().payment_evidence.length) {
        <ul class="mt-3 space-y-2.5">
          @for (p of v().payment_evidence; track p.document_id; let i = $index) {
            <li class="reveal rounded-xl bg-surface px-4 py-3.5 shadow-[0_0_0_1px_var(--bd)]" [style.--i]="i">
              <div class="flex flex-wrap items-center gap-2">
                <span class="mono-id text-[13px] font-semibold text-ink">{{ p.payment_ref ?? "No reference read" }}</span>
                <span uiPill [status]="p.status" [label]="p.status === 'unverified' ? 'Not verified' : p.status === 'verified' ? 'Verified' : null" dot></span>
                <span class="ml-auto"><span uiAmt [v]="p.amount" strong class="text-[15px]"></span></span>
              </div>
              <div class="mt-1 text-[13px] text-slate-600">{{ p.sender ?? "Sender not read" }} · {{ date(p.date) }} · <span class="text-slate-500">{{ p.filename }}</span></div>
              <div class="mt-2.5 flex flex-wrap items-center gap-2">
                <ui-source-button [refs]="p.refs" [documentId]="p.document_id" title="Payment record" [value]="money(p.amount, true)" label="Show on page" />
                @if (p.status === "unverified" && canAct()) {
                  <button uiButton size="sm" variant="primary" class="ml-auto" (click)="verify.set(p)"><svg lucideBadgeCheck class="size-4"></svg> Verify payment</button>
                }
              </div>
            </li>
          }
        </ul>
      } @else {
        <p class="mt-3 rounded-xl bg-slate-50 px-4 py-6 text-center text-sm text-slate-500 ring-1 ring-slate-200/70">No payment records were found in the file.</p>
      }
    </section>
    <section>
      <h3 class="font-semibold text-fg">Verified prior payments</h3>
      <p class="mt-0.5 text-xs text-slate-500">Deducted in the settlement calculation.</p>
      @if (v().prior_payments.length) {
        <ul class="mt-3 overflow-hidden rounded-xl bg-surface shadow-[0_0_0_1px_var(--bd)]">
          @for (p of v().prior_payments; track p.id; let i = $index) {
            <li [class]="priorCls(i)" [style.--i]="i">
              <div class="flex items-center gap-2">
                <span class="mono-id text-[13px] font-semibold text-ink">{{ p.payment_ref }}</span>
                <span uiPill [status]="p.status">{{ p.status_label }}</span>
                <span class="ml-auto"><span uiAmt [v]="p.amount" strong></span></span>
              </div>
              <div class="mt-1 text-xs text-slate-500">
                Paid {{ date(p.paid_on) }} · verified by {{ p.confirmed_by ?? p.requested_by ?? "—" }}{{ p.note ? " · “" + p.note + "”" : "" }}
              </div>
            </li>
          }
        </ul>
      } @else {
        <p class="mt-3 rounded-xl bg-slate-50 px-4 py-6 text-center text-sm text-slate-500 ring-1 ring-slate-200/70">None verified yet.</p>
      }
    </section>
    <ui-verify-payment [ev]="verify()" [claimId]="claimId()" (close)="verify.set(null)" />
  `,
})
export class FinPayments {
  readonly v = input.required<FinancialsViewT>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  protected readonly verify = signal<PaymentEvidenceT | null>(null);
  protected readonly money = money;
  protected readonly date = date;
  protected priorCls(i: number) {
    return cx("reveal px-4 py-3", i > 0 && "border-t border-line");
  }
}

/* ---------- page ---------- */

/** While the page loads: its own title, a line saying what is loading, and placeholders shaped like the figures and the
 *  review list. The bars sit on cards because a bare skeleton bar is the light canvas's own colour: CLM-90009's page
 *  showed nothing under its header while it waited (2 Dec 2026). <ui-fin-skeleton title="Financials" /> */
@Component({
  selector: "ui-fin-skeleton",
  imports: [UI, LucideLoaderCircle],
  host: { class: "block space-y-5", "aria-busy": "true", "[attr.title]": "null" },
  template: `
    <header>
      <h2 class="text-[19px] leading-tight font-semibold tracking-[-0.015em] text-fg">{{ title() }}</h2>
      <p role="status" class="mt-1 flex items-center gap-2 text-[14.5px] leading-snug text-fg-2">
        <svg lucideLoaderCircle class="size-3.5 shrink-0 animate-spin text-accent"></svg> Loading the invoices, reports and checks…
      </p>
    </header>
    <div uiFigures [cols]="4">
      @for (i of [0, 1, 2, 3]; track i) {
        <div aria-hidden="true" class="min-w-0 px-4 py-3.5 sm:px-5 sm:py-4">
          <div class="flex min-h-5 items-center"><div uiSkeleton class="h-3 w-20"></div></div>
          <div uiSkeleton class="mt-2 h-[26px] w-28 max-w-full"></div>
          <div uiSkeleton class="mt-2.5 h-3 w-36 max-w-full"></div>
        </div>
      }
    </div>
    <ul aria-hidden="true" class="card divide-y divide-line overflow-hidden">
      @for (w of widths; track w) {
        <li class="flex h-11 items-center gap-3 px-4">
          <span class="size-[7px] shrink-0 rotate-45 rounded-[1.5px] bg-line-2"></span>
          <div uiSkeleton class="h-3.5" [style.width]="w"></div>
          <div uiSkeleton class="ml-auto h-3.5 w-16 shrink-0"></div>
        </li>
      }
    </ul>
  `,
})
export class FinSkeleton {
  readonly title = input.required<string>();
  protected readonly widths = ["58%", "44%", "66%", "38%", "52%"];
}

/** The invoices & financials screen. Supporting Reports & Invoices (Supporting.ts) reuses it and adds its report blocks.
 * <app-financials title="Supporting reports & invoices" [extraNeedsCount]="n" [extraGroups]="g" [waiting]="w" [exclude]="ids" [loading]="l">
 *   <ng-container slot="before">…</ng-container> <ng-container slot="after">…</ng-container>
 *   <ng-container slot="needs">…a card above the review list (Supporting's discrepancy cards)…</ng-container>
 * </app-financials>
 * Slots `before`, `after` and `needs` are React's `before`, `after` and `extraNeeds` (each is forwarded to the stage
 * screen only when filled). Host: display: contents. */
@Component({
  selector: "app-financials",
  imports: [
    UI,
    StageScreen,
    StageBar,
    ReviewList,
    FinSummary,
    FinInvoices,
    FinRecon,
    FinLeakage,
    FinPayments,
    FinSkeleton,
    VerifyPayment,
    CompareDrawer,
    Amount,
  ],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (q.isPending() || loading()) {
      <ui-fin-skeleton [title]="title()" />
    } @else if (m(); as m) {
      <ui-stage-screen
        [title]="title()"
        [status]="m.v.stage.status"
        [lead]="m.lead"
        [needsCount]="m.needsCount"
        [progress]="m.progress"
        [allClear]="m.done ? null : 'Nothing here needs you. Every variance is decided and every payment on file is verified.'"
        detailsSummary="The financial summary, every invoice line by line, invoice vs estimate, leakage and payments"
        [detailsOpen]="detailsOpen()"
        (detailsOpenChange)="detailsOpen.set(!!$event)"
      >
        @if (s.has("before")) {
          <ng-container slot="before"><ng-content select="[slot=before]" /></ng-container>
        }
        @if (s.has("after")) {
          <ng-container slot="after"><ng-content select="[slot=after]" /></ng-container>
        }
        @if (s.has("needs")) {
          <ng-container slot="needs"><ng-content select="[slot=needs]" /></ng-container>
        }
        <ng-container slot="list">
          <ui-review-list [claimId]="m.claim.id" [groups]="m.groups" [canAct]="m.canAct" [quick]="m.quick" [waiting]="m.notices" />
        </ng-container>
        <ng-container slot="figures">
          <button uiFigure [i]="0" label="Estimate RCV" [sub]="'Estimate ' + (m.s.estimate.label ?? '—') + ' · O&amp;P ' + money(m.s.estimate.overhead_profit)" title="Show the financial summary" (click)="openTab('summary')">
            <span slot="value" [class]="m.s.estimate.rcv ? '' : 'text-fg-3'">
              @if (m.s.estimate.rcv) {
                <span uiAmount [value]="money(m.s.estimate.rcv, true)"></span>
              } @else {
                No estimate
              }
            </span>
          </button>
          <button uiFigure [i]="1" label="Invoiced" [sub]="plural(m.s.invoiced.count, 'invoice') + ' · ' + money(m.s.invoiced.accepted) + ' accepted'" title="Show every invoice" (click)="openTab('invoices')">
            <span slot="value"><span uiAmount [value]="money(m.s.invoiced.submitted, true)"></span></span>
          </button>
          <button uiFigure [i]="2" label="Potential leakage" [sub]="m.leakSub" title="Not savings until a reviewer confirms it" (click)="openTab('leakage')">
            <span slot="value"><span uiAmount [value]="money(m.s.invoiced.under_review, true)"></span></span>
          </button>
          <button uiFigure [i]="3" label="Net consideration" sub="Live, before approval" title="Show how it is worked out" (click)="openTab('summary')">
            <span slot="value" [class]="m.s.settlement.net ? '' : 'text-fg-3'">
              @if (m.s.settlement.net) {
                <span uiAmount [value]="money(m.s.settlement.net, true)"></span>
              } @else {
                —
              }
            </span>
          </button>
        </ng-container>
        <ng-container slot="details">
          <section class="card overflow-hidden">
            <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
              <div uiTabs [value]="tab()" (valueChange)="setTab($any($event))" [tabs]="m.tabs"></div>
            </div>
            @for (k of [tab()]; track k) {
              <div class="anim-fade">
                @switch (tab()) {
                  @case ("summary") {
                    <ui-fin-summary [v]="m.v" [claimId]="m.claim.id" (tab)="setTab($event)" />
                  }
                  @case ("invoices") {
                    <ui-fin-invoices [v]="m.v" [claimId]="m.claim.id" [flags]="m.v.flags" (show)="show($event)" />
                  }
                  @case ("recon") {
                    <ui-fin-recon [rows]="m.v.reconciliation" [estimateLabel]="m.v.estimate_label" />
                  }
                  @case ("leakage") {
                    <ui-fin-leakage [v]="m.v" [flags]="m.v.flags" [claimId]="m.claim.id" [canAct]="m.canAct" [lit]="lit()" [onCompare]="onCompare" />
                  }
                  @case ("payments") {
                    <ui-fin-payments [v]="m.v" [claimId]="m.claim.id" [canAct]="m.canAct" />
                  }
                }
              </div>
            }
          </section>
        </ng-container>
        <ng-container slot="bar">
          <ui-stage-bar
            [claimId]="m.claim.id"
            stage="supporting"
            [status]="m.v.stage.status"
            [completedAt]="m.v.stage.completed_at"
            [note]="m.v.stage.note"
            [locked]="m.claim.locked"
            [progress]="m.progress"
          >
            <span slot="hint" [class]="m.hint.cls">{{ m.hint.text }}</span>
          </ui-stage-bar>
        </ng-container>
      </ui-stage-screen>
      <ui-verify-payment [ev]="verify()" [claimId]="m.claim.id" (close)="verify.set(null)" />
      <ui-compare-drawer [f]="m.cmpFlag" [claimId]="m.claim.id" [canAct]="m.canAct" (close)="cmpKey.set(null)" />
    } @else {
      <ui-error-box [error]="q.error()" />
    }
  `,
})
export class Financials {
  readonly title = input("Financials");
  readonly extraNeedsCount = input(0);
  readonly extraGroups = input<ReviewGroupVM[]>();
  /** notices that are not decisions: no buttons, outside the count */
  readonly waiting = input<WaitingVM[]>();
  /** findings the page shows elsewhere (a discrepancy card, an expert row): kept out of "Other checks" */
  readonly exclude = input<Set<string>>();
  /** the host page's own data is still loading (Supporting's reports and discrepancy cards): the skeleton stays up, so
   *  the page appears in one piece, its count and "Other checks" already complete */
  readonly loading = input(false, { transform: booleanAttribute });

  private readonly router = inject(Router);
  private readonly search = injectSearch();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly claim = injectClaim();
  private readonly canStage = injectCanStage(() => "supporting");
  protected readonly money = money;
  protected readonly plural = plural;
  protected readonly tab = computed<Tab>(() => {
    const t = new URLSearchParams(this.search()).get("tab") as Tab;
    return TABS.includes(t) ? t : "summary";
  });
  protected readonly lit = signal<string | null>(null);
  protected readonly detailsOpen = signal(new URLSearchParams(this.search()).has("tab"));
  protected readonly verify = signal<PaymentEvidenceT | null>(null);
  protected readonly cmpKey = signal<string | null>(null);
  protected readonly q = injectQuery(() => {
    const id = this.claim().id;
    return { queryKey: ["claim", id, "financials"], queryFn: () => api.get<FinancialsViewT>(`/api/claims/${id}/financials`) };
  });
  protected readonly onCompare = (f: FinFlagT) => this.cmpKey.set(flagKey(f));
  private readonly onVerify = (p: PaymentEvidenceT) => this.verify.set(p);

  protected setTab(t: Tab) {
    void this.router.navigate([], { queryParams: { tab: t === "summary" ? null : t }, queryParamsHandling: "merge", replaceUrl: true });
  }
  protected openTab(t: Tab) {
    this.setTab(t);
    this.detailsOpen.set(true);
    scrollToDetails();
  }
  protected show(f: FinFlagT) {
    this.setTab("leakage");
    this.detailsOpen.set(true);
    this.lit.set(flagKey(f));
    window.setTimeout(() => document.getElementById(flagKey(f))?.scrollIntoView({ behavior: "smooth", block: "center" }), 120);
    window.setTimeout(() => this.lit.set(null), 2400);
  }

  /** Everything the page works out from the view (React computes these in the render body). Null while there is no view. */
  protected readonly m = computed(() => {
    const v = this.q.data();
    if (this.q.error() || !v) return null;
    const c = this.claim();
    const canAct = this.canStage() && v.can_review && !c.locked;
    const s = v.summary;
    const openFlags = v.flags.filter(open);
    const unverified = v.payment_evidence.filter((p) => p.status === "unverified");
    const inputIssues = s.issues.filter((i) => i.kind === "input");
    const done = isDone(v.stage.status);
    const pct = s.invoiced.under_review_pct_of_rcv;
    const nd = v.needs;
    // decisions, not flags: the charges of an invoice that match no estimate line share one finding (leak-v1)
    const toDecide = nd ? nd.decisions : openFlags.length;
    const cmpKey = this.cmpKey();
    const cmpFlag = cmpKey ? (v.flags.find((f) => flagKey(f) === cmpKey) ?? null) : null;

    // calm review (1 Dec 2026): one list, one count. The server's count for the stage (the tracker and the sign-off bar
    // read it too) equals the list's open rows, one per finding; an older server leaves the rows' own count.
    const st = c.stages.find((x) => x.key === "supporting");
    const reads = readingsGroup(c.id, st);
    const groups = [...financialGroups(v, this.onCompare, this.onVerify, this.extraGroups() ?? [], c.id, this.exclude()), ...(reads ? [reads] : [])];
    const openKeys = new Set(groups.flatMap((g) => g.rows.filter((r) => r.open).map((r) => r.finding?.id ?? r.key)));
    const notices: WaitingVM[] = [...inputIssues.map((x) => ({ key: x.code, text: x.text })), ...(this.waiting() ?? [])];
    const progress = stageProgress(c.stages, "supporting");
    const counted = !!progress && progress.total > 0;
    const openN = progress ? progress.open : openKeys.size;
    const readN = (st?.readings ?? []).reduce((n, d) => n + d.n, 0);
    const todo = [openN - readN > 0 && `${plural(openN - readN, "item")} to decide`, readN > 0 && `${plural(readN, "reading")} to check`].filter(Boolean).join(" and ");
    const needsCount = openKeys.size + this.extraNeedsCount();
    const unprinted = nd && nd.unprinted_items > 0 ? ` (${money(nd.unprinted)} of it the model's reading: not printed on the invoice)` : "";

    const lead = !v.invoices.length
      ? "No invoices on this claim yet. When invoices are uploaded and read, each line is checked against its own total, the other invoices and the current estimate."
      : [
          `${plural(s.invoiced.count, "invoice")} for ${money(s.invoiced.submitted)}, against an estimate of ${money(s.estimate.rcv)} RCV.`,
          openN > 0 &&
            `${todo}${
              toDecide > 0 ? `, including ${money(s.invoiced.under_review)} of potential leakage${unprinted}. Leakage is not savings until a reviewer confirms it` : ""
            }.`,
          openN === 0 && `All decided. Net settlement consideration ${s.settlement.net ? money(s.settlement.net) : "not worked out yet"}, before approval.`,
        ]
          .filter(Boolean)
          .join(" ");

    const leakSub = `${pct ? `${pct}% of RCV · ` : ""}${toDecide ? `${toDecide} to decide` : "All decided"}${nd && nd.unprinted_items > 0 ? ` · ${money(nd.unprinted)} model reading` : ""}`;
    const hint = counted
      ? { cls: "text-fg-3", text: `· ${toDecide ? `${money(s.invoiced.under_review, true)} potential` : `${money(s.invoiced.confirmed_leakage, true)} confirmed leakage`}` }
      : {
          cls: cx(toDecide || unverified.length ? "text-warn" : "text-fg-2"),
          text: toDecide
            ? `${plural(toDecide, "decision")} to make · ${money(s.invoiced.under_review, true)} potential`
            : unverified.length
              ? "Verify the payment on file before sign-off"
              : `All variances decided · ${money(s.invoiced.confirmed_leakage, true)} confirmed leakage`,
        };
    const tabs = [
      { key: "summary", label: "Summary" },
      { key: "invoices", label: "Invoices", count: v.invoices.length || undefined },
      { key: "recon", label: "Invoice vs estimate", count: v.reconciliation.filter((r) => r.status !== "match").length || undefined },
      { key: "leakage", label: "Leakage", count: v.flags.length || undefined },
      { key: "payments", label: "Payments", count: v.payment_evidence.length || undefined },
    ];
    return { v, claim: c, s, canAct, groups, notices, progress, needsCount, lead, leakSub, hint, tabs, cmpFlag, done, quick: quickOn(c.stages) };
  });
}
