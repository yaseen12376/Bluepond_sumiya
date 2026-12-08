import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  CircleCheck,
  CircleMinus,
  ChevronRight,
  CircleX,
  Copy,
  ExternalLink,
  FileText,
  GitCompareArrows,
  Hourglass,
  Landmark,
  ListChecks,
  Tag,
} from "lucide-react";
import { api } from "../../api";
import type {
  BriefLineT,
  CheckedPairT,
  DeltaChangeT,
  DeltaT,
  EstFlagT,
  EstimateVersionT,
  EstimateViewT,
  FindingT,
  PricedLineT,
  PriceRecordT,
  PublicPricesT,
  ScopeRowT,
  ScopeWaitsT,
  WhyChipT,
} from "../../types";
import { date, money, plural, roomName, titleCase } from "../../format";
import { SourceButton } from "../../components/Evidence";
import { FindingActions, isOpenFinding, quoted } from "../../components/review";
import { byPerson, FindingHow, FindingProof, genericRow, ReviewList } from "../../components/reviewlist/ReviewList";
import { findingRow, firstSentence, quickOn, readingsGroup, stageProgress, type ReviewGroupVM, type ReviewRowVM } from "../../components/reviewlist/model";
import { isDone, StageBar, useCanStage } from "../../components/StageControls";
import { NeedRow, OutOf, scrollToDetails, StageScreen } from "../../components/StageScreen";
import { Amt, CategoryBreakdown, FLAG, FlagChip, ReadMethod, Signed } from "../../components/finance";
import { vars } from "../../components/motion";
import { Amount, btnClass, cx, Disclosure, Empty, ErrorBox, Figure, Notice, Pill, Skeleton, Tabs } from "../../components/ui";
import { useClaim } from "./ClaimLayout";
import { AllLines } from "../../components/estimate/AllLines";
import { AddFindingModal, EditLineModal, LineActions, SaveBar } from "../../components/estimate/ActionPanel";
import { ChangesOnly } from "../../components/estimate/ChangesOnly";
import { useEstDraft } from "../../components/estimate/draft";
import { EstimateHeader } from "../../components/estimate/EstimateHeader";
import { Breakdown, isUnsure, ProofLine, UnsureLines } from "../../components/estimate/Breakdown";
import { itemName, lineNo, lineTitle } from "../../components/estimate/names";
import { RuleLedger } from "../../components/estimate/RuleResults";
import { RuleChecks } from "../../components/estimate/RuleChecks";
import { RoomsTab } from "../../modules/rooms/RoomsTab";
import { useEstimateReview, useSaveEstimateChanges } from "../../queries/estimate";
import { useRooms } from "../../modules/rooms/queries";
import type { EstLineT, RuleHitT, RuleResultT } from "../../types/estimate";

type Tab = "lines" | "rooms" | "rules" | "discrepancies" | "duplicates" | "scope" | "prices" | "changes" | "totals";
const TABS: Tab[] = ["lines", "rooms", "rules", "discrepancies", "duplicates", "scope", "prices", "changes", "totals"];
const COLORS = Object.fromEntries(Object.entries(FLAG).map(([k, v]) => [k, v.color]));
const qty = (v: string | null) => (v === null ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }));
/** A flag's anchor and list key, by its line's id: a line is the `line` of at most one flag of each category. Keyed by
 * code until 30 Nov, so two price flags on one item priced in two rooms, or a line without a code whose row number
 * matched another line's code, shared an id, and a chip could open the other line's card. */
const flagId = (f: EstFlagT) => `flag-${f.category}-${f.line.output_id}`;
/** How a title names an estimate line: "Line 12 · Remove drywall" (components/estimate/names.ts). A line read without a
 * code was titled "null on the estimate", and a recap row "Row 223" (30 Nov). */
const lineName = lineTitle;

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
  return (
    <div>
      <div className="px-5 pt-4 pb-1">
        <h3 className="text-[13.5px] font-semibold text-fg">Printed totals against the lines</h3>
        <p className="mt-0.5 text-xs text-fg-3">
          Within {money(v.tolerances.total, true)}. How this was found: rule set {v.rule_version}.
        </p>
      </div>
      <ul className="divide-y divide-line">
        {v.reconciliation.map((c, i) => (
          <li key={c.code} className="reveal flex items-start gap-3 px-5 py-2.5" style={vars({ "--i": i })}>
            {c.ok === true ? (
              <CircleCheck role="img" aria-label="Reconciles" className="mt-0.5 size-4 shrink-0 text-ok" />
            ) : c.ok === false ? (
              <CircleX role="img" aria-label="Does not reconcile" className="mt-0.5 size-4 shrink-0 text-danger" />
            ) : (
              <CircleMinus role="img" aria-label="Not printed" className="mt-0.5 size-4 shrink-0 text-fg-3" />
            )}
            <div className="min-w-0 flex-1">
              <div className="text-[13.5px] font-medium text-fg">{c.label}</div>
              <div className="mt-0.5 text-xs text-fg-3">{c.basis}</div>
            </div>
            {c.printed !== null && (
              <div className="shrink-0 text-right text-xs">
                <Amt v={c.printed} strong className="text-[13px]" />
                {c.ok === false && <div className="text-danger">computed {money(c.computed, true)}</div>}
              </div>
            )}
            {c.refs.length > 0 && <SourceButton refs={c.refs} title={c.label} value={money(c.printed, true)} />}
          </li>
        ))}
      </ul>
    </div>
  );
}

function LineFlags({ flags, onShow }: { flags: EstFlagT[]; onShow: (f: EstFlagT) => void }) {
  if (!flags.length) return <span className="text-slate-300">—</span>;
  return (
    <div className="flex flex-wrap justify-end gap-1 max-md:gap-2">
      {flags.map((f) => (
        <FlagChip key={`${f.category}-${f.line.output_id}`} category={f.category} onClick={() => onShow(f)} title={f.title} status={f.finding?.status ?? "open"} hit />
      ))}
    </div>
  );
}

