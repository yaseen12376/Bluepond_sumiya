/* frontend/src/pages/Reports.tsx (only the parts the Leadership Dashboard uses)
 *
 * Leadership report tabs (PRD v2.1 §3.3): the settlement register, AI quality and review productivity views, shown as tabs
 * of the Leadership Dashboard, read from the same audited records the claim screens use. Money arrives as exact decimal
 * strings and is only formatted here; Number() is used for bar and ring geometry, never for arithmetic on amounts.
 *
 * Not ported: React no longer routes /reports (it redirects to the Leadership Dashboard), so the Reports page component
 * and `ExceptionsTab` (with its `SplitBar`) are left out. */
import { Component, computed, input, signal } from "@angular/core";
import { RouterLink } from "@angular/router";
import {
  LucideBadgeCheck,
  LucideCpu,
  LucideDownload,
  LucideFileArchive,
  LucideFileText,
  LucideGauge,
  LucideLandmark,
  LucideListChecks,
  LucideTimer,
  LucideUsers,
} from "@lucide/angular";
import { ago, dateTime, pct, titleCase } from "../lib/format";
import type { EvalRun, RegisterRow, ReportFile, ReportsT } from "../lib/types";
import { Amt } from "../components/finance";
import { btnClass, cx } from "../ui/cx";
import { Figure, Figures } from "../ui/figures";
import { BarList, Donut, Ring, type BarItem, type Seg } from "../ui/motion";
import { Pill } from "../ui/pill";
import { Slot } from "../ui/slot";
import { Empty } from "../ui/states";
import { Card } from "../ui/surfaces";

/** Hours as a short duration. */
export function dur(h: number | null | undefined): string {
  if (h === null || h === undefined) return "—";
  if (h * 60 < 1) return "under 1 min";
  if (h < 1) return `${Math.round(h * 60)} min`;
  if (h < 48) return `${h.toFixed(1)} h`;
  return `${(h / 24).toFixed(1)} days`;
}

export const LEVEL_TONE: Record<string, string> = {
  approved: "bg-ok text-surface",
  pending: "bg-warn-soft text-warn ring-1 ring-inset ring-warn/30",
  rejected: "bg-danger text-surface",
  info_requested: "bg-accent-soft text-accent ring-1 ring-inset ring-accent/30",
  not_started: "bg-surface-3 text-fg-3",
};

/** The approval chain as L1, L2 … discs. <ui-chain [levels]="r.levels" />. Host: display: contents (the root is the chain
 * or the dash). */
@Component({
  selector: "ui-chain",
  host: { class: "contents" },
  template: `
    @if (!levels().length) {
      <span class="text-fg-3">—</span>
    } @else {
      <span class="inline-flex items-center gap-1">
        @for (l of levels(); track l.level) {
          <span [attr.title]="tip(l)" [class]="cls(l.status)">L{{ l.level }}</span>
        }
      </span>
    }
  `,
})
export class Chain {
  readonly levels = input.required<RegisterRow["levels"]>();
  protected tip(l: RegisterRow["levels"][number]): string {
    return `L${l.level} ${l.label}: ${titleCase(l.status)}${l.by ? ` by ${l.by}` : ""}${l.at ? `, ${dateTime(l.at)} UTC` : ""}`;
  }
  protected cls(status: string): string {
    return cx("grid size-6 place-items-center rounded-full text-[10px] font-semibold", LEVEL_TONE[status] ?? LEVEL_TONE["not_started"]);
  }
}

/* ---------- settlement report ---------- */

/** The settlement register table. <ui-register [s]="d.settlement" />. Host: display: contents (the root is the empty
 * state or the scrolling table). */
