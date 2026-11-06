import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type { DocT, FindingT, PhotoT } from "./types";
import { errText, toast } from "./components/ui";

export function useDocs(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "docs"],
    queryFn: () => api.get<DocT[]>(`/api/claims/${claimId}/documents`),
  });
}

export function usePhotos(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "photos"],
    queryFn: () => api.get<PhotoT[]>(`/api/claims/${claimId}/photos`),
  });
}

/** Refresh everything that depends on a claim after a change. */
export function useRefreshClaim(claimId: string) {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: ["claim", claimId] });
    void qc.invalidateQueries({ queryKey: ["jobs", claimId] });
    void qc.invalidateQueries({ queryKey: ["dashboard"] });
  };
}

export type ReviewAction = "accept" | "correct" | "reject" | "reset";

export function useReview(claimId: string) {
  const refresh = useRefreshClaim(claimId);
  return useMutation({
    mutationFn: (v: { id: string; action: ReviewAction; value?: string; reason?: string }) =>
      api.post<{ review_status: string }>(`/api/outputs/${v.id}/review`, { action: v.action, value: v.value, reason: v.reason }),
    onSuccess: (_d, v) => {
      refresh();
      toast(
        v.action === "correct"
          ? "Correction saved. The AI value stays in the history."
          : v.action === "accept"
            ? "Marked as reviewed"
            : v.action === "reject"
              ? "Rejected"
              : "Review reset",
      );
    },
    onError: (e) => toast(errText(e), "error"),
  });
}

export function useDisposition(claimId: string) {
  const refresh = useRefreshClaim(claimId);
  return useMutation({
    mutationFn: (v: { id: string; status: string; reason: string; amount?: string }) =>
      api.post<FindingT>(`/api/findings/${v.id}/disposition`, { status: v.status, reason: v.reason, amount: v.amount || null }),
    onSuccess: () => {
      refresh();
      toast("Decision recorded in the audit trail");
    },
    onError: (e) => toast(errText(e), "error"),
  });
}
