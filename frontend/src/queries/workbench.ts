import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { QueueKey, WorkbenchT } from "../types/workbench";

/** One call: the queue counts and the rows of the selected queue, filtered by the page's URL params. */
export function useWorkbench(queue: QueueKey, filters: Record<string, string>) {
  const sp = new URLSearchParams({ queue, ...filters });
  return useQuery({
    queryKey: ["workbench", queue, filters],
    queryFn: () => api.get<WorkbenchT>(`/api/workbench?${sp.toString()}`),
    refetchInterval: 20_000,
    placeholderData: (prev) => prev,
  });
}

/** Retry a failed document: the existing reprocess endpoint. */
export function useRetry() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (url: string) => api.post<{ ok: boolean }>(url),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["workbench"] });
      void qc.invalidateQueries({ queryKey: ["claims"] });
    },
  });
}