@Component({
  selector: "ui-register",
  imports: [RouterLink, Amt, Chain, Pill, Empty, Slot, LucideLandmark],
  host: { class: "contents" },
  template: `
    @if (!s().rows.length) {
      <ui-empty title="No settlement calculations yet">
        <svg slot="icon" lucideLandmark class="size-6"></svg>
        A claim appears here once its settlement is calculated on the Settlement & Approval screen.
      </ui-empty>
    } @else {
      <div class="overflow-x-auto">
        <table class="tbl">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Status</th>
              <th class="text-right">Recommended</th>
              <th class="text-right">Approved</th>
              <th class="text-right">Paid</th>
              <th>Approvals</th>
              <th>Time to approve</th>
              <th class="text-right">Adjustments</th>
            </tr>
          </thead>
          <tbody>
            @for (r of s().rows; track r.claim_id) {
              @let ext = extRef(r);
              <tr>
                <td>
                  <a [routerLink]="['/claims', r.claim_id, 'settlement']" class="link font-mono text-xs font-semibold">{{ r.claim_id }}</a>
                  <div class="max-w-[16rem] truncate text-xs text-fg-3">{{ r.insured_name ?? "—" }}</div>
                </td>
                <td>
                  <span uiPill [status]="r.status">{{ r.status_label }}</span>
                </td>
                <td class="text-right">
                  <span uiAmt [v]="r.recommended"></span>
                  @if (r.calculation_status && r.calculation_status !== "approved") {
                    <div class="text-[11px] text-fg-3">{{ titleCase(r.calculation_status) }}</div>
                  }
                </td>
                <td class="text-right">
                  <span uiAmt [v]="r.approved" strong></span>
                </td>
                <td class="text-right">
                  @if (r.paid) {
                    <span uiAmt [v]="r.paid" class="text-ok"></span>
                  } @else if (r.processing) {
                    <span class="text-xs text-warn"><span uiAmt [v]="r.processing"></span> processing</span>
                  } @else {
                    <span class="text-fg-3">—</span>
                  }
                  @if (ext) {
                    <div class="font-mono text-[11px] text-fg-3">{{ ext }}</div>
                  }
                </td>
                <td>
                  <ui-chain [levels]="r.levels" />
                </td>
                <td class="text-fg-2">{{ dur(r.approval_hours) }}</td>
                <td class="text-right">
                  @if (r.adjustments) {
                    <span uiAmt [v]="r.adjustments_total"></span>
                    <div class="text-[11px] text-fg-3">{{ r.adjustments }} confirmed</div>
                  } @else {
                    <span class="text-fg-3">—</span>
                  }
                </td>
              </tr>
            }
          </tbody>
          <tfoot>
            <tr class="border-t border-line font-semibold text-fg">
              <td colspan="2" class="text-sm">Total, {{ s().rows.length }} claim{{ s().rows.length === 1 ? "" : "s" }}</td>
              <td class="text-right">
                <span uiAmt [v]="s().totals.recommended"></span>
              </td>
              <td class="text-right">
                <span uiAmt [v]="s().totals.approved" strong></span>
              </td>
              <td class="text-right">
                <span uiAmt [v]="s().totals.paid" class="text-ok"></span>
              </td>
              <td colspan="2" class="text-xs font-normal text-fg-3">Median {{ dur(s().median_approval_hours) }}</td>
              <td class="text-right">
                <span uiAmt [v]="s().totals.adjustments"></span>
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    }
  `,
})
export class Register {
  readonly s = input.required<ReportsT["settlement"]>();
  protected readonly dur = dur;
  protected readonly titleCase = titleCase;
  protected extRef(r: RegisterRow): string | null | undefined {
    return r.payments.find((p) => p.external_ref)?.external_ref;
  }
}

