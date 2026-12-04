/** Single source of truth for the claim stages (PRD v2.1: seven stages). Never hard-code stage keys, labels, routes or perms elsewhere. */
import type { StageKey } from "./types/v21";

export interface StageDef {
  key: StageKey;
  label: string;
  short: string;
  /** Route segment under /claims/:id/ */
  route: string;
  /** Permission needed to sign off / review AI items in the stage. */
  perm: string;
}

export const STAGES: readonly StageDef[] = [
  { key: "intake", label: "Claim Intake", short: "Intake", route: "documents", perm: "intake.review" },
  { key: "initial_review", label: "Initial Claim Review", short: "Initial review", route: "initial-review", perm: "icr.review" },
  { key: "adjuster", label: "Adjuster Findings", short: "Adjuster", route: "adjuster", perm: "adjuster.review" },
  { key: "estimate", label: "Estimate Review & Reconciliation", short: "Estimate", route: "estimate", perm: "estimate.review" },
  { key: "supporting", label: "Supporting Reports & Invoices", short: "Supporting", route: "supporting", perm: "financial.review" },
  { key: "sol", label: "Statement of Loss", short: "SOL", route: "sol", perm: "sol.review" },
  { key: "settlement", label: "Settlement & Closure", short: "Settlement", route: "settlement", perm: "settlement.recommend" },
];

/** Keys that old data (audit rows, stored jobs) may still carry. */
export const LEGACY_STAGE: Record<string, StageKey> = {
  coverage: "initial_review",
  financials: "supporting",
  closure: "settlement",
};

const BY_KEY = new Map<string, StageDef>(STAGES.map((s) => [s.key, s]));

/** Map any stage key (current or legacy) to a current key; unknown keys come back unchanged. */
export const normStage = (key: string | null | undefined): string => (key ? (LEGACY_STAGE[key] ?? key) : "");

/** The stage definition for a key (legacy keys mapped); undefined when unknown. */
export const stageDef = (key: string | null | undefined): StageDef | undefined => BY_KEY.get(normStage(key));

export const STAGE_ORDER: string[] = STAGES.map((s) => s.key);

export const stageLabel = (key: string | null | undefined): string => stageDef(key)?.label ?? (key || "");
export const stageShort = (key: string | null | undefined): string => stageDef(key)?.short ?? (key || "");
/** Route segment under /claims/:id/ ("" for an unknown key: the claim brief). */
export const stageRoute = (key: string | null | undefined): string => stageDef(key)?.route ?? "";
/** Perm that signs off a stage; unknown stages fall back to admin.manage. */
export const stagePerm = (key: string | null | undefined): string => stageDef(key)?.perm ?? "admin.manage";

/** Which stage reviews each document type. */
export const DOC_STAGE: Record<string, StageKey> = {
  fnol: "initial_review",
  policy: "initial_review",
  sov: "initial_review",
  endorsement: "initial_review",
  adjuster_report: "adjuster",
  photo: "adjuster",
  estimate: "estimate",
  invoice: "supporting",
  supporting_report: "supporting",
  engineering_report: "supporting",
  correspondence: "supporting",
  statement_of_loss: "sol",
  settlement_letter: "settlement",
};
