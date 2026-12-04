import { Component, computed, effect, inject, input, signal, untracked } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { injectQuery, QueryClient } from "@tanstack/angular-query";
import { LucideArchive, LucideArrowDownUp, LucideFilePlus, LucideRotateCcw, LucideSearch, LucideTrash, LucideX } from "@lucide/angular";
import { Auth } from "../core/auth";
import { setListHref, setWorkList } from "../core/navstate";
import { injectSearch } from "../core/router";
import { errText, toast } from "../core/toast";
import { api } from "../lib/api";
import { dateTime, titleCase } from "../lib/format";
import { stageLabel } from "../lib/stages";
import type { ClaimCard, RemovedClaimT } from "../lib/types";
import { ClaimTable, isOpenClaim, needsOf } from "../components/ClaimTable";
import { DeleteClaimModal } from "../components/DeleteClaim";
import { Button } from "../ui/button";
import { cx } from "../ui/cx";
import { Skeleton } from "../ui/motion";
import { Pill } from "../ui/pill";
import { Slot } from "../ui/slot";
import { Empty, ErrorBox } from "../ui/states";
import { Card, PageHeader } from "../ui/surfaces";

/* frontend/src/pages/ClaimsList.tsx */

const STATUS_ORDER = [
  "new",
  "intake_processing",
  "in_review",
  "pending_information",
  "pending_approval",
  "approved",
  "payment_processing",
  "settled",
  "closed",
  "on_hold",
];
const PRIORITY: Record<string, number> = { high: 0, normal: 1, low: 2 };
/** The sort as the claim pager names the list ("Needs you · by amount"). */
const SORT_SHORT: Record<string, string> = { attention: "attention", loss: "loss date", amount: "amount", priority: "priority" };
const SORTS: Record<string, { label: string; fn: (a: ClaimCard, b: ClaimCard) => number }> = {
  updated: { label: "Recently updated", fn: (a, b) => b.updated_at.localeCompare(a.updated_at) },
  attention: {
    label: "Most attention",
    fn: (a, b) => b.open_exceptions * 10 + b.items_to_review - (a.open_exceptions * 10 + a.items_to_review),
  },
  loss: { label: "Loss date (newest)", fn: (a, b) => (b.loss_date ?? "").localeCompare(a.loss_date ?? "") },
  amount: { label: "Claim amount (highest)", fn: (a, b) => Number(b.reported_amount ?? 0) - Number(a.reported_amount ?? 0) },
  priority: { label: "Priority", fn: (a, b) => (PRIORITY[a.priority] ?? 1) - (PRIORITY[b.priority] ?? 1) },
};
const SORT_ENTRIES = Object.entries(SORTS);

const SKELETONS_6 = Array.from({ length: 6 }, (_, i) => i);
const SKELETONS_3 = Array.from({ length: 3 }, (_, i) => i);

/** The Removed list: claims taken off the workbench, kept with all their data, each with Restore (React <RemovedTable>). */
@Component({
  selector: "ui-removed-table",
  imports: [RouterLink, Button, Empty, Pill, Skeleton, Slot, DeleteClaimModal, LucideArchive, LucideRotateCcw, LucideTrash],
  host: { class: "contents" },
  template: `
    @if (loading()) {
      <div class="space-y-2 p-4">
        @for (i of skeletons; track i) {
          <div uiSkeleton class="h-10"></div>
        }
      </div>
    } @else if (!claims().length) {
      <ui-empty title="No removed claims">
        <svg slot="icon" lucideArchive class="size-6"></svg>
        A claim you remove is kept here with its documents and audit trail, and can be restored.
      </ui-empty>
    } @else {
      <div class="page-enter overflow-x-auto">
        <table class="tbl">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Status</th>
              <th class="text-right">Documents</th>
              <th>Removed</th>
              <th>Reason</th>
              <th class="w-0"></th>
            </tr>
          </thead>
          <tbody>
            @for (c of claims(); track c.id) {
              <tr>
                <td class="whitespace-nowrap">
                  <a [routerLink]="['/claims', c.id]" class="mono-id font-medium text-fg hover:text-accent hover:underline">{{ c.id }}</a>
                  <div class="max-w-[260px] truncate text-xs text-fg-3">{{ c.insured_name ?? "Insured not recorded" }}</div>
                </td>
                <td><span uiPill [status]="c.status">{{ c.status_label }}</span></td>
                <td class="text-right text-fg-2 tabular">{{ c.documents }}</td>
                <td class="whitespace-nowrap">
                  <div class="text-sm text-fg-2 tabular">{{ dateTime(c.removed_at) }}</div>
                  <div class="text-xs text-fg-3">{{ c.removed_by ?? "Unknown" }}</div>
                </td>
                <td class="max-w-[320px] min-w-[160px]">
                  @if (c.removed_reason) {
                    <span class="line-clamp-2 text-sm text-fg-2">{{ c.removed_reason }}</span>
                  } @else {
                    <span class="text-sm text-fg-3">No reason given</span>
                  }
                </td>
                <td class="text-right whitespace-nowrap">
                  <div class="inline-flex items-center gap-1.5">
                    @if (canRestore()) {
                      <button uiButton size="sm" variant="secondary" [loading]="busy() === c.id" [disabled]="!!busy() && busy() !== c.id" (click)="restore(c.id)">
                        @if (busy() !== c.id) {<svg lucideRotateCcw class="size-3.5"></svg>} Restore
                      </button>
                    }
                    @if (canDelete()) {
                      <button
                        uiButton
                        size="sm"
                        variant="ghost"
                        class="text-danger hover:bg-danger-soft hover:text-danger"
                        [disabled]="!!busy()"
                        (click)="deleting.set(c.id)"
                      >
                        <svg lucideTrash class="size-3.5"></svg> Delete
                      </button>
                    }
                  </div>
                </td>
              </tr>
            }
          </tbody>
        </table>
        <ui-delete-claim-modal [claimId]="deleting() ?? ''" [open]="!!deleting()" (close)="deleting.set(null)" />
      </div>
    }
  `,
})
export class RemovedTable {
  readonly claims = input.required<RemovedClaimT[]>();
  readonly loading = input(false);
  readonly canRestore = input(false);
  readonly canDelete = input(false);
  private readonly qc = inject(QueryClient);
  protected readonly busy = signal<string | null>(null);
  protected readonly deleting = signal<string | null>(null);
  protected readonly skeletons = SKELETONS_3;
  protected readonly dateTime = dateTime;

