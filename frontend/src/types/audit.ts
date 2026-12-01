/** Central Audit Trail (PRD v2.1 §15.5). */
export interface AuditSource {
  document_id: string | null;
  document: string | null;
  page: number | null;
  href: string | null;
}

export interface AuditEventT {
  id: number;
  at: string;
  claim_id: string | null;
  insured: string | null;
  stage: string | null;
  stage_label: string | null;
  stage_href: string | null;
  action: string;
  actor: string | null;
  actor_type: "user" | "system";
  role: string | null;
  entity: string | null;
  entity_id: string | null;
  before: unknown;
  after: unknown;
  reason: string | null;
  model: string | null;
  rule_version: string | null;
  config_version: string | null;
  finding_id: string | null;
  correlation_id: string | null;
  status: string | null;
  source: AuditSource | null;
}

export interface AuditPage {
  items: AuditEventT[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface AuditFacets {
  actions: string[];
  actors: string[];
  stages: { key: string; label: string }[];
  statuses: string[];
  claims: { id: string; insured: string | null }[];
}

export interface AuditFilters {
  claim: string[];
  date_from: string;
  date_to: string;
  stage: string;
  action: string;
  actor: string;
  status: string;
}

export const EMPTY_FILTERS: AuditFilters = { claim: [], date_from: "", date_to: "", stage: "", action: "", actor: "", status: "" };
