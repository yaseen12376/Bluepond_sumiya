import { booleanAttribute, Component, computed, input, output } from "@angular/core";
import { LucideCircleCheck } from "@lucide/angular";
import { money, titleCase } from "../../lib/format";
import type { FindingT } from "../../lib/types";
import type { EstimateReviewT, EstLineT, RuleHitT, RuleOutcome, RuleResultT } from "../../lib/types/estimate";
import type { Tone } from "../../ui/cx";
import { UI } from "../../ui/index";
import { SourceButton } from "../Evidence";
import { FindingActions, isOpenFinding } from "../review";
import { NeedRow } from "../StageScreen";
import { LineActions } from "./ActionPanel";
import type { EstDraftApi } from "./draft";

/* frontend/src/components/estimate/RuleResults.tsx. React's `onEdit` is the output `edit`. */

const OUTCOME: Record<RuleOutcome, { label: string; tone: Tone }> = {
  pass: { label: "Passed", tone: "green" },
  flag: { label: "Flag", tone: "amber" },
  review: { label: "Review", tone: "sky" },
  unable: { label: "Unable to verify", tone: "slate" },
  missing: { label: "Not found", tone: "slate" },
  na: { label: "Not applicable", tone: "slate" },
};
const EXTRA = (f: FindingT) => f.code.startsWith("EST.X") || f.code === "EST.manual";

/** Every open exception of the estimate, with its proof and the action panel. The ten legacy rules and the extra
 * controls (R&R vs D&R, depreciation, Estimate of Loss) share one list: nothing that passed is shown here. */
export function openExceptions(d: EstimateReviewT): number {
  const hits = d.rules.flatMap((r) => r.hits).filter((h) => !h.finding || isOpenFinding(h.finding.status)).length;
  return hits + d.findings.filter((f) => EXTRA(f) && isOpenFinding(f.status)).length;
}

type HitRow = { i: number; r: RuleResultT; h: RuleHitT; l: EstLineT | undefined };
type ExtraRow = { i: number; f: FindingT };

/** <ul uiRuleExceptions [d]="rv" [claimId]="id" [canEdit]="c" [draft]="draft" [start]="0" (edit)="editing.set($event)"></ul> */
@Component({
  selector: "ul[uiRuleExceptions]",
  imports: [UI, NeedRow, SourceButton, FindingActions, LineActions],
  host: { "[attr.title]": "null" },
  template: `
    @for (x of hits(); track x.i) {
      <li
        uiNeedRow
        [i]="x.i"
        [tone]="x.h.severity === 'low' ? 'accent' : 'warn'"
        [title]="x.h.title"
        [detail]="x.h.detail"
      >
        <span slot="meta">Rule {{ x.r.no }} · {{ x.r.name }}</span>
        <ui-source-button slot="proof" [refs]="x.h.refs" [documentId]="x.l?.document_id" [title]="x.h.title" [value]="x.h.value ? money(x.h.value, true) : undefined" />
        @if (x.l) {
          <span slot="actions" uiLineActions [line]="draft().view(x.l)" [refs]="x.h.refs" [canEdit]="canEdit()" [draft]="draft()" (edit)="edit.emit($event)"></span>
        }
        @if (x.h.finding && canEdit()) {
          <ui-finding-actions [f]="x.h.finding" [claimId]="claimId()" />
        }
      </li>
    }
    @for (x of extras(); track x.f.id) {
      <li
        uiNeedRow
        [i]="x.i"
        [tone]="x.f.severity === 'low' || x.f.severity === 'info' ? 'accent' : 'warn'"
        [title]="x.f.title"
        [detail]="x.f.detail ?? undefined"
      >
        <span slot="meta">{{ x.f.origin === "manual" ? "Added by a reviewer" : titleCase(x.f.code.replace("EST.", "")) }}</span>
        <ui-source-button slot="proof" [refs]="x.f.refs" [title]="x.f.title" />
        @if (canEdit()) {
          <ui-finding-actions [f]="x.f" [claimId]="claimId()" />
        }
      </li>
    }
  `,
})
export class RuleExceptions {
  readonly d = input.required<EstimateReviewT>();
  readonly claimId = input.required<string>();
  readonly canEdit = input.required({ transform: booleanAttribute });
  readonly draft = input.required<EstDraftApi>();
  readonly start = input(0);
  readonly edit = output<EstLineT>();
  protected readonly money = money;
  protected readonly titleCase = titleCase;
  protected readonly hits = computed<HitRow[]>(() => {
    const d = this.d();
    let i = this.start();
    return d.rules.flatMap((r) =>
      r.hits
        .filter((h) => !h.finding || isOpenFinding(h.finding.status))
        .map((h) => ({ i: i++, r, h, l: h.output_id ? d.lines.find((l) => l.output_id === h.output_id) : undefined })),
    );
  });
  protected readonly extras = computed<ExtraRow[]>(() => {
    let i = this.start() + this.hits().length;
    return this.d()
      .findings.filter((f) => EXTRA(f) && isOpenFinding(f.status))
      .map((f) => ({ i: i++, f }));
  });
}

/** All checks in one ledger: what each rule looked at and what it found, passes included (the folded view).
 * <ul uiRuleLedger [rules]="rv.rules"></ul> */
@Component({
  selector: "ul[uiRuleLedger]",
  imports: [UI, LucideCircleCheck],
  host: { class: "divide-y divide-line", "[attr.title]": "null" },
  template: `
    @for (r of rules(); track r.id) {
      <li class="flex flex-wrap items-start gap-x-4 gap-y-1 px-5 py-3 sm:px-6">
        <span class="num w-5 shrink-0 pt-0.5 text-[12px] text-fg-3">{{ r.no }}</span>
        <div class="min-w-0 flex-1 basis-[260px]">
          <div class="text-[13.5px] font-medium text-fg">{{ r.name }}</div>
          <div class="text-[12.5px] text-fg-3">Legacy trigger: {{ r.trigger }}</div>
          <div class="mt-0.5 text-[13px] text-fg-2">{{ r.reason }}</div>
        </div>
        @let o = outcome(r);
        <span uiPill [tone]="o.tone">
          @if (r.outcome === "pass") {
            <svg lucideCircleCheck class="size-3.5" aria-hidden="true"></svg>
          }
          {{ o.label }}
        </span>
      </li>
    }
  `,
})
export class RuleLedger {
  readonly rules = input.required<RuleResultT[]>();
  protected outcome(r: RuleResultT) {
    return OUTCOME[r.outcome] ?? OUTCOME.review;
  }
}
