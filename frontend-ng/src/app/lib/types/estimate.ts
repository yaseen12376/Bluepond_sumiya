/** Estimate Review & Reconciliation (PRD v2.1 §11): the shape of GET /api/claims/:id/estimate-review. Money is a string. */
import type { FindingT, Ref } from "../types";

export interface TotalT {
  value: string | null;
  refs: Ref[];
  /** printed on the estimate summary, or added up from the lines that print their kind */
  from: "printed" | "lines" | null;
}

export interface EstTotalsT {
  rcv: TotalT;
  acv: TotalT;
  depreciation: TotalT;
  rec_depreciation: TotalT;
  nonrec_depreciation: TotalT;
  op: TotalT;
  overhead: TotalT;
  profit: TotalT;
  sales_tax: TotalT;
  line_item_total: TotalT;
  deductible: TotalT;
  net_claim: TotalT;
  lines_total: TotalT;
  dep_type_verified: boolean;
  dep_unlabelled: string | null;
}

export interface EstVersionT {
  label: string;
  document_id: string;
  filename: string;
  estimate_id: string | null;
  date: string | null;
  lines: number;
  current: boolean;
}

export type RuleOutcome = "pass" | "flag" | "review" | "unable" | "missing" | "na";

export interface RuleHitT {
  title: string;
  detail: string;
  severity: string;
  line: string | null;
  output_id: string | null;
  value: string | null;
  reference: string | null;
  refs: Ref[];
  data: Record<string, unknown>;
  finding: FindingT | null;
}

export interface RuleResultT {
  no: number;
  id: string;
  name: string;
  trigger: string;
  outcome: RuleOutcome;
  reason: string;
  value: string | null;
  reference: string | null;
  hits: RuleHitT[];
}

export interface LineFlagT {
  rule: string;
  title: string;
  severity: string;
  finding_id: string | null;
  status: string | null;
}

export interface EstLineT {
  output_id: string;
  document_id: string;
  row: number;
  code: string | null;
  refs: Ref[];
  description: string | null;
  room: string | null;
  qty: string | null;
  unit: string | null;
  unit_price: string | null;
  tax: string | null;
  op: string | null;
  total: string | null;
  dep_pct: string | null;
  depreciation: string | null;
  dep_kind: "recoverable" | "non_recoverable" | null;
  acv: string | null;
  cond: string | null;
  age_life: string | null;
  excluded: boolean;
  corrected: { field: string; machine: string | null; value: string | null }[];
  flags: LineFlagT[];
  arith_ok: boolean | null;
  /** lines-v1: the amounts its page prints where the line points (true), does not (false: the model's reading) or not checked */
  printed?: { qty?: boolean | null; unit_price?: boolean | null; total?: boolean | null };
  /** the reader was not sure of this row */
  needs_review?: boolean;
  /** bills-v1: what the line bills for, in words ("Paints the walls"); null when its words do not say */
  what?: string | null;
}

/** lines-v1: the lines add up to one of the estimate's printed totals (and which), the proof the page leads with. */
export interface ProofT {
  lines: number;
  sum: string;
  ok: boolean | null;
  basis: string | null;
  printed: string | null;
  difference: string | null;
  share: number | null;
  refs: Ref[];
}

export interface BreakRoomT {
  name: string | null;
  total: string;
  printed: string | null;
  /** its lines add up to an amount its totals line prints (true), do not (false), or nothing to check (null) */
  ok: boolean | null;
  share: number | null;
  ref: Ref | null;
  lines: string[];
}

/** The estimate by area and room, as its own pages print them ("printed"), else by the rows' room cells. */
export interface BreakdownT {
  basis: "printed" | "room cells";
  areas: (BreakRoomT & { rooms: BreakRoomT[] })[];
}

/** Rows of the document that are not line items (recap rows, room totals, measurements ...): kept, not counted. */
export interface SetAsideT {
  kind: string;
  label: string;
  rows: number;
}

export interface DiffLineT {
  code: string | null;
  description: string | null;
  room: string | null;
  qty: string | null;
  unit: string | null;
  unit_price: string | null;
  total: string | null;
  tax: string | null;
  op: string | null;
  dep_pct: string | null;
  depreciation: string | null;
}

export interface DiffChangeT {
  kind: "added" | "removed" | "quantity" | "rate" | "changed";
  code: string | null;
  description: string | null;
  before: DiffLineT | null;
  after: DiffLineT | null;
  fields: string[];
  delta: string;
  unsupported: boolean;
}

