import { Component, computed, input, signal } from "@angular/core";
import { RouterLink } from "@angular/router";
import { LucideArrowRight, LucideCamera, LucideFileText, LucideImages } from "@lucide/angular";
import { injectLinkTree } from "../../core/router";
import { date, money, plural, titleCase } from "../../lib/format";
import type { AdjusterViewT, FieldT, FindingT, InventoryItemT, ReserveT } from "../../lib/types";
import type { ExpertRow, ProgressRow, ReportsViewT, ReportView, RowFlag, Side } from "../../lib/types/adjuster";
import { OutcomeIcon, outcomeTone, VarianceGauge, DecisionControl, type DecisionOption } from "../../components/decisions";
import { SourceButton } from "../../components/Evidence";
import { sevColor } from "../../components/PhotoViewer";
import { FieldTable, FindingList } from "../../components/review";
import { btnClass, cx } from "../../ui/cx";
import { UI } from "../../ui/index";
import { injectAdjusterReports } from "../../queries/adjuster";

/* Helper components of frontend/src/pages/claim/Adjuster.tsx (its non-exported functions), split out of Adjuster.ts.
 * Each one is a `ui-…` element; a component whose React root is a Card (or that may render nothing) has display: contents. */

export const OPTIONS: DecisionOption[] = [
  { value: "confirmed", label: "Confirm", tone: "green", reason: false },
  { value: "needs_evidence", label: "Needs evidence", tone: "amber", reason: true },
  { value: "rejected", label: "Reject", tone: "red", reason: true },
];

export const SUMMARY: { key: string; label: string; sub?: string; kind?: "money" | "date"; clamp?: boolean }[] = [
  { key: "adjuster_name", label: "Adjuster", sub: "organization" },
  { key: "inspection_date", label: "Inspection", kind: "date", sub: "inspection_method" },
  { key: "date_of_loss", label: "Date of loss", kind: "date" },
  { key: "cause_of_loss", label: "Cause of loss", clamp: true },
  { key: "damage_scope", label: "Damage scope", clamp: true },
  { key: "recommended_reserve", label: "Recommended reserve", kind: "money" },
];

/** Display only: the API sends exact decimal strings, the browser never does money arithmetic. */
export const signed = (s: string) => (s.startsWith("-") ? `−${money(s.slice(1))}` : `+${money(s)}`);
export const signedPct = (s: string | null) => (s === null ? "—" : `${s.startsWith("-") ? `−${s.slice(1)}` : `+${s}`}%`);

export const GROUPS: { key: string; label: string; note?: string }[] = [
  { key: "comparison", label: "FNOL vs adjuster" },
  { key: "scope", label: "Scope" },
  { key: "evidence", label: "Evidence gaps" },
  { key: "reserve", label: "Reserve" },
  { key: "progression", label: "Report progression" },
  { key: "experts", label: "Experts and fees" },
  { key: "photos", label: "Photos and estimate scope", note: "Prompts from what the supplied images show. They describe visible conditions only." },
  {
    key: "authenticity",
    label: "Photo review signals",
    note: "Signals for a person to check, such as capture dates or editing software. They are not conclusions about the claim.",
  },
];
const KNOWN = new Set(GROUPS.map((g) => g.key));

export function grouped(findings: FindingT[]) {
  return [
    ...GROUPS.map((g) => ({ ...g, items: findings.filter((f) => f.category === g.key) })),
    { key: "other", label: "Other", note: undefined as string | undefined, items: findings.filter((f) => !KNOWN.has(f.category ?? "")) },
  ].filter((g) => g.items.length);
}

export type TabKey = "reports" | "report" | "inventory" | "reserve" | "findings";
export const TABS: TabKey[] = ["reports", "report", "inventory", "reserve", "findings"];

export function show(f: FieldT | undefined, kind?: "money" | "date"): string | null {
  if (!f?.value) return null;
  return kind === "money" ? money(f.value) : kind === "date" ? date(f.value) : f.value;
}

export const flagTone = (f: RowFlag | null): "red" | "amber" | "slate" => (f ? (f.severity === "high" || f.severity === "blocker" ? "red" : "amber") : "slate");
export const sideText = (s: Side) => s.text || "Not stated";
export const reportDate = (r: ReportView) => (r.date ? date(r.date) : "no date");
export const issueCount = (r: ReportView) => r.vs_fnol.filter((d) => d.flag).length + r.experts.filter((e) => e.flag).length + r.referenced.filter((x) => x.flag).length;
export const itemLabel = (it: InventoryItemT) => [it.item_id, it.values["component"]].filter(Boolean).join(" ") || `Row ${it.row}`;

const EMPTY_FINDINGS: FindingT[] = [];
const SECONDARY_SM = btnClass("secondary", "sm");

/* ---------- report summary ---------- */