  protected async restore(id: string) {
    this.busy.set(id);
    try {
      await api.post(`/api/claims/${id}/restore`);
      toast(`${id} restored to the workbench`);
      await this.qc.invalidateQueries({ queryKey: ["claims"] });
      void this.qc.invalidateQueries({ queryKey: ["dashboard"] });
      void this.qc.invalidateQueries({ queryKey: ["claim", id] });
    } catch (e) {
      toast(errText(e), "error");
    } finally {
      this.busy.set(null);
    }
  }
}

/** The full claims list (search, status, needs-you, stage, sort, removed claims). Its filters are the address's
 * query string, written with replace, as React's setSearchParams(…, { replace: true }). */
@Component({
  selector: "app-claims-list",
  imports: [
    PageHeader,
    Slot,
    Button,
    Card,
    ClaimTable,
    ErrorBox,
    Skeleton,
    RemovedTable,
    LucideArchive,
    LucideArrowDownUp,
    LucideFilePlus,
    LucideSearch,
    LucideX,
  ],
  host: { class: "block space-y-5" },
  template: `
    <ui-page-header
      [title]="removedView() ? 'Removed claims' : 'Workbench'"
      [sub]="
        removedView()
          ? 'Taken off the list, kept with their documents and audit trail, and restorable'
          : all.data()
            ? openCount() + ' open · ' + total() + ' in all'
            : 'Loading claims…'
      "
    >
      @if (auth.can("claim.create") && !removedView()) {
        <button slot="actions" uiButton (click)="go('/intake')"><svg lucideFilePlus class="size-4"></svg> New claim</button>
      }
    </ui-page-header>
    <section uiCard flush>
      <div class="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
        <div class="relative min-w-[200px] flex-1 sm:max-w-xs">
          <svg lucideSearch class="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-3" aria-hidden="true"></svg>
          <input
            class="input !py-1.5 pr-8 pl-9"
            placeholder="Search claims"
            title="Claim number, insured, policy, address, carrier or loss type"
            [value]="text()"
            (input)="text.set($any($event.target).value)"
            aria-label="Search claims"
          />
          @if (text()) {
            <button
              type="button"
              (click)="text.set('')"
              aria-label="Clear search"
              class="absolute top-1/2 right-2 -translate-y-1/2 rounded p-0.5 text-fg-3 hover:text-fg"
            >
              <svg lucideX class="size-4"></svg>
            </button>
          }
        </div>
        @if (!removedView()) {
          <select aria-label="Filter by status" class="input !w-auto !py-1.5" (change)="set({ status: $any($event.target).value || null })">
            <option value="" [selected]="status() === ''">All claims ({{ view().allN }})</option>
            <option value="open" [selected]="status() === 'open'">Open ({{ view().openN }})</option>
            @for (s of statuses(); track s) {
              <option [value]="s" [selected]="status() === s">{{ titleCase(s) }} ({{ view().counts[s] ?? 0 }})</option>
            }
          </select>
          <button
            type="button"
            [attr.aria-pressed]="attention()"
            (click)="set({ attention: attention() ? null : '1' })"
            title="Open claims with exceptions or AI items for a person to check"
            [class]="attentionCls()"
          >
            <span aria-hidden="true" [class]="attention() ? 'size-2 rounded-full bg-warn' : 'size-2 rounded-full bg-warn/70'"></span>
            Needs you
            <span [class]="attention() ? 'tabular text-warn' : 'tabular text-fg-3'">{{ waiting() }}</span>
          </button>
        }
        @if (stage() && !removedView()) {
          <span class="anim-pop inline-flex h-[34px] items-center gap-1 rounded-lg bg-accent-soft pr-1.5 pl-3 text-[13px] font-medium text-accent">
            {{ stageLabel(stage()) }}
            <button type="button" aria-label="Clear the stage filter" (click)="set({ stage: null })" class="rounded p-0.5 hover:bg-surface/60">
              <svg lucideX class="size-3.5"></svg>
            </button>
          </span>
        }
        <div class="ml-auto flex items-center gap-2">
          @if (removedCount() > 0 || removedView()) {
            <button
              type="button"
              [attr.aria-pressed]="removedView()"
              (click)="set({ removed: removedView() ? null : '1', status: null, attention: null, stage: null })"
              [attr.title]="removedView() ? 'Back to the claims' : 'Claims taken off the list: kept, and restorable'"
              [class]="removedCls()"
            >
              <svg lucideArchive class="size-4" aria-hidden="true"></svg> Removed
              <span [class]="removedView() ? 'tabular opacity-70' : 'tabular text-fg-3'">{{ removedCount() }}</span>
              @if (removedView()) {<svg lucideX class="size-3.5 opacity-70" aria-hidden="true"></svg>}
            </button>
          }
          @if (!removedView()) {
            <label class="inline-flex items-center gap-1.5 text-fg-3">
              <svg lucideArrowDownUp class="size-4" aria-hidden="true"></svg>
              <select aria-label="Sort claims" class="input !w-auto !py-1.5" (change)="set({ sort: $any($event.target).value === 'updated' ? null : $any($event.target).value })">
                @for (s of sortEntries; track s[0]) {
                  <option [value]="s[0]" [selected]="s[0] === sort()">{{ s[1].label }}</option>
                }
              </select>
            </label>
          }
        </div>
      </div>
      @if (removedView()) {
        @if (removed.error()) {
          <div class="p-4"><ui-error-box [error]="removed.error()" /></div>
        } @else {
          <ui-removed-table
            [claims]="removedRows()"
            [loading]="removed.isPending()"
            [canRestore]="auth.can('claim.remove')"
            [canDelete]="auth.can('claim.purge')"
          />
        }
      } @else if (all.isPending()) {
        <div class="space-y-2 p-4">
          @for (i of skeletons; track i) {
            <div uiSkeleton class="h-11"></div>
          }
        </div>
      } @else if (all.error()) {
        <div class="p-4"><ui-error-box [error]="all.error()" /></div>
      } @else {
        <ui-claim-table [claims]="view().rows" [emptyText]="total() ? 'No claims match these filters' : 'No claims yet'" />
      }
      @if (!removedView() && all.data() && view().rows.length > 0 && filtered()) {
        <div class="flex items-center justify-between gap-3 border-t border-line px-4 py-2.5 text-[12px] text-fg-3">
          <span>Showing {{ view().rows.length }} of {{ total() }} claims</span>
          <button type="button" class="link text-[12px]" (click)="clearFilters()">Clear filters</button>
        </div>
      }
    </section>
  `,
})
export class ClaimsList {
  protected readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly search = injectSearch();
  private readonly params = computed(() => new URLSearchParams(this.search()));
  protected readonly q = computed(() => this.params().get("q") ?? "");
  protected readonly status = computed(() => this.params().get("status") ?? "");
  protected readonly attention = computed(() => this.params().get("attention") === "1");
  protected readonly stage = computed(() => this.params().get("stage") ?? "");
  protected readonly removedView = computed(() => this.params().get("removed") === "1");
  protected readonly sort = computed(() => {
    const s = this.params().get("sort");
    return s && SORTS[s] ? s : "updated";
  });
  protected readonly text = signal(this.q());

