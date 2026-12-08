import type { Role } from "./types/v21";

export interface User {
  id: string;
  username: string;
  name: string;
  role: Role;
  role_label: string;
  title: string | null;
  initials: string;
  perms: string[];
  authority_limit: string | null;
}

/** Another value printed for a field, with where it is printed (refs carry no document id: the field's own). */
export interface AltValueT {
  value: string | null;
  lines?: string[] | null;
  refs?: Omit<Ref, "document_id">[] | null;
}

export interface Ref {
  document_id: string;
  page: number;
  bbox?: number[] | null;
  lines?: string[];
  observation?: number;
  /** For a spreadsheet: the sheet cells the cited reading-copy line stands for, e.g. "SOV!A5:K5". */
  cell?: string;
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
  /** "SMB" or "MMB", picked by a person (7 Dec 2026); null until then. */
  business_segment: "SMB" | "MMB" | null;
}

/** A removed claim in the Removed list (GET /api/claims/removed): kept with all its data, and restorable. */
export interface RemovedClaimT extends ClaimCard {
  removed_at: string;
  removed_by: string | null;
  removed_reason: string | null;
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
  /** Calm review (1 Dec 2026): what a person settled, and open + decided. The tracker, the page and the sign-off bar
   *  read these, so their counts agree. Optional while an older server is live. */
  decided_items?: number;
  total_items?: number;
  /** The readings part of open_items, by document: what "Readings to check" lists (largest first). */
  readings?: ReadingDocT[];
  /** Claim pages (5 Dec 2026): the rules' checks on this stage by outcome ({"pass": 7, "flag": 1, "na": 1}). */
  checks?: Record<string, number>;
  blocker: boolean;
  can_act: boolean;
}

/** One rules check of a stage (GET /api/claims/{id}/checks?stage=): a passed, unrun or not-applicable one. */
export interface StageCheckT {
  check_id: string;
  label: string;
  value: string | null;
  reference: string | null;
  reason: string | null;
  source_refs: Ref[];
  rule_version: string | null;
}

export interface StageChecksT {
  stage: string;
  counts: Record<string, number>;
  passed: StageCheckT[];
  unable: StageCheckT[];
  not_applicable: StageCheckT[];
  evaluated_at: string | null;
}

/** AI readings of one document (or of the whole claim, document_id null) waiting for a person, by kind of reading. */
export interface ReadingDocT {
  document_id: string | null;
  filename: string | null;
  n: number;
  kinds: Record<string, number>;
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
  /** Valid / Invalid / Failed / Processing (services/queues.audit_status), the same rule the Workbench uses. */
  audit_status?: "valid" | "invalid" | "failed" | "processing";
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
  meta: DocMeta | null;
  thumb: string | null;
  /** An email, sheet or Word file is read through a PDF reading copy: /files/documents/{id}/copy. */
  has_copy?: boolean;
  /** Child documents: a page range of a split file (segment) or a file that arrived attached to an email. */
  parent_id?: string | null;
  page_from?: number | null;
  page_to?: number | null;
  first_page?: number;
  is_segment?: boolean;
  active?: boolean;
  source?: { channel?: string; reason?: string; how?: string; pages?: number[]; [k: string]: unknown } | null;
  segmentation?: SegmentationT | null;
  segmentation_output_id?: string | null;
  segmentation_needs_review?: boolean;
}

export interface SegmentPartT {
  pages: [number, number];
  reason: string;
  doc_type: string | null;
  confidence: number;
  how: string;
  joined: string[];
  document_id: string;
}

export interface SegmentationT {
  whole_doc_type: string;
  raw_parts: number;
  parts: SegmentPartT[];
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
  parent?: { id: string; filename: string; pages: number } | null;
  children?: { id: string; filename: string; kind?: string; doc_type: string | null; status: string; page_from: number | null; page_to: number | null }[];
  /** context-v1: the photo-log entry suggested for this photo; it links texts only once a reviewer accepts it. */
  photo_log?: { output_id: string; key: string; entry: string | null; p: number | null; review_status: string; refs: Ref[] } | null;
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
  /** The model's text when it differs from the cleaned machine value (e.g. a misread currency sign). */
  raw_value?: string | null;
  corrected_value: string | null;
  value: string | null;
  confidence: number | null;
  /** `alternatives`: other values printed for this field (each where it is printed). A `conflict` lists them; a value
   * its label settled keeps them for reference. */
  check: {
    status?: string;
    match?: number | null;
    ocr_conf?: number | null;
    note?: string;
    alternatives?: AltValueT[];
    /** form-v1: answers the box check did not take (printed in another field's box), with that box and where. */
    rejected?: { value: string; box?: string | null; reason?: string | null; lines?: string[]; refs?: Ref[] }[];
  };
  kind: string | null;
  needs_review: boolean;
  review_status: string;
  second_opinion?: { model: string; value: string | null; agree: boolean } | null;
  /** Calibrated confidence (confidence-v1): p that the value is right; verified above the threshold whose held-out
   * precision is >= 0.99; `failed` names the signals that kept it below. `conflict` (signals-v2): two different
   * values are printed and the field's label does not settle which is its, so a person picks one. `label_value`: what
   * the field's own label prints when that differs from a value that is not Verified, offered as "Use this". */
  calibrated?: {
    p: number;
    verified: boolean;
    threshold: number;
    failed: string[];
    version: string;
    signals?: string;
    conflict?: boolean;
    settled_by_label?: boolean;
    label_value?: { value: string; page?: number | null; bbox?: number[] | null; lines?: string[] | null } | null;
  } | null;
  /** A closer re-read of the cited region at 300 DPI (a signal only; the value stays as extracted). `partial`: it read
   * the start of the value; `misread`: it slipped on a digital page, so the score ignores it. */
  reread?: {
    value: string | null;
    raw: string | null;
    status: "agree" | "disagree" | "partial" | "misread" | "unreadable";
    agrees_with: string | null;
    model: string;
  } | null;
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
  /** `reason` is null for an accept made in one click (calm review, 1 Dec 2026). */
  disposition: { by: string; at: string; reason: string | null; amount?: string | null; treatment?: string | null } | null;
  created_at: string;
}

/** POST /api/claims/{id}/findings/disposition: one decision for a group, each finding with its own audit row. `before`
 *  holds each decided finding's status before, which its Undo puts back. */
export interface GroupDecisionT {
  group: string;
  done: FindingT[];
  before: Record<string, string>;
  skipped: { id: string; why: string }[];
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
  /** A missing document's finding (DOC.missing.*): waived by a person, or closed by the upload. */
  finding?: FindingT | null;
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
  /** The runner lane the step waits for: "cpu" (reading pages, rules) or "gpu" (model calls). */
  lane: string;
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
  /** Other labels the model gave the same spot (folded server-side so one box is drawn once). */
  also?: { damage_type: string; severity: string; description: string; confidence: number }[];
  /** photo-v5: the close-up check of this box ("kept": confirmed; "unsure": not confirmed, counts only once a reviewer
   * accepts the photo). Absent on photo-v3 boxes. */
  check?: "kept" | "unsure";
  /** photo-v5: how the steps agree about this box, in words ("seen in the full read, confirmed close up"). */
  agreement?: string;
  checked_by?: "close_up" | "second";
  /** photo-v5 with the collage split (PHOTO_PANELS=on): which photo of the image the box is in (1-based, reading order)
   * and that photo's 0-1 rect in the whole image. Absent on a single photo. */
  panel?: number;
  panel_rect?: number[];
}

