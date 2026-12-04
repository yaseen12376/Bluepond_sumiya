import { booleanAttribute, Component, computed, inject, input, signal } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { injectMutation, injectQuery, QueryClient } from "@tanstack/angular-query";
import { LucideCircleCheck, LucideCircleDashed, LucideCircleX, LucideFileText, LucideLoaderCircle } from "@lucide/angular";
import { errText, toast } from "../../core/toast";
import { injectSearch } from "../../core/router";
import { api } from "../../lib/api";
import { andList as and, plural as count } from "../../lib/format";
import { stageLabel } from "../../lib/stages";
import type { CompletenessT, FindingT, FnolCandidateT, InitialReviewT, Ref, ValidationT } from "../../lib/types";
import type { IcrCheck, IcrException, IcrFactRow, IcrT } from "../../lib/types/icr";
import { injectIcr, injectSetDisposition } from "../../queries/icr";
import { SourceButton } from "../../components/Evidence";
import { CompareTable, FieldTable, isOpenFinding } from "../../components/review";
import { byPerson, FindingHow, genericRow, ReviewList } from "../../components/reviewlist/ReviewList";
import {
  findingRow,
  firstSentence,
  quickOn,
  readingsGroup,
  stageProgress,
  type RenderNode,
  type ReviewGroupVM,
  type ReviewRowVM,
  type WaitingVM,
} from "../../components/reviewlist/model";
import { isDone, StageBar } from "../../components/StageControls";
import { StageScreen } from "../../components/StageScreen";
import { btnClass, cx, type Variant } from "../../ui/cx";
import { UI } from "../../ui/index";
import { injectClaim } from "./claim-context";

/* frontend/src/pages/claim/InitialReview.tsx.
 *
 * Initial Claim Review (PRD v2.1 §8, one consolidated module): a compact result, only the exceptions with their proof,
 * the disposition a person confirms, and the extracted details folded. Not a building-component inventory (§8.3). */

type Sec = "fnol" | "policy" | "sov" | "endorsements" | "checks" | "completeness" | "summary";
const SECS: Sec[] = ["fnol", "policy", "sov", "endorsements", "checks", "completeness", "summary"];

@Component({
  selector: "ui-ir-completeness",
  imports: [UI, RouterLink, LucideCircleCheck, LucideCircleDashed, LucideCircleX, LucideFileText, LucideLoaderCircle],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section
      uiCard
      title="Requested documents"
      [subtitle]="items().length ? received() + ' of ' + items().length + ' on file. A missing document blocks the stage that needs it, not this one.' : null"
      flush
    >
      @if (!items().length) {
        <ui-empty title="No document requirements for this claim" />
      } @else {
        <ul class="divide-y divide-line">
          @for (x of items(); track x.doc_type; let i = $index) {
            <li class="reveal flex items-start gap-3 px-5 py-3.5" [style.--i]="i">
              <span class="mt-px shrink-0">
                @switch (x.status) {
                  @case ("received") {<svg lucideCircleCheck role="img" aria-label="Received" class="size-[18px] text-ok"></svg>}
                  @case ("processing") {<svg lucideLoaderCircle role="img" aria-label="Being read" class="size-[18px] animate-spin text-accent"></svg>}
                  @case ("missing") {<svg lucideCircleX role="img" aria-label="Missing" class="size-[18px] text-danger"></svg>}
                  @default {<svg lucideCircleDashed role="img" aria-label="Pending" class="size-[18px] text-fg-3"></svg>}
                }
              </span>
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-2">
                  <span class="text-sm font-medium text-fg">{{ x.label }}</span>
                  @if (x.status !== "received") {
                    <span uiPill [status]="x.status"></span>
                  }
                </div>
                <div class="mt-0.5 text-xs text-fg-3">Requested from {{ x.requested_from }} · needed for {{ stageLabel(x.stage) }}</div>
                @if (x.documents.length > 0) {
                  <div class="mt-1.5 flex flex-wrap gap-1.5">
                    @for (d of x.documents; track d.id) {
                      <a [routerLink]="'/claims/' + claimId() + '/documents/' + d.id" class="chip transition-colors hover:text-fg">
                        <svg lucideFileText class="size-3" aria-hidden="true"></svg> {{ d.filename }}
                      </a>
                    }
                  </div>
                }
              </div>
            </li>
          }
        </ul>
      }
    </section>
  `,
})
export class Completeness {
  readonly items = input.required<CompletenessT[]>();
  readonly claimId = input.required<string>();
  protected readonly stageLabel = stageLabel;
  protected readonly received = computed(() => this.items().filter((x) => x.status === "received").length);
}

@Component({
  selector: "ui-ir-summary",
  imports: [UI, SourceButton],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard title="Summary" subtitle="Each sentence is put together from cited lines, so every statement can be checked. A reading aid, not a coverage decision.">
      @if (!summary().sentences.length) {
        <ui-empty title="No summary yet">The summary is written once the FNOL has been read.</ui-empty>
      } @else {
        <ol class="space-y-3.5">
          @for (s of summary().sentences; track $index; let i = $index) {
            <li class="reveal grid grid-cols-[1.25rem_minmax(0,1fr)] gap-x-2" [style.--i]="i">
              <span class="num pt-[3px] text-[12px] text-fg-3">{{ i + 1 }}</span>
              <div class="min-w-0">
                <p class="max-w-[72ch] text-[15px] leading-relaxed text-pretty text-fg">{{ s.text }}</p>
                <div class="mt-1 flex flex-wrap items-center gap-2 text-xs text-fg-3">
                  <span>{{ s.label }}</span>
                  <ui-source-button [refs]="s.refs" [title]="s.label" />
                </div>
              </div>
            </li>
          }
        </ol>
      }
      @if (summary().method) {
        <p class="mt-5 border-t border-line pt-3 text-xs text-fg-3">How this was found: {{ summary().method }}</p>
      }
    </section>
  `,
})
export class Summary {
  readonly summary = input.required<InitialReviewT["summary"]>();
}

