/** Shared pieces of the money screens (estimate, invoices & financials, settlement).
 *  Amounts arrive as exact decimal strings and are only formatted here: the browser never does money arithmetic. */
import type { ReactNode } from "react";
import { useState } from "react";
import { Link } from "react-router";
import { ArrowRight, ChevronRight, Copy, FileText, MapPinOff, ScanText, Tag, TrendingUp } from "lucide-react";
import type { CategoryAmountsT, FlagCategory } from "../types";
import type { BridgeRowT, RowStatus } from "../types/settlement";
import { money, titleCase } from "../format";
import { SourceButton } from "./Evidence";
import { useMounted, vars } from "./motion";
import { FindingActions, isOpenFinding } from "./review";
import { STATUS_LABEL, cx, type Tone } from "./ui";

export const FLAG: Record<FlagCategory, { short: string; label: string; tone: Tone; color: string; icon: typeof Tag }> = {
  quantity: { short: "Quantity ↑", label: "Quantity", tone: "amber", color: "#f59e0b", icon: TrendingUp },
  price: { short: "Price ↑", label: "Unit price", tone: "teal", color: "#0d9488", icon: Tag },
  duplicate: { short: "Duplicate", label: "Duplicate", tone: "sky", color: "#0ea5e9", icon: Copy },
  out_of_scope: { short: "Out of scope", label: "Scope", tone: "red", color: "#f43f5e", icon: MapPinOff },
};

/** `title`: the tooltip, such as the flag's own title; a chip that opens its flag says so when none is given. `status`:
 * its finding's status. A decided flag is dimmed and says its status in words on a line under the chip, so it reads
 * where there is no tooltip (a phone, a screen reader). Under the label, not after it: after it, the line list's Flags
 * column grew from 120 to 183 px and the table scrolled sideways at 1280 px (30 Nov). `hit`: on a phone, a 44 px tap
 * area around a chip that opens its flag, without changing how it looks (index.css hit-44). Its button is drawn 36 px
 * tall there, so two chips 8 px apart never share a tap area. */
export function FlagChip({
  category,
  onClick,
  className,
  title,
  status,
  hit,
}: {
  category: FlagCategory;
  onClick?: () => void;
  className?: string;
  title?: string;
  status?: string;
  hit?: boolean;
}) {
  const f = FLAG[category];
  const decided = status && !isOpenFinding(status) ? (STATUS_LABEL[status] ?? titleCase(status)) : null;
  // a category, not a status: a neutral chip keyed by the same colour as the category charts. On one line, so a table's
  // narrow column never breaks "Out of scope" in two
  const body = (
    <span className={cx("chip gap-1.5 whitespace-nowrap", decided && "opacity-60", className)} title={onClick ? undefined : title}>
      <span aria-hidden className="size-1.5 rounded-[1.5px]" style={{ background: f.color }} />
      {f.short}
    </span>
  );
  const chip = onClick ? (
    <button
      type="button"
      onClick={onClick}
      className={cx("press rounded-md focus-visible:outline-2 focus-visible:outline-accent", hit && "max-md:hit-44 max-md:inline-flex max-md:min-h-9 max-md:items-center")}
      title={title ?? "Show this flag"}
    >
      {body}
    </button>
  ) : (
    body
  );
  if (!decided) return chip;
  return (
    <span className="inline-flex flex-col items-start">
      {chip}
      <span className="text-[11.5px] text-fg-3">{decided}</span>
    </span>
  );
}

/** Amount with tabular figures; negatives in accounting brackets. */
export function Amt({ v, cents = true, className, strong }: { v: string | null | undefined; cents?: boolean; className?: string; strong?: boolean }) {
  return <span className={cx("num whitespace-nowrap", strong && "font-semibold text-fg", className)}>{money(v, cents)}</span>;
}

/** A decimal string shown with an explicit sign, e.g. +$1,200.00 or −$788.00. */
export function Signed({ v, cents = true, className }: { v: string | null | undefined; cents?: boolean; className?: string }) {
  if (v === null || v === undefined || v === "") return <span className="text-slate-400">—</span>;
  const neg = v.startsWith("-");
  const zero = /^-?0*(\.0*)?$/.test(v);
  return (
    <span className={cx("num whitespace-nowrap", zero ? "text-slate-400" : neg ? "text-emerald-700" : "text-amber-700", className)}>
      {zero ? "" : neg ? "−" : "+"}
      {money(neg ? v.slice(1) : v, cents)}
    </span>
  );
}

