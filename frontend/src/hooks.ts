import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type { DescriptionsT, DocT, FindingT, PhotoEvidenceViewT, PhotoT } from "./types";
import type { FindingStatus, Treatment } from "./types/v21";
import { errText, toast } from "./components/ui";

export function useDocs(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "docs"],
    queryFn: () => api.get<DocT[]>(`/api/claims/${claimId}/documents`),
  });
}

export function usePhotos(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "photos"],
    queryFn: () => api.get<PhotoT[]>(`/api/claims/${claimId}/photos`),
  });
}

/** Refresh everything that depends on a claim after a change. */
export function useRefreshClaim(claimId: string) {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: ["claim", claimId] });
    void qc.invalidateQueries({ queryKey: ["jobs", claimId] });
    void qc.invalidateQueries({ queryKey: ["dashboard"] });
  };
}

/** Upload files to a claim. Each new file is queued for the local read by the backend. */
export function useUpload(claimId: string) {
  const refresh = useRefreshClaim(claimId);
  return useMutation({
    mutationFn: (files: File[]) => api.upload<DocT[]>(`/api/claims/${claimId}/documents`, files),
    onSuccess: (docs) => {
      refresh();
      const dups = docs.filter((d) => d.status === "duplicate").length;
      const fresh = docs.length - dups;
      toast(
        fresh
          ? `${fresh} file${fresh === 1 ? "" : "s"} uploaded. The local AI reads them next.${dups ? ` ${dups} already on this claim.` : ""}`
          : `Already on this claim: ${docs.map((d) => d.filename).join(", ")}`,
        fresh ? "ok" : "info",
      );
    },
    onError: (e) => toast(errText(e), "error"),
  });
}

export type ReviewAction = "accept" | "correct" | "reject" | "reset";

export function useReview(claimId: string) {
  const refresh = useRefreshClaim(claimId);
  return useMutation({
    mutationFn: (v: { id: string; action: ReviewAction; value?: string; reason?: string }) =>
      api.post<{ review_status: string }>(`/api/outputs/${v.id}/review`, { action: v.action, value: v.value, reason: v.reason }),
    onSuccess: (_d, v) => {
      refresh();
      toast(
        v.action === "correct"
          ? "Correction saved. The AI value stays in the history."
          : v.action === "accept"
            ? "Marked as reviewed"
            : v.action === "reject"
              ? "Rejected"
              : "Review reset",
      );
    },
    onError: (e) => toast(errText(e), "error"),
  });
}

/** Set one box of a photo aside ("not damage"). Stored as a correction with an audit event; the AI output itself is
 * never edited, and the rules stop using the box. */
export function useDismissBox(claimId: string) {
  const refresh = useRefreshClaim(claimId);
  return useMutation({
    mutationFn: (v: { outputId: string; n: number; reason: string }) =>
      api.post<{ dismissed: boolean; observation: number }>(`/api/outputs/${v.outputId}/observations/${v.n}/dismiss`, { reason: v.reason }),
    onSuccess: (d) => {
      refresh();
      toast(d.dismissed ? `Area ${d.observation + 1} set aside. The AI reading stays in the history.` : "That area was already set aside", d.dismissed ? "ok" : "info");
    },
  });
}

/** "Looks right" for several photos at once (the damage group's bulk action): one accept per photo, in order. */
export function useAcceptPhotos(claimId: string) {
  const refresh = useRefreshClaim(claimId);
  return useMutation({
    mutationFn: async (ids: string[]) => {
      let done = 0;
      try {
        for (const id of ids) {
          await api.post(`/api/outputs/${id}/review`, { action: "accept" });
          done++;
        }
      } catch (e) {
        throw new Error(`${done} of ${ids.length} saved, then: ${errText(e)}`);
      }
      return done;
    },
    onSuccess: (n) => toast(`${n} photo${n === 1 ? "" : "s"} marked as looking right`),
    onError: (e) => toast(errText(e), "error"),
    onSettled: () => refresh(),
  });
}

/** The reason an Undo records (disc-v1, 1 Dec 2026): the decision is reversed in the audit trail, never erased. */
export const UNDONE = "Undone";

/** Decide a finding. For 6 s after a decision the toast offers Undo, which puts the finding back where it was (open, or
 *  under review) with the reason "Undone": a second audited change, like Reopen. */
export function useDisposition(claimId: string) {
  const refresh = useRefreshClaim(claimId);
  return useMutation({
    mutationFn: (v: { id: string; status: FindingStatus; reason: string; amount?: string; treatment?: Treatment; prev?: string }) =>
      api.post<FindingT>(`/api/findings/${v.id}/disposition`, {
        status: v.status,
        reason: v.reason,
        amount: v.amount || null,
        ...(v.treatment ? { treatment: v.treatment } : {}),
      }),
    onSuccess: (_f, v) => {
      refresh();
      if (v.status === "open") return toast("Reopened. Recorded in the audit trail");
      const back = v.prev === "under_review" && v.status !== "under_review" ? "under_review" : "open";
      toast("Decision recorded in the audit trail", "ok", {
        ms: 6000,
        action: {
          label: "Undo",
          onClick: () =>
            void api
              .post<FindingT>(`/api/findings/${v.id}/disposition`, { status: back, reason: UNDONE, amount: null })
              .then(() => {
                refresh();
                toast("Decision undone. The item is open again");
              })
              .catch((e) => toast(errText(e), "error")),
        },
      });
    },
    onError: (e) => toast(errText(e), "error"),
  });
}

/** Record (or withdraw, with decision "clear") a reviewer decision on a coverage or adjuster item. */
/** Accept the rule proposals for the listed coverage items, with one rationale (each item is still its own decision). */
export function useAcceptProposals(claimId: string) {
  const refresh = useRefreshClaim(claimId);
  return useMutation({
    mutationFn: (v: { subjects: string[]; rationale: string }) =>
      api.post<{ accepted: string[]; skipped: string[] }>(`/api/claims/${claimId}/decisions/accept-proposals`, v),
    onSuccess: (d) => {
      refresh();
      const n = d.accepted.length;
      toast(`${n} proposal${n === 1 ? "" : "s"} accepted, each recorded in the audit trail${d.skipped.length ? `. ${d.skipped.length} skipped (already decided).` : ""}`);
    },
  });
}

export function useDecision(claimId: string) {
  const refresh = useRefreshClaim(claimId);
  return useMutation({
    mutationFn: (v: { stage: "initial_review" | "adjuster"; subject: string; decision: string; rationale?: string }) =>
      api.post<{ subject: string; decision: unknown }>(`/api/claims/${claimId}/decisions`, v),
    onSuccess: (_d, v) => {
      refresh();
      toast(v.decision === "clear" ? "Decision withdrawn. The earlier one stays in the audit trail." : "Decision recorded in the audit trail");
    },
    onError: (e) => toast(errText(e), "error"),
  });
}

/** Each photo with the texts that describe it and the verdict on each claim (photo-v4). Polls while a check runs. */
export function usePhotoEvidence(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "photo-evidence"],
    queryFn: () => api.get<PhotoEvidenceViewT>(`/api/claims/${claimId}/photo-evidence`),
    refetchInterval: (q) => (q.state.data?.photos.some((p) => p.job) ? 4000 : false),
  });
}

/** What each document says about each area and part, compared by rules (desc-v1). */
export function useDescriptions(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "descriptions"],
    queryFn: () => api.get<DescriptionsT>(`/api/claims/${claimId}/descriptions`),
  });
}
