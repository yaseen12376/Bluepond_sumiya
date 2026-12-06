import { Link, useLocation } from "react-router";
import { Check } from "lucide-react";
import type { ClaimDetail, StageT } from "../types";
import { titleCase } from "../format";
import { stageRoute, stageShort } from "../stages";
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

/** Gate stages (settlement) report "blocked" while earlier stages are open: that is a wait, not a fault. */
export const isWaiting = (s: Pick<StageT, "status" | "note">) => s.status === "blocked" && (s.note ?? "").startsWith("Waiting for");

/** Status word for a stage, with gate waits shown calmly instead of as errors. */
export const stageWord = (s: StageT) => (isWaiting(s) ? "Waiting" : (SHORT[s.status] ?? titleCase(s.status)));

/** How a step looks and what it says under its name (claim pages, 5 Dec 2026). Colour only where something is wrong
 *  or waits for a person: a fault in red, items to decide in amber, the AI at work in the accent; done is ink. */
type Look = "done" | "waived" | "fault" | "open" | "busy" | "idle";
function lookOf(s: StageT): { look: Look; note: string } {
  if (s.status === "completed") return { look: "done", note: "Done" };
  if (s.status === "waived") return { look: "waived", note: "Signed off" };
  if (s.status === "failed") return { look: "fault", note: "Failed" };
  if (isWaiting(s)) return { look: "idle", note: "Waiting" };
  if (s.status === "blocked") return { look: "fault", note: "Blocked" };
  if (s.open_items > 0) return { look: "open", note: `${s.open_items} to decide` };
  if (s.status === "in_progress" || s.status === "queued") return { look: "busy", note: "In progress" };
  if (s.status === "needs_review") return { look: "open", note: "Needs review" };
  return { look: "idle", note: "Not started" };
}

const NOTE: Record<Look, string> = {
  done: "text-fg-3",
  waived: "text-fg-3",
  fault: "font-medium text-danger",
  open: "font-medium text-warn",
  busy: "text-accent",
  idle: "text-fg-3",
};

/** The note in words, for screen readers and the hover title. */
function spoken(s: StageT, note: string): string {
  const tally = !DONE.has(s.status) && s.total_items ? `, ${s.decided_items ?? 0} of ${s.total_items} decided` : "";
  return note + tally;
}

/** The step's marker: its number, or a check once it is signed off. */
function Marker({ look, n, on }: { look: Look; n: number; on: boolean }) {
  return (
    <span
      aria-hidden
      className={cx(
        "num grid size-[22px] shrink-0 place-items-center rounded-full text-[11px] font-semibold transition-[box-shadow,background-color,color] duration-200",
        look === "done"
          ? "bg-fg text-surface"
          : look === "waived"
            ? "text-fg-3 shadow-[inset_0_0_0_1px_var(--bd2)]"
            : look === "fault"
              ? "bg-danger-soft text-danger shadow-[inset_0_0_0_1.5px_currentColor]"
              : look === "open"
                ? "bg-warn-soft text-warn shadow-[inset_0_0_0_1.5px_currentColor]"
                : look === "busy"
                  ? "text-accent shadow-[inset_0_0_0_1.5px_currentColor]"
                  : cx("text-fg-3 shadow-[inset_0_0_0_1px_var(--bd2)]", on && "text-fg shadow-[inset_0_0_0_1.5px_var(--tx)]"),
        on && look !== "done" && "ring-4 ring-surface-3",
        on && look === "done" && "ring-4 ring-line",
      )}
    >
      {look === "done" || look === "waived" ? <Check className="size-3" strokeWidth={3} /> : n}
    </span>
  );
}

/**
 * The claim's stages as a labelled stepper (claim pages, 5 Dec 2026, after the reference board): a numbered marker per
 * stage on one hairline, its name, and under it what it holds ("3 to decide", "Done", "Not started"). The stage you
 * are on is underlined in ink, flush with the bottom of the header. A click opens the stage. Narrow screens keep the
 * markers and name the stage you are on (else the claim's current stage) under them. The count is the server's
 * open_items, the same number the stage page and its sign-off bar read.
 */
