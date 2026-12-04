import { NgTemplateOutlet } from "@angular/common";
import { booleanAttribute, Component, computed, contentChildren, input, output, signal } from "@angular/core";
import {
  LucideBan,
  LucideCheck,
  LucideChevronDown,
  LucideCircleCheck,
  LucideCircleMinus,
  LucideCircleX,
  LucideDynamicIcon,
  LucideFileQuestionMark,
  LucidePencil,
  LucideRotateCcw,
  LucideTriangleExclamationPoint,
  LucideX,
  type LucideIconInput,
} from "@lucide/angular";
import { errText, toast } from "../core/toast";
import { injectDisposition, injectRefreshClaim, injectReview, type ReviewAction } from "../hooks";
import { api } from "../lib/api";
import { ago, fmtValue, isMoneyKey, money, titleCase } from "../lib/format";
import type { AltValueT, FieldT, FindingT, RowT, ValidationT } from "../lib/types";
import { btnClass, cx, CHECK_TEXT, OK_CHECKS } from "../ui/cx";
import { UI } from "../ui/index";
import { Slot, slotSet } from "../ui/slot";
import type { MenuItemT } from "../ui/menu";
import { SourceButton } from "./Evidence";
import { TechRef } from "./TechRef";

/* frontend/src/components/review.tsx. How React's props map here (call sites: `imports: [ReviewActions, FieldTable, …]`):
 * - a ReactNode prop (FindingList `empty`) is a slot (`slot="empty"`); a className aimed at a component's real root is an
 *   input (`pillClass`); a root that is a Fragment, or may render nothing, takes `display: contents` as its host.
 * - React's `onDone` / `onClose` / `onDecided` callbacks are outputs (`done`, `close`, `decided`): nothing needs a
 *   return value from them.
 * - DISPOSITIONS' `icon` is a lucide icon class plus its classes (`iconClass`); `<ui-disp-icon status="accepted" />`
 *   draws one. */

/* ---------- review status + actions ---------- */

/** A review status as a pill: "Needs review" (amber) or "Not reviewed" for an unreviewed value, the status otherwise.
 * <ui-review-pill [status]="f.review_status" [needs]="f.needs_review" pillClass="shrink-0 md:hidden" /> */
@Component({
  selector: "ui-review-pill",
  imports: [UI],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (status() === "unreviewed") {
      @if (needs()) {
        <span uiPill tone="amber" dot [class]="pillClass()">Needs review</span>
      } @else {
        <span uiPill tone="slate" [class]="pillClass()">Not reviewed</span>
      }
    } @else {
      <span uiPill [status]="status()" [class]="pillClass()"></span>
    }
  `,
})
export class ReviewPill {
  readonly status = input.required<string>();
  readonly needs = input(false, { transform: booleanAttribute });
  readonly pillClass = input<string>();
}

/* Below 768 px a stacked FieldTable row draws its review actions as one group of 44 px buttons (WCAG 2.5.5), tinted by
 * what they do, because a phone has no hover to reveal it. The focus outline is drawn inside each button, so the
 * group's rounded clip never hides it. From 768 px up these classes do nothing. */
const STACK_GROUP = "max-md:gap-0 max-md:overflow-hidden max-md:rounded-[10px] max-md:bg-surface max-md:shadow-[var(--shadow-btn2)]";
const STACK_BTN =
  "max-md:size-11 max-md:rounded-none max-md:border-line max-md:not-first:border-l max-md:active:bg-surface-3 max-md:focus-visible:-outline-offset-2";
const STACK_ICON = "max-md:size-[18px]";

/** The review actions of one AI output: icons (accept, correct, reject, undo) or, with `buttons`, labelled buttons; the
 * correct and reject dialogs are part of it. `done` fires with the action once it is saved.
 * <ui-review-actions [outputId]="f.output_id" [claimId]="id" [status]="f.review_status" [label]="label" [value]="f.value" stack (done)="flash(f.output_id)" />
 * Host: display: contents (React rendered a Fragment). `stack`: in a stacked FieldTable row, below 768 px the icons
 * become one group of 44 px buttons. */
@Component({
  selector: "ui-review-actions",
  imports: [UI, LucideCheck, LucidePencil, LucideBan, LucideRotateCcw],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (buttons()) {
      <div class="flex flex-wrap gap-2">
        @if (status() !== "accepted") {
          <button uiButton size="sm" variant="success" [loading]="doing('accept')" (click)="run('accept')">
            <svg lucideCheck class="size-3.5"></svg> Mark reviewed
          </button>
        }
        @if (allowCorrect()) {
          <button uiButton size="sm" variant="secondary" [disabled]="busy()" (click)="mode.set('correct')">
            <svg lucidePencil class="size-3.5"></svg> Correct
          </button>
        }
        @if (status() !== "rejected") {
          <button uiButton size="sm" variant="danger" [disabled]="busy()" (click)="mode.set('reject')">
            <svg lucideBan class="size-3.5"></svg> Reject
          </button>
        }
        @if (status() !== "unreviewed") {
          <button uiButton size="sm" variant="ghost" [loading]="doing('reset')" (click)="run('reset')">
            <svg lucideRotateCcw class="size-3.5"></svg> Undo review
          </button>
        }
      </div>
    } @else {
      <div [class]="groupCls()">
        @if (status() !== "accepted") {
          <button uiIconButton title="Accept the AI value" [disabled]="busy()" (click)="run('accept')" [class]="acceptCls()">
            <svg lucideCheck [class]="icon('size-4')"></svg>
          </button>
        }
        @if (allowCorrect()) {
          <button uiIconButton title="Correct the value" [disabled]="busy()" (click)="mode.set('correct')" [class]="correctCls()">
            <svg lucidePencil [class]="icon('size-3.5')"></svg>
          </button>
        }
        @if (status() !== "rejected") {
          <button uiIconButton title="Reject the value" [disabled]="busy()" (click)="mode.set('reject')" [class]="rejectCls()">
            <svg lucideBan [class]="icon('size-3.5')"></svg>
          </button>
        }
        @if (status() !== "unreviewed") {
          <button uiIconButton title="Undo review" [disabled]="busy()" (click)="run('reset')" [class]="undoCls()">
            <svg lucideRotateCcw [class]="icon('size-3.5')"></svg>
          </button>
        }
      </div>
    }
    <ui-reason-modal
      [open]="mode() === 'correct'"
      [title]="'Correct: ' + label()"
      valueLabel="Correct value"
      [initialValue]="value() ?? ''"
      confirmLabel="Save correction"
      description="The AI reading stays in the history. Your value is used from now on, and the rules re-run."
      [busy]="busy()"
      [error]="mode() === 'correct' ? review.error() : null"
      (close)="mode.set(null)"
      (confirm)="run('correct', { value: $event.value, reason: $event.reason })"
    />
    <ui-reason-modal
      [open]="mode() === 'reject'"
      [title]="'Reject: ' + label()"
      confirmLabel="Reject value"
      confirmVariant="danger"
      description="A rejected value is left out of checks until someone enters the correct one."
      [busy]="busy()"
      [error]="mode() === 'reject' ? review.error() : null"
      (close)="mode.set(null)"
      (confirm)="run('reject', { reason: $event.reason })"
    />
  `,
})
export class ReviewActions {
  readonly outputId = input.required<string>();
  readonly claimId = input.required<string>();
  readonly status = input.required<string>();
  readonly label = input.required<string>();
  readonly value = input<string | null>();
  readonly allowCorrect = input(true, { transform: booleanAttribute });
  readonly buttons = input(false, { transform: booleanAttribute });
  readonly stack = input(false, { transform: booleanAttribute });
  readonly done = output<ReviewAction>();

