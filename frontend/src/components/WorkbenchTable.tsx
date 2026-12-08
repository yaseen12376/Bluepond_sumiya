import { Link, useNavigate } from "react-router";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronRight, RotateCw } from "lucide-react";
import type { QueueKey, WbRow } from "../types/workbench";
import { ago, date, money } from "../format";
import { LossType } from "./ClaimTable";
import { vars } from "./motion";
import { AUDIT_WORD, AuditStatusChip } from "./AuditStatus";
import { Button, cx, Pill, StatusText, statusTone, type Tone, type VerdictTone } from "./ui";

/* Workbench table (PRD v2.1 §6.3) in the client's reference layout (all pages, 5 Dec 2026): Claim, Insured, Date of loss,
 * Stage and Status read left to right like the reference, then what this queue adds (the reason a claim waits, its issue
 * or its open items), the amount and the next step. Status is a dot and a word, never a filled chip; colour only where
 * something waits (amber) or failed (red). Below 640 px each claim is a card. */

/** Where the claim stands, in a word: the queue's own word inside a queue, else read from the row. */
function standing(r: WbRow, queue: QueueKey): { tone: VerdictTone; word: string; status?: string } {
  if (r.issue || queue === "processing_issues") return { tone: "danger", word: "Processing failed" };
  if (queue === "ineligible_hold" || r.disposition === "on_hold" || r.disposition?.startsWith("ineligible"))
    return { tone: "warn", word: r.disposition_label ?? "On hold" };
  if (queue === "needs_review") return { tone: "warn", word: "Needs review" };
  if (queue === "proceeding") return { tone: "ok", word: "Proceeding" };
  if (r.reviews > 0 || r.flags > 0) return { tone: "warn", word: "Needs review" };
  return { tone: statusTone(r.status), word: r.status_label, status: r.status };
}

function Standing({ r, queue }: { r: WbRow; queue: QueueKey }) {
  const s = standing(r, queue);
  return (
    <StatusText tone={s.tone} status={s.status}>
      {s.word}
    </StatusText>
  );
}

/** What is open on the claim, in words: flags in red, items to review in amber. */
function OpenItems({ r }: { r: WbRow }) {
  if (!r.flags && !r.reviews) return <span className="text-[12.5px] text-fg-3">None open</span>;
  return (
    <span className="text-[12.5px] whitespace-nowrap">
      {r.flags > 0 && (
        <span className="font-medium text-danger">
          {r.flags} flag{r.flags === 1 ? "" : "s"}
        </span>
      )}
      {r.flags > 0 && r.reviews > 0 && <span className="text-fg-3"> · </span>}
      {r.reviews > 0 && <span className="font-medium text-warn">{r.reviews} to review</span>}
    </span>
  );
}

/** The queue's own column: why the claim waits, its technical issue, or its open items. */
function Detail({ r, queue }: { r: WbRow; queue: QueueKey }) {
  if (queue === "processing_issues")
    return (
      <div className="max-w-[22rem] min-w-[12rem]">
        <div className="line-clamp-2 text-[13px] text-pretty text-fg">{r.reason ?? r.issue?.error}</div>
        <div className="truncate text-[11.5px] text-fg-3">
          {[r.issue?.filename, ago(r.issue?.at ?? r.updated_at)].filter(Boolean).join(" · ")}
        </div>
      </div>
    );
  if (queue === "all" || queue === "proceeding")
    return (
      <div className="min-w-[8rem]">
        <OpenItems r={r} />
        {queue === "proceeding" && <div className="truncate text-[11.5px] text-fg-3">{r.owner ?? "Unassigned"}</div>}
      </div>
    );
  const sub =
    queue === "ineligible_hold"
      ? r.hold_until && `Review by ${date(r.hold_until)}`
      : [r.field, r.review_owner ?? (queue === "needs_review" ? "Unassigned" : null)].filter(Boolean).join(" · ");
  return (
    <div className="max-w-[19rem] min-w-[12rem]">
      <div className="line-clamp-2 text-[13px] text-pretty text-fg" title={r.reason}>
        {r.reason}
        {r.more ? <span className="text-fg-3"> · +{r.more} more</span> : null}
      </div>
      {(sub || r.due) && (
        <div className="truncate text-[11.5px] text-fg-3">
          {sub}
          {r.due && (
            <span className={cx(r.overdue && "font-medium text-danger")} title={r.overdue ? "Past the review turnaround" : undefined}>
              {sub ? " · " : ""}
              {r.overdue ? `Overdue since ${date(r.due)}` : `Due ${date(r.due)}`}
            </span>
          )}
        </div>
      )}
    </div>
  );
}