export const pagesText = (p: [number, number]) => (p[0] === p[1] ? `p.${p[0]}` : `pp.${p[0]}–${p[1]}`);

/** The proof under the FNOL proposal's row: why this one, and what confirming does. */
@Component({
  selector: "ui-likely-fnol-proof",
  imports: [RouterLink, SourceButton],
  host: { class: "block space-y-2" },
  template: `
    <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">
      @if (cand().instead_of?.length) {
        The AI typed{{ " " }}@for (x of cand().instead_of; track x.document_id; let k = $index) {<span>{{ k > 0 ? ", " : "" }}<a [routerLink]="'/claims/' + claimId() + '/documents/' + x.document_id" class="link break-all">{{ x.filename }}</a></span>}{{ " " }}
        as the FNOL, but its pages do not read like a first notice of loss.
        <a [routerLink]="docPath()" [queryParams]="{ page: cand().pages[0] }" class="link break-all">{{ cand().filename }}</a> does, because of {{ cand().reason }}.
      } @else {
        No document is typed FNOL. <a [routerLink]="docPath()" [queryParams]="{ page: cand().pages[0] }" class="link break-all">{{ cand().filename }}</a> reads like a first notice of loss because of {{ cand().reason }}.
      }
    </p>
    <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-fg-3">
      <ui-source-button [refs]="cand().refs" [title]="'Likely FNOL: ' + cand().filename" [label]="pagesText(cand().pages)" />
      <span [class]="cand().level === 'strong' ? 'text-fg-2' : ''">{{ cand().level === "strong" ? "Strong match" : "Likely match" }}</span>
      @if (cues().length > 0) {
        <span class="min-w-0 truncate">Reads {{ cues().join(" · ") }}</span>
      }
    </div>
    <p class="max-w-[80ch] text-[12px] text-pretty text-fg-3">
      Found by rules in the page wording. Confirming sets its type to FNOL and reads its fields{{ cand().instead_of?.length ? ", which replace the ones read from the other document" : "" }}; the AI's type stays on record.
    </p>
  `,
})
export class LikelyFnolProof {
  readonly cand = input.required<FnolCandidateT>();
  readonly claimId = input.required<string>();
  protected readonly pagesText = pagesText;
  protected readonly docPath = computed(() => `/claims/${this.claimId()}/documents/${this.cand().document_id}`);
  protected readonly cues = computed(() => {
    const c = this.cand();
    return [c.title && `“${c.title}”`, ...c.fields.slice(0, 4)].filter(Boolean) as string[];
  });
}

/** A v1 check's proof: what was found, the values compared, the source, and whether it still blocks sign-off. */
@Component({
  selector: "ui-check-proof",
  imports: [RouterLink, SourceButton, CompareTable],
  host: { class: "block space-y-2.5" },
  template: `
    @if (v().detail) {
      <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{{ v().detail }}</p>
    }
    @if ((v().compare ?? []).length > 0) {
      <ui-compare-table [rows]="v().compare" />
    }
    <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs">
      @if (blocking()) {
        <span class="font-medium text-danger">Blocks sign-off until it is decided</span>
      }
      @if ((v().refs ?? []).length > 0) {
        <ui-source-button [refs]="v().refs" [title]="v().title" />
      }
      @if (v().code === "fnol_received") {
        <a [routerLink]="'/claims/' + claimId() + '/documents'" class="link">Open documents</a>
      }
    </div>
  `,
})
export class CheckProof {
  readonly v = input.required<ValidationT>();
  readonly blocking = input.required<boolean>();
  readonly claimId = input.required<string>();
}

/** A missing document's proof: who it was requested from, which stage needs it, and the two ways it closes. */
@Component({
  selector: "ui-doc-proof",
  imports: [RouterLink],
  host: { class: "block space-y-2" },
  template: `
    <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">
      Requested from {{ s().requested_from }} for {{ stageLabel(s().stage) }}. Uploading it closes this item by itself; waive it, with a reason, if this claim does not need it.
    </p>
    <a [routerLink]="'/claims/' + claimId() + '/documents'" class="link inline-flex text-xs">Open documents</a>
  `,
})
export class DocProof {
  readonly s = input.required<CompletenessT>();
  readonly claimId = input.required<string>();
  protected readonly stageLabel = stageLabel;
}

/** "Open documents" link of a waiting notice. */
@Component({
  selector: "ui-docs-link",
  imports: [RouterLink],
  host: { class: "contents" },
  template: `<a [routerLink]="'/claims/' + claimId() + '/documents'" class="link shrink-0 text-[12.5px]">Documents</a>`,
})
export class DocsLink {
  readonly claimId = input.required<string>();
}

/** The FNOL's fields to check, with a link to the document. */
@Component({
  selector: "ui-fnol-fields-panel",
  imports: [RouterLink, FieldTable],
  host: { class: "block space-y-2" },
  template: `
    <ui-field-table [fields]="fields()" [claimId]="claimId()" [canReview]="canReview()" />
    <a [routerLink]="'/claims/' + claimId() + '/documents/' + docId()" class="link inline-flex text-xs">Open the FNOL</a>
  `,
})
export class FnolFieldsPanel {
  readonly fields = input.required<InitialReviewT["fields"]>();
  readonly claimId = input.required<string>();
  readonly canReview = input.required<boolean>();
  readonly docId = input.required<string>();
}

/* ---------------------------------------------------------------- PRD v2.1 §8.5-§8.6 */

export const fmtDate = (s: string | null | undefined) => {
  if (!s) return null;
  const d = new Date(`${s}T00:00:00`);
  return Number.isNaN(d.getTime()) ? s : d.toLocaleDateString("en-US", { day: "numeric", month: "short", year: "numeric" });
};

