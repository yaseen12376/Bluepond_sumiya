import { booleanAttribute, Component, computed, contentChildren, input, signal } from "@angular/core";
import {
  LucideCircleCheck,
  LucideCircleDashed,
  LucideCircleMinus,
  LucideCircleX,
  LucideDynamicIcon,
  LucideUndo2,
  type LucideIconInput,
} from "@lucide/angular";
import { injectDecision } from "../hooks";
import { ago } from "../lib/format";
import type { ComparisonT, DecisionT } from "../lib/types";
import { cx, type Tone } from "../ui/cx";
import { UI } from "../ui/index";
import { Slot, slotSet } from "../ui/slot";

/* frontend/src/components/decisions.tsx */

export interface DecisionOption {
  value: string;
  label: string;
  tone: Tone;
  /** Rationale required (always true for coverage decisions). */
  reason: boolean;
}

/* The chosen segment is raised (a surface with a hairline), its colour only in the text and a dot: no filled, glowing pill. */
const RAISED = "bg-surface shadow-[0_0_0_1px_var(--bd2),0_1px_2px_rgb(16_24_40/0.08)]";
const TONE_ON: Partial<Record<Tone, string>> = {
  green: cx(RAISED, "text-ok"),
  red: cx(RAISED, "text-danger"),
  amber: cx(RAISED, "text-warn"),
  slate: cx(RAISED, "text-fg"),
  blue: cx(RAISED, "text-accent"),
};

/**
 * Segmented decision control. The rule proposal is shown elsewhere; this records what the person decides.
 * Decisions are superseded (never edited), and withdrawing one keeps the earlier record in the audit trail.
 * <ui-decision-control [claimId]="id" stage="adjuster" [subject]="it.key" [options]="OPTIONS" [current]="it.decision"
 *     [canDecide]="can" [itemLabel]="it.name" [proposal]="it.proposal" compact />
 * The host is the control's column (React's root div); the two dialogs float in overlays.
 */
@Component({
  selector: "ui-decision-control",
  imports: [UI, LucideUndo2],
  host: { "[class]": "hostCls()", "[attr.title]": "null" },
  template: `
    <div role="radiogroup" [attr.aria-label]="'Decision for ' + itemLabel()" [class]="groupCls()">
      @for (o of options(); track o.value) {
        @let on = current()?.decision === o.value;
        <button
          type="button"
          role="radio"
          [attr.aria-checked]="on"
          [disabled]="!canDecide() || m.isPending()"
          [attr.title]="titleOf(o)"
          (click)="pick(o)"
          [class]="segCls(o, on)"
        >
          @if (on) {
            <span aria-hidden="true" class="size-1.5 rounded-full bg-current"></span>
          }
          {{ o.label }}
        </button>
      }
    </div>
    @if (current(); as cur) {
      <div class="flex max-w-[260px] items-center gap-1.5 text-[11px] text-slate-500">
        <span class="truncate" [attr.title]="cur.rationale ?? null"
          >{{ cur.by }} · {{ ago(cur.at) }}{{ cur.rationale ? " · “" + cur.rationale + "”" : "" }}</span
        >
        @if (canDecide()) {
          <button
            type="button"
            (click)="withdraw.set(true)"
            class="inline-flex shrink-0 items-center gap-0.5 text-slate-400 hover:text-slate-700"
            title="Withdraw this decision"
          >
            <svg lucideUndo2 class="size-3"></svg>
          </button>
        }
      </div>
    } @else if (canDecide()) {
      <div class="text-[11px] text-slate-400">Not decided yet</div>
    }
    <ui-reason-modal
      [open]="!!ask()"
      [title]="ask() ? ask()!.label + ': ' + itemLabel() : ''"
      [confirmLabel]="ask() ? 'Record “' + ask()!.label + '”' : 'Record'"
      [busy]="m.isPending()"
      [error]="m.error()"
      (close)="ask.set(null)"
      (confirm)="record($event.reason)"
    >
      <ng-container slot="description">
        @if (proposal()) {
          <p class="mb-2 rounded-lg bg-slate-50 px-3 py-2 text-[13px] text-slate-600 ring-1 ring-slate-200/70 ring-inset">
            <span class="font-medium text-slate-800">Rule proposal:</span> {{ proposal() }}
          </p>
        }
        Your rationale is stored with the decision, your name and the time.
      </ng-container>
    </ui-reason-modal>
    <ui-reason-modal
      [open]="withdraw()"
      [title]="'Withdraw decision: ' + itemLabel()"
      description="The item goes back to undecided. The withdrawn decision stays in the audit trail."
      confirmLabel="Withdraw"
      confirmVariant="danger"
      [reasonRequired]="false"
      [busy]="m.isPending()"
      [error]="m.error()"
      (close)="withdraw.set(false)"
      (confirm)="clear($event.reason)"
    />
  `,
})
export class DecisionControl {
  readonly claimId = input.required<string>();
  readonly stage = input.required<"initial_review" | "adjuster">();
  readonly subject = input.required<string>();
  readonly options = input.required<DecisionOption[]>();
  readonly current = input.required<DecisionT | null>();
  readonly canDecide = input.required<boolean>();
  readonly itemLabel = input.required<string>();
  readonly proposal = input<string>();
  readonly compact = input(false, { transform: booleanAttribute });

