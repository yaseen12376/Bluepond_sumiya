import { inject } from "@angular/core";
import { injectMutation, injectQuery, QueryClient } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { BatchProgress, BulkResult, IntakeItemT, MailStatus, ScanResult } from "../lib/types/intake";

export function injectMailStatus() {
  return injectQuery(() => ({ queryKey: ["intake", "status"], queryFn: () => api.get<MailStatus>("/api/intake/status"), refetchInterval: 15_000 }));
}

export function injectIntakeItems() {
  return injectQuery(() => ({ queryKey: ["intake", "items"], queryFn: () => api.get<IntakeItemT[]>("/api/intake/items"), refetchInterval: 15_000 }));
}

/** Polls the batch until every file has been read (a person only ever sees the exceptions). */
export function injectBatchProgress(claimId: () => string | undefined, since: () => string | undefined) {
  return injectQuery(() => {
    const id = claimId();
    const s = since();
    return {
      queryKey: ["intake", "progress", id, s],
      enabled: !!id,
      queryFn: () => api.get<BatchProgress>(`/api/intake/claims/${id}/progress${s ? `?since=${encodeURIComponent(s)}` : ""}`),
      refetchInterval: (q: { state: { data?: BatchProgress } }) => (q.state.data && q.state.data.pending === 0 ? false : 4_000),
    };
  });
}

export function injectBulkUpload() {
  const qc = inject(QueryClient);
  return injectMutation(() => ({
    mutationFn: ({ claimNumber, files }: { claimNumber: string; files: File[] }) => {
      const fd = new FormData();
      fd.append("claim_number", claimNumber);
      files.forEach((f) => fd.append("files", f));
      return api.post<BulkResult>("/api/intake/bulk", fd);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["claims"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["intake"] });
    },
  }));
}

export function injectScan() {
  const qc = inject(QueryClient);
  return injectMutation(() => ({
    mutationFn: () => api.post<ScanResult>("/api/intake/scan"),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["intake"] });
      void qc.invalidateQueries({ queryKey: ["claims"] });
    },
  }));
}

export type ItemAction = "assign" | "create-claim" | "discard";

export function injectItemAction() {
  const qc = inject(QueryClient);
  return injectMutation(() => ({
    mutationFn: ({ id, action, body }: { id: string; action: ItemAction; body: Record<string, string> }) =>
      api.post<{ ok: boolean; claim_id?: string }>(`/api/intake/items/${id}/${action}`, body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["intake"] });
      void qc.invalidateQueries({ queryKey: ["claims"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["workbench"] });
    },
  }));
}
