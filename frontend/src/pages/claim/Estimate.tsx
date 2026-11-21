import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Calculator,
  CircleCheck,
  CircleMinus,
  ChevronRight,
  CircleX,
  Copy,
  ExternalLink,
  GitCompareArrows,
  Landmark,
  Layers,
  ListChecks,
  Scale,
  Tag,
} from "lucide-react";
import { api } from "../../api";
import type { DeltaChangeT, DeltaT, EstFlagT, EstimateVersionT, EstimateViewT, PricedLineT, PriceRecordT, PublicPricesT, ScopeRowT } from "../../types";
import { date, money, titleCase } from "../../format";
import { SourceButton } from "../../components/Evidence";
import { FindingActions, isOpenFinding } from "../../components/review";
import { StageBar, useCanStage } from "../../components/StageControls";
import { StageTitle } from "../../components/decisions";
import { Amt, CategoryBreakdown, FLAG, FlagChip, ReadMethod, Signed } from "../../components/finance";
import { vars } from "../../components/motion";
import { btnClass, Card, cx, Empty, ErrorBox, Kpi, Notice, Pill, Skeleton, Tabs } from "../../components/ui";
import { useClaim } from "./ClaimLayout";

type Tab = "lines" | "discrepancies" | "duplicates" | "scope" | "prices" | "changes";
const TABS: Tab[] = ["lines", "discrepancies", "duplicates", "scope", "prices", "changes"];
const COLORS = Object.fromEntries(Object.entries(FLAG).map(([k, v]) => [k, v.color]));
const qty = (v: string | null) => (v === null ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }));
const flagId = (f: EstFlagT) => `flag-${f.category}-${f.code ?? f.line.row}`;

