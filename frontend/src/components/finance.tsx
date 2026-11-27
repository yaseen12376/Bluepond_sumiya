/** Shared pieces of the money screens (estimate, invoices & financials, settlement).
 *  Amounts arrive as exact decimal strings and are only formatted here: the browser never does money arithmetic. */
import type { ReactNode } from "react";
import { Copy, FileText, MapPinOff, ScanText, Tag, TrendingUp } from "lucide-react";
import type { CategoryAmountsT, FlagCategory } from "../types";
import { money } from "../format";
import { useMounted, vars } from "./motion";
import { cx, type Tone } from "./ui";

export const FLAG: Record<FlagCategory, { short: string; label: string; tone: Tone; color: string; icon: typeof Tag }> = {
  quantity: { short: "Quantity ↑", label: "Quantity", tone: "amber", color: "#f59e0b", icon: TrendingUp },
  price: { short: "Price ↑", label: "Unit price", tone: "teal", color: "#0d9488", icon: Tag },
  duplicate: { short: "Duplicate", label: "Duplicate", tone: "sky", color: "#0ea5e9", icon: Copy },
  out_of_scope: { short: "Out of scope", label: "Scope", tone: "red", color: "#f43f5e", icon: MapPinOff },
};

export function FlagChip({ category, onClick, className }: { category: FlagCategory; onClick?: () => void; className?: string }) {
  const f = FLAG[category];
  // a category, not a status: a neutral chip keyed by the same colour as the category charts
  const body = (
    <span className={cx("chip gap-1.5", className)}>
      <span aria-hidden className="size-1.5 rounded-[1.5px]" style={{ background: f.color }} />
      {f.short}
    </span>
  );
  return onClick ? (
    <button type="button" onClick={onClick} className="press rounded-md focus-visible:outline-2 focus-visible:outline-accent" title="Show this flag">
      {body}
    </button>
  ) : (
    body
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