/** One generated file. <li uiFileRow [f]="f" [i]="i"></li> */
@Component({
  selector: "li[uiFileRow]",
  imports: [RouterLink, Pill, LucideDownload, LucideFileArchive, LucideFileText],
  host: { class: "reveal flex flex-wrap items-center gap-3 py-3", "[style.--i]": "ix()" },
  template: `
    <span [class]="iconCls()">
      @if (f().kind === "report") {
        <svg lucideFileText class="size-4"></svg>
      } @else {
        <svg lucideFileArchive class="size-4"></svg>
      }
    </span>
    <div class="min-w-0 flex-1">
      <div class="flex flex-wrap items-center gap-x-2 text-sm">
        <span class="font-medium text-fg">{{ f().kind === "report" ? "Final report" : "Claim pack" }}</span>
        <a [routerLink]="['/claims', f().claim_id, 'settlement']" class="link font-mono text-xs">{{ f().claim_id }}</a>
        <span class="truncate text-xs text-fg-3">{{ f().insured_name }}</span>
      </div>
      <div class="mt-0.5 text-xs text-fg-3">
        {{ dateTime(f().at) }} UTC by {{ f().by ?? "—" }}
        @if (f().sha256) {
          <span class="font-mono text-fg-3" [attr.title]="'sha256 ' + f().sha256">{{ " · " }}sha256 {{ f().sha256!.slice(0, 10) }}…</span>
        }
      </div>
    </div>
    @if (f().url) {
      <a [href]="f().url" download [class]="dlCls">
        <svg lucideDownload class="size-3.5"></svg> {{ f().kind === "report" ? "PDF" : "ZIP" }}
      </a>
    } @else {
      <span uiPill tone="slate">{{ f().latest ? "File missing" : "Superseded" }}</span>
    }
  `,
})
export class FileRow {
  readonly f = input.required<ReportFile>();
  readonly i = input.required<number>();
  protected readonly dateTime = dateTime;
  protected readonly dlCls = btnClass("secondary", "sm");
  protected readonly ix = computed(() => Math.min(this.i(), 8));
  protected readonly iconCls = computed(() =>
    cx(
      "grid size-9 shrink-0 place-items-center rounded-[10px] ring-1 ring-inset",
      this.f().latest ? "bg-surface-2 text-fg-2 ring-line" : "bg-surface-2 text-fg-3 ring-line",
    ),
  );
}

/** <ui-settlement-tab [d]="rep" /> */
@Component({
  selector: "ui-settlement-tab",
  imports: [Card, Pill, Slot, Empty, Amt, Register, FileRow, LucideLandmark, LucideListChecks, LucideFileArchive],
  host: { class: "block space-y-5" },
  template: `
    @let s = d().settlement;
    <section
      uiCard
      title="Settlement register"
      subtitle="Recommended is the latest calculation; approved is the latest fully approved one; paid counts confirmed payments only."
      flush
    >
      <svg slot="icon" lucideLandmark class="size-4"></svg>
      <span slot="actions" uiPill tone="amber">{{ d().ruleset }}</span>
      <ui-register [s]="s" />
    </section>
    <div class="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)] *:min-w-0">
      <section uiCard title="Adjustment reasons" subtitle="Reviewer-confirmed estimate flags, the only variances a settlement deducts" flush>
        <svg slot="icon" lucideListChecks class="size-4"></svg>
        @if (s.adjustments.length) {
          <div class="overflow-x-auto">
            <table class="tbl">
              <thead>
                <tr>
                  <th>Claim</th>
                  <th>Adjustment</th>
                  <th class="text-right">Amount</th>
                  <th>Reason</th>
                  <th>Reviewer</th>
                </tr>
              </thead>
              <tbody>
                @for (a of s.adjustments; track a.finding_id) {
                  <tr>
                    <td class="font-mono text-xs whitespace-nowrap">{{ a.claim_id }}</td>
                    <td>
                      <div class="text-fg">{{ a.category_label ?? titleCase(a.category) }}</div>
                      <div class="max-w-[18rem] truncate text-xs text-fg-3" [attr.title]="a.title">
                        @if (a.line) {
                          <span class="font-mono">{{ a.line }} · </span>
                        }
                        {{ a.title }}
                      </div>
                    </td>
                    <td class="text-right">
                      <span uiAmt [v]="a.amount"></span>
                    </td>
                    <td class="max-w-[16rem] text-xs text-fg-2">{{ a.reason ?? "—" }}</td>
                    <td class="text-xs whitespace-nowrap text-fg-2">{{ a.by ?? "—" }}</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        } @else {
          <ui-empty title="No confirmed adjustments">Open flags are potential variances and are never deducted.</ui-empty>
        }
      </section>
      <section uiCard title="Final reports and claim packs" subtitle="Each file's sha256 is in the audit trail; older versions stay listed" bodyClass="py-1">
        <svg slot="icon" lucideFileArchive class="size-4"></svg>
        @if (d().files.length) {
          <ul class="divide-y divide-line">
            @for (f of d().files; track f.claim_id + "-" + f.kind + "-" + f.at; let i = $index) {
              <li uiFileRow [f]="f" [i]="i"></li>
            }
          </ul>
        } @else {
          <ui-empty title="Nothing generated yet">The final report and the claim pack are created at closure.</ui-empty>
        }
      </section>
    </div>
  `,
})
export class SettlementTab {
  readonly d = input.required<ReportsT>();
  protected readonly titleCase = titleCase;
}

