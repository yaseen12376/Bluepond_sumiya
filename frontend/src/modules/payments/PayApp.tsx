/**
 * Payments module, pay applications (payapp-v1, PAY_APPS; moved here in modules-v2, 6 Dec 2026): a G702/G703 pay
 * application read by trade category, and invoice lines that net to zero. The server sends these fields only when
 * PAY_APPS is on, so with the switch (or the Payments module) off nothing here shows.
 */
import { BadgeCheck, Info } from "lucide-react";
import type { InvoiceT, Ref } from "../../types";
import { money, plural } from "../../format";
import { SourceButton } from "../../components/Evidence";
import { Amt } from "../../components/finance";
import { cx } from "../../components/ui";

export type CorrectionT = { rows: number[]; descriptions: (string | null)[]; amounts: (string | null)[]; net: string; refs: Ref[] };
export type PayCategoryT = {
  row: number;
  description: string | null;
  status: "match" | "over";
  how: "category" | "category_amount";
  billed: string;
  category: string;
  allowed: string;
  page: number;
  difference: string;
  estimate_refs: Ref[];
  billed_refs: Ref[];
};
export type PaySummaryLineT = {
  key: string;
  description: string;
  billed: string | null;
  allowed: string | null;
  label: string | null;
  page: number | null;
  status: "match" | "over" | "unable";
  billed_refs: Ref[];
  estimate_refs: Ref[];
};
export type PayAppT = {
  recap_page: number | null;
  categories: PayCategoryT[];
  matched: number;
  over: number;
  unmatched: { row: number; description: string | null; billed: string | null }[];
  summary_lines: PaySummaryLineT[];
  g702_checks: { label: string; computed: string | null; printed: string | null; ok: boolean; refs: Ref[] }[];
  contract_vs_rcv: { contract_sum: string; rcv: string; rcv_page: number; ok: boolean; refs: Ref[] } | null;
};
export type InvoicePayT = InvoiceT & { pay_app?: PayAppT | null; corrections?: CorrectionT[] };

/** payapp-v1: what the checks made of a pay application (by trade category) and of lines that net to zero, each with
 * its source. Shown only when the server sends it (PAY_APPS on). */
export function PayAppNote({ inv }: { inv: InvoicePayT }) {
  const pay = inv.pay_app ?? null;
  const corr = inv.corrections ?? [];
  if (!pay && !corr.length) return null;
  const cats = pay ? pay.categories.length + pay.unmatched.length : 0;
  const summ = pay?.summary_lines ?? [];
  const summOk = summ.filter((s) => s.status === "match");
  const g702Bad = pay?.g702_checks.filter((c) => !c.ok) ?? [];
  const cv = pay?.contract_vs_rcv ?? null;
  return (
    <div className="mx-5 mt-3 space-y-2">
      {pay && (
        <div className="rounded-xl bg-surface-2 px-4 py-3 text-[13px] text-fg-2 shadow-[0_0_0_1px_var(--bd)]">
          <div className="flex items-center gap-2 font-semibold text-fg">
            <BadgeCheck className="size-4 text-emerald-600" /> AIA pay application, billed by trade category
          </div>
          <ul className="mt-1.5 space-y-1 pl-6 text-[12.5px]">
            <li className="flex flex-wrap items-center gap-x-2">
              <span>
                <b className="text-fg">
                  {pay.matched} of {cats}
                </b>{" "}
                categories match the estimate's Recap by Category{pay.recap_page ? ` (page ${pay.recap_page})` : ""}
                {pay.over ? `; ${pay.over} billed above it` : ""}
                {pay.unmatched.length ? `; ${plural(pay.unmatched.length, "line")} checked line by line` : ""}.
              </span>
              {pay.categories.length > 0 && (
                <SourceButton refs={pay.categories.flatMap((c) => c.estimate_refs).slice(0, 24)} title="Recap by Category" label="Recap" />
              )}
            </li>
            {summ.length > 0 && (
              <li className="flex flex-wrap items-center gap-x-2">
                <span>
                  {summOk.length === summ.length
                    ? `${summ.map((s) => s.description).join(", ")} match the estimate's summary`
                    : `${summOk.length} of ${summ.length} O&P and tax lines match the estimate's summary`}
                  {summ[0]?.page ? ` (page ${summ[0].page})` : ""}.
                </span>
                <SourceButton refs={summ.flatMap((s) => s.estimate_refs)} title="Estimate summary" label="Summary" />
              </li>
            )}
            {cv && (
              <li className="flex flex-wrap items-center gap-x-2">
                <span>
                  Original contract sum <Amt v={cv.contract_sum} strong /> {cv.ok ? "equals" : "differs from"} the estimate's replacement cost value{" "}
                  {cv.ok ? "" : <Amt v={cv.rcv} strong />}.
                </span>
                <SourceButton refs={cv.refs} title="Contract sum and RCV" value={money(cv.contract_sum, true)} />
              </li>
            )}
            <li className={cx(g702Bad.length ? "text-amber-700" : "")}>
              {g702Bad.length
                ? `${plural(g702Bad.length, "line")} of the application ${g702Bad.length === 1 ? "does" : "do"} not add up: ${g702Bad.map((c) => c.label.split(" = ")[0].toLowerCase()).join(", ")}.`
                : `The application's lines add up (${plural(pay.g702_checks.length, "check")}).`}
            </li>
          </ul>
        </div>
      )}
      {corr.map((c) => (
        <div key={c.rows.join("-")} className="flex flex-wrap items-start gap-2.5 rounded-xl bg-surface-2 px-4 py-3 text-[13px] text-fg-2 shadow-[0_0_0_1px_var(--bd)]">
          <Info className="mt-0.5 size-4 shrink-0 text-slate-500" />
          <span className="min-w-0 flex-1">
            <b className="text-fg">
              Lines {c.rows[0]}–{c.rows[c.rows.length - 1]} net to {money(c.net, true)}
            </b>
            : a billing correction ({c.descriptions.map((d, i) => `${d ?? "?"} ${money(c.amounts[i], true)}`).join(" · ")}). Together they bill nothing, so none
            of them is counted as a charge or as leakage.
          </span>
          <SourceButton refs={c.refs} documentId={inv.document_id} title={`Lines ${c.rows.join(", ")}`} value={money(c.net, true)} />
        </div>
      ))}
    </div>
  );
}
