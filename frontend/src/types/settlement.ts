/** Types for Supporting Reports & Invoices, the Statement of Loss and the settlement letter (PRD v2.1 §12-§14). Money is a decimal string. */
import type { FindingT, Ref, StageStateT } from "../types";

export type RowStatus = "pass" | "flag" | "review" | "unable" | "info";

/** One line of the SOL bridge (or of the letter reconciliation): the document's figure, the app's own figure, the verdict. */
export interface BridgeRowT {
  key: string;
  label: string;
  sol: string | null;
  app: string | null;
  difference: string | null;
  status: RowStatus;
  status_label: string;
  reason: string;
  refs: Ref[];
  link: string | null;
  severity: string;
  finding_id: string | null;
  finding?: FindingT | null;
  basis?: string;
  steps?: { label: string; app: string | null }[];
}

export interface SolVersionT {
  document_id: string;
  filename: string;
  label: string;
  latest: boolean;
  superseded: boolean;
  status: string | null;
  version_text: string | null;
  date: string | null;
  sol_number: string | null;
  basis: string | null;
  rec: string | null;
  nonrec: string | null;
  deductible: string | null;
  participation: string | null;
  prior: string | null;
  expenses: string | null;
  net: string | null;
  estimate_version: string | null;
  refs: Ref[];
}

export interface LetterT {
  document_id: string;
  filename: string;
  number: string | null;
  date: string | null;
  payee: string | null;
  gross: string | null;
  net: string | null;
  deductible: string | null;
  prior: string | null;
  release_terms: string | null;
  sol_reference: string | null;
  versions: number;
  difference_vs_sol: string | null;
  sol_label: string | null;
  rows: BridgeRowT[];
  refs: Ref[];
  payment_state: string;
}

export interface SolViewT {
  has_sol: boolean;
  latest: SolVersionT | null;
  versions: SolVersionT[];
  ambiguity: string | null;
  bridge: BridgeRowT[];
  counts: { pass: number; flag: number; review: number; unable: number };
  estimate: { label: string; document_id: string; filename: string } | null;
  participation: { pct: string | null; note: string } | null;
  letter: LetterT | null;
  stage: StageStateT;
  can_review: boolean;
  locked: boolean;
  findings: FindingT[];
}

export interface SupportingReportT {
  document_id: string;
  filename: string;
  kind: string;
  kind_label: string;
  peril: string;
  company: string | null;
  author: string | null;
  report_number: string | null;
  date: string | null;
  cause: string | null;
  has_readings: boolean;
  one_line: string;
  refs: Ref[];
}

export interface EvidenceGroupT {
  peril: string;
  label: string;
  reported: boolean;
  reports: SupportingReportT[];
  missing: { key: string; label: string }[];
  received: { key: string; label: string }[];
}

export interface ExpertInvoiceT {
  invoice: string | null;
  document_id: string;
  vendor: string;
  amount: string | null;
  expert: string | null;
  fee: string | null;
  difference: string | null;
  status: "match" | "fee_differs" | "not_tied" | "unable";
  refs: Ref[];
  expert_refs: Ref[];
  finding: FindingT | null;
}

export interface SupportingViewT {
  peril: string | null;
  peril_label: string | null;
  reports: SupportingReportT[];
  groups: EvidenceGroupT[];
  expert_invoices: ExpertInvoiceT[];
  pending_reconciliation: (string | null)[];
  invoice_count: number;
  estimate_untouched: string;
  stage: StageStateT;
  can_review: boolean;
  locked: boolean;
}

/** Added to the settlement view by PRD v2.1 §14. */
export interface AuthorityLevelT {
  level: number;
  label: string;
  final: boolean;
  rule: string;
  required_authority: string | null;
  people: { id: string; name: string; title: string | null; role: string; authority_limit: string | null; can_sign: boolean; why_not: string | null }[];
}

export interface SettlementExtraT {
  sol: { latest: SolVersionT | null; ambiguity: string | null; counts: SolViewT["counts"]; has_sol: boolean };
  letter: LetterT | null;
  states: { key: "offer" | "requested" | "confirmed"; label: string; state: "done" | "waiting" | "none"; detail: string }[];
  authority: AuthorityLevelT[];
  closure: { pack_contents: { key: string; label: string; detail: string }[] };
}
