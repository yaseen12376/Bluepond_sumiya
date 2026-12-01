import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { BatchProgress, BulkResult, IntakeItemT, MailStatus, ScanResult } from "../types/intake";

export function useMailStatus() {
  return useQuery({ queryKey: ["intake", "status"], queryFn: () => api.get<MailStatus>("/api/intake/status"), refetchInterval: 15_000 });
}

export function useIntakeItems() {
  return useQuery({ queryKey: ["intake", "items"], queryFn: () => api.get<IntakeItemT[]>("/api/intake/items"), refetchInterval: 15_000 });
}

/** Polls the batch until every file has been read (a person only ever sees the exceptions). */
export function useBatchProgress(claimId: string | undefined, since: string | undefined) {
  return useQuery({
    queryKey: ["intake", "progress", claimId, since],
    enabled: !!claimId,
    queryFn: () => api.get<BatchProgress>(`/api/intake/claims/${claimId}/progress${since ? `?since=${encodeURIComponent(since)}` : ""}`),
    refetchInterval: (q) => (q.state.data && q.state.data.pending === 0 ? false : 4_000),
  });
}

export function useBulkUpload() {
  const qc = useQueryClient();
  return useMutation({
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
  });
}

export function useScan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<ScanResult>("/api/intake/scan"),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["intake"] });
      void qc.invalidateQueries({ queryKey: ["claims"] });
    },
  });
}

export type ItemAction = "assign" | "create-claim" | "discard";

export function useItemAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action, body }: { id: string; action: ItemAction; body: Record<string, string> }) =>
      api.post<{ ok: boolean; claim_id?: string }>(`/api/intake/items/${id}/${action}`, body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["intake"] });
      void qc.invalidateQueries({ queryKey: ["claims"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["workbench"] });
    },
  });
}