export function StageTracker({ claim }: { claim: ClaimDetail }) {
  const loc = useLocation();
  const path = decodeURIComponent(loc.pathname);
  const hrefOf = (s: StageT) => `/claims/${claim.id}/${stageRoute(s.key)}`;
  // intake's page is Documents (its sub-pages light it up too)
  const isHere = (s: StageT) => path === hrefOf(s) || (s.key === "intake" && path.startsWith(`/claims/${claim.id}/documents`));
  const here = claim.stages.find(isHere);
  const focus = here ?? claim.stages.find((s) => s.key === claim.current_stage);
  const focusLook = focus ? lookOf(focus) : null;
  const done = claim.stages.filter((s) => DONE.has(s.status)).length;
  const last = claim.stages.length - 1;
  return (
    <nav aria-label="Claim stages">
      <ol className="hidden lg:grid" style={{ gridTemplateColumns: `repeat(${claim.stages.length || 1}, minmax(0, 1fr))` }}>
        {claim.stages.map((s, i) => {
          const { look, note } = lookOf(s);
          const on = here?.key === s.key;
          const current = claim.current_stage === s.key && !DONE.has(s.status);
          const said = spoken(s, note);
          return (
            <li key={s.key} className="min-w-0">
              <Link
                to={hrefOf(s)}
                aria-current={on ? "page" : current ? "step" : undefined}
                aria-label={`${s.label}: ${said}`}
                title={[s.note, said].filter(Boolean).join(" · ")}
                className="group relative flex flex-col gap-2.5 pt-3.5 pb-3 outline-none focus-visible:after:absolute focus-visible:after:inset-x-0 focus-visible:after:inset-y-1 focus-visible:after:rounded-md focus-visible:after:outline-2 focus-visible:after:outline-accent"
              >
                <span className="flex items-center gap-2">
                  <Marker look={look} n={i + 1} on={on} />
                  {i < last && (
                    <span aria-hidden className="relative h-px flex-1 overflow-hidden bg-line-2">
                      {DONE.has(s.status) && <span className="anim-grow-x absolute inset-0 bg-fg/60" style={vars({ "--i": i })} />}
                    </span>
                  )}
                </span>
                <span className="min-w-0 pr-3">
                  <span
                    className={cx(
                      "block truncate text-[13px] leading-5 tracking-[-0.005em] transition-colors",
                      on ? "font-semibold text-fg" : "font-medium text-fg-2 group-hover:text-fg",
                    )}
                  >
                    {stageShort(s.key)}
                  </span>
                  <span className={cx("num block truncate text-[12px] leading-[18px]", NOTE[look])}>{note}</span>
                </span>
                {on && <span aria-hidden className="anim-fade absolute right-3 bottom-0 left-0 h-[2px] rounded-full bg-fg" />}
              </Link>
            </li>
          );
        })}
      </ol>

      <div className="py-3 lg:hidden">
        <ol className="flex items-center">
          {claim.stages.map((s, i) => {
            const { look, note } = lookOf(s);
            const on = here?.key === s.key;
            return (
              <li key={s.key} className={cx("flex items-center", i < last && "flex-1")}>
                <Link
                  to={hrefOf(s)}
                  aria-current={on ? "page" : undefined}
                  aria-label={`${s.label}: ${spoken(s, note)}`}
                  className="-m-2 rounded-full p-2 focus-visible:outline-2 focus-visible:outline-accent"
                >
                  <Marker look={look} n={i + 1} on={on} />
                </Link>
                {i < last && <span aria-hidden className={cx("mx-1 h-px flex-1", DONE.has(s.status) ? "bg-fg/60" : "bg-line-2")} />}
              </li>
            );
          })}
        </ol>
        {focus && focusLook && (
          <p className="mt-2.5 flex min-w-0 items-center gap-1.5 text-[12.5px]">
            <span className="shrink-0 text-fg-3 tabular">
              {done} of {claim.stages.length} done ·
            </span>
            <span className="truncate font-medium text-fg">{stageShort(focus.key)}</span>
            <span aria-hidden className="text-fg-3">
              ·
            </span>
            <span className={cx("shrink-0", NOTE[focusLook.look])}>{focusLook.note}</span>
          </p>
        )}
      </div>
    </nav>
  );
}
