/* frontend/src/components/reviewlist/model.ts. Framework-free apart from the type-only RenderNode below. */
import type { TemplateRef, Type } from "@angular/core";
import { titleCase } from "../../lib/format";
import type { FindingT, StageT } from "../../lib/types";
import { isOpenFinding, settlesFromEstimate } from "../review";

/** What React took as a ReactNode (or a render function returning one). A page gives text, a template, or a component:
 *  - `"text"`
 *  - `tpl` : a `TemplateRef` from an `<ng-template #tpl>` in the page (no context)
 *  - `{ template: tpl, context: item }` : the same, with the item as `let-x` (`$implicit`)
 *  - `{ component: FindingProof, inputs: { f } }` : a component, its inputs set by name
 *  ReviewList draws one with `<ui-node [node]="…" />`. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type RenderNode = string | TemplateRef<any> | { template: TemplateRef<any>; context?: unknown } | { component: Type<unknown>; inputs?: Record<string, unknown> };

/* Calm review (1 Dec 2026): every stage's review list is one column of one-line rows. A page builds these view models
 * from its own data (an adapter); ReviewList draws them. A row says what it is, why it is here and what is at stake in
 * one line; its proof, the labelled decisions and "How this was found" open under it, one row at a time. */

/** The dot's colour: blocker and high in red, medium in amber, a reading to check in blue, the rest grey. */
export type RowTone = "danger" | "warn" | "accent" | "muted";
export const toneOf = (severity?: string | null): RowTone =>
  severity === "blocker" || severity === "high" ? "danger" : severity === "medium" ? "warn" : "muted";

/** What a finding's decision needs (the fields DispositionDialog reads). */
export interface RowFinding {
  id: string;
  title: string;
  status: string;
  amount?: string | null;
  category?: string | null;
  code?: string | null;
}

/** How a decided row was decided, in one line under its name. */
export interface RowDecision {
  label: string;
  by?: string | null;
  at?: string | null;
  reason?: string | null;
  /** the amount deducted, when it was accepted as a settlement adjustment */
  amount?: string | null;
}

export interface ReviewRowVM {
  /** unique in the list; the ?item= deep link uses it */
  key: string;
  /** the element id a link elsewhere already points to (flagId, flagKey, d-<finding id>) */
  anchor?: string;
  tone: RowTone;
  /** short: what it is (the line, the charge, the check) */
  name: RenderNode;
  /** the full text when `name` is shortened: the tooltip, and what a screen reader hears */
  full?: string;
  /** muted, one line: why it is here */
  reason?: RenderNode;
  /** a server amount (a Decimal string), never one added up in the browser */
  amount?: string | null;
  /** still waiting on a person */
  open: boolean;
  /** decided through the finding endpoints (one click to accept, a reason for everything else) */
  finding?: RowFinding;
  /** "Accept and deduct" is offered: the accepted amount becomes a settlement adjustment */
  deduct?: boolean;
  /** decisions from "More" shown as their own buttons under the proof (a missing document: Waive) */
  promote?: ("waived" | "unable_to_verify" | "not_applicable")[];
  /** A row decided some other way (an inventory item, a payment to verify). `accept` returns the save's promise when it
   *  decides at once (the row then folds, as a finding's does, under `acceptedLabel`), or nothing when it only opens the
   *  page's own dialog (the row then stays put). `reopen` puts a decided row back (Reopen, key U). */
  own?: {
    accept?: () => void | Promise<unknown>;
    reject?: () => void;
    reopen?: () => void;
    acceptLabel?: string;
    rejectLabel?: string;
    acceptedLabel?: string;
    /** further decisions (an inventory item's "Needs evidence…"): in the ⋯ menu and under the proof */
    more?: { id: string; label: string; onSelect: () => void }[];
    busy?: boolean;
  };
  decision?: RowDecision;
  /** the proof, drawn when the row first opens */
  panel?: RenderNode;
  /** rule ids, versions, origin, citations, model names: folded under the proof */
  how?: RenderNode;
  /** checked on another page (a document's readings): the row is a link there, with no decisions of its own */
  go?: { to: string; label: string };
  /** set by the list, never by a page: the decision is saved and the row waits for the page's data to say so */
  saving?: boolean;
}