const RESULT_TONE: Record<string, { bar: string; text: string }> = {
  eligible: { bar: "bg-ok", text: "text-ok" },
  needs_review: { bar: "bg-warn", text: "text-warn" },
  ineligible_candidate: { bar: "bg-danger", text: "text-danger" },
  ineligible_confirmed: { bar: "bg-danger", text: "text-danger" },
  on_hold: { bar: "bg-fg-3", text: "text-fg-2" },
  processing_failed: { bar: "bg-danger", text: "text-danger" },
};

/** One key fact of the result header. <div uiIcrMeta label="Insured name" [value]="h.insured" [refs]="r"></div> */
@Component({
  selector: "div[uiIcrMeta]",
  imports: [SourceButton],
  host: { class: "min-w-0" },
  template: `
    <dt class="text-[11.5px] font-medium text-fg-3">{{ label() }}</dt>
    <dd class="mt-0.5 flex min-w-0 items-center gap-1.5 text-[13.5px] text-fg">
      <span class="min-w-0 break-words">
        @if (value() != null) {
          @if (mono()) {
            <span class="mono-id">{{ value() }}</span>
          } @else {
            {{ value() }}
          }
        } @else {
          <span class="text-fg-3">Not read yet</span>
        }
      </span>
      @if (refs(); as r) {
        @if (r.length > 0) {
          <ui-source-button [refs]="r" [title]="title() ?? label()" />
        }
      }
    </dd>
  `,
})
export class IcrMeta {
  readonly label = input.required<string>();
  readonly value = input<string | null | undefined>();
  readonly mono = input(false, { transform: booleanAttribute });
  readonly refs = input<Ref[]>();
  readonly title = input<string>();
}

/** §8.6: "Eligible - Proceed", "Needs Review" or "Ineligible - Rule Confirmed", the Flags and Reviews, and the §8.1 key metadata. */
@Component({
  selector: "section[uiResultHeader]",
  imports: [IcrMeta],
  host: { class: "card reveal overflow-hidden", "aria-label": "Initial claim review result" },
  template: `
    <div class="flex flex-wrap items-stretch gap-x-6 gap-y-3 px-5 py-4 sm:px-6">
      <span aria-hidden="true" [class]="barCls()"></span>
      <div class="min-w-0 flex-1 basis-[240px]">
        <div class="text-[12px] font-medium text-fg-3">Eligibility</div>
        <div [class]="labelCls()">{{ d().result.label }}</div>
        @if (d().result.reason) {
          <p class="mt-1 max-w-[70ch] text-[13px] leading-snug text-pretty text-fg-2">{{ d().result.reason }}</p>
        }
        @if (d().result.set_by_person) {
          <p class="mt-1 text-[12px] text-fg-3">Confirmed by {{ d().result.by ?? "a reviewer" }}{{ d().result.hold_until ? " · review again " + fmtDate(d().result.hold_until) : "" }}</p>
        } @else {
          <p class="mt-1 text-[12px] text-fg-3">Proposed by the rules; a person confirms it below.</p>
        }
      </div>
      <div class="flex items-stretch gap-6 self-center">
        <div>
          <div class="text-[12px] font-medium text-fg-3">Flags</div>
          <div [class]="d().result.flags ? 'num mt-0.5 text-[26px] leading-none font-semibold text-danger' : 'num mt-0.5 text-[26px] leading-none font-semibold text-fg'">{{ d().result.flags }}</div>
        </div>
        <div>
          <div class="text-[12px] font-medium text-fg-3">Reviews</div>
          <div [class]="d().result.reviews ? 'num mt-0.5 text-[26px] leading-none font-semibold text-warn' : 'num mt-0.5 text-[26px] leading-none font-semibold text-fg'">{{ d().result.reviews }}</div>
        </div>
      </div>
    </div>
    <dl class="grid grid-cols-1 gap-x-6 gap-y-3 border-t border-line bg-surface-2 px-5 py-3.5 sm:grid-cols-2 sm:px-6 lg:grid-cols-3">
      <div uiIcrMeta label="Claim number" [value]="d().header.claim_number" mono></div>
      <div uiIcrMeta label="Insured name" [value]="d().header.insured" [refs]="d().header.refs.insured"></div>
      <div uiIcrMeta label="Cause of loss" [value]="d().header.cause" [refs]="d().header.refs.cause"></div>
      <div uiIcrMeta label="Date of loss" [value]="fmtDate(d().header.date_of_loss)" [refs]="d().header.refs.date_of_loss"></div>
      <div uiIcrMeta label="Loss location" [value]="d().header.loss_location" [refs]="d().header.refs.loss_location"></div>
      <div uiIcrMeta label="Policy period" [value]="period()" [refs]="d().header.refs.policy_start" title="Policy period"></div>
      <div uiIcrMeta label="Applicable deductible" [value]="deductible()" [refs]="d().header.deductible?.refs"></div>
      <div uiIcrMeta label="Participation" [value]="participation()" [refs]="d().header.participation?.refs"></div>
    </dl>
  `,
})
export class ResultHeader {
  readonly d = input.required<IcrT>();
  protected readonly fmtDate = fmtDate;
  private readonly tone = computed(() => RESULT_TONE[this.d().result.disposition] ?? RESULT_TONE["needs_review"]);
  protected readonly barCls = computed(() => cx("hidden w-[3px] shrink-0 rounded-full sm:block", this.tone().bar));
  protected readonly labelCls = computed(() => cx("mt-0.5 text-[22px] leading-tight font-semibold tracking-[-0.015em]", this.tone().text));
  protected readonly period = computed(() => {
    const h = this.d().header;
    return h.policy_start || h.policy_end ? `${fmtDate(h.policy_start) ?? "?"} to ${fmtDate(h.policy_end) ?? "?"}` : null;
  });
  protected readonly deductible = computed(() => {
    const x = this.d().header.deductible;
    return x ? `${x.value}${x.basis ? ` · ${x.basis}` : ""}` : null;
  });
  protected readonly participation = computed(() => {
    const p = this.d().header.participation;
    return p ? (p.percent ? `${p.percent}%` : p.value) : null;
  });
}