function ActionLink({ r, onRetry, busy }: { r: WbRow; onRetry?: (url: string) => void; busy?: boolean }) {
  const retry = r.issue?.retry;
  if (retry && onRetry)
    return (
      <Button size="sm" variant="secondary" disabled={busy} onClick={() => onRetry(retry.url)}>
        <RotateCw className={cx("size-3.5", busy && "animate-spin")} aria-hidden /> Retry
      </Button>
    );
  const na = r.next_action;
  if (!na) return <ChevronRight className="ml-auto size-4 text-fg-3 transition-transform group-hover:translate-x-0.5" aria-hidden />;
  const to = `/claims/${r.claim_id}${na.route ? `/${na.route}` : ""}`;
  return (
    <Link to={to} className="ml-auto inline-flex max-w-[9.5rem] items-center justify-end gap-1 text-right text-[12.5px] leading-[17px] font-medium text-fg-2 hover:text-fg">
      <span className="text-balance">{na.label}</span>
      <ChevronRight className="size-3.5 shrink-0 transition-transform group-hover:translate-x-0.5" aria-hidden />
    </Link>
  );
}

function WbClaim({ r }: { r: WbRow }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <Link to={`/claims/${r.claim_id}`} className="mono-id font-semibold text-accent underline decoration-accent/30 underline-offset-[3px] hover:decoration-accent">
        {r.claim_id}
      </Link>
      {r.priority === "high" && <span title="High priority" className="inline-block size-1.5 rounded-full bg-danger" />}
      {r.reopened && <span className="rounded bg-surface-3 px-1 text-[10.5px] font-medium text-fg-3">Reopened</span>}
    </span>
  );
}

const DETAIL_COL: Record<QueueKey, string> = {
  needs_review: "Reason",
  ineligible_hold: "Reason",
  processing_issues: "Issue",
  my_queue: "Action required",
  proceeding: "Open items",
  all: "Open items",
};

// a queue whose claims all stand the same way says so in its title; the Status column shows only where they differ
const MIXED = new Set<QueueKey>(["all", "my_queue", "ineligible_hold"]);

