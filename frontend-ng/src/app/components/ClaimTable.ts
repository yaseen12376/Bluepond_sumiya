import { booleanAttribute, Component, computed, inject, input } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import {
  LucideBug,
  LucideChevronRight,
  LucideCloudHail,
  LucideCloudLightning,
  LucideDroplets,
  LucideDynamicIcon,
  LucideFlame,
  LucideHammer,
  LucideHouse,
  LucideInbox,
  LucideKeyRound,
  LucideSnowflake,
  LucideWind,
  type LucideIconInput,
} from "@lucide/angular";
import { ago, date, money, titleCase } from "../lib/format";
import { normStage, STAGE_ORDER, stageLabel } from "../lib/stages";
import type { ClaimCard } from "../lib/types";
import { cx } from "../ui/cx";
import { Empty } from "../ui/states";
import { Slot } from "../ui/slot";
import { Tooltip } from "../ui/tooltip";

/* frontend/src/components/ClaimTable.tsx */

const LOSS_ICONS: [RegExp, LucideIconInput, string][] = [
  [/water|flood|pipe|plumb/i, LucideDroplets, "text-sky-600 bg-sky-50"],
  [/fire|smoke/i, LucideFlame, "text-orange-600 bg-orange-50"],
  [/hail/i, LucideCloudHail, "text-indigo-600 bg-indigo-50"],
  [/wind|storm|hurricane|tornado/i, LucideWind, "text-teal-600 bg-teal-50"],
  [/lightning/i, LucideCloudLightning, "text-violet-600 bg-violet-50"],
  [/theft|burglar/i, LucideKeyRound, "text-slate-700 bg-slate-100"],
  [/vandal/i, LucideHammer, "text-rose-600 bg-rose-50"],
  [/freez|ice/i, LucideSnowflake, "text-cyan-600 bg-cyan-50"],
  [/mold|mould/i, LucideBug, "text-lime-700 bg-lime-50"],
];

/** The loss type's icon tile and name (React <LossType>); `compact` keeps the name for screen readers and the hover. */
@Component({
  selector: "ui-loss-type",
  imports: [LucideDynamicIcon],
  host: { class: "contents" },
  template: `
    @if (!value()) {
      <span class="text-fg-3">—</span>
    } @else {
      <span class="inline-flex items-center gap-2" [attr.title]="compact() ? label() : null">
        <span [class]="tile()"><svg [lucideIcon]="icon()" class="size-3.5" aria-hidden="true"></svg></span>
        @if (compact()) {
          <span class="sr-only">{{ label() }}</span>
        } @else {
          <span class="text-fg-2">{{ label() }}</span>
        }
      </span>
    }
  `,
})
export class LossType {
  readonly value = input<string | null>(null);
  readonly compact = input(false, { transform: booleanAttribute });
  private readonly hit = computed(() => {
    const v = this.value();
    return v ? LOSS_ICONS.find(([re]) => re.test(v)) : undefined;
  });
  protected readonly icon = computed<LucideIconInput>(() => this.hit()?.[1] ?? LucideHouse);
  protected readonly label = computed(() => titleCase(this.value() ?? ""));
  protected readonly tile = computed(() => cx("grid size-6 shrink-0 place-items-center rounded-md", this.hit()?.[2] ?? "bg-surface-3 text-fg-3"));
}

const DONE = new Set(["settled", "closed"]);
/** Statuses that say more than the stage name does (shown in its place, in amber). */
const SPECIAL = new Set(["pending_information", "on_hold", "pending_approval"]);
export const isOpenClaim = (c: Pick<ClaimCard, "status">) => !DONE.has(c.status);

/** Where the claim is, in words: the stage, or a status that says more (Pending information, On hold, Settled). */
export function stageText(c: Pick<ClaimCard, "status" | "status_label" | "current_stage">): { text: string; special: boolean } {
  if (DONE.has(c.status) || SPECIAL.has(c.status)) return { text: c.status_label, special: SPECIAL.has(c.status) };
  return { text: stageLabel(c.current_stage ?? "intake") ?? "Intake", special: false };
}