@Component({
  selector: "ui-fact-lines",
  host: { class: "block" },
  template: `
    <dl class="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-4 gap-y-1 rounded-lg bg-surface-2 px-3.5 py-2.5 text-[13px] ring-1 ring-line ring-inset">
      @for (f of facts(); track $index) {
        <div class="contents">
          <dt class="text-fg-3">{{ f.label }}</dt>
          <dd class="min-w-0 break-words text-fg">{{ f.value ?? "-" }}</dd>
        </div>
      }
    </dl>
  `,
})
export class FactLines {
  readonly facts = input.required<{ label: string; value: string | null }[]>();
}

/** One exception's proof: why it is here, for an endorsement change before / after with the source clause, the facts
 *  compared and the sources. */
@Component({
  selector: "ui-icr-proof",
  imports: [FactLines, SourceButton],
  host: { class: "block space-y-2.5" },
  template: `
    @if (e().reason) {
      <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{{ e().reason }}</p>
    }
    @if (e().before || e().after) {
      <div class="grid gap-2 text-[13px] sm:grid-cols-2">
        <div class="rounded-lg bg-surface-2 px-3.5 py-2.5 ring-1 ring-line ring-inset">
          <div class="text-[11.5px] font-medium text-fg-3">Before</div>
          <div class="mt-0.5 text-fg">{{ e().before ?? "-" }}</div>
        </div>
        <div class="rounded-lg bg-surface-2 px-3.5 py-2.5 ring-1 ring-line ring-inset">
          <div class="text-[11.5px] font-medium text-fg-3">After</div>
          <div class="mt-0.5 text-fg">{{ e().after ?? "-" }}</div>
        </div>
      </div>
    }
    @if (clause()) {
      <p class="text-[12.5px] text-fg-2">Source clause: “{{ clause() }}”</p>
    }
    @if (e().facts; as fs) {
      @if (fs.length > 0) {
        <ui-fact-lines [facts]="fs" />
      }
    }
    @if (e().ineligible_candidate) {
      <p class="max-w-[80ch] text-[12.5px] text-pretty text-fg-2">
        This check makes the claim an ineligible candidate. Accept records that you reviewed it; the claim's eligibility is confirmed under Disposition below.
      </p>
    }
    @if (e().refs.length > 0) {
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <ui-source-button [refs]="e().refs" [title]="e().title" />
      </div>
    }
  `,
})
export class IcrProof {
  readonly e = input.required<IcrException>();
  protected readonly clause = computed(() => {
    const c = this.e().clause;
    return typeof c === "string" ? c : c ? `${c.ref}: ${c.text || c.title}` : null;
  });
}

type ChoiceValue = "ineligible_confirmed" | "eligible" | "needs_review" | "on_hold";
const CHOICES: { value: ChoiceValue; label: string; variant: Variant; hint: string }[] = [
  { value: "ineligible_confirmed", label: "Confirm ineligible", variant: "danger", hint: "The rule is confirmed and the claim is ineligible." },
  { value: "eligible", label: "Mark eligible", variant: "secondary", hint: "Proceed. The checks above stay on record." },
  { value: "needs_review", label: "Needs review", variant: "secondary", hint: "Keep it with a reviewer." },
  { value: "on_hold", label: "Put on hold", variant: "secondary", hint: "Wait for information; set a date to look again." },
];

