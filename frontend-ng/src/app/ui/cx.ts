/* The class tables and small helpers of frontend/src/components/ui.tsx, framework-free. Class lists stay literal
 * strings (Tailwind reads the source). */

export function cx(...c: (string | false | null | undefined)[]): string {
  return c.filter(Boolean).join(" ");
}

/** A file name split where it may wrap (after "_", "." and "-"); templates put a <wbr> between the parts (React
 * `breakable`). */
export const breakParts = (text: string): string[] => text.split(/(?<=[_.-])/);

/* ---------- buttons ---------- */

export type Variant = "primary" | "secondary" | "ghost" | "danger" | "success" | "subtle" | "dark";
export const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent-solid text-on-accent shadow-[var(--shadow-btn)] hover:brightness-[1.07]",
  secondary: "bg-surface text-fg shadow-[var(--shadow-btn2)] hover:bg-surface-2",
  ghost: "text-fg-2 hover:bg-surface-3 hover:text-fg",
  danger: "bg-surface text-danger shadow-[var(--shadow-btn2)] hover:bg-danger-soft",
  success:
    "bg-[#0d7a4e] text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.16),0_0_0_1px_#0a6340,0_1px_2px_rgb(6_60_38/0.3)] hover:brightness-110",
  subtle: "bg-accent-soft text-accent hover:brightness-[0.97]",
  dark: "bg-fg text-canvas hover:opacity-90",
};
export const SIZES = { sm: "h-8 px-2.5 text-xs", md: "h-9 px-3.5 text-sm", lg: "h-10 px-4 text-sm" };
export type Size = keyof typeof SIZES;
const BTN_BASE =
  "press inline-flex items-center justify-center gap-1.5 rounded-lg font-medium whitespace-nowrap transition-[filter,box-shadow,background-color,color,transform,opacity] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none disabled:brightness-100";

/** Button look for links (a link must not wrap a <button>). */
export const btnClass = (variant: Variant = "primary", size: Size = "md", className?: string) => cx(BTN_BASE, SIZES[size], VARIANTS[variant], className);

export const ICON_BTN =
  "press inline-flex size-7 items-center justify-center rounded-md text-fg-3 hover:bg-surface-3 hover:text-fg disabled:opacity-40 focus-visible:outline-2 focus-visible:outline-accent";

/* ---------- pills ---------- */

export type Tone = "green" | "blue" | "sky" | "amber" | "orange" | "red" | "purple" | "slate" | "teal" | "indigo" | "pink";
export const TONES: Record<Tone, string> = {
  green: "bg-emerald-50 text-emerald-700 ring-emerald-600/15",
  blue: "bg-blue-50 text-blue-700 ring-blue-600/15",
  sky: "bg-blue-50 text-blue-700 ring-blue-600/15",
  amber: "bg-amber-50 text-amber-800 ring-amber-600/20",
  orange: "bg-orange-50 text-orange-700 ring-orange-600/15",
  red: "bg-red-50 text-red-700 ring-red-600/15",
  // one accent: the old purple, teal, indigo and pink fold into the neutral, ok, accent and danger tones
  purple: "bg-surface-3 text-fg-2 ring-line",
  slate: "bg-surface-3 text-fg-2 ring-line",
  teal: "bg-emerald-50 text-emerald-700 ring-emerald-600/15",
  indigo: "bg-blue-50 text-blue-700 ring-blue-600/15",
  pink: "bg-red-50 text-red-700 ring-red-600/15",
};
export const TONE_HEX: Record<Tone, string> = {
  green: "#10b981",
  blue: "#3b82f6",
  sky: "#0ea5e9",
  amber: "#f59e0b",
  orange: "#f97316",
  red: "#ef4444",
  purple: "#94a3b8",
  slate: "#94a3b8",
  teal: "#10b981",
  indigo: "#3b82f6",
  pink: "#ef4444",
};

