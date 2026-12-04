import { Component, computed, input } from "@angular/core";
import { RouterLink } from "@angular/router";
import { LucideCircleCheck, LucideFileSearch } from "@lucide/angular";
import { date, money } from "../../lib/format";
import type { EvidenceGroupT, ExpertInvoiceT } from "../../lib/types/settlement";
import { DecidedFold, DiscrepancyBlock, Elsewhere } from "../../components/Discrepancy";
import { SourceButton } from "../../components/Evidence";
import { isOpenFinding } from "../../components/review";
import { byPerson, genericRow } from "../../components/reviewlist/ReviewList";
import type { ReviewGroupVM, ReviewRowVM, WaitingVM } from "../../components/reviewlist/model";
import { UI } from "../../ui/index";
import { injectDiscrepancies } from "../../queries/discrepancies";
import { injectSupportingView } from "../../queries/settlement";
import { injectClaim } from "./claim-context";
import { Financials } from "./Financials";

/* frontend/src/pages/claim/Supporting.tsx.
 *
 * Stage 5, Supporting Reports & Invoices (PRD v2.1 §12): one line per report grouped by peril, the evidence still missing,
 * expert invoices against the fee the adjuster report states, and invoices waiting for an estimate. The invoice lines,
 * leakage and payments are the Financials screen below it. A later invoice updates invoice findings only.
 * disc-v1 (1 Dec 2026): "Discrepancies to decide" comes first in Needs you: the photos that differ from the text about
 * them and the documents that differ, side by side (components/Discrepancy.ts). An expert fee that differs from its
 * invoice is one of them, so its own row here gives way to the card. */

/** <section uiEvidenceGroup [g]="g"></section> */
@Component({
  selector: "section[uiEvidenceGroup]",
  imports: [SourceButton, LucideCircleCheck],
  host: { class: "block px-5 py-4 sm:px-6" },
  template: `
    <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
      <h4 class="text-[13.5px] font-semibold text-fg">{{ g().label }}</h4>
      @if (g().reported) {
        <span class="chip">Reported peril</span>
      }
    </div>
    @if (g().reports.length > 0) {
      <ul class="mt-2 space-y-2">
        @for (r of g().reports; track r.document_id) {
          <li class="flex flex-wrap items-start gap-x-3 gap-y-1 text-[13.5px] text-fg-2">
            <span class="min-w-0 flex-1 basis-[280px] text-pretty">{{ r.one_line }}</span>
            <span class="flex shrink-0 items-center gap-3 text-[12px] text-fg-3">
              @if (r.date) {
                <span>{{ date(r.date) }}</span>
              }
              <ui-source-button [refs]="r.refs" [documentId]="r.document_id" [title]="r.kind_label + ' report'" [value]="r.company" />
            </span>
          </li>
        }
      </ul>
    } @else {
      <p class="mt-1.5 text-[13px] text-fg-3">No report of this kind received.</p>
    }
    @if (g().received.length > 0) {
      <p class="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-fg-3">
        @for (x of g().received; track x.key) {
          <span class="inline-flex items-center gap-1"><svg lucideCircleCheck class="size-3.5 text-ok" aria-hidden="true"></svg> {{ x.label }}</span>
        }
      </p>
    }
  `,
})
export class EvidenceGroup {
  readonly g = input.required<EvidenceGroupT>();
  protected readonly date = date;
}

/** The proof of an expert invoice row. { component: ExpertPanel, inputs: { e } } */
@Component({
  selector: "ui-expert-panel",
  imports: [SourceButton],
  host: { class: "block space-y-2", "[attr.title]": "null" },
  template: `
    <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{{ text() }}</p>
    <div class="flex flex-wrap items-center gap-2 text-xs">
      <ui-source-button [refs]="refs()" [documentId]="e().document_id" [title]="'Invoice ' + (e().invoice ?? '')" [value]="e().amount" />
    </div>
  `,
})
export class ExpertPanel {
  readonly e = input.required<ExpertInvoiceT>();
  protected readonly refs = computed(() => [...this.e().refs, ...(this.e().expert_refs ?? [])]);
  protected readonly text = computed(() => {
    const e = this.e();
    return e.status === "fee_differs"
      ? `${e.vendor} bills ${money(e.amount, true)}; the report states ${money(e.fee, true)} for ${e.expert}. Review the engagement and scope. The invoice is not assumed invalid.`
      : `${e.vendor} looks like an expert fee, but the adjuster report does not name it. Review the engagement; the fee is not assumed invalid.`;
  });
}

/** A missing report notice. { component: WaitMissing, inputs: { label, peril } }  Host: display: contents. */
@Component({
  selector: "ui-wait-missing",
  host: { class: "contents", "[attr.title]": "null" },
  template: `{{ label() }} not received <span class="text-fg-3">· {{ peril() }}. Request it, or note why it is not needed.</span>`,
})
export class WaitMissing {
  readonly label = input.required<string>();
  readonly peril = input.required<string>();
}

/** The "Documents" link of a notice. { component: WaitDocsLink, inputs: { claimId } }  Host: display: contents. */
@Component({
  selector: "ui-wait-docs-link",
  imports: [RouterLink],
  host: { class: "contents", "[attr.title]": "null" },
  template: `<a [routerLink]="['/claims', claimId(), 'documents']" class="link shrink-0 text-[12.5px]">Documents</a>`,
})
export class WaitDocsLink {
  readonly claimId = input.required<string>();
}