export interface ReviewGroupVM {
  key: string;
  /** plain words: the group decisions quote it */
  label: string;
  /** facts every row in the group shares, said once (the rule, the comparison source, the reference) */
  shared?: RenderNode;
  /** the group's amount from the server, and what it is ("potential") */
  total?: string | null;
  totalNote?: string;
  rows: ReviewRowVM[];
  /** "Accept all" and "Reject all": only when every row is the same kind of finding */
  bulk?: boolean;
  /** what the header says instead of "n open" when a row holds several items ("179 to check") */
  openLabel?: string;
}

/** A notice that is not a decision (a report not filed yet, an invoice waiting for an estimate): no buttons, no count. */
export interface WaitingVM {
  key: string;
  text: RenderNode;
  link?: RenderNode;
}

/** The server takes an accept with no reason and group decisions when its stage rows carry total_items (calm review
 *  backend, 1 Dec 2026). Against an older server, ✓ opens the reason box as before and the group buttons stay hidden. */
export const quickOn = (stages: Pick<StageT, "total_items">[]) => stages.some((s) => s.total_items !== undefined);

export type Progress = { open: number; decided: number; total: number };
/** One stage's count from the server: what the tracker, the page's heading and the sign-off bar all read. Null against
 *  a server older than the calm review (no total_items). */
export function stageProgress(stages: StageT[], key: string): Progress | null {
  const st = stages.find((x) => x.key === key);
  return st && st.total_items !== undefined ? { open: st.open_items, decided: st.decided_items ?? 0, total: st.total_items } : null;
}

const KIND: Record<string, [string, string]> = {
  line_item: ["line", "lines"],
  extraction: ["field", "fields"],
  classification: ["document type", "document types"],
  segmentation: ["split", "splits"],
  image_observation: ["photo reading", "photo readings"],
};
/** "14 lines and 2 fields" */
export function readingWhat(kinds: Record<string, number>): string {
  const parts = Object.entries(kinds)
    .sort((a, b) => b[1] - a[1])
    .map(([k, n]) => {
      const [one, many] = KIND[k] ?? ["reading", "readings"];
      return `${n} ${n === 1 ? one : many}`;
    });
  return parts.length > 1 ? `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}` : (parts[0] ?? "");
}

/** The stage's AI readings that wait for a person, one row per document (the server's list, so the rows add up to the
 *  stage's open readings). Each is checked in its document: the row is a link there, unless the page can show them in
 *  place (`panelFor` gives that document's panel, which links to the document itself). Null when there are none. */
export function readingsGroup(
  claimId: string,
  st: StageT | undefined,
  panelFor?: (documentId: string) => RenderNode | undefined,
): ReviewGroupVM | null {
  const docs = st?.readings ?? [];
  if (!docs.length) return null;
  const n = docs.reduce((s, d) => s + d.n, 0);
  return {
    key: "readings",
    label: "Readings to check",
    openLabel: `${n} to check`,
    shared: "Read by the local model and not sure enough to use as they are. Confirm or correct each one in its document.",
    rows: docs.map((d): ReviewRowVM => {
      const panel = d.document_id ? panelFor?.(d.document_id) : undefined;
      return {
        key: `read-${d.document_id ?? "claim"}`,
        tone: "accent",
        name: d.filename ?? "Readings of the whole claim",
        full: d.filename ?? undefined,
        reason: `${readingWhat(d.kinds)} to check`,
        open: true,
        panel,
        go: d.document_id && !panel ? { to: `/claims/${claimId}/documents/${d.document_id}`, label: "Check" } : undefined,
      };
    }),
  };
}

const FILEISH = /\.(jpe?g|png|gif|heic|webp|tiff?|pdf|docx?|xlsx?|csv|eml|msg)$/i;
const IDISH = /^[A-Z]{2,6}-[A-Z0-9][A-Z0-9-]*$/;

