import { Component, computed, effect, inject, input, type Signal } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { injectQuery, QueryClient } from "@tanstack/angular-query";
import { LucideChevronLeft, LucideChevronRight } from "@lucide/angular";
import { hotkey } from "../core/motion";
import { getWorkList, plainKey } from "../core/navstate";
import { api } from "../lib/api";
import type { ClaimCard, ClaimDetail } from "../lib/types";

/* frontend/src/components/ClaimPager.tsx */

type Neighbours = { index: number; total: number; label: string; prev: ClaimCard | null; next: ClaimCard | null };

/** A claim's place in the list it was opened from (its filters and sort); else among all claims, latest first. */
export function injectClaimNeighbours(claimId: () => string): Signal<Neighbours | null> {
  const list = injectQuery(() => ({ queryKey: ["claims", "list"], queryFn: () => api.get<ClaimCard[]>("/api/claims"), staleTime: 30_000 }));
  return computed(() => {
    const data = list.data();
    const id = claimId();
    if (!data) return null;
    const known = new Map(data.map((c) => [c.id, c]));
    const work = getWorkList();
    const fromWork = work?.ids.includes(id) ? work.ids.filter((x) => known.has(x)) : null;
    const ids = fromWork ?? [...data].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).map((c) => c.id);
    const i = ids.indexOf(id);
    if (i < 0 || ids.length < 2) return null;
    return {
      index: i,
      total: ids.length,
      label: fromWork && work ? work.label : "All claims",
      prev: known.get(ids[i - 1]) ?? null,
      next: known.get(ids[i + 1]) ?? null,
    };
  });
}

const name = (c: ClaimCard) => `${c.id}${c.insured_name ? `, ${c.insured_name}` : ""}`;

/**
 * "‹ 3 of 7 ›" beside the breadcrumb: steps to the previous or next claim of the list you came from, as J and K do.
 * The next claim opens on its Brief. Both neighbours are fetched ahead, so the step is instant.
 */
@Component({
  selector: "ui-claim-pager",
  imports: [RouterLink, LucideChevronLeft, LucideChevronRight],
  host: { class: "contents" },
  template: `
    @if (n(); as n) {
      <div role="group" aria-label="Claims in your list" class="anim-fade flex shrink-0 items-center gap-0.5 border-l border-line pl-2 sm:ml-1 sm:pl-3">
        @if (n.prev; as prev) {
          <a [routerLink]="['/claims', prev.id]" [class]="STEP" [attr.aria-label]="'Previous claim: ' + name(prev)" [attr.title]="'Previous: ' + name(prev) + ' (K)'"
            ><svg lucideChevronLeft class="size-4" aria-hidden="true"></svg
          ></a>
        } @else {
          <span [class]="NO_STEP" aria-hidden="true"><svg lucideChevronLeft class="size-4"></svg></span>
        }
        <span class="px-0.5 text-[12.5px] whitespace-nowrap text-fg-3 tabular" [attr.title]="where()">
          <span aria-hidden="true"
            ><span class="font-medium text-fg-2">{{ n.index + 1 }}</span><span class="max-sm:hidden"> of </span><span class="sm:hidden">/</span
            >{{ n.total }}</span
          >
          <span class="sr-only">{{ where() }}</span>
        </span>
        @if (n.next; as next) {
          <a [routerLink]="['/claims', next.id]" [class]="STEP" [attr.aria-label]="'Next claim: ' + name(next)" [attr.title]="'Next: ' + name(next) + ' (J)'"
            ><svg lucideChevronRight class="size-4" aria-hidden="true"></svg
          ></a>
        } @else {
          <span [class]="NO_STEP" aria-hidden="true"><svg lucideChevronRight class="size-4"></svg></span>
        }
        <span aria-hidden="true" class="ml-1.5 hidden max-w-[200px] truncate text-[12.5px] text-fg-3 xl:inline" [attr.title]="where()">in {{ n.label }}</span>
      </div>
    }
  `,
})
export class ClaimPager {
  readonly claimId = input.required<string>();

  protected readonly STEP =
    "press inline-flex size-7 items-center justify-center rounded-md text-fg-2 hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent";
  protected readonly NO_STEP = "inline-flex size-7 items-center justify-center rounded-md text-fg-3 opacity-35";
  protected readonly name = name;
  protected readonly n = injectClaimNeighbours(() => this.claimId());
  protected readonly where = computed(() => {
    const n = this.n();
    return n ? `Claim ${n.index + 1} of ${n.total} in ${n.label}` : "";
  });

  constructor() {
    const qc = inject(QueryClient);
    const router = inject(Router);
    const prevId = computed(() => this.n()?.prev?.id);
    const nextId = computed(() => this.n()?.next?.id);
    effect(() => {
      for (const id of [prevId(), nextId()])
        if (id) void qc.prefetchQuery({ queryKey: ["claim", id], queryFn: () => api.get<ClaimDetail>(`/api/claims/${id}`), staleTime: 20_000 });
    });
    hotkey(
      (e) => (e.key === "j" || e.key === "k") && !e.shiftKey && plainKey(e),
      (e) => {
        const to = e.key === "j" ? nextId() : prevId();
        if (!to) return;
        e.preventDefault();
        void router.navigateByUrl(`/claims/${to}`);
      },
      () => !!this.n(),
    );
  }
}
