import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { errText, toast } from "../components/ui";
import type { RoomsViewT } from "../types/rooms";

export const roomsKey = (claimId: string) => ["claim", claimId, "rooms"];

/** rooms-v1: the estimate and the adjuster report compared room by room. `enabled` is false (and the lists empty) while
 *  ROOMS is off on the server. Under the claim's key, so every decision's refresh reloads it. */
export function useRooms(claimId: string) {
  return useQuery({ queryKey: roomsKey(claimId), queryFn: () => api.get<RoomsViewT>(`/api/claims/${claimId}/rooms`) });
}

/** Pair a report room with an estimate room (a suggested pair is confirmed in one click), or remove a reviewer's pairing
 *  (`estimate_room` null, with a reason). Each is an audited correction; the checks run again. */
export function usePairRooms(claimId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { report_room: string; estimate_room: string | null; reason?: string }) =>
      api.post<{ changed: boolean }>(`/api/claims/${claimId}/rooms/pair`, v),
    onSuccess: (r, v) => {
      void qc.invalidateQueries({ queryKey: ["claim", claimId] });
      toast(!r.changed ? "Already paired that way" : v.estimate_room ? "Rooms paired. The checks run again" : "Pairing removed. The checks run again", "ok");
    },
    onError: (e) => toast(errText(e), "error"),
  });
}