export function WorkbenchTable({ rows, queue, onRetry, retrying }: { rows: WbRow[]; queue: QueueKey; onRetry?: (url: string) => void; retrying?: boolean }) {
  const nav = useNavigate();
  const mixed = MIXED.has(queue);
  const key = (r: WbRow, i: number) => `${r.claim_id}-${i}`;
  return (
    <>
      <ul className="divide-y divide-line sm:hidden">
        {rows.map((r, i) => (
          <li key={key(r, i)} className="reveal px-4 py-3.5" style={vars({ "--i": Math.min(i, 8) })}>
            <div className="flex items-baseline justify-between gap-3">
              <WbClaim r={r} />
              <span className="num text-[13.5px] font-semibold text-fg">{money(r.amount)}</span>
            </div>
            <div className="mt-0.5 truncate text-[13.5px] font-medium text-fg">{r.insured_name ?? "Insured not recorded"}</div>
            <div className="mt-0.5 truncate text-[12px] text-fg-3">
              Loss {date(r.loss_date)} · {r.stage_label}
            </div>
            <div className="mt-2">
              <Detail r={r} queue={queue} />
            </div>
            <div className="mt-2.5 flex items-center justify-between gap-3">
              <Standing r={r} queue={queue} />
              <ActionLink r={r} onRetry={onRetry} busy={retrying} />
            </div>
          </li>
        ))}
      </ul>
      <div className="hidden overflow-x-auto sm:block">
        <table className="tbl tbl-hover tbl-wb">
          <thead>
            <tr>
              <th>Claim number</th>
              <th>Insured</th>
              <th className="hidden 2xl:table-cell">Date of loss</th>
              <th>Audit stage</th>
              {mixed && <th>Status</th>}
              <th>{DETAIL_COL[queue]}</th>
              <th className="text-right">Amount</th>
              <th className="text-right">
                <span className="sr-only">{queue === "processing_issues" ? "Retry" : "Next step"}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr
                key={key(r, i)}
                className="group cursor-pointer"
                onClick={(e) => {
                  if ((e.target as HTMLElement).closest("a,button,input")) return;
                  nav(`/claims/${r.claim_id}`);
                }}
              >
                <td className="align-middle">
                  <WbClaim r={r} />
                </td>
                <td className="align-middle">
                  <div className="flex max-w-[12rem] items-center gap-2.5">
                    <LossType value={r.loss_type} compact />
                    <div className="min-w-0">
                      <div className="truncate font-medium text-fg">{r.insured_name ?? "—"}</div>
                      {/* below 1536 px the date of loss rides under the name instead of a column of its own */}
                      <div className="num truncate text-[11.5px] text-fg-3 2xl:hidden">Loss {date(r.loss_date)}</div>
                    </div>
                  </div>
                </td>
                <td className="num hidden align-middle text-[13px] whitespace-nowrap text-fg-2 2xl:table-cell">{date(r.loss_date)}</td>
                <td className="align-middle text-[13px] whitespace-nowrap text-fg-2">{r.stage_label}</td>
                {mixed && (
                  <td className="align-middle">
                    <Standing r={r} queue={queue} />
                  </td>
                )}
                <td className="align-middle">
                  <Detail r={r} queue={queue} />
                </td>
                <td className="num text-right align-middle font-medium whitespace-nowrap text-fg">{money(r.amount)}</td>
                <td className="text-right align-middle">
                  <ActionLink r={r} onRetry={onRetry} busy={retrying} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/* All claims in the client's prototype columns (7 Dec 2026): Claim Number, Insured Name, Date of Loss, Business Segment,
 * Audit Stage and Claim Status, each sortable, then the row's one action: reprocess a failed claim, a spinner while one
 * is read, else open it. Below 640 px each claim is a card. */

/** A column header that sorts: first click A→Z, then Z→A, then the queue's own order. */
function SortTh({ k, label, sort, onSort, className }: { k: string; label: string; sort?: string; onSort: (s: string | null) => void; className?: string }) {
  const dir = sort === k ? "asc" : sort === `-${k}` ? "desc" : null;
  const Icon = dir === "asc" ? ArrowUp : dir === "desc" ? ArrowDown : ArrowUpDown;
  return (
    <th className={className} aria-sort={dir === "asc" ? "ascending" : dir === "desc" ? "descending" : "none"}>
      <button
        type="button"
        onClick={() => onSort(dir === null ? k : dir === "asc" ? `-${k}` : null)}
        className="inline-flex items-center gap-1 whitespace-nowrap hover:text-fg"
        title={`Sort by ${label}`}
      >
        {label}
        <Icon className={cx("size-3.5", !dir && "opacity-40")} aria-hidden />
      </button>
    </th>
  );
}

/** The prototype's stage chips: Initial Claim Review as "ICR", each stage its own tone. */
const STEP_TONE: Record<string, Tone> = { initial_review: "slate", adjuster: "blue", estimate: "amber", supporting: "slate", settlement: "green" };

function Segment({ v }: { v: WbRow["business_segment"] }) {
  return v ? <Pill tone="indigo">{v}</Pill> : <span className="text-[12.5px] text-fg-3">Not set</span>;
}

function RowAction({ r, onRetry, busy }: { r: WbRow; onRetry?: (url: string) => void; busy?: boolean }) {
  if (r.audit_status === "failed" && r.retry_url && onRetry)
    return (
      <button
        type="button"
        disabled={busy}
        onClick={() => onRetry(r.retry_url!)}
        title="Reprocess claim"
        aria-label={`Reprocess ${r.claim_id}`}
        className="ml-auto grid size-8 place-items-center rounded-lg text-warn hover:bg-surface-2 disabled:opacity-50"
      >
        <RotateCw className={cx("size-4", busy && "animate-spin")} aria-hidden />
      </button>
    );
  if (r.audit_status === "processing")
    return (
      <span title="Documents are being read" className="ml-auto grid size-8 place-items-center text-violet-600 dark:text-violet-300">
        <RotateCw className="size-4 animate-spin [animation-duration:2s]" aria-hidden />
      </span>
    );
  return (
    <Link to={`/claims/${r.claim_id}`} aria-label={`Open ${r.claim_id}`} className="ml-auto grid size-8 place-items-center rounded-lg text-fg-3 hover:bg-surface-2 hover:text-fg">
      <ChevronRight className="size-4 transition-transform group-hover:translate-x-0.5" aria-hidden />
    </Link>
  );
}

export function AllClaimsTable({
  rows,
  sort,
  onSort,
  onRetry,
  retrying,
}: {
  rows: WbRow[];
  sort?: string;
  onSort: (s: string | null) => void;
  onRetry?: (url: string) => void;
  retrying?: boolean;
}) {
  const nav = useNavigate();
  return (
    <>
      <ul className="divide-y divide-line sm:hidden">
        {rows.map((r, i) => (
          <li key={r.claim_id} className="reveal px-4 py-3.5" style={vars({ "--i": Math.min(i, 8) })}>
            <div className="flex items-center justify-between gap-3">
              <WbClaim r={r} />
              <AuditStatusChip status={AUDIT_WORD[r.audit_status]} />
            </div>
            <div className="mt-0.5 truncate text-[13.5px] font-medium text-fg">{r.insured_name ?? "Insured not recorded"}</div>
            <div className="mt-0.5 truncate text-[12px] text-fg-3">
              Date of Loss {date(r.loss_date)} · {r.step_label}
            </div>
            <div className="mt-2 flex items-center justify-between gap-3">
              <Segment v={r.business_segment} />
              <RowAction r={r} onRetry={onRetry} busy={retrying} />
            </div>
          </li>
        ))}
      </ul>
      <div className="hidden overflow-x-auto sm:block">
        <table className="tbl tbl-hover tbl-wb">
          <thead>
            <tr>
              <SortTh k="claim" label="Claim Number" sort={sort} onSort={onSort} />
              <SortTh k="insured" label="Insured Name" sort={sort} onSort={onSort} />
              <SortTh k="dol" label="Date of Loss" sort={sort} onSort={onSort} />
              <SortTh k="segment" label="Business Segment" sort={sort} onSort={onSort} />
              <SortTh k="stage" label="Audit Stage" sort={sort} onSort={onSort} />
              <SortTh k="status" label="Claim Status" sort={sort} onSort={onSort} />
              <th className="text-right">
                <span className="sr-only">Open or reprocess</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr
                key={r.claim_id}
                className="group cursor-pointer"
                onClick={(e) => {
                  if ((e.target as HTMLElement).closest("a,button,input")) return;
                  nav(`/claims/${r.claim_id}`);
                }}
              >
                <td className="align-middle">
                  <WbClaim r={r} />
                </td>
                <td className="align-middle">
                  <div className="flex max-w-[15rem] items-center gap-2.5">
                    <LossType value={r.loss_type} compact />
                    <span className="truncate font-medium text-fg">{r.insured_name ?? "—"}</span>
                  </div>
                </td>
                <td className="num align-middle text-[13px] whitespace-nowrap text-fg-2">{date(r.loss_date)}</td>
                <td className="align-middle">
                  <Segment v={r.business_segment} />
                </td>
                <td className="align-middle">
                  <span title={r.step_label}>
                    <Pill tone={STEP_TONE[r.step] ?? "slate"}>{r.step === "initial_review" ? "ICR" : r.step_label}</Pill>
                  </span>
                </td>
                <td className="align-middle">
                  <AuditStatusChip status={AUDIT_WORD[r.audit_status]} />
                </td>
                <td className="text-right align-middle">
                  <RowAction r={r} onRetry={onRetry} busy={retrying} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