/** photo-v5: the photo's answer, decided by code from the steps. null when the photo is not analysed yet. */
export type PhotoGroup = "damage" | "look" | "context";

/** One photo of an image that holds several (photo-v5's collage split), in reading order. */
export interface PhotoPanelT {
  /** 0-1 box in the whole image: x0, y0, x1, y1. */
  rect: number[];
  /** That photo's own answer. */
  group: PhotoGroup;
  /** Where it sits, in words: "left photo", "top-right photo"; "photo 2" when two would share a name. */
  name: string;
}

/** One step of the photo read, for "How the AI read this". */
export interface PhotoCheckT {
  step: "quick_look" | "full_read" | "close_up" | "second_opinion" | "copy" | string;
  model: string | null;
  answer: string;
  seconds: number | null;
}

export interface PhotoMeta {
  exif?: { captured_at: string | null; make: string | null; model: string | null; software: string | null; gps: number[] | null; width: number; height: number };
  quality?: { blur_var: number; brightness: number; blurry: boolean; too_dark: boolean; overexposed: boolean };
  phash?: string;
  signals?: { code: string; severity: string; message: string }[];
}

/** What intake learned from an .eml file (headers as written; attachments filed as child documents). */
export interface EmailMetaT {
  from: string;
  to: string;
  cc: string;
  date: string | null;
  subject: string;
  message_id?: string;
  body_type: string;
  body_chars: number;
  attachments: number;
  inline_images_skipped: number;
  other_parts_skipped: number;
  filed?: number;
  repeats?: number;
  not_filed?: { filename: string; reason: string }[];
}

/** A statement of values read by rules (sov-v1): which columns were read and how the values add up. */
export interface SovSummaryT {
  sheet: string;
  header_row: number;
  columns: string[];
  unmapped_columns: number;
  locations: number;
  totals_row: number | null;
  totals: Record<string, string>;
  sums: Record<string, string>;
  subtotal_rows: number;
  values: { method: "sum" | "names"; rows_adding_up?: number; rows?: number; other_sets?: number; other_set_rows?: number | null };
}

export interface SheetMetaT {
  sheets: number;
  hidden_sheets: number;
  rows: number;
  cells: number;
  reader: string;
  sov: SovSummaryT | null;
}

/** Photo facts, or for an email / sheet / Word file what intake learned and where its reading copy is. */
export interface DocMeta extends PhotoMeta {
  email?: EmailMetaT;
  sheet?: SheetMetaT;
  docx?: { renderer: "word" | "python"; note?: string; fallback?: string };
  copy?: string;
  /** Pictures found on a PDF's pages (fig-v1): photos filed as child documents, scans read into the page text. */
  figures?: { version: string; photos: number; documents: number; filed: number; repeats: number; not_filed: number; document_pages?: number[] };
  /** A picture of a page of another file of the claim (pagecopy-v1): with the switch on it is counted once, as that page. */
  page_copy?: PageCopyT;
}

export interface PageCopyT {
  version: string;
  /** The PDF whose page this picture shows; null when no page agrees. */
  of: string | null;
  file?: string;
  page?: number;
  /** Alignment score 0-1 and the page tiles that disagree (0 for a true copy). */
  score?: number;
  bad_tiles?: number;
  tiles?: number;
  /** Twin pages of the same PDF that agree as well (a sketch printed twice). */
  same_as?: number[];
  why?: string;
  dismissed?: { by: string; user_id: string; at: string; reason: string };
}

/** Where a photo printed on a page of another file of the claim was found (fig-v1); null for an uploaded photo. */
export interface PhotoSourceT {
  parent_id: string;
  parent_filename: string | null;
  page: number;
  /** k-th photo of `of` on that page, in reading order. */
  k: number;
  of: number;
  /** The caption printed with the photo, as the file has it (unverified); "" when there is none. */
  caption: string;
  caption_lines: string[];
  /** The caption was the file's page heading or footer, so it is not shown as the photo's caption. */
  heading_removed?: boolean;
  /** The photo's box on the parent page, 0-1 of the page width and height. */
  bbox: number[] | null;
}

/** photo-v3: does the photo visibly show what its caption says ("none": no caption). A review signal, not a finding. */
export type CaptionMatch = "yes" | "partly" | "no" | "unclear" | "none";

export interface PhotoT {
  document_id: string;
  filename: string;
  status: string;
  image: string;
  thumb: string;
  source: PhotoSourceT | null;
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
    /** photo-v3 fields (absent on older analyses). */
    subject?: string;
    image_kind?: "damage_photo" | "document" | "diagram" | "other";
    caption_match?: CaptionMatch;
    caption_note?: string;
    /** The neutral context the model was given (page, caption, nearby lines), as sent. */
    context?: { text: string; page?: number; k?: number; of?: number; doc_type?: string | null; filename?: string; caption?: string; nearby?: string[] } | null;
    /** photo-v5 fields (absent on photo-v3 analyses). */
    pipeline?: "v5";
    scene?: string;
    /** Boxes the close-up check found no damage in: kept for the audit trail, never shown as damage. */
    withheld?: { component: string; damage_type: string; severity: string; description: string; bbox: number[] | null; reason: string; panel?: number; panel_rect?: number[] }[];
    /** Set when this photo is a copy of one already read: its result is reused. */
    copy_of?: string | null;
    /** The collage split: the photos this image holds (2 to 4). Absent on a single photo, and on readings stored before
     * 30 Nov 12:55 (their boxes still carry `panel` and `panel_rect`). */
    panels?: PhotoPanelT[];
  } | null;
  confidence: number | null;
  model: string | null;
  needs_review: boolean;
  review_status: string | null;
  /** photo-v5 (derived for photo-v3 results by the API): the answer and how it was reached. */
  group: PhotoGroup | null;
  area: string | null;
  /** One plain sentence: "Visible damage: peeling on the ceiling.", "Needs a look: …", "No damage visible (…)." */
  verdict: string | null;
  /** The highest severity of the boxes that count. */
  severity: string | null;
  checks: PhotoCheckT[];
  /** How the steps agree, in words; shown instead of the model's own confidence. */
  agreement: string | null;
  /** The photo shows damage its caption does not fit: the one case where the caption is shown beside the verdict. */
  caption_mismatch: boolean | null;
  /** Indexes of the boxes a reviewer set aside ("not damage"). */
  dismissed: number[];
}

export interface RowT {
  output_id: string;
  document_id: string;
  document_name: string;
  row: number;
  cells: Record<string, string | null>;
  cell_checks: Record<string, string>;
  arith: { calc?: string; ok?: boolean; rule?: string };
  /** A statement-of-values row: its row number in the sheet (cited as "R12 |" in the reading copy). */
  sheet_row?: number | null;
  method?: string;
  refs: Ref[];
  confidence: number | null;
  needs_review: boolean;
  review_status: string;
}