/** How the rows of a document were read: the PDF text layer (exact), or the vision model (check against the page). */
export function ReadMethod({ methods, ocr }: { methods: { layout: number; model: number }; ocr?: boolean }) {
  const n = methods.layout + methods.model;
  if (!n) return null;
  const exact = methods.layout === n;
  return (
    <span
      className={cx("chip", !exact && "bg-warn-soft text-warn")}
      title={
        exact
          ? "Each row was parsed from the PDF's own text layer, then checked: quantity × unit price = total."
          : `${methods.model} row(s) were read by the local vision model${ocr ? " from a scanned or photographed page" : ""}. Check them against the page.`
      }
    >
      {exact ? <FileText className="size-3" /> : <ScanText className="size-3" />}
      {exact ? `${n} rows from the PDF text` : `${methods.model} of ${n} rows read by AI`}
    </span>
  );
}

/** Potential vs confirmed amounts per category (AC-046: potential is never shown as savings). */
export function CategoryBreakdown({
  rows,
  colors,
  empty = "Nothing flagged",
  onPick,
}: {
  rows: CategoryAmountsT[];
  colors: Record<string, string>;
  empty?: ReactNode;
  onPick?: (category: string) => void;
}) {
  const mounted = useMounted();
  const shown = rows.filter((r) => r.counts.open + r.counts.confirmed + r.counts.closed > 0);
  if (!shown.length) return <p className="py-6 text-center text-sm text-slate-500">{empty}</p>;
  return (
    <ul className="space-y-3.5">
      {shown.map((r, i) => {
        const Tag = onPick ? "button" : "div";
        const total = r.counts.open + r.counts.confirmed + r.counts.closed;
        return (
          <li key={r.category} className="reveal" style={vars({ "--i": i })}>
            <Tag
              type={onPick ? "button" : undefined}
              onClick={onPick ? () => onPick(r.category) : undefined}
              className={cx("group block w-full text-left", onPick && "cursor-pointer")}
            >
              <div className="flex items-baseline justify-between gap-3 text-[13px]">
                <span className="flex min-w-0 items-center gap-2 text-slate-700 group-hover:text-ink">
                  <span className="size-2 shrink-0 rounded-full" style={{ background: colors[r.category] ?? "#94a3b8" }} />
                  <span className="truncate">{r.label}</span>
                  <span className="text-[11px] text-slate-400 tabular">{total}</span>
                </span>
                <Amt v={r.under_review} strong />
              </div>
              <div className="mt-1.5 flex h-1.5 gap-px overflow-hidden rounded-full bg-slate-100">
                {(
                  [
                    ["under", r.counts.open, colors[r.category] ?? "#94a3b8", 1],
                    ["confirmed", r.counts.confirmed, "#0f172a", 0.75],
                    ["closed", r.counts.closed, "#cbd5e1", 1],
                  ] as const
                ).map(([k, n, c, o]) =>
                  n ? (
                    <span
                      key={k}
                      className="h-full rounded-full"
                      style={{
                        width: mounted ? `${(n / total) * 100}%` : "0%",
                        background: c,
                        opacity: o,
                        transition: `width 700ms var(--ease-expressive) ${i * 60}ms`,
                      }}
                    />
                  ) : null,
                )}
              </div>
              <div className="mt-1 flex flex-wrap gap-x-3 text-[11px] text-slate-500">
                <span>{r.counts.open} open</span>
                {r.counts.confirmed > 0 && (
                  <span className="text-ink">
                    {money(r.confirmed, true)} confirmed
                  </span>
                )}
                {r.counts.closed > 0 && <span>{money(r.dismissed, true)} dismissed or waived</span>}
              </div>
            </Tag>
          </li>
        );
      })}
    </ul>
  );
}

/* ---------- Statement of Loss bridge and settlement letter rows (PRD v2.1 §13, §14.1) ---------- */

