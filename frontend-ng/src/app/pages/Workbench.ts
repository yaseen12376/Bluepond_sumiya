import { Component, computed, effect, inject, signal, untracked } from "@angular/core";
import { Router } from "@angular/router";
import { LucideFilePlus, LucideInbox, LucideList, LucideSearch, LucideX } from "@lucide/angular";
import { Auth } from "../core/auth";
import { setListHref, setWorkList } from "../core/navstate";
import { injectSearch } from "../core/router";
import { errText, toast } from "../core/toast";
import { titleCase } from "../lib/format";
import { stageLabel } from "../lib/stages";
import { FILTER_KEYS, type QueueKey } from "../lib/types/workbench";
import { WorkbenchTable } from "../components/WorkbenchTable";
import { injectRetry, injectWorkbench } from "../queries/workbench";
import { Button } from "../ui/button";
import { Skeleton } from "../ui/motion";
import { Slot } from "../ui/slot";
import { Empty, ErrorBox } from "../ui/states";
import { Card, PageHeader } from "../ui/surfaces";
import { Tabs, type TabDef } from "../ui/tabs";
import { ClaimsList } from "./ClaimsList";

/* frontend/src/pages/Workbench.tsx
 * Workbench (PRD v2.1 §6): Proceeding, Needs Review, Ineligible / Hold, Processing Issues and My Queue. Filters are URL
 * params, so a Leadership metric drills through to exactly the claims behind it. `?view=all` is the full claims list
 * (search, removed claims, restore). */

const QUEUES: QueueKey[] = ["needs_review", "proceeding", "ineligible_hold", "processing_issues", "my_queue", "all"];
const LABEL: Record<QueueKey, string> = {
  needs_review: "Needs Review",
  proceeding: "Proceeding",
  ineligible_hold: "Ineligible / Hold",
  processing_issues: "Processing Issues",
  my_queue: "My Queue",
  all: "All open",
};
const LEAD: Record<QueueKey, string> = {
  needs_review: "Claims where a reviewer decision, missing document or low-confidence read is holding things up.",
  proceeding: "Eligible claims with nothing open. They can move on to Adjuster Findings.",
  ineligible_hold: "A rule candidate for ineligibility or an authorised hold. Nothing is final until a person confirms it.",
  processing_issues: "A document or step failed technically. This is not a coverage decision: retry it or open the claim.",
  my_queue: "Claims assigned to you.",
  all: "Every claim that is not settled or closed.",
};

function chipText(k: string, v: string): string {
  if (k === "category") return `Category: ${titleCase(v)}`;
  if (k === "adjuster") return `Adjuster: ${v === "unassigned" ? "Unassigned" : titleCase(v)}`;
  if (k === "month") return `Received ${v}`;
  if (k === "stage") return `Stage: ${stageLabel(v)}`;
  if (k === "loss_type") return `Loss: ${titleCase(v)}`;
  if (k === "reopened") return "Reopened";
  return `"${v}"`;
}

const SKELETONS = Array.from({ length: 5 }, (_, i) => i);

