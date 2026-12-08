import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { QueueKey, WorkbenchT } from "../types/workbench";

/** Rows per page of a Workbench queue: the default and the choices ("Rows per page", 7 Dec 2026). */
export const WB_PAGE = 20;
export const WB_SIZES = [10, 20, 50] as const;

/** One call: the queue counts and one page of the selected queue's rows, filtered by the page's URL params. */
export function useWorkbench(queue: QueueKey, filters: Record<string, string>, page = 1, size: number = WB_PAGE) {
  const sp = new URLSearchParams({ queue, ...filters, limit: String(size), offset: String((page - 1) * size) });
  return useQuery({
    queryKey: ["workbench", queue, filters, page, size],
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