/** The text up to its first full stop outside brackets: "Line 92 (Plastic … 25% of the hallway. …): …" is one sentence. */
export function firstSentence(s?: string | null): string | undefined {
  const t = s?.trim();
  if (!t) return undefined;
  let depth = 0;
  for (let i = 0; i < t.length; i++) {
    const c = t[i];
    if (c === "(" || c === "[") depth++;
    else if ((c === ")" || c === "]") && depth > 0) depth--;
    else if (depth === 0 && (c === "." || c === "!" || c === "?") && (i + 1 === t.length || /\s/.test(t[i + 1]))) return t.slice(0, i + 1);
  }
  return t;
}

/** A short name and a one-line reason from a finding's title and detail. "Photo dated before the loss: IMG_1.jpg" names
 *  the check and moves the file name to the reason; otherwise the title is the name and the detail's first sentence the
 *  reason, unless it only repeats the title. Server text is never changed: the full title stays in `full`. */
export function nameOf(title: string, detail?: string | null): { name: string; reason?: string } {
  const i = title.indexOf(": ");
  if (i > 0) {
    const tail = title.slice(i + 2).trim();
    if (FILEISH.test(tail) || IDISH.test(tail)) return { name: title.slice(0, i), reason: tail };
  }
  const r = firstSentence(detail);
  const a = title.toLowerCase();
  const b = r?.toLowerCase().replace(/[.!?]$/, "");
  return { name: title, reason: b && (b.startsWith(a) || a.startsWith(b)) ? undefined : r };
}

const DECIDED: Record<string, string> = {
  accepted: "Accepted",
  confirmed: "Accepted",
  rejected: "Rejected",
  dismissed: "Rejected",
  resolved: "Resolved",
  waived: "Waived",
  unable_to_verify: "Unable to verify",
  not_applicable: "Not applicable",
};

export function decisionOf(f: Pick<FindingT, "status" | "disposition"> & { code?: string | null }): RowDecision | undefined {
  const d = f.disposition;
  if (!d || isOpenFinding(f.status)) return undefined;
  // "deducted" only where the settlement deducts it (an estimate finding); an older "adjust" on an invoice finding is
  // a plain accept. Without a code (a decision just made here) the treatment is taken as it is
  const deducted = f.status === "accepted" && d.treatment === "adjust" && (f.code === undefined || settlesFromEstimate(f.code));
  return {
    label: deducted ? "Accepted and deducted" : (DECIDED[f.status] ?? titleCase(f.status)),
    by: d.by,
    at: d.at,
    reason: d.reason,
    amount: deducted ? (d.amount ?? null) : null,
  };
}

/** The categories whose accept may become a settlement adjustment (as DispositionDialog offers it), on an estimate
 *  finding (settlesFromEstimate): the settlement deducts nothing else. */
export const LEAKAGE = new Set(["quantity", "price", "duplicate", "scope", "out_of_scope", "leakage"]);

/** A row for any finding: name and reason from its title and detail, its amount, its decision. Pages pass their own
 *  name, reason, panel and how where they know better (the line, the charge, the two sources). */
export function findingRow(f: FindingT, o: Partial<ReviewRowVM> = {}): ReviewRowVM {
  const { name, reason } = nameOf(f.title, f.detail);
  const open = isOpenFinding(f.status);
  const waiting = f.status === "under_review" || f.status === "evidence_requested";
  const row: ReviewRowVM = {
    key: f.id,
    tone: toneOf(f.severity),
    name,
    full: f.title,
    reason,
    amount: f.amount,
    open,
    finding: { id: f.id, title: f.title, status: f.status, amount: f.amount, category: f.category, code: f.code },
    deduct: LEAKAGE.has(f.category ?? "") && !!f.amount && settlesFromEstimate(f.code),
    decision: decisionOf(f),
    ...o,
  };
  // what the item waits for wins over the page's own reason line: it is why nobody can decide it yet
  return waiting ? { ...row, reason: `Waiting for information${f.disposition?.reason ? `: ${f.disposition.reason}` : ""}` } : row;
}
