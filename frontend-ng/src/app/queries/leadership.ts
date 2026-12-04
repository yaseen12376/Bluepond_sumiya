import { injectQuery } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { ReportsT } from "../lib/types";
import type { LeadershipT } from "../lib/types/leadership";

export const injectLeadership = () =>
  injectQuery(() => ({ queryKey: ["leadership", "summary"], queryFn: () => api.get<LeadershipT>("/api/leadership/summary"), staleTime: 15_000 }));

/** The settlement register, AI quality and productivity views (folded in from the old Reports page). */
export const injectLeadershipReports = (enabled: () => boolean = () => true) =>
  injectQuery(() => ({
    queryKey: ["leadership", "reports"],
    queryFn: () => api.get<ReportsT>("/api/leadership/reports"),
    staleTime: 15_000,
    enabled: enabled(),
  }));
