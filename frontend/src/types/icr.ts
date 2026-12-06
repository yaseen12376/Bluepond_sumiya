import type { FindingT, Ref } from "../types";

/** PRD v2.1 §8: the Initial Claim Review payload (GET /api/claims/:id/icr). Money and dates are printed strings. */
export type IcrDisposition =
  | "eligible"
  | "needs_review"
  | "ineligible_candidate"
  | "ineligible_confirmed"
  | "on_hold"
  | "processing_failed";

export interface IcrFact {
  label: string;
  value: string | null;
}

export interface IcrException {
  code: string;
  label: string;
  title: string;
  outcome: "flag" | "review";
  /** The ledger outcome behind it: flag, review, missing or unable. */
  state: string;
  reason: string | null;
  value: string | null;
  reference: string | null;
  refs: Ref[];
  facts?: IcrFact[] | null;
  /** Endorsement before / after, with the source clause. */
  before?: string | null;
  after?: string | null;
  clause?: string | { ref: string; title: string; text: string; kind: string } | null;
  ineligible_candidate: boolean;
  finding: FindingT | null;
  open: boolean;
}

export interface IcrCheck {
  code: string;
  label: string;
  outcome: "pass" | "flag" | "review" | "missing" | "unable" | "na";
  value: string | null;
  reference: string | null;
  reason: string | null;
}

export interface IcrHeader {
  claim_number: string;
  insured: string | null;
  cause: string | null;
  date_of_loss: string | null;
  loss_location: string | null;
  /** ICR-v2.2: where the loss location came from. "claim" = the FNOL gives none and the claim record's address is used;
   * "not_taken" = the claim record's address is the one the FNOL prints in another box, so none is used. */
  loss_location_from?: "fnol" | "claim" | "not_taken" | null;
  /** The plain-words line shown under the loss location when it is not the FNOL's. */
  loss_location_note?: string | null;
  policy_start: string | null;
  policy_end: string | null;
  deductible: { value: string; basis: string | null; refs: Ref[] } | null;
  /** Kept for the Adjuster comparison; `percent` is the number, `value` the text as printed. */
  participation: { value: string; percent: string | null; refs: Ref[] } | null;
  refs: Record<"insured" | "cause" | "date_of_loss" | "loss_location" | "policy_start" | "policy_end", Ref[]>;
}

export interface IcrFactRow {
  name: string;
  label: string;
  value: string | null;
  document_id: string | null;
  document_name: string | null;
  page: number | null;
  refs: Ref[];
}

export interface IcrEndorsement {
  document_id: string;
  filename: string;
  number: string | null;
  effective: string | null;
  effective_text: string | null;
  summary: string;
  address: string | null;
  kind: "add" | "delete" | "modify";
  effective_on_dol: boolean | null;
  refs: Ref[];
}

export interface IcrT {
  claim_id: string;
  stage: { status: string };
  can_disposition: boolean;
  result: {
    disposition: IcrDisposition;
    label: string;
    reason: string | null;
    set_by_person: boolean;
    by: string | null;
    at: string | null;
    hold_until: string | null;
    proposed: { disposition: IcrDisposition; label: string; reason: string };
    flags: number;
    reviews: number;
    total_flags: number;
    total_reviews: number;
    passed: number;
    checked: number;
  };
  header: IcrHeader;
  config: {
    config_version: string;
    rule_version: string;
    near_inception_days: number;
    near_expiry_days: number;
    term_start_inclusive: boolean;
    term_end_inclusive: boolean;
    timezone_assumption: string;
  };
  exceptions: IcrException[];
  pending: { code: string; label: string; reason: string | null }[];
  checks: IcrCheck[];
  details: {
    fnol: IcrFactRow[];
    policy: IcrFactRow[];
    sov_fields: IcrFactRow[];
    sov_locations: { location_no: string | null; building_no: string | null; address: string; refs: Ref[]; document_id: string | null }[];
    endorsements: IcrEndorsement[];
  };
}

export interface DispositionBody {
  disposition: "eligible" | "needs_review" | "ineligible_confirmed" | "on_hold" | "auto";
  reason: string;
  hold_until?: string | null;
}
