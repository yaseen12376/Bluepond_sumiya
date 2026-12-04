import { booleanAttribute, Component, computed, inject, input, output } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { LucideChevronRight } from "@lucide/angular";
import { ago, date, money, titleCase } from "../lib/format";
import type { QueueKey, WbRow } from "../lib/types/workbench";
import { Button } from "../ui/button";
import { cx, type Tone } from "../ui/cx";
import { Pill } from "../ui/pill";
import { LossType } from "./ClaimTable";

/* frontend/src/components/WorkbenchTable.tsx
 * Workbench table (PRD v2.1 §6.3): the minimal identifying strip plus what each queue adds. Below 640 px each claim is a card. */

const DISP_TONE: Record<string, Tone> = {
  eligible: "green",
  needs_review: "amber",
  ineligible_candidate: "red",
  ineligible_confirmed: "red",
  on_hold: "slate",
  processing_failed: "red",
};

/** Open flags and AI items to review as two small chips (React <Counts>). */
@Component({
  selector: "ui-wb-counts",
  host: { class: "contents" },
  template: `
    @if (!r().flags && !r().reviews) {
      <span class="text-[12px] text-fg-3">None open</span>
    } @else {
      <span class="inline-flex flex-wrap gap-1">
        @if (r().flags > 0) {
          <span class="rounded-md bg-danger-soft px-1.5 py-0.5 text-xs font-medium text-danger">{{ r().flags }} flag{{ r().flags === 1 ? "" : "s" }}</span>
        }
        @if (r().reviews > 0) {
          <span class="rounded-md bg-warn-soft px-1.5 py-0.5 text-xs font-medium text-warn">{{ r().reviews }} to review</span>
        }
      </span>
    }
  `,
})
export class WbCounts {
  readonly r = input.required<WbRow>();
}

/** The review due date, in red once overdue (React <Due>). */
@Component({
  selector: "ui-wb-due",
  host: { class: "contents" },
  template: `
    @if (!r().due) {
      <span class="text-fg-3">—</span>
    } @else {
      <span [class]="cls()" [attr.title]="r().overdue ? 'Past the review turnaround' : null"
        >{{ date(r().due) }}@if (r().overdue) {<span class="ml-1 text-[11px]">overdue</span>}</span
      >
    }
  `,
})
export class WbDue {
  readonly r = input.required<WbRow>();
  protected readonly date = date;
  protected readonly cls = computed(() => cx("whitespace-nowrap", this.r().overdue ? "font-medium text-danger" : "text-fg-2"));
}

/** Retry (a failed document) or the claim's next action as a link (React <ActionLink>). `canRetry` is React's `onRetry`
 * being passed; `retry` carries the retry URL. */
@Component({
  selector: "ui-wb-action-link",
  imports: [Button, RouterLink, LucideChevronRight],
  host: { class: "contents" },
  template: `
    @if (r().issue?.retry && canRetry()) {
      <button uiButton size="sm" variant="secondary" [disabled]="busy()" (click)="retry.emit(r().issue!.retry!.url)">Retry</button>
    } @else if (r().next_action; as na) {
      <a [routerLink]="to()" class="inline-flex items-center gap-1 text-[12.5px] font-medium whitespace-nowrap text-accent hover:underline"
        >{{ na.label }}<svg lucideChevronRight class="size-3.5" aria-hidden="true"></svg
      ></a>
    }
  `,
})
export class WbActionLink {
  readonly r = input.required<WbRow>();
  readonly canRetry = input(true, { transform: booleanAttribute });
  readonly busy = input(false, { transform: booleanAttribute });
  readonly retry = output<string>();
  private readonly router = inject(Router);
  /** `/claims/<id>[/<route>]`, parsed so a route with a query string stays a query string. */
  protected readonly to = computed(() => {
    const r = this.r();
    return this.router.parseUrl(`/claims/${r.claim_id}${r.next_action?.route ? `/${r.next_action.route}` : ""}`);
  });
}

