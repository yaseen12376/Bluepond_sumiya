/** PRD v2.1 §7 Claim Intake: shapes returned by /api/intake. */

export type FileOutcome = "filed" | "duplicate" | "unreadable" | "conflict" | "failed";

export interface BulkFile {
  filename: string;
  size: number;
  outcome: FileOutcome;
  message: string;
  needs_action: boolean;
  document_id: string | null;
  detected: string[];
  item_id?: string;
}

export interface BulkResult {
  claim_id: string;
  claim_created: boolean;
  submitted: boolean;
  since: string;
  counts: Record<FileOutcome, number>;
  files: BulkFile[];
}

export interface NeedsAction {
  document_id: string;
  filename: string;
  kind: "failed" | "duplicate" | "unclassified" | "unreadable";
  message: string;
  doc_type_label: string;
}

export interface BatchProgress {
  claim_id: string;
  total: number;
  pending: number;
  done: number;
  needs_action: NeedsAction[];
}

export interface MailStatus {
  folder: string;
  folder_waiting: number;
  imap: { enabled: boolean; host: string | null; folder: string; auth: "oauth" | "password" | null };
  running: boolean;
  interval_seconds: number;
  last_run: string | null;
  last_result: Record<"attached" | "ambiguous" | "duplicate" | "failed", number> | null;
  last_error: string | null;
  totals: Record<string, number>;
  runs: number;
  items: Record<string, number>;
  ambiguous: number;
}

export interface Candidate {
  claim_id: string;
  where: "subject" | "filename" | "body" | "attachment";
  also: string[];
  known: boolean;
}

export interface IntakeItemT {
  id: string;
  channel: "folder" | "imap" | "upload";
  status: string;
  reason: string | null;
  sender: string | null;
  recipients: string | null;
  subject: string | null;
  received_at: string | null;
  message_id: string | null;
  body_excerpt: string | null;
  attachments: { filename: string; size: number; mime: string; sha256: string }[];
  candidates: Candidate[];
  claim_id: string | null;
  document_id: string | null;
  created_at: string | null;
}

export interface ScanResult {
  counts: Record<"attached" | "ambiguous" | "duplicate" | "failed", number>;
  results: { outcome: string; file: string; claim_id?: string; reason?: string }[];
  error: string | null;
}