export interface EstDiffT {
  from: string;
  to: string;
  from_date: string | null;
  to_date: string | null;
  from_estimate_id: string | null;
  to_estimate_id: string | null;
  from_document: string;
  to_document: string;
  changes: DiffChangeT[];
  header: { key: string; label: string; before: string | null; after: string | null; delta: string | null }[];
  net: { added: string; removed: string; modified: string; net: string; counts: { added: number; removed: number; modified: number } };
  rationale: { new_evidence: { id: string; name: string; type: string | null }[]; unsupported: boolean; text: string };
}

export interface DepCheckT {
  kind: "recoverable" | "non_recoverable";
  label: string;
  ok: boolean | null;
  lines: string | null;
  printed: string | null;
  difference: string | null;
  reason: string;
  refs: Ref[];
}

export interface EolT {
  status: "match" | "mismatch" | "unable" | "missing";
  value: string | null;
  basis: string | null;
  reason: string;
  compare: { basis: string; label: string; value: string; difference: string; match: boolean }[];
  refs: Ref[];
}

export interface EstimateReviewT {
  claim_id: string;
  config_version: string;
  rule_version: string;
  can_edit: boolean;
  locked: boolean;
  versions: EstVersionT[];
  selected: string | null;
  compare: string | null;
  totals: EstTotalsT | null;
  rules: RuleResultT[];
  controls: {
    rr_dr: { a: string; b: string; room: string | null; description: string | null }[];
    depreciation: { checks: DepCheckT[]; verified: boolean; unlabelled: string | null; recoverable: string; non_recoverable: string };
    eol: EolT;
    tax_rule: { labor_taxable: string; source: string; note: string | null } | null;
    state: string | null;
  } | null;
  diff: EstDiffT | null;
  lines: EstLineT[];
  findings: FindingT[];
  counts: { flag: number; review: number; pass: number; unable: number };
  /** The selected version's sketch pages: context for its lines, never lines themselves (cite-v1). */
  context?: SketchPagesT | null;
  /** lines-v1 (absent from an older server) */
  proof?: ProofT | null;
  breakdown?: BreakdownT | null;
  set_aside?: SetAsideT[];
}

export interface SketchPagesT {
  document_id: string;
  /** real page numbers (a segment's pages keep the file's numbers) */
  pages: number[];
  kind: "floor_plan" | "drawing";
}

/** The staged edits of the action panel, committed by Save Changes (PRD v2.1 §11.9). */
export interface EstDraft {
  edits: Record<string, Record<string, string>>;
  excluded: Record<string, boolean>;
  findings: { title: string; detail: string; severity: string; output_id: string | null }[];
}

export const EDITABLE_FIELDS = ["description", "qty", "unit_price", "total", "dep_pct", "depreciation"] as const;
export type EditableField = (typeof EDITABLE_FIELDS)[number];

/* ---------- Rule Checks (the client's prototype, 7 Dec 2026): GET /api/claims/:id/rule-checks ---------- */
export const RC_STATUSES = ["Potential", "Acceptable", "Pending"] as const;
export type RcStatus = (typeof RC_STATUSES)[number];
export interface RcComment {
  text: string;
  by: string;
  user_id: string;
  at: string;
}
/** A flagged line item: a rule's (machine) or a person's. Money is a string; `corrected` names the values a person changed. */
export interface RcItem {
  id: string;
  kind: "machine" | "person";
  rule: string;
  section: string | null;
  description: string | null;
  page: number | null;
  rcv: string | null;
  acv: string | null;
  total: string | null;
  leak: string | null;
  leakage: string;
  corrected_amount: string | null;
  status: RcStatus;
  finding_status: string;
  note: string | null;
  refs: Ref[];
  corrected: Record<string, { machine: unknown; value: unknown }>;
  comments: RcComment[];
  hidden: boolean;
  hidden_reason: string | null;
  decided_by: string | null;
}
export interface RcCategory {
  code: string;
  name: string;
  items: RcItem[];
  count: number;
  hidden: number;
  leakage: string;
  counts: Record<RcStatus, number>;
  status: "Draft" | "Pending" | "Reviewed";
  alert: string | null;
}
export interface RuleChecksT {
  claim_id: string;
  locked: boolean;
  version: string | null;
  categories: RcCategory[];
  leakage: string;
  statuses: RcStatus[];
  can_edit: boolean;
}
/** The Add / Edit Line Item form's values (amounts as typed). */
export interface RcValues {
  section: string;
  description: string;
  page: string;
  rcv: string;
  acv: string;
  total: string;
  leak: string;
  corrected_amount: string;
}
