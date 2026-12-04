import { injectQuery } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { DiscViewT } from "../lib/types/discrepancies";

/** disc-v1: the photos that differ from the text about them and the documents that differ, to decide on Supporting.
 *  Keyed under ["claim", id], so a decision anywhere refreshes it with the stage pages. */
export function injectDiscrepancies(claimId: () => string) {
  return injectQuery(() => {
    const id = claimId();
    return { queryKey: ["claim", id, "discrepancies"], queryFn: () => api.get<DiscViewT>(`/api/claims/${id}/discrepancies`) };
  });
}
