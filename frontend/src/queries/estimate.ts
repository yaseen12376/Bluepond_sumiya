import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { errText, toast } from "../components/ui";
import type { EstDraft, EstimateReviewT } from "../types/estimate";

export const estimateReviewKey = (claimId: string, v: string | null, cmp: string | null) => ["claim", claimId, "estimate-review", v ?? "", cmp ?? ""];

export function useEstimateReview(claimId: string, v: string | null, cmp: string | null) {
  const qs = new URLSearchParams();
  if (v) qs.set("v", v);
  if (cmp) qs.set("cmp", cmp);
  return useQuery({
    queryKey: estimateReviewKey(claimId, v, cmp),
    queryFn: () => api.get<EstimateReviewT>(`/api/claims/${claimId}/estimate-review${qs.size ? `?${qs}` : ""}`),
  });
}

/** Save Changes: the staged corrections, set-asides and manual findings in one audited batch. */
export function useSaveEstimateChanges(claimId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ draft, reason }: { draft: EstDraft; reason: string }) => {
      const ops = [
        ...Object.entries(draft.edits).flatMap(([output_id, fields]) =>
          Object.entries(fields).map(([field, value]) => ({ op: "correct", output_id, field, value })),
        ),
        ...Object.entries(draft.excluded).map(([output_id, excluded]) => ({ op: "exclude", output_id, excluded })),
        ...draft.findings.map((f) => ({ op: "finding", ...f })),
      ];
      return api.post<{ count: number }>(`/api/claims/${claimId}/estimate/changes`, { reason, ops });
    },
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ["claim", claimId] });
      toast(`${r.count} change${r.count === 1 ? "" : "s"} saved. The extracted values stay in the history.`);
    },
    onError: (e) => toast(errText(e), "error"),
  });
}

export const estimateXlsxUrl = (claimId: string, version: string | null) =>
  `/api/claims/${claimId}/estimate-findings.xlsx${version ? `?version=${encodeURIComponent(version)}` : ""}`;