  protected readonly review = injectReview(() => this.claimId());
  protected readonly mode = signal<null | "correct" | "reject">(null);
  protected readonly busy = computed(() => this.review.isPending());
  protected readonly groupCls = computed(() => cx("flex items-center justify-end gap-0.5", this.stack() && STACK_GROUP));
  protected readonly acceptCls = computed(() => cx("hover:bg-emerald-50 hover:text-emerald-700", this.stack() && `${STACK_BTN} max-md:text-ok`));
  protected readonly correctCls = computed(() => cx("hover:bg-brand-50 hover:text-brand-700", this.stack() && `${STACK_BTN} max-md:text-fg-2`));
  protected readonly rejectCls = computed(() => cx("hover:bg-red-50 hover:text-red-600", this.stack() && `${STACK_BTN} max-md:text-danger`));
  protected readonly undoCls = computed(() => cx(this.stack() && `${STACK_BTN} max-md:text-fg-2`));

  protected icon(size: string) {
    return cx(size, this.stack() && STACK_ICON);
  }
  protected doing(a: ReviewAction) {
    return this.busy() && this.review.variables()?.action === a;
  }
  protected run(action: ReviewAction, extra?: { value?: string; reason?: string }) {
    this.review.mutate(
      { id: this.outputId(), action, ...extra },
      {
        onSuccess: () => {
          this.mode.set(null);
          this.done.emit(action);
        },
      },
    );
  }
}

/** React useFlash(): the id of the row that just changed, set one frame late so the flash animation restarts. */
function createFlash() {
  const flash = signal<string | null>(null);
  return {
    flash: flash.asReadonly(),
    set(id: string) {
      flash.set(null);
      requestAnimationFrame(() => flash.set(id));
    },
  };
}

/* ---------- extracted fields ---------- */

const pagesOf = (a: AltValueT) => [...new Set((a.refs ?? []).map((r) => r.page))].sort((x, y) => x - y);
const where = (pages: number[]) => (pages.length ? `p. ${pages.join(", ")}` : "another page");

type Pick1 = { a: AltValueT; what: string; reason: string };

/** Values a person can pick instead of the AI's: the other values printed for a field whose label does not settle
 * which one is its, and what the field's own label prints when that differs. Each comes with its proof and, for a
 * reviewer, "Use this" (stored as a correction with its reason and an audit row; the AI value stays in the history).
 * Keeping the value shown above is "Mark reviewed". `done` fires after a value is picked.
 * <ui-other-values [field]="f" [label]="l" [alts]="alts" [labelled]="lv" [claimId]="id" [canReview]="can" (done)="…" /> */
@Component({
  selector: "ui-other-values",
  imports: [UI, SourceButton, NgTemplateOutlet],
  host: {
    class:
      "mt-1.5 block space-y-1.5 rounded-md bg-warn-soft/50 px-2 py-1.5 text-xs ring-1 ring-amber-600/15 ring-inset max-md:mt-2 max-md:space-y-2.5 max-md:rounded-lg max-md:px-3 max-md:py-2.5 max-md:text-[13px]",
    "[attr.title]": "null",
  },
  template: `
    @if (alts().length > 0) {
      <div>
        <div class="font-medium text-amber-800">Also printed on {{ where(all()) }}:</div>
        <ul class="mt-1 space-y-1 max-md:mt-2 max-md:space-y-2">
          @for (p of altPicks(); track $index) {
            <ng-container *ngTemplateOutlet="pick; context: { $implicit: p }" />
          }
        </ul>
      </div>
    }
    @if (labelled(); as lv) {
      <div>
        <div class="font-medium text-amber-800">Its label on {{ where(pagesOf(lv)) }} prints:</div>
        <ul class="mt-1 space-y-1 max-md:mt-2 max-md:space-y-2">
          <ng-container *ngTemplateOutlet="pick; context: { $implicit: labelPick() }" />
        </ul>
      </div>
    }
    <!-- On phones the value takes the line and its two buttons (36 px drawn, 44 px to tap) sit at its end, or wrap
         under it together when the value is long; from 768 px up the wrapper is display: contents, as before. -->
    <ng-template #pick let-p>
      <li class="flex flex-wrap items-center gap-x-2 gap-y-1 max-md:gap-y-2">
        <span class="text-fg max-md:min-w-0 max-md:flex-auto max-md:break-words">{{ shown(p.a) }}</span>
        <span class="contents max-md:ml-auto max-md:flex max-md:items-center max-md:gap-2">
          <ui-source-button
            [refs]="refsOf(p.a)"
            [documentId]="field().document_id"
            [title]="label() + ': ' + p.what"
            [value]="shown(p.a)"
            btnClass="max-md:hit-44 max-md:h-9 max-md:px-2.5 max-md:text-[13px]"
          />
          @if (canReview()) {
            <button
              uiButton
              size="sm"
              variant="secondary"
              class="h-6 px-2 max-md:hit-44 max-md:h-9 max-md:px-3 max-md:text-[13px]"
              [loading]="review.isPending() && review.variables()?.value === p.a.value"
              [disabled]="review.isPending()"
              (click)="use(p)"
            >
              Use this
            </button>
          }
        </span>
      </li>
    </ng-template>
  `,
})
export class OtherValues {
  readonly field = input.required<FieldT>();
  readonly label = input.required<string>();
  readonly alts = input.required<AltValueT[]>();
  readonly labelled = input<AltValueT | null>();
  readonly claimId = input.required<string>();
  readonly canReview = input.required<boolean>();
  readonly done = output<void>();

  protected readonly review = injectReview(() => this.claimId());
  protected readonly where = where;
  protected readonly pagesOf = pagesOf;
  protected readonly all = computed(() => [...new Set(this.alts().flatMap(pagesOf))].sort((x, y) => x - y));
  protected readonly altPicks = computed<Pick1[]>(() =>
    this.alts().map((a) => ({ a, what: "the other printed value", reason: `Chose the value printed on ${where(pagesOf(a))}` })),
  );
  protected readonly labelPick = computed<Pick1 | null>(() => {
    const a = this.labelled();
    return a
      ? {
          a,
          what: "the value printed after its label",
          reason: `Chose the value printed after the field's label on ${where(pagesOf(a))}`,
        }
      : null;
  });

  protected shown(a: AltValueT) {
    return fmtValue(a.value, this.field().kind, this.field().key) || a.value || "";
  }
  protected refsOf(a: AltValueT) {
    return (a.refs ?? []).map((r) => ({ ...r, document_id: this.field().document_id ?? "" }));
  }
  protected use(p: Pick1) {
    this.review.mutate(
      { id: this.field().output_id, action: "correct", value: p.a.value ?? "", reason: p.reason },
      { onSuccess: () => this.done.emit() },
    );
  }
}