/** The claim number (a link), a dot for high priority, and a Reopened tag (React <WbClaim>). */
@Component({
  selector: "span[uiWbClaim]",
  imports: [RouterLink],
  host: { class: "inline-flex items-center gap-1.5 whitespace-nowrap" },
  template: `
    <a [routerLink]="['/claims', r().claim_id]" class="mono-id font-medium text-accent hover:underline">{{ r().claim_id }}</a>
    @if (r().priority === "high") {<span title="High priority" class="inline-block size-1.5 rounded-full bg-danger"></span>}
    @if (r().reopened) {<span class="rounded bg-surface-3 px-1 text-[10.5px] font-medium text-fg-3">Reopened</span>}
  `,
})
export class WbClaim {
  readonly r = input.required<WbRow>();
}

const REASON_COL: Partial<Record<QueueKey, string>> = {
  needs_review: "Reason",
  processing_issues: "Issue",
  ineligible_hold: "Reason",
  my_queue: "Action required",
};

/** <ui-workbench-table [rows]="rows" [queue]="queue" (retry)="doRetry($event)" [retrying]="busy" /> */
@Component({
  selector: "ui-workbench-table",
  imports: [Pill, LossType, WbCounts, WbDue, WbActionLink, WbClaim],
  host: { class: "contents" },
  template: `
    <ul class="divide-y divide-line sm:hidden">
      @for (r of rows(); track r.claim_id + "-" + $index; let i = $index) {
        <li class="reveal px-4 py-3" [style.--i]="i < 8 ? i : 8">
          <div class="flex items-baseline justify-between gap-3">
            <span uiWbClaim [r]="r"></span>
            <span class="num text-[13.5px] font-semibold text-fg">{{ money(r.amount) }}</span>
          </div>
          <div class="mt-0.5 truncate text-[13px] font-medium text-fg">{{ r.insured_name ?? "Insured not recorded" }}</div>
          <div class="mt-0.5 truncate text-[12px] text-fg-3">{{ titleCase(r.loss_type) || "Loss" }} · {{ date(r.loss_date) }} · {{ r.stage_label }}</div>
          @if (r.reason) {
            <div class="mt-1.5 text-[12.5px] text-fg-2">{{ r.reason }}{{ r.more ? " (+" + r.more + " more)" : "" }}</div>
          }
          <div class="mt-2 flex items-center justify-between gap-3">
            <ui-wb-counts [r]="r" />
            <ui-wb-action-link [r]="r" [canRetry]="canRetry()" [busy]="retrying()" (retry)="retry.emit($event)" />
          </div>
        </li>
      }
    </ul>
    <div class="hidden overflow-x-auto sm:block">
      <table class="tbl tbl-hover">
        <thead>
          <tr>
            <th>Claim</th>
            <th>Insured</th>
            <th>{{ reasonCol() ?? "Stage" }}</th>
            @if (queue() === "needs_review") {
              <th>Field</th>
              <th>Owner</th>
              <th>Due</th>
            }
            @if (queue() === "ineligible_hold") {<th>Disposition</th>}
            @if (queue() === "processing_issues") {<th>When</th>}
            @if (open()) {<th>Open items</th>}
            @if (queue() === "proceeding") {<th>Owner</th>}
            <th class="text-right">Amount</th>
            <th class="text-right">{{ queue() === "processing_issues" ? "Retry" : "Next action" }}</th>
          </tr>
        </thead>
        <tbody>
          @for (r of rows(); track r.claim_id + "-" + $index; let i = $index) {
            <tr class="cursor-pointer" (click)="go($event, r.claim_id)">
              <td class="align-middle"><span uiWbClaim [r]="r"></span></td>
              <td class="align-middle">
                <div class="flex max-w-[16rem] items-center gap-2.5">
                  <ui-loss-type [value]="r.loss_type" compact />
                  <div class="min-w-0">
                    <div class="truncate font-medium text-fg">{{ r.insured_name ?? "—" }}</div>
                    <div class="truncate text-[12px] text-fg-3">{{ titleCase(r.loss_type) || "Loss" }} · {{ date(r.loss_date) }}</div>
                  </div>
                </div>
              </td>
              <td class="align-middle">
                @if (reasonCol()) {
                  <div class="max-w-[22rem] min-w-[10rem]">
                    <div class="text-[13px] text-fg">{{ r.reason }}</div>
                    @if (r.more) {<div class="text-[11.5px] text-fg-3">+{{ r.more }} more open</div>}
                    @if (r.issue?.filename) {<div class="truncate text-[11.5px] text-fg-3">{{ r.issue?.filename }}</div>}
                  </div>
                } @else {
                  <div class="min-w-[120px]">
                    <div class="truncate text-[12.5px] text-fg-2">{{ r.stage_label }}</div>
                    @if (r.disposition) {
                      <span uiPill [tone]="DISP_TONE[r.disposition] ?? 'slate'" class="mt-1">{{ r.disposition_label }}</span>
                    }
                  </div>
                }
              </td>
              @if (queue() === "needs_review") {
                <td class="align-middle text-[12.5px] text-fg-2">{{ r.field }}</td>
                <td class="align-middle text-[12.5px] text-fg-2">{{ r.review_owner ?? "Unassigned" }}</td>
                <td class="align-middle text-[12.5px]"><ui-wb-due [r]="r" /></td>
              }
              @if (queue() === "ineligible_hold") {
                <td class="align-middle">
                  <span uiPill [tone]="DISP_TONE[r.disposition ?? 'on_hold'] ?? 'slate'">{{ r.disposition_label ?? "On Hold" }}</span>
                  @if (r.hold_until) {<div class="mt-1 text-[11.5px] text-fg-3">Review by {{ date(r.hold_until) }}</div>}
                </td>
              }
              @if (queue() === "processing_issues") {
                <td class="align-middle text-[12px] whitespace-nowrap text-fg-3">{{ ago(r.issue?.at ?? r.updated_at) }}</td>
              }
              @if (open()) {
                <td class="align-middle"><ui-wb-counts [r]="r" /></td>
              }
              @if (queue() === "proceeding") {<td class="align-middle text-[12.5px] text-fg-2">{{ r.owner ?? "Unassigned" }}</td>}
              <td class="text-right align-middle font-medium whitespace-nowrap text-fg tabular">{{ money(r.amount) }}</td>
              <td class="text-right align-middle">
                <ui-wb-action-link [r]="r" [canRetry]="canRetry()" [busy]="retrying()" (retry)="retry.emit($event)" />
              </td>
            </tr>
          }
        </tbody>
      </table>
    </div>
  `,
})
export class WorkbenchTable {
  readonly rows = input.required<WbRow[]>();
  readonly queue = input.required<QueueKey>();
  /** React's `onRetry` being passed: without it a failed document shows its next action instead of Retry. */
  readonly canRetry = input(true, { transform: booleanAttribute });
  readonly retrying = input(false, { transform: booleanAttribute });
  /** React's `onRetry(url)`. */
  readonly retry = output<string>();
  private readonly router = inject(Router);
  protected readonly DISP_TONE = DISP_TONE;
  protected readonly money = money;
  protected readonly date = date;
  protected readonly ago = ago;
  protected readonly titleCase = titleCase;
  protected readonly reasonCol = computed(() => REASON_COL[this.queue()]);
  protected readonly open = computed(() => this.queue() === "proceeding" || this.queue() === "my_queue" || this.queue() === "all");

  protected go(e: MouseEvent, id: string) {
    if ((e.target as HTMLElement).closest("a,button,input")) return;
    void this.router.navigateByUrl(`/claims/${id}`);
  }
}
