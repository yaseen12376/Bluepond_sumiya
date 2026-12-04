import { booleanAttribute, Component, computed, input, output } from "@angular/core";
import { LucideEye, LucidePlus, LucideRuler } from "@lucide/angular";
import { itemName, lineNo } from "../../lib/components/estimate/names";
import { roomName } from "../../lib/format";
import type { EstFlagT } from "../../lib/types";
import type { EstLineT, SketchPagesT } from "../../lib/types/estimate";
import { cx } from "../../ui/cx";
import { UI } from "../../ui/index";
import { injectEvidence } from "../Evidence";
import { Amt, FlagChip } from "../finance";
import { isOpenFinding } from "../review";
import { LineActions } from "./ActionPanel";
import type { EstDraftApi } from "./draft";

/* frontend/src/components/estimate/AllLines.tsx. React's `onEdit` is the output `edit`, `onAddFinding` is `addFinding`.
 * `onShowFlag` stays a function input: a flag chip is a button only when it is given (as in React). */

const qty = (v: string | null) => (v === null ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }));
const SEV: Record<string, string> = { high: "text-danger", medium: "text-warn", low: "text-fg-3", info: "text-fg-3" };

/** A corrected cell shows the new value with the extracted one underneath (a tooltip, and the word "corrected" or
 * "unsaved" after it). <span uiCell [saved]="raw.corrected.find(…)" [staged]="…">text</span> */
@Component({
  selector: "span[uiCell]",
  host: { "[class]": "cls()", "[attr.title]": "tip()" },
  template: `<ng-content />@if (saved() || staged()) {<span class="ml-1 text-[10.5px] font-medium text-accent">{{ staged() ? "unsaved" : "corrected" }}</span>}`,
})
export class Cell {
  readonly saved = input<{ machine: string | null } | undefined>();
  readonly staged = input(false, { transform: booleanAttribute });
  protected readonly cls = computed(() => cx((this.saved() || this.staged()) && "rounded bg-accent-soft px-1"));
  protected readonly tip = computed(() => {
    const s = this.saved();
    return s ? `Extracted value: ${s.machine ?? "empty"}` : null;
  });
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
 * (services/facts.rows). This line says so, so a reviewer is not left wondering where the sketch's rows went.
 * <ui-sketch-note [context]="ctx" /> */
@Component({
  selector: "ui-sketch-note",
  imports: [LucideEye, LucideRuler],
  host: { class: "flex items-center gap-2 border-b border-line bg-surface-2 px-5 py-2 text-[12.5px] text-fg-2 sm:px-6", "[attr.title]": "null" },
  template: `
    <svg lucideRuler class="size-4 shrink-0 text-fg-3" aria-hidden="true"></svg>
    <span class="min-w-0 flex-1 text-pretty"
      >{{ label() }} {{ context().pages.length > 1 ? "are" : "is" }} {{ what() }}, used as context: none of its labels is counted as a line.</span
    >
    <button type="button" class="link inline-flex shrink-0 items-center gap-1.5 font-medium" (click)="open()">
      <svg lucideEye class="size-3.5" aria-hidden="true"></svg> View sketch
    </button>
  `,
})
export class SketchNote {
  readonly context = input.required<SketchPagesT>();
  private readonly showEv = injectEvidence();
  protected readonly label = computed(() => pagesLabel(this.context().pages));
  protected readonly what = computed(() => (this.context().kind === "floor_plan" ? "a floor-plan sketch" : "a drawing"));
  protected open() {
    const c = this.context();
    this.showEv({
      refs: c.pages.map((page) => ({ document_id: c.document_id, page })),
      documentId: c.document_id,
      title: c.kind === "floor_plan" ? "Floor-plan sketch" : "Drawing",
    });
  }
}

/** Every line of the selected version with the action panel (PRD v2.1 §11.9). A corrected cell shows the new value with the
 * extracted one underneath; a set-aside line stays listed, struck through, and can be put back. Nothing is deleted.
 * <ui-all-lines [lines]="rv.lines" [canEdit]="c" [draft]="draft" [context]="rv.context" [flagsByLine]="m" [onShowFlag]="show"
 *   (edit)="editing.set($event)" (addFinding)="adding.set(true)" /> */
@Component({
  selector: "ui-all-lines",
  imports: [UI, Amt, FlagChip, LineActions, SketchNote, Cell, LucidePlus],
  host: { class: "block", "[attr.title]": "null" },
  template: `
    <div class="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-3 sm:px-6">
      <span class="text-[13px] text-fg-2">{{ lines().length }} line items. Flagged lines are marked; the eye opens the source page.</span>
      @if (canEdit()) {
        <button uiButton variant="secondary" size="sm" (click)="addFinding.emit()"><svg lucidePlus class="size-3.5"></svg> Add Finding</button>
      }
    </div>
    @let ctx = context();
    @if (ctx && ctx.pages.length > 0) {
      <ui-sketch-note [context]="ctx" />
    }
    <div class="overflow-x-auto">
      <table class="tbl tbl-hover w-full">
        <thead>
          <tr>
            <th class="w-12">Line</th>
            <th>Description</th>
            <th class="text-right">Qty</th>
            <th class="text-right">Unit price</th>
            <th class="text-right">Total</th>
            <th class="text-right">Depreciation</th>
            <th class="text-right">ACV</th>
            <th>Flags</th>
            <th class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          @for (raw of lines(); track raw.output_id) {
            @let l = draft().view(raw);
            @let checks = flagsByLine()?.get(l.output_id) ?? [];
            <tr [class]="rowCls(l, checks)">
              <td>
                <span class="mono-id rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">{{ lineNo(l) }}</span>
              </td>
              <td class="min-w-[240px]">
                <span [class.line-through]="l.excluded"
                  ><span uiCell [saved]="saved(raw, 'description')" [staged]="l.staged.includes('description')">{{ l.description ? itemName(l) : "—" }}</span></span
                >
                @if (l.what || roomName(l.room)) {
                  <span class="block text-[11.5px] text-fg-3">{{ sub(l) }}</span>
                }
                @if (l.excluded) {
                  <span uiPill tone="slate">{{ l.stagedExcluded ? "Set aside (unsaved)" : "Set aside" }}</span>
                }
              </td>
              <td class="num text-right">
                <span uiCell [saved]="saved(raw, 'qty')" [staged]="l.staged.includes('qty')">{{ qty(l.qty) }} {{ l.unit ?? "" }}</span>
              </td>
              <td class="text-right">
                <span uiCell [saved]="saved(raw, 'unit_price')" [staged]="l.staged.includes('unit_price')"><span uiAmt [v]="l.unit_price"></span></span>
              </td>
              <td class="text-right">
                <span uiCell [saved]="saved(raw, 'total')" [staged]="l.staged.includes('total')"><span uiAmt [v]="l.total" strong></span></span>
              </td>
              <td class="text-right">
                @if (l.depreciation && Number(l.depreciation) !== 0) {
                  <span uiCell [saved]="saved(raw, 'depreciation')" [staged]="l.staged.includes('depreciation')"><span uiAmt [v]="l.depreciation"></span></span>
                  <span class="block text-[11px] text-fg-3">{{ depKind(l) }}</span>
                } @else {
                  <span class="text-fg-3">{{ l.dep_pct !== null ? qty(l.dep_pct) + "%" : "—" }}</span>
                }
              </td>
              <td class="text-right">
                <span uiAmt [v]="l.acv" class="text-fg-2"></span>
              </td>
              <td>
                @if (checks.length === 0 && l.flags.length === 0) {
                  <span class="text-fg-3">—</span>
                } @else {
                  <div class="flex flex-col items-start gap-1 max-md:gap-2">
                    @for (f of checks; track f.category + "-" + f.line.output_id) {
                      <!-- a decided flag is dimmed and says its status in words under the chip, like the entries
                           below it: dimming alone is easy to miss, and a phone has no tooltip -->
                      <ui-flag-chip [category]="f.category" [onClick]="handler(f)" [title]="f.title" [status]="f.finding?.status ?? 'open'" hit />
                    }
                    @for (f of l.flags; track $index) {
                      <span [class]="flagCls(f)" [attr.title]="f.title">{{ f.rule.replace("EST.", "") }}{{ f.status && f.status !== "open" ? " · " + f.status.replace("_", " ") : "" }}</span>
                    }
                  </div>
                }
              </td>
              <td class="text-right">
                <span uiLineActions [line]="l" [canEdit]="canEdit()" [draft]="draft()" (edit)="edit.emit($event)"></span>
              </td>
            </tr>
          }
        </tbody>
      </table>
    </div>
    <p class="px-5 py-2.5 text-[12px] text-fg-3 sm:px-6">Lines set aside are kept and listed here, and left out of the rule checks. The totals above are the estimate's own.</p>
  `,
})
export class AllLines {
  readonly lines = input.required<EstLineT[]>();
  readonly canEdit = input.required({ transform: booleanAttribute });
  readonly draft = input.required<EstDraftApi>();
  /** the version's sketch pages (cite-v1): one quiet line says they are context, with a link to see them */
  readonly context = input<SketchPagesT | null>();
  /** the estimate checks' flags (scope, price, quantity, duplicate) by line output id, as "Needs you" lists them: a
   * scope flag is on its item's every line, a duplicate on both lines of its pair. The line's own `flags` are the ten
   * legacy rules, the R&R/D&R pairs and the manual findings. */
  readonly flagsByLine = input<Map<string, EstFlagT[]>>();
  /** opens the flag's card (Discrepancies or Duplicates) */
  readonly onShowFlag = input<((f: EstFlagT) => void) | undefined>();
  readonly edit = output<EstLineT>();
  readonly addFinding = output<void>();