  protected readonly m = injectDecision(() => this.claimId());
  protected readonly ask = signal<DecisionOption | null>(null);
  protected readonly withdraw = signal(false);
  protected readonly ago = ago;
  protected readonly hostCls = computed(() => cx("flex flex-col gap-1.5", this.compact() ? "items-start" : "items-end"));
  protected readonly groupCls = computed(() =>
    cx("inline-flex rounded-[10px] bg-surface-3 p-0.5 ring-1 ring-line ring-inset", !this.canDecide() && "opacity-70"),
  );

  protected titleOf(o: DecisionOption) {
    return this.canDecide() ? (o.reason ? `${o.label} (asks for a rationale)` : o.label) : "Your role can view but not decide";
  }
  protected segCls(o: DecisionOption, on: boolean) {
    return cx(
      "press inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium whitespace-nowrap transition-[background-color,color,box-shadow] duration-200",
      on ? (TONE_ON[o.tone] ?? TONE_ON.blue) : "text-fg-2 hover:bg-surface/70 hover:text-fg disabled:hover:bg-transparent",
      !this.canDecide() && "cursor-not-allowed",
    );
  }
  protected pick(o: DecisionOption) {
    if (!this.canDecide() || this.m.isPending()) return;
    if (this.current()?.decision === o.value) return;
    if (o.reason) this.ask.set(o);
    else this.m.mutate({ stage: this.stage(), subject: this.subject(), decision: o.value });
  }
  protected record(reason: string) {
    const ask = this.ask();
    if (ask)
      this.m.mutate(
        { stage: this.stage(), subject: this.subject(), decision: ask.value, rationale: reason },
        { onSuccess: () => this.ask.set(null) },
      );
  }
  protected clear(reason: string) {
    this.m.mutate(
      { stage: this.stage(), subject: this.subject(), decision: "clear", rationale: reason || undefined },
      { onSuccess: () => this.withdraw.set(false) },
    );
  }
}

/* ---------- comparison outcome ---------- */

const OUTCOME: Record<ComparisonT["outcome"], { icon: LucideIconInput; cls: string; tone: Tone }> = {
  match: { icon: LucideCircleCheck, cls: "text-ok", tone: "green" },
  expanded: { icon: LucideCircleMinus, cls: "text-warn", tone: "amber" },
  missing: { icon: LucideCircleMinus, cls: "text-warn", tone: "amber" },
  unclear: { icon: LucideCircleDashed, cls: "text-warn", tone: "amber" },
  contradiction: { icon: LucideCircleX, cls: "text-danger", tone: "red" },
  unavailable: { icon: LucideCircleDashed, cls: "text-fg-3", tone: "slate" },
};

export const outcomeTone = (o: ComparisonT["outcome"]): Tone => OUTCOME[o]?.tone ?? "slate";

/** The outcome as a plain coloured icon (no tinted tile); its label is shown next to it. React's `className` is
 * `iconClass`. <ui-outcome-icon [outcome]="c.outcome" iconClass="…" /> (the host takes no room) */