/** Segmented progress through the claim stages, with where the claim is in words (React <StageMini>). */
@Component({
  selector: "ui-stage-mini",
  host: { class: "block min-w-[128px]", "[attr.title]": "title()" },
  template: `
    <div class="flex gap-0.5" aria-hidden="true">
      @for (s of stages; track s; let i = $index) {
        <span [class]="seg(i)"></span>
      }
    </div>
    <div [class]="t().special ? 'mt-1.5 truncate text-[12px] font-medium text-warn' : 'mt-1.5 truncate text-[12px] text-fg-2'">{{ t().text }}</div>
  `,
})
export class StageMini {
  readonly c = input.required<Pick<ClaimCard, "status" | "status_label" | "current_stage">>();
  protected readonly stages = STAGE_ORDER;
  private readonly done = computed(() => DONE.has(this.c().status));
  private readonly at = computed(() =>
    this.done() ? STAGE_ORDER.length : Math.max(0, STAGE_ORDER.indexOf(normStage(this.c().current_stage ?? "intake"))),
  );
  protected readonly t = computed(() => stageText(this.c()));
  protected readonly title = computed(() =>
    this.done() ? "All stages complete" : `Stage ${this.at() + 1} of ${STAGE_ORDER.length}: ${stageLabel(this.c().current_stage ?? "intake")}`,
  );
  protected seg(i: number) {
    const at = this.at();
    return cx("h-1 flex-1 rounded-full", i < at ? "bg-ok/60" : i === at ? "bg-accent" : "bg-line-2");
  }
}

/** What an open claim waits on: open exceptions first, then AI items for a person to check. */
export function needsOf(c: ClaimCard): { tone: "danger" | "warn"; short: string; long: string } | null {
  if (!isOpenClaim(c) || (!c.open_exceptions && !c.items_to_review)) return null;
  const e = c.open_exceptions;
  const r = c.items_to_review;
  const parts = [e ? `${e} open exception${e === 1 ? "" : "s"}` : "", r ? `${r} AI item${r === 1 ? "" : "s"} to check` : ""].filter(Boolean);
  return {
    tone: e ? "danger" : "warn",
    short: e ? `${e} exception${e === 1 ? "" : "s"}` : `${r} to check`,
    long: parts.join(" and "),
  };
}

/** A dot and a few words; the full count on hover. Nothing for a claim that needs no one (React <NeedsYou>). */
@Component({
  selector: "ui-needs-you",
  imports: [Tooltip],
  host: { class: "contents" },
  template: `
    @if (n(); as n) {
      <span uiTooltip [tip]="n.long">
        <span
          tabindex="0"
          class="inline-flex items-center gap-1.5 rounded text-[12.5px] font-medium whitespace-nowrap text-fg focus-visible:outline-2 focus-visible:outline-accent"
        >
          <span aria-hidden="true" [class]="n.tone === 'danger' ? 'size-2 rounded-full bg-danger' : 'size-2 rounded-full bg-warn'"></span>
          {{ n.short }}
          <span class="sr-only">: {{ n.long }}</span>
        </span>
      </span>
    } @else {
      <span class="text-[12px] text-fg-3">—</span>
    }
  `,
})
export class NeedsYou {
  readonly c = input.required<ClaimCard>();
  protected readonly n = computed(() => needsOf(this.c()));
}

/** Kept for older screens: the open exceptions and AI items as two small chips (React <AttentionChips>). */
@Component({
  selector: "ui-attention-chips",
  host: { class: "contents" },
  template: `
    @if (!c().open_exceptions && !c().items_to_review) {
      <span class="text-xs text-fg-3">Clear</span>
    } @else {
      <span class="inline-flex flex-wrap gap-1">
        @if (c().open_exceptions > 0) {
          <span class="rounded-md bg-danger-soft px-1.5 py-0.5 text-xs font-medium text-danger" title="Open exceptions"
            >{{ c().open_exceptions }} exception{{ c().open_exceptions === 1 ? "" : "s" }}</span
          >
        }
        @if (c().items_to_review > 0) {
          <span class="rounded-md bg-warn-soft px-1.5 py-0.5 text-xs font-medium text-warn" title="AI items awaiting review"
            >{{ c().items_to_review }} to review</span
          >
        }
      </span>
    }
  `,
})
export class AttentionChips {
  readonly c = input.required<ClaimCard>();
}

/** The claims list: claim, insured, stage, needs you, amount, updated (compact: claim, insured, stage, amount).
 * Below 640 px each claim is a card instead of a row (React <ClaimTable>). */
