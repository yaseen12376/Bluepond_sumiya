/** Shared types for the PRD v2.1 model. */
export type Role = "leadership" | "adjuster" | "super_admin";

export type StageKey = "intake" | "initial_review" | "adjuster" | "estimate" | "supporting" | "sol" | "settlement";

/** "Open" (still needs a person) means open or under_review. */
export type FindingStatus =
  | "open"
  | "under_review"
  | "accepted"
  | "rejected"
  | "resolved"
  | "waived"
  | "unable_to_verify"
  | "not_applicable";

/** "adjust" marks an accepted leakage finding as a settlement adjustment. */
export type Treatment = "adjust";

export const ROLE_LABEL: Record<Role, string> = { leadership: "Leadership", adjuster: "Adjuster", super_admin: "Super admin" };
