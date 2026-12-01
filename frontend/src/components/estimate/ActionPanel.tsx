import { useState } from "react";
import { Eye, Pencil, Plus, RotateCcw, Save, Trash2, Undo2 } from "lucide-react";
import { money } from "../../format";
import type { Ref } from "../../types";
import { EDITABLE_FIELDS, type EstDraft, type EstLineT } from "../../types/estimate";
import { useEvidence } from "../Evidence";
import { Button, Field, IconButton, Modal, ReasonModal, cx } from "../ui";
import type { EstDraftApi } from "./draft";
import { lineTitle } from "./names";

const LABEL: Record<string, string> = {
  description: "Description",
  qty: "Quantity",
  unit_price: "Unit price",
  total: "Line total (RCV)",
  dep_pct: "Depreciation %",
  depreciation: "Depreciation amount",
};

/** The Estimate Findings Lens and Action Panel (PRD v2.1 §11.9): the eye opens the source page with the row highlighted,
 * the pencil corrects a cell (the extracted value stays), the bin sets the line aside (nothing is deleted). */
export function LineActions({
  line,
  refs,
  canEdit,
  draft,
  onEdit,
}: {
  line: EstLineT & { stagedExcluded?: boolean };
  refs?: Ref[];
  canEdit: boolean;
  draft: EstDraftApi;
  onEdit: (l: EstLineT) => void;
}) {
  const show = useEvidence();
  const r = refs && refs.length ? refs : line.refs;
  return (
    <span className="inline-flex items-center gap-0.5">
      <IconButton
        title="Show the source page"
        onClick={() => show({ refs: r, documentId: line.document_id, title: lineTitle(line), value: money(line.total, true) })}
      >
        <Eye className="size-4" />
      </IconButton>
      {canEdit && (
        <>
          <IconButton title="Correct a value" onClick={() => onEdit(line)}>
            <Pencil className="size-4" />
          </IconButton>
          <IconButton
            title={line.excluded ? "Put this line back" : "Set this line aside (it is kept and can be restored)"}
            onClick={() => draft.toggleExclude(line)}
            className={cx(line.excluded && "text-warn")}
          >
            {line.excluded ? <Undo2 className="size-4" /> : <Trash2 className="size-4" />}
          </IconButton>
        </>
      )}
    </span>
  );
}

/** Correct one line's cells. The reviewer sees the extracted value beside each field; only changed fields are staged. */
export function EditLineModal({ line, onClose, draft }: { line: EstLineT | null; onClose: () => void; draft: EstDraftApi }) {
  const [vals, setVals] = useState<Record<string, string>>({});
  const [forId, setForId] = useState<string | null>(null);
  if (line && forId !== line.output_id) {
    setForId(line.output_id);
    setVals(Object.fromEntries(EDITABLE_FIELDS.map((f) => [f, (line as unknown as Record<string, string | null>)[f] ?? ""])));
  }
  const num = (f: string) => f !== "description";
  const bad = line ? EDITABLE_FIELDS.filter((f) => num(f) && vals[f] !== undefined && vals[f].trim() !== "" && !/^-?\d[\d,]*(\.\d+)?$/.test(vals[f].trim())) : [];
  return (
    <Modal
      open={!!line}
      onClose={onClose}
      title={line ? `Correct line ${line.code ?? line.row}` : "Correct line"}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={bad.length > 0}
            onClick={() => {
              if (line) draft.setEdit(line, vals);
              onClose();
            }}
          >
            Stage correction
          </Button>
        </>
      }
    >
      <p className="mb-3 text-[13px] text-fg-2">
        The extracted value is never overwritten: your correction is stored beside it with your name, and the rules then run on the corrected value. Nothing is saved until you press Save Changes.
      </p>
      <div className="space-y-3">
        {EDITABLE_FIELDS.map((f) => {
          const machine = line?.corrected.find((c) => c.field === f)?.machine ?? (line as unknown as Record<string, string | null> | null)?.[f] ?? "";
          return (
            <Field key={f} label={LABEL[f]} error={bad.includes(f) ? "Enter a number" : null} hint={vals[f] !== undefined && vals[f] !== String(machine) ? `Extracted: ${machine || "empty"}` : undefined}>
              <input className="input" value={vals[f] ?? ""} inputMode={num(f) ? "decimal" : undefined} onChange={(e) => setVals((v) => ({ ...v, [f]: e.target.value }))} />
            </Field>
          );
        })}
      </div>
    </Modal>
  );
}