  protected readonly lineNo = lineNo;
  protected readonly itemName = itemName;
  protected readonly roomName = roomName;
  protected readonly qty = qty;
  protected readonly Number = Number;
  private readonly handlers = new Map<EstFlagT, () => void>();

  protected saved(raw: EstLineT, f: string) {
    return raw.corrected.find((c) => c.field === f);
  }
  protected sub(l: EstLineT) {
    return [l.what, roomName(l.room)].filter(Boolean).join(" · ");
  }
  protected isOpenRow(l: EstLineT, checks: EstFlagT[]) {
    return !l.excluded && (l.flags.some((f) => !f.status || isOpenFinding(f.status)) || checks.some((f) => isOpenFinding(f.finding?.status ?? "open")));
  }
  protected rowCls(l: EstLineT, checks: EstFlagT[]) {
    return cx(l.excluded && "text-fg-3", this.isOpenRow(l, checks) && "bg-warn-soft/40");
  }
  protected depKind(l: EstLineT) {
    return l.dep_kind === "recoverable" ? "Recoverable ( )" : l.dep_kind === "non_recoverable" ? "Non-recoverable < >" : "Type not verified";
  }
  protected flagCls(f: EstLineT["flags"][number]) {
    return cx("text-[11.5px]", SEV[f.severity] ?? "text-fg-3", f.status && !isOpenFinding(f.status) && "opacity-60");
  }
  /** the chip's click: only when the page gave onShowFlag */
  protected handler(f: EstFlagT): (() => void) | undefined {
    const on = this.onShowFlag();
    if (!on) return undefined;
    let h = this.handlers.get(f);
    if (!h) this.handlers.set(f, (h = () => this.onShowFlag()?.(f)));
    return h;
  }
}
