import { computed, signal } from "@angular/core";
import type { EstDraft, EstLineT } from "../../lib/types/estimate";

/* frontend/src/components/estimate/draft.ts.
 *
 * The staged edits of the action panel (PRD v2.1 §11.9): nothing reaches the server until Save Changes is confirmed.
 * React's `useEstDraft(lines)` hook is the class `EstDraftApi`, made in a page's field initializer with
 * `injectEstDraft(() => lines)`. React's `draft.draft` (the staged value) is the signal `draft.draft()`; `count` and
 * `byId` are signals too. The reducers are plain functions so they can be tested without a DOM. */

export const EMPTY: EstDraft = { edits: {}, excluded: {}, findings: [] };

/** A line as the reviewer currently sees it: the server's, with the staged edits and set-aside on top. */
export type EstLineView = EstLineT & { staged: string[]; stagedExcluded: boolean };

const cell = (line: EstLineT, k: string) => (line as unknown as Record<string, string | null>)[k] ?? "";

/** Stage (or unstage, when it equals the extracted value) the cells in `patch` of one line. */
export function applyEdit(d: EstDraft, line: EstLineT, patch: Record<string, string>): EstDraft {
  const cur = { ...(d.edits[line.output_id] ?? {}) };
  for (const [k, v] of Object.entries(patch)) {
    const base = cell(line, k);
    if (v.trim() === String(base).trim()) delete cur[k];
    else cur[k] = v.trim();
  }
  const edits = { ...d.edits };
  if (Object.keys(cur).length) edits[line.output_id] = cur;
  else delete edits[line.output_id];
  return { ...d, edits };
}

/** Set a line aside, or put it back; back to the server's state means nothing is staged. */
export function applyToggle(d: EstDraft, line: EstLineT): EstDraft {
  const now = d.excluded[line.output_id] ?? line.excluded;
  const excluded = { ...d.excluded };
  if (!now === line.excluded) delete excluded[line.output_id];
  else excluded[line.output_id] = !now;
  return { ...d, excluded };
}

/** Corrections staged, as the number of cells. */
export const editCount = (d: EstDraft) => Object.values(d.edits).reduce((n, f) => n + Object.keys(f).length, 0);

export const draftCount = (d: EstDraft) => editCount(d) + Object.keys(d.excluded).length + d.findings.length;

export function viewOf(d: EstDraft, l: EstLineT): EstLineView {
  const e = d.edits[l.output_id] ?? {};
  return { ...l, ...e, excluded: d.excluded[l.output_id] ?? l.excluded, staged: Object.keys(e), stagedExcluded: l.output_id in d.excluded };
}

export class EstDraftApi {
  readonly draft = signal<EstDraft>(EMPTY);
  readonly byId = computed(() => new Map(this.lines().map((l) => [l.output_id, l])));
  readonly count = computed(() => draftCount(this.draft()));

  constructor(private readonly lines: () => EstLineT[]) {}

  readonly setEdit = (line: EstLineT, patch: Record<string, string>): void => this.draft.update((d) => applyEdit(d, line, patch));
  readonly toggleExclude = (line: EstLineT): void => this.draft.update((d) => applyToggle(d, line));
  readonly addFinding = (f: EstDraft["findings"][number]): void => this.draft.update((d) => ({ ...d, findings: [...d.findings, f] }));
  readonly dropFinding = (i: number): void => this.draft.update((d) => ({ ...d, findings: d.findings.filter((_, j) => j !== i) }));
  readonly clear = (): void => this.draft.set(EMPTY);
  /** reads the staged draft: call it in a template or a computed and it follows the edits */
  readonly view = (l: EstLineT): EstLineView => viewOf(this.draft(), l);
}

/** React `useEstDraft(lines)`: `protected readonly draft = injectEstDraft(() => this.rv()?.lines ?? []);` */
export function injectEstDraft(lines: () => EstLineT[]): EstDraftApi {
  return new EstDraftApi(lines);
}
