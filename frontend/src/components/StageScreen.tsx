import type { ReactNode } from "react";
import { CircleCheck } from "lucide-react";
import { prefersReducedMotion, vars } from "./motion";
import type { StageT } from "../types";
import { ChecklistHead, VerifiedChecks } from "./StageChecks";
import { cx, Disclosure, Figures, StatusText } from "./ui";

/* One stage of a claim, laid out the same way on every stage page (v2, "show what matters, with proof"):
 *   the stage and its answer in one line → Needs you (open items only) → at most four figures → All details (today's
 *   tables and tabs, folded) → the sign-off bar.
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
  needsTitle = "Flagged findings",
  checks,
}: {
  /** Claim pages (5 Dec 2026): the stage's rules checks. Its header counts the checks passed beside the open and decided
   *  items, and the passed ones fold under the list as "N verified checks". */
  checks?: { claimId: string; stage?: StageT };
  /** Calm review (1 Dec 2026): the stage's review list (components/reviewlist). With it, the figures come first, under
   *  the title, and "Needs you" is a heading over the list's own group cards; `needs` (if any) is a card above it. */
  list?: ReactNode;
  /** The server's count for this stage (the tracker and the sign-off bar read the same). */
  progress?: { open: number; decided: number; total: number } | null;
  /** The list's heading ("Problems, biggest first" over a guided list). */
  needsTitle?: ReactNode;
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
  /** Anything that must sit above Needs you (a hero, a lock notice). */
  before?: ReactNode;
  /** Shown right after Needs you, before the figures (the settlement's approval chain). */
  after?: ReactNode;
  bar?: ReactNode;
}) {
  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <h2 className="text-[19px] leading-tight font-semibold tracking-[-0.015em] text-fg">{title}</h2>
            {status && <StatusText status={status} />}
          </div>
          {lead && <p className="mt-1 max-w-[86ch] text-[14.5px] leading-snug text-pretty text-fg-2">{lead}</p>}
        </div>
        {aside && <div className="flex flex-wrap items-center gap-2">{aside}</div>}
      </header>

      {list !== undefined && figures && <Figures cols={figureCols}>{figures}</Figures>}

      {before}

      {list !== undefined ? (
        <section aria-labelledby="needs-you" className="space-y-3">
          {needsCount > 0 ? (
            <ChecklistHead
              title={needsTitle}
              open={progress?.open ?? needsCount}
              decided={progress?.decided ?? 0}
              passed={checks?.stage?.checks?.pass ?? 0}
            />
          ) : allClear === null ? null : (
            <p className="reveal flex items-center gap-2 rounded-xl bg-surface px-4 py-3 text-[13.5px] text-fg-2 shadow-[var(--shadow-card)]">
              <CircleCheck className="size-4 shrink-0 text-ok" aria-hidden /> <span className="min-w-0">{allClear ?? "Nothing here needs you."}</span>
            </p>
          )}
          {needs && <div className="card reveal divide-y divide-line overflow-hidden [&>ul]:divide-y [&>ul]:divide-line">{needs}</div>}
          {list}
          {checks && <VerifiedChecks claimId={checks.claimId} stage={checks.stage} />}
        </section>
      ) : needsCount > 0 ? (
        <section aria-labelledby="needs-you" className="card reveal overflow-hidden">
          <header className="flex items-baseline gap-2 border-b border-line px-5 py-3 sm:px-6">
            <h3 id="needs-you" className="text-[14px] font-semibold text-fg">
              Needs you
            </h3>
            <span className="num text-[12.5px] text-fg-3">{needsCount}</span>
          </header>
          <div className="divide-y divide-line [&>ul]:divide-y [&>ul]:divide-line">{needs}</div>
        </section>
      ) : allClear === null ? null : (
        <p className="reveal flex items-center gap-2 rounded-xl bg-surface px-4 py-3 text-[13.5px] text-fg-2 shadow-[var(--shadow-card)]">
          <CircleCheck className="size-4 shrink-0 text-ok" aria-hidden /> <span className="min-w-0">{allClear ?? "Nothing here needs you."}</span>
        </p>
      )}

      {after}

      {list === undefined && figures && <Figures cols={figureCols}>{figures}</Figures>}

      {details && (
        <div id="all-details" className="scroll-mt-4 border-t border-line pt-1">
          <Disclosure plain title="All details" summary={detailsSummary} open={detailsOpen} onOpenChange={onDetailsOpen}>
            <div className="space-y-4 pt-2">{details}</div>
          </Disclosure>
        </div>
      )}

      {bar}
    </div>
  );
}
