import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { ArrowRight, CircleCheck, Lock, RotateCcw, TriangleExclamationPoint as TriangleAlert } from "lucide-react";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { useRefreshClaim } from "../hooks";
import { dateTime, plural } from "../format";
import { normStage, stageLabel, stagePerm, stageRoute, stageShort, STAGE_ORDER } from "../stages";
import type { Progress } from "./reviewlist/model";
import { ActionBar, btnClass, Button, cx, ErrorBox, errText, Field, Modal, Notice, ReasonModal, toast } from "./ui";

export function useCanStage(stage: string): boolean {
  const { can } = useAuth();
  return can(stagePerm(stage));
}

export const isDone = (status: string) => status === "completed" || status === "waived";

/** "3 of 12 decided" over a thin line (calm review, 1 Dec 2026), then what the count does not say (`extra`). */
function ProgressHint({ p, extra }: { p: Progress; extra?: ReactNode }) {
  const share = p.total ? p.decided / p.total : 1;
  return (
    <span className="flex min-w-0 flex-1 flex-col gap-1.5">
      <span className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-0.5">
        <span className="font-medium whitespace-nowrap text-fg">
          <span className="num">{p.decided}</span> of <span className="num">{p.total}</span> decided
        </span>
        {extra}
      </span>
      <span
        role="progressbar"
        aria-label="Items decided"
        aria-valuemin={0}
        aria-valuemax={p.total}
        aria-valuenow={p.decided}
        aria-valuetext={`${p.decided} of ${p.total} decided`}
        className="block h-[3px] w-full max-w-[320px] overflow-hidden rounded-full bg-line"
      >
        <span
          className={cx("block h-full origin-left rounded-full transition-transform duration-500 ease-out", p.open ? "bg-accent" : "bg-ok")}
          style={{ transform: `scaleX(${share})` }}
        />
      </span>
    </span>
  );
}

/** Sticky sign-off bar: complete (with the 409 problems gate and override-with-reason), proceed, reopen.
 *  `progress` (calm review, 1 Dec 2026; the server's count for this stage): the bar leads with "n of N decided", `hint`
 *  follows it (keep it to what the count does not say), and the button stays a quiet "Sign off with k open" until
 *  nothing is open. The server's gate and the override are the same either way. */
export function StageBar({
  claimId,
  stage,
  status,
  completedAt,
  note,
  locked,
  hint,
  progress,
}: {
  claimId: string;
  stage: string;
  status: string;
  completedAt?: string | null;
  note?: string | null;
  locked?: boolean;
  hint?: ReactNode;
  progress?: Progress | null;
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
  const [early, setEarly] = useState(false);
  const done = isDone(status);
  const next = STAGE_ORDER[STAGE_ORDER.indexOf(normStage(stage)) + 1];
  const nextHref = next ? `/claims/${claimId}/${stageRoute(next)}` : null;
  const label = stageLabel(stage);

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
      <span className="sm:hidden">{stageShort(next)}</span>
      <span className="max-sm:hidden">{stageLabel(next)}</span>
    </>
  );
  const counted = !!progress && progress.total > 0;
  const openLeft = counted ? progress.open : 0;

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
          ) : counted ? (
            <ProgressHint p={progress} extra={hint} />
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
        ) : openLeft > 0 ? (
          // quiet until everything is decided, and asked once (a stage may sign off with items open); the server's gate
          // and its override come after, as before
          <Button variant="secondary" loading={busy} onClick={() => setEarly(true)}>
            Sign off with {openLeft} open
          </Button>
        ) : (
          <Button loading={busy} onClick={() => void complete(false)}>
            {/* one span: the words keep normal spaces (each child of a button is a flex item, spaced by its gap) */}
            {nextHref ? (
              <span>
                <span className="sm:hidden">Complete, go to </span>
                <span className="max-sm:hidden">Complete and go to </span>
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
        open={early}
        onClose={() => setEarly(false)}
        title={`Sign off with ${plural(openLeft, "item")} open?`}
        icon={<TriangleAlert className="size-4 text-warn" />}
        footer={
          <>
            <Button variant="secondary" onClick={() => setEarly(false)}>
              Keep reviewing
            </Button>
            <Button
              onClick={() => {
                setEarly(false);
                void complete(false);
              }}
            >
              Sign off anyway
            </Button>
          </>
        }
      >
        <p className="text-sm text-pretty text-fg-2">
          {progress?.decided ?? 0} of {progress?.total ?? 0} items in {label} are decided. The {openLeft === 1 ? "open one stays" : `${openLeft} open ones stay`}{" "}
          open on the claim. Signing off records your name and the time in the audit trail.
        </p>
      </Modal>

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