/** <ui-report-summary [v]="v" [claimId]="id" />  Host: display: contents (React's root is a Card). */
@Component({
  selector: "ui-report-summary",
  imports: [UI, RouterLink, SourceButton],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard title="Report" [subtitle]="subtitle()" class="h-full" flush>
      @if (v().report; as r) {
        <a slot="actions" [routerLink]="['/claims', claimId(), 'documents', r.id]" class="link text-[13px]">Open</a>
      }
      <dl class="divide-y divide-line">
        @for (x of rows(); track x.s.key; let i = $index) {
          <div class="reveal grid grid-cols-[118px_minmax(0,1fr)_auto] items-start gap-3 px-5 py-2.5" [style.--i]="i">
            <dt class="pt-px text-[13px] text-fg-3">{{ x.s.label }}</dt>
            <dd class="min-w-0 text-[13.5px] text-fg">
              @if (x.shown) {
                <span [class]="x.cls" [attr.title]="x.f?.value ?? null">{{ x.shown }}</span>
              } @else {
                <span class="text-fg-3">Not in the report</span>
              }
              @if (x.sub?.value; as sv) {
                <span class="mt-0.5 line-clamp-1 block text-xs text-fg-3" [attr.title]="sv">{{ sv }}</span>
              }
              @if (x.f?.needs_review && x.f?.review_status === "unreviewed") {
                <span class="mt-0.5 block text-[11px] text-warn">Needs review</span>
              }
            </dd>
            <dd>
              @if (x.f; as f) {
                <ui-source-button [refs]="f.refs" [documentId]="f.document_id" [title]="x.s.label" [value]="x.shown" />
              }
            </dd>
          </div>
        }
      </dl>
    </section>
  `,
})
export class ReportSummary {
  readonly v = input.required<AdjusterViewT>();
  readonly claimId = input.required<string>();
  protected readonly subtitle = computed(() => {
    const r = this.v().report;
    return r ? `${r.filename} · ${plural(r.pages, "page")}` : undefined;
  });
  protected readonly rows = computed(() => {
    const F = new Map(this.v().fields.map((f) => [f.name, f]));
    return SUMMARY.map((s) => {
      const f = F.get(s.key);
      const sub = s.sub ? F.get(s.sub) : undefined;
      const shown = show(f, s.kind);
      return { s, f, sub, shown, cls: cx(s.kind === "money" ? "num text-[15px] font-semibold" : "", s.clamp && "line-clamp-2") };
    });
  });
}

/* ---------- PRD v2.1 §9.3: Report 1 / 2 / 3, differences from the FNOL, Estimate of Loss, experts, progression ---------- */

/** <ui-side-by-side [left]="d.fnol" [right]="d.adjuster" leftLabel="FNOL" rightLabel="Report 2" tone="amber" /> */
@Component({
  selector: "ui-side-by-side",
  imports: [SourceButton],
  host: { class: "mt-1.5 grid gap-2 sm:grid-cols-2", "[attr.title]": "null" },
  template: `
    @for (c of cells(); track $index; let i = $index) {
      <div [class]="c.cls">
        <div class="mb-0.5 flex items-center justify-between gap-2 text-[11.5px] text-fg-3">
          {{ c.label }}
          @if (c.s.refs.length > 0) {
            <ui-source-button [refs]="c.s.refs" [title]="c.label" [value]="c.s.text" />
          }
        </div>
        <div class="text-[13.5px] text-pretty text-fg">{{ sideText(c.s) }}</div>
      </div>
    }
  `,
})
export class SideBySide {
  readonly left = input.required<Side>();
  readonly right = input.required<Side>();
  readonly leftLabel = input.required<string>();
  readonly rightLabel = input.required<string>();
  readonly tone = input.required<"amber" | "red" | "slate">();
  protected readonly sideText = sideText;
  protected readonly cells = computed(() => {
    const tone = this.tone();
    const cells: [string, Side][] = [
      [this.leftLabel(), this.left()],
      [this.rightLabel(), this.right()],
    ];
    return cells.map(([label, s], i) => ({
      label,
      s,
      cls: cx(
        "min-w-0 rounded-lg px-3 py-2 ring-1 ring-inset",
        i === 1 && tone !== "slate" ? (tone === "red" ? "bg-danger-soft ring-danger/20" : "bg-warn-soft ring-warn/20") : "bg-surface-2 ring-line",
      ),
    }));
  });
}

/** <ui-report-diff [r]="sel" />  Host: display: contents (React's root is a Card). */
@Component({
  selector: "ui-report-diff",
  imports: [UI, SourceButton, OutcomeIcon, SideBySide],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard [title]="r().label + ' against the FNOL'" subtitle="Cause, date of loss, participation, location and damage scope" flush>
      @if (m().differ.length === 0) {
        <p class="px-5 py-4 text-sm text-fg-2">{{ m().none }}</p>
      } @else {
        <ul class="divide-y divide-line">
          @for (d of m().differ; track d.key; let i = $index) {
            <li class="reveal px-5 py-3.5" [style.--i]="i">
              <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
                <ui-outcome-icon [outcome]="$any(d.outcome)" />
                <span class="text-[13.5px] font-medium text-fg">{{ d.label }}</span>
                <span uiPill [tone]="flagTone(d.flag)">{{ d.outcome_label }}</span>
                @if (flagStatus(d); as fs) {
                  <span uiPill tone="slate">{{ fs }}</span>
                }
              </div>
              <p class="mt-1 text-[13px] text-pretty text-fg-2">{{ d.summary }}</p>
              @if (d.key !== "scope") {
                <ui-side-by-side [left]="d.fnol" [right]="d.adjuster" [leftLabel]="d.fnol.name ? titleCase(d.fnol.name) : 'FNOL'" [rightLabel]="r().label" [tone]="flagTone(d.flag)" />
              }
              @if (d.key === "scope" && d.details.length > 0) {
                <div class="mt-1.5 flex flex-wrap gap-x-2.5 gap-y-1">
                  @for (x of d.details; track $index) {
                    <span [class]="cx('mono-id text-[11.5px]', x.kind === 'added' ? 'text-warn' : 'text-danger')">{{ x.kind === "added" ? "+" : "−" }} {{ x.item ?? x.text }}</span>
                  }
                </div>
              }
            </li>
          }
        </ul>
      }
      @if (m().agree.length > 0 || m().unk.length > 0) {
        <div class="border-t border-line px-3 py-1.5">
          <section uiDisclosure plain title="View details" [summary]="m().summary" bodyClass="px-2 pb-2">
            <ul class="space-y-1.5 text-[13px]">
              @for (x of m().rest; track x.d.key) {
                <li class="flex flex-wrap items-baseline gap-x-2">
                  <span class="font-medium text-fg">{{ x.d.label }}</span>
                  <span class="text-fg-2">{{ x.d.summary }}</span>
                  <ui-source-button [refs]="x.refs" [title]="x.d.label" [value]="x.d.adjuster.text" />
                </li>
              }
            </ul>
          </section>
        </div>
      }
    </section>
  `,
})
export class ReportDiff {
  readonly r = input.required<ReportView>();
  protected readonly flagTone = flagTone;
  protected readonly titleCase = titleCase;
  protected readonly cx = cx;
  protected flagStatus(d: ReportView["vs_fnol"][number]) {
    return d.flag?.status && d.flag.status !== "open" ? titleCase(d.flag.status) : null;
  }
  protected readonly m = computed(() => {
    const r = this.r();
    const differ = r.vs_fnol.filter((d) => d.outcome !== "match" && d.outcome !== "unavailable");
    const agree = r.vs_fnol.filter((d) => d.outcome === "match");
    const unk = r.vs_fnol.filter((d) => d.outcome === "unavailable");
    return {
      differ,
      agree,
      unk,
      none: `Nothing differs from the FNOL${agree.length ? `: ${plural(agree.length, "point")} agree` : ""}${unk.length ? `, ${plural(unk.length, "point")} could not be compared` : ""}.`,
      summary: `${agree.length} agree${unk.length ? `, ${unk.length} not comparable` : ""}`,
      rest: [...agree, ...unk].map((d) => ({ d, refs: [...d.fnol.refs, ...d.adjuster.refs] })),
    };
  });
}

