export interface User {
  id: string;
  username: string;
  name: string;
  role: string;
  role_label: string;
  title: string | null;
  initials: string;
  perms: string[];
  authority_limit: string | null;
}

export interface Ref {
  document_id: string;
  page: number;
  bbox?: number[] | null;
  lines?: string[];
  observation?: number;
}

export interface ClaimCard {
  id: string;
  insured_name: string | null;
  policy_number: string | null;
  carrier: string | null;
  loss_type: string | null;
  loss_date: string | null;
  reported_date: string | null;
  property_address: string | null;
  reported_amount: string | null;
  currency: string;
  status: string;
  status_label: string;
  priority: string;
  assigned_to: string | null;
  documents: number;
  open_exceptions: number;
  items_to_review: number;
  current_stage: string | null;
  updated_at: string;
  created_at: string;
}

export interface StageT {
  key: string;
  seq: number;
  label: string;
  status: string;
  note: string | null;
  started_at: string | null;
  completed_at: string | null;
  completed_by: string | null;
  open_items: number;
  blocker: boolean;
  can_act: boolean;
}

export interface AuditT {
  id: number;
  at: string;
  actor: string | null;
  role: string | null;
  action: string;
  entity: string | null;
  entity_id: string | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  reason: string | null;
}

export interface ClaimDetail extends ClaimCard {
  property_type: string | null;
  cause_of_loss: string | null;
  description: string | null;
  contact: { name?: string; phone?: string; email?: string } | null;
  status_reason: string | null;
  locked: boolean;
  stages: StageT[];
  next_action: { stage: string | null; label: string; detail: string | null; kind: string };
  exposure: { amount: string | null; basis: string; refs: Ref[] };
  as_of: string;
  activity: AuditT[];
}

export interface DocT {
  id: string;
  claim_id: string;
  filename: string;
  size: number;
  kind: string;
  mime: string | null;
  pages: number;
  status: string;
  status_detail: string | null;
  duplicate_of: string | null;
  doc_type: string | null;
  doc_type_label: string;
  machine_doc_type: string | null;
  doc_type_corrected: string | null;
  doc_type_confidence: number | null;
  ocr_used: boolean;
  uploaded_at: string;
  classification: { doc_type: string; title: string; reason: string; keyword_prior: string | null } | null;
  classification_output_id: string | null;
  classification_needs_review: boolean;
  meta: PhotoMeta | null;
  thumb: string | null;
}

export interface LineT {
  id: string;
  page: number;
  text: string;
  bbox: number[];
  conf: number | null;
}

export interface DocDetail extends DocT {
  page_list: { number: number; width: number; height: number; source: string; image: string; lines: LineT[] }[];
}

export interface FieldT {
  name: string;
  label: string;
  hint?: string;
  output_id: string;
  key: string;
  document_id: string;
  document_name: string | null;
  page: number | null;
  refs: Ref[];
  machine_value: string | null;
  corrected_value: string | null;
  value: string | null;
  confidence: number | null;
  check: { status?: string; match?: number | null; ocr_conf?: number | null };
  kind: string | null;
  needs_review: boolean;
  review_status: string;
  second_opinion?: { model: string; value: string | null; agree: boolean } | null;
  model: string | null;
  history: { from: string | null; to: string | null; reason: string | null; by: string; at: string }[];
}

export interface FindingT {
  id: string;
  stage: string;
  code: string;
  category: string | null;
  severity: string;
  title: string;
  detail: string | null;
  amount: string | null;
  refs: Ref[];
  data: Record<string, unknown> | null;
  origin: string;
  rule_version: string | null;
  status: string;
  disposition: { by: string; at: string; reason: string; amount?: string | null } | null;
  created_at: string;
}

export interface ValidationT {
  code: string;
  title: string;
  outcome: "pass" | "warning" | "fail" | "not_applicable";
  blocking: boolean;
  detail: string;
  refs: Ref[];
  compare: Record<string, unknown>[];
  finding: FindingT | null;
}

export interface CompletenessT {
  doc_type: string;
  label: string;
  stage: string;
  requested_from: string;
  status: "received" | "processing" | "missing" | "pending";
  documents: { id: string; filename: string }[];
}

export interface SummarySentence {
  text: string;
  refs: Ref[];
  label: string;
}

export interface InitialReviewT {
  claim_id: string;
  stage: { status: string; note: string | null; completed_at: string | null };
  can_review: boolean;
  fields: FieldT[];
  validations: ValidationT[];
  completeness: CompletenessT[];
  summary: { sentences: SummarySentence[]; method: string };
  blocking: ValidationT[];
}

export interface JobT {
  id: number;
  kind: string;
  document_id: string | null;
  model: string | null;
  status: string;
  message: string | null;
  attempts: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface Observation {
  component: string;
  damage_type: string;
  severity: string;
  description: string;
  bbox: number[] | null;
  model_confidence: string | null;
  confidence: number;
}

export interface PhotoMeta {
  exif?: { captured_at: string | null; make: string | null; model: string | null; software: string | null; gps: number[] | null; width: number; height: number };
  quality?: { blur_var: number; brightness: number; blurry: boolean; too_dark: boolean; overexposed: boolean };
  phash?: string;
  signals?: { code: string; severity: string; message: string }[];
}

export interface PhotoT {
  document_id: string;
  filename: string;
  status: string;
  image: string;
  thumb: string;
  meta: PhotoMeta | null;
  output_id: string | null;
  analysis: {
    is_damage_photo: boolean;
    area: string;
    image_quality: string;
    observations: Observation[];
    limitations: string[];
    summary: string;
    guardrail_flags: string[];
    merged_duplicates?: number;
  } | null;
  confidence: number | null;
  model: string | null;
  needs_review: boolean;
  review_status: string | null;
}

export interface RowT {
  output_id: string;
  document_id: string;
  document_name: string;
  row: number;
  cells: Record<string, string | null>;
  cell_checks: Record<string, string>;
  arith: { calc?: string; ok?: boolean };
  refs: Ref[];
  confidence: number | null;
  needs_review: boolean;
  review_status: string;
}

export interface StageViewT {
  claim_id: string;
  stage: { key: string; status: string; note: string | null; completed_at: string | null };
  groups: { document: DocT; doc_type: string; fields: FieldT[]; table: string | null; rows: RowT[] }[];
  findings: FindingT[];
}

export interface InsightT {
  kind: string;
  stage: string;
  severity: string;
  title: string;
  detail: string | null;
  refs: Ref[];
  origin: string;
  id: string;
}

export interface DashboardT {
  as_of: string;
  kpis: Record<string, number | string>;
  by_status: Record<string, number>;
  claims: ClaimCard[];
}

export interface HealthT {
  ok: boolean;
  ollama: { ok: boolean; models?: string[]; error?: string };
  jobs?: { running: number; lanes?: Record<string, number | null>; last_model: string | null };
  models: { extract: string; fast: string; photo: string; second: string; second_opinion: boolean };
}

export interface DemoUser {
  username: string;
  name: string;
  role: string;
  role_label: string;
  title: string | null;
}
