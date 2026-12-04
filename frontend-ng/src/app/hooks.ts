import { inject } from "@angular/core";
import { injectMutation, injectQuery, QueryClient } from "@tanstack/angular-query";
import { errText, toast } from "./core/toast";
import { api } from "./lib/api";
import type { DescriptionsT, DocT, FindingT, GroupDecisionT, PhotoEvidenceViewT, PhotoT } from "./lib/types";
import type { FindingStatus, Treatment } from "./lib/types/v21";

/* frontend/src/hooks.ts, one for one: React's useX(claimId) is injectX(() => claimId) here (call it in a field
 * initializer or the constructor). Same query keys, same toast texts. The id is a getter, so a page that stays mounted
 * while the route's :id changes follows it, as React's re-render did. */

type Id = () => string;

export function injectDocs(claimId: Id) {
  return injectQuery(() => {
    const id = claimId();
    return { queryKey: ["claim", id, "docs"], queryFn: () => api.get<DocT[]>(`/api/claims/${id}/documents`) };
  });
}

export function injectPhotos(claimId: Id) {
  return injectQuery(() => {
    const id = claimId();
    return { queryKey: ["claim", id, "photos"], queryFn: () => api.get<PhotoT[]>(`/api/claims/${id}/photos`) };
  });
}

/** Refresh everything that depends on a claim after a change. */
export function injectRefreshClaim(claimId: Id) {
  const qc = inject(QueryClient);
  return () => {
    const id = claimId();
    void qc.invalidateQueries({ queryKey: ["claim", id] });
    void qc.invalidateQueries({ queryKey: ["jobs", id] });
    void qc.invalidateQueries({ queryKey: ["dashboard"] });
  };
}

