import { Link, useNavigate } from "react-router";
import { CloudHail, CloudLightning, Droplets, Flame, Hammer, House, Inbox, KeyRound, Snowflake, Wind, Bug, ChevronRight } from "lucide-react";
import type { ClaimCard } from "../types";
import { ago, date, money, titleCase } from "../format";
import { vars } from "./motion";
import { cx, Empty, Tooltip } from "./ui";

export const STAGE_ORDER = ["intake", "initial_review", "coverage", "adjuster", "estimate", "financials", "settlement", "closure"];
export const STAGE_LABEL: Record<string, string> = {
  intake: "Intake",
  initial_review: "Initial Review",
  coverage: "Policy & Coverage",
  adjuster: "Adjuster Findings",
  estimate: "Estimate Analysis",
  financials: "Invoices & Financials",
  settlement: "Settlement & Approval",
  closure: "Closure",
};
/** For tight spots: a phone's action bar. */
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

const LOSS_ICONS: [RegExp, typeof Droplets, string][] = [
  [/water|flood|pipe|plumb/i, Droplets, "text-sky-600 bg-sky-50"],
  [/fire|smoke/i, Flame, "text-orange-600 bg-orange-50"],
  [/hail/i, CloudHail, "text-indigo-600 bg-indigo-50"],
  [/wind|storm|hurricane|tornado/i, Wind, "text-teal-600 bg-teal-50"],
  [/lightning/i, CloudLightning, "text-violet-600 bg-violet-50"],
  [/theft|burglar/i, KeyRound, "text-slate-700 bg-slate-100"],
  [/vandal/i, Hammer, "text-rose-600 bg-rose-50"],
  [/freez|ice/i, Snowflake, "text-cyan-600 bg-cyan-50"],
  [/mold|mould/i, Bug, "text-lime-700 bg-lime-50"],
];

export function LossType({ value, compact }: { value: string | null; compact?: boolean }) {
  if (!value) return <span className="text-fg-3">—</span>;
  const hit = LOSS_ICONS.find(([re]) => re.test(value));
  const Icon = hit?.[1] ?? House;
  const label = titleCase(value);
  return (
    <span className="inline-flex items-center gap-2" title={compact ? label : undefined}>
      <span className={cx("grid size-6 shrink-0 place-items-center rounded-md", hit?.[2] ?? "bg-surface-3 text-fg-3")}>
        <Icon className="size-3.5" aria-hidden />
      </span>
      {compact ? <span className="sr-only">{label}</span> : <span className="text-fg-2">{label}</span>}
    </span>
  );
}

const DONE = new Set(["settled", "closed"]);
/** Statuses that say more than the stage name does (shown in its place, in amber). */
const SPECIAL = new Set(["pending_information", "on_hold", "pending_approval"]);
export const isOpenClaim = (c: Pick<ClaimCard, "status">) => !DONE.has(c.status);

/** Where the claim is, in words: the stage, or a status that says more (Pending information, On hold, Settled). */
export function stageText(c: Pick<ClaimCard, "status" | "status_label" | "current_stage">): { text: string; special: boolean } {
  if (DONE.has(c.status) || SPECIAL.has(c.status)) return { text: c.status_label, special: SPECIAL.has(c.status) };
  return { text: STAGE_LABEL[c.current_stage ?? "intake"] ?? "Intake", special: false };
}

/** 8-segment progress through the claim stages, with where the claim is in words. */
export function StageMini({ c }: { c: Pick<ClaimCard, "status" | "status_label" | "current_stage"> }) {
  const done = DONE.has(c.status);
  const at = done ? STAGE_ORDER.length : Math.max(0, STAGE_ORDER.indexOf(c.current_stage ?? "intake"));
  const t = stageText(c);
  return (
    <div className="min-w-[128px]" title={done ? "All stages complete" : `Stage ${at + 1} of 8: ${STAGE_LABEL[c.current_stage ?? "intake"]}`}>
      <div className="flex gap-0.5" aria-hidden>
        {STAGE_ORDER.map((s, i) => (
          <span key={s} className={cx("h-1 flex-1 rounded-full", i < at ? "bg-ok/60" : i === at ? "bg-accent" : "bg-line-2")} />
        ))}
      </div>
      <div className={cx("mt-1.5 truncate text-[12px]", t.special ? "font-medium text-warn" : "text-fg-2")}>{t.text}</div>
    </div>
  );
}

/** What an open claim waits on: open exceptions first, then AI items for a person to check. */
export function needsOf(c: ClaimCard): { tone: "danger" | "warn"; short: string; long: string } | null {
  if (!isOpenClaim(c) || (!c.open_exceptions && !c.items_to_review)) return null;
  const e = c.open_exceptions;
  const r = c.items_to_review;
  const parts = [e ? `${e} open exception${e === 1 ? "" : "s"}` : "", r ? `${r} AI item${r === 1 ? "" : "s"} to check` : ""].filter(Boolean);
  return {
    tone: e ? "danger" : "warn",
    short: e ? `${e} exception${e === 1 ? "" : "s"}` : `${r} to check`,
    long: parts.join(" and "),
  };
}

