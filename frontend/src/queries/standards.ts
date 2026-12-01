import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import type { JurisdictionT, StandardT, TechRefT, WagesT } from "../types/standards";

export const useStandards = () => useQuery({ queryKey: ["standards"], queryFn: () => api.get<StandardT[]>("/api/standards"), staleTime: 60_000 });
export const useJurisdictions = () =>
  useQuery({ queryKey: ["standards", "jurisdictions"], queryFn: () => api.get<JurisdictionT[]>("/api/standards/jurisdictions"), staleTime: 60_000 });
export const useWages = () => useQuery({ queryKey: ["standards", "wages"], queryFn: () => api.get<WagesT>("/api/standards/wages"), staleTime: 60_000 });
export const useTechRef = (checkId: string | null | undefined) =>
  useQuery({
    queryKey: ["standards", "tech-ref", checkId],
    queryFn: () => api.get<TechRefT>(`/api/standards/tech-ref/${encodeURIComponent(checkId ?? "")}`),
    enabled: !!checkId,
    staleTime: 300_000,
    retry: false,
  });
