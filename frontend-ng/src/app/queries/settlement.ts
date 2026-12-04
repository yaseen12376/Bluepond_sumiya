import { injectQuery } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { SolViewT, SupportingViewT } from "../lib/types/settlement";

/** PRD v2.1 §13: the latest Statement of Loss, its versions and the bridge against the app's own figures. */
export function injectSolView(claimId: () => string) {
  return injectQuery(() => {
    const id = claimId();
    return { queryKey: ["claim", id, "sol"], queryFn: () => api.get<SolViewT>(`/api/claims/${id}/sol`) };
  });
}

/** PRD v2.1 §12: supporting reports by peril, missing evidence, expert invoices and invoices pending reconciliation. */
export function injectSupportingView(claimId: () => string) {
  return injectQuery(() => {
    const id = claimId();
    return { queryKey: ["claim", id, "supporting"], queryFn: () => api.get<SupportingViewT>(`/api/claims/${id}/supporting`) };
  });
}
