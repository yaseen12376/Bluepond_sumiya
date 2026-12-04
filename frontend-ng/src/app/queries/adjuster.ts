import { injectQuery } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { PhotosRelevantT, ReportsViewT, ScopePrompt } from "../lib/types/adjuster";

/** PRD v2.1 §9.3: every adjuster report with its FNOL differences, experts, Estimate of Loss and progression. */
export function injectAdjusterReports(claimId: () => string) {
  return injectQuery(() => {
    const id = claimId();
    return { queryKey: ["claim", id, "adjuster", "reports"], queryFn: () => api.get<ReportsViewT>(`/api/claims/${id}/adjuster/reports`) };
  });
}

/** PRD v2.1 §10.1: the photos tied to an open finding (the rest stay behind "All photos"). */
export function injectPhotosRelevant(claimId: () => string) {
  return injectQuery(() => {
    const id = claimId();
    return { queryKey: ["claim", id, "photos", "relevant"], queryFn: () => api.get<PhotosRelevantT>(`/api/claims/${id}/photos/relevant`) };
  });
}

/** PRD v2.1 §10.2-10.3: review prompts where the images and the estimate scope differ. */
export function injectScopePrompts(claimId: () => string) {
  return injectQuery(() => {
    const id = claimId();
    return { queryKey: ["claim", id, "photos", "scope-prompts"], queryFn: () => api.get<ScopePrompt[]>(`/api/claims/${id}/photos/scope-prompts`) };
  });
}