export interface StageViewT {
  claim_id: string;
  stage: { key: string; status: string; note: string | null; completed_at: string | null };
  groups: { document: DocT; doc_type: string; fields: FieldT[]; table: string | null; rows: RowT[]; rows_total?: number }[];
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

export interface GpuModelT {
  name: string;
  size_mb: number;
  vram_mb: number;
  on_gpu: number | null;
  forced_layers: boolean;
  /** Layers of the latest load on the GPU, as Ollama's log prints them ("offloaded 32/34 layers to GPU"). */
  layers?: { gpu: number; total: number } | null;
  /** The GPU_LAYERS step planned for this model (null: Ollama places it). */
  planned_layers?: number | null;
}

/** About how long a claim's queued and running steps take (services/jobs.eta, measured seconds per page). */
export interface EtaT {
  seconds: number;
  steps: number;
  unknown: number;
  rates: Record<string, number>;
}

export interface GpuT {
  models: GpuModelT[];
  card: { used_mb: number; total_mb: number; util_pct: number } | null;
  degraded: boolean;
  hint: string | null;
}

/** An app holding GPU memory. kind: auto (closed automatically when a job needs the room), protected (never closed:
 *  Windows, Ollama, this app, editors, terminals), click (an administrator may close it). */
export interface GpuHolderT {
  pid: number;
  name: string;
  mb: number;
  kind: "auto" | "protected" | "click";
  app: string | null;
}

export interface GpuCloseT {
  id: number;
  at: number; // epoch seconds
  name: string | null;
  pid: number | null;
  mb: number | null;
  how: string; // closed | terminated | failed | gone
  auto: boolean;
  by: string | null;
}

/** The GPU guard (backend services/gpu.py): before each GPU job it makes room for the model, or says why the job waits. */
export interface GpuGuardT {
  state: "idle" | "ok" | "waiting" | "override" | "unknown" | "off";
  model: string | null;
  free_mb: number | null;
  need_mb: number | null;
  since: number | null; // epoch seconds: when the current wait began
  checked_at: number | null;
  message: string | null;
  override: boolean;
  override_by: string | null;
  override_why: "click" | "timeout" | null;
  fallback: boolean; // running at a lower GPU step than planned
  planned_layers: number | null;
  enabled: boolean;
  wait_max_s: number;
  closed: GpuCloseT[];
  holders: GpuHolderT[];
  autoclose: string[];
  auto_close: boolean;
}

export interface HealthT {
  ok: boolean;
  ollama: { ok: boolean; models?: string[]; error?: string };
  gpu?: GpuT;
  guard?: GpuGuardT;
  /** `paused`: this server's job runner is off (RUN_JOBS=off), so queued steps never start. */
  jobs?: { running: number; lanes?: Record<string, number | null>; last_model: string | null; paused?: boolean };
  models: { extract: string; fast: string; photo: string; second: string; second_opinion: boolean; text?: string; vision?: string };
  /** Every job a local model does, its model and whether it runs today (app/services/model_roles.py; absent from an
   * older server). */
  model_jobs?: { key: string; job: string; model: string | null; on: boolean; note: string | null }[];
}

export interface DemoUser {
  username: string;
  name: string;
  role: string;
  role_label: string;
  title: string | null;
}

/* ---------- Build #2: adjuster findings and policy & coverage ---------- */

export interface StageStateT {
  key: string;
  status: string;
  note: string | null;
  completed_at: string | null;
}

/** A reviewer's decision. Superseded, never edited; each one writes an audit event. */
export interface DecisionT {
  id: number;
  subject: string;
  decision: string;
  rationale: string | null;
  refs: Ref[];
  by: string;
  role: string | null;
  at: string;
}

export interface SideT {
  text: string | null;
  refs: Ref[];
}

export interface ComparisonT {
  key: string;
  label: string;
  fnol: SideT;
  adjuster: SideT;
  details: { kind: "added" | "missing"; item: string | null; text: string; refs: Ref[] }[];
  outcome: "match" | "expanded" | "missing" | "contradiction" | "unclear" | "unavailable";
  outcome_label: string;
  summary: string;
}

export interface SuggestedPhotoT {
  document_id: string;
  filename: string;
  thumb: string;
  observation: number;
  component: string | null;
  damage_type: string | null;
  labels: string[];
  severity: string | null;
  bbox: number[] | null;
  confidence: number | null;
  output_id: string;
  review_status: string;
}

export interface InventoryItemT extends RowT {
  /** Decision subject: `item:<id>`, or `row:<output id>` when the model read no item id. */
  subject: string;
  /** Wrapped-cell fragments from the next table line(s), shown on this item instead of as items of their own. */
  continuation: { text: string; columns: string[]; output_id: string | null; refs: Ref[] }[];
  item_id: string | null;
  values: Record<string, string | null>;
  photo_ids: string[];
  photo_ids_in_file: string[];
  pre_existing: boolean;
  suggested_photos: SuggestedPhotoT[];
  decision: DecisionT | null;
}

export interface ReserveCmpT {
  label: string;
  amount: string;
  refs: Ref[];
  variance: string;
  variance_pct: string | null;
  within: boolean;
}

export interface ReserveT {
  amount: string | null;
  currency: string;
  refs: Ref[];
  expense: string | null;
  expense_refs: Ref[];
  date: string | null;
  basis: string;
  band_pct: string;
  rule_version: string;
  comparisons: ReserveCmpT[];
  note: string;
}

export interface GapT {
  code: string;
  severity: string;
  title: string;
  detail: string;
  refs: Ref[];
}

export interface AdjusterViewT {
  claim_id: string;
  stage: StageStateT;
  can_review: boolean;
  report: DocT | null;
  fields: FieldT[];
  inventory: InventoryItemT[];
  comparison: ComparisonT[];
  reserve: ReserveT;
  gaps: GapT[];
  photos: { document_id: string; filename: string; thumb: string }[];
  findings: FindingT[];
  rule_version: string;
}

export interface CoverageItemT {
  subject: string;
  source: string;
  item_id: string | null;
  label: string;
  location: string | null;
  detail: string | null;
  category: string;
  category_label: string;
  limit: { label: string; amount: string | null; refs: Ref[] } | null;
  evidence_refs: Ref[];
  proposal: { status: string; rationale: string; refs: Ref[]; label: string; rule: string };
  decision: DecisionT | null;
}

export interface ClauseT {
  ref: string;
  title: string;
  parts: { title: string; summary: string; output_id: string }[];
  refs: Ref[];
  type: string;
  relevance: "supports" | "applies" | "potential" | "not_indicated" | string;
  note: string | null;
}

export interface CoverageViewT {
  claim_id: string;
  stage: StageStateT;
  can_decide: boolean;
  policy_document: DocT | null;
  fields: FieldT[];
  term: { loss_date: string | null; start: string | null; end: string | null; inside: boolean | null; refs: Ref[] };
  cause: { text: string | null; refs: Ref[]; by: string | null; water?: boolean; sudden?: boolean; gradual?: boolean; flood?: boolean };
  items: CoverageItemT[];
  clauses: ClauseT[];
  counts: Record<string, number>;
  decided: number;
  findings: FindingT[];
  rule_version: string;
}

/* ---------- Build #3: estimate analysis, invoices & financials, settlement (PRD 5.7-5.9) ---------- */

/** A priced line as read from an estimate or invoice. Money is an exact decimal string from the API. */
export interface PricedLineT {
  output_id: string;
  document_id: string;
  row: number;
  refs: Ref[];
  code: string | null;
  description: string | null;
  unit: string | null;
  qty: string | null;
  unit_price: string | null;
  total: string | null;
  dep_pct: string | null;
  depreciation: string | null;
  acv: string | null;
  arith_ok: boolean | null;
  method: string;
  needs_review: boolean;
  review_status: string;
  /** the room cell the reader found (est.line_view), when the table has one */
  room?: string | null;
  /** bills-v1: what the line bills for, read from its words (services/billing.py) */
  bills?: BillsT;
}

/** bills-v1 (1 Dec 2026): what one estimate line bills for. `what` is the sentence ("Paints the countertop"); `sure`:
 *  both the work and the item were read, so the line can be matched on them (otherwise only a word-for-word copy). */
export interface BillsT {
  work: string[];
  items: string[];
  qualifiers: string[];
  components: string[];
  what: string | null;
  sure: boolean;
  bare: boolean;
  version: string;
}

/** Why two lines read as one charge billed twice: Same work, Same item (or Word for word), Same room or section,
 *  Same quantity. ok null: the estimate does not show it. */
export interface WhyChipT {
  label: string;
  ok: boolean | null;
  detail: string;
}

/** A line in the look-alike list (bills-v1 `checked`). */
export interface BriefLineT {
  output_id: string;
  document_id: string;
  row: number;
  code: string | null;
  description: string | null;
  room: string | null;
  total: string | null;
  what: string | null;
  refs: Ref[];
}

/** Two lines the old word test called a repeat that bill for different things: checked, not flagged. */
export interface CheckedPairT {
  line: BriefLineT;
  other: BriefLineT;
  reason: string;
  within: string | null;
}

export interface EstimateVersionT {
  document_id: string;
  filename: string;
  label: string;
  version: number | null;
  current: boolean;
  uploaded_at: string;
  ocr: boolean;
  header: Record<string, { label: string; value: string | null; refs: Ref[] }>;
  fields: FieldT[];
  lines: PricedLineT[];
  line_total: string;
  methods: { layout: number; model: number };
}

export interface ReconCheckT {
  code: string;
  label: string;
  ok: boolean | null;
  computed: string | null;
  printed: string | null;
  difference: string | null;
  basis: string;
  refs: Ref[];
}

export interface DeltaChangeT {
  kind: "added" | "removed" | "quantity" | "rate" | "changed";
  code: string | null;
  description: string | null;
  before: PricedLineT | null;
  after: PricedLineT | null;
  fields: string[];
  delta: string;
}

export interface DeltaT {
  from: string;
  to: string;
  from_document: string;
  to_document: string;
  changes: DeltaChangeT[];
  header: { key: string; label: string; before: string | null; after: string | null; delta: string | null }[];
  lines_delta: string;
}

export type FlagCategory = "quantity" | "price" | "duplicate" | "out_of_scope";

export interface EstFlagT {
  category: FlagCategory;
  category_label: string;
  code: string | null;
  line: PricedLineT;
  title: string;
  rule: string;
  source: string;
  submitted: string;
  reference: string | null;
  rcv_impact: string;
  acv_impact: string;
  refs: Ref[];
  other?: PricedLineT;
  variance_qty?: string;
  /** Scope flags: the same line item's other lines (one per room). One decision covers them, and the amounts add them up. */
  repeats?: PricedLineT[];
  /** Scope flags with repeats: the lines the flag covers, its own included. */
  lines?: number;
  /** Price flags: the price-record version and what the line was checked against. */
  pricing_version?: string;
  pricing_basis?: PricingBasis;
  /** Duplicate flags (bills-v1): "work" (the same work on the same item) or "copy" (word for word), the room or
   *  section both lines sit in, the chips that say why, and the shared work in words ("Painting the walls"). */
  match?: "work" | "copy";
  within?: string | null;
  why?: WhyChipT[];
  shared?: string | null;
  finding: FindingT | null;
}

export interface AmountsByStatusT {
  potential: string;
  evidence_requested: string;
  /** potential + evidence requested: still waiting on a person */
  under_review: string;
  confirmed: string;
  dismissed: string;
  identified: string;
  counts: { open: number; confirmed: number; closed: number };
}

export interface CategoryAmountsT extends AmountsByStatusT {
  category: string;
  label: string;
}

/** What a line's unit price was checked against: an applicable public record, the demo list, or nothing (context). */
/** public: an applicable public record; demo: the made-up list (the seeded demo claim only); context: records that
 * may not flag; none: no record covers the line (it is not price-checked). */
export type PricingBasis = "public" | "demo" | "context" | "none";

/** One price printed in a public record (services/price_records.json), with whether it may flag this claim's lines. */
export interface PriceRecordT {
  item: string;
  source: string;
  page: number;
  vendor: string;
  printed: string;
  unit_printed: string;
  column: string;
  price_printed: string;
  unit: string;
  price: string;
  /** May this record flag a line under the region policy (same state, within 36 months of the loss)? */
  applicable: boolean;
  why: string;
  short: string;
  issuer: string;
  title: string;
  kind: string;
  url: string;
  effective: string;
  region: { state: string; area?: string };
}

export interface PublicPricesT {
  item: string;
  label: string;
  unit: string;
  version: string;
  policy: string;
  low: string;
  high: string;
  n: number;
  sources: number;
  applicable: number;
  applicable_high: string | null;
  records: PriceRecordT[];
}

export interface PriceSourceT {
  id: string;
  short: string;
  issuer: string;
  title: string;
  kind: string;
  url: string;
  effective: string;
  effective_note: string | null;
  region: { state: string; area?: string };
  retrieved: string;
  sha256: string;
  note: string;
  records: number;
}

/** How many of the current version's priced lines each kind of price reference covers (counts only). */
export interface PriceCoverageT {
  lines: number;
  priced: number;
  applicable: number;
  context: number;
  demo: number;
  none: number;
  demo_list: boolean;
  version: string;
}

export interface BenchmarkT {
  code: string | null;
  description: string | null;
  unit: string | null;
  unit_price: string;
  /** null when the public records are context only and nothing else covers the line. */
  reference: string | null;
  /** null when no record covers the line (basis "none"). */
  reference_label: string | null;
  /** null: not checked (context only, or no record). */
  within: boolean | null;
  basis: PricingBasis;
  pricing_version: string;
  policy: string;
  public: PublicPricesT | null;
  refs: Ref[];
}

export interface ScopeRowT {
  code: string | null;
  description: string;
  total: string | null;
  refs: Ref[];
  items: { item_id: string | null; component: string | null; pre_existing: boolean; coverage: string | null; refs: Ref[] }[];
  status: "general" | "in_scope" | "no_match" | "pre_existing_only" | "not_covered";
  note: string | null;
}

/** The scope check waits while no damage item is in the file: no adjuster report yet (`report` false), or none of its
 * damage items was read. One note, not a finding: there is nothing to decide. */
export interface ScopeWaitsT {
  title: string;
  detail: string;
  report: boolean;
}

export interface EstimateViewT {
  stage: StageStateT;
  versions: EstimateVersionT[];
  current: string | null;
  reconciliation: ReconCheckT[];
  deltas: DeltaT[];
  flags: EstFlagT[];
  /** bills-v1: the look-alike pairs checked and not flagged (at most 60 listed; `checked_count` says how many) */
  checked?: CheckedPairT[];
  checked_count?: number;
  bills_version?: string;
  benchmarks: BenchmarkT[];
  scope: ScopeRowT[];
  scope_waits?: ScopeWaitsT | null;
  /** The demo reference (made up), used where no applicable public record covers a line. */
  pricing_source: { name: string; region: string; effective: string; note: string };
  pricing_sources: PriceSourceT[];
  pricing_version: string;
  region_policy: { id: string; text: string; months: number };
  loss_state: string | null;
  /** Where the loss's state was read: the claim, else the FNOL's property address, else the adjuster report. */
  loss_state_from: "claim" | "fnol" | "adjuster_report" | null;
  loss_state_refs: Ref[];
  /** The made-up demo list may check this claim's lines: the seeded demo claim only. */
  demo_list: boolean;
  price_coverage: PriceCoverageT | null;
  summary: { by_category: CategoryAmountsT[]; total: AmountsByStatusT };
  findings: FindingT[];
  tolerances: { total: string; quantity_pct: string; price_pct: string };
  rule_version: string;
  can_review: boolean;
  locked: boolean;
}

export interface FinFlagT {
  category: FlagCategory | "total";
  category_label: string;
  invoice: string | null;
  document_id: string;
  row: number | null;
  title: string;
  detail: string;
  amount: string;
  refs: Ref[];
  other?: string;
  other_document_id?: string;
  match?: string;
  estimate_code?: string;
  finding: FindingT | null;
  /** leak-v1: the charge beside what it is checked against, and how the amount is worked out (components/Compare.tsx). */
  compare?: CompareT | null;
  /** Every amount the figure uses is printed where its line points (true), one is not: the model's reading (false), or
   * not checked (null). A reading still counts as potential leakage, and says so. */
  amount_printed?: boolean | null;
  /** On a charge not in the estimate: the one finding of its invoice covers this many charges. */
  group?: { lines: number; amount: string; unprinted: string; unprinted_lines: number };
  /** Over the estimate (quantity, price): what was billed against what the estimate allows, and the allowed part's
   * whole-percent share of the billed figure (server-worked; the page draws the bar from it). */
  measure?: MeasureT;
  /** A charge not in the estimate whose line has no total read (a quantity, no price): its amount is not $0, it is
   * unknown, and adds nothing until it is checked. */
  unread?: boolean;
}

export interface MeasureT {
  billed: string;
  allowed: string;
  unit: string | null;
  money: boolean;
  allowed_pct: number;
}

/** The invoices screen's answer in one line (api/settlement.py verdict). `blocked`: invoices whose open total flag says
 * their lines do not add up to the printed total, with the part no line explains (`gap`, negative when the lines add up
 * to more). `bars`: estimate, invoice total and (when a total is off) what the lines add up to, `pct` of the largest. */
export interface VerdictT {
  headline: string;
  blocked: { document_id: string; invoice: string; total: string; lines_total: string; lines: number; unread?: number; gap: string }[];
  bars: { key: "estimate" | "invoiced" | "lines"; label: string; amount: string; pct: number }[];
}

/** One line on a side of a comparison, with which of its amounts its page prints (true), does not (false) or was not
 * checked (null). `score` on the estimate lines nearest a charge that matches none: the share of words in common. */
export interface CmpLineT {
  output_id: string;
  document_id: string;
  row: number;
  code: string | null;
  description: string | null;
  name: string;
  room: string | null;
  unit: string | null;
  qty: string | null;
  unit_price: string | null;
  total: string | null;
  printed: { qty?: boolean | null; unit_price?: boolean | null; total?: boolean | null };
  refs: Ref[];
  score?: number;
}

export interface CmpValueT {
  label: string;
  value: string | null;
  money?: boolean;
  printed: boolean | null;
}

export interface CmpSideT {
  role: string;
  label: string;
  document_id: string | null;
  lines: CmpLineT[];
  values: CmpValueT[];
  note: string | null;
  refs: Ref[];
}

/** One step of the amount: `op` before it ("−", "×", "="), a quantity when `qty` (with its unit), else money. */
export interface CmpStepT {
  label: string;
  value: string | null;
  unit: string | null;
  qty: boolean;
  op: string | null;
  printed: boolean | null;
  result: boolean;
}

export interface CompareT {
  left: CmpSideT;
  right: CmpSideT | null;
  closest?: CmpLineT[];
  steps: CmpStepT[];
  same?: string;
}

/** "Needs you" on the invoices screen, grouped by kind (leak-v1): `items` index FinancialsViewT.flags, open ones only,
 * largest first; the charges not in the estimate also by the one finding per invoice that covers them. */
export interface LeakGroupT {
  category: FinFlagT["category"];
  label: string;
  items: number[];
  decisions: number;
  amount: string;
  unprinted: string;
  unprinted_items: number;
  /** charges with no amount read (a quantity, no price): they add nothing (guided review; absent from an older server) */
  unread_items?: number;
  findings?: { key: string; invoice: string | null; document_id: string; items: number[]; amount: string; unprinted: string; unprinted_items: number; unread_items?: number }[];
}

export interface InvoiceT {
  document_id: string;
  filename: string;
  number: string | null;
  vendor: string | null;
  date: string | null;
  total: string | null;
  lines_total: string;
  total_ok: boolean | null;
  status: "duplicate" | "total_mismatch" | "unread" | "variance" | "matched";
  ocr: boolean;
  lines: PricedLineT[];
  fields: FieldT[];
  flags: number;
  flag_amount: string;
  duplicate: { of: string; of_document_id?: string; match: string; finding: FindingT | null } | null;
  methods: { layout: number; model: number };
  /** context-v1: what the printed total was tied to (its lines, or its backup's own printed total). */
  total_check?: InvoiceTotalCheckT | null;
  /** context-v1: whether the current estimate is this invoice's job ("different": its charges are not compared). */
  job?: { verdict: "same" | "same_work" | "different" | "unknown"; invoice_ids: string[]; estimate_ids: string[]; matched_lines: number; lines: number } | null;
}

export interface InvoiceTotalCheckT {
  basis: "lines" | "lines_on_page" | "lines_on_page_plus_printed" | "backup" | "backup_adjusted" | "backup_differs" | null;
  /** e.g. "Grand total on its backup, page 21" or "5 lines add up to". */
  label: string | null;
  compared: string | null;
  /** Why it could not be checked (ok null). */
  reason: string | null;
  /** Lines read under a quantity-only header: not money, never added up. */
  unpriced: number;
  backup_page: number | null;
  backup_refs: Ref[];
}

export interface ReconRowT {
  invoice: string | null;
  document_id: string;
  line: PricedLineT;
  estimate: (Partial<PricedLineT> & { code: string | null; description: string | null; total: string | null }) | null;
  status: "match" | "variance" | "not_in_estimate" | "separate_scope" | "duplicate";
  variance?: string[];
  score?: number;
}

export interface PaymentEvidenceT {
  document_id: string;
  filename: string;
  payment_ref: string | null;
  amount: string;
  date: string | null;
  sender: string | null;
  refs: Ref[];
  fields: Record<string, FieldT>;
  payment_id: string | null;
  status: string;
}

export interface PaymentT {
  id: string;
  kind: "prior" | "settlement";
  payment_ref: string;
  amount: string;
  currency: string;
  payee: string | null;
  status: string;
  status_label: string;
  external_ref: string | null;
  paid_on: string | null;
  note: string | null;
  calculation_id: string | null;
  evidence_document_id: string | null;
  requested_by: string | null;
  requested_at: string;
  confirmed_by: string | null;
  confirmed_at: string | null;
}

export interface IssueT {
  kind: "input" | "submit";
  code: string;
  text: string;
  stage: string;
  link: string | null;
}

export interface FinancialsViewT {
  stage: StageStateT;
  invoices: InvoiceT[];
  reconciliation: ReconRowT[];
  flags: FinFlagT[];
  /** leak-v1: the open flags grouped for "Needs you" (absent from an older server). `unprinted`: the part of `amount`
   * the invoices do not print where their lines point (the model's reading). */
  needs?: { groups: LeakGroupT[]; decisions: number; flags: number; amount: string; unprinted: string; unprinted_items: number };
  /** guided review (5 Dec 2026; absent from an older server) */
  verdict?: VerdictT;
  leakage: { by_category: CategoryAmountsT[]; total: AmountsByStatusT };
  summary: {
    estimate: { label: string | null; document_id: string | null; rcv: string | null; overhead_profit: string | null; refs: Ref[]; basis: string };
    invoiced: { submitted: string; under_review: string; confirmed_leakage: string; accepted: string; paid: string; count: number; under_review_pct_of_rcv: string | null; confirmed_pct_of_rcv: string | null };
    settlement: Partial<Record<"gross" | "acv" | "recoverable_depreciation_held" | "deductible" | "prior_payments" | "adjustments" | "net" | "currency", string>>;
    issues: IssueT[];
  };
  payment_evidence: PaymentEvidenceT[];
  prior_payments: PaymentT[];
  findings: FindingT[];
  estimate_label: string | null;
  rule_version: string;
  can_review: boolean;
  locked: boolean;
}

export interface CalcStepT {
  n: number;
  key: string;
  label: string;
  op: "=" | "-" | "+" | "info" | "subtotal" | "total";
  amount: string | null;
  running: string | null;
  refs: Ref[];
  basis: string;
  link: string | null;
}

export interface CalcResultT {
  net: string;
  gross: string;
  acv: string;
  recoverable_depreciation_held: string;
  deductible: string;
  prior_payments: string;
  adjustments: string;
  currency: string;
  method: string;
  ruleset: string;
  rounding?: string;
}

export interface AdjustmentT {
  finding_id: string;
  code: string;
  category: string | null;
  category_label: string | null;
  title: string;
  amount: string;
  line: string | null;
  rule: string | null;
  by: string | null;
  at: string | null;
  reason: string | null;
  refs: Ref[];
}

export interface CalcInputsT {
  estimate: { document_id: string; filename: string; version: string; rcv: string | null; depreciation: string | null; acv_printed: string | null; refs: Ref[] } | null;
  deductible: { amount: string | null; output_id: string | null; refs: Ref[] };
  prior_payments: { payment_id: string; payment_ref: string; amount: string; paid_on: string | null; document_id: string | null; status: string; note: string | null }[];
  adjustments: AdjustmentT[];
  ruleset: string;
  method: string;
  rounding?: string;
  fingerprint: string;
}

export interface ExceptionT {
  finding_id: string;
  stage: string;
  stage_label: string;
  code: string;
  title: string;
  severity: string;
  category: string | null;
  amount: string | null;
  treatment: "blocks" | "acknowledge" | "waivable";
  treatment_label: string;
}

export interface ApprovalT {
  level: number;
  label: string;
  status: "not_started" | "pending" | "approved" | "rejected" | "info_requested";
  status_label: string;
  by: string | null;
  by_id: string | null;
  role: string | null;
  title: string | null;
  authority_limit: string | null;
  comment: string | null;
  decided_at: string | null;
  amount: string | null;
  authority_rule: string | null;
  required_authority: string | null;
  candidates: { id: string; name: string; title: string | null; authority_limit: string | null }[];
}

export interface CalculationT {
  id: string;
  status: "draft" | "submitted" | "approved" | "rejected" | "returned" | "superseded";
  status_label: string;
  ruleset: string;
  created_by: string | null;
  created_by_id: string | null;
  created_at: string;
  inputs: CalcInputsT;
  steps: CalcStepT[];
  result: CalcResultT;
  fingerprint: string;
  stale: boolean;
  approvals: ApprovalT[];
  pending_level: number | null;
}

export interface ChecklistItemT {
  key: "approved" | "payment" | "documents" | "exceptions" | "report";
  label: string;
  ok: boolean;
  detail: string;
  alternative?: string;
}

export interface FileEventT {
  at: string;
  by: string | null;
  path: string | null;
  sha256: string | null;
  state?: string | null;
  current?: boolean;
}

export interface SettlementViewT {
  claim_id: string;
  locked: boolean;
  status: string;
  currency: string;
  stage: StageStateT;
  closure_stage: StageStateT;
  prereqs: { key: string; label: string; status: string; done: boolean }[];
  live: {
    inputs: CalcInputsT;
    steps: CalcStepT[];
    result: CalcResultT | null;
    issues: IssueT[];
    exceptions: ExceptionT[];
    not_deducted: { count: number; amount: string };
  };
  calculation: CalculationT | null;
  history: {
    id: string;
    status: string;
    status_label: string;
    net: string | null;
    created_by: string | null;
    created_at: string;
    approvals: { level: number; label: string; status_label: string; by: string | null; comment: string | null; decided_at: string | null }[];
  }[];
  payments: PaymentT[];
  prior_payments: PaymentT[];
  payment_evidence: PaymentEvidenceT[];
  closure: {
    checklist: ChecklistItemT[];
    ready: boolean;
    state_key: string;
    non_blocking: { finding_id: string; title: string; stage: string; severity: string }[];
    report: FileEventT | null;
    pack: FileEventT | null;
    closed_at: string | null;
    reopened: FileEventT | null;
  };
  approvers: { id: string; name: string; title: string | null; authority_limit: string | null }[];
  manager_band: string;
  ruleset: string;
  me: { id: string; name: string; role: string; authority_limit: string | null };
  can: {
    recommend: boolean;
    approve: boolean;
    request_payment: boolean;
    record_payment: boolean;
    close: boolean;
    reopen: boolean;
    verify_payments: boolean;
    /** a claims manager, or the testing super admin (recorded as an override) */
    close_without_payment: boolean;
    /** the testing super admin: may decide any pending level; each skipped control is recorded */
    override: boolean;
  };
}

/* ---------- reports (PRD §12): money is exact decimal strings, durations are hours ---------- */
export interface LeakageAmounts {
  potential: string;
  evidence_requested: string;
  confirmed: string;
  dismissed: string;
  under_review: string;
  identified: string;
  counts: { open: number; confirmed: number; closed: number };
}
export interface RegisterRow {
  claim_id: string;
  insured_name: string | null;
  status: string;
  status_label: string;
  currency: string;
  calculation_id: string | null;
  calculation_status: string | null;
  ruleset: string | null;
  recommended: string | null;
  approved: string | null;
  approved_calculation_id: string | null;
  paid: string | null;
  processing: string | null;
  payments: { ref: string; status: string; amount: string; external_ref: string | null; paid_on: string | null }[];
  submitted_at: string | null;
  approved_at: string | null;
  approval_hours: number | null;
  levels: { level: number; label: string; status: string; at: string | null; by: string | null }[];
  adjustments: number;
  adjustments_total: string;
}
export interface ReportFile {
  claim_id: string;
  insured_name: string | null;
  kind: "report" | "pack";
  at: string;
  by: string | null;
  sha256: string | null;
  name: string | null;
  latest: boolean;
  on_disk: boolean;
  url: string | null;
}
export interface EvalRun {
  model: string;
  images: string | null;
  started: string | null;
  documents: number;
  field_accuracy: number | null;
  cell_accuracy: number | null;
  class_accuracy: number | null;
  verified_precision: number | null;
  extract_seconds: number | null;
  fields: number;
  wrong: number;
  missed: number;
  digital: number | null;
  scanned: number | null;
}
export interface ReportsT {
  as_of: string;
  period: { from: string | null; to: string };
  currencies: string[];
  ruleset: string;
  portfolio: { claims: number; open: number; settled: number; closed: number; by_status: { status: string; label: string; count: number }[]; reported_total: string };
  settlement: {
    rows: RegisterRow[];
    adjustments: { claim_id: string; finding_id: string; category: string; category_label: string | null; title: string; amount: string; line: string | null; by: string | null; at: string | null; reason: string | null }[];
    totals: Record<"recommended" | "approved" | "paid" | "processing" | "adjustments", string>;
    median_approval_hours: number | null;
  };
  files: ReportFile[];
  exceptions: {
    rows: { category: string; label: string; total: number; open: number; confirmed: number; dismissed: number; resolved: number; open_amount: string; confirmed_amount: string; stages: string[] }[];
    total: number;
    open: number;
    blocking: number;
    by_source: Record<string, number>;
    by_stage: { stage: string; label: string; open: number; closed: number }[];
    reviewers: { name: string; decided: number; confirmed?: number; dismissed?: number; waived?: number }[];
    leakage: { by_category: ({ category: string; label: string } & LeakageAmounts)[]; total: LeakageAmounts };
    confirmed_adjustments: string;
  };
  ai: {
    outputs: number;
    by_status: Record<"unreviewed" | "accepted" | "corrected" | "rejected", number>;
    waiting: number;
    rule_verified: number;
    reviewed: number;
    correction_rate: number | null;
    rejection_rate: number | null;
    confidence: { band: string; count: number }[];
    by_type: { type: string; label: string; count: number; waiting: number; reviewed: number }[];
    models: { model: string; count: number }[];
    corrections: number;
    filled_blank: number;
    evals: EvalRun[];
  };
  productivity: {
    stages: { stage: string; label: string; completed: number; active: number; blocked: number; waiting_items: number; median_hours: number | null; timed: number }[];
    rework: Record<"stages_reopened" | "claims_reopened" | "decisions_withdrawn" | "reviews_reset" | "documents_reprocessed", number>;
    people: { name: string; role: string | null; actions: number; claims: number; last: string | null; groups: { label: string; count: number }[] }[];
  };
  activity: { id: number; at: string; claim_id: string; action: string; entity: string | null; entity_id: string | null; actor: string | null; role: string | null; reason: string | null; insured_name: string | null }[];
  events: number;
  can_export: boolean;
}

/* ---------- FNOL detection (backend vision/fnol.py, rules/initial.fnol_candidate) ---------- */

/** The document whose pages read most like a first notice of loss, proposed when no document is typed FNOL or when the
 *  documents the model typed FNOL do not read like one. A rules result (no model): a person confirms it (stored as a
 *  type correction) or turns it down. */
export interface FnolCandidateT {
  document_id: string;
  filename: string;
  doc_type: string | null;
  /** First and last page of the notice in that document (real page numbers). */
  pages: [number, number];
  score: number;
  level: "strong" | "likely";
  title: string | null;
  fields: string[];
  reporting: number;
  reason: string;
  version: string;
  refs: Ref[];
  /** The documents the model typed FNOL whose pages do not read like one (empty when no document is typed FNOL). */
  instead_of?: { document_id: string; filename: string }[];
}

export interface InitialReviewT {
  fnol_candidate?: FnolCandidateT | null;
  /** Every finding of the stage (the page lists the ones no check carries, such as a coverage sub-limit). */
  findings?: FindingT[];
}

export interface ValidationT {
  candidate?: FnolCandidateT | null;
}

/** One grouped AI insight (services/insights.py): a stage and rule family, ranked; the badge counts these cards.
 * `amount` is the Decimal sum the server made; the browser only formats it. */
export interface InsightCardT {
  id: string;
  kind: "finding" | "photo";
  stage: string;
  code: string;
  severity: string;
  count: number;
  amount: string | null;
  amount_label: string | null;
  headline: string;
  evidence: string;
  next_step: string;
  page: string | null;
  refs: Ref[];
  finding_ids: string[];
  origin: string;
  note: string | null;
  top: boolean;
  /** disc-v1: the first of its findings that is a discrepancy, decided on Supporting (its card is #d-<id> there) */
  disc_id?: string | null;
  /** calm review: the lead item's status (open, or under_review while it waits for information); none on a photo card */
  status?: string | null;
}

/** The Bottom line over the insight cards (the fast local model's once checked; a template until then). */
export interface InsightSummaryT {
  bottom_line: {
    text: string;
    source: "ai" | "template";
    pending: boolean;
    /** The Bottom line job's state while the model's answer is on its way ("queued" behind the claim's other GPU work). */
    job?: "queued" | "running" | null;
    facts_hash: string;
    output_id?: string;
    model?: string | null;
    template?: string;
  };
  notes: string[];
  shown: number;
  total_groups: number;
  raw: number;
  version: string;
}

/** One of the claim Brief's four key figures (api/brief.py). `amount` is a Decimal string; `value` is a count. */
export interface BriefFigureT {
  key: "reported" | "exposure" | "settlement" | "open";
  label: string;
  amount: string | null;
  value: number | null;
  refs: Ref[];
  note: string;
  calculation_id?: string;
  /** The open-exceptions figure only. Invoice leakage and estimate variance are kept apart (never added up), and
   * neither is a saving until a reviewer confirms it. */
  blocking?: number;
  leakage_under_review?: string;
  leakage_confirmed?: string;
  variance_under_review?: string;
  variance_confirmed?: string;
}

/** GET /api/claims/{id}/brief: what the claim page opens on, and the counts its folded section shows. */
export interface BriefT {
  claim_id: string;
  as_of: string;
  figures: BriefFigureT[];
  findings: { open: number; blocking: number; closed: number; open_by_stage: Record<string, number> };
  ai: { waiting: number; reviewed: number };
  documents: { total: number; photos: number; by_type: { type: string; label: string; count: number }[] };
}

/* ---------- photo evidence (photo-v4) and damage descriptions across documents (desc-v1) ---------- */

/** photo-v4's four verdicts, plus claims-v2's (28 Nov 2026): "Nothing seen" for an absence statement that fits,
 * "Not in this photo" when the part is out of frame, "Not checkable" for a statement no photo can show. */
export type PhotoVerdict =
  | "supported"
  | "partly_supported"
  | "not_supported"
  | "cannot_tell"
  | "consistent"
  | "not_in_photo"
  | "not_checked";

/** One answer a claims-v2 verdict rests on, in plain words: asked without the file's words. */
export interface ProofLineT {
  q: string;
  a: string;
  p: number | null;
}

/** A statement about several photos together ("Photos 21-23 show ..."): its verdict once each photo has one. */
export interface PhotoSetT {
  set_key: string;
  quote: string | null;
  says: string | null;
  scope: string | null;
  assertion: string | null;
  source: TextSourceT | null;
  photos: string[];
  members: string[];
  missing: string[];
  pending: string[];
  per_photo: Record<string, string>;
  verdict: "set_supported" | "set_not_supported" | "set_cannot_tell" | "set_pending" | "not_checked";
  label: string;
  outputs: string[];
  refs: Ref[];
}

/** Where a text that describes a photo was read: its document, page and lines. */
export interface TextSourceT {
  kind?: string;
  document_id?: string;
  document_name?: string | null;
  page?: number;
  lines?: string[];
  bbox?: number[];
  output_id?: string;
  label?: string;
  text?: string;
}

/** One thing a text says about a photo, and what the photo shows (described blind, then asked neutral questions). */
export interface PhotoClaimT {
  output_id: string;
  attribute: string | null;
  asserted: string | number | null;
  asserted_text: string;
  component: string | null;
  component_label: string | null;
  quote: string | null;
  source: TextSourceT;
  verdict: PhotoVerdict | null;
  observed: string | null;
  why: string | null;
  /** Normalized [x0, y0, x1, y1] on the photo, when the answer gave one. */
  box: number[] | null;
  needs_review: boolean;
  review_status: string;
  refs: Ref[];
  /* claims-v2 only (mode "v5") */
  version?: string;
  says?: string | null;
  assertion?: string | null;
  subject?: string | null;
  scope?: string | null;
  unit_kind?: string | null;
  checkable?: boolean;
  why_not?: string | null;
  label?: string | null;
  proof?: ProofLineT[];
  set_key?: string | null;
  set_photos?: string[];
  flag?: boolean;
}

/** Where a photo printed in a file sits: the file, page and box. */
export interface PhotoPlaceT {
  document_id: string | null;
  filename: string | null;
  page: number | null;
  bbox: number[] | null;
  k: number | null;
  caption: string;
}

export interface PhotoEvidenceT {
  document_id: string;
  filename: string;
  numbers: string[];
  where: PhotoPlaceT | null;
  copies: { document_id: string; filename: string; how: "same" | "crop"; where: PhotoPlaceT | null }[];
  /** full: described and every claim checked; tag: a quick tag until opened; v3: an older caption check; waiting
   * (claims-v2): its texts are not checked yet. */
  check: "full" | "tag" | "v3" | "waiting" | null;
  subject: string | null;
  summary: string | null;
  texts: TextSourceT[];
  claims: PhotoClaimT[];
  counts: Record<PhotoVerdict, number>;
  /** The texts changed since the full check. */
  stale: boolean;
  job?: "queued" | "running" | null;
}

export interface PhotoEvidenceViewT {
  /** Which photo check this server runs: "v5" (claims-v2) checks each statement of a photo's texts on its own
   * after the photo's reading; "v4" checks each claim when asked; "v3" only its caption. */
  mode: "v3" | "v4" | "v5";
  photos: PhotoEvidenceT[];
  /** Photos whose photo reading failed: no text is checked against them until they are re-processed (`reason`). */
  failed?: { document_id: string; filename: string; reason: string }[];
  totals: { photos: number; distinct: number; checked: number; tagged: number; not_checked: number; claims: number; not_checkable?: number } & Partial<
    Record<PhotoVerdict, number>
  >;
  refs: { unlinked: number; ambiguous: number };
  texts: number;
  version: string;
  /** claims-v2: statements about several photos together. */
  sets?: PhotoSetT[];
}

/* photo-context-v1 (6 Dec 2026): GET /api/claims/{id}/photo-context. The story the documents tell, then per photo what
 * the AI sees beside what the documents say, word for word with the page. {enabled: false} while PHOTO_CONTEXT is off. */

/** A statement of a claim document as printed: a report sentence, an estimate line, an inventory row or a caption. */
export interface CtxQuoteT {
  key: string;
  kind: "report" | "estimate_line" | "inventory" | "caption";
  text: string;
  document_id: string;
  document: string | null;
  doc_type: string | null;
  doc_type_label: string | null;
  page: number | null;
  place: string | null;
  label: string | null;
  refs: Ref[];
  /** How it was matched: "words" (this damage of this part, in a specific word), "work" (the repair that answers it,
   * same room only), "meaning" (bge-m3, same room only). */
  how?: string;
  score?: number;
  /** Where the text sits: it names this photo ("cited"), the photo's room ("same room"), the room the words fit best
   * ("best fit") or nowhere given ("claim"). Only "cited" and "same room" give a verdict. */
  tier?: "cited" | "same room" | "photo room" | "best fit" | "claim";
}

/** matches / fits_unconfirmed: a document ties the text to the photo or its room. maybe: a sentence from elsewhere in
 * the claim, shown for the reviewer to weigh, no verdict. photo_only: no text says it. */
export type CtxLabel = "matches" | "fits_unconfirmed" | "maybe" | "light" | "photo_only";

export interface CtxSpotT {
  observations: number[];
  panel: number | null;
  letter: string | null;
  component: string;
  damage: string;
  part_label: string;
  damage_label: string;
  severity: string | null;
  check: "kept" | "unsure" | null;
  words: string;
  confirmed: boolean;
}

export interface CtxRowT {
  spot: CtxSpotT;
  label: CtxLabel;
  label_text: string;
  quotes: CtxQuoteT[];
}

export interface CtxFactT {
  value: string;
  refs: Ref[];
  document_id?: string | null;
  document: string | null;
  doc_type_label?: string | null;
  page: number | null;
}

export interface PhotoCtxT {
  output_id: string;
  place: { label: string | null; how: "cited" | "same room" | "best fit" | "seen" | string | null; p?: number | null };
  panels: { k: number; letter: string; name: string | null; group: string | null }[];
  status: "match" | "decide" | "none";
  rows: CtxRowT[];
  /** Texts that name this photo (its caption, a photo-log line), captions first. */
  named: CtxQuoteT[];
  cited: number;
}

export interface PhotoContextViewT {
  enabled: boolean;
  /** "story" (PHOTO_CONTEXT=story, 7 Dec 2026): the story card only, nothing per photo; "on": the story and each photo. */
  mode?: "story" | "on";
  version?: string;
  story?: { what: CtxFactT | null; when: CtxFactT | null; where: CtxFactT | null; cause: CtxFactT | null; quotes: CtxQuoteT[] };
  counts?: { match: number; decide: number; unphotographed: number };
  unphotographed?: (CtxQuoteT & { part: string; part_label: string })[];
  photos?: Record<string, PhotoCtxT>;
  meaning?: { threshold: number; mode: string; with_vector?: number; texts?: number };
  /** The job that stores the result in ai_outputs (and computes missing meaning vectors): "queued" | "running" | null. */
  job?: string | null;
  output_id?: string | null;
}

export interface DescStatementT {
  document_id: string | null;
  document: string | null;
  doc_type: string | null;
  doc_type_label: string | null;
  kind: string;
  says: string;
  label: string | null;
  present: boolean | null;
  damage: string[];
  extent: string | null;
  severity: string | null;
  quantity: string | null;
  action: string | null;
  photos: string[];
  photo_results: {
    photo: string;
    output_id: string;
    attribute: string | null;
    says: string;
    verdict: PhotoVerdict | null;
    observed: string | null;
    /** Shown as a difference on the card: a flag no reviewer marked "Not an issue" (claims-v2), or a photo-v4 doubt. */
    doubtful: boolean;
    /** claims-v2 only (null under photo-v4): the verdict is a "Photo differs" flag. */
    flag?: boolean | null;
    /** claims-v2 only: the photo is one of a set its text cites together, so the set has the verdict. */
    in_set?: boolean | null;
    review_status?: string | null;
  }[];
  refs: Ref[];
  where_area: string | null;
  where_component: string | null;
  where_side: string | null;
}

export interface DescDifferenceT {
  kind: "extent" | "severity" | "quantity" | "presence" | "damage" | "action" | "photo";
  /** Indexes into the card's statements (not for a photo row). */
  a?: number;
  b?: number;
  a_says: string;
  b_says: string;
  steps?: number;
  gap_pct?: number;
  photo?: string;
  output_id?: string;
  verdict?: PhotoVerdict | null;
}

export interface DescCardT {
  key: string;
  title: string;
  area: string | null;
  component: string | null;
  side: string | null;
  photo: string | null;
  documents: number;
  statements: DescStatementT[];
  differences: DescDifferenceT[];
  result: "differs" | "consistent";
}

export interface DescriptionsT {
  version: string;
  cards: DescCardT[];
  stats: { mentions: number; mentions_by_kind: Record<string, number>; cards: number; differing: number; differences: Record<string, number>; no_area: number; photos: number; seconds: number };
}