/* ---------- AI quality report ---------- */

/** One model's evaluation run. <ui-eval-card [e]="e" [i]="i" /> */
@Component({
  selector: "ui-eval-card",
  imports: [Ring],
  host: { class: "reveal block rounded-xl bg-surface-2 p-4 ring-1 ring-line", "[style.--i]": "i()" },
  template: `
    <div class="flex items-center gap-4">
      <ui-ring [value]="e().field_accuracy ?? 0" [size]="76" [stroke]="8">
        <span class="num text-base font-semibold text-fg">{{ pct(e().field_accuracy) }}</span>
      </ui-ring>
      <div class="min-w-0">
        <div class="font-mono text-sm font-semibold text-fg">{{ e().model }}</div>
        <div class="text-xs text-fg-3">Field accuracy · {{ e().documents }} documents · images {{ e().images ?? "—" }}</div>
        <div class="text-[11px] text-fg-3">
          Run {{ e().started ?? "—" }}
          @if (e().extract_seconds !== null) {
            {{ " · " + dur(e().extract_seconds! / 3600) + " extracting" }}
          }
        </div>
      </div>
    </div>
    <dl class="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
      @for (r of rows(); track r[0]) {
        <div class="flex justify-between gap-2">
          <dt class="text-fg-3">{{ r[0] }}</dt>
          <dd class="num font-medium text-fg">{{ r[1] }}</dd>
        </div>
      }
    </dl>
  `,
})
export class EvalCard {
  readonly e = input.required<EvalRun>();
  readonly i = input.required<number>();
  protected readonly pct = pct;
  protected readonly dur = dur;
  protected readonly rows = computed<[string, string][]>(() => {
    const e = this.e();
    return [
      ["Table cells", pct(e.cell_accuracy)],
      ["Document class", pct(e.class_accuracy)],
      ["Verified precision", pct(e.verified_precision)],
      ["Digital / scanned", `${pct(e.digital)} / ${pct(e.scanned)}`],
      ["Wrong values", `${e.wrong} of ${e.fields}`],
      ["Missed values", `${e.missed} of ${e.fields}`],
    ];
  });
}

const CONF_COLORS = ["var(--rd)", "var(--am)", "var(--bd2)", "color-mix(in oklab, var(--ac) 50%, var(--sf3))", "var(--ac)"];

