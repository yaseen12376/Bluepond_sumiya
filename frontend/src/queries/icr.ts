import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { DispositionBody, IcrT } from "../types/icr";

/** PRD v2.1 §8.6: the Initial Claim Review result, its exceptions with proof, and the extracted details. */
export function useIcr(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "icr"],
    queryFn: () => api.get<IcrT>(`/api/claims/${claimId}/icr`),
  });
}

/** PRD v2.1 §8.5: a person confirms or overrides the claim's disposition (a reason is required, the change is audited). */
export function useSetDisposition(claimId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: DispositionBody) => api.post(`/api/claims/${claimId}/disposition`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["claim", claimId] }),
  });
}