/** <ui-estimate-of-loss [v]="reports" [sel]="sel.key" />  Host: display: contents (React's root is a Card). */
@Component({
  selector: "ui-estimate-of-loss",
  imports: [UI, SourceButton],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard title="Estimate of Loss" subtitle="The adjuster's own figure, kept apart from the estimate totals" class="h-full">
      <ul class="space-y-2">
        @for (x of rows(); track x.it.key) {
          <li [class]="x.cls">
            <span class="text-[13.5px]">{{ x.it.report }}</span>
            <span class="flex items-center gap-2">
              @if (x.delta; as dl) {
                <span [class]="dl.cls">{{ dl.text }}</span>
              }
              <span class="num text-[15px] font-semibold">
                @if (x.it.value) {
                  {{ money(x.it.value, true) }}
                } @else {
                  <span class="font-normal text-fg-3">Not stated</span>
                }
              </span>
              @if (x.it.refs.length > 0) {
                <ui-source-button [refs]="x.it.refs" [title]="x.it.report + ': Estimate of Loss'" [value]="x.it.value ? money(x.it.value) : null" />
              }
            </span>
          </li>
        }
      </ul>
      @if (v().estimate_of_loss.estimate; as est) {
        <div class="mt-4 border-t border-line pt-3">
          <div class="flex items-baseline justify-between gap-3 text-[13px]">
            <span class="text-fg-2">Estimate Report{{ est.version ? " v" + est.version : "" }} RCV</span>
            <span class="flex items-center gap-2">
              <span class="num font-medium text-fg">{{ est.rcv ? money(est.rcv, true) : "—" }}</span>
              @if (est.refs.length > 0) {
                <ui-source-button [refs]="est.refs" title="Estimate RCV" [value]="est.rcv ? money(est.rcv) : null" />
              }
            </span>
          </div>
        </div>
      }
      <p class="mt-3 text-xs text-pretty text-fg-3">{{ v().estimate_of_loss.note }}</p>
    </section>
  `,
})
export class EstimateOfLoss {
  readonly v = input.required<ReportsViewT>();
  readonly sel = input.required<string>();
  protected readonly money = money;
  protected readonly rows = computed(() => {
    const v = this.v();
    const sel = this.sel();
    const prog = v.progression.flatMap((s) => s.rows.filter((x) => x.key === "estimate_of_loss").map((x) => ({ to: s.to, row: x })));
    return v.estimate_of_loss.items.map((it) => {
      const p: ProgressRow | undefined = prog.find((x) => x.to === it.key)?.row;
      return {
        it,
        cls: cx("flex items-center justify-between gap-3", it.key === sel ? "text-fg" : "text-fg-2"),
        delta:
          p?.changed && p.delta
            ? { text: `${signed(p.delta)}${p.delta_pct ? ` · ${signedPct(p.delta_pct)}` : ""}`, cls: cx("num text-xs", p.material ? "text-warn" : "text-fg-3") }
            : null,
      };
    });
  });
}

const EXPERT_OUTCOME: Record<ExpertRow["outcome"], [string, "green" | "amber" | "slate"]> = {
  match: ["Fee matches invoice", "green"],
  differs: ["Differs from invoice", "amber"],
  no_invoice: ["No invoice in file", "slate"],
  no_fee: ["No fee stated", "slate"],
};

/** <ui-experts [r]="sel" />  Host: display: contents (renders nothing without experts). */
@Component({
  selector: "ui-experts",
  imports: [UI, SourceButton],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (r().experts.length) {
      <section uiCard title="Experts" [subtitle]="'Named in ' + r().label + '. Nothing here shows an expert was formally appointed or paid.'" flush>
        <div class="overflow-x-auto">
          <table class="tbl w-full">
            <thead>
              <tr>
                <th>Expert</th>
                <th class="text-right">Fee stated</th>
                <th class="text-right">Invoice</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              @for (e of r().experts; track e.key) {
                @let st = EXPERT_OUTCOME[e.outcome];
                <tr class="align-top">
                  <td class="min-w-[200px]">
                    <div class="font-medium text-fg">{{ e.name }}</div>
                    @if (e.role) {
                      <div class="text-xs text-fg-3">{{ e.role }}</div>
                    }
                    @if (!e.deliverable) {
                      <div class="mt-0.5 text-[11.5px] text-fg-3">The expert's own report is not in the file</div>
                    }
                  </td>
                  <td class="num text-right whitespace-nowrap">
                    @if (e.fee) {
                      {{ money(e.fee, true) }}
                    } @else {
                      <span class="text-fg-3">—</span>
                    }
                    <div class="mt-1 flex justify-end">
                      <ui-source-button [refs]="e.refs" [title]="e.name + ': fee'" [value]="e.fee ? money(e.fee) : null" />
                    </div>
                  </td>
                  <td class="num text-right whitespace-nowrap">
                    @if (e.invoice?.total) {
                      {{ money(e.invoice?.total, true) }}
                    } @else {
                      <span class="text-fg-3">—</span>
                    }
                    @if (e.invoice; as inv) {
                      <div class="mt-1 flex justify-end">
                        <ui-source-button [refs]="inv.refs" [documentId]="inv.document_id" [title]="e.name + ': invoice'" [value]="inv.total ? money(inv.total) : null" />
                      </div>
                    }
                  </td>
                  <td class="min-w-[150px]">
                    <span uiPill [tone]="st[1]" dot>{{ st[0] }}</span>
                    @if (e.outcome === "differs" && e.variance) {
                      <div class="num mt-1 text-xs text-warn">{{ signed(e.variance) }} against the report</div>
                    }
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      </section>
    }
  `,
})
export class Experts {
  readonly r = input.required<ReportView>();
  protected readonly EXPERT_OUTCOME = EXPERT_OUTCOME;
  protected readonly money = money;
  protected readonly signed = signed;
}

