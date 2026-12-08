import type { ReactNode } from "react";
import { CircleCheck, ClipboardCheck, FileText, TriangleAlert } from "lucide-react";
import { prefersReducedMotion, vars } from "./motion";
import type { StageT } from "../types";
import { ChecklistHead, VerifiedChecks } from "./StageChecks";
import { cx, Disclosure, Figures, StatusText } from "./ui";

/* One stage of a claim, laid out the same way on every stage page (v2, "show what matters, with proof"; the client's
 * "Claim Audit System" prototype, 7 Dec 2026):
 *   the stage's overview strip ("Estimate Report Overview": its answer in one line) → its figures → one review card:
 *   "Flagged Findings (n)" (the items a person decides) and "Verified Checks (n)" (passed, folded) → All details
 *   (today's tables and tabs, folded) → the sign-off bar.
 * A passed check is one line, not a card; model names, versions and timings live in the details. */

/** A figure's value as "12 / 14", the total set quieter. */
export function OutOf({ n, of }: { n: number; of: number }) {
  return (
    <>
      {n}
      <span className="text-[17px] font-medium text-fg-3"> / {of}</span>
    </>
  );
}

export type NeedTone = "danger" | "warn" | "accent" | "neutral";
const MARK: Record<NeedTone, string> = { danger: "bg-danger", warn: "bg-warn", accent: "bg-accent", neutral: "bg-fg-3" };

/** One open item: what it is, why, its proof, and what you can do about it, in one row. */
export function NeedRow({
  tone = "warn",
  title,
  detail,
  proof,
  meta,
  actions,
  children,
  i = 0,
}: {
  tone?: NeedTone;
  title: ReactNode;
  detail?: ReactNode;
  proof?: ReactNode;
  meta?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  i?: number;
}) {
  return (
    <li className="reveal px-5 py-3.5 sm:px-6" style={vars({ "--i": Math.min(i, 10) })}>
      <div className="flex flex-wrap items-start gap-x-4 gap-y-2">
        <span aria-hidden className={cx("mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px]", MARK[tone])} />
        <div className="min-w-0 flex-1 basis-[260px]">
          <div className="text-[14px] leading-snug font-medium text-fg">{title}</div>
          {detail && <div className="mt-0.5 text-[13px] leading-snug text-fg-2">{detail}</div>}
          {(proof || meta) && (
            <div className="mt-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12px] text-fg-3">
              {proof}
              {meta}
            </div>
          )}
        </div>
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children && <div className="mt-3 sm:pl-[23px]">{children}</div>}
    </li>
  );
}

/** A group inside Needs you ("3 fields to check"), for items better shown as one table than as rows. */
export function NeedBlock({ title, count, actions, children, i = 0 }: { title: ReactNode; count?: number; actions?: ReactNode; children: ReactNode; i?: number }) {
  return (
    <div className="need-block reveal" style={vars({ "--i": Math.min(i, 10) })}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 px-5 pt-3.5 pb-2 sm:px-6">
        <span aria-hidden className="size-[7px] shrink-0 rotate-45 rounded-[1.5px] bg-warn" />
        <span className="ml-1.5 text-[14px] font-medium text-fg">{title}</span>
        {count !== undefined && <span className="num text-[12.5px] text-fg-3">{count}</span>}
        {actions && <span className="ml-auto">{actions}</span>}
      </div>
      {children}
    </div>
  );
}

/** Bring the folded details into view once they are open (a figure or a "see all" link opens them). */
export function scrollToDetails() {
  requestAnimationFrame(() =>
    document.getElementById("all-details")?.scrollIntoView({ behavior: prefersReducedMotion() ? "auto" : "smooth", block: "start" }),
  );
}

