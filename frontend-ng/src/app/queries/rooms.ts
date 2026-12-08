/* frontend/src/queries/rooms.ts */
import { inject } from "@angular/core";
import { injectMutation, injectQuery, QueryClient } from "@tanstack/angular-query";
import { errText, toast } from "../core/toast";
import { api } from "../lib/api";
import type { RoomsViewT } from "../components/estimate/rooms-types";

export const roomsKey = (claimId: string) => ["claim", claimId, "rooms"];

/** rooms-v1: the estimate and the adjuster report compared room by room. `enabled` is false (and the lists empty) while
 *  ROOMS is off on the server. Under the claim's key, so every decision's refresh reloads it. */
export function injectRooms(claimId: () => string) {
  return injectQuery(() => {
    const id = claimId();
    return { queryKey: roomsKey(id), queryFn: () => api.get<RoomsViewT>(`/api/claims/${id}/rooms`) };
  });
}

type PairVars = { report_room: string; estimate_room: string | null; reason?: string };

/** Pair a report room with an estimate room (a suggested pair is confirmed in one click), or remove a reviewer's pairing
 *  (`estimate_room` null, with a reason). Each is an audited correction; the checks run again. */
export function injectPairRooms(claimId: () => string) {
  const qc = inject(QueryClient);
  return injectMutation(() => ({
    mutationFn: (v: PairVars) => api.post<{ changed: boolean }>(`/api/claims/${claimId()}/rooms/pair`, v),
    onSuccess: (r: { changed: boolean }, v: PairVars) => {
      void qc.invalidateQueries({ queryKey: ["claim", claimId()] });
      toast(!r.changed ? "Already paired that way" : v.estimate_room ? "Rooms paired. The checks run again" : "Pairing removed. The checks run again", "ok");
    },
    onError: (e: unknown) => toast(errText(e), "error"),
  }));
}