const ROW: Record<RowStatus, { label: string; chip: string; mark: string }> = {
  pass: { label: "Pass", chip: "bg-ok-soft text-ok", mark: "bg-ok" },
  flag: { label: "Flag", chip: "bg-danger-soft text-danger", mark: "bg-danger" },
  review: { label: "Review", chip: "bg-warn-soft text-warn", mark: "bg-warn" },
  unable: { label: "Unable to verify", chip: "bg-surface-3 text-fg-2", mark: "bg-fg-3" },
  info: { label: "For review", chip: "bg-surface-3 text-fg-2", mark: "bg-fg-3" },
};

export function RowChip({ status }: { status: RowStatus }) {
  return <span className={cx("inline-flex items-center rounded-md px-2 py-0.5 text-[11.5px] font-medium whitespace-nowrap", ROW[status].chip)}>{ROW[status].label}</span>;
}

function BridgeLine({ r, claimId, canAct, quiet, i }: { r: BridgeRowT; claimId: string; canAct: boolean; quiet: boolean; i: number }) {
  const bad = r.status === "flag" || r.status === "review";
  const [steps, setSteps] = useState(false);
  return (
    <li className={cx("reveal px-4 py-3 sm:px-5", bad && "bg-warn-soft/30")} style={vars({ "--i": Math.min(i, 10) })}>
      <div className="grid grid-cols-[1fr_auto] items-start gap-x-4 gap-y-1 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,0.9fr)_auto]">
        <div className="flex min-w-0 items-start gap-2.5">
          <span aria-hidden className={cx("mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px]", ROW[r.status].mark)} />
          <span className={cx("text-[13.5px] leading-snug", bad ? "font-medium text-fg" : "text-fg-2")}>{r.label}</span>
        </div>
        <div className="row-start-1 col-start-2 justify-self-end sm:order-last">
          <RowChip status={r.status} />
        </div>
        <Cell label="Document" v={r.sol} />
        <Cell label="App" v={r.app} />
        <Cell label="Difference" v={r.difference} strong={bad} />
      </div>
      {(!quiet || bad) && (
        <p className={cx("mt-1 max-w-[88ch] text-[12.5px] leading-snug text-pretty sm:pl-[19px]", bad ? "text-fg-2" : "text-fg-3")}>{r.reason}</p>
      )}
      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-fg-3 sm:pl-[19px]">
        {r.refs.length > 0 && <SourceButton refs={r.refs} title={r.label} value={r.sol} />}
        {r.steps && (
          <button type="button" className="link inline-flex items-center gap-0.5" onClick={() => setSteps((x) => !x)} aria-expanded={steps}>
            <ChevronRight className={cx("size-3.5 transition-transform", steps && "rotate-90")} /> How the app got there
          </button>
        )}
        {r.link && (
          <Link to={`/claims/${claimId}/${r.link}`} className="link">
            Open
          </Link>
        )}
      </div>
      {steps && r.steps && (
        <ul className="mt-2 max-w-md space-y-1 rounded-lg bg-surface-2 px-3 py-2 text-[12.5px] sm:ml-[19px]">
          {r.steps.map((x) => (
            <li key={x.label} className="flex justify-between gap-3">
              <span className="text-fg-2">{x.label}</span>
              <span className="num text-fg">{money(x.app, true)}</span>
            </li>
          ))}
          <li className="flex justify-between gap-3 border-t border-line pt-1 font-medium">
            <span>Net rebuilt (participation as printed, not allocated)</span>
            <span className="num">{money(r.app, true)}</span>
          </li>
        </ul>
      )}
      {r.finding && canAct && <div className="sm:pl-[19px]"><FindingActions f={r.finding} claimId={claimId} /></div>}
      {r.finding && !canAct && r.finding.status !== "open" && (
        <p className="mt-1 text-[12px] text-fg-3 sm:pl-[19px]">Decided: {r.finding.status.replace("_", " ")}</p>
      )}
    </li>
  );
}

function Cell({ label, v, strong }: { label: string; v: string | null; strong?: boolean }) {
  const numeric = v !== null && /^-?[\d.]+$/.test(v);
  return (
    <div className="min-w-0 sm:text-right">
      <span className="mr-2 text-[11px] text-fg-3 sm:hidden">{label}</span>
      <span className={cx("text-[13px]", numeric ? "num" : "text-pretty", strong ? "font-semibold text-fg" : "text-fg-2")}>
        {v === null || v === "" ? "—" : numeric ? money(v, true) : v}
      </span>
    </div>
  );
}

