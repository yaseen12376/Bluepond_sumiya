import { injectQuery, keepPreviousData } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { AuditFacets, AuditFilters, AuditPage } from "../lib/types/audit";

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

export function injectAuditEvents(f: () => AuditFilters, page: () => number) {
  return injectQuery(() => {
    const filters = f();
    const pg = page();
    return {
      queryKey: ["audit", "events", filters, pg],
      queryFn: () => api.get<AuditPage>(`/api/audit/events?${auditQuery(filters, { page: pg, page_size: 50 })}`),
      placeholderData: keepPreviousData,
    };
  });
}

export function injectAuditFacets() {
  return injectQuery(() => ({ queryKey: ["audit", "facets"], queryFn: () => api.get<AuditFacets>("/api/audit/facets"), staleTime: 60_000 }));
}
