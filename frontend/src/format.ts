export function money(v: string | number | null | undefined, cents = false): string {
  if (v === null || v === undefined || v === "") return "—";
  const n = typeof v === "number" ? v : Number(String(v).replace(/[^0-9.-]/g, ""));
  if (Number.isNaN(n)) return String(v);
  const s = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: cents ? 2 : 0, maximumFractionDigits: cents ? 2 : 0 });
  return n < 0 ? `($${s})` : `$${s}`;
}

export function date(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v.length === 10 ? `${v}T00:00:00` : v);
  if (Number.isNaN(d.getTime())) return v;
  return d.toLocaleDateString("en-US", { month: "short", day: "2-digit", year: "numeric" });
}

/** Backend timestamps are naive UTC ISO strings. */
export function ts(v: string): number {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(v) ? v : `${v}Z`).getTime();
}

export function elapsed(from: string | null | undefined, to?: string | null): string {
  if (!from) return "";
  const s = Math.max(0, Math.round(((to ? ts(to) : Date.now()) - ts(from)) / 1000));
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;
}

const MONEY_HINTS = ["amount", "total", "limit", "deductible", "rcv", "acv", "depreciation", "reserve", "sublimit", "price", "overhead", "subtotal", "tax", "paid", "balance"];
export const isMoneyKey = (k: string) => MONEY_HINTS.some((h) => k.toLowerCase().includes(h));

/** Display a machine/corrected value according to its kind (money/date/text). */
export function fmtValue(v: string | null | undefined, kind?: string | null, key?: string): string {
  if (v === null || v === undefined || v === "") return "";
  if (kind === "money" || (!kind && key && isMoneyKey(key))) {
    const n = Number(String(v).replace(/[^0-9.-]/g, ""));
    return Number.isFinite(n) && /\d/.test(v) ? money(n, true) : v;
  }
  if (kind === "date" && /^\d{4}-\d{2}-\d{2}$/.test(v)) return date(v);
  return v;
}

export function dateTime(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v.endsWith("Z") || v.includes("+") ? v : `${v}Z`);
  if (Number.isNaN(d.getTime())) return v;
  return d.toLocaleString("en-US", { month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}

/** Today's local date as YYYY-MM-DD, for the `max` of a date input. */
export const todayIso = () => new Date().toLocaleDateString("en-CA");

export function ago(v: string | null | undefined): string {
  if (!v) return "";
  const d = new Date(v.endsWith("Z") || v.includes("+") ? v : `${v}Z`);
  const s = Math.round((Date.now() - d.getTime()) / 1000);
  if (s < 45) return "just now";
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

export function pct(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : `${Math.round(v * 100)}%`;
}

export function titleCase(s: string | null | undefined): string {
  if (!s) return "—";
  return s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function fileSize(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export const STAGE_ROUTES: Record<string, string> = {
  intake: "documents",
  initial_review: "initial-review",
  coverage: "coverage",
  adjuster: "adjuster",
  estimate: "estimate",
  financials: "financials",
  settlement: "settlement",
  closure: "settlement",
};
