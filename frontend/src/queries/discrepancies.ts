import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import type { DiscViewT } from "../types/discrepancies";

/** disc-v1: the photos that differ from the text about them and the documents that differ, to decide on Supporting.
 *  Keyed under ["claim", id], so a decision anywhere refreshes it with the stage pages. */
export function useDiscrepancies(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "discrepancies"],
    queryFn: () => api.get<DiscViewT>(`/api/claims/${claimId}/discrepancies`),
  });
}
