/** Leadership Dashboard (PRD v2.1 §3.3): every metric carries a `drill` link to a filtered Workbench. Money is a string. */
export interface LeakSplit {
  identified: string;
  under_review: string;
  addressed: string;
  accepted_no_adjustment: string;
  dismissed: string;
  counts: { findings: number; under_review: number; addressed: number };
}

export interface LeadershipT {
  as_of: string;
  /** the reporting period the figures read (the day received, inclusive); both null for all claims */
  period: { from: string | null; to: string | null };
  ruleset: string;
  currencies: string[];
  kpis: {
    claims: { value: number; open: number; closed: number; drill: string };
    needs_review: { value: number; overdue: number; drill: string };
    ineligible_hold: { value: number; drill: string };
    processing_issues: { value: number; drill: string };
    open_exposure: { amount: string; drill: string };
    reopened: { value: number; drill: string };
  };
  leakage: LeakSplit & { note: string; drill: string; drill_review: string };
  by_category: (LeakSplit & { category: string; label: string; open_findings: number; drill: string })[];
  /** `audited`: claims received that month with nothing open (Valid), the prototype's "Claims Audited" (7 Dec 2026). */
  trend: { month: string; claims: number; identified: string; addressed: string; audited?: number; drill: string }[];
  /** Audit Outcome (7 Dec 2026): audited claims with and without reviewer-confirmed leakage, and pending audits. */
  outcome?: { without: number; with: number; pending: number; drill_audited: string; drill_pending: string };
  review_mix: { queue: string; label: string; count: number; drill: string }[];
  by_adjuster: {
    id: string | null;
    name: string;
    claims: number;
    open: number;
    needs_review: number;
    flags: number;
    identified: string;
    addressed: string;
    median_cycle_days: number | null;
    drill: string;
    drill_review: string;
  }[];
  cycle: {
    closed_claims: number;
    median_days_to_close: number | null;
    median_open_age_days: number | null;
    overdue_reviews: number;
    review_sla_days: number;
    stages: { stage: string; label: string; median_hours: number | null; timed: number; waiting: number; drill: string }[];
  };
  reopen: { claims: number; rate: number | null; drill: string };
  flag_mix: Record<string, number>;
}
