import { inject } from "@angular/core";
import { injectMutation, injectQuery, QueryClient } from "@tanstack/angular-query";
import { errText, toast } from "../core/toast";
import { api } from "../lib/api";
import type { EstDraft, EstimateReviewT } from "../lib/types/estimate";

export const estimateReviewKey = (claimId: string, v: string | null, cmp: string | null) => ["claim", claimId, "estimate-review", v ?? "", cmp ?? ""];

export function injectEstimateReview(claimId: () => string, v: () => string | null, cmp: () => string | null) {
  return injectQuery(() => {
    const id = claimId();
    const ver = v();
    const c = cmp();
    const qs = new URLSearchParams();
    if (ver) qs.set("v", ver);
    if (c) qs.set("cmp", c);
    return {
      queryKey: estimateReviewKey(id, ver, c),
      queryFn: () => api.get<EstimateReviewT>(`/api/claims/${id}/estimate-review${qs.size ? `?${qs}` : ""}`),
    };
  });
}

/** Save Changes: the staged corrections, set-asides and manual findings in one audited batch. */
export function injectSaveEstimateChanges(claimId: () => string) {
  const qc = inject(QueryClient);
  return injectMutation(() => ({
    mutationFn: ({ draft, reason }: { draft: EstDraft; reason: string }) => {
      const ops = [
        ...Object.entries(draft.edits).flatMap(([output_id, fields]) =>
          Object.entries(fields).map(([field, value]) => ({ op: "correct", output_id, field, value })),
        ),
        ...Object.entries(draft.excluded).map(([output_id, excluded]) => ({ op: "exclude", output_id, excluded })),
        ...draft.findings.map((f) => ({ op: "finding", ...f })),
      ];
      return api.post<{ count: number }>(`/api/claims/${claimId()}/estimate/changes`, { reason, ops });
    },
    onSuccess: (r: { count: number }) => {
      void qc.invalidateQueries({ queryKey: ["claim", claimId()] });
      toast(`${r.count} change${r.count === 1 ? "" : "s"} saved. The extracted values stay in the history.`);
    },
    onError: (e: unknown) => toast(errText(e), "error"),
  }));
}

export const estimateXlsxUrl = (claimId: string, version: string | null) =>
  `/api/claims/${claimId}/estimate-findings.xlsx${version ? `?version=${encodeURIComponent(version)}` : ""}`;
