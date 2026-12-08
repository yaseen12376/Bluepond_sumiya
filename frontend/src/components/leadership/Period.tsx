import { useSearchParams } from "react-router";
import { Tabs, type TabDef } from "../ui";

/* The dashboard's reporting period (all pages, 5 Dec 2026, after the client's reference): All, this month, this quarter,
 * this year, or a custom range of days. It reads the day a claim was received, and the server filters every figure by
 * it (GET /api/leadership/summary?from=&to=), so a drill link carries the same period into the Workbench. The choice
 * lives in the address (?period=, and ?from=&to= for a custom range): a shared link opens the same view. */

export type PeriodKey = "all" | "month" | "quarter" | "year" | "custom";
export interface Period {
  key: PeriodKey;
  from: string | null;
  to: string | null;
}

const KEYS: PeriodKey[] = ["all", "month", "quarter", "year", "custom"];
const iso = (d: Date) => d.toLocaleDateString("en-CA");
const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** The days a named period covers, up to today. */
function rangeOf(key: PeriodKey, today = new Date()): { from: string | null; to: string | null } {
  const y = today.getFullYear();
  const m = today.getMonth();
  if (key === "month") return { from: iso(new Date(y, m, 1)), to: iso(today) };
  if (key === "quarter") return { from: iso(new Date(y, m - (m % 3), 1)), to: iso(today) };
  if (key === "year") return { from: iso(new Date(y, 0, 1)), to: iso(today) };
  return { from: null, to: null };
}

export function usePeriod(): [Period, (key: PeriodKey, range?: { from?: string; to?: string }) => void] {
  const [params, setParams] = useSearchParams();
  const key = KEYS.find((k) => k === params.get("period")) ?? "all";
  const day = (k: string) => {
    const v = params.get(k);
    return v && DAY.test(v) ? v : null;
  };
  const period: Period = key === "custom" ? { key, from: day("from"), to: day("to") } : { key, ...rangeOf(key) };
  const set = (k: PeriodKey, range?: { from?: string; to?: string }) =>
    setParams(
      (p) => {
        p.delete("from");
        p.delete("to");
        if (k === "all") p.delete("period");
        else p.set("period", k);
        if (k === "custom") {
          // a custom range starts from what was on screen (this month when nothing was), then each bound as typed
          const base = period.from || period.to ? period : { ...rangeOf("month") };
          const from = range?.from ?? base.from;
          const to = range?.to ?? base.to;
          if (from) p.set("from", from);
          if (to) p.set("to", to);
        }
        return p;
      },
      { replace: true },
    );
  return [period, set];
}

/** The period's days as a query string for the API ("" for all claims). */
export const periodQuery = (p: Period) => {
  const q = new URLSearchParams();
  if (p.from) q.set("from", p.from);
  if (p.to) q.set("to", p.to);
  const s = q.toString();
  return s ? `?${s}` : "";
};

const short = (v: string, year = false) =>
  new Date(`${v}T00:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric", ...(year ? { year: "numeric" } : {}) });

/** The period in words, for the page's subtitle. */
export function periodText(p: Period): string {
  if (!p.from && !p.to) return "All claims";
  if (p.from && p.to) {
    const sameYear = p.from.slice(0, 4) === p.to.slice(0, 4);
    return `Received ${short(p.from, !sameYear)} – ${short(p.to, true)}`;
  }
  return p.from ? `Received from ${short(p.from, true)}` : `Received up to ${short(p.to as string, true)}`;
}

const TABS: TabDef<PeriodKey>[] = [
  { key: "all", label: "All" },
  { key: "month", label: "Monthly", title: "Claims received this month" },
  { key: "quarter", label: "Quarterly", title: "Claims received this quarter" },
  { key: "year", label: "Yearly", title: "Claims received this year" },
  { key: "custom", label: "Custom", title: "Pick the days" },
];

/** The switch, and for a custom range two day fields beside it. */
export function PeriodSwitch({ period, onChange }: { period: Period; onChange: ReturnType<typeof usePeriod>[1] }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {period.key === "custom" && (
        <div className="anim-fade flex items-center gap-1.5 text-[12.5px] text-fg-3">
          <label className="sr-only" htmlFor="period-from">
            Received from
          </label>
          <input
            id="period-from"
            type="date"
            className="input h-8 w-[9.5rem] py-0 text-[13px]"
            value={period.from ?? ""}
            max={period.to ?? undefined}
            onChange={(e) => onChange("custom", { from: e.target.value, to: period.to ?? undefined })}
          />
          <span aria-hidden>to</span>
          <label className="sr-only" htmlFor="period-to">
            Received up to
          </label>
          <input
            id="period-to"
            type="date"
            className="input h-8 w-[9.5rem] py-0 text-[13px]"
            value={period.to ?? ""}
            min={period.from ?? undefined}
            onChange={(e) => onChange("custom", { from: period.from ?? undefined, to: e.target.value })}
          />
        </div>
      )}
      <span className="text-[12px] font-medium text-fg-3">Reporting Period</span>
      <Tabs tabs={TABS} value={period.key} onChange={(k) => onChange(k)} />
    </div>
  );
}
