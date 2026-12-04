import { inject } from "@angular/core";
import { injectMutation, injectQuery, QueryClient } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { DispositionBody, IcrT } from "../lib/types/icr";

/** PRD v2.1 §8.6: the Initial Claim Review result, its exceptions with proof, and the extracted details. */
export function injectIcr(claimId: () => string) {
  return injectQuery(() => {
    const id = claimId();
    return { queryKey: ["claim", id, "icr"], queryFn: () => api.get<IcrT>(`/api/claims/${id}/icr`) };
  });
}

/** PRD v2.1 §8.5: a person confirms or overrides the claim's disposition (a reason is required, the change is audited). */
export function injectSetDisposition(claimId: () => string) {
  const qc = inject(QueryClient);
  return injectMutation(() => ({
    mutationFn: (body: DispositionBody) => api.post(`/api/claims/${claimId()}/disposition`, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["claim", claimId()] }),
  }));
}
