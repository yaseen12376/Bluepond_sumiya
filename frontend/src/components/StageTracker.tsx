import { Link, useLocation } from "react-router";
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

/** Short stage names for the stage bar; each stage page carries its full name. */
export const STAGE_SHORT: Record<string, string> = {
  intake: "Intake",
  initial_review: "Initial review",
  coverage: "Coverage",
  adjuster: "Adjuster",
  estimate: "Estimate",
  financials: "Financials",
  settlement: "Settlement",
  closure: "Closure",
};

/** Gate stages (settlement, closure) report "blocked" while earlier stages are open: that is a wait, not a fault. */
export const isWaiting = (s: Pick<StageT, "status" | "note">) => s.status === "blocked" && (s.note ?? "").startsWith("Waiting for");

/** Status word for a stage, with gate waits shown calmly instead of as errors. */
export const stageWord = (s: StageT) => (isWaiting(s) ? "Waiting" : (SHORT[s.status] ?? titleCase(s.status)));

function look(s: StageT): { bar: string; word: string; live?: boolean } {
  if (s.status === "completed") return { bar: "bg-ok", word: "text-fg-3" };
  if (s.status === "waived") return { bar: "bar-waived", word: "text-fg-3" };
  if (isWaiting(s)) return { bar: "bg-line-2", word: "text-fg-3" };
  if (s.status === "blocked" || s.status === "failed") return { bar: "bg-danger", word: "text-danger" };
  if (s.status === "needs_review") return { bar: "bg-warn", word: "text-warn" };
  if (s.status === "in_progress" || s.status === "queued") return { bar: "bg-accent", word: "text-accent", live: true };
  return { bar: "bg-line-2", word: "text-fg-3" };
}

const openText = (s: StageT) => (s.open_items > 0 && !DONE.has(s.status) ? ` · ${s.open_items} open` : "");

/**
 * The claim's eight stages as one slim bar: a segment per stage in its state's colour; a click opens the stage. Wide
 * screens name every segment; narrower ones name the stage you are on (else the claim's current stage) under the bar.
 */
export function StageTracker({ claim }: { claim: ClaimDetail }) {
  const loc = useLocation();
  const path = decodeURIComponent(loc.pathname);
  const hrefOf = (s: StageT) => `/claims/${claim.id}/${STAGE_ROUTES[s.key] ?? ""}`;
  // closure shares the settlement page, so only settlement lights up there; intake's page is Documents
  const isHere = (s: StageT) =>
    s.key !== "closure" && (path === hrefOf(s) || (s.key === "intake" && path.startsWith(`/claims/${claim.id}/documents`)));
  const here = claim.stages.find(isHere);
  const focus = here ?? claim.stages.find((s) => s.key === claim.current_stage);
  const done = claim.stages.filter((s) => DONE.has(s.status)).length;
  return (
    <nav aria-label="Claim stages">
      <ol className="grid grid-cols-8 gap-1 sm:gap-1.5">
        {claim.stages.map((s, i) => {
          const l = look(s);
          const on = here?.key === s.key;
          const current = claim.current_stage === s.key && !DONE.has(s.status);
          const word = stageWord(s);
          return (
            <li key={s.key} className="min-w-0">
              <Link
                to={hrefOf(s)}
                aria-current={on ? "page" : current ? "step" : undefined}
                aria-label={`${s.label}: ${word}${openText(s).replace(" · ", ", ")}`}
                title={s.note ?? undefined}
                className="group block rounded-md py-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              >
                <span
                  className={cx(
                    "relative block overflow-hidden rounded-full bg-line transition-[height] duration-200 ease-out-soft",
                    on ? "h-2" : "h-1.5 group-hover:h-2",
                  )}
                >
                  <span className={cx("anim-grow-x absolute inset-0 rounded-full", l.bar, l.live && "seg-live")} style={vars({ "--i": i })} />
                </span>
                <span className="mt-2 hidden items-center gap-1.5 lg:flex">
                  <span className={cx("truncate text-[12px]", on ? "font-semibold text-fg" : "font-medium text-fg-2 group-hover:text-fg")}>
                    {STAGE_SHORT[s.key] ?? s.label}
                  </span>
                  {current && <span aria-hidden title="Current stage" className="size-1.5 shrink-0 rounded-full bg-accent" />}
                </span>
                <span className={cx("hidden truncate text-[11.5px] lg:block", l.word)}>
                  {word}
                  {openText(s)}
                </span>
              </Link>
            </li>
          );
        })}
      </ol>
      {focus && (
        <p className="mt-2 flex min-w-0 items-center gap-1.5 text-[12.5px] lg:hidden">
          <span className="shrink-0 text-fg-3 tabular">
            {done} of {claim.stages.length} done ·
          </span>
          <span className="truncate font-medium text-fg">{STAGE_SHORT[focus.key] ?? focus.label}</span>
          <span className={cx("shrink-0", look(focus).word)}>
            · {stageWord(focus)}
            {openText(focus)}
          </span>
        </p>
      )}
    </nav>
  );
}
