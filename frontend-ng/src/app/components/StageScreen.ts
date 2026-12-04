import { NgTemplateOutlet } from "@angular/common";
import { Component, computed, contentChildren, input, model } from "@angular/core";
import { LucideCircleCheck } from "@lucide/angular";
import { prefersReducedMotion } from "../core/motion";
import { cx } from "../ui/cx";
import { UI } from "../ui/index";
import { Slot, slotSet } from "../ui/slot";
import type { Progress as StageProgress } from "./reviewlist/model";

/* frontend/src/components/StageScreen.tsx.
 *
 * One stage of a claim, laid out the same way on every stage page (v2, "show what matters, with proof"):
 *   the stage and its answer in one line → Needs you (open items only) → at most four figures → All details (today's
 *   tables and tabs, folded) → the sign-off bar.
 * A passed check is one line, not a card; model names, versions and timings live in the details.
 *
 * How React's props map here: every ReactNode prop is a slot (`slot="name"` on an element or <ng-container>), and where
 * the node was only ever text there is a string input as well (`title`, `lead`, `allClear`, `detailsSummary`). */

/** A figure's value as "12 / 14", the total set quieter. <ui-out-of [n]="12" [of]="14" /> (host takes no room) */
@Component({
  selector: "ui-out-of",
  host: { class: "contents", "[attr.title]": "null" },
  template: `{{ n() }}<span class="text-[17px] font-medium text-fg-3"> / {{ of() }}</span>`,
})
export class OutOf {
  readonly n = input.required<number>();
  readonly of = input.required<number>();
}

export type NeedTone = "danger" | "warn" | "accent" | "neutral";
const MARK: Record<NeedTone, string> = { danger: "bg-danger", warn: "bg-warn", accent: "bg-accent", neutral: "bg-fg-3" };

/** One open item: what it is, why, its proof, and what you can do about it, in one row.
 * <li uiNeedRow tone="danger" [i]="0">
 *   <ng-container slot="title">…</ng-container> <ng-container slot="detail">…</ng-container>
 *   <ng-container slot="proof">…</ng-container> <ng-container slot="meta">…</ng-container>
 *   <ng-container slot="actions">…</ng-container> …anything else is the row's body, under the line
 * </li>
 * `title` / `detail` also take plain text as inputs. */
@Component({
  selector: "li[uiNeedRow]",
  host: { class: "reveal px-5 py-3.5 sm:px-6", "[style.--i]": "min(i(), 10)", "[attr.title]": "null" },
  template: `
    <div class="flex flex-wrap items-start gap-x-4 gap-y-2">
      <span aria-hidden="true" [class]="markCls()"></span>
      <div class="min-w-0 flex-1 basis-[260px]">
        <div class="text-[14px] leading-snug font-medium text-fg">{{ title() }}<ng-content select="[slot=title]" /></div>
        @if (detail() || s.has("detail")) {
          <div class="mt-0.5 text-[13px] leading-snug text-fg-2">{{ detail() }}<ng-content select="[slot=detail]" /></div>
        }
        @if (s.has("proof") || s.has("meta")) {
          <div class="mt-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12px] text-fg-3">
            <ng-content select="[slot=proof]" />
            <ng-content select="[slot=meta]" />
          </div>
        }
      </div>
      @if (s.has("actions")) {
        <div class="flex shrink-0 flex-wrap items-center gap-2"><ng-content select="[slot=actions]" /></div>
      }
    </div>
    <div class="mt-3 sm:pl-[23px] empty:hidden"><ng-content /></div>
  `,
})
export class NeedRow {
  readonly tone = input<NeedTone>("warn");
  readonly title = input<string>();
  readonly detail = input<string>();
  readonly i = input(0);
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly min = Math.min;
  protected readonly markCls = computed(() => cx("mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px]", MARK[this.tone()]));
}

/** A group inside Needs you ("3 fields to check"), for items better shown as one table than as rows.
 * <ui-need-block title="3 fields to check" [count]="3" [i]="0"><ng-container slot="actions">…</ng-container> …table… </ui-need-block> */
