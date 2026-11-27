import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { ArrowRight, CircleCheck, Lock, RotateCcw, TriangleExclamationPoint as TriangleAlert } from "lucide-react";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { useRefreshClaim } from "../hooks";
import { dateTime, STAGE_ROUTES } from "../format";
import { STAGE_LABEL, STAGE_ORDER, STAGE_SHORT } from "./ClaimTable";
import { ActionBar, btnClass, Button, ErrorBox, errText, Field, Modal, Notice, ReasonModal, toast } from "./ui";

/** Mirrors backend STAGE_PERM: who may sign off (and review AI items in) each stage. */
export const STAGE_PERM: Record<string, string> = {
  intake: "intake.review",
  initial_review: "intake.review",
  coverage: "coverage.review",
  adjuster: "adjuster.review",
  estimate: "estimate.review",
  financials: "financial.review",
  settlement: "settlement.recommend",
  closure: "claim.close",
};

export function useCanStage(stage: string): boolean {
  const { can } = useAuth();
  return can(STAGE_PERM[stage] ?? "admin.manage");
}

export const isDone = (status: string) => status === "completed" || status === "waived";

/** Sticky sign-off bar: complete (with the 409 problems gate and override-with-reason), proceed, reopen. */
export function StageBar({
  claimId,
  stage,
  status,
  completedAt,
  note,
  locked,
  hint,
}: {
  claimId: string;
  stage: string;
  status: string;
  completedAt?: string | null;
  note?: string | null;
  locked?: boolean;
  hint?: ReactNode;
}) {
  const nav = useNavigate();
  const refresh = useRefreshClaim(claimId);
  const can = useCanStage(stage);
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState<string[] | null>(null);
  const [reason, setReason] = useState("");
  const [err, setErr] = useState<unknown>(null);
  const [reopen, setReopen] = useState(false);
  const [reopenErr, setReopenErr] = useState<unknown>(null);
  const [reopening, setReopening] = useState(false);
  const done = isDone(status);
  const next = STAGE_ORDER[STAGE_ORDER.indexOf(stage) + 1];
  const nextHref = next && STAGE_ROUTES[next] !== STAGE_ROUTES[stage] ? `/claims/${claimId}/${STAGE_ROUTES[next]}` : null;
  const label = STAGE_LABEL[stage] ?? stage;

  const complete = async (override: boolean) => {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.post<{ status: string }>(
        `/api/claims/${claimId}/stages/${stage}/complete`,
        override ? { override: true, reason: reason.trim() } : {},
      );
      setProblems(null);
      refresh();
      toast(r.status === "waived" ? `${label} signed off with an override` : `${label} complete`);
      if (nextHref) nav(nextHref);
    } catch (e) {
      if (!override && e instanceof ApiError && e.status === 409 && e.problems.length) {
        setReason("");
        setProblems(e.problems);
      } else if (override) setErr(e);
      else toast(errText(e), "error");
    } finally {
      setBusy(false);
    }
  };

  const doReopen = async (why: string) => {
    setReopening(true);
    setReopenErr(null);
    try {
      await api.post(`/api/claims/${claimId}/stages/${stage}/reopen`, { reason: why });
      setReopen(false);
      refresh();
      toast(`${label} reopened`);
    } catch (e) {
      setReopenErr(e);
    } finally {
      setReopening(false);
    }
  };

  // phones get the short stage names: the full ones run past a phone's width (27 Nov)
  const nextName = next && (
    <>
      <span className="sm:hidden">{STAGE_SHORT[next]}</span>
      <span className="max-sm:hidden">{STAGE_LABEL[next]}</span>
    </>
  );

  return (
    <>
      <ActionBar
        hint={
          done ? (
            <>
              <CircleCheck className="size-4 shrink-0 text-ok" aria-hidden />
              <span className="font-medium text-fg">{status === "waived" ? "Signed off with override" : "Signed off"}</span>
              <span className="hidden text-fg-3 sm:inline">{dateTime(completedAt)}</span>
              {note && <span className="hidden truncate text-xs text-fg-3 md:inline">· {note}</span>}
            </>
          ) : (
            hint
          )
        }
      >
        {!can ? (
          <span className="flex items-center gap-1.5 text-xs text-fg-3">
            <Lock className="size-3.5" aria-hidden /> Your role can view this stage but not sign it off
          </span>
        ) : locked ? (
          <span className="flex items-center gap-1.5 text-xs text-fg-3">
            <Lock className="size-3.5" aria-hidden /> Claim is closed and locked
          </span>
        ) : done ? (
          <Button variant="secondary" onClick={() => setReopen(true)}>
            <RotateCcw className="size-4" /> Reopen
          </Button>
        ) : (
          <Button loading={busy} onClick={() => void complete(false)}>
            {/* one span: the words keep normal spaces (each child of a button is a flex item, spaced by its gap) */}
            {nextHref ? (
              <span>
                <span className="sm:hidden">Complete, go to </span>
                <span className="max-sm:hidden">Complete & proceed to </span>
                {nextName}
              </span>
            ) : (
              `Complete ${label}`
            )}
            <ArrowRight className="size-4" />
          </Button>
        )}
        {done && nextHref && (
          <Link to={nextHref} className={btnClass()}>
            <span>Go to {nextName}</span>
            <ArrowRight className="size-4" />
          </Link>
        )}
      </ActionBar>

      <Modal
        open={!!problems}
        onClose={() => !busy && setProblems(null)}
        title={`${label} is not ready to sign off`}
        icon={<TriangleAlert className="size-4 text-warn" />}
        footer={
          <>
            <Button variant="secondary" onClick={() => setProblems(null)}>
              Go back and resolve
            </Button>
            <Button variant="danger" loading={busy} disabled={reason.trim().length < 5} onClick={() => void complete(true)}>
              Override and sign off
            </Button>
          </>
        }
      >
        <ul className="space-y-2">
          {problems?.map((p) => (
            <li key={p} className="flex items-start gap-3 rounded-lg bg-warn-soft px-3 py-2 text-sm text-fg">
              <span aria-hidden className="mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px] bg-warn" />
              {p}
            </li>
          ))}
        </ul>
        <Notice tone="info" className="mt-4">
          An override records your name, the time and your reason in the audit trail. The stage shows as Waived, not Completed.
        </Notice>
        <Field label="Override reason" required className="mt-4" hint="At least 5 characters.">
          <textarea
            className="input min-h-[84px]"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Why it is safe to proceed now"
          />
        </Field>
        {err ? <ErrorBox error={err} className="mt-3" /> : null}
      </Modal>

      <ReasonModal
        open={reopen}
        title={`Reopen ${label}`}
        description="The stage goes back to In progress. Values already reviewed keep their history."
        confirmLabel="Reopen stage"
        busy={reopening}
        error={reopenErr}
        onClose={() => setReopen(false)}
        onSubmit={(why) => void doReopen(why)}
      />
    </>
  );
}
