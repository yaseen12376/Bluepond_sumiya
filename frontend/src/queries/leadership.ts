import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import type { ReportsT } from "../types";
import type { LeadershipT } from "../types/leadership";

export const useLeadership = () =>
  useQuery({ queryKey: ["leadership", "summary"], queryFn: () => api.get<LeadershipT>("/api/leadership/summary"), staleTime: 15_000 });

/** The settlement register, AI quality and productivity views (folded in from the old Reports page). */
export const useLeadershipReports = (enabled = true) =>
  useQuery({ queryKey: ["leadership", "reports"], queryFn: () => api.get<ReportsT>("/api/leadership/reports"), staleTime: 15_000, enabled });