/** The queues view (React <Queues>). */
@Component({
  selector: "app-workbench-queues",
  imports: [
    PageHeader,
    Slot,
    Button,
    Tabs,
    Card,
    Empty,
    ErrorBox,
    Skeleton,
    WorkbenchTable,
    LucideFilePlus,
    LucideInbox,
    LucideList,
    LucideSearch,
    LucideX,
  ],
  host: { class: "block space-y-4" },
  template: `
    <ui-page-header title="Workbench" [sub]="LEAD[queue()]">
      <button slot="actions" uiButton variant="secondary" (click)="go('/workbench?view=all')"><svg lucideList class="size-4"></svg> All claims</button>
      @if (auth.can("claim.create")) {
        <button slot="actions" uiButton (click)="go('/intake')"><svg lucideFilePlus class="size-4"></svg> New claim</button>
      }
    </ui-page-header>
    <div uiTabs [tabs]="tabs()" [value]="queue()" (valueChange)="set({ queue: $event })" variant="underline"></div>
    <div class="flex flex-wrap items-center gap-2">
      <label class="relative min-w-[200px] flex-1 sm:max-w-xs">
        <span class="sr-only">Search the queue</span>
        <svg lucideSearch class="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-fg-3" aria-hidden="true"></svg>
        <input
          [value]="text()"
          (input)="text.set($any($event.target).value)"
          placeholder="Claim, insured, policy"
          class="h-9 w-full rounded-lg bg-surface pr-3 pl-8 text-sm shadow-[var(--shadow-btn2)] outline-none focus-visible:outline-2 focus-visible:outline-accent"
        />
      </label>
      @for (c of chips(); track c[0]) {
        <button
          type="button"
          (click)="removeChip(c[0])"
          title="Remove this filter"
          class="press inline-flex h-8 items-center gap-1.5 rounded-full bg-accent-soft pr-2 pl-3 text-[12.5px] font-medium text-accent"
        >
          {{ chipText(c[0], c[1]) }}
          <svg lucideX class="size-3.5" aria-hidden="true"></svg>
        </button>
      }
      @if (chips().length > 1) {
        <button type="button" class="link text-[12px]" (click)="clearFilters()">Clear filters</button>
      }
    </div>
    <section uiCard flush>
      @let d = q.data();
      @if (q.isPending()) {
        <div class="space-y-2 p-4">
          @for (i of skeletons; track i) {
            <div uiSkeleton class="h-11"></div>
          }
        </div>
      } @else if (!d) {
        <ui-error-box [error]="q.error()" />
      } @else if (d.rows.length) {
        @for (k of [queue() + qs()]; track k) {
          <div class="page-enter">
            <ui-workbench-table [rows]="d.rows" [queue]="queue()" (retry)="doRetry($event)" [retrying]="retry.isPending()" />
            @if (d.total > d.rows.length) {
              <div class="border-t border-line px-4 py-2.5 text-[12px] text-fg-3">Showing {{ d.rows.length }} of {{ d.total }}. Narrow it with a filter.</div>
            }
          </div>
        }
      } @else {
        <ui-empty [title]="chips().length || filters().q ? 'No claims match these filters' : 'Nothing in this queue'">
          <svg slot="icon" lucideInbox></svg>
          {{ chips().length || filters().q ? "Remove a filter to see more." : "New items appear here as claims are processed." }}
        </ui-empty>
      }
    </section>
  `,
})
export class WorkbenchQueues {
  protected readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly search = injectSearch();
  private readonly params = computed(() => new URLSearchParams(this.search()));
  protected readonly queue = computed<QueueKey>(() => {
    const raw = this.params().get("queue") as QueueKey | null;
    return raw && QUEUES.includes(raw) ? raw : "needs_review";
  });
  protected readonly filters = computed(() => {
    const o: Record<string, string> = {};
    FILTER_KEYS.forEach((k) => {
      const v = this.params().get(k);
      if (v) o[k] = v;
    });
    return o;
  });
  protected readonly qs = computed(() => this.params().toString());
  protected readonly q = injectWorkbench(
    () => this.queue(),
    () => this.filters(),
  );
  protected readonly retry = injectRetry();
  protected readonly text = signal(this.filters()["q"] ?? "");

  protected readonly tabs = computed<TabDef<QueueKey>[]>(() => {
    const d = this.q.data();
    return QUEUES.map((k) => ({
      key: k,
      label: LABEL[k],
      count: d?.counts[k],
      tone: k === "processing_issues" && d?.counts[k] ? "red" : k === "needs_review" && d?.counts[k] ? "amber" : undefined,
    }));
  });
  protected readonly chips = computed(() => Object.entries(this.filters()).filter(([k]) => k !== "q"));

  protected readonly LEAD = LEAD;
  protected readonly skeletons = SKELETONS;
  protected readonly chipText = chipText;

  constructor() {
    effect(() => {
      const q = this.filters()["q"] ?? "";
      untracked(() => this.text.set(q));
    });
    effect((onCleanup) => {
      const text = this.text();
      if (text === (untracked(this.filters)["q"] ?? "")) return;
      const t = window.setTimeout(() => this.set({ q: text.trim() || null }), 250);
      onCleanup(() => window.clearTimeout(t));
    });
    effect(() => {
      const qs = this.qs();
      setListHref(qs ? `/workbench?${qs}` : "/workbench");
    });
    effect(() => {
      const d = this.q.data();
      const queue = this.queue();
      if (d) untracked(() => setWorkList([...new Set(d.rows.map((r) => r.claim_id))], LABEL[queue]));
    });
  }

  protected set(patch: Record<string, string | null>) {
    const n = new URLSearchParams(this.params());
    Object.entries(patch).forEach(([k, v]) => (v ? n.set(k, v) : n.delete(k)));
    void this.router.navigate([], { queryParams: Object.fromEntries(n.entries()), replaceUrl: true });
  }

  protected removeChip(k: string) {
    this.set({ [k]: null });
  }

  protected clearFilters() {
    void this.router.navigate([], { queryParams: { queue: this.queue() }, replaceUrl: true });
  }

  protected go(url: string) {
    void this.router.navigateByUrl(url);
  }

  protected doRetry(url: string) {
    this.retry.mutate(url, {
      onSuccess: () => toast("Queued again. It will be picked up shortly"),
      onError: (e) => toast(errText(e), "error"),
    });
  }
}

@Component({
  selector: "app-workbench",
  imports: [ClaimsList, WorkbenchQueues],
  host: { class: "contents" },
  template: `
    @if (allView()) {
      <app-claims-list />
    } @else {
      <app-workbench-queues />
    }
  `,
})
export class Workbench {
  private readonly search = injectSearch();
  protected readonly allView = computed(() => {
    const p = new URLSearchParams(this.search());
    return p.get("view") === "all" || p.get("removed") === "1";
  });
}