/** An expert invoice against the fee the adjuster report states, as one review row (calm review, 1 Dec 2026). */
export function expertRow(e: ExpertInvoiceT): ReviewRowVM {
  const differs = e.status === "fee_differs";
  const base = {
    key: e.finding?.id ?? `expert-${e.document_id}`,
    tone: "warn" as const,
    name: `Expert invoice ${e.invoice ?? ""}`.trim(),
    reason: differs
      ? `${money(e.difference?.replace("-", ""), true)} ${e.difference?.startsWith("-") ? "below" : "above"} the fee in the adjuster report`
      : "Not clearly tied to a reported expert",
    amount: e.amount,
    panel: { component: ExpertPanel, inputs: { e } },
  };
  return e.finding ? genericRow(e.finding, base) : { ...base, open: true };
}

@Component({
  selector: "app-supporting",
  imports: [UI, Financials, EvidenceGroup, DiscrepancyBlock, DecidedFold, Elsewhere, LucideFileSearch],
  host: { class: "contents" },
  template: `
    <app-financials
      title="Supporting reports & invoices"
      [extraNeedsCount]="m().discOpen"
      [extraGroups]="m().extraGroups"
      [waiting]="m().waiting"
      [exclude]="m().shownHere"
      [loading]="q.isPending() || dq.isPending()"
    >
      <ng-container slot="after">
        @if (dq.data(); as dv) {
          @if (dv.open.length === 0 && (dv.decided.length > 0 || dv.elsewhere.length > 0)) {
            <section aria-label="Discrepancies" class="block space-y-2">
              <ui-decided-fold [cards]="dv.decided" [claimId]="claim().id" />
              <ui-elsewhere [v]="dv" [claimId]="claim().id" boxClass="px-1" />
            </section>
          }
        }
        @if (q.data(); as v) {
          <section
            uiCard
            title="Supporting reports"
            [subtitle]="v.reports.length ? v.reports.length + ' received, grouped by peril. One line each; open the source for the full report.' : 'No supporting report received yet'"
            flush
          >
            <svg lucideFileSearch slot="icon" class="size-4" aria-hidden="true"></svg>
            @if (v.groups.length > 0) {
              <div class="divide-y divide-line">
                @for (g of v.groups; track g.peril) {
                  <section uiEvidenceGroup [g]="g"></section>
                }
              </div>
            } @else {
              <p class="px-5 py-4 text-[13px] text-fg-3">
                {{ v.peril_label ? "Reported peril: " + v.peril_label + ". " : "" }}Reports such as a plumber, fire, police or weather report appear here with a one-line summary and a link to the source.
              </p>
            }
            <p class="border-t border-line px-5 py-2.5 text-[12px] text-fg-3">{{ v.estimate_untouched }}</p>
          </section>
        }
      </ng-container>
      <!-- one level of blocks, one element per branch: Angular projects a block into a slot only then -->
      @if (openDisc(); as dv) {
        <ng-container slot="needs"><ui-discrepancy-block [v]="dv" [claimId]="claim().id" [i]="0" /></ng-container>
      }
    </app-financials>
  `,
})
export class Supporting {
  protected readonly claim = injectClaim();
  protected readonly q = injectSupportingView(() => this.claim().id);
  protected readonly dq = injectDiscrepancies(() => this.claim().id);
  // the discrepancy block shows only while some are open (React: dq.data && dq.data.open.length > 0)
  protected readonly openDisc = computed(() => {
    const dv = this.dq.data();
    return dv && dv.open.length > 0 ? dv : null;
  });

  protected readonly m = computed(() => {
    const v = this.q.data();
    const dv = this.dq.data();
    const id = this.claim().id;
    // the findings the discrepancy cards carry (an expert fee that differs from its invoice is one of them)
    const onCards = new Set((dv ? [...dv.open, ...dv.decided].flatMap((x) => [x, ...x.also]) : []).map((x) => x.id));
    const missing = (v?.groups ?? []).flatMap((g) => (g.reported ? g.missing.map((x) => ({ ...x, peril: g.label })) : []));
    // an expert fee raised as a discrepancy shows on its card, not twice
    const experts = (v?.expert_invoices ?? [])
      .filter((e) => e.status === "fee_differs" || e.status === "not_tied")
      .filter((e) => !e.finding || (!onCards.has(e.finding.id) && (isOpenFinding(e.finding.status) || byPerson(e.finding))));
    const pending = v?.pending_reconciliation ?? [];
    const extraGroups: ReviewGroupVM[] = experts.length
      ? [{ key: "experts", label: "Expert invoices", shared: "Each against the fee the adjuster report states", rows: experts.map(expertRow) }]
      : [];
    // not decisions: what is still to come in, outside the count and with no buttons
    const waiting: WaitingVM[] = [
      ...missing.map((x) => ({
        key: `${x.peril}-${x.key}`,
        text: { component: WaitMissing, inputs: { label: x.label, peril: x.peril } },
        link: { component: WaitDocsLink, inputs: { claimId: id } },
      })),
      ...(pending.length
        ? [
            {
              key: "pending",
              text:
                (pending.length === 1 ? `Invoice ${pending[0]} waits for an estimate` : `${pending.length} invoices wait for an estimate`) +
                ". Reconciliation is pending; nothing is discarded or flagged meanwhile.",
            },
          ]
        : []),
    ];
    // the findings shown on a discrepancy card or an expert row stay out of the list's "Other checks"
    const shownHere = new Set([...onCards, ...experts.flatMap((e) => (e.finding ? [e.finding.id] : []))]);
    return { extraGroups, waiting, shownHere, discOpen: dv?.counts.open_findings ?? 0 };
  });
}