/** <ui-referenced [r]="sel" />  Host: display: contents (renders nothing without cited reports). */
@Component({
  selector: "ui-referenced",
  imports: [UI, SourceButton],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (r().referenced.length) {
      <section uiCard title="Reports cited" [subtitle]="'What ' + r().label + ' refers to, and whether it is in the file'" flush>
        <ul class="divide-y divide-line">
          @for (x of r().referenced; track x.key) {
            <li class="flex flex-wrap items-center gap-x-3 gap-y-1 px-5 py-2.5">
              <span uiPill [tone]="x.present ? 'green' : 'amber'" dot>{{ x.present ? "In the file" : "Not in the file" }}</span>
              <span class="min-w-0 flex-1 text-[13.5px] text-pretty text-fg">{{ x.text }}</span>
              @if (x.present && x.document) {
                <span class="text-xs text-fg-3">{{ x.document.label }}</span>
              }
              <ui-source-button [refs]="x.refs" [title]="r().label + ' cites'" [value]="x.text" />
            </li>
          }
        </ul>
      </section>
    }
  `,
})
export class Referenced {
  readonly r = input.required<ReportView>();
}

/** <ui-progression [v]="reports" />  Host: display: contents (renders nothing without a step). */
@Component({
  selector: "ui-progression",
  imports: [UI, SourceButton, LucideArrowRight],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (m(); as m) {
      <section uiCard title="Report progression" subtitle="What changed from one report to the next" flush>
        @if (v().progression.length > 1) {
          <select slot="actions" aria-label="Step" class="input !w-auto !py-1" (change)="pick.set(+$any($event.target).value)">
            @for (s of v().progression; track s.from + s.to; let k = $index) {
              <option [value]="k" [selected]="k === m.i">{{ s.label }}</option>
            }
          </select>
        }
        @if (m.changed.length === 0) {
          <p class="px-5 py-4 text-sm text-fg-2">{{ m.st.label }}: no change in cause, date, participation, Estimate of Loss, reserves, scope or experts.</p>
        } @else {
          <ul class="divide-y divide-line">
            @for (x of m.changed; track x.key) {
              <li class="px-5 py-3">
                <div class="flex flex-wrap items-center gap-2">
                  <span class="text-[13.5px] font-medium text-fg">{{ x.label }}</span>
                  @if (x.material) {
                    <span uiPill tone="amber" dot>Material</span>
                  }
                </div>
                <p class="mt-0.5 text-[13px] text-pretty text-fg-2">{{ x.summary }}</p>
                <div class="mt-1.5 grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] sm:items-center">
                  <div class="min-w-0 rounded-lg bg-surface-2 px-3 py-1.5 text-[13px] text-fg-2">{{ sideText(x.before) }}</div>
                  <svg lucideArrowRight class="hidden size-4 text-fg-3 sm:block" aria-hidden="true"></svg>
                  <div class="min-w-0 rounded-lg bg-surface-2 px-3 py-1.5 text-[13px] text-fg">{{ sideText(x.after) }}</div>
                </div>
                <div class="mt-1.5 flex gap-1.5">
                  <ui-source-button [refs]="x.before.refs" [title]="x.label + ': before'" [value]="x.before.text" label="Before" />
                  <ui-source-button [refs]="x.after.refs" [title]="x.label + ': after'" [value]="x.after.text" label="After" />
                </div>
              </li>
            }
          </ul>
        }
        @if (m.same.length > 0 && m.changed.length > 0) {
          <div class="border-t border-line px-3 py-1.5">
            <section uiDisclosure plain title="View details" [summary]="m.same.length + ' unchanged'" bodyClass="px-2 pb-2 text-[13px] text-fg-2">{{ m.sameNames }}</section>
          </div>
        }
      </section>
    }
  `,
})
export class Progression {
  readonly v = input.required<ReportsViewT>();
  /** React: useState(v.progression.length - 1); here the last step until a person picks another. */
  protected readonly pick = signal<number | null>(null);
  protected readonly sideText = sideText;
  protected readonly m = computed(() => {
    const prog = this.v().progression;
    const i = this.pick() ?? prog.length - 1;
    const st = prog[i];
    if (!st) return null;
    const changed = st.rows.filter((x) => x.changed);
    const same = st.rows.filter((x) => !x.changed);
    return { i, st, changed, same, sameNames: same.map((x) => x.label).join(", ") };
  });
}

