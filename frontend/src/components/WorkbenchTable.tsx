import { Link, useNavigate } from "react-router";
import { ChevronRight } from "lucide-react";
import type { QueueKey, WbRow } from "../types/workbench";
import { ago, date, money, titleCase } from "../format";
import { LossType } from "./ClaimTable";
import { vars } from "./motion";
import { Button, cx, Pill } from "./ui";

/* Workbench table (PRD v2.1 §6.3): the minimal identifying strip plus what each queue adds. Below 640 px each claim is a card. */

const DISP_TONE: Record<string, "green" | "amber" | "red" | "slate"> = {
  eligible: "green",
  needs_review: "amber",
  ineligible_candidate: "red",
  ineligible_confirmed: "red",
  on_hold: "slate",
  processing_failed: "red",
};

function Counts({ r }: { r: WbRow }) {
  if (!r.flags && !r.reviews) return <span className="text-[12px] text-fg-3">None open</span>;
  return (
    <span className="inline-flex flex-wrap gap-1">
      {r.flags > 0 && (
        <span className="rounded-md bg-danger-soft px-1.5 py-0.5 text-xs font-medium text-danger">
          {r.flags} flag{r.flags === 1 ? "" : "s"}
        </span>
      )}
      {r.reviews > 0 && <span className="rounded-md bg-warn-soft px-1.5 py-0.5 text-xs font-medium text-warn">{r.reviews} to review</span>}
    </span>
  );
}

function Due({ r }: { r: WbRow }) {
  if (!r.due) return <span className="text-fg-3">—</span>;
  return (
    <span className={cx("whitespace-nowrap", r.overdue ? "font-medium text-danger" : "text-fg-2")} title={r.overdue ? "Past the review turnaround" : undefined}>
      {date(r.due)}
      {r.overdue && <span className="ml-1 text-[11px]">overdue</span>}
    </span>
  );
}

function ActionLink({ r, onRetry, busy }: { r: WbRow; onRetry?: (url: string) => void; busy?: boolean }) {
  const retry = r.issue?.retry;
  if (retry && onRetry)
    return (
      <Button size="sm" variant="secondary" disabled={busy} onClick={() => onRetry(retry.url)}>
        Retry
      </Button>
    );
  const na = r.next_action;
  if (!na) return null;
  const to = `/claims/${r.claim_id}${na.route ? `/${na.route}` : ""}`;
  return (
    <Link to={to} className="inline-flex items-center gap-1 text-[12.5px] font-medium whitespace-nowrap text-accent hover:underline">
      {na.label}
      <ChevronRight className="size-3.5" aria-hidden />
    </Link>
  );
}

function WbClaim({ r }: { r: WbRow }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <Link to={`/claims/${r.claim_id}`} className="mono-id font-medium text-accent hover:underline">
        {r.claim_id}
      </Link>
      {r.priority === "high" && <span title="High priority" className="inline-block size-1.5 rounded-full bg-danger" />}
      {r.reopened && <span className="rounded bg-surface-3 px-1 text-[10.5px] font-medium text-fg-3">Reopened</span>}
    </span>
  );
}

const REASON_COL: Partial<Record<QueueKey, string>> = {
  needs_review: "Reason",
  processing_issues: "Issue",
  ineligible_hold: "Reason",
  my_queue: "Action required",
};

