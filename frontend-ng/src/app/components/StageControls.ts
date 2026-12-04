import { NgTemplateOutlet } from "@angular/common";
import { booleanAttribute, Component, computed, contentChildren, inject, input, signal, type Signal } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import {
  LucideArrowRight,
  LucideCircleCheck,
  LucideLock,
  LucideRotateCcw,
  LucideTriangleExclamationPoint,
} from "@lucide/angular";
import { Auth } from "../core/auth";
import { errText, toast } from "../core/toast";
import { injectRefreshClaim } from "../hooks";
import { api, ApiError } from "../lib/api";
import { dateTime, plural } from "../lib/format";
import { normStage, stageLabel, stagePerm, stageRoute, stageShort, STAGE_ORDER } from "../lib/stages";
import { btnClass, cx } from "../ui/cx";
import { UI } from "../ui/index";
import { Slot, slotSet } from "../ui/slot";
import type { Progress } from "./reviewlist/model";

/* frontend/src/components/StageControls.tsx */

/** React useCanStage(stage): may the signed-in user sign off this stage? Call it in a field initializer.
 * `protected readonly can = injectCanStage(() => this.stage());` */
export function injectCanStage(stage: () => string): Signal<boolean> {
  const auth = inject(Auth);
  return computed(() => auth.can(stagePerm(stage())));
}

export const isDone = (status: string) => status === "completed" || status === "waived";

/** "3 of 12 decided" over a thin line (calm review, 1 Dec 2026), then what the count does not say (the projected content,
 *  React's `extra`). <ui-progress-hint [p]="progress" /> */
@Component({
  selector: "ui-progress-hint",
  host: { class: "flex min-w-0 flex-1 flex-col gap-1.5", "[attr.title]": "null" },
  template: `
    <span class="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-0.5">
      <span class="font-medium whitespace-nowrap text-fg"><span class="num">{{ p().decided }}</span> of <span class="num">{{ p().total }}</span> decided</span>
      <ng-content />
    </span>
    <span
      role="progressbar"
      aria-label="Items decided"
      aria-valuemin="0"
      [attr.aria-valuemax]="p().total"
      [attr.aria-valuenow]="p().decided"
      [attr.aria-valuetext]="p().decided + ' of ' + p().total + ' decided'"
      class="block h-[3px] w-full max-w-[320px] overflow-hidden rounded-full bg-line"
    >
      <span [class]="barCls()" [style.transform]="'scaleX(' + share() + ')'"></span>
    </span>
  `,
})
export class ProgressHint {
  readonly p = input.required<Progress>();
  protected readonly share = computed(() => (this.p().total ? this.p().decided / this.p().total : 1));
  protected readonly barCls = computed(() =>
    cx("block h-full origin-left rounded-full transition-transform duration-500 ease-out", this.p().open ? "bg-accent" : "bg-ok"),
  );
}

const LINK_BTN = btnClass();

/** Sticky sign-off bar: complete (with the 409 problems gate and override-with-reason), proceed, reopen.
 *  `progress` (calm review, 1 Dec 2026; the server's count for this stage): the bar leads with "n of N decided", slot
 *  `hint` follows it (keep it to what the count does not say), and the button stays a quiet "Sign off with k open" until
 *  nothing is open. The server's gate and the override are the same either way.
 * <ui-stage-bar [claimId]="c.id" stage="estimate" [status]="v.stage.status" [completedAt]="v.stage.completed_at" [note]="v.stage.note"
 *     [locked]="v.locked" [progress]="progress"><span slot="hint">…</span></ui-stage-bar>
 * Host: display: contents (React rendered a Fragment: the sticky <ui-action-bar> and three dialogs). */