  protected readonly all = injectQuery(() => ({
    queryKey: ["claims", "list"],
    queryFn: () => api.get<ClaimCard[]>("/api/claims"),
    refetchInterval: 30_000,
  }));
  protected readonly removed = injectQuery(() => ({
    queryKey: ["claims", "removed"],
    queryFn: () => api.get<RemovedClaimT[]>("/api/claims/removed"),
    refetchInterval: 60_000,
  }));

  protected readonly view = computed(() => {
    const q = this.q();
    const status = this.status();
    const attention = this.attention();
    const stage = this.stage();
    const term = q.trim().toLowerCase();
    const base = (this.all.data() ?? []).filter(
      (c) =>
        !term ||
        [c.id, c.insured_name, c.policy_number, c.property_address, c.loss_type, c.carrier].some((v) => v?.toLowerCase().includes(term)),
    );
    const counts: Record<string, number> = {};
    base.forEach((c) => (counts[c.status] = (counts[c.status] ?? 0) + 1));
    const rows = base
      .filter((c) => !status || (status === "open" ? isOpenClaim(c) : c.status === status))
      .filter((c) => !attention || needsOf(c))
      .filter((c) => !stage || (isOpenClaim(c) && (c.current_stage ?? "intake") === stage))
      .sort(SORTS[this.sort()].fn);
    return { rows, counts, openN: base.filter(isOpenClaim).length, allN: Object.values(counts).reduce((a, b) => a + b, 0) };
  });
  protected readonly removedRows = computed(() => {
    const term = this.q().trim().toLowerCase();
    return (this.removed.data() ?? []).filter(
      (c) => !term || [c.id, c.insured_name, c.policy_number, c.property_address, c.removed_reason].some((v) => v?.toLowerCase().includes(term)),
    );
  });
  protected readonly removedCount = computed(() => this.removed.data()?.length ?? 0);

