import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "../api";
import type { ReportsT } from "../types";
import type { LeadershipT } from "../types/leadership";

/** The dashboard for a reporting period (`qs` from periodQuery: "" for all claims, else "?from=&to="). The last period's
 *  figures stay on screen while the next loads, so switching never flashes a skeleton. */
export const useLeadership = (qs = "") =>
  useQuery({
    queryKey: ["leadership", "summary", qs],
    queryFn: () => api.get<LeadershipT>(`/api/leadership/summary${qs}`),
    staleTime: 15_000,
    placeholderData: keepPreviousData,
  });

/** The settlement register, AI quality and productivity views (folded in from the old Reports page). */
export const useLeadershipReports = (enabled = true, qs = "") =>
  useQuery({
    queryKey: ["leadership", "reports", qs],
    queryFn: () => api.get<ReportsT>(`/api/leadership/reports${qs}`),
    staleTime: 15_000,
    enabled,
    placeholderData: keepPreviousData,
  });
