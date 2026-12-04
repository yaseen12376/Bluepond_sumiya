import type { Ref } from "../types";

/** PRD v2.1 §9-10: what GET /api/claims/{id}/adjuster/reports and /photos/relevant return. */

/** The finding a row raised (null: the row is clear). `status` is null until the rules have run. */
export interface RowFlag {
  finding_id: string;
  status: string | null;
  severity: string;
  title: string;
  detail: string;
}

export interface Side {
  text: string | null;
  refs: Ref[];
  name?: string;
}

export interface DiffRow {
  key: "cause" | "circumstances" | "participation" | "location" | "scope" | string;
  label: string;
  fnol: Side;
  adjuster: Side;
  outcome: "match" | "contradiction" | "expanded" | "missing" | "unclear" | "unavailable";
  outcome_label: string;
  summary: string;
  wording_differs: boolean;
  details: { kind: "added" | "missing"; item: string | null; text: string }[];
  flag: RowFlag | null;
}

export interface InvoiceRef {
  document_id: string;
  filename: string;
  vendor: string;
  total: string | null;
  number: string | null;
  refs: Ref[];
}

export interface ExpertRow {
  key: string;
  name: string;
  role: string | null;
  fee: string | null;
  raw: string;
  refs: Ref[];
  invoice: InvoiceRef | null;
  /** invoice total minus stated fee, an exact decimal string */
  variance: string | null;
  outcome: "match" | "differs" | "no_invoice" | "no_fee";
  deliverable: { document_id: string; filename: string } | null;
  flag: RowFlag | null;
}

export interface ReferencedRow {
  text: string;
  key: string;
  report: string;
  present: boolean;
  document: { document_id: string; filename: string; label: string } | null;
  refs: Ref[];
  flag: RowFlag | null;
}

export interface ReportView {
  key: string;
  seq: number;
  label: string;
  document_id: string;
  filename: string;
  pages: number;
  number: string | null;
  date: string | null;
  adjuster: string | null;
  organization: string | null;
  status: "latest" | "superseded";
  vs_fnol: DiffRow[];
  experts: ExpertRow[];
  referenced: ReferencedRow[];
  estimate_of_loss: { value: string | null; refs: Ref[] };
  fields: Record<string, { value: string | null; refs: Ref[] }>;
}

export interface ProgressRow {
  key: string;
  label: string;
  before: Side;
  after: Side;
  changed: boolean;
  material: boolean;
  summary: string;
  delta?: string | null;
  delta_pct?: string | null;
  flag: RowFlag | null;
}

export interface ReportsViewT {
  reports: ReportView[];
  progression: { from: string; to: string; label: string; rows: ProgressRow[] }[];
  missing_reports: ReferencedRow[];
  estimate_of_loss: {
    items: { report: string; key: string; value: string | null; refs: Ref[] }[];
    estimate: { document_id: string; filename: string; version: string | null; rcv: string | null; acv: string | null; refs: Ref[] } | null;
    note: string;
  };
  rule_version: string;
}

export interface PhotoReason {
  finding_id: string;
  code: string;
  title: string;
  severity: string;
  status: string;
  /** Where it is decided (2 Dec 2026; absent from an older server): the finding's stage, or Supporting when `disc`. */
  stage?: string;
  disc?: boolean;
}

export interface PhotosRelevantT {
  items: { document_id: string; findings: PhotoReason[] }[];
  total_tied: number;
}

export interface ScopePrompt {
  code: string;
  key: string;
  severity: string;
  title: string;
  detail: string;
  refs: Ref[];
  outcome: string;
}