/** <ui-reports-panel [claimId]="id" />  Host: display: contents (skeleton, error, empty state or the panel). */
@Component({
  selector: "ui-reports-panel",
  imports: [UI, RouterLink, LucideFileText, ReportDiff, Experts, Referenced, EstimateOfLoss, Progression],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (q.isPending()) {
      <div uiSkeleton class="h-64"></div>
    } @else if (m(); as m) {
      @if (!m.v.reports.length) {
        <ui-empty title="No adjuster report yet">Report 1, 2 and 3 appear here once they are uploaded and read.</ui-empty>
      } @else {
        <div class="space-y-4">
          <div class="flex flex-wrap gap-2" role="tablist" aria-label="Adjuster reports">
            @for (r of m.v.reports; track r.key) {
              <button type="button" role="tab" [attr.aria-selected]="r.key === m.sel.key" (click)="pick.set(r.key)" [class]="tabCls(r.key === m.sel.key)">
                <span class="flex items-center gap-2 text-[13.5px] font-semibold text-fg">{{ r.label }}@if (issueCount(r) > 0) {<span class="num rounded-full bg-warn-soft px-1.5 text-[11px] font-medium text-warn">{{ issueCount(r) }}</span>}</span>
                <span class="block text-xs text-fg-3">{{ reportDate(r) }} · {{ r.status === "latest" ? "Latest" : "Superseded" }}</span>
              </button>
            }
            <a [routerLink]="['/claims', claimId(), 'documents', m.sel.document_id]" [class]="LINK_CLS">
              <svg lucideFileText class="size-3.5" aria-hidden="true"></svg> Open {{ m.sel.label }}
            </a>
          </div>
          @if (m.v.missing_reports.length > 0) {
            <ui-notice tone="warn"><span class="font-medium">Cited but not in the file: </span>{{ m.missingText }}. Request {{ m.v.missing_reports.length === 1 ? "it" : "them" }} from the adjuster.</ui-notice>
          }
          @for (k of [m.sel.key]; track k) {
            <div class="anim-fade grid gap-4 lg:grid-cols-12 *:min-w-0">
              <div class="space-y-4 lg:col-span-8">
                <ui-report-diff [r]="m.sel" />
                <ui-experts [r]="m.sel" />
                <ui-referenced [r]="m.sel" />
              </div>
              <div class="space-y-4 lg:col-span-4">
                <ui-estimate-of-loss [v]="m.v" [sel]="m.sel.key" />
              </div>
            </div>
          }
          @if (m.v.progression.length > 0) {
            <ui-progression [v]="m.v" />
          }
        </div>
      }
    } @else {
      <ui-error-box [error]="q.error()" />
    }
  `,
})
export class ReportsPanel {
  readonly claimId = input.required<string>();
  protected readonly q = injectAdjusterReports(() => this.claimId());
  protected readonly pick = signal<string | null>(null);
  protected readonly issueCount = issueCount;
  protected readonly reportDate = reportDate;
  protected readonly LINK_CLS = cx(SECONDARY_SM, "ml-auto self-center");
  protected tabCls(on: boolean) {
    return cx("press rounded-xl px-3.5 py-2 text-left ring-1 ring-inset transition-colors", on ? "bg-accent-soft ring-accent/30" : "bg-surface ring-line hover:bg-surface-2");
  }
  protected readonly m = computed(() => {
    const v = this.q.data();
    if (this.q.error() || !v) return null;
    const sel = v.reports.find((r) => r.key === this.pick()) ?? v.reports[v.reports.length - 1];
    return { v, sel, missingText: v.missing_reports.map((x) => `${x.text} (cited by ${x.report})`).join("; ") };
  });
}

/* ---------- photos, comparison, inventory ---------- */

/** Photo captions sit on the image itself, so their colours are fixed (not theme tokens, which flip in dark mode).
 * <ui-photo-stack [v]="v" [claimId]="id" />  Host: display: contents (an empty card or the two photos). */
@Component({
  selector: "ui-photo-stack",
  imports: [UI, RouterLink, LucideCamera, LucideImages],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!shown().length) {
      <div class="card grid h-full place-items-center">
        <ui-empty title="No damage photos yet">
          <svg lucideCamera slot="icon" class="size-6"></svg>
          Upload photos on the Documents tab to compare them with the report.
        </ui-empty>
      </div>
    } @else {
      <div class="grid h-full min-h-[300px] grid-rows-2 gap-3">
        @for (p of shown(); track p.document_id; let i = $index) {
          <a
            [routerLink]="link('/claims/' + claimId() + '/photos?photo=' + p.document_id)"
            class="group reveal relative overflow-hidden rounded-[14px] bg-[#0e1117] shadow-[var(--shadow-card)]"
            [style.--i]="2 + i"
            [attr.title]="'Open ' + p.filename"
          >
            <img
              [src]="p.thumb"
              [alt]="'Damage photo ' + p.filename"
              class="absolute inset-0 size-full object-cover transition-transform duration-700 ease-[var(--ease-spring-soft)] group-hover:scale-[1.04]"
            />
            <span class="absolute inset-x-0 bottom-0 truncate bg-gradient-to-t from-[rgb(8_11_17/0.78)] to-transparent px-3 pt-8 pb-2 text-[11px] font-medium text-[rgb(255_255_255/0.92)]">
              {{ p.filename }}
            </span>
            @if (i === shown().length - 1 && v().photos.length > shown().length) {
              <span class="absolute top-2.5 right-2.5 inline-flex items-center gap-1 rounded-md bg-[rgb(8_11_17/0.66)] px-2 py-0.5 text-[11px] font-medium text-[rgb(255_255_255/0.95)] backdrop-blur-sm">
                <svg lucideImages class="size-3" aria-hidden="true"></svg> +{{ v().photos.length - shown().length }} more
              </span>
            }
          </a>
        }
      </div>
    }
  `,
})
export class PhotoStack {
  readonly v = input.required<AdjusterViewT>();
  readonly claimId = input.required<string>();
  protected readonly link = injectLinkTree();
  protected readonly shown = computed(() => this.v().photos.slice(0, 2));
}