@Component({
  selector: "ui-claim-table",
  imports: [RouterLink, Empty, Slot, LossType, StageMini, NeedsYou, LucideInbox, LucideChevronRight],
  host: { class: "contents" },
  template: `
    @if (!claims().length) {
      <ui-empty [title]="emptyText() ?? 'No claims match'">
        <svg slot="icon" lucideInbox></svg>
        Try a different search or clear the filters.
      </ui-empty>
    } @else {
      <ul class="divide-y divide-line sm:hidden">
        @for (c of claims(); track c.id; let i = $index) {
          <li class="reveal" [style.--i]="i < 8 ? i : 8">
            <a [routerLink]="['/claims', c.id]" class="flex items-center gap-3 px-4 py-3 active:bg-surface-2">
              <div class="min-w-0 flex-1">
                <div class="flex items-baseline justify-between gap-3">
                  <span class="mono-id font-medium text-accent">{{ c.id }}</span>
                  <span class="num text-[13.5px] font-semibold text-fg">{{ money(c.reported_amount) }}</span>
                </div>
                <div class="mt-0.5 truncate text-[13px] font-medium text-fg">{{ c.insured_name ?? "Insured not recorded" }}</div>
                <div class="mt-1 flex items-center justify-between gap-3 text-[12px]">
                  <span [class]="stageText(c).special ? 'truncate font-medium text-warn' : 'truncate text-fg-3'">{{ stageText(c).text }}</span>
                  @if (!compact() && needsOf(c)) {<ui-needs-you [c]="c" />}
                </div>
              </div>
              <svg lucideChevronRight class="size-4 shrink-0 text-fg-3" aria-hidden="true"></svg>
            </a>
          </li>
        }
      </ul>
      <div class="hidden overflow-x-auto sm:block">
        <table class="tbl tbl-hover">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Insured</th>
              <th>Stage</th>
              @if (!compact()) {<th>Needs you</th>}
              <th class="text-right">Amount</th>
              @if (!compact()) {<th class="text-right">Updated</th>}
            </tr>
          </thead>
          <tbody>
            @for (c of claims(); track c.id) {
              <tr class="cursor-pointer" (click)="open($event, c.id)">
                <td class="align-middle">
                  <span class="inline-flex items-center gap-1.5 whitespace-nowrap">
                    <a [routerLink]="['/claims', c.id]" class="mono-id font-medium text-accent hover:underline">{{ c.id }}</a>
                    @if (c.priority === "high") {
                      <span title="High priority" class="inline-block size-1.5 rounded-full bg-danger"><span class="sr-only">High priority</span></span>
                    }
                  </span>
                </td>
                <!-- max-width sits on the inner div: table cells ignore it, so truncation would never kick in -->
                <td class="align-middle">
                  <div [class]="compact() ? 'flex max-w-[13rem] items-center gap-2.5' : 'flex max-w-[18rem] items-center gap-2.5'">
                    <ui-loss-type [value]="c.loss_type" compact />
                    <div class="min-w-0">
                      <div class="truncate font-medium text-fg">{{ c.insured_name ?? "—" }}</div>
                      @if (!compact()) {
                        <div class="truncate text-[12px] text-fg-3">{{ titleCase(c.loss_type) || "Loss" }} · {{ date(c.loss_date) }}</div>
                      }
                    </div>
                  </div>
                </td>
                <td class="align-middle"><ui-stage-mini [c]="c" /></td>
                @if (!compact()) {
                  <td class="align-middle"><ui-needs-you [c]="c" /></td>
                }
                <td class="text-right align-middle font-medium whitespace-nowrap text-fg tabular">{{ money(c.reported_amount) }}</td>
                @if (!compact()) {
                  <td class="text-right align-middle text-[12px] whitespace-nowrap text-fg-3">{{ ago(c.updated_at) }}</td>
                }
              </tr>
            }
          </tbody>
        </table>
      </div>
    }
  `,
})
export class ClaimTable {
  readonly claims = input.required<ClaimCard[]>();
  readonly compact = input(false, { transform: booleanAttribute });
  readonly emptyText = input<string>();
  private readonly router = inject(Router);
  protected readonly money = money;
  protected readonly date = date;
  protected readonly ago = ago;
  protected readonly titleCase = titleCase;
  protected readonly stageText = stageText;
  protected readonly needsOf = needsOf;

  protected open(e: MouseEvent, id: string) {
    if ((e.target as HTMLElement).closest("a,button,input")) return;
    void this.router.navigateByUrl(`/claims/${id}`);
  }
}
