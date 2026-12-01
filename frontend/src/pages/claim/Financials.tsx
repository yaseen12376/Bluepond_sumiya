import { useMemo, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Banknote,
  BadgeCheck,
  ChevronDown,
  CircleCheck,
  CircleX,
  Copy,
  FileText,
  GitCompareArrows,
  HandCoins,
  Receipt,
  Sigma,
} from "lucide-react";
import { api } from "../../api";
import type { FinFlagT, FinancialsViewT, InvoiceT, LeakGroupT, PaymentEvidenceT, ReconRowT } from "../../types";
import { CompareDrawer, PrintedMark } from "../../components/Compare";
import { date, money, plural, todayIso } from "../../format";
import { useRefreshClaim } from "../../hooks";
import { SourceButton } from "../../components/Evidence";
import { FindingActions, FindingList, isOpenFinding } from "../../components/review";
import { isDone, StageBar, useCanStage } from "../../components/StageControls";
import { NeedRow, scrollToDetails, StageScreen } from "../../components/StageScreen";
import { Amt, FLAG, FlagChip, ReadMethod } from "../../components/finance";
import { Donut, vars } from "../../components/motion";
import {
  Amount,
  btnClass,
  Button,
  cx,
  Empty,
  ErrorBox,
  errText,
  Field,
  Figure,
  Modal,
  Pill,
  Skeleton,
  Tabs,
  toast,
  type Tone,
} from "../../components/ui";
import { useClaim } from "./ClaimLayout";

type Tab = "invoices" | "recon" | "summary" | "leakage" | "payments";
const TABS: Tab[] = ["invoices", "recon", "summary", "leakage", "payments"];
const TOTAL = { short: "Total mismatch", label: "Invoice total", tone: "red" as Tone, color: "#ef4444", icon: Sigma };
const qty = (v: string | null | undefined) => (v === null || v === undefined ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }));
/** A deduction in accounting brackets, e.g. ($25,000.00). Display only. */
const less = (v: string | null | undefined) => (v === null || v === undefined ? "—" : /^-?0*(\.0*)?$/.test(v) ? money("0", true) : `(${money(v, true)})`);
const open = (f: { finding: { status: string } | null }) => isOpenFinding(f.finding?.status ?? "open");

const INVOICE_STATUS: Record<InvoiceT["status"] | "pending", { label: string; tone: Tone }> = {
  pending: { label: "Pending reconciliation", tone: "slate" },
  matched: { label: "Matches estimate", tone: "green" },
  variance: { label: "Variances", tone: "amber" },
  duplicate: { label: "Possible duplicate", tone: "sky" },
  total_mismatch: { label: "Total does not add up", tone: "red" },
  unread: { label: "Not read yet", tone: "slate" },
};

const RECON: Record<ReconRowT["status"] | "pending", { label: string; tone: Tone }> = {
  pending: { label: "Pending estimate", tone: "slate" },
  match: { label: "Matches", tone: "green" },
  variance: { label: "Variance", tone: "amber" },
  not_in_estimate: { label: "Not in estimate", tone: "red" },
  separate_scope: { label: "Separate scope", tone: "slate" },
  duplicate: { label: "Duplicate", tone: "sky" },
};

/* ---------- financial summary ---------- */

function SummaryRow({
  label,
  sub,
  value,
  refs,
  documentId,
  strong,
  tone,
  i,
}: {
  label: string;
  sub?: ReactNode;
  value: string;
  refs?: FinancialsViewT["summary"]["estimate"]["refs"];
  documentId?: string | null;
  strong?: boolean;
  tone?: "less" | "net";
  i: number;
}) {
  return (
    <li
      className={cx(
        "reveal flex items-center gap-3 px-5 py-3",
        tone === "net" && "border-t border-line-2 bg-surface-2 py-3.5",
      )}
      style={vars({ "--i": i })}
    >
      <div className="min-w-0 flex-1">
        <div className={cx("text-[13.5px]", strong ? "font-semibold text-fg" : "text-fg-2")}>{label}</div>
        {sub && <div className="mt-0.5 text-xs text-pretty text-fg-3">{sub}</div>}
      </div>
      <span className={cx("num whitespace-nowrap", tone === "net" ? "text-lg font-semibold text-fg" : tone === "less" ? "text-fg-2" : "font-semibold text-fg")}>
        {value}
      </span>
      <span className="w-12 shrink-0 text-right">{refs && refs.length > 0 && <SourceButton refs={refs} documentId={documentId} title={label} value={value} />}</span>
    </li>
  );
}

