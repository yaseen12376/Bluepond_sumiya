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

// Names follow the client's "Claim Audit System" prototype (7 Dec 2026): Initial Claim Review, Adjuster Report,
// Estimate Report, Invoices, Settlement.
export const STAGES: readonly StageDef[] = [
  { key: "intake", label: "Claim Intake", short: "Intake", route: "documents", perm: "intake.review" },
  { key: "initial_review", label: "Initial Claim Review", short: "Initial Claim Review", route: "initial-review", perm: "icr.review" },
  { key: "adjuster", label: "Adjuster Report", short: "Adjuster Report", route: "adjuster", perm: "adjuster.review" },
  { key: "estimate", label: "Estimate Report", short: "Estimate Report", route: "estimate", perm: "estimate.review" },
  { key: "supporting", label: "Invoices", short: "Invoices", route: "supporting", perm: "financial.review" },
  { key: "sol", label: "Statement of Loss", short: "Statement of Loss", route: "sol", perm: "sol.review" },
  { key: "settlement", label: "Settlement & Closure", short: "Settlement", route: "settlement", perm: "settlement.recommend" },
];

/** A step of the claim's stage bar. */
export interface StepDef {
  key: StageKey;
  label: string;
  /** The stages it shows, in order; each keeps its own items and sign-off. */
  stages: readonly StageKey[];
}

/** The five steps the stage bar shows (7 Dec 2026, the client's prototype): intake is the claim's Documents tab and
 *  Upload Documents, and the Statement of Loss is part of Settlement. The seven stages and their sign-offs are
 *  unchanged underneath. */
export const STEPS: readonly StepDef[] = [
  { key: "initial_review", label: "Initial Claim Review", stages: ["initial_review"] },
  { key: "adjuster", label: "Adjuster Report", stages: ["adjuster"] },
  { key: "estimate", label: "Estimate Report", stages: ["estimate"] },
  { key: "supporting", label: "Invoices", stages: ["supporting"] },
  { key: "settlement", label: "Settlement", stages: ["sol", "settlement"] },
];

/** The step a stage shows under (intake: none). */
export const stepOf = (key: string | null | undefined): StepDef | undefined => {
  const k = normStage(key);
  return STEPS.find((s) => (s.stages as readonly string[]).includes(k));
};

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