/** §8.5: the rules propose, an authorised reviewer confirms. A reason is required; the change is audited. */
@Component({
  selector: "ui-disposition-panel",
  imports: [UI],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard title="Disposition" [subtitle]="subtitle()">
      @if (d().can_disposition) {
        <div class="space-y-3">
          <div class="flex flex-wrap gap-2">
            @for (c of choices(); track c.value) {
              <button uiButton size="sm" [variant]="variantOf(c.value)" [attr.title]="c.hint" (click)="pick.set({ value: c.value, label: c.label })">{{ c.label }}</button>
            }
            @if (d().result.set_by_person) {
              <button uiButton size="sm" variant="ghost" (click)="pick.set({ value: 'auto', label: 'Hand back to the rules' })">Hand back to the rules</button>
            }
          </div>
          <p class="text-xs text-fg-3">A reason is required and is stored in the audit trail with the rules' proposal and the config version.</p>
        </div>
      } @else {
        <p class="text-sm text-fg-2">Your role can view the disposition but not change it.</p>
      }
      <ui-modal [open]="!!pick()" (close)="close()" [title]="pick()?.label ?? ''">
        <div class="space-y-3">
          <p class="rounded-lg bg-surface-2 px-3 py-2 text-[13px] text-fg-2 ring-1 ring-line ring-inset">
            <span class="font-medium text-fg">Rules propose:</span> {{ d().result.proposed.label }}{{ d().result.proposed.reason ? ". " + d().result.proposed.reason : "" }}
          </p>
          @if (pick()?.value === "on_hold") {
            <ui-field label="Review again on" hint="Optional.">
              <input type="date" class="input" [value]="until()" (input)="until.set($any($event.target).value)" />
            </ui-field>
          }
          <ui-field label="Reason" required hint="Stored in the audit trail with your name and the time.">
            <textarea class="input min-h-[84px]" [value]="reason()" uiAutofocus (input)="reason.set($any($event.target).value)" placeholder="Why is this the right disposition?"></textarea>
          </ui-field>
          @if (m.error()) {
            <ui-error-box [error]="m.error()" />
          }
        </div>
        <ng-container slot="footer">
          <button uiButton variant="secondary" (click)="close()">Cancel</button>
          <button uiButton [variant]="pick()?.value === 'ineligible_confirmed' ? 'danger' : 'primary'" [loading]="m.isPending()" [disabled]="reason().trim().length < 3" (click)="submit()">Record</button>
        </ng-container>
      </ui-modal>
    </section>
  `,
})
export class DispositionPanel {
  readonly d = input.required<IcrT>();
  readonly claimId = input.required<string>();
  protected readonly m = injectSetDisposition(() => this.claimId());
  protected readonly pick = signal<{ value: ChoiceValue | "auto"; label: string } | null>(null);
  protected readonly reason = signal("");
  protected readonly until = signal("");
  protected readonly choices = computed(() => CHOICES.filter((c) => c.value !== this.d().result.disposition || !this.d().result.set_by_person));
  protected readonly subtitle = computed(() => {
    const r = this.d().result;
    return r.set_by_person
      ? `${r.label}, confirmed by ${r.by ?? "a reviewer"}${r.at ? ` on ${fmtDate(r.at.slice(0, 10))}` : ""}${r.hold_until ? `, review again ${fmtDate(r.hold_until)}` : ""}.`
      : `The rules propose “${r.proposed.label}”. Nothing is final until a person confirms it.`;
  });
  protected variantOf(v: ChoiceValue): Variant {
    const r = this.d().result;
    return v === "ineligible_confirmed" && r.proposed.disposition === "ineligible_candidate" ? "danger" : v === "eligible" && r.proposed.disposition === "eligible" ? "primary" : "secondary";
  }
  protected close() {
    this.pick.set(null);
    this.reason.set("");
    this.until.set("");
  }
  protected submit() {
    const pick = this.pick();
    if (!pick) return;
    this.m.mutate(
      { disposition: pick.value, reason: this.reason().trim(), hold_until: pick.value === "on_hold" && this.until() ? this.until() : null },
      {
        onSuccess: () => {
          toast(pick.value === "auto" ? "Handed back to the rules" : `Disposition recorded: ${pick.label}`);
          this.close();
        },
      },
    );
  }
}

/* ---- folded details: only facts, read-only, each with its source ---- */

@Component({
  selector: "ui-fact-rows",
  imports: [UI, SourceButton],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!rows().length) {
      <ui-empty [title]="empty()" />
    } @else {
      <ul class="divide-y divide-line">
        @for (f of rows(); track f.name) {
          <li class="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-2.5 text-[13.5px]">
            <span class="w-44 shrink-0 text-fg-3">{{ f.label }}</span>
            <span class="min-w-0 flex-1 break-words text-fg">{{ f.value ?? "-" }}</span>
            @if (f.refs.length > 0) {
              <ui-source-button [refs]="f.refs" [title]="f.label" />
            }
          </li>
        }
      </ul>
    }
  `,
})
export class FactRows {
  readonly rows = input.required<IcrFactRow[]>();
  readonly empty = input.required<string>();
}

const OUTCOME_TONE: Record<IcrCheck["outcome"], "green" | "red" | "amber" | "slate"> = {
  pass: "green",
  flag: "red",
  review: "amber",
  missing: "slate",
  unable: "slate",
  na: "slate",
};

