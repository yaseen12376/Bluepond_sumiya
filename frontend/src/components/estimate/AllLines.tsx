import type { ReactNode } from "react";
import { Eye, Plus, Ruler } from "lucide-react";
import { roomName } from "../../format";
import type { EstFlagT } from "../../types";
import type { EstLineT, SketchPagesT } from "../../types/estimate";
import { useEvidence } from "../Evidence";
import { Amt, FlagChip } from "../finance";
import { isOpenFinding } from "../review";
import { Button, Pill, cx } from "../ui";
import { LineActions } from "./ActionPanel";
import type { EstDraftApi } from "./draft";
import { itemName, lineNo } from "./names";

const qty = (v: string | null) => (v === null ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }));
const SEV: Record<string, string> = { high: "text-danger", medium: "text-warn", low: "text-fg-3", info: "text-fg-3" };

/** Every line of the selected version with the action panel (PRD v2.1 §11.9). A corrected cell shows the new value with the
 * extracted one underneath; a set-aside line stays listed, struck through, and can be put back. Nothing is deleted. */
export function AllLines({
  lines,
  canEdit,
  draft,
  onEdit,
  onAddFinding,
  context,
  flagsByLine,
  onShowFlag,
}: {
  lines: EstLineT[];
  canEdit: boolean;
  draft: EstDraftApi;
  onEdit: (l: EstLineT) => void;
  onAddFinding: () => void;
  /** the version's sketch pages (cite-v1): one quiet line says they are context, with a link to see them */
  context?: SketchPagesT | null;
  /** the estimate checks' flags (scope, price, quantity, duplicate) by line output id, as "Needs you" lists them: a
   * scope flag is on its item's every line, a duplicate on both lines of its pair. The line's own `flags` are the ten
   * legacy rules, the R&R/D&R pairs and the manual findings. */
  flagsByLine?: Map<string, EstFlagT[]>;
  /** opens the flag's card (Discrepancies or Duplicates) */
  onShowFlag?: (f: EstFlagT) => void;
}) {
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-3 sm:px-6">
        <span className="text-[13px] text-fg-2">{lines.length} line items. Flagged lines are marked; the eye opens the source page.</span>
        {canEdit && (
          <Button variant="secondary" size="sm" onClick={onAddFinding}>
            <Plus className="size-3.5" /> Add Finding
          </Button>
        )}
      </div>
      {context && context.pages.length > 0 && <SketchNote context={context} />}
      <div className="overflow-x-auto">
        <table className="tbl tbl-hover w-full">
          <thead>
            <tr>
              <th className="w-12">Line</th>
              <th>Description</th>
              <th className="text-right">Qty</th>
              <th className="text-right">Unit price</th>
              <th className="text-right">Total</th>
              <th className="text-right">Depreciation</th>
              <th className="text-right">ACV</th>
              <th>Flags</th>
              <th className="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {lines.map((raw) => {
              const l = draft.view(raw);
              const checks = flagsByLine?.get(l.output_id) ?? [];
              const open =
                !l.excluded && (l.flags.some((f) => !f.status || isOpenFinding(f.status)) || checks.some((f) => isOpenFinding(f.finding?.status ?? "open")));
              const cell = (f: string, text: ReactNode) => {
                const saved = raw.corrected.find((c) => c.field === f);
                const staged = l.staged.includes(f);
                return (
                  <span title={saved ? `Extracted value: ${saved.machine ?? "empty"}` : undefined} className={cx((saved || staged) && "rounded bg-accent-soft px-1")}>
                    {text}
                    {(saved || staged) && <span className="ml-1 text-[10.5px] font-medium text-accent">{staged ? "unsaved" : "corrected"}</span>}
                  </span>
                );
              };
              return (
                <tr key={l.output_id} className={cx(l.excluded && "text-fg-3", open && "bg-warn-soft/40")}>
                  <td>
                    <span className="mono-id rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">{lineNo(l)}</span>
                  </td>
                  <td className="min-w-[240px]">
                    <span className={cx(l.excluded && "line-through")}>{cell("description", l.description ? itemName(l) : "—")}</span>
                    {(l.what || roomName(l.room)) && <span className="block text-[11.5px] text-fg-3">{[l.what, roomName(l.room)].filter(Boolean).join(" · ")}</span>}
                    {l.excluded && <Pill tone="slate">{l.stagedExcluded ? "Set aside (unsaved)" : "Set aside"}</Pill>}
                  </td>
                  <td className="num text-right">{cell("qty", `${qty(l.qty)} ${l.unit ?? ""}`)}</td>
                  <td className="text-right">{cell("unit_price", <Amt v={l.unit_price} />)}</td>
                  <td className="text-right">{cell("total", <Amt v={l.total} strong />)}</td>
                  <td className="text-right">
                    {l.depreciation && Number(l.depreciation) !== 0 ? (
                      <>
                        {cell("depreciation", <Amt v={l.depreciation} />)}
                        <span className="block text-[11px] text-fg-3">
                          {l.dep_kind === "recoverable" ? "Recoverable ( )" : l.dep_kind === "non_recoverable" ? "Non-recoverable < >" : "Type not verified"}
                        </span>
                      </>
                    ) : (
                      <span className="text-fg-3">{l.dep_pct !== null ? `${qty(l.dep_pct)}%` : "—"}</span>
                    )}
                  </td>
                  <td className="text-right">
                    <Amt v={l.acv} className="text-fg-2" />
                  </td>
                  <td>
                    {checks.length === 0 && l.flags.length === 0 ? (
                      <span className="text-fg-3">—</span>
                    ) : (
                      <div className="flex flex-col items-start gap-1 max-md:gap-2">
                        {checks.map((f) => (
                          // a decided flag is dimmed and says its status in words under the chip, like the entries
                          // below it: dimming alone is easy to miss, and a phone has no tooltip
                          <FlagChip
                            key={`${f.category}-${f.line.output_id}`}
                            category={f.category}
                            onClick={onShowFlag ? () => onShowFlag(f) : undefined}
                            title={f.title}
                            status={f.finding?.status ?? "open"}
                            hit
                          />
                        ))}
                        {l.flags.map((f, i) => (
                          <span key={`${f.rule}-${f.finding_id}-${i}`} className={cx("text-[11.5px]", SEV[f.severity] ?? "text-fg-3", f.status && !isOpenFinding(f.status) && "opacity-60")} title={f.title}>
                            {f.rule.replace("EST.", "")}
                            {f.status && f.status !== "open" ? ` · ${f.status.replace("_", " ")}` : ""}
                          </span>
                        ))}
                      </div>
                    )}
                  </td>
                  <td className="text-right">
                    <LineActions line={l} canEdit={canEdit} draft={draft} onEdit={onEdit} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="px-5 py-2.5 text-[12px] text-fg-3 sm:px-6">Lines set aside are kept and listed here, and left out of the rule checks. The totals above are the estimate's own.</p>
    </div>
  );
}