export function WorkbenchTable({ rows, queue, onRetry, retrying }: { rows: WbRow[]; queue: QueueKey; onRetry?: (url: string) => void; retrying?: boolean }) {
  const nav = useNavigate();
  const reasonCol = REASON_COL[queue];
  const open = queue === "proceeding" || queue === "my_queue" || queue === "all";
  const key = (r: WbRow, i: number) => `${r.claim_id}-${i}`;
  return (
    <>
      <ul className="divide-y divide-line sm:hidden">
        {rows.map((r, i) => (
          <li key={key(r, i)} className="reveal px-4 py-3" style={vars({ "--i": Math.min(i, 8) })}>
            <div className="flex items-baseline justify-between gap-3">
              <WbClaim r={r} />
              <span className="num text-[13.5px] font-semibold text-fg">{money(r.amount)}</span>
            </div>
            <div className="mt-0.5 truncate text-[13px] font-medium text-fg">{r.insured_name ?? "Insured not recorded"}</div>
            <div className="mt-0.5 truncate text-[12px] text-fg-3">
              {titleCase(r.loss_type) || "Loss"} · {date(r.loss_date)} · {r.stage_label}
            </div>
            {r.reason && (
              <div className="mt-1.5 text-[12.5px] text-fg-2">
                {r.reason}
                {r.more ? ` (+${r.more} more)` : ""}
              </div>
            )}
            <div className="mt-2 flex items-center justify-between gap-3">
              <Counts r={r} />
              <ActionLink r={r} onRetry={onRetry} busy={retrying} />
            </div>
          </li>
        ))}
      </ul>
      <div className="hidden overflow-x-auto sm:block">
        <table className="tbl tbl-hover">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Insured</th>
              <th>{reasonCol ?? "Stage"}</th>
              {queue === "needs_review" && (
                <>
                  <th>Field</th>
                  <th>Owner</th>
                  <th>Due</th>
                </>
              )}
              {queue === "ineligible_hold" && <th>Disposition</th>}
              {queue === "processing_issues" && <th>When</th>}
              {open && <th>Open items</th>}
              {queue === "proceeding" && <th>Owner</th>}
              <th className="text-right">Amount</th>
              <th className="text-right">{queue === "processing_issues" ? "Retry" : "Next action"}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr
                key={key(r, i)}
                className="cursor-pointer"
                onClick={(e) => {
                  if ((e.target as HTMLElement).closest("a,button,input")) return;
                  nav(`/claims/${r.claim_id}`);
                }}
              >
                <td className="align-middle">
                  <WbClaim r={r} />
                </td>
                <td className="align-middle">
                  <div className="flex max-w-[16rem] items-center gap-2.5">
                    <LossType value={r.loss_type} compact />
                    <div className="min-w-0">
                      <div className="truncate font-medium text-fg">{r.insured_name ?? "—"}</div>
                      <div className="truncate text-[12px] text-fg-3">
                        {titleCase(r.loss_type) || "Loss"} · {date(r.loss_date)}
                      </div>
                    </div>
                  </div>
                </td>
                <td className="align-middle">
                  {reasonCol ? (
                    <div className="max-w-[22rem] min-w-[10rem]">
                      <div className="text-[13px] text-fg">{r.reason}</div>
                      {r.more ? <div className="text-[11.5px] text-fg-3">+{r.more} more open</div> : null}
                      {r.issue?.filename && <div className="truncate text-[11.5px] text-fg-3">{r.issue.filename}</div>}
                    </div>
                  ) : (
                    <div className="min-w-[120px]">
                      <div className="truncate text-[12.5px] text-fg-2">{r.stage_label}</div>
                      {r.disposition && (
                        <Pill tone={DISP_TONE[r.disposition] ?? "slate"} className="mt-1">
                          {r.disposition_label}
                        </Pill>
                      )}
                    </div>
                  )}
                </td>
                {queue === "needs_review" && (
                  <>
                    <td className="align-middle text-[12.5px] text-fg-2">{r.field}</td>
                    <td className="align-middle text-[12.5px] text-fg-2">{r.review_owner ?? "Unassigned"}</td>
                    <td className="align-middle text-[12.5px]">
                      <Due r={r} />
                    </td>
                  </>
                )}
                {queue === "ineligible_hold" && (
                  <td className="align-middle">
                    <Pill tone={DISP_TONE[r.disposition ?? "on_hold"] ?? "slate"}>{r.disposition_label ?? "On Hold"}</Pill>
                    {r.hold_until && <div className="mt-1 text-[11.5px] text-fg-3">Review by {date(r.hold_until)}</div>}
                  </td>
                )}
                {queue === "processing_issues" && <td className="align-middle text-[12px] whitespace-nowrap text-fg-3">{ago(r.issue?.at ?? r.updated_at)}</td>}
                {open && (
                  <td className="align-middle">
                    <Counts r={r} />
                  </td>
                )}
                {queue === "proceeding" && <td className="align-middle text-[12.5px] text-fg-2">{r.owner ?? "Unassigned"}</td>}
                <td className="text-right align-middle font-medium whitespace-nowrap text-fg tabular">{money(r.amount)}</td>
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
