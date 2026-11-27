import { useEffect, useMemo } from "react";
import { Link, useNavigate } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { api } from "../api";
import { getWorkList, plainKey } from "../navstate";
import type { ClaimCard, ClaimDetail } from "../types";
import { useHotkey } from "./motion";

type Neighbours = { index: number; total: number; label: string; prev: ClaimCard | null; next: ClaimCard | null };

/** A claim's place in the list it was opened from (its filters and sort); else among all claims, latest first. */
export function useClaimNeighbours(claimId: string): Neighbours | null {
  const list = useQuery({ queryKey: ["claims", "list"], queryFn: () => api.get<ClaimCard[]>("/api/claims"), staleTime: 30_000 });
  return useMemo(() => {
    if (!list.data) return null;
    const known = new Map(list.data.map((c) => [c.id, c]));
    const work = getWorkList();
    const fromWork = work?.ids.includes(claimId) ? work.ids.filter((id) => known.has(id)) : null;
    const ids = fromWork ?? [...list.data].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).map((c) => c.id);
    const i = ids.indexOf(claimId);
    if (i < 0 || ids.length < 2) return null;
    return {
      index: i,
      total: ids.length,
      label: fromWork && work ? work.label : "All claims",
      prev: known.get(ids[i - 1]) ?? null,
      next: known.get(ids[i + 1]) ?? null,
    };
  }, [list.data, claimId]);
}

const name = (c: ClaimCard) => `${c.id}${c.insured_name ? `, ${c.insured_name}` : ""}`;
const STEP =
  "press inline-flex size-7 items-center justify-center rounded-md text-fg-2 hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent";
const NO_STEP = "inline-flex size-7 items-center justify-center rounded-md text-fg-3 opacity-35";

/**
 * "‹ 3 of 7 ›" beside the breadcrumb: steps to the previous or next claim of the list you came from, as J and K do.
 * The next claim opens on its Brief. Both neighbours are fetched ahead, so the step is instant.
 */
export function ClaimPager({ claimId }: { claimId: string }) {
  const n = useClaimNeighbours(claimId);
  const nav = useNavigate();
  const qc = useQueryClient();
  const prevId = n?.prev?.id;
  const nextId = n?.next?.id;

  useEffect(() => {
    for (const id of [prevId, nextId])
      if (id) void qc.prefetchQuery({ queryKey: ["claim", id], queryFn: () => api.get<ClaimDetail>(`/api/claims/${id}`), staleTime: 20_000 });
  }, [prevId, nextId, qc]);

  useHotkey(
    (e) => (e.key === "j" || e.key === "k") && !e.shiftKey && plainKey(e),
    (e) => {
      const to = e.key === "j" ? nextId : prevId;
      if (!to) return;
      e.preventDefault();
      nav(`/claims/${to}`);
    },
    !!n,
  );

  if (!n) return null;
  const where = `Claim ${n.index + 1} of ${n.total} in ${n.label}`;
  return (
    <div role="group" aria-label="Claims in your list" className="anim-fade flex shrink-0 items-center gap-0.5 border-l border-line pl-2 sm:ml-1 sm:pl-3">
      {n.prev ? (
        <Link to={`/claims/${n.prev.id}`} className={STEP} aria-label={`Previous claim: ${name(n.prev)}`} title={`Previous: ${name(n.prev)} (K)`}>
          <ChevronLeft className="size-4" aria-hidden />
        </Link>
      ) : (
        <span className={NO_STEP} aria-hidden>
          <ChevronLeft className="size-4" />
        </span>
      )}
      <span className="px-0.5 text-[12.5px] whitespace-nowrap text-fg-3 tabular" title={where}>
        <span aria-hidden>
          <span className="font-medium text-fg-2">{n.index + 1}</span>
          <span className="max-sm:hidden"> of </span>
          <span className="sm:hidden">/</span>
          {n.total}
        </span>
        <span className="sr-only">{where}</span>
      </span>
      {n.next ? (
        <Link to={`/claims/${n.next.id}`} className={STEP} aria-label={`Next claim: ${name(n.next)}`} title={`Next: ${name(n.next)} (J)`}>
          <ChevronRight className="size-4" aria-hidden />
        </Link>
      ) : (
        <span className={NO_STEP} aria-hidden>
          <ChevronRight className="size-4" />
        </span>
      )}
      <span aria-hidden className="ml-1.5 hidden max-w-[200px] truncate text-[12.5px] text-fg-3 xl:inline" title={where}>
        in {n.label}
      </span>
    </div>
  );
}
