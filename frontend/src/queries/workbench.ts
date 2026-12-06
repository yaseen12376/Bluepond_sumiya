import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { QueueKey, WorkbenchT } from "../types/workbench";

/** Rows per page of a Workbench queue. */
export const WB_PAGE = 25;

/** One call: the queue counts and one page of the selected queue's rows, filtered by the page's URL params. */
export function useWorkbench(queue: QueueKey, filters: Record<string, string>, page = 1) {
  const sp = new URLSearchParams({ queue, ...filters, limit: String(WB_PAGE), offset: String((page - 1) * WB_PAGE) });
  return useQuery({
    queryKey: ["workbench", queue, filters, page],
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