  // "Claims" (sidebar, breadcrumb, G then C) comes back to this list as it is now, and a claim opened from it steps
  // through these rows in this order (‹ 3 of 7 ›, J and K)
  private readonly listLabel = computed(() => {
    const status = this.status();
    const stage = this.stage();
    const q = this.q();
    const name =
      [this.attention() && "Needs you", status && (status === "open" ? "Open" : titleCase(status)), stage && stageLabel(stage), q && `“${q}”`]
        .filter(Boolean)
        .join(" · ") || "All claims";
    const sort = this.sort();
    return sort === "updated" ? name : `${name} · by ${SORT_SHORT[sort] ?? sort}`;
  });
  private readonly qs = computed(() => this.params().toString());

  protected readonly statuses = computed(() => STATUS_ORDER.filter((s) => this.view().counts[s] || s === this.status()));
  protected readonly total = computed(() => this.all.data()?.length ?? 0);
  protected readonly openCount = computed(() => (this.all.data() ?? []).filter(isOpenClaim).length);
  protected readonly waiting = computed(() => (this.all.data() ?? []).filter((c) => needsOf(c)).length);
  protected readonly filtered = computed(() => !!(this.status() || this.attention() || this.stage() || this.q()));

  protected readonly attentionCls = computed(() =>
    cx(
      "press inline-flex h-[34px] items-center gap-1.5 rounded-lg px-3 text-[13px] font-medium ring-1 ring-inset transition-colors",
      this.attention() ? "bg-warn-soft text-warn ring-warn/30" : "bg-surface text-fg-2 ring-line hover:bg-surface-3 hover:text-fg",
    ),
  );
  protected readonly removedCls = computed(() =>
    cx(
      "press inline-flex h-[34px] items-center gap-1.5 rounded-lg px-3 text-[13px] font-medium ring-1 ring-inset transition-colors",
      this.removedView() ? "bg-fg text-canvas ring-fg" : "bg-surface text-fg-2 ring-line hover:bg-surface-3 hover:text-fg",
    ),
  );

  protected readonly sortEntries = SORT_ENTRIES;
  protected readonly skeletons = SKELETONS_6;
  protected readonly titleCase = titleCase;
  protected readonly stageLabel = stageLabel;

  constructor() {
    // React: useEffect(() => setText(q), [q])
    effect(() => {
      const q = this.q();
      untracked(() => this.text.set(q));
    });
    // typing in the search box writes ?q= after a pause
    effect((onCleanup) => {
      const text = this.text();
      if (text === untracked(this.q)) return;
      const t = window.setTimeout(() => this.set({ q: text.trim() || null }), 220);
      onCleanup(() => window.clearTimeout(t));
    });
    effect(() => {
      const qs = this.qs();
      if (!this.removedView()) setListHref(qs ? `/workbench?${qs}` : "/workbench");
    });
    effect(() => {
      const rows = this.view().rows;
      const label = this.listLabel();
      if (!this.removedView() && this.all.data()) untracked(() => setWorkList(rows.map((r) => r.id), label));
    });
  }

  protected set(patch: Record<string, string | null>) {
    const n = new URLSearchParams(this.params());
    Object.entries(patch).forEach(([key, v]) => (v ? n.set(key, v) : n.delete(key)));
    void this.router.navigate([], { queryParams: Object.fromEntries(n.entries()), replaceUrl: true });
  }

  protected clearFilters() {
    this.text.set("");
    this.set({ q: null, status: null, attention: null, stage: null });
  }

  protected go(url: string) {
    void this.router.navigateByUrl(url);
  }
}
