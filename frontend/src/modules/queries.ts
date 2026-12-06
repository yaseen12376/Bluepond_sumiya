import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { ModulesStateT, ModulesViewT } from "./types";

/** modules-v1: which modules and switches are on, for any signed-in screen. */
export function useModules() {
  return useQuery({ queryKey: ["modules"], queryFn: () => api.get<ModulesStateT>("/api/modules"), staleTime: 30_000 });
}

/** Admin > Modules: every module, every switch, and where each value comes from (admin.manage). */
export function useModulesAdmin() {
  return useQuery({ queryKey: ["modules", "admin"], queryFn: () => api.get<ModulesViewT>("/api/admin/modules") });
}

/** Save a choice for one switch or a whole module (value null: hand it back to backend/.env). Applies at once. */
export function useSetModule() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ key, value, reason }: { key: string; value: string | null; reason?: string }) =>
      api.put<ModulesViewT>(`/api/admin/modules/${encodeURIComponent(key)}`, { value, reason }),
    onSuccess: (data) => {
      qc.setQueryData(["modules", "admin"], data);
      // every screen may show or hide something now
      void qc.invalidateQueries({ predicate: (q) => !(q.queryKey[0] === "modules" && q.queryKey[1] === "admin") });
    },
  });
}