export const STATUS_TONE: Record<string, Tone> = {
  // claim
  new: "sky", intake_processing: "blue", in_review: "green", pending_information: "orange", pending_approval: "blue",
  approved: "green", payment_processing: "blue", settled: "green", closed: "slate", on_hold: "amber",
  // stage
  not_started: "slate", queued: "sky", in_progress: "blue", needs_review: "amber", blocked: "red", completed: "green",
  failed: "red", waived: "slate",
  // documents / jobs
  uploaded: "slate", processing: "blue", processed: "green", duplicate: "amber", running: "blue", done: "green",
  // review
  unreviewed: "amber", accepted: "green", corrected: "blue", rejected: "red", superseded: "slate",
  // findings
  open: "amber", under_review: "orange", evidence_requested: "orange", confirmed: "red", dismissed: "slate", resolved: "green",
  unable_to_verify: "slate",
  // severity
  info: "sky", low: "slate", medium: "amber", high: "orange", blocker: "red", minor: "amber", moderate: "orange", severe: "red",
  // validations / completeness
  pass: "green", warning: "amber", fail: "red", not_applicable: "slate", received: "green", missing: "red", pending: "slate",
  // money: invoices, payments, settlement
  unverified: "amber", verified: "green", requested: "blue", sent: "blue", cancelled: "slate", draft: "slate", submitted: "blue",
  returned: "orange", info_requested: "orange", matched: "green", match: "green", variance: "amber", total_mismatch: "red", unread: "slate",
  not_in_estimate: "red", separate_scope: "slate",
};

/** Readable words for statuses that titleCase would not say well. */
export const STATUS_LABEL: Record<string, string> = {
  under_review: "Under review",
  unable_to_verify: "Unable to verify",
  not_applicable: "Not applicable",
  evidence_requested: "Under review",
};

export const LIVE = new Set(["processing", "running", "intake_processing", "queued"]);

/* ---------- KPI tiles ---------- */

export const KPI_TONES = {
  blue: "var(--ac)",
  violet: "#8b5cf6",
  amber: "var(--am)",
  rose: "var(--rd)",
  pink: "#db2777",
  purple: "#9333ea",
  green: "var(--gn)",
  sky: "#0ea5e9",
} as const;
export type KpiTone = keyof typeof KPI_TONES;

// Literal class lists, since Tailwind reads the source: one row from a container width, hairlines between cells, and
// below it two columns where an odd one out (the 3rd of 3, the 5th of 5) takes the whole row instead of half a cell.
export const FIGURE_ROW: Record<3 | 4 | 5, string> = {
  3: "@lg:grid-cols-3 @lg:[&>*:not(:last-child)]:border-r @max-lg:[&>*:nth-child(odd)]:border-r @max-lg:[&>*:nth-child(n+3)]:border-t @max-lg:[&>*:last-child:nth-child(odd)]:col-span-2 @max-lg:[&>*:last-child:nth-child(odd)]:border-r-0",
  4: "@2xl:grid-cols-4 @2xl:[&>*:not(:last-child)]:border-r @max-2xl:[&>*:nth-child(odd)]:border-r @max-2xl:[&>*:nth-child(n+3)]:border-t @max-2xl:[&>*:last-child:nth-child(odd)]:col-span-2 @max-2xl:[&>*:last-child:nth-child(odd)]:border-r-0",
  5: "@4xl:grid-cols-5 @4xl:[&>*:not(:last-child)]:border-r @max-4xl:[&>*:nth-child(odd)]:border-r @max-4xl:[&>*:nth-child(n+3)]:border-t @max-4xl:[&>*:last-child:nth-child(odd)]:col-span-2 @max-4xl:[&>*:last-child:nth-child(odd)]:border-r-0",
};

/* ---------- confidence ---------- */

export const CHECK_TEXT: Record<string, string> = {
  verified: "Value found in the cited lines of the document",
  relocated: "Value found on the page, but not where the model cited it",
  unverified: "Value could not be found in the document text",
  missing: "Not present in the document",
  cited: "Narrative text; cited lines shown for review",
  conflict: "Another value is printed for this field too, or it clashes with another field, so a person should check it",
  partial: "Only part of a printed reference matches; check the full identifier",
  computed: "Added up by rules from the cited rows",
};

/** Check results that need no warning: found as printed, narrative with its lines shown, or added up by rules. */
export const OK_CHECKS = new Set(["verified", "cited", "computed"]);

/* ---------- verdicts ---------- */

export const VERDICT = {
  danger: "bg-danger-soft text-danger",
  warn: "bg-warn-soft text-warn",
  ok: "bg-ok-soft text-ok",
  accent: "bg-accent-soft text-accent",
  neutral: "bg-surface-3 text-fg-2",
} as const;
export type VerdictTone = keyof typeof VERDICT;