function changeText(c: DeltaChangeT | undefined): { text: string; tone: string } | null {
  if (!c) return null;
  if (c.kind === "added") return { text: "New line", tone: "text-accent" };
  if (c.kind === "quantity") return { text: `${qty(c.before?.qty ?? null)} → ${qty(c.after?.qty ?? null)} ${c.after?.unit ?? ""}`, tone: "text-warn" };
  if (c.kind === "rate")
    return { text: `${money(c.before?.unit_price, true)} → ${money(c.after?.unit_price, true)}`, tone: "text-warn" };
  return { text: `Changed: ${c.fields.join(", ")}`, tone: "text-fg-2" };
}

function LinesTable({
  version,
  flagsByLine,
  delta,
  onShow,
}: {
  version: EstimateVersionT;
  /** the current version's flags by line output id (Estimate: flagsByLine) */
  flagsByLine: Map<string, EstFlagT[]>;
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
            const fl = flagsByLine.get(l.output_id) ?? [];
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
                {delta && <td>{ch ? <span className={cx("num text-[12px] font-medium whitespace-nowrap", ch.tone)}>{ch.text}</span> : <span className="text-slate-300">—</span>}</td>}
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

function FlagCard({ f, claimId, canAct, lit, i, anchor = true }: { f: EstFlagT; claimId: string; canAct: boolean; lit: boolean; i: number; anchor?: boolean }) {
  const fd = f.finding;
  const lineRefs = new Set(f.line.refs.map((r) => JSON.stringify(r)));
  const otherRefs = f.refs.filter((r) => !lineRefs.has(JSON.stringify(r)));
  const open = isOpenFinding(fd?.status ?? "open");
  return (
    <li
      id={anchor ? flagId(f) : undefined}
      className={cx("reveal scroll-mt-12 px-5 py-4 transition-colors duration-700 sm:px-6", lit && "bg-accent-soft/70")}
      style={vars({ "--i": Math.min(i, 8) })}
    >
      <div className="flex flex-wrap items-start gap-x-4 gap-y-3">
        <span aria-hidden className={cx("mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px]", open ? "bg-warn" : "bg-line-2")} />
        <div className="min-w-[240px] flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <FlagChip category={f.category} />
            <span className="mono-id rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">{lineNo(f.line)}</span>
            <span className={cx("font-medium", open ? "text-fg" : "text-fg-2")}>{itemName(f.line)}</span>
            {f.line.room && <span className="text-[12px] text-fg-3">{f.line.room}</span>}
          </div>
          <p className="mt-1 text-[13px] text-pretty text-fg-2">{f.title}</p>
          {f.repeats && f.repeats.length > 0 && (
            <div className="mt-1.5 flex flex-wrap items-center gap-1 text-xs text-fg-3">
              <span>Also on {plural(f.repeats.length, "other line")}, one decision for all:</span>
              {f.repeats.map((x) => (
                <span key={x.output_id} className="mono-id rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2" title={x.room ?? undefined}>
                  {lineNo(x)}
                </span>
              ))}
            </div>
          )}
          <dl className="mt-3 grid gap-x-6 gap-y-2.5 text-[13px] sm:grid-cols-[minmax(0,0.8fr)_minmax(0,1fr)_minmax(0,1.3fr)]">
            <div>
              <dt className="eyebrow">Submitted</dt>
              <dd className="num mt-0.5 text-fg">{f.submitted}</dd>
            </div>
            <div>
              <dt className="eyebrow">Reference</dt>
              <dd className="num mt-0.5 text-fg">{f.reference ?? "—"}</dd>
            </div>
            <div>
              <dt className="eyebrow">Compared with</dt>
              <dd className="mt-0.5 text-pretty text-fg-2">{f.source}</dd>
            </div>
          </dl>
          <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-fg-3">
            <span className="chip">{f.rule}</span>
            <SourceButton refs={f.line.refs} documentId={f.line.document_id} title={`${lineName(f.line)} on the estimate`} value={f.submitted} label="Estimate line" />
            {otherRefs.length > 0 && <SourceButton refs={otherRefs} title={f.source} value={f.reference} label="Comparison source" />}
          </div>
          {fd?.disposition && (
            <p className="mt-2 text-xs text-fg-3">
              {titleCase(fd.status)} by {fd.disposition.by}
              {quoted(fd.disposition.reason)}
              {fd.disposition.amount ? ` · ${money(fd.disposition.amount, true)}` : ""}
            </p>
          )}
          {fd && canAct && <FindingActions f={fd} claimId={claimId} />}
        </div>
        <div className="ml-auto shrink-0 text-right">
          <div className={cx("num text-xl leading-none font-semibold", open ? "text-fg" : "text-fg-3")}>{money(f.acv_impact, true)}</div>
          <div className="mt-1 text-[11px] text-fg-3">ACV impact · {money(f.rcv_impact, true)} RCV</div>
          <div className="mt-2">
            <Pill status={fd?.status ?? "open"}>{fd?.status === "confirmed" ? "Confirmed adjustment" : open ? "Potential" : titleCase(fd?.status)}</Pill>
          </div>
        </div>
      </div>
    </li>
  );
}

/* ---------------------------------------------------------------- the calm review list (1 Dec 2026)
 * Every open item of the stage on one line (components/reviewlist): the flags by kind, with what a whole group shares
 * said once in its header; the printed totals that do not match; the rule checks; the other checks; the readings to
 * check. The rows add up to the server's count for the stage, which the tracker and the sign-off bar read too. */

const FLAG_GROUP: Record<string, string> = {
  out_of_scope: "Not in the adjuster's damage inventory",
  price: "Unit price above the price reference",
  quantity: "Quantity above the measured scope",
  duplicate: "Lines that may repeat each other",
};
const RULE_CODE = /^EST\.(L\d+|X|manual)/;
/** A rule's detail reads "Line 12 (the line's description): the facts. A caveat." The row's reason is the description,
 *  which tells the lines apart (the name already says what the rule found); the opened row shows the whole detail. */
function ruleReason(detail?: string | null): string | undefined {
  const t = detail?.trim() ?? "";
  const m = t.match(/^Line (?:row )?\S+ \(/);
  if (m) {
    let depth = 1;
    for (let i = m[0].length; i < t.length; i++) {
      if (t[i] === "(") depth++;
      else if (t[i] === ")" && --depth === 0) {
        const desc = t.slice(m[0].length, i).trim().replace(/[.\s]+$/, "");
        if (desc && desc !== "None") return desc;
        const facts = firstSentence(t.slice(i + 1).replace(/^:\s*/, ""));
        return facts && facts[0].toUpperCase() + facts.slice(1);
      }
    }
  }
  return firstSentence(t);
}
/** "Line 12" for a numbered line, the code itself otherwise ("B3"). */
const lineRef = (l: PricedLineT) => {
  const n = lineNo(l);
  return /^\d+$/.test(n) ? `Line ${n}` : n;
};

/** What every flag of a group shares (AC-037), said once in the header; each opened row still shows its own. */
function sharedOf(flags: EstFlagT[]): string | undefined {
  const same = (k: (f: EstFlagT) => string | null) => {
    const s = new Set(flags.map(k));
    return s.size === 1 ? [...s][0] : null;
  };
  const source = same((f) => (f.category === "duplicate" ? null : f.source));
  const rule = same((f) => f.rule);
  return [source && `Compared with ${source}`, rule && `Rule: ${rule}`].filter(Boolean).join(" · ") || undefined;
}

/** The row's one muted line: where the line is and, for a quantity or a price, the two numbers. */
function flagReason(f: EstFlagT): string {
  const at = [lineRef(f.line), roomName(f.line.room)].filter(Boolean).join(" · ");
  if (f.category === "quantity") return `${at} · ${f.submitted} billed, ${f.reference ?? "nothing measured"}`;
  if (f.category === "price") return `${at} · ${f.submitted}, reference ${f.reference ?? "none"}`;
  if (f.category === "duplicate") {
    // as the server words its rule: a "room" with no room name (a measurement read as the heading) is the same section
    const room = roomName(f.line.room) ?? (f.other ? roomName(f.other.room) : null);
    const where = f.within === "room" ? (room ? `both in ${room}` : "same section") : f.within ? `same ${f.within}` : null;
    return [f.other ? `${lineRef(f.other)} and ${lineRef(f.line)}` : lineRef(f.line), where].filter(Boolean).join(" · ");
  }
  return f.repeats?.length ? `${at} · and ${plural(f.repeats.length, "more line")}` : at;
}

/** The opened flag: the five AC-037 fields (submitted, reference, compared with, the rule, the impact), the two lines
 *  side by side for a possible repeat, and the sources. */
function EstFlagProof({ f }: { f: EstFlagT }) {
  const lineRefs = new Set(f.line.refs.map((r) => JSON.stringify(r)));
  const otherRefs = f.refs.filter((r) => !lineRefs.has(JSON.stringify(r)));
  return (
    <div className="space-y-3">
      {f.category === "duplicate" ? (
        <div className="flex flex-col items-stretch gap-3 md:flex-row md:items-center">
          {f.other && <LineMini l={f.other} label="Earlier line" />}
          {f.why?.length ? <WhyChips why={f.why} /> : <Copy aria-hidden className="size-4 shrink-0 self-center text-fg-3" />}
          <LineMini l={f.line} label="May repeat it" />
        </div>
      ) : (
        <dl className="grid max-w-[880px] gap-x-6 gap-y-2.5 text-[13px] sm:grid-cols-[minmax(0,0.8fr)_minmax(0,1fr)_minmax(0,1.3fr)]">
          <div>
            <dt className="eyebrow">Submitted</dt>
            <dd className="num mt-0.5 text-fg">{f.submitted}</dd>
          </div>
          <div>
            <dt className="eyebrow">Reference</dt>
            <dd className="num mt-0.5 text-fg">{f.reference ?? "—"}</dd>
          </div>
          <div>
            <dt className="eyebrow">Compared with</dt>
            <dd className="mt-0.5 text-pretty text-fg-2">{f.source}</dd>
          </div>
        </dl>
      )}
      {f.repeats && f.repeats.length > 0 && (
        <p className="flex flex-wrap items-center gap-1 text-xs text-fg-3">
          <span>Also on {plural(f.repeats.length, "other line")}, one decision for all:</span>
          {f.repeats.map((x) => (
            <span key={x.output_id} className="mono-id rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2" title={x.room ?? undefined}>
              {lineNo(x)}
            </span>
          ))}
        </p>
      )}
      <p className="max-w-[90ch] text-[12.5px] text-pretty text-fg-3">
        {f.rule}. Impact <span className="num font-medium text-fg-2">{money(f.acv_impact, true)}</span> ACV,{" "}
        <span className="num">{money(f.rcv_impact, true)}</span> RCV.
      </p>
      {f.category !== "duplicate" && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <SourceButton refs={f.line.refs} documentId={f.line.document_id} title={`${lineName(f.line)} on the estimate`} value={f.submitted} label="Estimate line" />
          {otherRefs.length > 0 && <SourceButton refs={otherRefs} title={f.source} value={f.reference} label="Comparison source" />}
        </div>
      )}
    </div>
  );
}

function estFlagRow(f: EstFlagT): ReviewRowVM {
  const fd = f.finding;
  const base = fd ? findingRow(fd) : undefined;
  const waiting = fd?.status === "under_review" || fd?.status === "evidence_requested";
  return {
    key: fd?.id ?? flagId(f),
    tone: "warn",
    name: f.category === "duplicate" ? (f.shared ?? itemName(f.line)) : itemName(f.line),
    full: f.title,
    reason: waiting ? base?.reason : flagReason(f),
    amount: f.acv_impact,
    open: isOpenFinding(fd?.status ?? "open"),
    finding: base?.finding,
    deduct: base?.deduct,
    decision: base?.decision,
    panel: () => <EstFlagProof f={f} />,
    how: fd ? () => <FindingHow f={fd} /> : undefined,
  };
}

/** The printed totals that do not match the lines, by their finding (one per check), with the two numbers. */
function totalRows(v: EstimateViewT): ReviewRowVM[] {
  const used = new Set<string>();
  const rows = v.findings
    .filter((f) => f.code.startsWith("EST.reconcile.") && (isOpenFinding(f.status) || byPerson(f)))
    .map((f) => {
      const x = v.reconciliation.find((r) => `EST.reconcile.${r.code}` === f.code);
      if (x) used.add(x.code);
      const both = x && !(x.printed === null && x.computed === null);
      return genericRow(f, {
        tone: "danger",
        name: x ? (x.code === "lines" ? "Quantity × unit price does not give the total on some lines" : `${x.label} does not match the lines`) : f.title,
        reason: both ? `Printed ${money(x.printed, true)}, computed from the lines ${money(x.computed, true)}` : undefined,
        panel: x
          ? () => (
              <div className="space-y-2">
                <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{x.basis}</p>
                {x.refs.length > 0 && <SourceButton refs={x.refs} title={x.label} value={money(x.printed, true)} />}
              </div>
            )
          : undefined,
      });
    });
  // a check that fails without a finding (an older reading): shown, with nothing to decide
  for (const x of v.reconciliation.filter((r) => r.ok === false && !used.has(r.code)))
    rows.push({
      key: `recon-${x.code}`,
      tone: "danger",
      name: x.code === "lines" ? "Quantity × unit price does not give the total on some lines" : `${x.label} does not match the lines`,
      reason: x.printed === null && x.computed === null ? x.basis : `Printed ${money(x.printed, true)}, computed from the lines ${money(x.computed, true)}`,
      open: true,
      panel: () => (
        <div className="space-y-2">
          <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{x.basis}</p>
          {x.refs.length > 0 && <SourceButton refs={x.refs} title={x.label} value={money(x.printed, true)} />}
        </div>
      ),
    });
  return rows;
}

function Discrepancies({ flags, claimId, canAct, lit }: { flags: EstFlagT[]; claimId: string; canAct: boolean; lit: string | null }) {
  if (!flags.length)
    return (
      <Empty icon={<ListChecks className="size-6" />} title="No discrepancies">
        Quantities, prices and scope on the current version are within the {"RS-DEMO-1"} checks.
      </Empty>
    );
  return (
    <ul className="divide-y divide-line">
      {flags.map((f, i) => (
        <FlagCard key={flagId(f)} f={f} claimId={claimId} canAct={canAct} lit={lit === flagId(f)} i={i} />
      ))}
    </ul>
  );
}

/** One line of a pair (bills-v1, 1 Dec 2026): what it bills for first ("Paints the walls"), then its own words, its
 *  room as a chip (it was a tooltip), its amounts and its source. */
function LineMini({ l, label }: { l: PricedLineT; label: string }) {
  const what = l.bills?.what;
  return (
    <div className="min-w-0 flex-1 rounded-xl bg-surface-2 p-4 shadow-[0_0_0_1px_var(--bd)]">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="eyebrow">{label}</span>
        <span className="mono-id rounded-md bg-surface px-1.5 py-0.5 text-[11px] font-medium text-fg-2 ring-1 ring-line ring-inset">{lineNo(l)}</span>
        {roomName(l.room) && <span className="chip">{roomName(l.room)}</span>}
      </div>
      <div className="mt-1.5 text-[14px] leading-snug font-medium text-pretty text-fg">{what ?? itemName(l)}</div>
      {what && (
        <div className="mt-0.5 truncate text-[12.5px] text-fg-3" title={l.description ?? undefined}>
          “{itemName(l)}”
        </div>
      )}
      <div className="mt-2 flex items-baseline justify-between gap-3 text-[13px] text-fg-2">
        <span className="num">
          {qty(l.qty)} {l.unit} × {money(l.unit_price, true)}
        </span>
        <Amt v={l.total} strong />
      </div>
      <div className="mt-2">
        <SourceButton refs={l.refs} documentId={l.document_id} title={lineTitle(l)} value={money(l.total, true)} />
      </div>
    </div>
  );
}

/** Why the two lines read as one charge billed twice, between them: a tick where they agree, a cross where they
 *  differ, a dash where the estimate does not show it (no room or section). Beside the lines (md and up) the column
 *  must not wrap: a wrapping flex column sizes its line to the widest chip's text, not to the column, so a long room
 *  name ("WALLS, CEILING, CABINETS & TRIM") widened every chip past the column and under the next line (1 Dec). Held
 *  to the column, each detail truncates and the chip's title gives it in full. */
function WhyChips({ why }: { why: WhyChipT[] }) {
  return (
    <ul
      aria-label="Why they may be one charge"
      className="flex shrink-0 flex-wrap justify-center gap-1.5 self-center md:w-[168px] md:flex-col md:flex-nowrap md:items-stretch md:gap-1 lg:w-[184px]"
    >
      {why.map((w) => (
        <li
          key={w.label}
          title={w.detail}
          className={cx(
            "flex min-w-0 items-start gap-1.5 rounded-lg px-2 py-1 text-[11.5px] ring-1",
            w.ok === true ? "bg-warn-soft/60 text-fg ring-[color-mix(in_oklab,var(--am)_30%,transparent)]" : "bg-surface text-fg-3 ring-line",
          )}
        >
          {w.ok === true ? (
            <CircleCheck className="mt-px size-3.5 shrink-0 text-warn" aria-hidden />
          ) : w.ok === false ? (
            <CircleX className="mt-px size-3.5 shrink-0" aria-hidden />
          ) : (
            <CircleMinus className="mt-px size-3.5 shrink-0" aria-hidden />
          )}
          <span className="min-w-0">
            <span className="font-medium">{w.label}</span>
            <span className="sr-only">{w.ok === true ? ": yes" : w.ok === false ? ": no" : ": not shown"}</span>
            <span className="block truncate text-[11px] text-fg-3 max-md:hidden">{w.detail}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/** A line in the look-alike list: what it bills for, its words, room, amount and source. */
function BriefLine({ l }: { l: BriefLineT }) {
  return (
    <div className="min-w-0">
      <div className="text-[13px] leading-snug font-medium text-pretty text-fg">{l.what ?? itemName(l)}</div>
      <div className="mt-0.5 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-fg-3">
        <span className="mono-id">{lineNo(l)}</span>
        {l.what && <span className="min-w-0 truncate">“{itemName(l)}”</span>}
        {roomName(l.room) && <span className="chip">{roomName(l.room)}</span>}
        <Amt v={l.total} />
        <SourceButton refs={l.refs} documentId={l.document_id} title={lineTitle(l)} value={money(l.total, true)} />
      </div>
    </div>
  );
}

/** bills-v1: the pairs the old word check called repeats that bill for different things. Checked, not flagged, and
 *  folded: nothing to decide, but a reviewer can see why each one is not a repeat. */
function LookAlikes({ pairs, count }: { pairs: CheckedPairT[]; count: number }) {
  if (!count) return null;
  return (
    <div className="border-t border-line px-5 py-2">
      <Disclosure plain title="Look alike, different work" summary={`${plural(count, "pair")}, not flagged`}>
        <p className="text-[12.5px] text-pretty text-fg-3">
          Their words are close, so the earlier word check called them repeats. Each pair bills for different work or a different item, so neither line is flagged.
        </p>
        <ul className="mt-2.5 divide-y divide-line rounded-xl ring-1 ring-line">
          {pairs.map((p) => (
            <li key={`${p.other.output_id}-${p.line.output_id}`} className="grid gap-x-4 gap-y-2 px-3.5 py-3 md:grid-cols-2">
              <BriefLine l={p.other} />
              <BriefLine l={p.line} />
              <p className="text-[12.5px] text-pretty text-fg-2 md:col-span-2">
                <span className="font-medium text-fg">Not a repeat: </span>
                {p.reason}
              </p>
            </li>
          ))}
        </ul>
        {count > pairs.length && <p className="mt-2 text-[12px] text-fg-3">The first {pairs.length} of {count} are listed.</p>}
      </Disclosure>
    </div>
  );
}

/** `lit`: the pair a flag chip in the line list opened, outlined for a moment: 4 px out, so the outline clears the two
 * line boxes and the buttons under them. `anchor`: off where the same pairs are listed twice on the page ("Needs you"),
 * so each id stays unique. Each pair leads with what both lines bill for (its title), then the two lines with the
 * reasons between them (bills-v1). */
function Duplicates({
  flags,
  claimId,
  canAct,
  lit = null,
  anchor = true,
  checked,
  checkedCount = 0,
}: {
  flags: EstFlagT[];
  claimId: string;
  canAct: boolean;
  lit?: string | null;
  anchor?: boolean;
  checked?: CheckedPairT[];
  checkedCount?: number;
}) {
  const alike = checked && checkedCount > 0 ? <LookAlikes pairs={checked} count={checkedCount} /> : null;
  if (!flags.length)
    return (
      <>
        <Empty icon={<Copy className="size-6" />} title="No duplicate lines">
          No two lines of this version bill for the same work on the same item.
        </Empty>
        {alike}
      </>
    );
  return (
    <>
      <ul className="space-y-6 p-5">
        {flags.map((f, i) => (
          <li
            key={flagId(f)}
            id={anchor ? flagId(f) : undefined}
            className={cx(
              "reveal scroll-mt-12 rounded-xl outline-2 outline-offset-4 transition-[outline-color] duration-700",
              lit === flagId(f) ? "outline-accent/50" : "outline-transparent",
            )}
            style={vars({ "--i": i })}
          >
            <div className="mb-2.5 flex flex-wrap items-start justify-between gap-x-3 gap-y-1 px-1">
              <h4 className="min-w-0 flex-1 basis-[260px] text-[14px] leading-snug font-medium text-pretty text-fg">{f.title}</h4>
              {f.finding && <Pill status={f.finding.status} />}
            </div>
            <div className="flex flex-col items-stretch gap-3 md:flex-row md:items-center">
              {f.other && <LineMini l={f.other} label="Earlier line" />}
              {f.why?.length ? <WhyChips why={f.why} /> : <Copy aria-hidden className="size-4 shrink-0 self-center text-fg-3" />}
              <LineMini l={f.line} label="May repeat it" />
            </div>
            <div className="mt-2.5 px-1 text-xs text-fg-3">
              {f.rule}. Potential impact <b className="text-fg">{money(f.acv_impact, true)}</b> ACV.
            </div>
            {f.finding && canAct && <FindingActions f={f.finding} claimId={claimId} />}
          </li>
        ))}
      </ul>
      {alike}
    </>
  );
}

const SCOPE: Record<ScopeRowT["status"], { label: string; tone: "green" | "slate" | "red" | "amber" }> = {
  in_scope: { label: "In the adjuster's scope", tone: "green" },
  general: { label: "General conditions", tone: "slate" },
  no_match: { label: "No matching damage item", tone: "red" },
  pre_existing_only: { label: "Pre-existing damage only", tone: "amber" },
  not_covered: { label: "Decided not covered", tone: "red" },
};

function ScopeCheck({ rows, waits }: { rows: ScopeRowT[]; waits?: ScopeWaitsT | null }) {
  const out = rows.filter((r) => r.status !== "in_scope" && r.status !== "general").length;
  if (waits)
    return (
      <div className="flex items-start gap-3 px-5 py-5">
        <span aria-hidden className="mt-px grid size-6 shrink-0 place-items-center rounded-full bg-surface-3 text-fg-3">
          <Hourglass className="size-3.5" />
        </span>
        <div className="min-w-0">
          <p className="text-[14px] font-medium text-fg">{waits.title}</p>
          <p className="mt-0.5 text-[13px] text-pretty text-fg-2">{waits.detail}</p>
        </div>
      </div>
    );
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
                  <tr key={`${b.code}-${i}`} className={cx("reveal align-top", b.within === false && "bg-warn-soft/40")} style={vars({ "--i": Math.min(i, 14) })}>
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
  rate: { label: "Rate", tone: "amber" },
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
  // the prototype's two views of the Estimate Report: Review (default, every older link lands here) and Rule Checks
  const view = params.get("view") === "rules" ? "rules" : "review";
  const [lit, setLit] = useState<string | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(() => params.has("tab"));
  const q = useQuery({
    queryKey: ["claim", c.id, "estimate"],
    queryFn: () => api.get<EstimateViewT>(`/api/claims/${c.id}/estimate`),
  });
  const v = q.data;
  // PRD v2.1 §11: the review view (legacy rules, changes only, action panel) beside the existing checks below
  const rvq = useEstimateReview(c.id, params.get("v"), params.get("cmp"));
  const rv = rvq.data;
  // rooms-v1 (2 Dec 2026): the estimate against the adjuster report, room by room; no tab while ROOMS is off
  const roomsQ = useRooms(c.id);
  const rooms = roomsQ.data?.enabled ? roomsQ.data : null;
  const draft = useEstDraft(rv?.lines ?? []);
  const save = useSaveEstimateChanges(c.id);
  const [editing, setEditing] = useState<EstLineT | null>(null);
  const [adding, setAdding] = useState(false);
  const current = v?.versions.find((x) => x.current) ?? v?.versions.at(-1);
  const version = v?.versions.find((x) => x.label === params.get("v")) ?? current;
  const vIdx = v && version ? v.versions.indexOf(version) : -1;
  const compareLabel = params.has("cmp") ? (params.get("cmp") ?? "") : vIdx > 0 && v ? v.versions[vIdx - 1].label : "";
  const delta = useMemo(
    () => (v && version ? (v.deltas.find((d) => d.from === compareLabel && d.to === version.label) ?? null) : null),
    [v, version, compareLabel],
  );
  // each flag on the lines it covers, by line id: a scope flag also covers its item's repeats in the other rooms, and a
  // duplicate both lines of its pair. Keyed by code until 30 Nov, when every line without a code shared the key "" and
  // so showed every flag of every other such line. The flags are the current version's, like "Needs you".
  const flagsByLine = useMemo(() => {
    const m = new Map<string, EstFlagT[]>();
    if (version?.current)
      for (const f of v?.flags ?? []) {
        const ids = [f.line.output_id, ...(f.repeats ?? []).map((x) => x.output_id)];
        if (f.category === "duplicate" && f.other) ids.push(f.other.output_id);
        for (const id of new Set(ids)) m.set(id, [...(m.get(id) ?? []), f]);
      }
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
  const openTab = (k: Tab) => {
    set({ tab: k === "lines" ? null : k });
    setDetailsOpen(true);
    scrollToDetails();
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
  const show = (f: EstFlagT) => {
    set({ tab: f.category === "duplicate" ? "duplicates" : "discrepancies" });
    setDetailsOpen(true);
    setLit(flagId(f));
  };
  const isOpen = (f: EstFlagT) => isOpenFinding(f.finding?.status ?? "open");
  const dups = v.flags.filter((f) => f.category === "duplicate");
  const others = v.flags.filter((f) => f.category !== "duplicate");
  const openOthers = others.filter(isOpen);
  const openDups = dups.filter(isOpen);
  const openFlags = openOthers.length + openDups.length;
  // lines-v1: only what is not sure needs a person. The lines whose reading is in doubt (qty × price ≠ total, an amount
  // not printed where the line points), each kind of flag as one group with its money, the legacy rule exceptions last
  const unsure = rv && version?.current !== false ? rv.lines.filter(isUnsure) : [];
  // the per-line arithmetic check ("check 3") names the lines "Readings to check" lists with their reason: it is not a
  // printed total of its own while those lines are listed
  const failing = v.reconciliation.filter((x) => x.ok === false && !(x.code === "lines" && unsure.length > 0));
  const reconciled = v.reconciliation.filter((x) => x.ok === true).length;
  const scopeOut = v.scope.filter((r) => r.status !== "in_scope" && r.status !== "general").length;
  const h = version?.header;
  const t = v.summary.total;
  const done = isDone(v.stage.status);

  const canEdit = canAct && !!rv?.can_edit;
  const potential = (cat: string) => v.summary.by_category.find((x) => x.category === cat)?.under_review ?? null;

  // calm review (1 Dec 2026): one list, one count (the server's, which the tracker and the sign-off bar read too)
  const st = c.stages.find((x) => x.key === "estimate");
  const progress = stageProgress(c.stages, "estimate");
  const counted = !!progress && progress.total > 0;
  const listed = (f: EstFlagT) => isOpen(f) || (!!f.finding && byPerson(f.finding));
  const flagGroups: ReviewGroupVM[] = (["out_of_scope", "price", "quantity", "duplicate"] as const)
    .map((cat) => {
      const fs = v.flags.filter((f) => f.category === cat && listed(f));
      return { key: `flags-${cat}`, label: FLAG_GROUP[cat], shared: sharedOf(fs), total: potential(cat), totalNote: "potential", rows: fs.map(estFlagRow), bulk: true };
    })
    .filter((g) => g.rows.length > 0)
    .sort((a, b) => Number(b.total ?? 0) - Number(a.total ?? 0));
  const flagIds = new Set(v.flags.map((f) => f.finding?.id).filter(Boolean));
  const decidable = (f: FindingT) => !flagIds.has(f.id) && (isOpenFinding(f.status) || byPerson(f));
  // the rule checks: each with its rule and, when it points at a line, that line's actions (correct, set aside)
  const hitOf = new Map<string, { r: RuleResultT; h: RuleHitT }>();
  for (const r of rv?.rules ?? []) for (const x of r.hits) if (x.finding) hitOf.set(x.finding.id, { r, h: x });
  const lineActs = (outputId: string | null, refs: RuleHitT["refs"]) => {
    const l = outputId ? rv?.lines.find((x) => x.output_id === outputId) : undefined;
    return l ? <LineActions line={draft.view(l)} refs={refs} canEdit={canEdit} draft={draft} onEdit={setEditing} /> : null;
  };
  const ruleRows: ReviewRowVM[] = [
    ...v.findings
      .filter((f) => RULE_CODE.test(f.code) && decidable(f))
      .map((f) => {
        const hit = hitOf.get(f.id);
        return genericRow(f, {
          ...(f.status === "open" ? { reason: ruleReason(f.detail) } : {}),
          panel: () => (
            <div className="space-y-2.5">
              <FindingProof f={f} />
              {hit && lineActs(hit.h.output_id, hit.h.refs)}
            </div>
          ),
          how: () => (
            <div className="space-y-1.5">
              {hit && (
                <p className="text-xs text-fg-3">
                  Rule {hit.r.no} · {hit.r.name}
                </p>
              )}
              <FindingHow f={f} />
            </div>
          ),
        });
      }),
    // a rule hit without a finding (an older run): shown with its line's actions, nothing to decide
    ...(rv?.rules ?? []).flatMap((r) =>
      r.hits
        .filter((x) => !x.finding)
        .map(
          (x): ReviewRowVM => ({
            key: `hit-${r.id}-${x.output_id ?? x.line ?? ""}-${x.title}`,
            tone: x.severity === "low" ? "muted" : "warn",
            name: x.title,
            reason: ruleReason(x.detail),
            open: true,
            panel: () => (
              <div className="space-y-2.5">
                {x.detail && <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{x.detail}</p>}
                <SourceButton refs={x.refs} title={x.title} value={x.value ? money(x.value, true) : undefined} />
                {lineActs(x.output_id, x.refs)}
              </div>
            ),
            how: () => (
              <p className="text-xs text-fg-3">
                Rule {r.no} · {r.name}
              </p>
            ),
          }),
        ),
    ),
  ];
  const totals = totalRows(v);
  // rooms-v1: the room flags as one group, each a click away from its room's two sides
  const isRoom = (f: FindingT) => f.code.startsWith("ROOM.");
  const roomRows = v.findings
    .filter((f) => isRoom(f) && decidable(f))
    .map((f) =>
      genericRow(f, {
        panel: () => (
          <div className="space-y-2.5">
            <FindingProof f={f} />
            {rooms && (
              <button type="button" className={btnClass("secondary", "sm")} onClick={() => openTab("rooms")}>
                Open in Rooms <ArrowRight className="size-3.5" aria-hidden />
              </button>
            )}
          </div>
        ),
      }),
    );
  const otherRows = v.findings.filter((f) => decidable(f) && !isRoom(f) && !f.code.startsWith("EST.reconcile.") && !RULE_CODE.test(f.code)).map((f) => genericRow(f));
  // the readings to check, by document; the current version's row opens its lines read with doubt, to correct in place
  // the server counts every reading of the document that waits for a person; the lines below are the ones whose numbers
  // do not agree, which can be corrected here: the sentence says both, so the row's count and the panel never disagree
  const docReads = (docId: string) => (st?.readings ?? []).find((d) => d.document_id === docId)?.n ?? 0;
  const reads = readingsGroup(c.id, st, (docId) =>
    rv && unsure.length > 0 && docId === version?.document_id
      ? () => (
          <div className="space-y-3">
            <p className="max-w-[80ch] text-[13px] text-pretty text-fg-2">
              {plural(unsure.length, "line")} below {unsure.length === 1 ? "was" : "were"} read with doubt
              {rv.proof?.ok ? ", and the lines still add up to the printed total" : ""}. Correct {unsure.length === 1 ? "it" : "them"} here, or open the document
              to check {docReads(docId) > 1 ? `all ${docReads(docId)} readings` : "the reading"}.
            </p>
            <div className="overflow-hidden rounded-xl ring-1 ring-line">
              <UnsureLines lines={unsure} canEdit={canEdit} draft={draft} onEdit={setEditing} />
            </div>
            <Link to={`/claims/${c.id}/documents/${docId}`} className={btnClass("secondary", "sm")}>
              Open the document <ArrowRight className="size-3.5" aria-hidden />
            </Link>
          </div>
        )
      : undefined,
  );
  const groups: ReviewGroupVM[] = [
    ...(totals.length
      ? [{ key: "totals", label: "Printed totals that do not match the lines", shared: "Each printed total against the sum of the lines it covers", rows: totals }]
      : []),
    ...flagGroups,
    ...(roomRows.length
      ? [{ key: "rooms", label: "Room by room", shared: "The estimate against the adjuster report. An amount is at stake, not a saving", rows: roomRows }]
      : []),
    ...(ruleRows.length ? [{ key: "rules", label: "Rule checks", shared: "The estimate rules a person confirms by hand", rows: ruleRows }] : []),
    ...(otherRows.length ? [{ key: "other", label: "Other checks", rows: otherRows }] : []),
    ...(reads ? [reads] : []),
  ];
  const openKeys = new Set(groups.flatMap((g) => g.rows.filter((r) => r.open).map((r) => r.key)));
  const openN = progress ? progress.open : openKeys.size;
  const readN = (st?.readings ?? []).reduce((n, d) => n + d.n, 0);
  const todo = [openN - readN > 0 && `${plural(openN - readN, "item")} to decide`, readN > 0 && `${plural(readN, "reading")} to check`].filter(Boolean).join(" and ");
  const lead = !version
    ? "No estimate on this claim yet. When a repair estimate is uploaded and read, its line items, totals and version changes appear here."
    : [
        `${version.label}${version.current ? "" : " (an earlier version)"}: ${h?.acv?.value ? `${money(h.acv.value)} ACV` : "no ACV printed"} on ${plural(version.lines.length, "line")}.`,
        openN > 0
          ? `${todo}${openFlags ? `, including ${money(t.under_review)} of potential variance. It is not savings until a reviewer confirms it` : ""}.`
          : `All decided, ${money(t.confirmed)} confirmed for the settlement.${done ? "" : " Ready to sign off."}`,
      ]
        .filter(Boolean)
        .join(" ");

  const needs = !version ? (
    <ul>
      <NeedRow
        tone="accent"
        title="No estimate yet"
        detail="Upload the repair estimate in Documents. When it is read, its line items are checked against the adjuster's scope, a price reference and any earlier version."
        actions={
          <Link to={`/claims/${c.id}/documents`} className={btnClass("secondary", "sm")}>
            Open documents
          </Link>
        }
      />
    </ul>
  ) : undefined;
  const needsCount = !version ? 1 : openKeys.size;

  return (
    <StageScreen
      checks={{ claimId: c.id, stage: c.stages.find((s) => s.key === "estimate") }}
      title="Estimate Report Overview"
      reviewTitle="Review"
      views={
        <Tabs<"rules" | "review">
          value={view}
          onChange={(k) => set({ view: k === "review" ? null : k, rc: null })}
          tabs={[
            { key: "rules", label: "Rule Checks" },
            { key: "review", label: "Review" },
          ]}
        />
      }
      replace={
        view === "rules" ? (
          <section className="card reveal overflow-hidden">
            <RuleChecks claimId={c.id} canAct={canAct} cat={params.get("rc")} onCat={(k) => set({ rc: k })} />
          </section>
        ) : undefined
      }
      status={v.stage.status}
      lead={lead}
      aside={
        version && (
          <Link to={`/claims/${c.id}/documents/${version.document_id}`} className={btnClass("secondary", "sm")}>
            <FileText className="size-3.5" aria-hidden /> Estimate
          </Link>
        )
      }
      needs={needs}
      needsCount={needsCount}
      progress={progress}
      list={<ReviewList dock claimId={c.id} groups={groups} canAct={canAct} quick={quickOn(c.stages)} />}
      allClear={done ? null : `Nothing here needs you. Every flag is decided and the totals match the lines.`}
      before={
        rv && rv.versions.length > 0 ? (
          <>
            <EstimateHeader d={rv} onVersion={(l) => set({ v: l === current?.label ? null : l, cmp: null })} onCompare={(l) => set({ cmp: l || "none" })} />
            <ProofLine proof={rv.proof} setAside={rv.set_aside} waits={v.scope_waits} />
          </>
        ) : undefined
      }
      after={
        rv && (rv.breakdown || rv.diff) ? (
          <>
            {rv.breakdown && <Breakdown b={rv.breakdown} lines={rv.lines} />}
            {rv.diff && (
              <ChangesOnly
                diff={rv.diff}
                onViewAll={() => {
                  set({ tab: null });
                  setDetailsOpen(true);
                  scrollToDetails();
                }}
              />
            )}
          </>
        ) : undefined
      }
      detailsSummary={version ? "Every line, every flag, the scope and price checks, version changes and the totals" : undefined}
      detailsOpen={detailsOpen}
      onDetailsOpen={setDetailsOpen}
      details={
        version ? (
          <>
            <section className="card overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
                <Tabs<Tab>
                  value={tab}
                  onChange={(key) => set({ tab: key === "lines" ? null : key })}
                  tabs={[
                    { key: "lines", label: "All line items", count: rv?.lines.length ?? version.lines.length },
                    ...(rooms ? [{ key: "rooms" as Tab, label: "Rooms", count: rooms.stats.open_flags || undefined }] : []),
                    ...(rv ? [{ key: "rules" as Tab, label: "Rule results", count: rv.rules.length }] : []),
                    { key: "discrepancies", label: "Discrepancies", count: others.length || undefined },
                    { key: "duplicates", label: "Duplicates", count: dups.length || undefined },
                    { key: "scope", label: "Scope", count: scopeOut || undefined },
                    { key: "prices", label: "Prices" },
                    { key: "changes", label: v.deltas.length ? `Changes ${v.deltas.at(-1)?.from} → ${v.deltas.at(-1)?.to}` : "Changes" },
                    { key: "totals", label: "Totals" },
                  ]}
                />
                {!version.current && tab !== "lines" && tab !== "changes" && <span className="text-xs text-warn">Checks run on the current version ({current?.label})</span>}
              </div>
              <div key={tab} className="anim-fade">
                {tab === "lines" &&
                  (rv ? (
                    <AllLines
                      lines={rv.lines}
                      canEdit={canEdit}
                      draft={draft}
                      onEdit={setEditing}
                      onAddFinding={() => setAdding(true)}
                      context={rv.context}
                      flagsByLine={flagsByLine}
                      onShowFlag={show}
                    />
                  ) : (
                    <LinesTable version={version} flagsByLine={flagsByLine} delta={delta} onShow={show} />
                  ))}
                {tab === "rooms" && <RoomsTab claimId={c.id} canAct={canAct} onOpenTab={(k) => set({ tab: k })} />}
                {tab === "rules" && rv && <RuleLedger rules={rv.rules} />}
                {tab === "discrepancies" && <Discrepancies flags={others} claimId={c.id} canAct={canAct} lit={lit} />}
                {tab === "duplicates" && <Duplicates flags={dups} claimId={c.id} canAct={canAct} lit={lit} checked={v.checked} checkedCount={v.checked_count ?? 0} />}
                {tab === "scope" && <ScopeCheck rows={v.scope} waits={v.scope_waits} />}
                {tab === "prices" && <Prices v={v} />}
                {tab === "changes" && <Changes deltas={v.deltas} />}
                {tab === "totals" && (
                  <div className="grid divide-line lg:grid-cols-12 lg:divide-x max-lg:divide-y">
                    <div className="lg:col-span-7">
                      <Reconciliation v={v} />
                    </div>
                    <div className="p-5 lg:col-span-5">
                      <h3 className="text-[13.5px] font-semibold text-fg">Variance by category</h3>
                      <p className="mt-0.5 mb-4 text-xs text-fg-3">ACV impact on the current version. Only confirmed amounts reach the settlement.</p>
                      <CategoryBreakdown
                        rows={v.summary.by_category}
                        colors={COLORS}
                        empty="No flags on the current version"
                        onPick={(key) => set({ tab: key === "duplicate" ? "duplicates" : key === "out_of_scope" ? "scope" : "discrepancies" })}
                      />
                    </div>
                  </div>
                )}
              </div>
            </section>
          </>
        ) : null
      }
      bar={
        <>
        {rv && (
          <>
            <SaveBar draft={draft} lines={rv.lines} busy={save.isPending} error={save.error} onSave={(reason) => save.mutate({ draft: draft.draft, reason }, { onSuccess: draft.clear })} />
            <EditLineModal line={editing} onClose={() => setEditing(null)} draft={draft} />
            <AddFindingModal open={adding} onClose={() => setAdding(false)} lines={rv.lines} onAdd={draft.addFinding} />
          </>
        )}
        <StageBar
          claimId={c.id}
          stage="estimate"
          status={v.stage.status}
          completedAt={v.stage.completed_at}
          note={v.stage.note}
          locked={c.locked}
          progress={progress}
          hint={
            counted ? (
              <span className="text-fg-3">· {openFlags ? `${money(t.under_review, true)} potential` : `${money(t.confirmed, true)} confirmed`}</span>
            ) : (
              <span className={cx(openFlags ? "text-warn" : "text-fg-2")}>
                {openFlags
                  ? `${plural(openFlags, "flag")} to decide · ${money(t.under_review, true)} potential`
                  : `All flags decided · ${money(t.confirmed, true)} confirmed for the settlement`}
              </span>
            )
          }
        />
        </>
      }
    />
  );
}