/** <ui-ai-tab [d]="rep" /> */
@Component({
  selector: "ui-ai-tab",
  imports: [Card, Empty, Slot, Donut, BarList, EvalCard, LucideGauge, LucideBadgeCheck, LucideCpu],
  host: { class: "block space-y-5" },
  template: `
    @let a = d().ai;
    <section
      uiCard
      title="Extraction quality on the labelled sample set"
      subtitle="Synthetic CLM-78452 documents with ground truth, scored by python -m app.eval. Verified precision: of the values the evidence check marked verified, the share that were right."
    >
      <svg slot="icon" lucideGauge class="size-4"></svg>
      @if (a.evals.length) {
        <div class="grid gap-4 md:grid-cols-2 *:min-w-0">
          @for (e of a.evals; track e.model + "-" + e.images; let i = $index) {
            <ui-eval-card [e]="e" [i]="i" />
          }
        </div>
      } @else {
        <ui-empty title="No evaluation runs yet">
          From backend/, run <code class="rounded bg-surface-3 px-1 text-xs">python -m app.eval --model qwen3.5:9b</code>
        </ui-empty>
      }
    </section>
    <div class="grid gap-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] *:min-w-0">
      <section uiCard title="Human review of AI output" subtitle="Current values (superseded runs excluded)">
        <svg slot="icon" lucideBadgeCheck class="size-4"></svg>
        <div class="flex flex-wrap items-center gap-6">
          <ui-donut [segs]="segs()" [size]="176" [stroke]="20" [active]="hover()" (activeChange)="hover.set($event)">
            <div>
              <div class="num text-2xl font-semibold text-fg">{{ shown() ? shown()!.value : a.outputs }}</div>
              <div class="max-w-[7rem] text-[11px] text-fg-3">{{ shown() ? shown()!.label : "AI outputs" }}</div>
            </div>
          </ui-donut>
          <ul class="min-w-0 flex-1 space-y-1.5 text-sm">
            @for (s of segs(); track s.key) {
              <li
                (mouseenter)="hover.set(s.key)"
                (mouseleave)="hover.set(null)"
                [class]="'flex items-center justify-between gap-3 rounded-md px-1.5 py-0.5' + (hover() === s.key ? ' bg-surface-2' : '')"
              >
                <span class="flex items-center gap-2 text-fg-2">
                  <span class="size-2.5 rounded-full" [style.background]="s.color"></span>
                  {{ s.label }}
                </span>
                <span class="num font-semibold text-fg">{{ s.value }}</span>
              </li>
            }
          </ul>
        </div>
        <div class="mt-5 grid grid-cols-3 gap-3 border-t border-line pt-4 text-center *:min-w-0">
          <div>
            <div class="num text-lg font-semibold text-fg">{{ pct(a.correction_rate) }}</div>
            <div class="text-[11px] text-fg-3">corrected, of {{ a.reviewed }} reviewed</div>
          </div>
          <div>
            <div class="num text-lg font-semibold text-fg">{{ pct(a.rejection_rate) }}</div>
            <div class="text-[11px] text-fg-3">rejected (false positives)</div>
          </div>
          <div>
            <div class="num text-lg font-semibold text-fg">{{ a.filled_blank }}</div>
            <div class="text-[11px] text-fg-3">blanks a reviewer filled (missed)</div>
          </div>
        </div>
      </section>
      <div class="space-y-5">
        <section uiCard title="Confidence distribution" subtitle="Model-reported confidence, before the evidence check">
          <svg slot="icon" lucideCpu class="size-4"></svg>
          <ul uiBarList [items]="conf()"></ul>
        </section>
        <section uiCard title="By output type" flush>
          <table class="tbl">
            <thead>
              <tr>
                <th>Type</th>
                <th class="text-right">Outputs</th>
                <th class="text-right">Waiting</th>
                <th class="text-right">Reviewed</th>
              </tr>
            </thead>
            <tbody>
              @for (t of a.by_type; track t.type) {
                <tr>
                  <td class="text-fg">{{ t.label }}</td>
                  <td class="text-right tabular">{{ t.count }}</td>
                  <td [class]="'text-right tabular ' + (t.waiting ? 'font-semibold text-warn' : 'text-fg-3')">{{ t.waiting }}</td>
                  <td class="text-right tabular">{{ t.reviewed }}</td>
                </tr>
              }
            </tbody>
          </table>
          <div class="flex flex-wrap gap-1.5 border-t border-line px-5 py-3">
            @for (m of a.models; track m.model) {
              <span class="chip font-mono">{{ m.model }} · {{ m.count }}</span>
            }
          </div>
        </section>
      </div>
    </div>
  `,
})
export class AiTab {
  readonly d = input.required<ReportsT>();
  protected readonly pct = pct;
  protected readonly hover = signal<string | null>(null);
  protected readonly segs = computed<Seg[]>(() => {
    const a = this.d().ai;
    return [
      { key: "rule", label: "Verified by rules", value: a.rule_verified, color: "color-mix(in oklab, var(--ac) 42%, var(--sf3))" },
      { key: "waiting", label: "Waiting for a person", value: a.waiting, color: "var(--am)" },
      { key: "accepted", label: "Accepted", value: a.by_status.accepted, color: "var(--gn)" },
      { key: "corrected", label: "Corrected", value: a.by_status.corrected, color: "var(--ac)" },
      { key: "rejected", label: "Rejected", value: a.by_status.rejected, color: "var(--rd)" },
    ];
  });
  protected readonly shown = computed(() => this.segs().find((s) => s.key === this.hover()));
  protected readonly conf = computed<BarItem[]>(() =>
    this.d().ai.confidence.map((c, i) => ({ key: c.band, label: c.band, value: c.count, color: CONF_COLORS[i] })),
  );
}