type FRow = {
  f: FieldT;
  label: string;
  attention: boolean;
  shown: string;
  last: FieldT["history"][number] | null;
  st: string | undefined;
  alts: AltValueT[];
  conflict: boolean;
  labelled: AltValueT | null;
  why: string[];
};

function fieldRow(f: FieldT): FRow {
  const label = f.label || titleCase(f.name || f.key);
  const attention = f.needs_review && f.review_status === "unreviewed";
  const shown = fmtValue(f.value, f.kind, f.key);
  const last = f.history.length ? f.history[f.history.length - 1] : null;
  const st = f.check?.status;
  // two different printed values and no label to settle them: show both, a person picks one
  const alts = (f.check?.alternatives ?? []).filter((a) => a && a.value);
  const conflict = (f.calibrated?.conflict ?? st === "conflict") && alts.length > 0 && f.review_status === "unreviewed";
  // the field's own label prints something else: offered next to the AI's value, never applied by itself
  const lv = f.calibrated?.label_value;
  const labelled: AltValueT | null =
    lv?.value && !f.calibrated?.verified && f.review_status === "unreviewed" && lv.value !== f.value && !alts.some((a) => a.value === lv.value)
      ? { value: lv.value, lines: lv.lines ?? null, refs: lv.page != null ? [{ page: lv.page, bbox: lv.bbox ?? null, lines: lv.lines ?? [] }] : [] }
      : null;
  const why = (f.calibrated?.failed ?? []).filter(
    (w) => !(conflict && w.startsWith("Also printed on")) && !(labelled && w.startsWith("The value printed after its label")),
  );
  return { f, label, attention, shown, last, st, alts, conflict, labelled, why };
}

/** The extracted fields of a document as a table with confidence, source and review actions.
 * <ui-field-table [fields]="g.fields" [claimId]="id" [canReview]="can" showDoc empty="No fields extracted yet" />
 * Host: display: contents (the root is the Empty state or the scroll box). */