@Component({
  selector: "ui-stage-bar",
  imports: [UI, RouterLink, NgTemplateOutlet, ProgressHint, LucideArrowRight, LucideCircleCheck, LucideLock, LucideRotateCcw, LucideTriangleExclamationPoint],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <!-- the caller's hint, placed by both branches below. Angular gives projected content to the FIRST <ng-content>
         whose selector matches, so a second <ng-content select="[slot=hint]"> would never fill: one placeholder here -->
    <ng-template #hintSlot><ng-content select="[slot=hint]" /></ng-template>
    <ui-action-bar>
      @if (done()) {
        <ng-container slot="hint">
          <svg lucideCircleCheck class="size-4 shrink-0 text-ok" aria-hidden="true"></svg>
          <span class="font-medium text-fg">{{ status() === "waived" ? "Signed off with override" : "Signed off" }}</span>
          <span class="hidden text-fg-3 sm:inline">{{ dateTime(completedAt()) }}</span>
          @if (note()) {
            <span class="hidden truncate text-xs text-fg-3 md:inline">· {{ note() }}</span>
          }
        </ng-container>
      } @else if (counted()) {
        <ng-container slot="hint"><ui-progress-hint [p]="progress()!"><ng-container [ngTemplateOutlet]="hintSlot" /></ui-progress-hint></ng-container>
      } @else if (s.has("hint")) {
        <ng-container slot="hint"><ng-container [ngTemplateOutlet]="hintSlot" /></ng-container>
      }
      @if (!can()) {
        <span class="flex items-center gap-1.5 text-xs text-fg-3"><svg lucideLock class="size-3.5" aria-hidden="true"></svg> Your role can view this stage but not sign it off</span>
      } @else if (locked()) {
        <span class="flex items-center gap-1.5 text-xs text-fg-3"><svg lucideLock class="size-3.5" aria-hidden="true"></svg> Claim is closed and locked</span>
      } @else if (done()) {
        <button uiButton variant="secondary" (click)="reopen.set(true)"><svg lucideRotateCcw class="size-4"></svg> Reopen</button>
      } @else if (openLeft() > 0) {
        <!-- quiet until everything is decided, and asked once (a stage may sign off with items open); the server's gate
             and its override come after, as before -->
        <button uiButton variant="secondary" [loading]="busy()" (click)="early.set(true)">Sign off with {{ openLeft() }} open</button>
      } @else {
        <button uiButton [loading]="busy()" (click)="complete(false)">
          <!-- one span: the words keep normal spaces (each child of a button is a flex item, spaced by its gap) -->
          @if (nextHref()) {
            <span>
              <span class="sm:hidden">Complete, go to </span>
              <span class="max-sm:hidden">Complete and go to </span>
              <ng-container *ngTemplateOutlet="nextName" />
            </span>
          } @else {
            {{ "Complete " + label() }}
          }
          <svg lucideArrowRight class="size-4"></svg>
        </button>
      }
      @if (done() && nextHref()) {
        <a [routerLink]="nextHref()" [class]="LINK_BTN">
          <span>Go to <ng-container *ngTemplateOutlet="nextName" /></span>
          <svg lucideArrowRight class="size-4"></svg>
        </a>
      }
    </ui-action-bar>

    <ui-modal [open]="early()" (close)="early.set(false)" [title]="'Sign off with ' + plural(openLeft(), 'item') + ' open?'">
      <svg lucideTriangleExclamationPoint class="size-4 text-warn" slot="icon"></svg>
      <p class="text-sm text-pretty text-fg-2">
        {{ progress()?.decided ?? 0 }} of {{ progress()?.total ?? 0 }} items in {{ label() }} are decided. The
        {{ openLeft() === 1 ? "open one stays" : openLeft() + " open ones stay" }} open on the claim. Signing off records your name and the time
        in the audit trail.
      </p>
      <ng-container slot="footer">
        <button uiButton variant="secondary" (click)="early.set(false)">Keep reviewing</button>
        <button uiButton (click)="early.set(false); complete(false)">Sign off anyway</button>
      </ng-container>
    </ui-modal>

    <ui-modal [open]="!!problems()" (close)="busy() || problems.set(null)" [title]="label() + ' is not ready to sign off'">
      <svg lucideTriangleExclamationPoint class="size-4 text-warn" slot="icon"></svg>
      <ul class="space-y-2">
        @for (p of problems(); track p) {
          <li class="flex items-start gap-3 rounded-lg bg-warn-soft px-3 py-2 text-sm text-fg">
            <span aria-hidden="true" class="mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px] bg-warn"></span>
            {{ p }}
          </li>
        }
      </ul>
      <ui-notice tone="info" class="mt-4">
        An override records your name, the time and your reason in the audit trail. The stage shows as Waived, not Completed.
      </ui-notice>
      <ui-field label="Override reason" required class="mt-4" hint="At least 5 characters.">
        <textarea
          class="input min-h-[84px]"
          [value]="reason()"
          (input)="reason.set($any($event.target).value)"
          placeholder="Why it is safe to proceed now"
        ></textarea>
      </ui-field>
      @if (err()) {
        <ui-error-box [error]="err()" class="mt-3" />
      }
      <ng-container slot="footer">
        <button uiButton variant="secondary" (click)="problems.set(null)">Go back and resolve</button>
        <button uiButton variant="danger" [loading]="busy()" [disabled]="reason().trim().length < 5" (click)="complete(true)">Override and sign off</button>
      </ng-container>
    </ui-modal>

    <ui-reason-modal
      [open]="reopen()"
      [title]="'Reopen ' + label()"
      description="The stage goes back to In progress. Values already reviewed keep their history."
      confirmLabel="Reopen stage"
      [busy]="reopening()"
      [error]="reopenErr()"
      (close)="reopen.set(false)"
      (confirm)="doReopen($event.reason)"
    />

    <!-- phones get the short stage names: the full ones run past a phone's width (27 Nov) -->
    <ng-template #nextName><span class="sm:hidden">{{ stageShort(next()) }}</span><span class="max-sm:hidden">{{ stageLabel(next()) }}</span></ng-template>
  `,
})
export class StageBar {
  readonly claimId = input.required<string>();
  readonly stage = input.required<string>();
  readonly status = input.required<string>();
  readonly completedAt = input<string | null>();
  readonly note = input<string | null>();
  readonly locked = input(false, { transform: booleanAttribute });
  readonly progress = input<Progress | null>();

  private readonly router = inject(Router);
  private readonly refresh = injectRefreshClaim(() => this.claimId());
  protected readonly can = injectCanStage(() => this.stage());
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly busy = signal(false);
  protected readonly problems = signal<string[] | null>(null);
  protected readonly reason = signal("");
  protected readonly err = signal<unknown>(null);
  protected readonly reopen = signal(false);
  protected readonly reopenErr = signal<unknown>(null);
  protected readonly reopening = signal(false);
  protected readonly early = signal(false);
  protected readonly LINK_BTN = LINK_BTN;
  protected readonly dateTime = dateTime;
  protected readonly plural = plural;
  protected readonly stageShort = stageShort;
  protected readonly stageLabel = stageLabel;

  protected readonly done = computed(() => isDone(this.status()));
  protected readonly next = computed(() => STAGE_ORDER[STAGE_ORDER.indexOf(normStage(this.stage())) + 1]);
  protected readonly nextHref = computed(() => {
    const n = this.next();
    return n ? `/claims/${this.claimId()}/${stageRoute(n)}` : null;
  });
  protected readonly label = computed(() => stageLabel(this.stage()));
  protected readonly counted = computed(() => {
    const p = this.progress();
    return !!p && p.total > 0;
  });
  protected readonly openLeft = computed(() => (this.counted() ? this.progress()!.open : 0));

  protected async complete(override: boolean) {
    const id = this.claimId();
    const stage = this.stage();
    const label = this.label();
    this.busy.set(true);
    this.err.set(null);
    try {
      const r = await api.post<{ status: string }>(`/api/claims/${id}/stages/${stage}/complete`, override ? { override: true, reason: this.reason().trim() } : {});
      this.problems.set(null);
      this.refresh();
      toast(r.status === "waived" ? `${label} signed off with an override` : `${label} complete`);
      const href = this.nextHref();
      if (href) void this.router.navigateByUrl(href);
    } catch (e) {
      if (!override && e instanceof ApiError && e.status === 409 && e.problems.length) {
        this.reason.set("");
        this.problems.set(e.problems);
      } else if (override) this.err.set(e);
      else toast(errText(e), "error");
    } finally {
      this.busy.set(false);
    }
  }

  protected async doReopen(why: string) {
    this.reopening.set(true);
    this.reopenErr.set(null);
    try {
      await api.post(`/api/claims/${this.claimId()}/stages/${this.stage()}/reopen`, { reason: why });
      this.reopen.set(false);
      this.refresh();
      toast(`${this.label()} reopened`);
    } catch (e) {
      this.reopenErr.set(e);
    } finally {
      this.reopening.set(false);
    }
  }
}
