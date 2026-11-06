import { Link, useNavigate } from "react-router";
import { CloudHail, CloudLightning, Droplets, Flame, Hammer, House, Inbox, KeyRound, Snowflake, Wind, Bug } from "lucide-react";
import type { ClaimCard } from "../types";
import { ago, date, money, titleCase } from "../format";
import { cx, Empty, Pill } from "./ui";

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
  if (!value) return <span className="text-slate-400">—</span>;
  const hit = LOSS_ICONS.find(([re]) => re.test(value));
  const Icon = hit?.[1] ?? House;
  const label = titleCase(value);
  return (
    <span className="inline-flex items-center gap-2">
      <span className={cx("grid size-6 shrink-0 place-items-center rounded-md", hit?.[2] ?? "bg-slate-100 text-slate-500")}>
        <Icon className="size-3.5" />
      </span>
      {!compact && <span className="text-slate-700">{label}</span>}
    </span>
  );
}

/** 8-segment progress through the claim stages. */
export function StageMini({ current, status }: { current: string | null; status: string }) {
  const done = status === "settled" || status === "closed";
  const at = done ? STAGE_ORDER.length : Math.max(0, STAGE_ORDER.indexOf(current ?? "intake"));
  return (
    <div className="min-w-[132px]" title={done ? "All stages complete" : `Stage ${at + 1} of 8: ${STAGE_LABEL[current ?? "intake"]}`}>
      <div className="flex gap-0.5">
        {STAGE_ORDER.map((s, i) => (
          <span
            key={s}
            className={cx("h-1.5 flex-1 rounded-full", i < at ? "bg-emerald-400" : i === at ? "bg-brand-500" : "bg-slate-200")}
          />
        ))}
      </div>
      <div className="mt-1 truncate text-xs text-slate-500">{done ? "Complete" : STAGE_LABEL[current ?? "intake"]}</div>
    </div>
  );
}

export function AttentionChips({ c }: { c: ClaimCard }) {
  if (!c.open_exceptions && !c.items_to_review) return <span className="text-xs text-slate-400">Clear</span>;
  return (
    <span className="inline-flex flex-wrap gap-1">
      {c.open_exceptions > 0 && (
        <span className="rounded-md bg-red-50 px-1.5 py-0.5 text-xs font-medium text-red-700 ring-1 ring-red-600/15" title="Open exceptions">
          {c.open_exceptions} exception{c.open_exceptions === 1 ? "" : "s"}
        </span>
      )}
      {c.items_to_review > 0 && (
        <span className="rounded-md bg-amber-50 px-1.5 py-0.5 text-xs font-medium text-amber-800 ring-1 ring-amber-600/20" title="AI items awaiting review">
          {c.items_to_review} to review
        </span>
      )}
    </span>
  );
}

export function ClaimTable({ claims, compact, emptyText }: { claims: ClaimCard[]; compact?: boolean; emptyText?: string }) {
  const nav = useNavigate();
  if (!claims.length)
    return (
      <Empty icon={<Inbox className="size-6" />} title={emptyText ?? "No claims match"}>
        Try a different search or clear the filters.
      </Empty>
    );
  return (
    <div className="overflow-x-auto">
      <table className="tbl tbl-hover">
        <thead>
          <tr>
            <th>Claim ID</th>
            <th>Insured</th>
            {compact ? (
              <th>Loss</th>
            ) : (
              <>
                <th>Loss type</th>
                <th>Loss date</th>
              </>
            )}
            <th className="text-right">Claim amount</th>
            {!compact && <th>Stage</th>}
            {!compact && <th>Attention</th>}
            <th>Status</th>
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
              <td className="whitespace-nowrap">
                <Link to={`/claims/${c.id}`} className="font-display font-semibold text-brand-600 hover:text-brand-700 hover:underline">
                  {c.id}
                </Link>
                {c.priority === "high" && (
                  <span title="High priority" className="ml-1.5 inline-block size-1.5 rounded-full bg-red-500 align-middle" />
                )}
              </td>
              {/* max-width sits on the inner div: table cells ignore it, so truncation would never kick in */}
              <td>
                <div className={`truncate font-medium text-slate-800 ${compact ? "max-w-[11rem]" : "max-w-[16rem]"}`}>
                  {c.insured_name ?? "—"}
                </div>
                {!compact && c.property_address && <div className="max-w-[16rem] truncate text-xs text-slate-500">{c.property_address}</div>}
              </td>
              {compact ? (
                <td className="whitespace-nowrap">
                  <LossType value={c.loss_type} />
                  <div className="mt-0.5 text-xs text-slate-500 tabular">{date(c.loss_date)}</div>
                </td>
              ) : (
                <>
                  <td className="whitespace-nowrap">
                    <LossType value={c.loss_type} />
                  </td>
                  <td className="whitespace-nowrap text-slate-600 tabular">{date(c.loss_date)}</td>
                </>
              )}
              <td className="text-right font-medium whitespace-nowrap text-slate-900 tabular">{money(c.reported_amount)}</td>
              {!compact && (
                <td>
                  <StageMini current={c.current_stage} status={c.status} />
                </td>
              )}
              {!compact && (
                <td>
                  <AttentionChips c={c} />
                </td>
              )}
              <td>
                <Pill status={c.status} dot>
                  {c.status_label}
                </Pill>
              </td>
              {!compact && <td className="text-right text-xs whitespace-nowrap text-slate-500">{ago(c.updated_at)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