@Component({
  selector: "ui-check-ledger",
  imports: [UI],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <ul class="divide-y divide-line">
      @for (c of checks(); track c.code) {
        <li class="px-5 py-3">
          <div class="flex flex-wrap items-center gap-2">
            <span uiPill [tone]="TONE[c.outcome]">{{ c.outcome === "na" ? "n/a" : c.outcome }}</span>
            <span class="text-[13.5px] font-medium text-fg">{{ c.label }}</span>
          </div>
          @if (c.value || c.reference) {
            <div class="mt-1 text-[12.5px] text-fg-2">
              {{ c.value }}
              @if (c.reference) {
                <span class="text-fg-3"> · reference {{ c.reference }}</span>
              }
            </div>
          }
          @if (c.reason) {
            <div class="mt-0.5 text-[12px] text-fg-3">{{ c.reason }}</div>
          }
        </li>
      }
    </ul>
  `,
})
export class CheckLedger {
  readonly checks = input.required<IcrCheck[]>();
  protected readonly TONE = OUTCOME_TONE;
}

@Component({
  selector: "app-initial-review",
  imports: [
    UI,
    RouterLink,
    Completeness,
    CheckLedger,
    DispositionPanel,
    FactRows,
    ResultHeader,
    ReviewList,
    SourceButton,
    StageBar,
    StageScreen,
    Summary,
    FieldTable,
    LucideFileText,
  ],
  host: { class: "contents" },
  template: `
    @if (q.isPending() || icr.isPending()) {
      <div class="space-y-5">
        <div class="space-y-2">
          <div uiSkeleton class="h-6 w-56"></div>
          <div uiSkeleton class="h-4 w-[28rem] max-w-full"></div>
        </div>
        <div uiSkeleton class="h-44"></div>
        <div uiSkeleton class="h-[92px]"></div>
      </div>
    } @else if (q.error() || !q.data()) {
      <ui-error-box [error]="q.error()" />
    } @else if (icr.error() || !icr.data()) {
      <ui-error-box [error]="icr.error()" />
    } @else {
      @let d = q.data()!;
      @let x = icr.data()!;
      @let m = vm();
      <ui-stage-screen
        title="Initial claim review"
        [status]="d.stage.status"
        [lead]="m.lead"
        [needsCount]="m.openRows"
        [progress]="m.progress"
        [allClear]="m.done ? null : m.allClear"
        detailsSummary="View extracted details: FNOL, policy, SOV, endorsements and every check"
        [(detailsOpen)]="detailsOpen"
      >
        @if (m.fnolDoc) {
          <a slot="aside" [routerLink]="'/claims/' + c().id + '/documents/' + m.fnolDoc" [class]="VIEW_FNOL"><svg lucideFileText class="size-3.5" aria-hidden="true"></svg> View FNOL</a>
        }
        @if (!(m.noFnol && !x.details.policy.length)) {
          <section slot="before" uiResultHeader [d]="x"></section>
        }
        <ui-review-list slot="list" [claimId]="c().id" [groups]="m.groups" [canAct]="m.canAct" [quick]="m.quick" [waiting]="m.waiting" />
        <ui-disposition-panel slot="after" [d]="x" [claimId]="c().id" />
        <ng-container slot="details">
          <div uiTabs [value]="sec()" (valueChange)="setSec($event)" [tabs]="tabs()"></div>
          @for (k of [sec()]; track k) {
            <div class="anim-fade">
              @switch (k) {
                @case ("fnol") {
                  <section uiCard title="Read from the FNOL" subtitle="Machine values stay as read. Corrections are stored beside them with your reason." flush>
                    <ui-field-table
                      [fields]="d.fields"
                      [claimId]="c().id"
                      [canReview]="m.canAct"
                      [empty]="m.cand ? 'No FNOL fields yet. Confirm the likely FNOL above to read them' : 'No FNOL fields extracted yet'"
                    />
                  </section>
                }
                @case ("policy") {
                  <section uiCard title="Policy" subtitle="As read from the policy. Business Income content is left out of this workflow." flush>
                    <ui-fact-rows [rows]="x.details.policy" empty="No policy fields read yet" />
                  </section>
                }
                @case ("sov") {
                  <section uiCard title="Statement of values" subtitle="The scheduled locations. Endorsement additions and deletions are applied in the checks, not here." flush>
                    <ui-fact-rows [rows]="x.details.sov_fields" empty="No statement of values read yet" />
                    @if (x.details.sov_locations.length > 0) {
                      <ul class="divide-y divide-line border-t border-line">
                        @for (l of x.details.sov_locations; track $index; let i = $index) {
                          <li class="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-2.5 text-[13.5px]">
                            <span class="w-44 shrink-0 text-fg-3">Location {{ l.location_no ?? i + 1 }}{{ l.building_no ? " · building " + l.building_no : "" }}</span>
                            <span class="min-w-0 flex-1 break-words text-fg">{{ l.address }}</span>
                            @if (l.refs.length > 0) {
                              <ui-source-button [refs]="l.refs" [title]="'Location ' + (l.location_no ?? i + 1)" />
                            }
                          </li>
                        }
                      </ul>
                    }
                  </section>
                }
                @case ("endorsements") {
                  <section uiCard title="Endorsements" subtitle="Every endorsement on file with its effective date. Only the ones that change this claim appear as exceptions." flush>
                    @if (x.details.endorsements.length === 0) {
                      <ui-empty title="No endorsement documents on file" />
                    } @else {
                      <ul class="divide-y divide-line">
                        @for (e of x.details.endorsements; track e.document_id) {
                          <li class="px-5 py-3 text-[13.5px]">
                            <div class="flex flex-wrap items-center gap-2">
                              <span class="font-medium text-fg">{{ e.number ?? e.filename }}</span>
                              <span class="text-fg-3">effective {{ e.effective ? fmtDate(e.effective) : (e.effective_text ?? "date not read") }}</span>
                              @if (e.effective_on_dol === false) {
                                <span uiPill tone="slate">After the date of loss</span>
                              }
                              @if (e.refs.length > 0) {
                                <ui-source-button [refs]="e.refs" [title]="e.number ?? e.filename" />
                              }
                            </div>
                            <p class="mt-0.5 text-fg-2">{{ e.summary || "Change not read" }}</p>
                            @if (e.address) {
                              <p class="text-[12.5px] text-fg-3">{{ e.address }}</p>
                            }
                          </li>
                        }
                      </ul>
                    }
                  </section>
                }
                @case ("checks") {
                  <section
                    uiCard
                    title="Every check"
                    [subtitle]="'Rules ' + x.config.rule_version + ', config ' + x.config.config_version + '. Near-inception ' + x.config.near_inception_days + ' days, near-expiry ' + x.config.near_expiry_days + ' days. ' + x.config.timezone_assumption"
                    flush
                  >
                    <ui-check-ledger [checks]="x.checks" />
                  </section>
                }
                @case ("completeness") {
                  <ui-ir-completeness [items]="d.completeness" [claimId]="c().id" />
                }
                @case ("summary") {
                  <ui-ir-summary [summary]="d.summary" />
                }
              }
            </div>
          }
        </ng-container>
        <ui-stage-bar
          slot="bar"
          [claimId]="c().id"
          stage="initial_review"
          [status]="d.stage.status"
          [completedAt]="d.stage.completed_at"
          [note]="d.stage.note"
          [locked]="c().locked"
          [progress]="m.progress"
        >
          <!-- one level of blocks, one element per branch: Angular projects a block into a slot only then -->
          @if (m.progress && m.progress.total > 0 && m.blockN > 0) {
            <span slot="hint" class="text-danger">· {{ count(m.blockN, "check") }} blocking</span>
          } @else if (!(m.progress && m.progress.total > 0)) {
            <span slot="hint" [class]="m.openRows || m.blockN ? 'text-warn' : 'text-fg-2'">{{ m.hint }}</span>
          }
        </ui-stage-bar>
      </ui-stage-screen>
      @if (m.cand; as cand) {
        <ui-reason-modal
          [open]="asking()"
          title="Not the FNOL"
          [description]="cand.filename + ' will no longer be proposed as the first notice of loss.'"
          confirmLabel="Turn down"
          [busy]="dismiss.isPending()"
          [error]="dismiss.error()"
          (close)="asking.set(false)"
          (confirm)="dismiss.mutate($event.reason)"
        />
      }
    }
  `,
})
export class InitialReview {
  protected readonly c = injectClaim();
  private readonly search = injectSearch();
  private readonly router = inject(Router);
  private readonly qc = inject(QueryClient);

  protected readonly sec = computed<Sec>(() => {
    const t = new URLSearchParams(this.search()).get("tab") as Sec;
    return SECS.includes(t) ? t : "fnol";
  });
  protected setSec(s: string) {
    void this.router.navigate([], { queryParams: s === "fnol" ? {} : { tab: s }, replaceUrl: true });
  }
  protected readonly detailsOpen = signal<boolean | undefined>(new URLSearchParams(this.search()).has("tab"));

  protected readonly q = injectQuery(() => {
    const id = this.c().id;
    return { queryKey: ["claim", id, "initial-review"], queryFn: () => api.get<InitialReviewT>(`/api/claims/${id}/initial-review`) };
  });
  protected readonly icr = injectIcr(() => this.c().id);

  // the FNOL proposal's two decisions: confirm the document as the FNOL, or say it is not (with a reason)
  protected readonly asking = signal(false);
  private readonly candidate = computed(() => this.q.data()?.fnol_candidate ?? null);
  private done() {
    return this.qc.invalidateQueries({ queryKey: ["claim", this.c().id] });
  }
  protected readonly confirm = injectMutation(() => ({
    mutationFn: () => api.post(`/api/claims/${this.c().id}/fnol/confirm`, { document_id: this.candidate()?.document_id }),
    onSuccess: () => {
      toast(`${this.candidate()?.filename ?? "The document"} is now the FNOL. Reading its fields`);
      void this.done();
    },
    onError: (e: unknown) => toast(errText(e), "error"),
  }));
  protected readonly dismiss = injectMutation(() => ({
    mutationFn: (reason: string) => api.post(`/api/claims/${this.c().id}/fnol/dismiss`, { document_id: this.candidate()?.document_id, reason }),
    onSuccess: () => {
      this.asking.set(false);
      toast("Noted. The next likely document is shown if there is one", "info");
      void this.done();
    },
  }));

  protected readonly VIEW_FNOL = btnClass("secondary", "sm");
  protected readonly fmtDate = fmtDate;
  protected readonly count = count;
  protected readonly tabs = computed(() => [
    { key: "fnol", label: "FNOL" },
    { key: "policy", label: "Policy" },
    { key: "sov", label: "SOV" },
    { key: "endorsements", label: "Endorsements" },
    { key: "checks", label: "All checks", count: this.icr.data()?.checks.length },
    { key: "completeness", label: "Documents" },
    { key: "summary", label: "Summary" },
  ]);

  protected readonly vm = computed(() => {
    const c = this.c();
    const d = this.q.data()!;
    const x = this.icr.data()!;
    const canAct = d.can_review && !c.locked;
    const cand = d.fnol_candidate ?? null;
    const toCheck = d.fields.filter((f) => f.needs_review && f.review_status === "unreviewed");
    // v1 checks the §8.2 rules did not replace (the insured and term comparisons now live in the exceptions)
    const SUPERSEDED = new Set(["insured_policy_match", "loss_in_term"]);
    const applicable = d.validations.filter((v) => v.outcome !== "not_applicable" && !SUPERSEDED.has(v.code));
    const blockingCodes = new Set(d.blocking.map((v) => v.code));
    const fnolDoc = d.fields.find((f) => f.document_id)?.document_id;
    const fnolReading = d.completeness.some((s) => s.doc_type === "fnol" && s.status === "processing");
    const noFnol = !d.fields.length && !cand;
    const done = isDone(d.stage.status);
    const doneEx = x.exceptions.filter((e) => !e.open).length;
    const st = c.stages.find((s) => s.key === "initial_review");

    // calm review (2 Dec 2026): every finding of the stage is one row, decided in place; a finding the rules closed
    // themselves is no row; a person's decision folds under "Decided".
    const live = (f: FindingT | null | undefined): f is FindingT => !!f && (isOpenFinding(f.status) || byPerson(f));
    const candCheck = cand ? applicable.find((v) => v.candidate) : undefined;
    const fnolRows: ReviewRowVM[] = cand
      ? [
          {
            key: candCheck?.finding?.id ?? `fnol-${cand.document_id}`,
            tone: "accent",
            name: "This looks like the FNOL",
            full: `This looks like the FNOL: ${cand.filename}`,
            reason: cand.filename,
            open: true,
            own: {
              accept: () => this.confirm.mutateAsync(),
              acceptLabel: "Confirm as FNOL",
              acceptedLabel: "Confirmed as FNOL",
              reject: () => this.asking.set(true),
              rejectLabel: "Not the FNOL…",
              busy: this.confirm.isPending() || this.dismiss.isPending(),
            },
            panel: { component: LikelyFnolProof, inputs: { cand, claimId: c.id } },
          },
        ]
      : [];
    const icrRows = x.exceptions.flatMap((e) => {
      const f = e.finding;
      if (!live(f)) return [];
      return [
        findingRow(f, {
          tone: e.outcome === "flag" ? "danger" : "warn",
          name: e.label,
          full: e.title,
          reason: firstSentence(e.reason),
          deduct: false,
          panel: { component: IcrProof, inputs: { e } },
          how: { component: FindingHow, inputs: { f } },
        }),
      ];
    });
    // a blocking check holds sign-off while its finding is open (claims.complete_stage)
    const blocksNow = (v: ValidationT) => blockingCodes.has(v.code) && (!v.finding || isOpenFinding(v.finding.status));
    const checkRows = applicable.flatMap((v) => {
      const f = v.finding;
      if (v === candCheck || !live(f)) return [];
      const blocks = blocksNow(v);
      return [
        findingRow(f, {
          tone: blocks || v.outcome === "fail" ? "danger" : "warn",
          name: v.title,
          full: v.title,
          reason: blocks ? `Blocks sign-off. ${firstSentence(v.detail) ?? ""}`.trim() : firstSentence(v.detail),
          deduct: false,
          panel: { component: CheckProof, inputs: { v, blocking: blocks, claimId: c.id } },
          how: { component: FindingHow, inputs: { f } },
        }),
      ];
    });
    // the user's choice (2 Dec 2026): a missing document is a counted row to waive; the upload closes it by itself
    const docRows = d.completeness.flatMap((s) => {
      const f = s.finding;
      if (!live(f)) return [];
      return [
        findingRow(f, {
          name: s.label,
          full: `Missing document: ${s.label}`,
          reason: s.status === "missing" ? `Requested from ${s.requested_from}, not on file` : "Received, waiting for the rules to close it",
          deduct: false,
          promote: ["waived"],
          panel: { component: DocProof, inputs: { s, claimId: c.id } },
          how: { component: FindingHow, inputs: { f } },
        }),
      ];
    });
    // findings no check above carries: a coverage sub-limit from the coverage rules, a check the rules no longer run
    const shownIds = new Set([...fnolRows, ...icrRows, ...checkRows, ...docRows].map((r) => r.key));
    const rest = (d.findings ?? []).filter((f) => live(f) && !shownIds.has(f.id));
    // the FNOL's fields can be checked here; a document with other readings (lines, types) is checked in the document
    const fieldsOnly = (docId: string) => Object.keys(st?.readings?.find((r) => r.document_id === docId)?.kinds ?? {}).every((k) => k === "extraction");
    const reads = readingsGroup(c.id, st, (docId): RenderNode | undefined =>
      docId === fnolDoc && toCheck.length && fieldsOnly(docId)
        ? { component: FnolFieldsPanel, inputs: { fields: toCheck, claimId: c.id, canReview: canAct, docId } }
        : undefined,
    );
    const groups = (
      [
        {
          key: "icr",
          label: "Policy and FNOL checks",
          shared: "Each checked against the policy, the SOV and the endorsements in force on the date of loss.",
          rows: [...fnolRows, ...icrRows],
        },
        {
          key: "checks",
          label: "Other checks",
          shared: "The FNOL's own details: the policy number, the dates, the address and possible duplicates.",
          rows: [...checkRows, ...rest.filter((f) => f.category !== "coverage").map((f) => genericRow(f, { deduct: false }))],
        },
        {
          key: "coverage",
          label: "Coverage",
          shared: "Raised by the coverage rules against the policy. A reviewer decides; nothing is excluded automatically.",
          rows: rest.filter((f) => f.category === "coverage").map((f) => genericRow(f, { deduct: false })),
        },
        {
          key: "docs",
          label: "Missing documents",
          shared: "Requested and not on file. Uploading one closes its item; waive it, with a reason, if this claim does not need it.",
          rows: docRows,
        },
        ...(reads ? [reads] : []),
      ] as ReviewGroupVM[]
    ).filter((g) => g.rows.length);
    const docsLink: RenderNode = { component: DocsLink, inputs: { claimId: c.id } };
    // what cannot be decided here: a check with no finding to decide (the rules have not written one)
    const waiting: WaitingVM[] = [
      ...x.exceptions.filter((e) => !e.finding).map((e) => ({ key: `ex-${e.code}`, text: `${e.label}: ${firstSentence(e.reason) ?? e.title}` })),
      ...applicable
        .filter((v) => !v.finding && v.outcome !== "pass" && v !== candCheck)
        .map((v) => ({
          key: `v-${v.code}`,
          text: `${v.title}: ${firstSentence(v.detail) ?? ""}${blocksNow(v) ? " Blocks sign-off." : ""}`,
          link: v.code === "fnol_received" ? docsLink : undefined,
        })),
    ];
    const progress = stageProgress(c.stages, "initial_review");
    const openRows = groups.reduce((n, g) => n + g.rows.filter((r) => r.open).length, 0);
    const readN = (st?.readings ?? []).reduce((n, r) => n + r.n, 0);
    const decideN = Math.max(0, (progress ? progress.open : openRows) - readN);
    const blockN = applicable.filter(blocksNow).length;

    const lead = (() => {
      if (noFnol) return fnolReading ? "The FNOL is being read. Its fields and checks appear here when the local model is done." : "No FNOL has been read on this claim yet.";
      if (!d.fields.length) return "No document is typed FNOL yet, but one reads like it. Confirm it below and its fields are read.";
      if (cand) return "The document typed FNOL may not be the first notice of loss. Check the likely one below.";
      if (blockN) return `${count(blockN, "check")} block${blockN === 1 ? "s" : ""} sign-off. Decide ${blockN === 1 ? "it" : "them"} below, then sign off.`;
      const open = [decideN > 0 && `${count(decideN, "item")} to decide`, readN > 0 && `${count(readN, "reading")} to check`].filter(Boolean) as string[];
      if (open.length) return `${and(open)}, then sign off.`;
      if (done) return "The FNOL was checked against the policy, the SOV and the endorsements effective on the date of loss.";
      return "The FNOL checks out against the policy, the SOV and the endorsements effective on the date of loss. Ready to sign off.";
    })();

    const hint = openRows || blockN
      ? [openRows > 0 && `${openRows} open`, blockN > 0 && `${blockN} blocking`].filter(Boolean).join(" · ")
      : "All set. Reviews save as you go.";
    const allClear = `Nothing here needs you. ${x.result.passed} of ${x.result.checked} checks passed${doneEx ? `; ${doneEx} exception${doneEx === 1 ? " was" : "s were"} already decided` : ""}.`;

    return { canAct, cand, fnolDoc, noFnol, done, groups, waiting, progress, openRows, blockN, lead, hint, allClear, quick: quickOn(c.stages) };
  });
}
