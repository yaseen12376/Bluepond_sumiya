import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import type { SolViewT, SupportingViewT } from "../types/settlement";

/** PRD v2.1 §13: the latest Statement of Loss, its versions and the bridge against the app's own figures. */
export function useSolView(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "sol"],
    queryFn: () => api.get<SolViewT>(`/api/claims/${claimId}/sol`),
  });
}

/** PRD v2.1 §12: supporting reports by peril, missing evidence, expert invoices and invoices pending reconciliation. */
export function useSupportingView(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "supporting"],
    queryFn: () => api.get<SupportingViewT>(`/api/claims/${claimId}/supporting`),
  });
}
