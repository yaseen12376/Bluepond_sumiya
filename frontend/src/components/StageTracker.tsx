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

function look(s: StageT): { bar: string; live?: boolean } {
  if (s.status === "completed") return { bar: "bg-ok" };
  if (s.status === "waived") return { bar: "bar-waived" };
  if (isWaiting(s)) return { bar: "bg-line-2" };
  if (s.status === "blocked" || s.status === "failed") return { bar: "bg-danger" };
  if (s.status === "needs_review") return { bar: "bg-warn" };
  if (s.status === "in_progress" || s.status === "queued") return { bar: "bg-accent", live: true };
  return { bar: "bg-line-2" };
}

/** What a stage says beside its name (calm review, 2 Dec 2026): a check once signed off, an amber count while items
 *  are open, and a word only where a count cannot speak: failed, blocked, waiting, the AI at work, or a review with
 *  nothing counted. Not started says nothing. */
type Note =
  | { kind: "check"; waived: boolean }
  | { kind: "count"; n: number }
  | { kind: "word"; text: string; tone: string }
  | null;

function noteOf(s: StageT): Note {
  if (DONE.has(s.status)) return { kind: "check", waived: s.status === "waived" };
  if (s.status === "failed") return { kind: "word", text: "Failed", tone: "text-danger" };
  if (isWaiting(s)) return { kind: "word", text: "Waiting", tone: "text-fg-3" };
  if (s.status === "blocked") return { kind: "word", text: "Blocked", tone: "text-danger" };
  if (s.open_items > 0) return { kind: "count", n: s.open_items };
  if (s.status === "in_progress" || s.status === "queued") return { kind: "word", text: "In progress", tone: "text-accent" };
  if (s.status === "needs_review") return { kind: "word", text: "Needs review", tone: "text-warn" };
  return null;
}

/** The note in words, for screen readers and the hover title. */
function spoken(s: StageT, n: Note): string {
  const said =
    n?.kind === "check"
      ? n.waived
        ? "Signed off with an override"
        : "Done"
      : n?.kind === "count"
        ? `${n.n} open`
        : n?.kind === "word"
          ? n.text
          : stageWord(s);
  const tally = !DONE.has(s.status) && s.total_items ? `, ${s.decided_items ?? 0} of ${s.total_items} decided` : "";
  return said + tally;
}

/** The note as the cell shows it: the count as a small amber pill, the check in green (muted when waived). */
function Mark({ n }: { n: Note }) {
  if (!n) return null;
  if (n.kind === "check") return <Check aria-hidden strokeWidth={2.5} className={cx("size-3.5 shrink-0", n.waived ? "text-fg-3" : "text-ok")} />;
  if (n.kind === "count")
    return (
      <span aria-hidden className="num shrink-0 rounded-full bg-warn-soft px-1.5 text-[11px] leading-[17px] font-semibold text-warn">
        {n.n}
      </span>
    );
  return (
    <span aria-hidden className={cx("shrink-0 text-[11.5px]", n.tone)}>
      {n.text}
    </span>
  );
}

/**
 * The claim's stages as one slim bar: a segment per stage in its state's colour; a click opens the stage. Wide
 * screens name every segment with its note on the same line (the note drops under a name that leaves it no room);
 * narrower ones name the stage you are on (else the claim's current stage) under the bar. The count is the server's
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
  const focusNote = focus ? noteOf(focus) : null;
  const done = claim.stages.filter((s) => DONE.has(s.status)).length;
  return (
    <nav aria-label="Claim stages">
      <ol className="grid gap-1 sm:gap-1.5" style={{ gridTemplateColumns: `repeat(${claim.stages.length || 1}, minmax(0, 1fr))` }}>
        {claim.stages.map((s, i) => {
          const l = look(s);
          const n = noteOf(s);
          const on = here?.key === s.key;
          const current = claim.current_stage === s.key && !DONE.has(s.status);
          const said = spoken(s, n);
          return (
            <li key={s.key} className="min-w-0">
              <Link
                to={hrefOf(s)}
                aria-current={on ? "page" : current ? "step" : undefined}
                aria-label={`${s.label}: ${said}`}
                title={[s.note, said].filter(Boolean).join(" · ")}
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
                <span className="mt-2 hidden min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 lg:flex">
                  <span
                    className={cx(
                      "max-w-full min-w-0 truncate text-[12px]",
                      on ? "font-semibold text-fg" : "font-medium text-fg-2 group-hover:text-fg",
                    )}
                  >
                    {stageShort(s.key)}
                  </span>
                  {current && <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-accent" />}
                  <Mark n={n} />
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
          <span className="truncate font-medium text-fg">{stageShort(focus.key)}</span>
          {focusNote && (
            <span
              className={cx(
                "flex shrink-0 items-center gap-1",
                focusNote.kind === "count" ? "font-medium text-warn" : focusNote.kind === "word" ? focusNote.tone : "text-fg-3",
              )}
            >
              <span aria-hidden className="text-fg-3">
                ·
              </span>
              {focusNote.kind === "check" && <Check aria-hidden strokeWidth={2.5} className={cx("size-3.5", focusNote.waived ? "text-fg-3" : "text-ok")} />}
              {focusNote.kind === "count" ? `${focusNote.n} open` : focusNote.kind === "word" ? focusNote.text : focusNote.waived ? "Waived" : "Done"}
            </span>
          )}
        </p>
      )}
    </nav>
  );
}