@Component({
  selector: "ui-field-table",
  imports: [UI, SourceButton, ReviewPill, ReviewActions, OtherValues, LucideCheck, LucideTriangleExclamationPoint],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!fields().length) {
      <ui-empty [title]="empty()">Fields appear here once the local model has read the document.</ui-empty>
    } @else {
      <!-- Below 768 px each row stacks (.tbl-stack, index.css): label and status, the value with its reasons, then
           confidence, source and the review actions on one line. The max-md: classes place the cells there; the same cells
           serve both layouts, so nothing remounts when a phone turns (a half-typed correction stays open). -->
      <div class="overflow-x-auto">
        <table class="tbl tbl-hover tbl-stack">
          <thead>
            <tr>
              <th class="w-[26%]">Field</th>
              <th>Value</th>
              <th>Confidence</th>
              <th>Source</th>
              <th class="text-right">Review</th>
            </tr>
          </thead>
          <tbody>
            @for (r of rows(); track r.f.output_id + ":" + r.f.key) {
              @let f = r.f;
              <tr [class]="trCls(r)">
                <td class="max-md:basis-full">
                  <div class="flex items-center gap-2 font-medium text-fg">
                    <!-- on phones the "Needs review" pill shares this line, so the dot would say it twice (also to a screen reader) -->
                    @if (r.attention) {
                      <span role="img" aria-label="Needs review" class="size-1.5 shrink-0 rounded-full bg-warn max-md:hidden"></span>
                    }
                    <span class="max-md:min-w-0 max-md:flex-1">{{ r.label }}</span>
                    <ui-review-pill [status]="f.review_status" [needs]="f.needs_review" pillClass="shrink-0 md:hidden" />
                  </div>
                  @if (f.hint) {
                    <div class="text-xs text-slate-500 max-md:mt-0.5">{{ f.hint }}</div>
                  }
                  @if (showDoc() && f.document_name) {
                    <div class="truncate text-xs text-slate-400">{{ f.document_name }}</div>
                  }
                </td>
                <!-- wrap-anywhere, not break-words: reasons and the closer look quote printed values verbatim, and only
                     anywhere lets a long e-mail or URL in their flex lines shrink below its own width -->
                <td class="min-w-[220px] max-md:mt-2 max-md:min-w-0 max-md:basis-full max-md:wrap-anywhere">
                  @if (r.shown) {
                    <div [class]="valueCls(f)">{{ r.shown }}</div>
                  } @else {
                    <div class="text-sm text-slate-400 italic">Not found</div>
                  }
                  @if (f.review_status === "corrected") {
                    <div class="mt-0.5 text-xs text-slate-500">
                      AI read <span class="line-through">{{ fmtValue(f.machine_value, f.kind, f.key) || "nothing" }}</span
                      >@if (r.last) {
                        · {{ r.last.by }}: “{{ r.last.reason }}”
                      }
                    </div>
                  }
                  @if (f.raw_value && f.review_status !== "corrected") {
                    <div class="mt-0.5 text-xs text-slate-500" title="The model's own text; the value above is cleaned from the cited line">
                      Model wrote <span class="font-mono text-[11px] text-slate-600">{{ f.raw_value }}</span>
                    </div>
                  }
                  @if (r.conflict || r.labelled) {
                    <ui-other-values
                      [field]="f"
                      [label]="r.label"
                      [alts]="r.conflict ? r.alts : []"
                      [labelled]="r.labelled"
                      [claimId]="claimId()"
                      [canReview]="canReview()"
                      (done)="fl.set(f.output_id)"
                    />
                  }
                  @if (f.calibrated && !f.calibrated.verified && r.why.length > 0 && f.review_status === "unreviewed") {
                    <ul class="mt-0.5 space-y-0.5 text-xs text-amber-700 max-md:mt-2 max-md:space-y-1" aria-label="Why this needs a look">
                      @for (w of r.why; track $index) {
                        <li class="flex items-start gap-1">
                          <svg lucideTriangleExclamationPoint class="mt-px size-3 shrink-0"></svg>
                          <span>{{ w }}</span>
                        </li>
                      }
                    </ul>
                  } @else if (
                    r.st &&
                    !OK_CHECKS.has(r.st) &&
                    !r.conflict &&
                    !f.calibrated?.verified &&
                    !(f.calibrated && !f.calibrated.conflict && r.st === "conflict")
                  ) {
                    <div class="mt-0.5 flex items-center gap-1 text-xs text-amber-700">
                      <svg lucideTriangleExclamationPoint class="size-3 shrink-0"></svg>
                      {{ CHECK_TEXT[r.st] ?? titleCase(r.st) }}
                    </div>
                  }
                  @if (f.reread; as rr) {
                    @if (rr.status === "agree" || rr.status === "disagree" || rr.status === "partial") {
                      <div
                        [title]="'The cited region read again at 300 DPI by ' + rr.model + '; the value above stays as extracted'"
                        [class]="rereadCls(rr.status)"
                      >
                        @if (rr.status === "agree") {
                          <svg lucideCheck class="size-3"></svg> Closer look agrees
                        } @else {
                          Closer look read: {{ rr.raw || rr.value }}
                        }
                      </div>
                    }
                  }
                  @if (f.second_opinion; as so) {
                    <div [title]="'Second opinion from ' + so.model" [class]="secondCls(so.agree)">
                      @if (so.agree) {
                        <svg lucideCheck class="size-3"></svg> Second model agrees
                      } @else {
                        Second model read: {{ fmtValue(so.value, f.kind, f.key) || "nothing" }}
                      }
                    </div>
                  }
                </td>
                <td class="max-md:mt-3.5">
                  <!-- on phones there is no column header to say what the chip is -->
                  <span class="sr-only md:hidden">Confidence: </span>
                  <ui-confidence
                    [value]="f.confidence"
                    [status]="r.st"
                    [verified]="f.calibrated ? f.calibrated.verified : undefined"
                    [values]="r.conflict ? r.alts.length + 1 : undefined"
                    stack
                  />
                </td>
                <td class="max-md:mt-3.5">
                  <ui-source-button
                    [refs]="f.refs"
                    [documentId]="f.document_id"
                    [title]="r.label"
                    [value]="r.shown || null"
                    btnClass="max-md:hit-44 max-md:h-9 max-md:px-2 max-md:text-[13px]"
                  />
                </td>
                <td class="text-right whitespace-nowrap max-md:mt-3.5 max-md:ml-auto">
                  <div class="flex items-center justify-end gap-2">
                    <ui-review-pill [status]="f.review_status" [needs]="f.needs_review" pillClass="max-md:hidden" />
                    @if (canReview()) {
                      <ui-review-actions
                        [outputId]="f.output_id"
                        [claimId]="claimId()"
                        [status]="f.review_status"
                        [label]="r.label"
                        [value]="f.value"
                        stack
                        (done)="fl.set(f.output_id)"
                      />
                    }
                  </div>
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    }
  `,
})
export class FieldTable {
  readonly fields = input.required<FieldT[]>();
  readonly claimId = input.required<string>();
  readonly canReview = input.required<boolean>();
  readonly showDoc = input(false, { transform: booleanAttribute });
  readonly empty = input("No fields extracted yet");

  protected readonly fl = createFlash();
  protected readonly rows = computed(() => this.fields().map(fieldRow));
  protected readonly OK_CHECKS = OK_CHECKS;
  protected readonly CHECK_TEXT = CHECK_TEXT;
  protected readonly titleCase = titleCase;
  protected readonly fmtValue = fmtValue;

  protected trCls(r: FRow) {
    return cx(r.attention && "bg-warn-soft/40", this.fl.flash() === r.f.output_id && "anim-flash");
  }
  protected valueCls(f: FieldT) {
    return cx("text-slate-900 max-md:text-[15px]", f.review_status === "rejected" && "text-slate-400 line-through");
  }
  protected rereadCls(status: string) {
    return cx(
      "mt-1 mr-3 inline-flex items-center gap-1 text-[11.5px]",
      status === "agree" ? "text-ok" : status === "partial" ? "text-fg-3" : "font-medium text-warn",
    );
  }
  protected secondCls(agree: boolean) {
    return cx("mt-1 inline-flex items-center gap-1 text-[11.5px]", agree ? "text-ok" : "font-medium text-warn");
  }
}

/* ---------- table rows (line items, invoice lines) ---------- */

const NUMERIC = /qty|quantity|hours|units?$|count|rate|pct|percent/i;

/** Extracted table rows (line items, invoice lines) with select-and-accept, math check, confidence, source and review.
 * <ui-rows-table [rows]="g.rows" [claimId]="id" [canReview]="can" title="Line items" [total]="g.rows_total" />
 * `total`: all rows the document has, when the list shown is capped. Host: display: contents (nothing renders without
 * rows). */
@Component({
  selector: "ui-rows-table",
  imports: [UI, SourceButton, ReviewPill, ReviewActions, LucideCheck],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (rows().length) {
      <div>
        <div class="flex min-h-10 flex-wrap items-center gap-2 border-b border-slate-100 px-5 py-2 text-xs text-slate-500">
          <span class="font-medium text-slate-700">{{ title() ?? "Line items" }}</span>
          <span>{{ countText() }}</span>
          @if (needs() > 0) {
            <span uiPill tone="amber">{{ needs() }} need review</span>
          }
          @if (sel().size > 0) {
            <div class="anim-pop ml-auto flex items-center gap-2">
              <span class="font-medium text-brand-700">{{ sel().size }} selected</span>
              <button uiButton size="sm" variant="success" [loading]="bulk()" (click)="acceptSelected()">
                <svg lucideCheck class="size-3.5"></svg> Accept selected
              </button>
              <button uiButton size="sm" variant="ghost" (click)="sel.set(empty)">Clear</button>
            </div>
          }
        </div>
        <div class="overflow-x-auto">
          <table class="tbl tbl-hover">
            <thead>
              <tr>
                @if (canReview()) {
                  <th class="w-8">
                    <input
                      type="checkbox"
                      aria-label="Select all rows"
                      class="size-4 rounded border-slate-300 accent-brand-600"
                      [checked]="allSel()"
                      (change)="toggleAll()"
                    />
                  </th>
                }
                <th class="w-8">#</th>
                @for (k of cols(); track k) {
                  <th [class]="numCls(k)">{{ titleCase(k) }}</th>
                }
                <th class="text-center" [attr.title]="mathTitle()">Math</th>
                <th>Confidence</th>
                <th>Source</th>
                <th class="text-right">Review</th>
              </tr>
            </thead>
            <tbody>
              @for (r of rows(); track r.output_id) {
                @let attention = r.needs_review && r.review_status === "unreviewed";
                <tr [class]="trCls(r, attention)">
                  @if (canReview()) {
                    <td>
                      <input
                        type="checkbox"
                        [attr.aria-label]="'Select row ' + r.row"
                        class="size-4 rounded border-slate-300 accent-brand-600"
                        [checked]="sel().has(r.output_id)"
                        (change)="toggle(r.output_id)"
                      />
                    </td>
                  }
                  <td class="text-xs whitespace-nowrap text-fg-3 tabular" [attr.title]="r.sheet_row ? 'Row ' + r.sheet_row + ' of the sheet' : null">
                    <span class="inline-flex items-center gap-1.5">
                      @if (attention) {
                        <span role="img" aria-label="Needs review" class="size-1.5 shrink-0 rounded-full bg-warn"></span>
                      }
                      {{ r.sheet_row ? "R" + r.sheet_row : r.row }}
                    </span>
                  </td>
                  @for (k of cols(); track k) {
                    @let chk = r.cell_checks?.[k];
                    @let warn = !!chk && !OK_CHECKS.has(chk);
                    @let v = fmtValue(r.cells[k], null, k);
                    <td [attr.title]="warn ? (CHECK_TEXT[chk] ?? titleCase(chk)) : null" [class]="cellCls(k, warn)">
                      <span [class]="warn ? 'underline decoration-amber-400 decoration-dotted underline-offset-4' : ''">
                        @if (v) {
                          {{ v }}
                        } @else {
                          <span class="text-slate-300">—</span>
                        }
                      </span>
                    </td>
                  }
                  <td class="text-center">
                    @if (r.arith?.ok === true) {
                      <span [attr.title]="r.arith.calc" class="text-emerald-600"><svg lucideCheck class="inline size-4"></svg></span>
                    } @else if (r.arith?.ok === false) {
                      <span [attr.title]="r.arith.calc" class="font-semibold text-red-600">≠</span>
                    }
                  </td>
                  <td><ui-confidence [value]="r.confidence" /></td>
                  <td><ui-source-button [refs]="r.refs" [documentId]="r.document_id" [title]="(title() ?? 'Row') + ' ' + r.row" /></td>
                  <td class="text-right whitespace-nowrap">
                    <div class="flex items-center justify-end gap-2">
                      <ui-review-pill [status]="r.review_status" [needs]="r.needs_review" />
                      @if (canReview()) {
                        <ui-review-actions
                          [outputId]="r.output_id"
                          [claimId]="claimId()"
                          [status]="r.review_status"
                          [label]="'row ' + r.row"
                          [allowCorrect]="false"
                          (done)="fl.set(r.output_id)"
                        />
                      }
                    </div>
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      </div>
    }
  `,
})
export class RowsTable {
  readonly rows = input.required<RowT[]>();
  readonly claimId = input.required<string>();
  readonly canReview = input.required<boolean>();
  readonly title = input<string>();
  readonly total = input<number>();