const isNumText = (v: string | null) => v !== null && /^-?[\d.]+$/.test(v);
const shownText = (v: string | null) => (v === null || v === "" ? "—" : isNumText(v) ? money(v, true) : v);

/** An open bridge line's proof in a review row (calm review, 2 Dec 2026): why it differs, the document (`doc`: the
 *  Statement of Loss, the settlement letter) and the app side by side with the difference, how the app got its figure,
 *  the source and the page the app's figure comes from. */
export function BridgeProof({ r, claimId, doc }: { r: BridgeRowT; claimId: string; doc: string }) {
  return (
    <div className="space-y-3">
      <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{r.reason}</p>
      <dl className="grid max-w-xl grid-cols-1 gap-2 sm:grid-cols-3">
        {(
          [
            [doc, r.sol],
            ["The app", r.app],
            ["Difference", r.difference],
          ] as const
        ).map(([label, v], i) => (
          <div key={label} className="rounded-lg bg-surface-2 px-3 py-2">
            <dt className="text-[11.5px] text-fg-3">{label}</dt>
            <dd className={cx("mt-0.5 text-[15px] text-fg", isNumText(v) ? "num" : "text-pretty", i === 2 && "font-semibold")}>{shownText(v)}</dd>
          </div>
        ))}
      </dl>
      {r.steps && (
        <div className="max-w-md">
          <div className="text-[12px] font-medium text-fg-2">How the app got there</div>
          <ul className="mt-1 space-y-1 rounded-lg bg-surface-2 px-3 py-2 text-[12.5px]">
            {r.steps.map((x) => (
              <li key={x.label} className="flex justify-between gap-3">
                <span className="text-fg-2">{x.label}</span>
                <span className="num text-fg">{money(x.app, true)}</span>
              </li>
            ))}
            <li className="flex justify-between gap-3 border-t border-line pt-1 font-medium">
              <span>Net rebuilt (participation as printed, not allocated)</span>
              <span className="num">{money(r.app, true)}</span>
            </li>
          </ul>
        </div>
      )}
      {(r.refs.length > 0 || r.link) && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs">
          {r.refs.length > 0 && <SourceButton refs={r.refs} title={r.label} value={r.sol} />}
          {r.link && (
            <Link to={`/claims/${claimId}/${r.link}`} className="link inline-flex items-center gap-1">
              Where the app's figure comes from <ArrowRight className="size-3.5" aria-hidden />
            </Link>
          )}
        </div>
      )}
    </div>
  );
}

/** The comparison as a compact table: only mismatches are shown; passed lines fold into one line you can open. */
export function BridgeTable({ rows, claimId, canAct, passedLabel = "lines pass" }: { rows: BridgeRowT[]; claimId: string; canAct: boolean; passedLabel?: string }) {
  const [all, setAll] = useState(false);
  const bad = rows.filter((r) => r.status === "flag" || r.status === "review" || r.status === "unable");
  const ok = rows.filter((r) => !bad.includes(r));
  return (
    <div>
      <div className="hidden grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,0.9fr)_auto] gap-x-4 border-b border-line px-5 py-2 text-[11.5px] font-medium tracking-wide text-fg-3 uppercase sm:grid">
        <span>Line</span>
        <span className="text-right">Document</span>
        <span className="text-right">App</span>
        <span className="text-right">Difference</span>
        <span className="w-[104px]" />
      </div>
      <ul className="divide-y divide-line">
        {bad.map((r, i) => (
          <BridgeLine key={r.key} r={r} claimId={claimId} canAct={canAct} quiet={false} i={i} />
        ))}
        {all && ok.map((r, i) => <BridgeLine key={r.key} r={r} claimId={claimId} canAct={canAct} quiet i={i} />)}
      </ul>
      {ok.length > 0 && (
        <button
          type="button"
          onClick={() => setAll((x) => !x)}
          aria-expanded={all}
          className="flex w-full items-center gap-2 border-t border-line px-5 py-2.5 text-left text-[13px] text-fg-2 hover:bg-surface-2"
        >
          <ChevronRight className={cx("size-4 transition-transform", all && "rotate-90")} />
          {ok.length} {passedLabel}
          <span className="text-fg-3">{all ? "Hide" : "View"}</span>
        </button>
      )}
    </div>
  );
}