export function StageScreen({
  title,
  status,
  lead,
  aside,
  needs,
  needsCount,
  allClear,
  figures,
  figureCols = 4,
  details,
  detailsSummary,
  detailsOpen,
  onDetailsOpen,
  before,
  after,
  bar,
  list,
  progress,
  needsTitle = "Flagged Findings",
  reviewTitle,
  checks,
  views,
  replace,
}: {
  /** The stage's own views under the overview strip (the prototype's "Rule Checks | Review" on the Estimate Report). */
  views?: ReactNode;
  /** When set, shown instead of everything between the overview strip and the bar (another view of the stage). */
  replace?: ReactNode;
  /** Claim pages (5 Dec 2026): the stage's rules checks. The review card counts them beside the open and decided items,
   *  and the passed ones fold under the findings as "Verified Checks (n)". */
  checks?: { claimId: string; stage?: StageT };
  /** Calm review (1 Dec 2026): the stage's review list (components/reviewlist), inside "Flagged Findings"; `needs` (if
   *  any) is a card above it. */
  list?: ReactNode;
  /** The server's count for this stage (the tracker and the sign-off bar read the same). */
  progress?: { open: number; decided: number; total: number } | null;
  /** The findings box's heading (the prototype's "Flagged Findings"); its count follows. */
  needsTitle?: ReactNode;
  /** The review card's heading ("Initial Claim Review", "Adjuster Report – Review"); default: none, the box alone. */
  reviewTitle?: ReactNode;
  /** The overview strip's title (the prototype's "Claim Overview", "Estimate Report Overview"). */
  title: ReactNode;
  status?: string | null;
  /** The stage's answer in one line, with the decision it needs. */
  lead?: ReactNode;
  aside?: ReactNode;
  /** Open items only (NeedRow / NeedBlock); shown when needsCount > 0. */
  needs?: ReactNode;
  needsCount: number;
  /** The one line shown when nothing is open ("Nothing needs you here · 12 checks passed"); null shows nothing (a signed-off stage). */
  allClear?: ReactNode;
  /** At most four <Figure>s. */
  figures?: ReactNode;
  figureCols?: 3 | 4;
  /** Today's tables and tabs, folded. */
  details?: ReactNode;
  detailsSummary?: ReactNode;
  detailsOpen?: boolean;
  onDetailsOpen?: (open: boolean) => void;
  /** Anything that must sit above the review card (a hero, a lock notice). */
  before?: ReactNode;
  /** Shown right after the review card (the settlement's approval chain). */
  after?: ReactNode;
  bar?: ReactNode;
}) {
  const open = progress?.open ?? needsCount;
  const decided = progress?.decided ?? 0;
  const passed = checks?.stage?.checks?.pass ?? 0;
  const flagged = Math.max(open + decided, needsCount);
  const allChecks = flagged + passed;
  return (
    <div className="space-y-4">
      {/* the overview strip (the prototype's "… Overview"): the stage, its answer, and what you can do here */}
      <header className="reveal flex flex-wrap items-stretch gap-x-4 gap-y-2.5 rounded-[14px] bg-surface-2 px-4 py-3 shadow-[inset_0_0_0_1px_var(--bd)]">
        <div className="flex min-w-[12rem] items-center gap-2.5 sm:border-r sm:border-line sm:pr-4">
          <FileText className="size-6 shrink-0 text-accent" strokeWidth={1.7} aria-hidden />
          <h2 className="text-[17px] leading-tight font-semibold tracking-[-0.015em] text-fg">{title}</h2>
          {status && <StatusText status={status} />}
        </div>
        {lead && <p className="min-w-0 flex-1 basis-[22rem] self-center text-[14px] leading-snug text-pretty text-fg-2">{lead}</p>}
        {aside && <div className="flex flex-wrap items-center gap-2 self-center">{aside}</div>}
      </header>

      {views}

      {replace ?? (
        <>
          {figures && <Figures cols={figureCols}>{figures}</Figures>}

          {before}

          <section aria-labelledby="needs-you" className="card reveal space-y-3 p-3 sm:p-4">
            {reviewTitle && (
              <h2 className="flex flex-wrap items-center gap-2.5 px-1 pt-0.5 text-[18px] leading-tight font-semibold tracking-[-0.015em] text-fg">
                <ClipboardCheck className="size-5 shrink-0 text-accent" strokeWidth={1.8} aria-hidden />
                {reviewTitle}
                {allChecks > 0 && (
                  <span className="num rounded-full bg-accent-soft px-2.5 py-0.5 text-[12.5px] font-semibold text-accent">{allChecks} Checks</span>
                )}
              </h2>
            )}
            {flagged > 0 ? (
              <div className="space-y-2.5 rounded-xl bg-danger-soft/50 p-2 shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--rd)_18%,transparent)] sm:p-2.5">
                <ChecklistHead title={<FlaggedTitle title={needsTitle} n={flagged} />} open={open} decided={decided} passed={passed} />
                {needs && <div className="card reveal divide-y divide-line overflow-hidden [&>ul]:divide-y [&>ul]:divide-line">{needs}</div>}
                {list}
              </div>
            ) : allClear === null ? null : (
              <p className="reveal flex items-center gap-2 rounded-xl bg-surface-2 px-4 py-3 text-[13.5px] text-fg-2">
                <CircleCheck className="size-4 shrink-0 text-ok" aria-hidden /> <span className="min-w-0">{allClear ?? "Nothing here needs you."}</span>
              </p>
            )}
            {flagged === 0 && list}
            {checks && <VerifiedChecks claimId={checks.claimId} stage={checks.stage} />}
          </section>

          {after}

          {details && (
            <div id="all-details" className="scroll-mt-4 border-t border-line pt-1">
              <Disclosure plain title="All details" summary={detailsSummary} open={detailsOpen} onOpenChange={onDetailsOpen}>
                <div className="space-y-4 pt-2">{details}</div>
              </Disclosure>
            </div>
          )}
        </>
      )}

      {bar}
    </div>
  );
}

/** "⚠ Flagged Findings (3)": the prototype's heading for the items a person decides. */
function FlaggedTitle({ title, n }: { title: ReactNode; n: number }) {
  return (
    <span className="flex items-center gap-2">
      <TriangleAlert className="size-[18px] shrink-0 text-danger" strokeWidth={2} aria-hidden />
      <span>
        {title} <span className="num">({n})</span>
      </span>
    </span>
  );
}
