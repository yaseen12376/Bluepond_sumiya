import { injectQuery } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { JurisdictionT, StandardT, TechRefT, WagesT } from "../lib/types/standards";

export const injectStandards = () =>
  injectQuery(() => ({ queryKey: ["standards"], queryFn: () => api.get<StandardT[]>("/api/standards"), staleTime: 60_000 }));
export const injectJurisdictions = () =>
  injectQuery(() => ({
    queryKey: ["standards", "jurisdictions"],
    queryFn: () => api.get<JurisdictionT[]>("/api/standards/jurisdictions"),
    staleTime: 60_000,
  }));
export const injectWages = () =>
  injectQuery(() => ({ queryKey: ["standards", "wages"], queryFn: () => api.get<WagesT>("/api/standards/wages"), staleTime: 60_000 }));
export const injectTechRef = (checkId: () => string | null | undefined) =>
  injectQuery(() => {
    const id = checkId();
    return {
      queryKey: ["standards", "tech-ref", id],
      queryFn: () => api.get<TechRefT>(`/api/standards/tech-ref/${encodeURIComponent(id ?? "")}`),
      enabled: !!id,
      staleTime: 300_000,
      retry: false,
    };
  });