/** Add Finding: a manual finding, tied to a line when one is chosen (its source refs come with it). */
export function AddFindingModal({
  open,
  onClose,
  lines,
  onAdd,
  initialLine,
}: {
  open: boolean;
  onClose: () => void;
  lines: EstLineT[];
  initialLine?: string | null;
  onAdd: (f: EstDraft["findings"][number]) => void;
}) {
  const [title, setTitle] = useState("");
  const [detail, setDetail] = useState("");
  const [sev, setSev] = useState("medium");
  const [line, setLine] = useState("");
  const [was, setWas] = useState(false);
  if (open !== was) {
    setWas(open);
    if (open) {
      setTitle("");
      setDetail("");
      setSev("medium");
      setLine(initialLine ?? "");
    }
  }
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Add a finding"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={title.trim().length < 3}
            onClick={() => {
              onAdd({ title: title.trim(), detail: detail.trim(), severity: sev, output_id: line || null });
              onClose();
            }}
          >
            <Plus className="size-4" /> Stage finding
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <Field label="Finding" required>
          <input className="input" value={title} placeholder="What needs a reviewer's attention?" onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field label="Details">
          <textarea className="input min-h-[84px]" value={detail} onChange={(e) => setDetail(e.target.value)} />
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Line" hint="Its source page travels with the finding.">
            <select className="input" value={line} onChange={(e) => setLine(e.target.value)}>
              <option value="">No specific line</option>
              {lines.map((l) => (
                <option key={l.output_id} value={l.output_id}>
                  {l.code ?? l.row}. {(l.description ?? "").slice(0, 48)}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Priority">
            <select className="input" value={sev} onChange={(e) => setSev(e.target.value)}>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
              <option value="info">Note</option>
            </select>
          </Field>
        </div>
      </div>
    </Modal>
  );
}

/** Save Changes: shown while edits are staged; the confirmation asks for the reason that goes to the audit trail. */
export function SaveBar({ draft, busy, error, onSave, lines }: { draft: EstDraftApi; busy: boolean; error?: unknown; onSave: (reason: string) => void; lines: EstLineT[] }) {
  const [ask, setAsk] = useState(false);
  if (draft.count === 0) return null;
  const e = Object.values(draft.draft.edits).reduce((n, f) => n + Object.keys(f).length, 0);
  const x = Object.keys(draft.draft.excluded).length;
  const nf = draft.draft.findings.length;
  const parts = [e && `${e} correction${e === 1 ? "" : "s"}`, x && `${x} line${x === 1 ? "" : "s"} set aside or restored`, nf && `${nf} new finding${nf === 1 ? "" : "s"}`].filter(Boolean);
  const name = (id: string) => lines.find((l) => l.output_id === id)?.code ?? id;
  return (
    <>
      <div className="sticky bottom-3 z-20 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl bg-surface px-4 py-3 shadow-[var(--shadow-pop)]">
        <span className="text-[13.5px] font-medium text-fg">Unsaved changes: {parts.join(", ")}</span>
        <span className="ml-auto flex gap-2">
          <Button variant="secondary" size="sm" onClick={draft.clear}>
            <RotateCcw className="size-3.5" /> Discard
          </Button>
          <Button size="sm" onClick={() => setAsk(true)}>
            <Save className="size-3.5" /> Save Changes
          </Button>
        </span>
      </div>
      <ReasonModal
        open={ask}
        title="Save these changes?"
        description={
          <ul className="list-disc space-y-1 pl-5">
            {Object.entries(draft.draft.edits).map(([id, f]) => (
              <li key={id}>
                Line {name(id)}: correct {Object.keys(f).map((k) => LABEL[k] ?? k).join(", ")}
              </li>
            ))}
            {Object.entries(draft.draft.excluded).map(([id, on]) => (
              <li key={id}>
                Line {name(id)}: {on ? "set aside (kept, out of the review)" : "put back"}
              </li>
            ))}
            {draft.draft.findings.map((f, i) => (
              <li key={i}>New finding: {f.title}</li>
            ))}
          </ul>
        }
        confirmLabel="Save changes"
        busy={busy}
        error={error}
        onClose={() => setAsk(false)}
        onSubmit={(reason) => {
          onSave(reason);
          setAsk(false);
        }}
      />
    </>
  );
}