@Component({
  selector: "ui-need-block",
  host: { class: "need-block reveal block", "[style.--i]": "min(i(), 10)", "[attr.title]": "null" },
  template: `
    <div class="flex flex-wrap items-center gap-x-2 gap-y-1 px-5 pt-3.5 pb-2 sm:px-6">
      <span aria-hidden="true" class="size-[7px] shrink-0 rotate-45 rounded-[1.5px] bg-warn"></span>
      <span class="ml-1.5 text-[14px] font-medium text-fg">{{ title() }}<ng-content select="[slot=title]" /></span>
      @if (count() !== undefined) {
        <span class="num text-[12.5px] text-fg-3">{{ count() }}</span>
      }
      @if (s.has("actions")) {
        <span class="ml-auto"><ng-content select="[slot=actions]" /></span>
      }
    </div>
    <ng-content />
  `,
})
export class NeedBlock {
  readonly title = input<string>();
  readonly count = input<number>();
  readonly i = input(0);
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly min = Math.min;
}

/** Bring the folded details into view once they are open (a figure or a "see all" link opens them). */
export function scrollToDetails() {
  requestAnimationFrame(() =>
    document.getElementById("all-details")?.scrollIntoView({ behavior: prefersReducedMotion() ? "auto" : "smooth", block: "start" }),
  );
}

/** The layout of a stage page.
 * <ui-stage-screen title="Estimate" [status]="v.stage.status" [lead]="lead" [needsCount]="n" [allClear]="done ? null : 'Nothing here needs you.'"
 *     [figureCols]="4" detailsSummary="…" [(detailsOpen)]="open" [progress]="progress">
 *   <ng-container slot="lead">…rich lead…</ng-container>   <ng-container slot="aside">…</ng-container>
 *   <ng-container slot="before">…</ng-container>           <ng-container slot="needs"><li uiNeedRow>…</li></ng-container>
 *   <ng-container slot="list"><ui-review-list …/></ng-container>
 *   <ng-container slot="after">…</ng-container>            <ng-container slot="figures"><div uiFigure …/>…</ng-container>
 *   <ng-container slot="details">…</ng-container>          <ng-container slot="bar"><ui-stage-bar …/></ng-container>
 * </ui-stage-screen>
 * Slots (React props of the same names): title, lead, aside, before, needs, list, after, allClear, figures, details, bar.
 * - With slot `list` (calm review, 1 Dec 2026: the stage's review list) the figures come first, under the title, and
 *   "Needs you" is a heading over the list's own group cards; slot `needs` (if any) is a card above it. `progress` is the
 *   server's count for this stage (the tracker and the sign-off bar read the same).
 * - `needsCount`: open items only (NeedRow / NeedBlock in slot `needs`); shown when > 0.
 * - `allClear`: the one line shown when nothing is open; `null` shows nothing (a signed-off stage), left out shows
 *   "Nothing here needs you."; slot `allClear` is the same line with rich content.
 * - `figures`: at most four <div uiFigure>s. `details`: today's tables and tabs, folded; `detailsOpen` is two-way
 *   (React's `detailsOpen` + `onDetailsOpen`). `before`: anything that must sit above Needs you (a hero, a lock notice);
 *   `after`: right after Needs you, before the figures (the settlement's approval chain). */