function Summary({ v, claimId, onTab }: { v: FinancialsViewT; claimId: string; onTab: (t: Tab) => void }) {
  const s = v.summary;
  const st = s.settlement;
  const pendingPay = v.payment_evidence.filter((p) => p.status === "unverified");
  const [active, setActive] = useState<string | null>(null);
  const segs = v.leakage.by_category
    .filter((c) => c.counts.open > 0)
    .map((c) => ({ key: c.category, label: c.label, value: Number(c.under_review), color: FLAG[c.category as keyof typeof FLAG]?.color ?? "#94a3b8" }));
  const pct = s.invoiced.under_review_pct_of_rcv;
  const shown = active ? v.leakage.by_category.find((c) => c.category === active) : null;
  return (
    <div className="grid gap-5 p-5 lg:grid-cols-12 *:min-w-0">
      <section className="lg:col-span-7">
        <h3 className="font-semibold text-fg">Financial summary</h3>
        <p className="mt-0.5 text-xs text-slate-500">Live figures from the estimate, policy and verified payments. Open variances are never deducted.</p>
        <ul className="mt-3 overflow-hidden rounded-xl bg-surface shadow-[0_0_0_1px_var(--bd)] [&>li+li:not(:last-child)]:border-t [&>li+li:not(:last-child)]:border-line">
          <SummaryRow
            i={0}
            label="Total estimate (RCV)"
            sub={`Estimate ${s.estimate.label ?? "—"} · ${s.estimate.basis.toLowerCase()}`}
            value={money(s.estimate.rcv, true)}
            refs={s.estimate.refs}
            documentId={s.estimate.document_id}
            strong
          />
          <SummaryRow
            i={1}
            label="Total invoiced amount"
            sub={`${s.invoiced.count} invoice${s.invoiced.count === 1 ? "" : "s"} · ${money(s.invoiced.under_review, true)} under review`}
            value={money(s.invoiced.submitted, true)}
          />
          <SummaryRow i={2} label="Deductible" sub="Applied once, from the policy declarations" value={less(st.deductible)} tone="less" />
          <SummaryRow i={3} label="Depreciation held back" sub="Recoverable: released when repairs are completed and documented" value={less(st.recoverable_depreciation_held)} tone="less" />
          <SummaryRow
            i={4}
            label="Prior payments"
            sub={
              pendingPay.length ? (
                <span className="text-amber-700">
                  {pendingPay.map((p) => `${p.payment_ref ?? p.filename} (${money(p.amount, true)})`).join(", ")} on file, not verified, so not deducted.{" "}
                  <button type="button" className="link" onClick={() => onTab("payments")}>
                    Verify
                  </button>
                </span>
              ) : (
                "Verified payments already made on this claim"
              )
            }
            value={less(st.prior_payments)}
            tone="less"
          />
          <SummaryRow i={5} label="Confirmed estimate adjustments" sub="Estimate variances a reviewer confirmed" value={less(st.adjustments)} tone="less" />
          <SummaryRow i={6} label="Net settlement consideration" sub="Before approval. The settlement screen holds the full derivation." value={money(st.net, true)} tone="net" strong />
        </ul>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
          <span>How this was found: demo methodology, pending carrier approval · rule set {v.rule_version}. Amounts are exact; nothing is rounded in the browser.</span>
          <Link to={`/claims/${claimId}/settlement`} className="link inline-flex items-center gap-1">
            Open settlement &amp; approval <ArrowRight className="size-3.5" />
          </Link>
        </div>
      </section>

      <section className="lg:col-span-5">
        <h3 className="font-semibold text-fg">Potential leakage</h3>
        <p className="mt-0.5 text-xs text-slate-500">Invoice amounts above the estimate. Not savings until a reviewer confirms them.</p>
        <div className="@container mt-3 rounded-xl bg-surface shadow-[0_0_0_1px_var(--bd)] p-5">
          {segs.length ? (
            <div className="flex flex-col items-center gap-5 @[34rem]:flex-row">
              <Donut segs={segs} size={176} stroke={22} active={active} onActive={setActive}>
                <div className="text-center">
                  <div className="num text-[22px] leading-none font-semibold text-ink">{money(shown ? shown.under_review : v.leakage.total.under_review)}</div>
                  <div className="mt-1 text-[11px] text-slate-500">{shown ? shown.label : pct ? `${pct}% of RCV` : "under review"}</div>
                </div>
              </Donut>
              <ul className="w-full min-w-0 flex-1 space-y-2">
                {v.leakage.by_category.map((c, i) => (
                  <li key={c.category} className="reveal" style={vars({ "--i": i })}>
                    <button
                      type="button"
                      onMouseEnter={() => setActive(c.category)}
                      onMouseLeave={() => setActive(null)}
                      onFocus={() => setActive(c.category)}
                      onBlur={() => setActive(null)}
                      onClick={() => onTab("leakage")}
                      className={cx("flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-left text-[13px] transition-colors", active === c.category ? "bg-slate-50" : "hover:bg-slate-50")}
                    >
                      <span className="size-2.5 shrink-0 rounded-full" style={{ background: FLAG[c.category as keyof typeof FLAG]?.color ?? "#94a3b8" }} />
                      <span className="min-w-0 flex-1 truncate text-slate-700">{c.label}</span>
                      <Amt v={c.under_review} strong />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="flex items-center gap-3 py-4 text-sm text-slate-600">
              <CircleCheck className="size-5 text-emerald-600" /> No open invoice variances.
            </div>
          )}
          <dl className="mt-5 grid grid-cols-2 gap-x-4 gap-y-3 border-t border-line pt-4 text-[13px]">
            {(
              [
                ["Submitted", s.invoiced.submitted, "text-ink"],
                ["Under review", s.invoiced.under_review, "text-amber-700"],
                ["Confirmed leakage", s.invoiced.confirmed_leakage, "text-ink"],
                ["Accepted", s.invoiced.accepted, "text-emerald-700"],
                ["Paid", s.invoiced.paid, "text-slate-700"],
                ["Dismissed", v.leakage.total.dismissed, "text-slate-500"],
              ] as const
            ).map(([k, val, c]) => (
              <div key={k}>
                <dt className="text-[11px] text-slate-500">{k}</dt>
                <dd className={cx("num mt-0.5 font-semibold", c)}>{money(val, true)}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>
    </div>
  );
}

/* ---------- invoices (master / detail) ---------- */

function Invoices({ v, flags, onShow }: { v: FinancialsViewT; flags: FinFlagT[]; onShow: (f: FinFlagT) => void }) {
  const [sel, setSel] = useState(v.invoices[0]?.document_id ?? "");
  const inv = v.invoices.find((x) => x.document_id === sel) ?? v.invoices[0];
  const byRow = useMemo(() => {
    const m = new Map<string, FinFlagT[]>();
    for (const f of flags) if (f.row !== null) m.set(`${f.document_id}:${f.row}`, [...(m.get(`${f.document_id}:${f.row}`) ?? []), f]);
    return m;
  }, [flags]);
  if (!inv)
    return (
      <Empty icon={<Receipt className="size-6" />} title="No invoices on this claim yet">
        Upload contractor or vendor invoices; each is read line by line and checked against the estimate.
      </Empty>
    );
  const F = new Map(inv.fields.map((f) => [f.name, f]));
  const st = INVOICE_STATUS[inv.status as keyof typeof INVOICE_STATUS];
  return (
    <div className="grid lg:grid-cols-12 *:min-w-0">
      <ul className="space-y-2 border-b border-line p-4 lg:col-span-4 lg:border-r lg:border-b-0">
        {v.invoices.map((x, i) => {
          const on = x.document_id === inv.document_id;
          return (
            <li key={x.document_id} className="reveal" style={vars({ "--i": i })}>
              <button
                type="button"
                onClick={() => setSel(x.document_id)}
                aria-pressed={on}
                className={cx(
                  "press w-full rounded-xl px-3.5 py-3 text-left ring-1 transition-[box-shadow,background-color]",
                  on ? "bg-accent-soft/60 ring-accent/35" : "bg-surface ring-line hover:bg-surface-2",
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="mono-id text-[12.5px] font-semibold text-ink">{x.number ?? x.filename}</span>
                  <Pill tone={INVOICE_STATUS[x.status as keyof typeof INVOICE_STATUS].tone} dot>
                    {INVOICE_STATUS[x.status as keyof typeof INVOICE_STATUS].label}
                  </Pill>
                </div>
                <div className="mt-1 truncate text-[13px] text-slate-600">{x.vendor ?? "Vendor not read"}</div>
                <div className="mt-2 flex items-baseline justify-between gap-2 text-xs text-slate-500">
                  <span>{date(x.date)}</span>
                  <Amt v={x.total} strong className="text-[14px]" />
                </div>
                {x.flags > 0 && (
                  <div className="mt-1.5 text-[11.5px] text-amber-700">
                    {x.flags} flag{x.flags === 1 ? "" : "s"} · {money(x.flag_amount, true)} potential
                  </div>
                )}
              </button>
            </li>
          );
        })}
      </ul>

      <div key={inv.document_id} className="anim-fade min-w-0 lg:col-span-8">
        <div className="flex flex-wrap items-start justify-between gap-3 px-5 pt-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="mono-id text-[15px] font-semibold text-ink">{inv.number ?? inv.filename}</h3>
              <Pill tone={st.tone} dot>
                {st.label}
              </Pill>
            </div>
            <p className="mt-0.5 text-[13px] text-slate-600">
              {inv.vendor ?? "Vendor not read"} · {date(inv.date)}
              {F.get("reference")?.value ? ` · Ref ${F.get("reference")?.value}` : ""}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <ReadMethod methods={inv.methods} ocr={inv.ocr} />
            <Link to={`../documents/${inv.document_id}`} relative="path" className={btnClass("secondary", "sm")}>
              <FileText className="size-3.5" /> {inv.filename}
            </Link>
          </div>
        </div>

        <div className="mx-5 mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5 rounded-xl bg-surface-2 px-4 py-2.5 text-[13px] shadow-[0_0_0_1px_var(--bd)]">
          {inv.total_ok === true ? (
            <CircleCheck className="size-4 text-emerald-600" />
          ) : inv.total_ok === false ? (
            <CircleX className="size-4 text-red-500" />
          ) : (
            <Sigma className="size-4 text-slate-400" />
          )}
          <span className="text-slate-600">
            Lines total <Amt v={inv.lines_total} strong />
          </span>
          <span className="text-slate-600">
            Printed total <Amt v={inv.total} strong />
          </span>
          <span className={cx("text-xs", inv.total_ok === false ? "text-red-600" : "text-slate-500")}>
            {inv.total_ok === true ? "Adds up" : inv.total_ok === false ? "Does not add up" : "Not checked"}
          </span>
          {F.get("total")?.refs?.length ? <SourceButton refs={F.get("total")?.refs} title="Invoice total" value={money(inv.total, true)} className="ml-auto" /> : null}
        </div>

        {inv.duplicate && (
          <div className="mx-5 mt-3 flex items-start gap-2.5 rounded-xl bg-sky-50 px-4 py-3 text-[13px] text-sky-900 ring-1 ring-sky-200">
            <Copy className="mt-0.5 size-4 shrink-0" />
            <span>
              May duplicate <b className="mono-id">{inv.duplicate.of}</b> ({inv.duplicate.match}). Review it under Leakage &amp; exceptions.
            </span>
          </div>
        )}

        <div className="mt-3 overflow-x-auto">
          <table className="tbl tbl-hover w-full">
            <thead>
              <tr>
                <th className="w-10">#</th>
                <th>Description</th>
                <th className="text-right">Qty</th>
                <th>Unit</th>
                <th className="text-right">Unit price</th>
                <th className="text-right">Total</th>
                <th className="text-right">Flag</th>
                <th className="w-12" />
              </tr>
            </thead>
            <tbody>
              {inv.lines.map((l, i) => {
                const fl = byRow.get(`${inv.document_id}:${l.row}`) ?? [];
                return (
                  <tr key={l.output_id} className={cx("reveal", fl.some(open) && "bg-amber-50/40")} style={vars({ "--i": Math.min(i, 14) })}>
                    <td className="num text-xs text-slate-400">{l.row}</td>
                    <td className="min-w-[220px] text-ink">
                      {l.description ?? "—"}
                      {l.arith_ok === false && <span className="ml-2 text-[11px] text-red-600">qty × price ≠ total</span>}
                    </td>
                    <td className="num text-right">{qty(l.qty)}</td>
                    <td className="whitespace-nowrap text-slate-500">{l.unit ?? "—"}</td>
                    <td className="text-right">
                      <Amt v={l.unit_price} />
                    </td>
                    <td className="text-right">
                      <Amt v={l.total} strong />
                    </td>
                    <td className="text-right">
                      {fl.length ? (
                        <div className="flex flex-wrap justify-end gap-1">
                          {fl.map((f) =>
                            f.category === "total" ? (
                              <Pill key={f.category} tone="red">
                                {TOTAL.short}
                              </Pill>
                            ) : (
                              <FlagChip key={f.category} category={f.category} onClick={() => onShow(f)} className={cx(!open(f) && "opacity-60")} />
                            ),
                          )}
                        </div>
                      ) : (
                        <span className="text-slate-300">—</span>
                      )}
                    </td>
                    <td className="text-right">
                      <SourceButton refs={l.refs} documentId={l.document_id} title={`${inv.number ?? ""} line ${l.row}: ${l.description ?? ""}`} value={money(l.total, true)} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

/* ---------- invoice vs estimate ---------- */

type ReconFilter = "all" | "issues" | "match";

function Recon({ rows, estimateLabel }: { rows: ReconRowT[]; estimateLabel: string | null }) {
  const [filter, setFilter] = useState<ReconFilter>("issues");
  const issues = rows.filter((r) => r.status !== "match");
  const shown = filter === "all" ? rows : filter === "match" ? rows.filter((r) => r.status === "match") : issues;
  if (!rows.length)
    return (
      <Empty icon={<GitCompareArrows className="size-6" />} title="Nothing to compare yet">
        Invoice lines are matched to the estimate once both have been read.
      </Empty>
    );
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
        <p className="text-xs text-slate-500">
          Each invoice line is matched to a line of estimate {estimateLabel ?? "—"} by description, then quantity and unit price are compared.
        </p>
        <Tabs<ReconFilter>
          variant="segment"
          value={filter}
          onChange={setFilter}
          tabs={[
            { key: "issues", label: "Needs a look", count: issues.length, tone: issues.length ? "amber" : undefined },
            { key: "match", label: "Matches", count: rows.length - issues.length },
            { key: "all", label: "All", count: rows.length },
          ]}
        />
      </div>
      <div className="overflow-x-auto">
        <table className="tbl tbl-hover w-full">
          <thead>
            <tr>
              <th>Invoice</th>
              <th>Invoice line</th>
              <th className="text-right">Billed</th>
              <th>Estimate line</th>
              <th className="text-right">Estimate</th>
              <th>Result</th>
              <th className="w-12" />
            </tr>
          </thead>
          <tbody>
            {shown.map((r, i) => {
              const st = RECON[r.status as keyof typeof RECON];
              return (
                <tr key={`${r.document_id}-${r.line.row}-${i}`} className={cx("reveal", r.status !== "match" && "bg-amber-50/30")} style={vars({ "--i": Math.min(i, 14) })}>
                  <td>
                    <span className="mono-id text-[12px] text-slate-600">{r.invoice ?? "—"}</span>
                  </td>
                  <td className="min-w-[220px]">
                    <div className="text-ink">{r.line.description ?? "—"}</div>
                    {r.line.qty !== null && (
                      <div className="num text-[11.5px] text-slate-500">
                        {qty(r.line.qty)} {r.line.unit} × {money(r.line.unit_price, true)}
                      </div>
                    )}
                  </td>
                  <td className="text-right">
                    <Amt v={r.line.total} strong />
                  </td>
                  <td className="min-w-[200px]">
                    {r.estimate ? (
                      <div className="flex items-start gap-2">
                        {r.estimate.code && <span className="mono-id mt-px rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{r.estimate.code}</span>}
                        <div>
                          <div className="text-slate-700">{r.estimate.description}</div>
                          {r.estimate.qty !== undefined && r.estimate.qty !== null && (
                            <div className="num text-[11.5px] text-slate-500">
                              {qty(r.estimate.qty)} {r.estimate.unit} × {money(r.estimate.unit_price, true)}
                            </div>
                          )}
                        </div>
                      </div>
                    ) : (
                      <span className="text-xs text-slate-400">No matching estimate line</span>
                    )}
                  </td>
                  <td className="text-right">{r.estimate ? <Amt v={r.estimate.total} /> : <span className="text-slate-300">—</span>}</td>
                  <td>
                    <div className="flex flex-wrap items-center gap-1">
                      <Pill tone={st.tone} dot>
                        {st.label}
                      </Pill>
                      {r.variance?.map((k) => (
                        <span key={k} className="chip text-[11px]">
                          {k === "quantity" ? "Quantity" : k === "price" ? "Unit price" : k}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="text-right">
                    <SourceButton refs={r.line.refs} documentId={r.document_id} title={`${r.invoice ?? ""}: ${r.line.description ?? ""}`} value={money(r.line.total, true)} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!shown.length && <p className="py-10 text-center text-sm text-slate-500">Nothing here.</p>}
      </div>
    </>
  );
}

/* ---------- leakage & exceptions ---------- */

const flagKey = (f: FinFlagT) => `fin-${f.category}-${f.document_id}-${f.row ?? "doc"}`;

function FinFlagCard({
  f,
  claimId,
  canAct,
  lit,
  i,
  anchor = true,
  onCompare,
}: {
  f: FinFlagT;
  claimId: string;
  canAct: boolean;
  lit: boolean;
  i: number;
  anchor?: boolean;
  onCompare?: (f: FinFlagT) => void;
}) {
  const fd = f.finding;
  const isOpen = open(f);
  return (
    <li
      id={anchor ? flagKey(f) : undefined}
      className={cx("reveal scroll-mt-12 px-5 py-4 transition-colors duration-700 sm:px-6", lit && "bg-accent-soft/70")}
      style={vars({ "--i": Math.min(i, 8) })}
    >
      <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
        <span aria-hidden className={cx("mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px]", !isOpen ? "bg-line-2" : f.category === "total" ? "bg-danger" : "bg-warn")} />
        <div className="min-w-[240px] flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {f.category === "total" ? (
              <span className="chip gap-1.5">
                <span aria-hidden className="size-1.5 rounded-[1.5px] bg-danger" />
                {TOTAL.short}
              </span>
            ) : (
              <FlagChip category={f.category} />
            )}
            {f.invoice && <span className="mono-id rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">{f.invoice}</span>}
            {f.estimate_code && <span className="mono-id text-[11px] text-fg-3">estimate {f.estimate_code}</span>}
          </div>
          <p className={cx("mt-1.5 font-medium text-pretty", isOpen ? "text-fg" : "text-fg-2")}>{f.title}</p>
          <p className="mt-0.5 text-[13px] text-pretty text-fg-2">{f.detail}</p>
          <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs">
            {f.compare && onCompare ? (
              <button
                type="button"
                onClick={() => onCompare(f)}
                title="The charge beside what it is checked against, on their pages, with the math"
                className="press inline-flex items-center gap-1.5 rounded-md bg-accent-soft px-2 py-1 text-[12px] font-medium text-accent transition-[filter] hover:brightness-95 focus-visible:outline-2 focus-visible:outline-accent"
              >
                <GitCompareArrows className="size-3.5" aria-hidden /> Compare sources
              </button>
            ) : (
              <SourceButton refs={f.refs} documentId={f.document_id} title={f.title} value={money(f.amount, true)} label="Sources" />
            )}
            {f.other && f.other_document_id && (
              <Link to={`../documents/${f.other_document_id}`} relative="path" className="chip transition-colors hover:text-fg">
                <FileText className="size-3" aria-hidden /> {f.other}
              </Link>
            )}
          </div>
          {fd?.disposition && (
            <p className="mt-2 text-xs text-fg-3">
              {fd.status === "confirmed" ? "Confirmed" : fd.status === "evidence_requested" ? "Evidence requested" : "Closed"} by {fd.disposition.by} · “{fd.disposition.reason}”
              {fd.disposition.amount ? ` · ${money(fd.disposition.amount, true)}` : ""}
            </p>
          )}
          {fd && canAct && <FindingActions f={fd} claimId={claimId} />}
        </div>
        <div className="ml-auto shrink-0 text-right">
          <div className={cx("num text-xl leading-none font-semibold", isOpen ? "text-fg" : "text-fg-3")}>{money(f.amount, true)}</div>
          <div className="mt-1 text-[11px] text-fg-3">{fd?.status === "confirmed" ? "Confirmed leakage" : "Potential leakage"}</div>
          {f.amount_printed === false && <PrintedMark printed={false} compact className="mt-1.5" />}
          {fd && fd.status !== "open" && fd.status !== "confirmed" && (
            <div className="mt-2">
              <Pill status={fd.status} />
            </div>
          )}
        </div>
      </div>
    </li>
  );
}

function Leakage({
  v,
  flags,
  claimId,
  canAct,
  lit,
  onCompare,
}: {
  v: FinancialsViewT;
  flags: FinFlagT[];
  claimId: string;
  canAct: boolean;
  lit: string | null;
  onCompare: (f: FinFlagT) => void;
}) {
  const ids = new Set(flags.map((f) => f.finding?.id).filter(Boolean));
  const other = v.findings.filter((f) => !ids.has(f.id));
  const sorted = [...flags].sort((a, b) => Number(open(b)) - Number(open(a)));
  return (
    <div>
      {sorted.length ? (
        <ul className="divide-y divide-line">
          {sorted.map((f, i) => (
            <FinFlagCard key={flagKey(f)} f={f} claimId={claimId} canAct={canAct} lit={lit === flagKey(f)} i={i} onCompare={onCompare} />
          ))}
        </ul>
      ) : (
        <Empty icon={<BadgeCheck className="size-6" />} title="No invoice variances">
          Every invoice line matches the estimate, and no charge repeats another.
        </Empty>
      )}
      {other.length > 0 && (
        <section className="border-t border-line p-5">
          <h3 className="text-[13px] font-semibold text-fg">Other exceptions</h3>
          <div className="mt-2">
            <FindingList findings={other} claimId={claimId} canAct={canAct} />
          </div>
        </section>
      )}
    </div>
  );
}

/* ---------- Needs you, grouped (leak-v1) ---------- */

const SHOW = 5; // flags of a group listed before "Show all"
const chargeName = (f: FinFlagT) => f.compare?.left.lines[0]?.name ?? f.title.replace(/: not in the estimate$/, "");

/** The charges of one invoice that match no estimate line: one finding, one decision, each charge one click from its
 * side-by-side. */
function OutOfScopeFinding({
  s,
  flags,
  claimId,
  canAct,
  onCompare,
}: {
  s: NonNullable<LeakGroupT["findings"]>[number];
  flags: FinFlagT[];
  claimId: string;
  canAct: boolean;
  onCompare: (f: FinFlagT) => void;
}) {
  const [all, setAll] = useState(false);
  const items = s.items.map((i) => flags[i]);
  const fd = items[0]?.finding;
  const shown = all ? items : items.slice(0, SHOW);
  return (
    <li className="px-5 py-4 sm:px-6">
      <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
        <div className="min-w-[240px] flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {s.invoice && <span className="mono-id rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">{s.invoice}</span>}
            <span className="text-[12px] text-fg-3">One decision covers {items.length === 1 ? "it" : `all ${items.length}`}</span>
          </div>
          <p className="mt-1.5 font-medium text-pretty text-fg">
            {items.length === 1 ? items[0].title : `${plural(items.length, "charge")} on this invoice match no line of the estimate`}
          </p>
          {s.unprinted_items > 0 && (
            <p className="mt-0.5 text-[13px] text-pretty text-fg-2">
              {items.length === 1
                ? `Its amount is not printed on the invoice: ${money(s.unprinted, true)} is the model's reading.`
                : `${s.unprinted_items === items.length ? "None of them has" : `${plural(s.unprinted_items, "charge")} ${s.unprinted_items === 1 ? "has" : "have"}`} an amount printed on the invoice: ${money(s.unprinted, true)} of the total is the model's reading.`}
            </p>
          )}
          <ul className="mt-2.5 divide-y divide-line overflow-hidden rounded-xl bg-surface ring-1 ring-line">
            {shown.map((f) => (
              <li key={flagKey(f)} className="flex items-center gap-2.5 px-3 py-2">
                <span className="min-w-0 flex-1 truncate text-[13px] text-fg" title={f.title}>
                  {chargeName(f)}
                </span>
                {f.amount_printed === false && <PrintedMark printed={false} compact className="max-sm:hidden" />}
                <span className="num shrink-0 text-[13px] text-fg">{money(f.amount, true)}</span>
                {f.compare && (
                  <button
                    type="button"
                    onClick={() => onCompare(f)}
                    className="press inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-1 text-[12px] font-medium text-accent hover:bg-accent-soft max-md:hit-44"
                    title="Compare with the nearest estimate lines"
                  >
                    <GitCompareArrows className="size-3.5" aria-hidden />
                    <span className="max-sm:sr-only">Compare</span>
                  </button>
                )}
              </li>
            ))}
          </ul>
          {items.length > SHOW && (
            <button type="button" className="link mt-2 text-[12.5px]" onClick={() => setAll((x) => !x)}>
              {all ? "Show fewer" : `Show all ${items.length} charges`}
            </button>
          )}
          {fd && canAct && <FindingActions f={fd} claimId={claimId} />}
        </div>
        <div className="ml-auto shrink-0 text-right">
          <div className="num text-xl leading-none font-semibold text-fg">{money(s.amount, true)}</div>
          <div className="mt-1 text-[11px] text-fg-3">Potential leakage</div>
        </div>
      </div>
    </li>
  );
}

/** One kind of variance in "Needs you": a header with its count and money (and how much of it is the model's reading),
 * then its flags, largest first. */
function LeakGroup({
  g,
  flags,
  claimId,
  canAct,
  onCompare,
  initiallyOpen,
  i,
}: {
  g: LeakGroupT;
  flags: FinFlagT[];
  claimId: string;
  canAct: boolean;
  onCompare: (f: FinFlagT) => void;
  initiallyOpen: boolean;
  i: number;
}) {
  const [isOpen, setOpen] = useState(initiallyOpen);
  const [all, setAll] = useState(false);
  const color = g.category === "total" ? TOTAL.color : (FLAG[g.category]?.color ?? "#94a3b8");
  const items = g.items.map((x) => flags[x]);
  const shown = all ? items : items.slice(0, SHOW);
  const count =
    g.category === "out_of_scope" && g.decisions < items.length
      ? `${plural(items.length, "charge")} · ${plural(g.decisions, "decision")}`
      : plural(items.length, g.category === "total" ? "invoice" : "variance");
  return (
    <div className="reveal" style={vars({ "--i": Math.min(i, 8) })}>
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={() => setOpen((x) => !x)}
        className="flex w-full flex-wrap items-center gap-x-2.5 gap-y-1 px-5 py-3 text-left transition-colors hover:bg-surface-2 sm:px-6"
      >
        <span aria-hidden className="size-2 shrink-0 rounded-[2px]" style={{ background: color }} />
        <span className="text-[14px] font-medium text-fg">{g.label}</span>
        <span className="num text-[12.5px] text-fg-3">{count}</span>
        {g.unprinted_items > 0 && (
          <span className="inline-flex items-center gap-1 text-[11.5px] text-warn" title="Counted as potential leakage. The invoice does not print these amounts where their lines point.">
            · {money(g.unprinted, true)} model reading
          </span>
        )}
        <span className="ml-auto flex items-center gap-2">
          {g.category !== "total" && <span className="num text-[15px] font-semibold text-fg">{money(g.amount, true)}</span>}
          <ChevronDown className={cx("size-4 text-fg-3 transition-transform duration-200", isOpen && "rotate-180")} aria-hidden />
        </span>
      </button>
      {isOpen &&
        (g.category === "out_of_scope" && g.findings ? (
          <ul className="anim-fade divide-y divide-line border-t border-line">
            {g.findings.map((s) => (
              <OutOfScopeFinding key={s.key} s={s} flags={flags} claimId={claimId} canAct={canAct} onCompare={onCompare} />
            ))}
          </ul>
        ) : (
          <div className="anim-fade border-t border-line">
            <ul className="divide-y divide-line">
              {shown.map((f, k) => (
                <FinFlagCard key={flagKey(f)} f={f} claimId={claimId} canAct={canAct} lit={false} i={k} anchor={false} onCompare={onCompare} />
              ))}
            </ul>
            {items.length > SHOW && (
              <div className="border-t border-line px-5 py-2.5 sm:px-6">
                <button type="button" className="link text-[12.5px]" onClick={() => setAll((x) => !x)}>
                  {all ? "Show fewer" : `Show all ${items.length}`}
                </button>
              </div>
            )}
          </div>
        ))}
    </div>
  );
}

/* ---------- payments ---------- */

const norm = (s: string) =>
  s
    .replace(/[,\s$]/g, "")
    .replace(/^0+(?=\d)/, "")
    .replace(/(\.\d*?)0+$/, "$1")
    .replace(/\.$/, "");

function VerifyPayment({ ev, claimId, onClose }: { ev: PaymentEvidenceT | null; claimId: string; onClose: () => void }) {
  const refresh = useRefreshClaim(claimId);
  const [ref, setRef] = useState("");
  const [amount, setAmount] = useState("");
  const [paidOn, setPaidOn] = useState("");
  const [note, setNote] = useState("");
  const [seen, setSeen] = useState<string | null>(null);
  if (ev && seen !== ev.document_id) {
    setSeen(ev.document_id);
    setRef(ev.payment_ref ?? "");
    setAmount(ev.amount);
    setPaidOn(ev.date ?? "");
    setNote("");
  }
  const differs = !!ev && norm(amount) !== norm(ev.amount);
  const minNote = differs ? 15 : 5;
  const m = useMutation({
    mutationFn: () =>
      api.post(`/api/claims/${claimId}/payments/verify`, {
        document_id: ev?.document_id,
        amount: amount.replace(/[,\s$]/g, ""),
        payment_ref: ref.trim() || null,
        paid_on: paidOn || null,
        note: note.trim(),
      }),
    onSuccess: () => {
      refresh();
      toast("Payment verified. It is now deducted as a prior payment.");
      onClose();
    },
    onError: (e) => toast(errText(e), "error"),
  });
  const ok = !!ev && /^\d+(\.\d{1,2})?$/.test(amount.replace(/[,\s$]/g, "")) && note.trim().length >= minNote;
  return (
    <Modal
      open={!!ev}
      onClose={onClose}
      title="Verify a prior payment"
      icon={<HandCoins className="size-5" />}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" disabled={!ok} loading={m.isPending} onClick={() => m.mutate()}>
            <BadgeCheck className="size-4" /> Verify payment
          </Button>
        </>
      }
    >
      {ev && (
        <div className="space-y-4">
          <div className="flex items-start gap-3 rounded-xl bg-slate-50 px-4 py-3 text-[13px] ring-1 ring-slate-200/80">
            <Banknote className="mt-0.5 size-4 shrink-0 text-slate-500" />
            <div className="min-w-0 flex-1 text-slate-600">
              Read from <b className="text-ink">{ev.filename}</b>: {money(ev.amount, true)}
              {ev.sender ? ` from ${ev.sender}` : ""}
              {ev.date ? ` on ${date(ev.date)}` : ""}, reference {ev.payment_ref ?? "not read"}. Check it against the payment ledger before it is deducted.
            </div>
            <SourceButton refs={ev.refs} documentId={ev.document_id} title="Payment record" value={money(ev.amount, true)} />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Payment reference" hint="As shown in the payment ledger">
              <input className="input mono-id" value={ref} onChange={(e) => setRef(e.target.value)} placeholder="e.g. PAY-77105" />
            </Field>
            <Field label="Amount" required hint={differs ? "Differs from the document: explain why in the note" : "As read from the document"}>
              <input className="input num" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
            </Field>
            <Field label="Paid on">
              <input className="input" type="date" value={paidOn} max={todayIso()} onChange={(e) => setPaidOn(e.target.value)} />
            </Field>
          </div>
          <Field label="How did you verify it?" required hint={`At least ${minNote} characters. Stored in the audit trail.`}>
            <textarea
              className="input min-h-[84px] py-2"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. Matched to the carrier payment ledger, cleared 20 Mar"
            />
          </Field>
        </div>
      )}
    </Modal>
  );
}

function Payments({ v, claimId, canAct }: { v: FinancialsViewT; claimId: string; canAct: boolean }) {
  const [verify, setVerify] = useState<PaymentEvidenceT | null>(null);
  return (
    <div className="grid gap-5 p-5 lg:grid-cols-2">
      <section>
        <h3 className="font-semibold text-fg">Payment records in the file</h3>
        <p className="mt-0.5 text-xs text-slate-500">Read from correspondence. A person verifies each one before it is deducted.</p>
        {v.payment_evidence.length ? (
          <ul className="mt-3 space-y-2.5">
            {v.payment_evidence.map((p, i) => (
              <li key={p.document_id} className="reveal rounded-xl bg-surface shadow-[0_0_0_1px_var(--bd)] px-4 py-3.5" style={vars({ "--i": i })}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="mono-id text-[13px] font-semibold text-ink">{p.payment_ref ?? "No reference read"}</span>
                  <Pill status={p.status} dot>
                    {p.status === "unverified" ? "Not verified" : p.status === "verified" ? "Verified" : undefined}
                  </Pill>
                  <span className="ml-auto">
                    <Amt v={p.amount} strong className="text-[15px]" />
                  </span>
                </div>
                <div className="mt-1 text-[13px] text-slate-600">
                  {p.sender ?? "Sender not read"} · {date(p.date)} · <span className="text-slate-500">{p.filename}</span>
                </div>
                <div className="mt-2.5 flex flex-wrap items-center gap-2">
                  <SourceButton refs={p.refs} documentId={p.document_id} title="Payment record" value={money(p.amount, true)} label="Show on page" />
                  {p.status === "unverified" && canAct && (
                    <Button size="sm" variant="primary" onClick={() => setVerify(p)} className="ml-auto">
                      <BadgeCheck className="size-4" /> Verify payment
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-3 rounded-xl bg-slate-50 px-4 py-6 text-center text-sm text-slate-500 ring-1 ring-slate-200/70">No payment records were found in the file.</p>
        )}
      </section>
      <section>
        <h3 className="font-semibold text-fg">Verified prior payments</h3>
        <p className="mt-0.5 text-xs text-slate-500">Deducted in the settlement calculation.</p>
        {v.prior_payments.length ? (
          <ul className="mt-3 overflow-hidden rounded-xl bg-surface shadow-[0_0_0_1px_var(--bd)]">
            {v.prior_payments.map((p, i) => (
              <li key={p.id} className={cx("reveal px-4 py-3", i > 0 && "border-t border-line")} style={vars({ "--i": i })}>
                <div className="flex items-center gap-2">
                  <span className="mono-id text-[13px] font-semibold text-ink">{p.payment_ref}</span>
                  <Pill status={p.status}>{p.status_label}</Pill>
                  <span className="ml-auto">
                    <Amt v={p.amount} strong />
                  </span>
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  Paid {date(p.paid_on)} · verified by {p.confirmed_by ?? p.requested_by ?? "—"}
                  {p.note ? ` · “${p.note}”` : ""}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-3 rounded-xl bg-slate-50 px-4 py-6 text-center text-sm text-slate-500 ring-1 ring-slate-200/70">None verified yet.</p>
        )}
      </section>
      <VerifyPayment ev={verify} claimId={claimId} onClose={() => setVerify(null)} />
    </div>
  );
}

/* ---------- page ---------- */

/** The invoices & financials screen. Supporting Reports & Invoices (Supporting.tsx) reuses it and adds its report blocks. */
export default function Financials({
  title = "Financials",
  before,
  after,
  extraNeeds,
  extraNeedsCount = 0,
}: {
  title?: string;
  before?: ReactNode;
  after?: ReactNode;
  extraNeeds?: ReactNode;
  extraNeedsCount?: number;
} = {}) {
  const c = useClaim();
  const canStage = useCanStage("supporting");
  const [params, setParams] = useSearchParams();
  const tab = (TABS.includes(params.get("tab") as Tab) ? params.get("tab") : "summary") as Tab;
  const [lit, setLit] = useState<string | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(() => params.has("tab"));
  const [verify, setVerify] = useState<PaymentEvidenceT | null>(null);
  const [cmpKey, setCmpKey] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["claim", c.id, "financials"],
    queryFn: () => api.get<FinancialsViewT>(`/api/claims/${c.id}/financials`),
  });
  const v = q.data;
  const setTab = (t: Tab) =>
    setParams(
      (p) => {
        const n = new URLSearchParams(p);
        if (t === "summary") n.delete("tab");
        else n.set("tab", t);
        return n;
      },
      { replace: true },
    );
  const openTab = (t: Tab) => {
    setTab(t);
    setDetailsOpen(true);
    scrollToDetails();
  };
  const show = (f: FinFlagT) => {
    setTab("leakage");
    setDetailsOpen(true);
    setLit(flagKey(f));
    window.setTimeout(() => document.getElementById(flagKey(f))?.scrollIntoView({ behavior: "smooth", block: "center" }), 120);
    window.setTimeout(() => setLit(null), 2400);
  };

  if (q.isPending)
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Skeleton className="h-6 w-44" />
          <Skeleton className="h-4 w-[30rem] max-w-full" />
        </div>
        <Skeleton className="h-56" />
        <Skeleton className="h-[92px]" />
      </div>
    );
  if (q.error || !v) return <ErrorBox error={q.error} />;

  const canAct = canStage && v.can_review && !c.locked;
  const s = v.summary;
  const openFlags = v.flags.filter(open).sort((a, b) => Number(b.amount ?? 0) - Number(a.amount ?? 0));
  const flagged = new Set(v.flags.map((f) => f.finding?.id).filter(Boolean));
  const openOther = v.findings.filter((f) => !flagged.has(f.id) && isOpenFinding(f.status));
  const unverified = v.payment_evidence.filter((p) => p.status === "unverified");
  const inputIssues = s.issues.filter((i) => i.kind === "input");
  const done = isDone(v.stage.status);
  const pct = s.invoiced.under_review_pct_of_rcv;
  const nd = v.needs;
  // decisions, not flags: the charges of an invoice that match no estimate line share one finding (leak-v1)
  const toDecide = nd ? nd.decisions : openFlags.length;
  const cmpFlag = cmpKey ? (v.flags.find((f) => flagKey(f) === cmpKey) ?? null) : null;
  const onCompare = (f: FinFlagT) => setCmpKey(flagKey(f));

  const lead = !v.invoices.length
    ? "No invoices on this claim yet. When invoices are uploaded and read, each line is checked against its own total, the other invoices and the current estimate."
    : [
        `${plural(s.invoiced.count, "invoice")} for ${money(s.invoiced.submitted)}, against an estimate of ${money(s.estimate.rcv)} RCV.`,
        toDecide > 0 &&
          `${plural(toDecide, "decision")} on ${plural(nd?.flags ?? openFlags.length, "variance")}, ${money(s.invoiced.under_review)} of potential leakage${
            nd && nd.unprinted_items > 0 ? ` (${money(nd.unprinted)} of it the model's reading: not printed on the invoice)` : ""
          }. It is not savings until a reviewer confirms it.`,
        unverified.length > 0 && `${plural(unverified.length, "payment")} on file to verify.`,
        !openFlags.length && !unverified.length && `All variances decided. Net settlement consideration ${s.settlement.net ? money(s.settlement.net) : "not worked out yet"}, before approval.`,
      ]
        .filter(Boolean)
        .join(" ");

  let k = 0;
  const needs = (
    <>
      {extraNeeds}
      {(inputIssues.length > 0 || unverified.length > 0) && (
        <ul>
          {inputIssues.map((x) => (
            <NeedRow key={x.code} tone="warn" i={k++} title={x.text} />
          ))}
          {unverified.map((p) => (
            <NeedRow
              key={p.document_id}
              tone="warn"
              i={k++}
              title={
                <>
                  Payment <span className="mono-id">{p.payment_ref ?? p.filename}</span> for {money(p.amount, true)} is not verified
                </>
              }
              detail="It is on file, so it is not deducted until a person checks it against the record."
              proof={<SourceButton refs={p.refs} documentId={p.document_id} title="Payment record" value={money(p.amount, true)} />}
              meta={<span>{[p.sender, date(p.date)].filter(Boolean).join(" · ")}</span>}
              actions={
                canAct && (
                  <Button size="sm" variant="primary" onClick={() => setVerify(p)}>
                    <BadgeCheck className="size-3.5" /> Verify payment
                  </Button>
                )
              }
            />
          ))}
        </ul>
      )}
      {nd
        ? nd.groups.map((g, gi) => (
            <LeakGroup
              key={g.category}
              g={g}
              flags={v.flags}
              claimId={c.id}
              canAct={canAct}
              onCompare={onCompare}
              // the largest group open; the others show their count and money until opened
              initiallyOpen={gi === 0 || g.items.length <= 2}
              i={k++}
            />
          ))
        : openFlags.length > 0 && (
            <ul className="divide-y divide-line">
              {openFlags.map((f) => (
                <FinFlagCard key={flagKey(f)} f={f} claimId={c.id} canAct={canAct} lit={false} i={k++} anchor={false} onCompare={onCompare} />
              ))}
            </ul>
          )}
      {openOther.length > 0 && <FindingList inset findings={openOther} claimId={c.id} canAct={canAct} />}
    </>
  );
  const needsCount = inputIssues.length + unverified.length + toDecide + openOther.length + extraNeedsCount;

  return (
    <>
      <StageScreen
        title={title}
        status={v.stage.status}
        lead={lead}
        before={before}
        after={after}
        needs={needs}
        needsCount={needsCount}
        allClear={done ? null : "Nothing here needs you. Every variance is decided and every payment on file is verified."}
        figures={
          <>
            <Figure
              i={0}
              label="Estimate RCV"
              value={s.estimate.rcv ? <Amount value={money(s.estimate.rcv, true)} /> : <span className="text-fg-3">No estimate</span>}
              sub={`Estimate ${s.estimate.label ?? "—"} · O&P ${money(s.estimate.overhead_profit)}`}
              onClick={() => openTab("summary")}
              title="Show the financial summary"
            />
            <Figure
              i={1}
              label="Invoiced"
              value={<Amount value={money(s.invoiced.submitted, true)} />}
              sub={`${plural(s.invoiced.count, "invoice")} · ${money(s.invoiced.accepted)} accepted`}
              onClick={() => openTab("invoices")}
              title="Show every invoice"
            />
            <Figure
              i={2}
              label="Potential leakage"
              value={<Amount value={money(s.invoiced.under_review, true)} />}
              sub={`${pct ? `${pct}% of RCV · ` : ""}${plural(toDecide, "decision")} open${nd && nd.unprinted_items > 0 ? ` · ${money(nd.unprinted)} model reading` : ""}`}
              onClick={() => openTab("leakage")}
              title="Not savings until a reviewer confirms it"
            />
            <Figure
              i={3}
              label="Net consideration"
              value={s.settlement.net ? <Amount value={money(s.settlement.net, true)} /> : <span className="text-fg-3">—</span>}
              sub="Live, before approval"
              onClick={() => openTab("summary")}
              title="Show how it is worked out"
            />
          </>
        }
        detailsSummary="The financial summary, every invoice line by line, invoice vs estimate, leakage and payments"
        detailsOpen={detailsOpen}
        onDetailsOpen={setDetailsOpen}
        details={
          <section className="card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
              <Tabs<Tab>
                value={tab}
                onChange={setTab}
                tabs={[
                  { key: "summary", label: "Summary" },
                  { key: "invoices", label: "Invoices", count: v.invoices.length || undefined },
                  { key: "recon", label: "Invoice vs estimate", count: v.reconciliation.filter((r) => r.status !== "match").length || undefined },
                  { key: "leakage", label: "Leakage", count: v.flags.length || undefined },
                  { key: "payments", label: "Payments", count: v.payment_evidence.length || undefined },
                ]}
              />
            </div>
            <div key={tab} className="anim-fade">
              {tab === "summary" && <Summary v={v} claimId={c.id} onTab={setTab} />}
              {tab === "invoices" && <Invoices v={v} flags={v.flags} onShow={show} />}
              {tab === "recon" && <Recon rows={v.reconciliation} estimateLabel={v.estimate_label} />}
              {tab === "leakage" && <Leakage v={v} flags={v.flags} claimId={c.id} canAct={canAct} lit={lit} onCompare={onCompare} />}
              {tab === "payments" && <Payments v={v} claimId={c.id} canAct={canAct} />}
            </div>
          </section>
        }
        bar={
          <StageBar
            claimId={c.id}
            stage="supporting"
            status={v.stage.status}
            completedAt={v.stage.completed_at}
            note={v.stage.note}
            locked={c.locked}
            hint={
              <span className={cx(toDecide || unverified.length ? "text-warn" : "text-fg-2")}>
                {toDecide
                  ? `${plural(toDecide, "decision")} to make · ${money(s.invoiced.under_review, true)} potential`
                  : unverified.length
                    ? "Verify the payment on file before sign-off"
                    : `All variances decided · ${money(s.invoiced.confirmed_leakage, true)} confirmed leakage`}
              </span>
            }
          />
        }
      />
      <VerifyPayment ev={verify} claimId={c.id} onClose={() => setVerify(null)} />
      <CompareDrawer f={cmpFlag} claimId={c.id} canAct={canAct} onClose={() => setCmpKey(null)} />
    </>
  );
}