@Component({
  selector: "ui-outcome-icon",
  imports: [LucideDynamicIcon],
  host: { class: "contents", "[attr.title]": "null" },
  template: `<svg [lucideIcon]="o().icon" aria-hidden="true" [class]="cls()"></svg>`,
})
export class OutcomeIcon {
  readonly outcome = input.required<ComparisonT["outcome"]>();
  readonly iconClass = input<string>();
  protected readonly o = computed(() => OUTCOME[this.outcome()] ?? OUTCOME.unavailable);
  protected readonly cls = computed(() => cx("mt-px size-[18px] shrink-0", this.o().cls, this.iconClass()));
}

/* ---------- variance band ---------- */

/**
 * Where a variance sits against a +/- band. Purely visual: the percentage text is the API's exact figure,
 * and the marker position is only a picture of it.
 * <ui-variance-gauge [pct]="v.pct" [band]="v.band" [within]="v.within" />
 */
@Component({
  selector: "ui-variance-gauge",
  host: { class: "relative block h-7 w-full", "aria-hidden": "true", "[attr.title]": "null" },
  template: `
    <div class="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-slate-100"></div>
    <div
      class="anim-grow-x absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-emerald-200/80"
      style="transform-origin: center"
      [style.left]="pos(-b())"
      [style.right]="'calc(100% - ' + pos(b()) + ')'"
    ></div>
    <div class="absolute top-1/2 h-3 w-px -translate-y-1/2 bg-slate-400" style="left: 50%"></div>
    @if (p() !== null) {
      <div
        class="anim-pop absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-[3px] ring-white"
        [style.left]="pos(p()!)"
        [style.background]="within() ? '#059669' : '#d97706'"
        [style.box-shadow]="shadow()"
        [style.--i]="4"
      ></div>
    }
    <span class="absolute -bottom-1 text-[10px] text-slate-400 tabular" [style.left]="pos(-b())" style="transform: translateX(-50%)">−{{ b() }}%</span>
    <span class="absolute -bottom-1 text-[10px] text-slate-400 tabular" [style.left]="pos(b())" style="transform: translateX(-50%)">+{{ b() }}%</span>
  `,
})
export class VarianceGauge {
  readonly pct = input.required<string | null>();
  readonly band = input.required<string>();
  readonly within = input.required<boolean>();
  protected readonly p = computed(() => (this.pct() === null ? null : Number(this.pct())));
  protected readonly b = computed(() => Number(this.band()) || 10);
  private readonly span = computed(() => Math.max(this.b() * 2.5, Math.abs(this.p() ?? 0) * 1.25, 1));
  protected readonly shadow = computed(
    () => `0 0 0 1px ${this.within() ? "rgb(5 150 105 / 0.35)" : "rgb(217 119 6 / 0.35)"}, 0 4px 10px -2px rgb(10 18 48 / 0.35)`,
  );
  protected pos(x: number) {
    const span = this.span();
    return `${50 + (Math.max(-span, Math.min(span, x)) / span) * 50}%`;
  }
}

/** Icon chip + title used at the top of the Build #2 screens.
 * <ui-stage-title title="Adjuster report" sub="…"><svg lucideFileText slot="icon"></svg><ng-container slot="right">…</ng-container></ui-stage-title>
 * Slots: icon, title (rich), sub (rich), right; `title` and `sub` also take plain text as inputs. */
@Component({
  selector: "ui-stage-title",
  host: { class: "flex flex-wrap items-end justify-between gap-x-4 gap-y-3", "[attr.title]": "null" },
  template: `
    <div class="flex min-w-0 items-center gap-3">
      <span class="grid size-10 shrink-0 place-items-center rounded-xl bg-surface text-fg-2 shadow-[var(--shadow-card)] [&_svg]:size-5">
        <ng-content select="[slot=icon]" />
      </span>
      <div class="min-w-0">
        <h2 class="font-display text-[22px] leading-tight font-semibold text-ink">{{ title() }}<ng-content select="[slot=title]" /></h2>
        @if (sub() || s.has("sub")) {
          <p class="mt-0.5 text-sm text-pretty text-slate-500">{{ sub() }}<ng-content select="[slot=sub]" /></p>
        }
      </div>
    </div>
    @if (s.has("right")) {
      <div class="flex flex-wrap items-center gap-2"><ng-content select="[slot=right]" /></div>
    }
  `,
})
export class StageTitle {
  readonly title = input<string>();
  readonly sub = input<string>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
}