function VersionBar({
  v,
  version,
  compare,
  onVersion,
  onCompare,
  claimId,
}: {
  v: EstimateViewT;
  version: EstimateVersionT;
  compare: string;
  onVersion: (l: string) => void;
  onCompare: (l: string) => void;
  claimId: string;
}) {
  const earlier = v.versions.filter((x) => x.uploaded_at !== version.uploaded_at && v.versions.indexOf(x) < v.versions.indexOf(version));
  const F = new Map(version.fields.map((f) => [f.name, f]));
  return (
    <div className="card flex flex-wrap items-center gap-x-5 gap-y-3 px-5 py-3.5">
      <label className="flex items-center gap-2.5">
        <span className="text-[13px] text-slate-500">Estimate version</span>
        <select aria-label="Estimate version" className="input h-9 w-auto min-w-[150px] py-0 pr-8 font-medium" value={version.label} onChange={(e) => onVersion(e.target.value)}>
          {v.versions.map((x) => (
            <option key={x.document_id} value={x.label}>
              {x.label}
              {x.current ? " (current)" : ""}
            </option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-2.5">
        <span className="text-[13px] text-slate-500">Compare with</span>
        <select aria-label="Compare with"
          className="input h-9 w-auto min-w-[130px] py-0 pr-8"
          value={compare}
          onChange={(e) => onCompare(e.target.value)}
          disabled={!earlier.length}
        >
          <option value="">Nothing</option>
          {earlier.map((x) => (
            <option key={x.document_id} value={x.label}>
              {x.label}
            </option>
          ))}
        </select>
      </label>
      <div className="flex min-w-0 flex-1 flex-wrap items-center justify-end gap-2 text-xs text-slate-500">
        {F.get("estimate_id")?.value && <span className="mono-id chip">{F.get("estimate_id")?.value}</span>}
        {F.get("vendor")?.value && (
          <span className="max-w-[260px] truncate" title={F.get("vendor")?.value ?? undefined}>
            {F.get("vendor")?.value}
          </span>
        )}
        {F.get("estimate_date")?.value && <span>· {date(F.get("estimate_date")?.value)}</span>}
        <ReadMethod methods={version.methods} ocr={version.ocr} />
        <Link to={`/claims/${claimId}/documents/${version.document_id}`} className={btnClass("secondary", "sm")}>
          {version.filename}
        </Link>
      </div>
    </div>
  );
}

function Reconciliation({ v }: { v: EstimateViewT }) {
  const ok = v.reconciliation.filter((c) => c.ok).length;
  return (
    <Card
      title="Totals reconciliation"
      subtitle={`Printed totals against the line items, within ${money(v.tolerances.total, true)} (${v.rule_version})`}
      icon={<Scale className="size-4 text-slate-400" />}
      actions={<Pill tone={ok === v.reconciliation.length ? "green" : "amber"}>{`${ok} of ${v.reconciliation.length} reconcile`}</Pill>}
      className="h-full"
      flush
    >
      <ul className="divide-y divide-slate-100/90">
        {v.reconciliation.map((c, i) => (
          <li key={c.code} className="reveal flex items-start gap-3 px-5 py-2.5" style={vars({ "--i": i })}>
            {c.ok === true ? (
              <CircleCheck className="mt-0.5 size-4 shrink-0 text-emerald-600" />
            ) : c.ok === false ? (
              <CircleX className="mt-0.5 size-4 shrink-0 text-red-500" />
            ) : (
              <CircleMinus className="mt-0.5 size-4 shrink-0 text-slate-400" />
            )}
            <div className="min-w-0 flex-1">
              <div className="text-[13.5px] font-medium text-ink">{c.label}</div>
              <div className="mt-0.5 text-xs text-slate-500">{c.basis}</div>
            </div>
            {c.printed !== null && (
              <div className="shrink-0 text-right text-xs">
                <Amt v={c.printed} strong className="text-[13px]" />
                {c.ok === false && <div className="text-red-600">computed {money(c.computed, true)}</div>}
              </div>
            )}
            {c.refs.length > 0 && <SourceButton refs={c.refs} title={c.label} value={money(c.printed, true)} />}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function LineFlags({ flags, onShow }: { flags: EstFlagT[]; onShow: (f: EstFlagT) => void }) {
  if (!flags.length) return <span className="text-slate-300">—</span>;
  return (
    <div className="flex flex-wrap justify-end gap-1">
      {flags.map((f) => (
        <FlagChip key={f.category} category={f.category} onClick={() => onShow(f)} className={cx(!isOpenFinding(f.finding?.status ?? "open") && "opacity-60")} />
      ))}
    </div>
  );
}

function changeText(c: DeltaChangeT | undefined): { text: string; tone: string } | null {
  if (!c) return null;
  if (c.kind === "added") return { text: "New line", tone: "bg-sky-50 text-sky-700" };
  if (c.kind === "quantity") return { text: `${qty(c.before?.qty ?? null)} → ${qty(c.after?.qty ?? null)} ${c.after?.unit ?? ""}`, tone: "bg-amber-50 text-amber-800" };
  if (c.kind === "rate")
    return { text: `${money(c.before?.unit_price, true)} → ${money(c.after?.unit_price, true)}`, tone: "bg-violet-50 text-violet-700" };
  return { text: `Changed: ${c.fields.join(", ")}`, tone: "bg-slate-100 text-slate-600" };
}

function LinesTable({
  version,
  flagsByCode,
  delta,
  onShow,
}: {
  version: EstimateVersionT;
  flagsByCode: Map<string, EstFlagT[]>;
  delta: DeltaT | null;
  onShow: (f: EstFlagT) => void;
}) {
  const changes = new Map((delta?.changes ?? []).filter((c) => c.kind !== "removed").map((c) => [c.code ?? "", c]));
  const removed = (delta?.changes ?? []).filter((c) => c.kind === "removed");
  const h = version.header;
  return (
    <div className="overflow-x-auto">
      <table className="tbl tbl-hover w-full">
        <thead>
          <tr>
            <th className="w-14">Line</th>
            <th>Description</th>
            <th className="text-right">Qty</th>
            <th>Unit</th>
            <th className="text-right">Unit price</th>
            <th className="text-right">Total</th>
            <th className="text-right">Dep.</th>
            <th className="text-right">ACV</th>
            {delta && <th>vs {delta.from}</th>}
            <th className="text-right">Flag</th>
            <th className="w-12" />
          </tr>
        </thead>
        <tbody>
          {version.lines.map((l, i) => {
            const fl = flagsByCode.get(l.code ?? "") ?? [];
            const ch = changeText(changes.get(l.code ?? ""));
            const open = fl.some((f) => isOpenFinding(f.finding?.status ?? "open"));
            return (
              <tr key={l.output_id} className={cx("reveal", open && "bg-amber-50/40")} style={vars({ "--i": Math.min(i, 14) })}>
                <td>
                  <span className="mono-id rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{l.code ?? l.row}</span>
                </td>
                <td className="min-w-[240px]">
                  <span className="text-ink">{l.description ?? "—"}</span>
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
                <td className="num text-right text-slate-500">{l.dep_pct !== null ? `${qty(l.dep_pct)}%` : "—"}</td>
                <td className="text-right">
                  <Amt v={l.acv} className="text-slate-700" />
                </td>
                {delta && <td>{ch ? <span className={cx("chip whitespace-nowrap", ch.tone)}>{ch.text}</span> : <span className="text-slate-300">—</span>}</td>}
                <td className="text-right">
                  <LineFlags flags={fl} onShow={onShow} />
                </td>
                <td className="text-right">
                  <SourceButton refs={l.refs} documentId={l.document_id} title={`${l.code ?? `Row ${l.row}`}: ${l.description ?? ""}`} value={money(l.total, true)} />
                </td>
              </tr>
            );
          })}
          {removed.map((c) => (
            <tr key={`removed-${c.code}`} className="bg-slate-50/70 text-slate-400">
              <td>
                <span className="mono-id text-[11px] line-through">{c.code}</span>
              </td>
              <td className="line-through">{c.description}</td>
              <td colSpan={6} className="text-right text-xs">
                Removed since {delta?.from}
              </td>
              <td>
                <span className="chip bg-slate-100 text-slate-500">Removed</span>
              </td>
              <td colSpan={2} />
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t border-slate-200 bg-slate-50/60 text-[13px]">
            <td colSpan={5} className="text-right text-slate-500">
              Line items
            </td>
            <td className="text-right">
              <Amt v={version.line_total} strong />
            </td>
            <td colSpan={delta ? 5 : 4} />
          </tr>
          {h.overhead_profit?.value && (
            <tr className="bg-slate-50/60 text-[13px]">
              <td colSpan={5} className="text-right text-slate-500">
                Overhead &amp; profit
              </td>
              <td className="text-right">
                <Amt v={h.overhead_profit.value} />
              </td>
              <td colSpan={delta ? 5 : 4} className="text-xs text-slate-400">
                <SourceButton refs={h.overhead_profit.refs} title="Overhead & profit" value={money(h.overhead_profit.value, true)} />
              </td>
            </tr>
          )}
          <tr className="bg-slate-50/60 text-[13px]">
            <td colSpan={5} className="text-right font-medium text-slate-700">
              Replacement cost value (printed)
            </td>
            <td className="text-right">
              <Amt v={h.rcv?.value} strong className="text-[14px]" />
            </td>
            <td colSpan={delta ? 5 : 4} className="text-xs text-slate-500">
              Taxes are inside the line pricing
            </td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

function FlagCard({ f, claimId, canAct, lit, i }: { f: EstFlagT; claimId: string; canAct: boolean; lit: boolean; i: number }) {
  const meta = FLAG[f.category];
  const Icon = meta.icon;
  const fd = f.finding;
  const lineRefs = new Set(f.line.refs.map((r) => JSON.stringify(r)));
  const otherRefs = f.refs.filter((r) => !lineRefs.has(JSON.stringify(r)));
  const open = isOpenFinding(fd?.status ?? "open");
  return (
    <li
      id={flagId(f)}
      className={cx(
        "reveal relative scroll-mt-28 overflow-hidden rounded-xl bg-white ring-1 transition-[box-shadow] duration-500",
        lit ? "shadow-[0_0_0_3px_var(--color-brand-200)] ring-brand-400" : "ring-slate-200/80",
        !open && "bg-slate-50/70",
      )}
      style={vars({ "--i": Math.min(i, 8) })}
    >
      <span className="absolute inset-y-0 left-0 w-1" style={{ background: open ? meta.color : "#e2e8f0" }} />
      <div className="flex flex-wrap items-start gap-4 py-4 pr-5 pl-6">
        <span
          className="grid size-10 shrink-0 place-items-center rounded-[11px] text-white"
          style={{ background: `linear-gradient(160deg, ${meta.color}, ${meta.color}cc)`, boxShadow: `0 8px 16px -10px ${meta.color}` }}
        >
          <Icon className="size-[18px]" />
        </span>
        <div className="min-w-[260px] flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <FlagChip category={f.category} />
            <span className="mono-id rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{f.code}</span>
            <span className="font-medium text-ink">{f.line.description}</span>
          </div>
          <p className="mt-1 text-[13px] text-slate-600">{f.title}</p>
          {f.repeats && f.repeats.length > 0 && (
            <div className="mt-1.5 flex flex-wrap items-center gap-1 text-xs text-slate-500">
              <span>
                Also on {f.repeats.length} other line{f.repeats.length > 1 ? "s" : ""}, one decision for all:
              </span>
              {f.repeats.map((x) => (
                <span key={x.output_id} className="mono-id rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
                  {x.code ?? x.row}
                </span>
              ))}
            </div>
          )}
          <dl className="mt-3 grid gap-x-6 gap-y-2.5 text-[13px] sm:grid-cols-[minmax(0,0.8fr)_minmax(0,1fr)_minmax(0,1.3fr)]">
            <div>
              <dt className="eyebrow">Submitted</dt>
              <dd className="num mt-0.5 text-ink">{f.submitted}</dd>
            </div>
            <div>
              <dt className="eyebrow">Reference</dt>
              <dd className="num mt-0.5 text-ink">{f.reference ?? "—"}</dd>
            </div>
            <div>
              <dt className="eyebrow">Compared with</dt>
              <dd className="mt-0.5 text-pretty text-slate-600">{f.source}</dd>
            </div>
          </dl>
          <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span className="chip">
              <Scale className="size-3" /> {f.rule}
            </span>
            <SourceButton refs={f.line.refs} documentId={f.line.document_id} title={`${f.code} on the estimate`} value={f.submitted} label="Estimate line" />
            {otherRefs.length > 0 && <SourceButton refs={otherRefs} title={f.source} value={f.reference} label="Comparison source" />}
          </div>
          {fd?.disposition && (
            <p className="mt-2 text-xs text-slate-500">
              {titleCase(fd.status)} by {fd.disposition.by} · “{fd.disposition.reason}”
              {fd.disposition.amount ? ` · ${money(fd.disposition.amount, true)}` : ""}
            </p>
          )}
          {fd && canAct && <FindingActions f={fd} claimId={claimId} />}
        </div>
        <div className="ml-auto shrink-0 text-right">
          <div className={cx("num text-xl leading-none font-semibold", open ? "text-ink" : "text-slate-500")}>{money(f.acv_impact, true)}</div>
          <div className="mt-1 text-[11px] text-slate-500">ACV impact · {money(f.rcv_impact, true)} RCV</div>
          <div className="mt-2">
            <Pill status={fd?.status ?? "open"}>{fd?.status === "confirmed" ? "Confirmed adjustment" : open ? "Potential" : titleCase(fd?.status)}</Pill>
          </div>
        </div>
      </div>
    </li>
  );
}

function Discrepancies({ flags, claimId, canAct, lit }: { flags: EstFlagT[]; claimId: string; canAct: boolean; lit: string | null }) {
  if (!flags.length)
    return (
      <Empty icon={<ListChecks className="size-6" />} title="No discrepancies">
        Quantities, prices and scope on the current version are within the {"RS-DEMO-1"} checks.
      </Empty>
    );
  return (
    <ul className="space-y-3 p-5">
      {flags.map((f, i) => (
        <FlagCard key={flagId(f)} f={f} claimId={claimId} canAct={canAct} lit={lit === flagId(f)} i={i} />
      ))}
    </ul>
  );
}

function LineMini({ l, label }: { l: PricedLineT; label: string }) {
  return (
    <div className="min-w-0 flex-1 rounded-xl bg-slate-50/80 p-4 ring-1 ring-slate-200/70">
      <div className="eyebrow">{label}</div>
      <div className="mt-1.5 flex items-center gap-2">
        <span className="mono-id rounded-md bg-white px-1.5 py-0.5 text-[11px] font-medium text-slate-600 ring-1 ring-slate-200">{l.code}</span>
        <span className="truncate font-medium text-ink" title={l.description ?? undefined}>
          {l.description}
        </span>
      </div>
      <div className="mt-2 flex items-baseline justify-between gap-3 text-[13px] text-slate-600">
        <span className="num">
          {qty(l.qty)} {l.unit} × {money(l.unit_price, true)}
        </span>
        <Amt v={l.total} strong />
      </div>
      <div className="mt-2">
        <SourceButton refs={l.refs} documentId={l.document_id} title={`${l.code}: ${l.description}`} value={money(l.total, true)} />
      </div>
    </div>
  );
}

function Duplicates({ flags, claimId, canAct }: { flags: EstFlagT[]; claimId: string; canAct: boolean }) {
  if (!flags.length)
    return (
      <Empty icon={<Copy className="size-6" />} title="No duplicate lines">
        No two lines of this version describe the same kind of work.
      </Empty>
    );
  return (
    <ul className="space-y-4 p-5">
      {flags.map((f, i) => (
        <li key={flagId(f)} className="reveal" style={vars({ "--i": i })}>
          <div className="flex flex-col items-stretch gap-3 md:flex-row md:items-center">
            {f.other && <LineMini l={f.other} label="Earlier line" />}
            <span className="grid size-8 shrink-0 place-items-center self-center rounded-full bg-sky-50 text-sky-600 ring-1 ring-sky-200">
              <Copy className="size-4" />
            </span>
            <LineMini l={f.line} label="May repeat it" />
          </div>
          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 px-1 text-xs text-slate-500">
            <span>
              {f.rule}. Potential impact <b className="text-ink">{money(f.acv_impact, true)}</b> ACV.
            </span>
            {f.finding && <Pill status={f.finding.status} />}
          </div>
          {f.finding && canAct && <FindingActions f={f.finding} claimId={claimId} />}
        </li>
      ))}
    </ul>
  );
}

const SCOPE: Record<ScopeRowT["status"], { label: string; tone: "green" | "slate" | "red" | "amber" }> = {
  in_scope: { label: "In the adjuster's scope", tone: "green" },
  general: { label: "General conditions", tone: "slate" },
  no_match: { label: "No matching damage item", tone: "red" },
  pre_existing_only: { label: "Pre-existing damage only", tone: "amber" },
  not_covered: { label: "Decided not covered", tone: "red" },
};

function ScopeCheck({ rows }: { rows: ScopeRowT[] }) {
  const out = rows.filter((r) => r.status !== "in_scope" && r.status !== "general").length;
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-5 py-3 text-xs text-slate-500">
        Each line is matched to the adjuster's damage inventory and the coverage decisions.
        <Pill tone={out ? "red" : "green"}>{out ? `${out} line${out === 1 ? "" : "s"} outside the scope` : "All lines in scope"}</Pill>
      </div>
      <div className="overflow-x-auto">
        <table className="tbl tbl-hover w-full">
          <thead>
            <tr>
              <th className="w-14">Line</th>
              <th>Description</th>
              <th className="text-right">Total</th>
              <th>Damage items</th>
              <th>Result</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={`${r.code}-${i}`} className={cx("reveal", (r.status === "no_match" || r.status === "not_covered") && "bg-red-50/40")} style={vars({ "--i": Math.min(i, 14) })}>
                <td>
                  <span className="mono-id rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{r.code}</span>
                </td>
                <td className="min-w-[220px] text-ink">{r.description}</td>
                <td className="text-right">
                  <Amt v={r.total} />
                </td>
                <td className="min-w-[200px]">
                  {r.items.length ? (
                    <div className="flex flex-wrap gap-1">
                      {r.items.map((it) => (
                        <span
                          key={`${it.item_id}-${it.component}`}
                          className={cx("chip", it.pre_existing ? "bg-amber-50 text-amber-800" : it.coverage === "not_covered" ? "bg-red-50 text-red-700" : "bg-slate-100 text-slate-600")}
                          title={[it.component, it.pre_existing && "pre-existing", it.coverage && `coverage: ${it.coverage.replace("_", " ")}`].filter(Boolean).join(" · ")}
                        >
                          <span className="mono-id">{it.item_id}</span> {it.component}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-xs text-slate-400">{r.note ?? "—"}</span>
                  )}
                </td>
                <td>
                  <Pill tone={SCOPE[r.status].tone} dot>
                    {SCOPE[r.status].label}
                  </Pill>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

const STATE_NAME: Record<string, string> = {
  AL: "Alabama", AK: "Alaska", AZ: "Arizona", AR: "Arkansas", CA: "California", CO: "Colorado", CT: "Connecticut", DE: "Delaware",
  DC: "District of Columbia", FL: "Florida", GA: "Georgia", HI: "Hawaii", ID: "Idaho", IL: "Illinois", IN: "Indiana", IA: "Iowa",
  KS: "Kansas", KY: "Kentucky", LA: "Louisiana", ME: "Maine", MD: "Maryland", MA: "Massachusetts", MI: "Michigan", MN: "Minnesota",
  MS: "Mississippi", MO: "Missouri", MT: "Montana", NE: "Nebraska", NV: "Nevada", NH: "New Hampshire", NJ: "New Jersey",
  NM: "New Mexico", NY: "New York", NC: "North Carolina", ND: "North Dakota", OH: "Ohio", OK: "Oklahoma", OR: "Oregon",
  PA: "Pennsylvania", RI: "Rhode Island", SC: "South Carolina", SD: "South Dakota", TN: "Tennessee", TX: "Texas", UT: "Utah",
  VT: "Vermont", VA: "Virginia", WA: "Washington", WV: "West Virginia", WI: "Wisconsin", WY: "Wyoming",
};
const stateName = (s: string | null | undefined) => (s ? (STATE_NAME[s] ?? s) : "this state");
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** Why a line's public records may or may not flag it, in a few words. */
function recordsNote(p: PublicPricesT, lossState: string | null, months: number): string {
  if (p.applicable) return `${p.applicable} of ${p.n} apply to this loss`;
  if (!lossState) return "context: the loss's state is not known";
  if (p.records.every((r) => r.region.state !== lossState)) return p.sources === 1 ? "context: another state" : "context: other states";
  return `context: not within ${months} months of the loss`;
}

/** One chip per public source of a line: state, cited pages and year, linking to the PDF at the first cited page. */
function RecordChips({ recs }: { recs: PriceRecordT[] }) {
  const by = new Map<string, PriceRecordT[]>();
  recs.forEach((r) => by.set(r.source, [...(by.get(r.source) ?? []), r]));
  return (
    <div className="mt-1.5 flex flex-wrap gap-1">
      {[...by.values()].map((rs) => {
        const r = rs[0];
        const pages = [...new Set(rs.map((x) => x.page))].sort((a, b) => a - b);
        const printed = rs.map((x) => `p. ${x.page}, ${x.vendor}: "${x.printed}" ${x.price_printed} (${x.unit_printed})`).join("\n");
        const tip = `${r.issuer}\n${r.title}\nEffective ${r.effective}\n${printed}\n${r.applicable ? "Applies to this loss." : `Context only: ${r.why}.`}`;
        return (
          <a
            key={r.source}
            href={`${r.url}#page=${pages[0]}`}
            target="_blank"
            rel="noreferrer"
            title={tip}
            className={cx("chip transition-colors", r.applicable ? "bg-brand-50 text-brand-700 hover:bg-brand-100" : "hover:bg-slate-200/70")}
          >
            {r.region.state} · p. {pages.join(", ")} · {r.effective.slice(0, 4)}
            <ExternalLink className="size-3 opacity-60" aria-hidden />
          </a>
        );
      })}
    </div>
  );
}

const STATE_FROM: Record<string, string> = { fnol: "the FNOL", adjuster_report: "the adjuster report" };

function Prices({ v }: { v: EstimateViewT }) {
  const [showNone, setShowNone] = useState(false);
  const demo = v.pricing_source;
  const demoName = demo.name.charAt(0).toLowerCase() + demo.name.slice(1);
  const ls = v.loss_state;
  const months = v.region_policy.months;
  const rows = v.benchmarks.filter((b) => b.basis !== "none");
  const none = v.benchmarks.filter((b) => b.basis === "none");
  const nPublic = rows.filter((b) => b.basis === "public").length;
  const nDemo = rows.filter((b) => b.basis === "demo").length;
  const impact = new Map(v.flags.filter((f) => f.category === "price").map((f) => [f.code, f.rcv_impact]));
  const from = v.loss_state_from && v.loss_state_from !== "claim" ? STATE_FROM[v.loss_state_from] : null;
  const cov = v.price_coverage;
  const status = v.demo_list
    ? nPublic
      ? `${plural(nPublic, "line is", "lines are")} checked against ${stateName(ls)} public records${nDemo ? `, and ${plural(nDemo, "line")} against the ${demoName}` : ""}.`
      : ls
        ? `There is no ${stateName(ls)} record within ${months} months of the loss yet, so the ${demoName} checks these lines and the public records are context.`
        : `The loss's state is not known, so the public records are context and the ${demoName} checks these lines.`
    : nPublic
      ? `${plural(nPublic, "line is", "lines are")} checked against ${stateName(ls)} public records. A line with no applicable record is not price-checked.`
      : ls
        ? `No ${stateName(ls)} public record within ${months} months of the loss covers these lines, so no unit price is checked. Records from other states or years are shown as context.`
        : "The loss's state is not known, so no unit price is checked. Public records are shown as context.";
  return (
    <>
      <div className="border-b border-slate-100 px-5 py-3">
        <Notice tone="warn">
          <b>Public records, not an approved pricing source (PRD 14.3).</b> {status}
          {from && ` The loss's state (${stateName(ls)}) was read from ${from}.`} A price above the checked price by more than{" "}
          {v.tolerances.price_pct}% is a potential variance for review, not a finding of overcharging.
        </Notice>
        {cov && cov.priced > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
            <span>
              Of {plural(cov.priced, "priced line")}: <b className="font-semibold text-slate-700">{cov.applicable}</b> with an applicable public
              record, {cov.context} with context records only, {cov.none} with no public record
              {cov.demo ? `, ${cov.demo} checked against the ${demoName}` : ""}.
            </span>
            {from && v.loss_state_refs.length > 0 && <SourceButton refs={v.loss_state_refs} title="Loss location" label="Loss state source" />}
          </div>
        )}
      </div>
      {v.benchmarks.length ? (
        <div className="overflow-x-auto">
          <table className="tbl tbl-hover w-full">
            <thead>
              <tr>
                <th className="w-14">Line</th>
                <th>Description</th>
                <th className="text-right">Estimate</th>
                <th>Public records</th>
                <th>Checked against</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((b, i) => {
                const p = b.public;
                const over = b.within === false && b.reference ? (Number(b.unit_price) / Number(b.reference) - 1) * 100 : null;
                return (
                  <tr key={`${b.code}-${i}`} className={cx("reveal align-top", b.within === false && "bg-violet-50/40")} style={vars({ "--i": Math.min(i, 14) })}>
                    <td>
                      <span className="mono-id rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{b.code}</span>
                    </td>
                    <td className="min-w-[190px]">
                      <div className="text-ink">{b.description}</div>
                      <div className="mt-0.5 text-xs text-slate-500">Matched: {b.reference_label}</div>
                    </td>
                    <td className="num text-right whitespace-nowrap">
                      {money(b.unit_price, true)} <span className="text-slate-400">/ {b.unit}</span>
                    </td>
                    <td className="min-w-[220px]">
                      {p ? (
                        <>
                          <div className="num whitespace-nowrap text-slate-700">
                            {money(p.low, true)}
                            {p.low !== p.high && <> – {money(p.high, true)}</>} <span className="text-slate-400">/ {p.unit}</span>
                          </div>
                          <div className="text-xs text-slate-500">
                            {plural(p.n, "record")}, {plural(p.sources, "source")} · {recordsNote(p, ls, months)}
                          </div>
                          <RecordChips recs={p.records} />
                        </>
                      ) : (
                        <span className="text-xs text-slate-500">No public record for this item</span>
                      )}
                    </td>
                    <td className="whitespace-nowrap">
                      {b.basis === "context" || !b.reference ? (
                        <span className="text-xs text-slate-500">No applicable record</span>
                      ) : (
                        <>
                          <div className="num text-slate-700">
                            {money(b.reference, true)} <span className="text-slate-400">/ {b.unit}</span>
                          </div>
                          <div className="text-xs text-slate-500">{b.basis === "public" ? `Highest ${stateName(ls)} record` : "Demo reference (made up)"}</div>
                        </>
                      )}
                    </td>
                    <td>
                      {b.within === null ? (
                        <Pill tone="slate">Not checked</Pill>
                      ) : b.within ? (
                        <Pill tone="green" dot>
                          Within tolerance
                        </Pill>
                      ) : (
                        <div className="space-y-1">
                          <FlagChip category="price" />
                          <div className="num text-xs whitespace-nowrap text-slate-600">
                            {over !== null && `+${over.toFixed(1)}%`}
                            {impact.get(b.code) && ` · ${money(impact.get(b.code), true)} potential variance`}
                          </div>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
              {none.length > 0 && (
                <tr className="bg-slate-50/70">
                  <td colSpan={6} className="py-2">
                    <button
                      type="button"
                      onClick={() => setShowNone((x) => !x)}
                      aria-expanded={showNone}
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 transition-colors hover:text-ink"
                    >
                      <ChevronRight className={cx("size-3.5 transition-transform duration-200", showNone && "rotate-90")} aria-hidden />
                      {plural(none.length, "line")} with no public record · not price-checked
                    </button>
                  </td>
                </tr>
              )}
              {showNone &&
                none.map((b, i) => (
                  <tr key={`none-${b.code}-${i}`} className="reveal align-top" style={vars({ "--i": Math.min(i, 14) })}>
                    <td>
                      <span className="mono-id rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{b.code}</span>
                    </td>
                    <td className="min-w-[190px] text-ink">{b.description}</td>
                    <td className="num text-right whitespace-nowrap">
                      {money(b.unit_price, true)} <span className="text-slate-400">/ {b.unit}</span>
                    </td>
                    <td>
                      <span className="text-xs text-slate-500">No public record</span>
                    </td>
                    <td>
                      <span className="text-xs text-slate-500">Not checked</span>
                    </td>
                    <td>
                      <Pill tone="slate">Not checked</Pill>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty icon={<Tag className="size-6" />} title="No priced lines to check">
          The public records cover drying equipment (air movers, dehumidifiers, air scrubbers), antimicrobial and dumpsters
          {v.demo_list ? ", and the demo list covers the demo claim's items" : ""}. Lines without a match are not price-checked.
        </Empty>
      )}
      <div className="space-y-2 border-t border-slate-100 px-5 py-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-0.5 text-xs font-medium text-slate-500">Sources</span>
          {v.pricing_sources.map((s) => (
            <a
              key={s.id}
              href={s.url}
              target="_blank"
              rel="noreferrer"
              title={`${s.issuer}\n${s.title}\n${s.note}${s.effective_note ? `\n${s.effective_note}` : ""}\nRetrieved ${s.retrieved} · sha256 ${s.sha256.slice(0, 12)}…`}
              className="chip transition-colors hover:bg-slate-200/70"
            >
              <Landmark className="size-3" aria-hidden /> {s.short} · effective {date(s.effective)} · {s.region.state}
              <ExternalLink className="size-3 opacity-60" aria-hidden />
            </a>
          ))}
          {v.demo_list && (
            <span className="chip" title={demo.note}>
              {demo.name} · {demo.region}
            </span>
          )}
        </div>
        <p className="text-xs text-slate-500">
          Region policy: {v.region_policy.text} Price records {v.pricing_version}.
        </p>
      </div>
    </>
  );
}

const KIND: Record<DeltaChangeT["kind"], { label: string; tone: "sky" | "slate" | "amber" | "purple" }> = {
  added: { label: "Added", tone: "sky" },
  removed: { label: "Removed", tone: "slate" },
  quantity: { label: "Quantity", tone: "amber" },
  rate: { label: "Rate", tone: "purple" },
  changed: { label: "Changed", tone: "slate" },
};

function Changes({ deltas }: { deltas: DeltaT[] }) {
  if (!deltas.length)
    return (
      <Empty icon={<GitCompareArrows className="size-6" />} title="Only one version on file">
        When a revised estimate is uploaded, its changes against the earlier version show here, with the earlier values kept.
      </Empty>
    );
  return (
    <div className="divide-y divide-slate-100">
      {deltas.map((d) => (
        <section key={`${d.from}-${d.to}`} className="p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="flex items-center gap-2 font-semibold text-ink">
              {d.from} <ArrowRight className="size-4 text-slate-400" /> {d.to}
            </h3>
            <span className="text-xs text-slate-500">
              Line items changed by <Signed v={d.lines_delta} />
            </span>
          </div>
          <div className="mt-3 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {d.header.map((h, i) => (
              <div key={h.key} className="reveal rounded-xl bg-slate-50/80 px-3.5 py-3 ring-1 ring-slate-200/70" style={vars({ "--i": i })}>
                <div className="eyebrow">{h.label}</div>
                <div className="mt-1 flex items-baseline justify-between gap-2">
                  <Amt v={h.after} strong className="text-[15px]" />
                  <Signed v={h.delta} className="text-xs" />
                </div>
                <div className="mt-0.5 text-[11px] text-slate-500">was {money(h.before, true)}</div>
              </div>
            ))}
          </div>
          <div className="mt-4 overflow-x-auto rounded-xl ring-1 ring-slate-200/80">
            <table className="tbl w-full">
              <thead>
                <tr>
                  <th>Change</th>
                  <th className="w-14">Line</th>
                  <th>Description</th>
                  <th className="text-right">Before</th>
                  <th className="text-right">After</th>
                  <th className="text-right">Effect</th>
                </tr>
              </thead>
              <tbody>
                {d.changes.map((c, i) => (
                  <tr key={`${c.kind}-${c.code}-${i}`}>
                    <td>
                      <Pill tone={KIND[c.kind].tone}>{KIND[c.kind].label}</Pill>
                    </td>
                    <td>
                      <span className="mono-id text-[11px] text-slate-600">{c.code}</span>
                    </td>
                    <td className="min-w-[200px] text-ink">{c.description}</td>
                    <td className="num text-right text-slate-500">
                      {c.before ? `${qty(c.before.qty)} ${c.before.unit ?? ""} × ${money(c.before.unit_price, true)}` : "—"}
                    </td>
                    <td className="num text-right text-slate-700">
                      {c.after ? `${qty(c.after.qty)} ${c.after.unit ?? ""} × ${money(c.after.unit_price, true)}` : "—"}
                    </td>
                    <td className="text-right">
                      <Signed v={c.delta} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </div>
  );
}

export default function Estimate() {
  const c = useClaim();
  const canStage = useCanStage("estimate");
  const [params, setParams] = useSearchParams();
  const tab = (TABS.includes(params.get("tab") as Tab) ? params.get("tab") : "lines") as Tab;
  const [lit, setLit] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["claim", c.id, "estimate"],
    queryFn: () => api.get<EstimateViewT>(`/api/claims/${c.id}/estimate`),
  });
  const v = q.data;
  const current = v?.versions.find((x) => x.current) ?? v?.versions.at(-1);
  const version = v?.versions.find((x) => x.label === params.get("v")) ?? current;
  const vIdx = v && version ? v.versions.indexOf(version) : -1;
  const compareLabel = params.has("cmp") ? (params.get("cmp") ?? "") : vIdx > 0 && v ? v.versions[vIdx - 1].label : "";
  const delta = useMemo(
    () => (v && version ? (v.deltas.find((d) => d.from === compareLabel && d.to === version.label) ?? null) : null),
    [v, version, compareLabel],
  );
  const flagsByCode = useMemo(() => {
    const m = new Map<string, EstFlagT[]>();
    // a scope flag covers its item's repeats in the other rooms too: each of those lines shows it
    if (version?.current)
      for (const f of v?.flags ?? [])
        for (const code of new Set([f.code, ...(f.repeats ?? []).map((x) => x.code)].map((c) => c ?? "")))
          m.set(code, [...(m.get(code) ?? []), f]);
    return m;
  }, [v, version]);

  useEffect(() => {
    if (!lit) return;
    const t = window.setTimeout(() => setLit(null), 2200);
    document.getElementById(lit)?.scrollIntoView({ behavior: "smooth", block: "center" });
    return () => window.clearTimeout(t);
  }, [lit, tab]);

  const set = (patch: Record<string, string | null>) =>
    setParams(
      (p) => {
        const n = new URLSearchParams(p);
        for (const [k, val] of Object.entries(patch)) (val === null ? n.delete(k) : n.set(k, val));
        return n;
      },
      { replace: true },
    );

  if (q.isPending)
    return (
      <div className="space-y-5">
        <Skeleton className="h-12 w-[420px]" />
        <Skeleton className="h-16" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-[108px]" />
          ))}
        </div>
        <Skeleton className="h-96" />
      </div>
    );
  if (q.error || !v) return <ErrorBox error={q.error} />;
  const canAct = canStage && v.can_review && !c.locked;
  const show = (f: EstFlagT) => {
    set({ tab: f.category === "duplicate" ? "duplicates" : "discrepancies" });
    setLit(flagId(f));
  };
  const dups = v.flags.filter((f) => f.category === "duplicate");
  const others = v.flags.filter((f) => f.category !== "duplicate");
  const openFlags = v.flags.filter((f) => isOpenFinding(f.finding?.status ?? "open")).length;
  const scopeOut = v.scope.filter((r) => r.status !== "in_scope" && r.status !== "general").length;
  const h = version?.header;
  const t = v.summary.total;

  return (
    <div className="space-y-5">
      <StageTitle
        icon={<Calculator />}
        title="Estimate analysis"
        sub="Line items read from the estimate, checked against the adjuster's scope, a price reference and the earlier version. A flag is a potential variance until you confirm it."
        right={
          <>
            <span className="chip mono-id" title="Rule set behind the checks">
              {v.rule_version}
            </span>
            <Pill status={v.stage.status} dot />
          </>
        }
      />

      {!version ? (
        <div className="card">
          <Empty
            icon={<Calculator className="size-6" />}
            title="No estimate on this claim yet"
            action={
              <Link to={`/claims/${c.id}/documents`} className={btnClass("secondary")}>
                Go to Documents
              </Link>
            }
          >
            When a repair estimate is uploaded and read, its line items, totals and version changes appear here.
          </Empty>
        </div>
      ) : (
        <>
          <VersionBar
            v={v}
            version={version}
            compare={delta ? compareLabel : ""}
            claimId={c.id}
            onVersion={(l) => set({ v: l === current?.label ? null : l, cmp: null })}
            onCompare={(l) => set({ cmp: l })}
          />

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Kpi i={0} id={`est-rcv-${version.label}`} label="RCV" tone="blue" icon={<Layers />} value={Number(h?.rcv?.value ?? 0)} final={money(h?.rcv?.value)} format={(n) => money(n)} sub="Replacement cost value" />
            <Kpi i={1} id={`est-dep-${version.label}`} label="Depreciation" tone="violet" icon={<GitCompareArrows />} value={Number(h?.depreciation?.value ?? 0)} final={money(h?.depreciation?.value)} format={(n) => money(n)} sub="Recoverable on completed repair" />
            <Kpi i={2} id={`est-acv-${version.label}`} label="ACV" tone="green" icon={<Scale />} value={Number(h?.acv?.value ?? 0)} final={money(h?.acv?.value)} format={(n) => money(n)} sub="Actual cash value" />
            <Kpi
              i={3}
              id="est-variance"
              label="Potential variance"
              tone="amber"
              icon={<ListChecks />}
              value={Number(t.under_review)}
              final={money(t.under_review)}
              format={(n) => money(n)}
              sub={`${openFlags} open · ${money(t.confirmed)} confirmed`}
              onClick={() => set({ tab: "discrepancies" })}
              title="ACV impact of open flags. Not savings until a reviewer confirms them."
            />
          </div>

          <div className="grid items-stretch gap-4 lg:grid-cols-12 *:min-w-0">
            <div className="lg:col-span-7">
              <Reconciliation v={v} />
            </div>
            <div className="lg:col-span-5">
              <Card
                title="Variance by category"
                subtitle="ACV impact on the current version. Only confirmed amounts reach the settlement."
                icon={<ListChecks className="size-4 text-slate-400" />}
                className="h-full"
              >
                <CategoryBreakdown
                  rows={v.summary.by_category}
                  colors={COLORS}
                  empty="No flags on the current version"
                  onPick={(k) => set({ tab: k === "duplicate" ? "duplicates" : k === "out_of_scope" ? "scope" : "discrepancies" })}
                />
              </Card>
            </div>
          </div>

          <section className="card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
              <Tabs<Tab>
                value={tab}
                onChange={(k) => set({ tab: k === "lines" ? null : k })}
                tabs={[
                  { key: "lines", label: "Line items", count: version.lines.length },
                  { key: "discrepancies", label: "Discrepancies", count: others.length, tone: others.some((f) => isOpenFinding(f.finding?.status ?? "open")) ? "amber" : undefined },
                  { key: "duplicates", label: "Duplicate items", count: dups.length, tone: dups.some((f) => isOpenFinding(f.finding?.status ?? "open")) ? "amber" : undefined },
                  { key: "scope", label: "Scope check", count: scopeOut || undefined, tone: scopeOut ? "red" : undefined },
                  { key: "prices", label: "Price reference" },
                  { key: "changes", label: v.deltas.length ? `Changes ${v.deltas.at(-1)?.from} → ${v.deltas.at(-1)?.to}` : "Changes" },
                ]}
              />
              {!version.current && tab !== "lines" && tab !== "changes" && (
                <span className="text-xs text-amber-700">Checks run on the current version ({current?.label})</span>
              )}
            </div>
            <div key={tab} className="anim-fade">
              {tab === "lines" && <LinesTable version={version} flagsByCode={flagsByCode} delta={delta} onShow={show} />}
              {tab === "discrepancies" && <Discrepancies flags={others} claimId={c.id} canAct={canAct} lit={lit} />}
              {tab === "duplicates" && <Duplicates flags={dups} claimId={c.id} canAct={canAct} />}
              {tab === "scope" && <ScopeCheck rows={v.scope} />}
              {tab === "prices" && <Prices v={v} />}
              {tab === "changes" && <Changes deltas={v.deltas} />}
            </div>
          </section>
        </>
      )}

      <StageBar
        claimId={c.id}
        stage="estimate"
        status={v.stage.status}
        completedAt={v.stage.completed_at}
        note={v.stage.note}
        locked={c.locked}
        hint={
          <span className={cx(openFlags ? "text-amber-800" : "text-slate-600")}>
            {openFlags
              ? `${openFlags} flag${openFlags === 1 ? "" : "s"} to decide · ${money(t.under_review, true)} potential`
              : `All flags decided · ${money(t.confirmed, true)} confirmed for the settlement`}
          </span>
        }
      />
    </div>
  );
}