/** "Pages 29–34", "Pages 5, 9–10", "Page 34": consecutive pages as one range. */
export function pagesLabel(pages: number[]): string {
  const ps = Array.from(new Set(pages)).sort((a, b) => a - b);
  const parts: string[] = [];
  for (let i = 0; i < ps.length; i++) {
    let j = i;
    while (j + 1 < ps.length && ps[j + 1] === ps[j] + 1) j++;
    parts.push(j > i ? `${ps[i]}–${ps[j]}` : `${ps[i]}`);
    i = j;
  }
  return `${ps.length > 1 ? "Pages" : "Page"} ${parts.join(", ")}`;
}

/** A floor-plan sketch prints labels and measurements, not priced lines: its labels are never counted as estimate lines
 * (services/facts.rows). This line says so, so a reviewer is not left wondering where the sketch's rows went. */
function SketchNote({ context }: { context: SketchPagesT }) {
  const show = useEvidence();
  const what = context.kind === "floor_plan" ? "a floor-plan sketch" : "a drawing";
  return (
    <div className="flex items-center gap-2 border-b border-line bg-surface-2 px-5 py-2 text-[12.5px] text-fg-2 sm:px-6">
      <Ruler className="size-4 shrink-0 text-fg-3" aria-hidden />
      <span className="min-w-0 flex-1 text-pretty">
        {pagesLabel(context.pages)} {context.pages.length > 1 ? "are" : "is"} {what}, used as context: none of its labels is counted as a line.
      </span>
      <button
        type="button"
        className="link inline-flex shrink-0 items-center gap-1.5 font-medium"
        onClick={() =>
          show({
            refs: context.pages.map((page) => ({ document_id: context.document_id, page })),
            documentId: context.document_id,
            title: context.kind === "floor_plan" ? "Floor-plan sketch" : "Drawing",
          })
        }
      >
        <Eye className="size-3.5" aria-hidden /> View sketch
      </button>
    </div>
  );
}
