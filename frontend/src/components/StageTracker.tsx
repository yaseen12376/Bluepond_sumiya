import { Link, useLocation } from "react-router";
import { Check, Lock } from "lucide-react";
import type { ClaimDetail, StageT } from "../types";
import { STAGE_ROUTES, titleCase } from "../format";
import { cx } from "./ui";
import { vars } from "./motion";

const DONE = new Set(["completed", "waived"]);

const SHORT: Record<string, string> = {
  not_started: "Not started",
  queued: "Queued",
  in_progress: "In progress",
  needs_review: "Needs review",
  blocked: "Blocked",
  completed: "Done",
  failed: "Failed",
  waived: "Waived",
};

/** Gate stages (settlement, closure) report "blocked" while earlier stages are open: that is a wait, not a fault. */
export const isWaiting = (s: Pick<StageT, "status" | "note">) => s.status === "blocked" && (s.note ?? "").startsWith("Waiting for");

/** Status word for a stage, with gate waits shown calmly instead of as errors. */
export const stageWord = (s: StageT) => (isWaiting(s) ? "Waiting" : (SHORT[s.status] ?? titleCase(s.status)));

function circle(s: StageT, current: boolean): string {
  if (s.status === "completed") return "bg-emerald-500 text-white ring-emerald-500";
  if (s.status === "waived") return "bg-violet-500 text-white ring-violet-500";
  if (isWaiting(s)) return "bg-slate-50 text-slate-400 ring-slate-300";
  if (s.status === "blocked" || s.status === "failed") return "bg-red-500 text-white ring-red-500";
  if (current) return "bg-brand-600 text-white ring-brand-600 pulse-ring";
  if (s.status === "needs_review") return "bg-amber-400 text-white ring-amber-400";
  if (s.status === "in_progress" || s.status === "queued") return "bg-white text-brand-700 ring-brand-500";
  return "bg-white text-slate-400 ring-slate-300";
}

function statusColor(s: StageT): string {
  if (s.status === "completed") return "text-emerald-600";
  if (isWaiting(s)) return "text-slate-500";
  if (s.status === "blocked" || s.status === "failed") return "text-red-600";
  if (s.status === "needs_review") return "text-amber-700";
  if (s.status === "in_progress" || s.status === "queued") return "text-brand-600";
  return "text-slate-400";
}

export function StageTracker({ claim }: { claim: ClaimDetail }) {
  const loc = useLocation();
  return (
    <nav aria-label="Claim stages" className="overflow-x-auto rounded-xl bg-white px-2 pt-4 pb-3 shadow-sm ring-1 ring-slate-200/80 scroll-thin">
      <ol className="flex min-w-[820px]">
        {claim.stages.map((s, i) => {
          const href = `/claims/${claim.id}/${STAGE_ROUTES[s.key] ?? ""}`;
          const here =
            loc.pathname === href || (s.key === "intake" && loc.pathname.startsWith(`/claims/${claim.id}/documents`));
          const current = claim.current_stage === s.key;
          const prevDone = i > 0 && DONE.has(claim.stages[i - 1].status);
          return (
            <li key={s.key} className="relative flex flex-1 flex-col items-center px-1 text-center">
              {i > 0 && (
                <span aria-hidden className="absolute top-4 right-1/2 h-0.5 w-full -translate-y-1/2 overflow-hidden rounded-full bg-slate-200">
                  {prevDone && <span className="anim-grow-x block h-full bg-emerald-400" style={vars({ "--i": i })} />}
                </span>
              )}
              <Link
                to={href}
                className="group relative z-10 flex flex-col items-center"
                aria-current={here ? "page" : undefined}
                title={s.note ?? undefined}
              >
                <span
                  className={cx(
                    "flex size-8 items-center justify-center rounded-full text-sm font-semibold ring-2 transition group-hover:scale-105",
                    circle(s, current),
                  )}
                >
                  {DONE.has(s.status) ? (
                    <Check className="size-4" strokeWidth={3} />
                  ) : isWaiting(s) ? (
                    <Lock className="size-3.5" aria-label="Waiting for earlier stages" />
                  ) : (
                    i + 1
                  )}
                </span>
                {s.open_items > 0 && !DONE.has(s.status) && (
                  <span
                    className={cx(
                      "absolute -top-1.5 left-1/2 ml-2.5 min-w-4 rounded-full px-1 text-[10px] leading-4 font-bold text-white",
                      s.blocker ? "bg-red-500" : "bg-amber-500",
                    )}
                    title={`${s.open_items} open item(s)`}
                  >
                    {s.open_items}
                  </span>
                )}
                <span className={cx("mt-1.5 max-w-[112px] text-xs leading-tight font-medium", here ? "text-brand-700" : "text-slate-700")}>
                  {s.label}
                </span>
                <span className={cx("mt-0.5 text-[11px]", statusColor(s))}>{stageWord(s)}</span>
                {here && <span className="mt-1 h-0.5 w-10 rounded bg-brand-600" />}
              </Link>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