/** Upload files to a claim. Each new file is queued for the local read by the backend. */
export function injectUpload(claimId: Id) {
  const refresh = injectRefreshClaim(claimId);
  return injectMutation(() => ({
    mutationFn: (files: File[]) => api.upload<DocT[]>(`/api/claims/${claimId()}/documents`, files),
    onSuccess: (docs: DocT[]) => {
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
    onError: (e: unknown) => toast(errText(e), "error"),
  }));
}

export type ReviewAction = "accept" | "correct" | "reject" | "reset";
type ReviewVars = { id: string; action: ReviewAction; value?: string; reason?: string };

export function injectReview(claimId: Id) {
  const refresh = injectRefreshClaim(claimId);
  return injectMutation(() => ({
    mutationFn: (v: ReviewVars) =>
      api.post<{ review_status: string }>(`/api/outputs/${v.id}/review`, { action: v.action, value: v.value, reason: v.reason }),
    onSuccess: (_d: unknown, v: ReviewVars) => {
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
    onError: (e: unknown) => toast(errText(e), "error"),
  }));
}

/** Set one box of a photo aside ("not damage"). Stored as a correction with an audit event; the AI output itself is
 * never edited, and the rules stop using the box. */
export function injectDismissBox(claimId: Id) {
  const refresh = injectRefreshClaim(claimId);
  return injectMutation(() => ({
    mutationFn: (v: { outputId: string; n: number; reason: string }) =>
      api.post<{ dismissed: boolean; observation: number }>(`/api/outputs/${v.outputId}/observations/${v.n}/dismiss`, { reason: v.reason }),
    onSuccess: (d: { dismissed: boolean; observation: number }) => {
      refresh();
      toast(d.dismissed ? `Area ${d.observation + 1} set aside. The AI reading stays in the history.` : "That area was already set aside", d.dismissed ? "ok" : "info");
    },
  }));
}

/** "Looks right" for several photos at once (the damage group's bulk action): one accept per photo, in order. */
export function injectAcceptPhotos(claimId: Id) {
  const refresh = injectRefreshClaim(claimId);
  return injectMutation(() => ({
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
    onSuccess: (n: number) => toast(`${n} photo${n === 1 ? "" : "s"} marked as looking right`),
    onError: (e: unknown) => toast(errText(e), "error"),
    onSettled: () => refresh(),
  }));
}

/** The reason an Undo records (disc-v1, 1 Dec 2026): the decision is reversed in the audit trail, never erased. */
export const UNDONE = "Undone";

/** How long a decision's Undo stays on screen (its countdown also stops while the pointer or the focus is on it). After
 *  that the same thing is one click away: Reopen on the decided row. */
const UNDO_MS = 10000;
const shortName = (s: string) => (s.length > 64 ? `${s.slice(0, 61).trimEnd()}…` : s);

type DispositionVars = { id: string; status: FindingStatus; reason?: string; amount?: string; treatment?: Treatment; prev?: string; label?: string };

/** Decide a finding. For 10 s after a decision the toast offers Undo, which puts the finding back where it was (open, or
 *  under review) with the reason "Undone": a second audited change, like Reopen, and only while nobody changed it since
 *  (`expect`). An accept needs no reason (calm review, 1 Dec 2026: accept in one click); every other decision keeps one,
 *  which the server checks. `label`, the item's short name, goes in the toast so it says what was accepted. */
export function injectDisposition(claimId: Id) {
  const refresh = injectRefreshClaim(claimId);
  return injectMutation(() => ({
    mutationFn: (v: DispositionVars) =>
      api.post<FindingT>(`/api/findings/${v.id}/disposition`, {
        status: v.status,
        reason: v.reason ?? "",
        amount: v.amount || null,
        ...(v.treatment ? { treatment: v.treatment } : {}),
      }),
    onSuccess: (_f: FindingT, v: DispositionVars) => {
      refresh();
      if (v.status === "open") return toast("Reopened. Recorded in the audit trail");
      const back = v.prev === "under_review" && v.status !== "under_review" ? "under_review" : "open";
      const quick = v.status === "accepted" && !v.reason?.trim();
      toast(quick ? (v.label ? `Accepted: ${shortName(v.label)}` : "Accepted. Recorded in the audit trail") : "Decision recorded in the audit trail", "ok", {
        ms: UNDO_MS,
        action: {
          label: "Undo",
          onClick: () =>
            void api
              .post<FindingT>(`/api/findings/${v.id}/disposition`, { status: back, reason: UNDONE, amount: null, expect: v.status })
              .then(() => {
                refresh();
                toast("Decision undone. The item is open again");
              })
              .catch((e) => {
                refresh();
                toast(errText(e), "error");
              }),
        },
      });
    },
    onError: (e: unknown) => toast(errText(e), "error"),
  }));
}

type GroupVars = { ids: string[]; status: FindingStatus; reason?: string };

/** One decision for a group of findings that share a reason ("Accept all", "Reject all"). Each finding still gets its own
 *  audit row. For 10 s the toast offers one Undo for the whole group, which puts each finding back as it was (open, or
 *  under review) with the reason "Undone". Findings someone decided in the meantime are skipped, both by the decision and
 *  by its Undo (`expect`), and the toast says so. */
export function injectGroupDisposition(claimId: Id) {
  const refresh = injectRefreshClaim(claimId);
  return injectMutation(() => ({
    mutationFn: (v: GroupVars) =>
      api.post<GroupDecisionT>(`/api/claims/${claimId()}/findings/disposition`, { ids: v.ids, status: v.status, reason: v.reason ?? "" }),
    onSuccess: (d: GroupDecisionT, v: GroupVars) => {
      refresh();
      const id = claimId();
      const n = d.done.length;
      const what = v.status === "accepted" ? "accepted" : v.status === "rejected" ? "rejected" : "decided";
      const skipped = d.skipped.length ? ` ${d.skipped.length} skipped: ${d.skipped[0].why.toLowerCase()}${d.skipped.length > 1 ? " and others" : ""}.` : "";
      const back: Record<string, string[]> = {};
      for (const [fid, was] of Object.entries(d.before)) (back[was === "under_review" ? "under_review" : "open"] ??= []).push(fid);
      toast(`${n} item${n === 1 ? "" : "s"} ${what}, each recorded in the audit trail.${skipped}`, "ok", {
        ms: UNDO_MS,
        action: {
          label: "Undo",
          onClick: () =>
            void Promise.all(
              Object.entries(back).map(([status, ids]) =>
                api.post<GroupDecisionT>(`/api/claims/${id}/findings/disposition`, { ids, status, reason: UNDONE, expect: v.status }),
              ),
            )
              .then((rs) => {
                refresh();
                const back = rs.reduce((s, r) => s + r.done.length, 0);
                const kept = rs.reduce((s, r) => s + r.skipped.length, 0);
                toast(
                  kept
                    ? `Undone for ${back}. ${kept} changed since and stay as they are`
                    : `Undone. ${back === 1 ? "The item is" : `The ${back} items are`} open again`,
                );
              })
              .catch((e) => {
                refresh();
                toast(errText(e), "error");
              }),
        },
      });
    },
    onError: (e: unknown) => toast(errText(e), "error"),
  }));
}

/** Accept the rule proposals for the listed coverage items, with one rationale (each item is still its own decision). */
export function injectAcceptProposals(claimId: Id) {
  const refresh = injectRefreshClaim(claimId);
  return injectMutation(() => ({
    mutationFn: (v: { subjects: string[]; rationale: string }) =>
      api.post<{ accepted: string[]; skipped: string[] }>(`/api/claims/${claimId()}/decisions/accept-proposals`, v),
    onSuccess: (d: { accepted: string[]; skipped: string[] }) => {
      refresh();
      const n = d.accepted.length;
      toast(`${n} proposal${n === 1 ? "" : "s"} accepted, each recorded in the audit trail${d.skipped.length ? `. ${d.skipped.length} skipped (already decided).` : ""}`);
    },
  }));
}

type DecisionVars = { stage: "initial_review" | "adjuster"; subject: string; decision: string; rationale?: string; label?: string };

/** Record (or withdraw, with decision "clear") a reviewer decision on a coverage or adjuster item. */
export function injectDecision(claimId: Id) {
  const refresh = injectRefreshClaim(claimId);
  return injectMutation(() => ({
    mutationFn: ({ label: _label, ...v }: DecisionVars) => api.post<{ subject: string; decision: unknown }>(`/api/claims/${claimId()}/decisions`, v),
    onSuccess: (_d: unknown, v: DecisionVars) => {
      refresh();
      const id = claimId();
      if (v.decision === "clear") return toast("Decision withdrawn. The earlier one stays in the audit trail.");
      // calm review (2 Dec 2026): like a finding's decision, 10 s of Undo, which withdraws it (a second audited change)
      toast(v.label && v.decision === "confirmed" ? `Confirmed: ${shortName(v.label)}` : "Decision recorded in the audit trail", "ok", {
        ms: UNDO_MS,
        action: {
          label: "Undo",
          onClick: () =>
            void api
              .post(`/api/claims/${id}/decisions`, { stage: v.stage, subject: v.subject, decision: "clear", rationale: UNDONE })
              .then(() => {
                refresh();
                toast("Decision undone. The item is open again");
              })
              .catch((e) => {
                refresh();
                toast(errText(e), "error");
              }),
        },
      });
    },
    onError: (e: unknown) => toast(errText(e), "error"),
  }));
}

/** Each photo with the texts that describe it and the verdict on each claim (photo-v4). Polls while a check runs. */
export function injectPhotoEvidence(claimId: Id) {
  return injectQuery(() => {
    const id = claimId();
    return {
      queryKey: ["claim", id, "photo-evidence"],
      queryFn: () => api.get<PhotoEvidenceViewT>(`/api/claims/${id}/photo-evidence`),
      refetchInterval: (q: { state: { data?: PhotoEvidenceViewT } }) => (q.state.data?.photos.some((p) => p.job) ? 4000 : false),
    };
  });
}

/** What each document says about each area and part, compared by rules (desc-v1). */
export function injectDescriptions(claimId: Id) {
  return injectQuery(() => {
    const id = claimId();
    return { queryKey: ["claim", id, "descriptions"], queryFn: () => api.get<DescriptionsT>(`/api/claims/${id}/descriptions`) };
  });
}