/* ---------- review productivity report ---------- */

/** <ui-productivity-tab [d]="rep" /> */
@Component({
  selector: "ui-productivity-tab",
  imports: [Card, Empty, Slot, Figures, Figure, LucideTimer, LucideUsers],
  host: { class: "block space-y-5" },
  template: `
    @let p = d().productivity;
    @let rw = p.rework;
    <section
      uiCard
      title="Stage cycle time"
      subtitle="Median time from a stage starting to its sign-off, over stages with both times recorded"
      flush
    >
      <svg slot="icon" lucideTimer class="size-4"></svg>
      <div class="overflow-x-auto">
        <table class="tbl">
          <thead>
            <tr>
              <th>Stage</th>
              <th class="text-right">Done</th>
              <th class="text-right">In progress</th>
              <th class="text-right">Blocked</th>
              <th class="text-right">AI items waiting</th>
              <th class="text-right">Median time</th>
            </tr>
          </thead>
          <tbody>
            @for (s of p.stages; track s.stage) {
              <tr>
                <td class="font-medium text-fg">{{ s.label }}</td>
                <td class="text-right tabular">{{ s.completed }}</td>
                <td class="text-right tabular">{{ s.active }}</td>
                <td [class]="'text-right tabular ' + (s.blocked ? 'font-semibold text-danger' : 'text-fg-3')">{{ s.blocked }}</td>
                <td [class]="'text-right tabular ' + (s.waiting_items ? 'font-semibold text-warn' : 'text-fg-3')">{{ s.waiting_items }}</td>
                <td class="text-right whitespace-nowrap text-fg-2">
                  {{ dur(s.median_hours) }}@if (s.timed > 0) {
                    <span class="ml-1 text-[11px] text-fg-3">n={{ s.timed }}</span>
                  }
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    </section>
    <div uiFigures [cols]="5">
      <div uiFigure [i]="0" id="rw-stages" label="Stages reopened" [value]="rw.stages_reopened"></div>
      <div uiFigure [i]="1" id="rw-claims" label="Claims reopened" [value]="rw.claims_reopened"></div>
      <div uiFigure [i]="2" id="rw-decisions" label="Decisions withdrawn" [value]="rw.decisions_withdrawn"></div>
      <div uiFigure [i]="3" id="rw-reviews" label="Reviews reset" [value]="rw.reviews_reset"></div>
      <div uiFigure [i]="4" id="rw-docs" label="Documents re-read" [value]="rw.documents_reprocessed"></div>
    </div>
    <section uiCard title="Reviewer throughput" subtitle="Actions people took on claims, from the audit trail" flush>
      <svg slot="icon" lucideUsers class="size-4"></svg>
      @if (p.people.length) {
        <div class="overflow-x-auto">
          <table class="tbl">
            <thead>
              <tr>
                <th>Person</th>
                <th class="text-right">Actions</th>
                <th class="text-right">Claims</th>
                <th>What they did</th>
                <th>Last active</th>
              </tr>
            </thead>
            <tbody>
              @for (u of p.people; track u.name) {
                <tr>
                  <td>
                    <div class="font-medium text-fg">{{ u.name }}</div>
                    <div class="text-[11px] text-fg-3">{{ u.role }}</div>
                  </td>
                  <td class="text-right tabular font-semibold">{{ u.actions }}</td>
                  <td class="text-right tabular">{{ u.claims }}</td>
                  <td>
                    <div class="flex flex-wrap gap-1">
                      @for (g of u.groups; track g.label) {
                        <span class="chip">{{ g.label }} {{ g.count }}</span>
                      }
                    </div>
                  </td>
                  <td class="text-xs whitespace-nowrap text-fg-3" [attr.title]="dateTime(u.last)">{{ ago(u.last) }}</td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      } @else {
        <ui-empty title="No reviewer actions yet" />
      }
    </section>
  `,
})
export class ProductivityTab {
  readonly d = input.required<ReportsT>();
  protected readonly dur = dur;
  protected readonly dateTime = dateTime;
  protected readonly ago = ago;
}
