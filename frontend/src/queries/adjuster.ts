import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import type { PhotosRelevantT, ReportsViewT, ScopePrompt } from "../types/adjuster";

/** PRD v2.1 §9.3: every adjuster report with its FNOL differences, experts, Estimate of Loss and progression. */
export function useAdjusterReports(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "adjuster", "reports"],
    queryFn: () => api.get<ReportsViewT>(`/api/claims/${claimId}/adjuster/reports`),
  });
}

/** PRD v2.1 §10.1: the photos tied to an open finding (the rest stay behind "All photos"). */
export function usePhotosRelevant(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "photos", "relevant"],
    queryFn: () => api.get<PhotosRelevantT>(`/api/claims/${claimId}/photos/relevant`),
  });
}

/** PRD v2.1 §10.2-10.3: review prompts where the images and the estimate scope differ. */
export function useScopePrompts(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "photos", "scope-prompts"],
    queryFn: () => api.get<ScopePrompt[]>(`/api/claims/${claimId}/photos/scope-prompts`),
  });
}