/** <ui-comparison [v]="v" />  Host: display: contents (React's root is a Card). */
@Component({
  selector: "ui-comparison",
  imports: [UI, SourceButton, OutcomeIcon],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard title="FNOL vs adjuster" subtitle="What was reported, next to what was inspected" class="h-full" flush>
      <ul class="divide-y divide-line">
        @for (c of v().comparison; track c.key; let i = $index) {
          <li class="reveal flex gap-3 px-5 py-3" [style.--i]="3 + i">
            <ui-outcome-icon [outcome]="c.outcome" />
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span class="text-[13.5px] font-medium text-fg">{{ c.label }}</span>
                <span uiPill [tone]="outcomeTone(c.outcome)">{{ c.outcome_label }}</span>
              </div>
              <p class="mt-0.5 text-xs text-pretty text-fg-2">{{ c.summary }}</p>
              @if (c.details.length > 0) {
                <div class="mt-1.5 flex flex-wrap gap-x-2.5 gap-y-1">
                  @for (d of c.details; track $index) {
                    <span [attr.title]="d.text" [class]="cx('mono-id text-[11.5px]', d.kind === 'added' ? 'text-warn' : 'text-danger')">{{ d.kind === "added" ? "+" : "−" }} {{ d.item ?? d.text }}</span>
                  }
                </div>
              }
              <div class="mt-1.5 flex flex-wrap items-center gap-1.5">
                @if (c.fnol.refs.length > 0) {
                  <ui-source-button [refs]="c.fnol.refs" [title]="'FNOL: ' + c.label" [value]="c.fnol.text" label="FNOL" />
                }
                @if (c.adjuster.refs.length > 0) {
                  <ui-source-button [refs]="c.adjuster.refs" [title]="'Adjuster report: ' + c.label" [value]="c.adjuster.text" label="Report" />
                }
              </div>
            </div>
          </li>
        }
      </ul>
    </section>
  `,
})
export class Comparison {
  readonly v = input.required<AdjusterViewT>();
  protected readonly outcomeTone = outcomeTone;
  protected readonly cx = cx;
}

/** <span uiSeverity [s]="val.severity"></span> */
@Component({
  selector: "span[uiSeverity]",
  host: { class: "mt-1 inline-flex items-center gap-1.5 text-xs font-medium text-fg-2" },
  template: `<span aria-hidden="true" class="size-2 rounded-full" [style.background]="color()"></span>{{ label() }}`,
})
export class Severity {
  readonly s = input.required<string>();
  protected readonly color = computed(() => sevColor(this.s()));
  protected readonly label = computed(() => titleCase(this.s()));
}

/** The photos an inventory item cites, and the ones the AI matched to it.
 * <ui-photo-evidence [it]="it" [claimId]="id" /> */
@Component({
  selector: "ui-photo-evidence",
  imports: [RouterLink],
  host: { class: "block space-y-1.5", "[attr.title]": "null" },
  template: `
    @if (it().photo_ids.length > 0) {
      <div class="flex flex-wrap gap-1">
        @for (p of it().photo_ids; track $index) {
          <span [class]="chipCls(p)" [attr.title]="chipTitle(p)">@if (!inFile().has(p)) {<span aria-hidden="true" class="size-1.5 rounded-full bg-warn"></span>}{{ p }}</span>
        }
      </div>
    }
    @if (it().suggested_photos.length > 0) {
      <div class="flex items-center gap-2">
        <div class="flex -space-x-2">
          @for (s of it().suggested_photos; track s.document_id) {
            <a
              [routerLink]="link('/claims/' + claimId() + '/photos?photo=' + s.document_id)"
              [attr.title]="matchTitle(s)"
              class="relative block size-8 overflow-hidden rounded-lg bg-surface-3 ring-2 ring-[var(--sf)] transition-transform duration-200 hover:z-10 hover:scale-[1.15]"
            >
              <img [src]="s.thumb" [alt]="'Possible match: ' + s.filename" class="size-full object-cover" />
              @if (s.severity) {
                <span class="absolute right-0.5 bottom-0.5 size-1.5 rounded-full ring-1 ring-[rgb(255_255_255/0.9)]" [style.background]="sevColor(s.severity)"></span>
              }
            </a>
          }
        </div>
        <span class="text-[11px] whitespace-nowrap text-fg-3">AI match</span>
      </div>
    }
    @if (!it().photo_ids.length && !it().suggested_photos.length) {
      <span class="text-xs text-fg-3">No photo</span>
    }
  `,
})
export class PhotoEvidence {
  readonly it = input.required<InventoryItemT>();
  readonly claimId = input.required<string>();
  protected readonly link = injectLinkTree();
  protected readonly sevColor = sevColor;
  protected readonly inFile = computed(() => new Set(this.it().photo_ids_in_file));
  protected chipCls(p: string) {
    return cx("chip mono-id", !this.inFile().has(p) && "text-warn");
  }
  protected chipTitle(p: string) {
    return this.inFile().has(p) ? `${p} is in the claim file` : `${p} is cited in the report but is not in the claim file`;
  }
  protected matchTitle(s: InventoryItemT["suggested_photos"][number]) {
    return `AI match, not reviewed: ${[s.component, s.damage_type].filter(Boolean).join(", ")} in ${s.filename}`;
  }
}

/** <ui-inventory-table [items]="v.inventory" [claimId]="id" [canAct]="canAct" /> */
@Component({
  selector: "ui-inventory-table",
  imports: [UI, SourceButton, Severity, PhotoEvidence, DecisionControl],
  host: { class: "block overflow-x-auto", "[attr.title]": "null" },
  template: `
    <table class="tbl tbl-hover w-full">
      <thead>
        <tr>
          <th>Item</th>
          <th>Location</th>
          <th>Damage</th>
          <th class="text-right">Measured</th>
          <th>Photos</th>
          <th class="text-right">Decision</th>
        </tr>
      </thead>
      <tbody>
        @for (it of items(); track it.subject; let i = $index) {
          @let val = it.values;
          @let label = itemLabel(it);
          <tr [class]="rowCls(it)" [style.--i]="min(i, 12)">
            <td class="min-w-[230px]">
              <div class="flex items-start gap-2.5">
                <span [class]="idCls(it)" [attr.title]="it.item_id ? null : 'No item id was read for this row'">{{ it.item_id ?? "Row " + it.row }}</span>
                <div class="min-w-0">
                  <div class="font-medium text-fg">{{ val["component"] ?? "—" }}</div>
                  @if (it.continuation.length > 0) {
                    <div class="mt-0.5 text-[11px] text-fg-3" title="A wrapped line of the report table that the model read as its own row. It is shown here instead of as an item.">
                      Next line: “{{ contText(it) }}”
                    </div>
                  }
                  @if (it.pre_existing || (it.needs_review && it.review_status === "unreviewed")) {
                    <div class="mt-1 flex flex-wrap gap-1">
                      @if (it.pre_existing) {
                        <span uiPill tone="amber" dot>Pre-existing noted</span>
                      }
                      @if (it.needs_review && it.review_status === "unreviewed") {
                        <span uiPill tone="slate">Check the reading</span>
                      }
                    </div>
                  }
                </div>
              </div>
            </td>
            <td class="min-w-[140px] text-fg-2">{{ val["location"] ?? "—" }}</td>
            <td class="min-w-[170px]">
              <div class="text-fg-2">{{ val["damage_type"] ?? "—" }}</div>
              @if (val["severity"]; as sev) {
                <span uiSeverity [s]="sev"></span>
              }
            </td>
            <td class="num text-right whitespace-nowrap text-fg-2">{{ val["measured"] ?? "—" }}</td>
            <td class="min-w-[130px]">
              <ui-photo-evidence [it]="it" [claimId]="claimId()" />
            </td>
            <td class="text-right">
              <ui-decision-control [claimId]="claimId()" stage="adjuster" [subject]="it.subject" [options]="OPTIONS" [current]="it.decision" [canDecide]="canAct()" [itemLabel]="label" />
              <div class="mt-1.5 flex justify-end">
                <ui-source-button [refs]="it.refs" [documentId]="it.document_id" [title]="label" [value]="val['component']" />
              </div>
            </td>
          </tr>
        }
      </tbody>
    </table>
  `,
})
export class InventoryTable {
  readonly items = input.required<InventoryItemT[]>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  protected readonly OPTIONS = OPTIONS;
  protected readonly itemLabel = itemLabel;
  protected readonly min = Math.min;
  protected rowCls(it: InventoryItemT) {
    return cx("reveal align-top", it.pre_existing && "bg-warn-soft/40");
  }
  protected idCls(it: InventoryItemT) {
    return cx("mono-id mt-px shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-medium", it.item_id ? "bg-surface-3 text-fg-2" : "bg-warn-soft text-warn");
  }
  protected contText(it: InventoryItemT) {
    return it.continuation.map((c) => c.text).join(" ");
  }
}

/** An inventory item's proof in its review row (calm review, 2 Dec 2026): where, what damage and how much, what the
 *  report notes, the photos it cites or the AI matched, and the source line in the report.
 * Drawn by the review list: { component: ItemProof, inputs: { it, claimId } } */
@Component({
  selector: "ui-item-proof",
  imports: [RouterLink, SourceButton, Severity, PhotoEvidence],
  host: { class: "block space-y-2.5", "[attr.title]": "null" },
  template: `
    <dl class="grid max-w-2xl grid-cols-1 gap-2 sm:grid-cols-3">
      <div class="rounded-lg bg-surface-2 px-3 py-2">
        <dt class="text-[11.5px] text-fg-3">Location</dt>
        <dd class="mt-0.5 text-[13.5px] text-pretty text-fg">
          @if (val()["location"]; as loc) {
            {{ loc }}
          } @else {
            <span class="text-fg-3">Not read</span>
          }
        </dd>
      </div>
      <div class="rounded-lg bg-surface-2 px-3 py-2">
        <dt class="text-[11.5px] text-fg-3">Damage</dt>
        <dd class="mt-0.5 text-[13.5px] text-pretty text-fg">
          @if (val()["damage_type"]; as dt) {
            {{ dt }}
            @if (val()["severity"]; as sev) {
              <span uiSeverity [s]="sev"></span>
            }
          } @else {
            <span class="text-fg-3">Not read</span>
          }
        </dd>
      </div>
      <div class="rounded-lg bg-surface-2 px-3 py-2">
        <dt class="text-[11.5px] text-fg-3">Measured</dt>
        <dd class="mt-0.5 text-[13.5px] text-pretty text-fg">
          @if (val()["measured"]; as ms) {
            <span class="num">{{ ms }}</span>
          } @else {
            <span class="text-fg-3">Not read</span>
          }
        </dd>
      </div>
    </dl>
    @if (it().pre_existing) {
      <p class="text-[12.5px] text-pretty text-warn">The report notes pre-existing damage for this item.</p>
    }
    @if (it().continuation.length > 0) {
      <p class="text-[12px] text-pretty text-fg-3" title="A wrapped line of the report table that the model read as its own row.">Next line of the report table: “{{ contText() }}”</p>
    }
    <ui-photo-evidence [it]="it()" [claimId]="claimId()" />
    <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs">
      <ui-source-button [refs]="it().refs" [documentId]="it().document_id" [title]="label()" [value]="val()['component']" />
      @if (it().needs_review && it().review_status === "unreviewed") {
        <a [routerLink]="['/claims', claimId(), 'documents', it().document_id]" class="link">Check the reading</a>
      }
    </div>
  `,
})
export class ItemProof {
  readonly it = input.required<InventoryItemT>();
  readonly claimId = input.required<string>();
  protected readonly val = computed(() => this.it().values);
  protected readonly label = computed(() => itemLabel(this.it()));
  protected readonly contText = computed(() => this.it().continuation.map((c) => c.text).join(" "));
}

/** The report's fields to check, in place in the readings row. { component: ReadingsPanel, inputs: { fields, claimId, canReview, docId } } */
@Component({
  selector: "ui-readings-panel",
  imports: [RouterLink, FieldTable],
  host: { class: "block space-y-2", "[attr.title]": "null" },
  template: `
    <ui-field-table [fields]="fields()" [claimId]="claimId()" [canReview]="canReview()" />
    <a [routerLink]="['/claims', claimId(), 'documents', docId()]" class="link inline-flex text-xs">Open the report</a>
  `,
})
export class ReadingsPanel {
  readonly fields = input.required<FieldT[]>();
  readonly claimId = input.required<string>();
  readonly canReview = input.required<boolean>();
  readonly docId = input.required<string>();
}

/** <ui-reserve-card [r]="v.reserve" />  Host: display: contents (React's root is a Card). */
@Component({
  selector: "ui-reserve-card",
  imports: [UI, SourceButton, VarianceGauge],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard title="Reserve check" [subtitle]="r().basis + ' · band ±' + r().band_pct + '%'">
      @if (r().refs.length > 0) {
        <ui-source-button slot="actions" [refs]="r().refs" title="Recommended reserve" [value]="money(r().amount)" />
      }
      <div class="flex items-end justify-between gap-4">
        <div>
          <div class="num text-[30px] leading-none font-semibold text-fg">
            @if (r().amount) {
              <span uiAmount [value]="money(r().amount, true)"></span>
            } @else {
              —
            }
          </div>
          <div class="mt-1.5 text-xs text-fg-3">Recommended indemnity reserve{{ r().date ? " · " + date(r().date) : "" }}</div>
        </div>
        @if (r().expense; as ex) {
          <div class="text-right">
            <div class="num text-lg font-semibold text-fg-2">{{ money(ex) }}</div>
            <div class="text-xs text-fg-3">Expense reserve</div>
          </div>
        }
      </div>
      @if (r().comparisons.length > 0) {
        <ul class="mt-6 space-y-5">
          @for (c of r().comparisons; track c.label) {
            <li>
              <div class="mb-1 flex items-baseline justify-between gap-3 text-[13px]">
                <span class="min-w-0 truncate text-fg-2" [attr.title]="c.label">vs {{ c.label }}</span>
                <span [class]="cx('num shrink-0 font-medium', c.within ? 'text-ok' : 'text-warn')">{{ signed(c.variance) }} · {{ signedPct(c.variance_pct) }}</span>
              </div>
              <ui-variance-gauge [pct]="c.variance_pct" [band]="r().band_pct" [within]="c.within" />
              <div class="mt-2 flex items-center justify-between gap-2 text-[11px] text-fg-3">
                <span>{{ money(c.amount) }} · {{ c.within ? "within band" : "outside band" }}</span>
                @if (c.refs.length > 0) {
                  <ui-source-button [refs]="c.refs" [title]="c.label" [value]="money(c.amount)" />
                }
              </div>
            </li>
          }
        </ul>
      } @else {
        <p class="mt-4 text-xs text-fg-3">No FNOL amount or estimate to compare with yet.</p>
      }
      <p class="mt-5 border-t border-line pt-3 text-xs text-pretty text-fg-3">{{ r().note }} How this was found: rule set {{ r().rule_version }}.</p>
    </section>
  `,
})
export class ReserveCard {
  readonly r = input.required<ReserveT>();
  protected readonly money = money;
  protected readonly date = date;
  protected readonly signed = signed;
  protected readonly signedPct = signedPct;
  protected readonly cx = cx;
}

