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
  const d = new Date(ts(v)); // naive server times are UTC; an email's "-05:00" offset is kept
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

const ACRONYMS = new Set(["tiv", "bi", "acv", "rcv", "fnol", "sov", "id"]);

/** "bi_value" -> "BI Value": insurance acronyms stay whole. */
export function titleCase(s: string | null | undefined): string {
  if (!s) return "—";
  return s
    .replace(/_/g, " ")
    .replace(/\b\w+/g, (w) => (ACRONYMS.has(w.toLowerCase()) ? w.toUpperCase() : w[0].toUpperCase() + w.slice(1)));
}

export function fileSize(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

/** Audit actions as verb phrases ("Sam Taylor signed off ..."): the claim timeline and the reports page. */
export const ACTION_VERB: Record<string, string> = {
  "claim.created": "created the claim",
  "claim.intake_submitted": "submitted intake",
  "claim.updated": "updated claim details",
  "document.uploaded": "uploaded",
  "document.ingested": "read the pages of",
  "document.classified": "classified",
  "document.extracted": "extracted fields from",
  "document.second_opinion": "ran a second-opinion check on",
  "document.type_corrected": "corrected the type of",
  "document.reprocess": "asked to re-process",
  "document.downloaded": "downloaded",
  "photo.analyzed": "analyzed the photo",
  "finding.dispositioned": "recorded a decision on a finding",
  "stage.completed": "signed off",
  "stage.override_completed": "signed off with an override:",
  "stage.reopened": "reopened",
  "ai_output.accept": "marked an AI value as reviewed",
  "ai_output.correct": "corrected an AI value",
  "ai_output.reject": "rejected an AI value",
  "ai_output.reset": "reset a review",
  "decision.recorded": "recorded a coverage decision",
  "decision.withdrawn": "withdrew a coverage decision",
  "settlement.calculated": "calculated the settlement",
  "settlement.submitted": "submitted the settlement for approval",
  "approval.approve": "approved the settlement",
  "approval.reject": "rejected the settlement",
  "approval.return": "returned the settlement",
  "approval.request_info": "asked for more information on the settlement",
  "payment.verified": "verified a prior payment",
  "payment.requested": "requested the settlement payment",
  "payment.sent": "marked the payment sent",
  "payment.confirmed": "confirmed the payment",
  "report.generated": "generated the final report",
  "claim.closed": "closed and locked the claim",
  "claim.reopened": "reopened the claim",
  "ingest.failed": "could not read",
};

/** "1 field", "3 fields" (pass the plural when it is not word + "s"). */
export const plural = (n: number, word: string, many = `${word}s`) => `${n} ${n === 1 ? word : many}`;

/** ["a", "b", "c"] -> "a, b and c". */
export const andList = (parts: string[]) => (parts.length < 2 ? (parts[0] ?? "") : `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`);

/** A line's room as a reader would name it: a measurement the reader took for the heading (6' 9" x 6' 8", a 2" pipe
 * size) is no room name (mirrors rules/estimate.py room_label). */
export const roomName = (r: string | null | undefined): string | null => {
  const s = (r ?? "").trim();
  return !s || (/^[\d\s'"′″’”“./x×X-]+$/.test(s) && /\d/.test(s)) ? null : s;
};
