import { useCallback, useMemo, useState } from "react";
import type { EstDraft, EstLineT } from "../../types/estimate";

const EMPTY: EstDraft = { edits: {}, excluded: {}, findings: [] };

/** The staged edits of the action panel (PRD v2.1 §11.9): nothing reaches the server until Save Changes is confirmed. */
export function useEstDraft(lines: EstLineT[]) {
  const [draft, setDraft] = useState<EstDraft>(EMPTY);
  const byId = useMemo(() => new Map(lines.map((l) => [l.output_id, l])), [lines]);

  const setEdit = useCallback(
    (line: EstLineT, patch: Record<string, string>) =>
      setDraft((d) => {
        const cur = { ...(d.edits[line.output_id] ?? {}) };
        for (const [k, v] of Object.entries(patch)) {
          const base = (line as unknown as Record<string, string | null>)[k] ?? "";
          if (v.trim() === String(base).trim()) delete cur[k];
          else cur[k] = v.trim();
        }
        const edits = { ...d.edits };
        if (Object.keys(cur).length) edits[line.output_id] = cur;
        else delete edits[line.output_id];
        return { ...d, edits };
      }),
    [],
  );

  const toggleExclude = useCallback(
    (line: EstLineT) =>
      setDraft((d) => {
        const now = d.excluded[line.output_id] ?? line.excluded;
        const excluded = { ...d.excluded };
        if (!now === line.excluded) delete excluded[line.output_id];
        else excluded[line.output_id] = !now;
        return { ...d, excluded };
      }),
    [],
  );

  const addFinding = useCallback((f: EstDraft["findings"][number]) => setDraft((d) => ({ ...d, findings: [...d.findings, f] })), []);
  const dropFinding = useCallback((i: number) => setDraft((d) => ({ ...d, findings: d.findings.filter((_, j) => j !== i) })), []);
  const clear = useCallback(() => setDraft(EMPTY), []);

  const count = Object.values(draft.edits).reduce((n, f) => n + Object.keys(f).length, 0) + Object.keys(draft.excluded).length + draft.findings.length;
  /** a line as the reviewer currently sees it: the server's, with the staged edits and set-aside on top */
  const view = useCallback(
    (l: EstLineT): EstLineT & { staged: string[]; stagedExcluded: boolean } => {
      const e = draft.edits[l.output_id] ?? {};
      return { ...l, ...e, excluded: draft.excluded[l.output_id] ?? l.excluded, staged: Object.keys(e), stagedExcluded: l.output_id in draft.excluded };
    },
    [draft],
  );
  return { draft, byId, setEdit, toggleExclude, addFinding, dropFinding, clear, count, view };
}

export type EstDraftApi = ReturnType<typeof useEstDraft>;