  protected readonly empty = new Set<string>();
  protected readonly fl = createFlash();
  protected readonly sel = signal<Set<string>>(new Set());
  protected readonly bulk = signal(false);
  private readonly refresh = injectRefreshClaim(() => this.claimId());
  protected readonly OK_CHECKS = OK_CHECKS;
  protected readonly CHECK_TEXT = CHECK_TEXT;
  protected readonly titleCase = titleCase;
  protected readonly fmtValue = fmtValue;

  protected readonly cols = computed(() => {
    const seen: string[] = [];
    this.rows().forEach((r) => Object.keys(r.cells).forEach((k) => !seen.includes(k) && seen.push(k)));
    return seen;
  });
  protected readonly allSel = computed(() => this.rows().every((r) => this.sel().has(r.output_id)));
  protected readonly needs = computed(() => this.rows().filter((r) => r.needs_review && r.review_status === "unreviewed").length);
  protected readonly countText = computed(() => {
    const n = this.rows().length;
    const t = this.total();
    return t && t > n ? `First ${n} of ${t} rows` : `${n} row${n === 1 ? "" : "s"}`;
  });
  protected readonly mathTitle = computed(() => this.rows().find((r) => r.arith?.rule)?.arith.rule ?? "Quantity × unit price check");

  private isNum(k: string) {
    return isMoneyKey(k) || NUMERIC.test(k);
  }
  protected numCls(k: string) {
    return cx(this.isNum(k) && "text-right");
  }
  protected cellCls(k: string, warn: boolean) {
    return cx(this.isNum(k) && "text-right whitespace-nowrap tabular", warn && "text-amber-800");
  }
  protected trCls(r: RowT, attention: boolean) {
    return cx(attention && "bg-warn-soft/40", this.sel().has(r.output_id) && "bg-accent-soft/70", this.fl.flash() === r.output_id && "anim-flash");
  }
  protected toggle(id: string) {
    this.sel.update((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  }
  protected toggleAll() {
    this.sel.set(this.allSel() ? new Set() : new Set(this.rows().map((r) => r.output_id)));
  }
  protected async acceptSelected() {
    this.bulk.set(true);
    let done = 0;
    try {
      for (const id of this.sel()) {
        await api.post(`/api/outputs/${id}/review`, { action: "accept" });
        done++;
      }
      toast(`${done} row${done === 1 ? "" : "s"} marked as reviewed`);
      this.sel.set(new Set());
    } catch (e) {
      toast(`${done} saved, then: ${errText(e)}`, "error");
    } finally {
      this.bulk.set(false);
      this.refresh();
    }
  }
}

/* ---------- findings ---------- */

/** Who raised a finding: "AI" or "Rule · version". <span uiOriginChip [origin]="f.origin" [version]="f.rule_version"></span> */
@Component({
  selector: "span[uiOriginChip]",
  host: { class: "chip", "[attr.title]": "tip()" },
  template: `{{ ai() ? "AI" : "Rule" }}{{ version() && !ai() ? " · " + version() : "" }}`,
})
export class OriginChip {
  readonly origin = input.required<string>();
  readonly version = input<string | null>();
  protected readonly ai = computed(() => /ai|model|vision/i.test(this.origin()));
  protected readonly tip = computed(() =>
    this.ai() ? "Proposed by a local model. A person decides." : this.version() ? `Rule set ${this.version()}` : "Found by a rule",
  );
}

/** The statuses a person can give a finding (PRD v2.1 lifecycle). */
export type DispStatus = "accepted" | "rejected" | "under_review" | "waived" | "unable_to_verify" | "not_applicable" | "open";
/** `icon` is the lucide icon class, `iconClass` the classes React gave it (`<ui-disp-icon status="accepted" />` draws it). */
export const DISPOSITIONS: Record<
  DispStatus,
  { label: string; icon: LucideIconInput; iconClass: string; text: (amount: boolean) => string; confirm: string }
> = {
  accepted: {
    label: "Accept",
    confirm: "Accept",
    icon: LucideCheck,
    iconClass: "size-3.5 text-ok",
    text: (amount) =>
      amount
        ? "Accepts the finding. Nothing is deducted unless you also apply it as a settlement adjustment."
        : "Accepts that the finding is correct.",
  },
  rejected: { label: "Reject", confirm: "Reject", icon: LucideCircleX, iconClass: "size-3.5", text: () => "Records that this is not an issue." },
  under_review: {
    label: "Request information",
    confirm: "Request information",
    icon: LucideFileQuestionMark,
    iconClass: "size-3.5",
    text: () => "Keeps the finding open and records what information is needed, for example a vendor quote or a measurement.",
  },
  waived: {
    label: "Waive",
    confirm: "Waive",
    icon: LucideCircleMinus,
    iconClass: "size-3.5",
    text: () => "Accepts the finding without action, for example because it is within tolerance.",
  },
  unable_to_verify: {
    label: "Unable to verify",
    confirm: "Record as unable to verify",
    icon: LucideBan,
    iconClass: "size-3.5",
    text: () => "Records that the documents on file cannot confirm or refute this finding.",
  },
  not_applicable: {
    label: "Not applicable",
    confirm: "Mark not applicable",
    icon: LucideCircleMinus,
    iconClass: "size-3.5",
    text: () => "Records that this finding does not apply to this claim.",
  },
  open: {
    label: "Reopen",
    confirm: "Reopen",
    icon: LucideRotateCcw,
    iconClass: "size-3.5",
    text: () => "Moves the finding back to open.",
  },
};

/** A disposition's icon, as React's DISPOSITIONS[status].icon node: <ui-disp-icon status="accepted" />. Host takes no room. */
@Component({
  selector: "ui-disp-icon",
  imports: [LucideDynamicIcon],
  host: { class: "contents", "[attr.title]": "null" },
  template: `<svg [lucideIcon]="d().icon" [class]="d().iconClass"></svg>`,
})
export class DispIcon {
  readonly status = input.required<DispStatus>();
  protected readonly d = computed(() => DISPOSITIONS[this.status()]);
}

/** Findings still waiting on a person: open or under review (the old "evidence requested" counts as under review). */
export const isOpenFinding = (status: string) => status === "open" || status === "under_review" || status === "evidence_requested";

/** A decision's reason after `sep`, in quotes, or nothing: an accept in one click has no reason (calm review, 1 Dec 2026). */
export const quoted = (reason: string | null | undefined, sep = " · ") => (reason?.trim() ? `${sep}“${reason.trim()}”` : "");

const LEAKAGE = new Set(["quantity", "price", "duplicate", "scope", "out_of_scope", "leakage"]);
/** A room flag (rooms-v1, 2 Dec 2026: ROOM.scope, .count, .overlap, .paint). Its amount is what is at stake, never a
 *  saving: it is deducted only as an amount the reviewer types (the user's choice), never prefilled. */
export const isRoomFlag = (code?: string | null) => !!code?.startsWith("ROOM.");
/** The settlement deducts accepted estimate findings only (services/settlement.py adjustments: EST.*, not the totals
 *  reconciliation, and ROOM.* with a typed amount). An invoice finding has no deduction of its own: accepting it is what
 *  confirms its leakage. */
export const settlesFromEstimate = (code?: string | null) =>
  (!!code?.startsWith("EST.") && !code.startsWith("EST.reconcile")) || isRoomFlag(code);

/* Quick reasons (disc-v1, 1 Dec 2026): a click puts one in the reason box, still editable, for the findings people
 * decide most: a photo against the text, documents that differ, and lines that may repeat. A reviewer's words only:
 * never the photo reader's conclusion about cause, coverage or fraud. */
// by code, or by the rule family a Brief card carries ("ADJ.contradiction"); mirrors services/disc.py
const PHOTO_TEXT = /^(PHO\.(count(\.|$)|scope\.(carpet|paint|dishwasher$)|roof_condition)|EVD\.(scope_photo|text_photo))/;
const TEXT_TEXT = /^(ADJ\.((contradiction|rpt|progress)(\.|$)|scope_expanded|scope_missing|expert_fee_vs_invoice)|EVD\.cross_doc|EST\.X03)/;
const DUPLICATE = /^(EST|FIN)\.duplicate(\.|$)/;
const REASONS: Record<"photo" | "text" | "duplicate", Partial<Record<DispStatus, string[]>>> = {
  photo: {
    accepted: ["The photo shows less damage than the text says", "The scope is larger than the damage shown"],
    rejected: ["Damage can be hidden from the camera", "Another photo shows the rest of the item", "Agreed with the contractor"],
    under_review: ["Ask for photos of the whole item", "Ask the adjuster to confirm the scope"],
  },
  text: {
    accepted: ["The documents disagree; the later one stands", "Confirmed with the adjuster"],
    rejected: ["Both say the same in different words", "The later document corrects the earlier one"],
    under_review: ["Ask the adjuster which is right", "Ask for the document that settles it"],
  },
  duplicate: {
    accepted: ["The same work is billed twice"],
    rejected: ["Different work on the same item", "Different items", "Different rooms or areas"],
    under_review: ["Ask the contractor what each line covers"],
  },
};

export function reasonChips(f: { code?: string | null; category?: string | null }, status: DispStatus | null): string[] {
  if (!status) return [];
  const code = f.code ?? "";
  const fam = f.category === "duplicate" || DUPLICATE.test(code) ? "duplicate" : PHOTO_TEXT.test(code) ? "photo" : TEXT_TEXT.test(code) ? "text" : null;
  return fam ? (REASONS[fam][status] ?? []) : [];
}

/** What DispositionDialog reads of a finding. */
export interface DispositionFinding {
  id: string;
  title: string;
  amount?: string | null;
  category?: string | null;
  code?: string | null;
  status?: string | null;
}

/** The reason dialog for one disposition. Accepting a finding with an amount (or a leakage category) offers "Apply as settlement adjustment".
 *  `decided` (React onDecided): fires after a decision is saved (not after a reopen), e.g. to move on to the next card;
 *  `close` (React onClose) after a save too, and on Cancel.
 *  `deduct` (calm review, 1 Dec 2026): "Accept and deduct", its own deliberate choice: the amount, prefilled and editable,
 *  becomes a settlement adjustment. `quick`: the server takes an accept with no reason, so the reason box is optional.
 * <ui-disposition-dialog [claimId]="id" [finding]="f" [status]="mode()" (close)="mode.set(null)" (decided)="next()" />
 * The host takes no room (the dialog floats in an overlay). */
@Component({
  selector: "ui-disposition-dialog",
  imports: [UI],
  host: { class: "hidden" },
  template: `
    <ui-reason-modal
      [open]="!!status()"
      [title]="title()"
      [description]="description()"
      [valueLabel]="valueLabel()"
      [initialValue]="room() ? '' : (finding().amount ?? '')"
      [checkbox]="checkbox()"
      [suggestions]="suggestions()"
      [confirmLabel]="confirmLabel()"
      confirmVariant="primary"
      [reasonRequired]="reasonRequired()"
      [busy]="disp.isPending()"
      [error]="status() ? disp.error() : null"
      (close)="close.emit()"
      (confirm)="submit($event)"
    />
  `,
})
export class DispositionDialog {
  readonly claimId = input.required<string>();
  readonly finding = input.required<DispositionFinding>();
  readonly status = input.required<DispStatus | null>();
  readonly deduct = input(false, { transform: booleanAttribute });
  readonly quick = input(false, { transform: booleanAttribute });
  readonly close = output<void>();
  readonly decided = output<void>();

  protected readonly disp = injectDisposition(() => this.claimId());
  private readonly d = computed(() => {
    const s = this.status();
    return s ? DISPOSITIONS[s] : null;
  });
  private readonly accepting = computed(() => this.status() === "accepted");
  // a room flag's amount is at stake, not a saving: accepting it deducts nothing, and deducting takes only an amount the
  // reviewer types, with how they worked it out (rooms-v1, the user's choice of 2 Dec 2026; api/claims.py checks it too)
  protected readonly room = computed(() => isRoomFlag(this.finding().code));
  private readonly deducting = computed(() => this.accepting() && this.deduct() && (!!this.finding().amount || this.room()));
  private readonly withAmount = computed(() => this.accepting() && (this.room() ? this.deducting() : !!this.finding().amount));
  private readonly adjustable = computed(() => {
    const f = this.finding();
    return (
      this.accepting() && !this.deducting() && !this.room() && settlesFromEstimate(f.code) && (!!f.amount || LEAKAGE.has(f.category ?? ""))
    );
  });
  protected readonly title = computed(() => {
    const f = this.finding();
    return this.deducting() ? `Accept and deduct: ${f.title}` : `${this.d()?.label ?? ""}: ${f.title}`;
  });
  protected readonly description = computed(() => {
    const f = this.finding();
    return this.deducting()
      ? this.room()
        ? `${f.amount ? `${money(f.amount, true)} is what the flagged lines put at stake, not a saving: the lighter work still costs something. ` : ""}Type the amount to deduct and say how you worked it out. It becomes a settlement adjustment; reopen the item to take it back.`
        : "The amount becomes a settlement adjustment: it is deducted from this claim's settlement. Reopen the item to take it back. A reason is needed only if you change the amount."
      : this.room() && this.accepting()
        ? "Accepts the room flag. Nothing is deducted: its amount is what is at stake, not a saving. To deduct, use Accept and deduct on the Rooms tab and type the amount."
        : this.d()?.text(!!f.amount);
  });
  protected readonly valueLabel = computed(() => (this.withAmount() ? (this.deducting() ? "Amount to deduct" : "Amount") : undefined));
  protected readonly checkbox = computed(() =>
    this.adjustable() ? { label: "Apply as settlement adjustment", hint: "Without this, accepting records the finding but deducts nothing." } : undefined,
  );
  protected readonly suggestions = computed(() => (this.deducting() ? [] : reasonChips(this.finding(), this.status())));
  protected readonly confirmLabel = computed(() => (this.deducting() ? "Accept and deduct" : (this.d()?.confirm ?? "Save")));
  protected readonly reasonRequired = computed(() => (this.room() && this.deducting()) || !(this.quick() && this.accepting()));

  protected submit(e: { reason: string; value: string; checked: boolean }) {
    const status = this.status();
    if (!status) return;
    const f = this.finding();
    this.disp.mutate(
      {
        id: f.id,
        status,
        reason: e.reason,
        amount: this.withAmount() ? e.value : undefined,
        treatment: this.deducting() || (this.adjustable() && e.checked) ? "adjust" : undefined,
        prev: f.status ?? undefined,
      },
      {
        onSuccess: () => {
          this.close.emit();
          if (status !== "open") this.decided.emit();
        },
      },
    );
  }
}

const MORE_BTN = btnClass("ghost", "sm");

/** Accept / Reject / Request information / More for a finding, or Reopen once it is decided.
 * <ui-finding-actions [f]="f" [claimId]="id" (decided)="next()" />  Host: the flex row (React's div); the dialog is inside it. */
@Component({
  selector: "ui-finding-actions",
  imports: [UI, DispIcon, DispositionDialog, LucideChevronDown],
  host: { class: "mt-2.5 flex flex-wrap gap-1.5", "[attr.title]": "null" },
  template: `
    @if (isOpen()) {
      <button uiButton size="sm" variant="secondary" (click)="mode.set('accepted')"><ui-disp-icon status="accepted" /> Accept</button>
      <button uiButton size="sm" variant="ghost" (click)="mode.set('rejected')"><ui-disp-icon status="rejected" /> Reject</button>
      @if (f().status === "open") {
        <button uiButton size="sm" variant="ghost" (click)="mode.set('under_review')"><ui-disp-icon status="under_review" /> Request information</button>
      }
      <ui-menu label="More ways to close this finding" width="w-48" [triggerClass]="moreBtn" [items]="moreItems">
        More <svg lucideChevronDown class="size-3.5" aria-hidden="true"></svg>
      </ui-menu>
    } @else {
      <button uiButton size="sm" variant="ghost" (click)="mode.set('open')"><ui-disp-icon status="open" /> Reopen</button>
    }
    <ui-disposition-dialog [claimId]="claimId()" [finding]="f()" [status]="mode()" (close)="mode.set(null)" (decided)="decided.emit()" />
  `,
})
export class FindingActions {
  readonly f = input.required<FindingT>();
  readonly claimId = input.required<string>();
  readonly decided = output<void>();

  protected readonly mode = signal<DispStatus | null>(null);
  protected readonly moreBtn = MORE_BTN;
  protected readonly isOpen = computed(() => isOpenFinding(this.f().status));
  protected readonly moreItems: MenuItemT[] = (["waived", "unable_to_verify", "not_applicable"] as DispStatus[]).map((m) => ({
    id: m,
    label: DISPOSITIONS[m].label,
    icon: DISPOSITIONS[m].icon,
    onSelect: () => this.mode.set(m),
  }));
}

const SEV_MARK: Record<string, string> = {
  blocker: "bg-danger",
  high: "bg-danger",
  medium: "bg-warn",
  low: "bg-fg-3",
  info: "bg-fg-3",
};
const STATUS_ORDER: Record<string, number> = {
  open: 0, under_review: 1, evidence_requested: 1, accepted: 2, confirmed: 2, waived: 3, unable_to_verify: 3, not_applicable: 4, rejected: 4, dismissed: 4, resolved: 5,
};
const SEV_ORDER: Record<string, number> = { blocker: 0, high: 1, medium: 2, low: 3, info: 4 };

/** A claim's findings, open ones first, each with its proof, origin and decisions.
 * <ui-finding-list [findings]="fs" [claimId]="id" [canAct]="can" [limit]="5" inset />
 * Slot `empty` replaces the default "Nothing flagged" state. `inset`: rows carry their own side padding (inside a card's
 * divided list, such as Needs you). `limit`: show this many rows, then one "Show N more" row (long groups in Needs you).
 * Host: display: contents (the root is the list or the empty state). */
@Component({
  selector: "ui-finding-list",
  imports: [UI, SourceButton, TechRef, OriginChip, FindingActions, LucideCircleCheck],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!findings().length) {
      @if (s.has("empty")) {
        <ng-content select="[slot=empty]" />
      } @else {
        <ui-empty title="Nothing flagged">
          <svg lucideCircleCheck class="size-6" slot="icon"></svg>
          The rules and AI checks found nothing here that needs a decision.
        </ui-empty>
      }
    } @else {
      <ul class="divide-y divide-line">
        @for (f of sorted().slice(0, cut()); track f.id; let i = $index) {
          @let closed = !isOpenFinding(f.status);
          <li [class]="liCls()" [style.--i]="min(i, 8)">
            <div class="flex gap-4">
              <span aria-hidden="true" [class]="markCls(f, closed)"></span>
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-start justify-between gap-2">
                  <div class="min-w-0 flex-1">
                    <div class="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                      <span [class]="closed ? 'font-medium text-fg-2' : 'font-medium text-fg'">{{ f.title }}</span>
                      <span [class]="sevCls(f, closed)">{{ titleCase(f.severity) }}</span>
                    </div>
                    @if (f.detail) {
                      <p class="mt-1 max-w-[80ch] text-sm text-pretty text-fg-2">{{ f.detail }}</p>
                    }
                  </div>
                  <div class="flex shrink-0 items-center gap-2.5">
                    @if (f.amount) {
                      <span [class]="closed ? 'num text-base font-semibold text-fg-3' : 'num text-base font-semibold text-fg'">{{ money(f.amount, true) }}</span>
                    }
                    <!-- inside Needs you every row is open: the pill only shows a different status -->
                    @if (!(inset() && f.status === "open")) {
                      <span uiPill [status]="f.status"></span>
                    }
                  </div>
                </div>
                <div class="mt-2 flex flex-wrap items-center gap-2 text-xs text-fg-3">
                  <span uiOriginChip [origin]="f.origin" [version]="f.rule_version"></span>
                  @if (f.category) {
                    <span class="chip">{{ titleCase(f.category) }}</span>
                  }
                  <ui-source-button [refs]="f.refs" [title]="f.title" />
                  <!-- PRD v2.1 §18: a standards evidence check shows its citation and limits -->
                  @if (f.code?.startsWith("STD.")) {
                    <ui-tech-ref [checkId]="f.code" />
                  }
                  @if (leakage.has(f.category ?? "") && isOpenFinding(f.status)) {
                    <span class="text-warn">Potential leakage. Not savings until a reviewer confirms it.</span>
                  }
                  @if (f.disposition; as d) {
                    <span
                      >{{ titleCase(f.status) }} by {{ d.by }} · {{ ago(d.at) }}{{ quoted(d.reason) }}{{ d.amount ? " · " + money(d.amount, true) : "" }}</span
                    >
                  }
                </div>
                @if (canAct()) {
                  <ui-finding-actions [f]="f" [claimId]="claimId()" />
                }
              </div>
            </div>
          </li>
        }
        @if (cut() < sorted().length) {
          <li [class]="moreCls()">
            <button type="button" class="link ml-[23px] text-[13px] font-medium" (click)="all.set(true)">Show {{ sorted().length - cut() }} more</button>
          </li>
        }
      </ul>
    }
  `,
})
export class FindingList {
  readonly findings = input.required<FindingT[]>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  readonly inset = input(false, { transform: booleanAttribute });
  readonly limit = input<number>();

  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly all = signal(false);
  protected readonly isOpenFinding = isOpenFinding;
  protected readonly quoted = quoted;
  protected readonly titleCase = titleCase;
  protected readonly money = money;
  protected readonly ago = ago;
  protected readonly leakage = LEAKAGE;
  protected readonly min = Math.min;
  protected readonly sorted = computed(() =>
    [...this.findings()].sort(
      (a, b) => (STATUS_ORDER[a.status] ?? 9) - (STATUS_ORDER[b.status] ?? 9) || (SEV_ORDER[a.severity] ?? 9) - (SEV_ORDER[b.severity] ?? 9),
    ),
  );
  protected readonly cut = computed(() => {
    const n = this.sorted().length;
    const l = this.limit();
    return l && !this.all() && n > l + 1 ? l : n;
  });
  protected readonly liCls = computed(() => cx("reveal py-3.5", this.inset() ? "px-5 sm:px-6" : "first:pt-0 last:pb-0"));
  protected readonly moreCls = computed(() => cx("py-2.5", this.inset() ? "px-5 sm:px-6" : "pb-0"));

  protected markCls(f: FindingT, closed: boolean) {
    return cx("mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px]", closed ? "bg-line-2" : (SEV_MARK[f.severity] ?? "bg-fg-3"));
  }
  protected sevCls(f: FindingT, closed: boolean) {
    return cx("text-[12px]", f.severity === "blocker" && !closed ? "font-medium text-danger" : "text-fg-3");
  }
}

/* ---------- validations ---------- */

const OUTCOME = {
  pass: { icon: LucideCircleCheck, cls: "text-ok", label: "Pass" },
  warning: { icon: LucideTriangleExclamationPoint, cls: "text-warn", label: "Warning" },
  fail: { icon: LucideCircleX, cls: "text-danger", label: "Fail" },
  not_applicable: { icon: LucideCircleMinus, cls: "text-fg-3", label: "Not applicable" },
} as const;

const COMPARE_LABEL: Record<string, string> = { fnol: "FNOL", policy: "Policy", claim: "Claim record", claim_id: "Claim", reasons: "Why" };

function show(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (Array.isArray(v)) return v.map(show).join(", ");
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

/** A small comparison grid (FNOL against policy against claim record …) with a Match column.
 * <ui-compare-table [rows]="v.compare" /> */
@Component({
  selector: "ui-compare-table",
  imports: [LucideCheck, LucideX],
  host: { class: "mt-2 block overflow-x-auto rounded-lg shadow-[0_0_0_1px_var(--bd)]", "[attr.title]": "null" },
  template: `
    <table class="tbl text-xs">
      <thead>
        <tr>
          @if (hasLabel()) {
            <th></th>
          }
          @for (k of keys(); track k) {
            <th>{{ COMPARE_LABEL[k] ?? titleCase(k) }}</th>
          }
          @if (hasMatch()) {
            <th class="text-center">Match</th>
          }
        </tr>
      </thead>
      <tbody>
        @for (r of rows(); track $index) {
          <tr>
            @if (hasLabel()) {
              <td class="font-medium text-slate-700">{{ show(r["label"]) }}</td>
            }
            @for (k of keys(); track k) {
              <td class="text-slate-700">{{ show(r[k]) }}</td>
            }
            @if (hasMatch()) {
              <td class="text-center">
                @if (r["match"]) {
                  <svg lucideCheck class="inline size-4 text-emerald-600"></svg>
                } @else {
                  <svg lucideX class="inline size-4 text-red-500"></svg>
                }
              </td>
            }
          </tr>
        }
      </tbody>
    </table>
  `,
})
export class CompareTable {
  readonly rows = input.required<Record<string, unknown>[]>();
  protected readonly COMPARE_LABEL = COMPARE_LABEL;
  protected readonly titleCase = titleCase;
  protected readonly show = show;
  protected readonly keys = computed(() =>
    Array.from(new Set(this.rows().flatMap((r) => Object.keys(r)))).filter((k) => k !== "match" && k !== "label"),
  );
  protected readonly hasLabel = computed(() => this.rows().some((r) => "label" in r));
  protected readonly hasMatch = computed(() => this.rows().some((r) => "match" in r));
}

/** The validations of a document set: outcome, detail, comparison, proof and the finding behind each.
 * <ui-validation-list [validations]="v" [claimId]="id" [canAct]="can" />  Host: display: contents. */
@Component({
  selector: "ui-validation-list",
  imports: [UI, SourceButton, CompareTable, FindingActions, LucideDynamicIcon],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!validations().length) {
      <ui-empty title="No validations yet">Checks run once the FNOL has been read.</ui-empty>
    } @else {
      <ul class="divide-y divide-line">
        @for (v of validations(); track v.code; let i = $index) {
          @let o = outcome(v);
          <li class="reveal flex gap-3 py-3.5 first:pt-0 last:pb-0" [style.--i]="min(i, 10)">
            <svg [lucideIcon]="o.icon" [class]="'mt-px size-[18px] shrink-0 ' + o.cls" role="img" [attr.aria-label]="o.label"></svg>
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-2">
                <span class="font-medium text-fg">{{ v.title }}</span>
                @if (v.blocking && v.outcome !== "pass" && v.outcome !== "not_applicable") {
                  <span uiPill tone="red">Blocks sign-off</span>
                }
              </div>
              @if (v.detail) {
                <p class="mt-0.5 max-w-[80ch] text-sm text-pretty text-fg-2">{{ v.detail }}</p>
              }
              @if ((v.compare ?? []).length > 0) {
                <ui-compare-table [rows]="v.compare" />
              }
              <div class="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-fg-3">
                @if ((v.refs ?? []).length > 0) {
                  <ui-source-button [refs]="v.refs" [title]="v.title" />
                }
                @if (v.finding; as fd) {
                  <span class="inline-flex items-center gap-1.5">
                    Finding <span uiPill [status]="fd.status"></span>
                    @if (fd.disposition) {
                      <span>by {{ fd.disposition.by }}</span>
                    }
                  </span>
                }
              </div>
              @if (v.finding && canAct()) {
                <ui-finding-actions [f]="v.finding" [claimId]="claimId()" />
              }
            </div>
          </li>
        }
      </ul>
    }
  `,
})
export class ValidationList {
  readonly validations = input.required<ValidationT[]>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  protected readonly min = Math.min;
  protected outcome(v: ValidationT) {
    return OUTCOME[v.outcome] ?? OUTCOME.not_applicable;
  }
}
