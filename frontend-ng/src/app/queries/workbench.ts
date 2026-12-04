import { inject } from "@angular/core";
import { injectMutation, injectQuery, QueryClient } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { QueueKey, WorkbenchT } from "../lib/types/workbench";

/** One call: the queue counts and the rows of the selected queue, filtered by the page's URL params. */
export function injectWorkbench(queue: () => QueueKey, filters: () => Record<string, string>) {
  return injectQuery(() => {
    const q = queue();
    const f = filters();
    const sp = new URLSearchParams({ queue: q, ...f });
    return {
      queryKey: ["workbench", q, f],
      queryFn: () => api.get<WorkbenchT>(`/api/workbench?${sp.toString()}`),
      refetchInterval: 20_000,
      placeholderData: (prev: WorkbenchT | undefined) => prev,
    };
  });
}

/** Retry a failed document: the existing reprocess endpoint. */
export function injectRetry() {
  const qc = inject(QueryClient);
  return injectMutation(() => ({
    mutationFn: (url: string) => api.post<{ ok: boolean }>(url),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["workbench"] });
      void qc.invalidateQueries({ queryKey: ["claims"] });
    },
  }));
}