/** A dot and a few words; the full count on hover. Nothing for a claim that needs no one. */
export function NeedsYou({ c }: { c: ClaimCard }) {
  const n = needsOf(c);
  if (!n) return <span className="text-[12px] text-fg-3">—</span>;
  return (
    <Tooltip tip={n.long}>
      <span tabIndex={0} className="inline-flex items-center gap-1.5 rounded text-[12.5px] font-medium whitespace-nowrap text-fg focus-visible:outline-2 focus-visible:outline-accent">
        <span aria-hidden className={cx("size-2 rounded-full", n.tone === "danger" ? "bg-danger" : "bg-warn")} />
        {n.short}
        <span className="sr-only">: {n.long}</span>
      </span>
    </Tooltip>
  );
}

/** Kept for older screens: the open exceptions and AI items as two small chips. */
export function AttentionChips({ c }: { c: ClaimCard }) {
  if (!c.open_exceptions && !c.items_to_review) return <span className="text-xs text-fg-3">Clear</span>;
  return (
    <span className="inline-flex flex-wrap gap-1">
      {c.open_exceptions > 0 && (
        <span className="rounded-md bg-danger-soft px-1.5 py-0.5 text-xs font-medium text-danger" title="Open exceptions">
          {c.open_exceptions} exception{c.open_exceptions === 1 ? "" : "s"}
        </span>
      )}
      {c.items_to_review > 0 && (
        <span className="rounded-md bg-warn-soft px-1.5 py-0.5 text-xs font-medium text-warn" title="AI items awaiting review">
          {c.items_to_review} to review
        </span>
      )}
    </span>
  );
}

function ClaimId({ c }: { c: ClaimCard }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <Link to={`/claims/${c.id}`} className="mono-id font-medium text-accent hover:underline">
        {c.id}
      </Link>
      {c.priority === "high" && (
        <span title="High priority" className="inline-block size-1.5 rounded-full bg-danger">
          <span className="sr-only">High priority</span>
        </span>
      )}
    </span>
  );
}

/** The claims list: claim, insured, stage, needs you, amount, updated (compact: claim, insured, stage, amount).
 * Below 640 px each claim is a card instead of a row. */
export function ClaimTable({ claims, compact, emptyText }: { claims: ClaimCard[]; compact?: boolean; emptyText?: string }) {
  const nav = useNavigate();
  if (!claims.length)
    return (
      <Empty icon={<Inbox />} title={emptyText ?? "No claims match"}>
        Try a different search or clear the filters.
      </Empty>
    );
  return (
    <>
      <ul className="divide-y divide-line sm:hidden">
        {claims.map((c, i) => {
          const t = stageText(c);
          return (
            <li key={c.id} className="reveal" style={vars({ "--i": Math.min(i, 8) })}>
              <Link to={`/claims/${c.id}`} className="flex items-center gap-3 px-4 py-3 active:bg-surface-2">
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="mono-id font-medium text-accent">{c.id}</span>
                    <span className="num text-[13.5px] font-semibold text-fg">{money(c.reported_amount)}</span>
                  </div>
                  <div className="mt-0.5 truncate text-[13px] font-medium text-fg">{c.insured_name ?? "Insured not recorded"}</div>
                  <div className="mt-1 flex items-center justify-between gap-3 text-[12px]">
                    <span className={cx("truncate", t.special ? "font-medium text-warn" : "text-fg-3")}>{t.text}</span>
                    {!compact && needsOf(c) && <NeedsYou c={c} />}
                  </div>
                </div>
                <ChevronRight className="size-4 shrink-0 text-fg-3" aria-hidden />
              </Link>
            </li>
          );
        })}
      </ul>
      <div className="hidden overflow-x-auto sm:block">
        <table className="tbl tbl-hover">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Insured</th>
              <th>Stage</th>
              {!compact && <th>Needs you</th>}
              <th className="text-right">Amount</th>
              {!compact && <th className="text-right">Updated</th>}
            </tr>
          </thead>
          <tbody>
            {claims.map((c) => (
              <tr
                key={c.id}
                className="cursor-pointer"
                onClick={(e) => {
                  if ((e.target as HTMLElement).closest("a,button,input")) return;
                  nav(`/claims/${c.id}`);
                }}
              >
                <td className="align-middle">
                  <ClaimId c={c} />
                </td>
                {/* max-width sits on the inner div: table cells ignore it, so truncation would never kick in */}
                <td className="align-middle">
                  <div className={cx("flex items-center gap-2.5", compact ? "max-w-[13rem]" : "max-w-[18rem]")}>
                    <LossType value={c.loss_type} compact />
                    <div className="min-w-0">
                      <div className="truncate font-medium text-fg">{c.insured_name ?? "—"}</div>
                      {!compact && (
                        <div className="truncate text-[12px] text-fg-3">
                          {titleCase(c.loss_type) || "Loss"} · {date(c.loss_date)}
                        </div>
                      )}
                    </div>
                  </div>
                </td>
                <td className="align-middle">
                  <StageMini c={c} />
                </td>
                {!compact && (
                  <td className="align-middle">
                    <NeedsYou c={c} />
                  </td>
                )}
                <td className="text-right align-middle font-medium whitespace-nowrap text-fg tabular">{money(c.reported_amount)}</td>
                {!compact && <td className="text-right align-middle text-[12px] whitespace-nowrap text-fg-3">{ago(c.updated_at)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