/** <ui-all-findings [findings]="v.findings" [claimId]="id" [canAct]="canAct" />  Host: display: contents (a Card). */
@Component({
  selector: "ui-all-findings",
  imports: [UI, FindingList],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard title="Findings" subtitle="Rules flag, a person decides. Resolve or dismiss each with a reason." flush>
      @if (!groups().length) {
        <ui-finding-list [findings]="EMPTY" [claimId]="claimId()" [canAct]="canAct()" />
      } @else {
        <div class="divide-y divide-line">
          @for (g of groups(); track g.key) {
            <section class="px-5 py-4">
              <h3 class="mb-1 flex items-center gap-2 text-[12.5px] font-medium text-fg-2">
                {{ g.label }}
                <span class="num text-fg-3">{{ g.items.length }}</span>
              </h3>
              @if (g.note) {
                <p class="mb-2.5 text-xs text-pretty text-fg-3">{{ g.note }}</p>
              }
              <ui-finding-list [findings]="g.items" [claimId]="claimId()" [canAct]="canAct()" />
            </section>
          }
        </div>
      }
    </section>
  `,
})
export class AllFindings {
  readonly findings = input.required<FindingT[]>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  protected readonly EMPTY = EMPTY_FINDINGS;
  protected readonly groups = computed(() => grouped(this.findings()));
}
