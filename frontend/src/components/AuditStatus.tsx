/**
 * A claim's audit status in the words of the client's prototype (7 Dec 2026): Valid, Invalid, Failed or Processing.
 * - Processing: its documents are still being read;
 * - Failed: a file or a step could not be processed and needs a re-run;
 * - Invalid: at least one item (a flagged finding or an AI reading) is still open for a person to decide;
 * - Valid: nothing is open.
 * "Invalid" means "has open findings", never a judgement on the insured: the findings are prompts for review.
 * The server decides it (services/queues.audit_status), one rule for the Workbench and the claim page.
 */
import type { ClaimDetail } from "../types";
import type { AuditKey } from "../types/workbench";
import { Pill, type Tone } from "./ui";

export type AuditStatus = "Valid" | "Invalid" | "Failed" | "Processing";

export const AUDIT_WORD: Record<AuditKey, AuditStatus> = { valid: "Valid", invalid: "Invalid", failed: "Failed", processing: "Processing" };

type ClaimLike = Pick<ClaimDetail, "status" | "stages" | "audit_status">;

export function auditStatusOf(c: ClaimLike): AuditStatus {
  if (c.audit_status) return AUDIT_WORD[c.audit_status];
  // an older server without the field: the same rule from what the page has
  if (c.status === "intake_processing") return "Processing";
  if (c.stages.some((s) => s.status === "failed")) return "Failed";
  if (c.stages.some((s) => s.open_items > 0)) return "Invalid";
  return "Valid";
}

export const AUDIT_TONE: Record<AuditStatus, Tone> = { Valid: "green", Invalid: "red", Failed: "amber", Processing: "purple" };
const TITLE: Record<AuditStatus, string> = {
  Valid: "No flagged finding is open",
  Invalid: "Flagged findings are open for a decision",
  Failed: "A file or a step could not be processed: reprocess it",
  Processing: "Documents are being read",
};

export function AuditStatusChip({ status }: { status: AuditStatus }) {
  return (
    <span title={TITLE[status]}>
      <Pill tone={AUDIT_TONE[status]}>{status}</Pill>
    </span>
  );
}