@Component({
  selector: "ui-stage-screen",
  imports: [UI, NgTemplateOutlet, LucideCircleCheck],
  host: { class: "block space-y-5", "[attr.title]": "null" },
  template: `
    <header class="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
      <div class="min-w-0">
        <div class="flex flex-wrap items-center gap-x-2.5 gap-y-1">
          <h2 class="text-[19px] leading-tight font-semibold tracking-[-0.015em] text-fg">{{ title() }}<ng-content select="[slot=title]" /></h2>
          @if (status()) {
            <span uiPill [status]="status()" dot></span>
          }
        </div>
        @if (lead() || s.has("lead")) {
          <p class="mt-1 max-w-[86ch] text-[14.5px] leading-snug text-pretty text-fg-2">{{ lead() }}<ng-content select="[slot=lead]" /></p>
        }
      </div>
      @if (s.has("aside")) {
        <div class="flex flex-wrap items-center gap-2"><ng-content select="[slot=aside]" /></div>
      }
    </header>

    @if (hasList() && s.has("figures")) {
      <ng-container *ngTemplateOutlet="figs" />
    }

    <ng-content select="[slot=before]" />

    @if (hasList()) {
      <section aria-labelledby="needs-you" class="space-y-3">
        @if (needsCount() > 0) {
          <header class="flex flex-wrap items-baseline gap-x-2.5 gap-y-1 px-1 pt-1">
            <h3 id="needs-you" class="text-[15px] font-semibold tracking-[-0.01em] text-fg">Needs you</h3>
            <span class="num text-[13px] text-fg-3">{{ countText() }}</span>
          </header>
        } @else if (allClear() !== null) {
          <ng-container *ngTemplateOutlet="clear" />
        }
        @if (s.has("needs")) {
          <div class="card reveal divide-y divide-line overflow-hidden [&>ul]:divide-y [&>ul]:divide-line"><ng-container *ngTemplateOutlet="needsTpl" /></div>
        }
        <ng-content select="[slot=list]" />
      </section>
    } @else if (needsCount() > 0) {
      <section aria-labelledby="needs-you" class="card reveal overflow-hidden">
        <header class="flex items-baseline gap-2 border-b border-line px-5 py-3 sm:px-6">
          <h3 id="needs-you" class="text-[14px] font-semibold text-fg">Needs you</h3>
          <span class="num text-[12.5px] text-fg-3">{{ needsCount() }}</span>
        </header>
        <div class="divide-y divide-line [&>ul]:divide-y [&>ul]:divide-line"><ng-container *ngTemplateOutlet="needsTpl" /></div>
      </section>
    } @else if (allClear() !== null) {
      <ng-container *ngTemplateOutlet="clear" />
    }

    <ng-content select="[slot=after]" />

    @if (!hasList() && s.has("figures")) {
      <ng-container *ngTemplateOutlet="figs" />
    }

    @if (s.has("details")) {
      <div id="all-details" class="scroll-mt-4 border-t border-line pt-1">
        <section uiDisclosure plain title="All details" [summary]="detailsSummary()" [open]="detailsOpen()" (openChange)="detailsOpen.set($event)">
          <div class="space-y-4 pt-2"><ng-content select="[slot=details]" /></div>
        </section>
      </div>
    }

    <ng-content select="[slot=bar]" />

    <!-- the slots that are drawn from two places in React's tree: one <ng-content> each, placed by a template -->
    <ng-template #figs>
      <div uiFigures [cols]="figureCols()"><ng-content select="[slot=figures]" /></div>
    </ng-template>
    <ng-template #needsTpl><ng-content select="[slot=needs]" /></ng-template>
    <ng-template #clear>
      <p class="reveal flex items-center gap-2 rounded-xl bg-surface px-4 py-3 text-[13.5px] text-fg-2 shadow-[var(--shadow-card)]">
        <svg lucideCircleCheck class="size-4 shrink-0 text-ok" aria-hidden="true"></svg>
        <span class="min-w-0">{{ allClear() ?? (s.has("allClear") ? "" : "Nothing here needs you.") }}<ng-content select="[slot=allClear]" /></span>
      </p>
    </ng-template>
  `,
})
export class StageScreen {
  readonly title = input<string>();
  readonly status = input<string | null>();
  readonly lead = input<string>();
  readonly progress = input<StageProgress | null>();
  readonly needsCount = input.required<number>();
  readonly allClear = input<string | null | undefined>(undefined);
  readonly figureCols = input<3 | 4>(4);
  readonly detailsSummary = input<string>();
  readonly detailsOpen = model<boolean | undefined>(undefined);

  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly hasList = computed(() => this.s.has("list"));
  protected readonly countText = computed(() => {
    const p = this.progress();
    return p && p.total > 0 ? `${p.decided} of ${p.total} decided` : `${this.needsCount()} open`;
  });
}
