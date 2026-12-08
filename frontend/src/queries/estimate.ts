import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { errText, toast } from "../components/ui";
import type { EstDraft, EstimateReviewT, RcStatus, RuleChecksT } from "../types/estimate";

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

/* ---------- Rule Checks (7 Dec 2026): every change is audited on the server and refreshes the whole claim ---------- */
export const ruleChecksKey = (claimId: string) => ["claim", claimId, "rule-checks"];

export function useRuleChecks(claimId: string, enabled = true) {
  return useQuery({ queryKey: ruleChecksKey(claimId), queryFn: () => api.get<RuleChecksT>(`/api/claims/${claimId}/rule-checks`), enabled });
}

type RcCall =
  | { kind: "add"; body: Record<string, unknown> }
  | { kind: "edit"; id: string; body: Record<string, unknown> }
  | { kind: "status"; ids: string[]; status: RcStatus; reason: string }
  | { kind: "comment"; id: string; text: string }
  | { kind: "hide"; ids: string[]; reason: string; hidden: boolean };

export function useRuleCheckAction(claimId: string) {
  const qc = useQueryClient();
  const base = `/api/claims/${claimId}/rule-checks`;
  return useMutation({
    mutationFn: (c: RcCall) => {
      switch (c.kind) {
        case "add":
          return api.post(`${base}/items`, c.body);
        case "edit":
          return api.patch(`${base}/items/${encodeURIComponent(c.id)}`, c.body);
        case "status":
          return api.post(`${base}/status`, { ids: c.ids, status: c.status, reason: c.reason });
        case "comment":
          return api.post(`${base}/items/${encodeURIComponent(c.id)}/comments`, { text: c.text });
        case "hide":
          return api.post(`${base}/hide`, { ids: c.ids, reason: c.reason, hidden: c.hidden });
      }
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["claim", claimId] }),
    onError: (e) => toast(errText(e), "error"),
  });
}
