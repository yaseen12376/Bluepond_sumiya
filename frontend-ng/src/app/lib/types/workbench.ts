/** Workbench queues (PRD v2.1 §6): the minimal identifying strip per claim plus what each queue adds. Money is a string. */
export type QueueKey = "proceeding" | "needs_review" | "ineligible_hold" | "processing_issues" | "my_queue" | "all";

export interface NextActionT {
  label: string;
  kind: string;
  stage: string | null;
  route: string;
}

export interface WbRow {
  claim_id: string;
  insured_name: string | null;
  loss_type: string | null;
  cause_of_loss: string | null;
  loss_date: string | null;
  stage: string | null;
  stage_label: string;
  status: string;
  status_label: string;
  disposition: string | null;
  disposition_label: string | null;
  flags: number;
  reviews: number;
  amount: string | null;
  currency: string;
  priority: string;
  owner: string | null;
  updated_at: string;
  month: string;
  reopened: boolean;
  business_segment: "SMB" | "MMB" | null;
  audit_status: AuditKey;
  /** The audit stage (one of the five steps) and its name. */
  step: string;
  step_label: string;
  /** All claims: a failed claim's first file to process again. */
  retry_url?: string | null;
  // needs review
  reason?: string;
  field?: string;
  more?: number;
  review_owner?: string | null;
  due?: string;
  overdue?: boolean;
  next_action?: NextActionT;
  // ineligible / hold
  hold_until?: string | null;
  // processing issues
  issue?: {
    document_id: string | null;
    filename: string | null;
    job_kind: string | null;
    error: string;
    at: string;
    retry: { document_id: string; url: string } | null;
  };
}

/** The claim's audit status in the client's prototype words (7 Dec 2026). */
export type AuditKey = "valid" | "invalid" | "failed" | "processing";

export interface WorkbenchT {
  queue: QueueKey;
  queues: { key: QueueKey; label: string }[];
  counts: Record<QueueKey, number>;
  /** Every claim by audit status (closed ones too), under every filter but the status itself. */
  audit_counts: Record<AuditKey | "all", number>;
  steps: { key: string; label: string }[];
  filters: Record<string, string>;
  total: number;
  rows: WbRow[];
  as_of: string;
  review_sla_days: number;
}

/** URL search params the Workbench understands (Leadership drill-through uses the same ones). */
/** `from`/`to`: the day received, as the dashboard's reporting period (5 Dec 2026). */
/** `segment`, `audit`, `step`, `dol_from`/`dol_to` (Date of Loss) and `sort`: the client's prototype (7 Dec 2026). */
export const FILTER_KEYS = [
  "category",
  "adjuster",
  "month",
  "stage",
  "loss_type",
  "q",
  "reopened",
  "from",
  "to",
  "segment",
  "audit",
  "step",
  "dol_from",
  "dol_to",
  "sort",
] as const;
