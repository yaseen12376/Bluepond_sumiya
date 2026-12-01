import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "../api";
import type { AuditFacets, AuditFilters, AuditPage } from "../types/audit";

/** Query string for the filters (empty ones left out); shared by the list and the .xlsx export link. */
export function auditQuery(f: AuditFilters, extra: Record<string, string | number> = {}): string {
  const p = new URLSearchParams();
  f.claim.forEach((c) => p.append("claim", c));
  (["date_from", "date_to", "stage", "action", "actor", "status"] as const).forEach((k) => {
    if (f[k]) p.set(k, f[k]);
  });
  Object.entries(extra).forEach(([k, v]) => p.set(k, String(v)));
  return p.toString();
}

export function useAuditEvents(f: AuditFilters, page: number) {
  return useQuery({
    queryKey: ["audit", "events", f, page],
    queryFn: () => api.get<AuditPage>(`/api/audit/events?${auditQuery(f, { page, page_size: 50 })}`),
    placeholderData: keepPreviousData,
  });
}

export function useAuditFacets() {
  return useQuery({ queryKey: ["audit", "facets"], queryFn: () => api.get<AuditFacets>("/api/audit/facets"), staleTime: 60_000 });
}
