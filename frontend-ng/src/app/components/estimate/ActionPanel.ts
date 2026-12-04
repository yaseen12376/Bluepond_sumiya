import { booleanAttribute, Component, computed, effect, input, output, signal, untracked } from "@angular/core";
import { LucideEye, LucidePencil, LucidePlus, LucideRotateCcw, LucideSave, LucideTrash, LucideUndo2 } from "@lucide/angular";
import { money } from "../../lib/format";
import type { Ref } from "../../lib/types";
import { EDITABLE_FIELDS, type EstDraft, type EstLineT } from "../../lib/types/estimate";
import { UI } from "../../ui/index";
import { injectEvidence } from "../Evidence";
import { editCount, type EstDraftApi } from "./draft";
import { lineTitle } from "../../lib/components/estimate/names";

/* frontend/src/components/estimate/ActionPanel.tsx. React's `onClose` is the output `close`, `onEdit` is `edit`, `onAdd`
 * is `add`, `onSave` is `save` (it emits the reason). */

const LABEL: Record<string, string> = {
  description: "Description",
  qty: "Quantity",
  unit_price: "Unit price",
  total: "Line total (RCV)",
  dep_pct: "Depreciation %",
  depreciation: "Depreciation amount",
};

const cellOf = (line: EstLineT | null, f: string) => (line as unknown as Record<string, string | null> | null)?.[f] ?? "";

/** The Estimate Findings Lens and Action Panel (PRD v2.1 §11.9): the eye opens the source page with the row highlighted,
 * the pencil corrects a cell (the extracted value stays), the bin sets the line aside (nothing is deleted).
 * <span uiLineActions [line]="draft.view(l)" [refs]="refs" [canEdit]="c" [draft]="draft" (edit)="editing.set($event)"></span> */
@Component({
  selector: "span[uiLineActions]",
  imports: [UI, LucideEye, LucidePencil, LucideTrash, LucideUndo2],
  host: { class: "inline-flex items-center gap-0.5" },
  template: `
    <button uiIconButton title="Show the source page" (click)="show()"><svg lucideEye class="size-4"></svg></button>
    @if (canEdit()) {
      <button uiIconButton title="Correct a value" (click)="edit.emit(line())"><svg lucidePencil class="size-4"></svg></button>
      <button
        uiIconButton
        [title]="line().excluded ? 'Put this line back' : 'Set this line aside (it is kept and can be restored)'"
        (click)="draft().toggleExclude(line())"
        [class.text-warn]="line().excluded"
      >
        @if (line().excluded) {
          <svg lucideUndo2 class="size-4"></svg>
        } @else {
          <svg lucideTrash class="size-4"></svg>
        }
      </button>
    }
  `,
})
export class LineActions {
  readonly line = input.required<EstLineT & { stagedExcluded?: boolean }>();
  readonly refs = input<Ref[]>();
  readonly canEdit = input.required({ transform: booleanAttribute });
  readonly draft = input.required<EstDraftApi>();
  readonly edit = output<EstLineT>();
  private readonly showEv = injectEvidence();
  protected show() {
    const line = this.line();
    const refs = this.refs();
    this.showEv({ refs: refs && refs.length ? refs : line.refs, documentId: line.document_id, title: lineTitle(line), value: money(line.total, true) });
  }
}

/** Correct one line's cells. The reviewer sees the extracted value beside each field; only changed fields are staged.
 * <ui-edit-line-modal [line]="editing()" [draft]="draft" (close)="editing.set(null)" /> */
@Component({
  selector: "ui-edit-line-modal",
  imports: [UI],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="!!line()" (close)="close.emit()" [title]="line() ? 'Correct line ' + (line()!.code ?? line()!.row) : 'Correct line'">
      <p class="mb-3 text-[13px] text-fg-2">
        The extracted value is never overwritten: your correction is stored beside it with your name, and the rules then run on the corrected value. Nothing is saved until you press Save Changes.
      </p>
      <div class="space-y-3">
        @for (f of fields; track f) {
          <ui-field [label]="LABEL[f]" [error]="bad().includes(f) ? 'Enter a number' : null" [hint]="hint(f)">
            <input class="input" [value]="vals()[f] ?? ''" [attr.inputmode]="num(f) ? 'decimal' : null" (input)="setVal(f, $any($event.target).value)" />
          </ui-field>
        }
      </div>
      <ng-container slot="footer">
        <button uiButton variant="secondary" (click)="close.emit()">Cancel</button>
        <button uiButton [disabled]="bad().length > 0" (click)="stage()">Stage correction</button>
      </ng-container>
    </ui-modal>
  `,
})
export class EditLineModal {
  readonly line = input<EstLineT | null>(null);
  readonly draft = input.required<EstDraftApi>();
  readonly close = output<void>();
  protected readonly LABEL = LABEL;
  protected readonly fields = EDITABLE_FIELDS;
  protected readonly vals = signal<Record<string, string>>({});
  private forId: string | null = null;
  protected readonly num = (f: string) => f !== "description";
  protected readonly bad = computed(() => {
    const line = this.line();
    const vals = this.vals();
    return line ? EDITABLE_FIELDS.filter((f) => this.num(f) && vals[f] !== undefined && vals[f].trim() !== "" && !/^-?\d[\d,]*(\.\d+)?$/.test(vals[f].trim())) : [];
  });

  constructor() {
    // a different line opens with its own cells (the same line keeps what was typed, as React did)
    effect(() => {
      const line = this.line();
      untracked(() => {
        if (line && this.forId !== line.output_id) {
          this.forId = line.output_id;
          this.vals.set(Object.fromEntries(EDITABLE_FIELDS.map((f) => [f, cellOf(line, f)])));
        }
      });
    });
  }

  protected setVal(f: string, v: string) {
    this.vals.update((x) => ({ ...x, [f]: v }));
  }
  protected hint(f: string): string | undefined {
    const line = this.line();
    const machine = line?.corrected.find((c) => c.field === f)?.machine ?? cellOf(line, f);
    const v = this.vals()[f];
    return v !== undefined && v !== String(machine) ? `Extracted: ${machine || "empty"}` : undefined;
  }
  protected stage() {
    const line = this.line();
    if (line) this.draft().setEdit(line, this.vals());
    this.close.emit();
  }
}

/** Add Finding: a manual finding, tied to a line when one is chosen (its source refs come with it).
 * <ui-add-finding-modal [open]="adding()" [lines]="lines" (close)="…" (add)="draft.addFinding($event)" /> */
@Component({
  selector: "ui-add-finding-modal",
  imports: [UI, LucidePlus],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="open()" (close)="close.emit()" title="Add a finding">
      <div class="space-y-3">
        <ui-field label="Finding" required>
          <input class="input" [value]="title()" placeholder="What needs a reviewer's attention?" (input)="title.set($any($event.target).value)" />
        </ui-field>
        <ui-field label="Details">
          <textarea class="input min-h-[84px]" [value]="detail()" (input)="detail.set($any($event.target).value)"></textarea>
        </ui-field>
        <div class="grid gap-3 sm:grid-cols-2">
          <ui-field label="Line" hint="Its source page travels with the finding.">
            <select class="input" (change)="line.set($any($event.target).value)">
              <option value="" [selected]="line() === ''">No specific line</option>
              @for (l of lines(); track l.output_id) {
                <option [value]="l.output_id" [selected]="line() === l.output_id">{{ l.code ?? l.row }}. {{ (l.description ?? "").slice(0, 48) }}</option>
              }
            </select>
          </ui-field>
          <ui-field label="Priority">
            <select class="input" (change)="sev.set($any($event.target).value)">
              <option value="high" [selected]="sev() === 'high'">High</option>
              <option value="medium" [selected]="sev() === 'medium'">Medium</option>
              <option value="low" [selected]="sev() === 'low'">Low</option>
              <option value="info" [selected]="sev() === 'info'">Note</option>
            </select>
          </ui-field>
        </div>
      </div>
      <ng-container slot="footer">
        <button uiButton variant="secondary" (click)="close.emit()">Cancel</button>
        <button uiButton [disabled]="title().trim().length < 3" (click)="stage()"><svg lucidePlus class="size-4"></svg> Stage finding</button>
      </ng-container>
    </ui-modal>
  `,
})
export class AddFindingModal {
  readonly open = input(false, { transform: booleanAttribute });
  readonly lines = input.required<EstLineT[]>();
  readonly initialLine = input<string | null>();
  readonly close = output<void>();
  readonly add = output<EstDraft["findings"][number]>();
  protected readonly title = signal("");
  protected readonly detail = signal("");
  protected readonly sev = signal("medium");
  protected readonly line = signal("");
  private was = false;

  constructor() {
    effect(() => {
      const open = this.open();
      untracked(() => {
        if (open !== this.was) {
          this.was = open;
          if (open) {
            this.title.set("");
            this.detail.set("");
            this.sev.set("medium");
            this.line.set(this.initialLine() ?? "");
          }
        }
      });
    });
  }

  protected stage() {
    this.add.emit({ title: this.title().trim(), detail: this.detail().trim(), severity: this.sev(), output_id: this.line() || null });
    this.close.emit();
  }
}

/** Save Changes: shown while edits are staged; the confirmation asks for the reason that goes to the audit trail.
 * <ui-save-bar [draft]="draft" [lines]="lines" [busy]="save.isPending()" [error]="save.error()" (save)="…($event)" />
 * `save` emits the reason. Host: display: contents (nothing shows while nothing is staged). */
@Component({
  selector: "ui-save-bar",
  imports: [UI, LucideRotateCcw, LucideSave],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (draft().count() > 0) {
      <div class="sticky bottom-3 z-20 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl bg-surface px-4 py-3 shadow-[var(--shadow-pop)]">
        <span class="text-[13.5px] font-medium text-fg">Unsaved changes: {{ parts() }}</span>
        <span class="ml-auto flex gap-2">
          <button uiButton variant="secondary" size="sm" (click)="draft().clear()"><svg lucideRotateCcw class="size-3.5"></svg> Discard</button>
          <button uiButton size="sm" (click)="ask.set(true)"><svg lucideSave class="size-3.5"></svg> Save Changes</button>
        </span>
      </div>
      <ui-reason-modal
        [open]="ask()"
        title="Save these changes?"
        confirmLabel="Save changes"
        [busy]="busy()"
        [error]="error()"
        (close)="ask.set(false)"
        (confirm)="submit($event.reason)"
      >
        <ul slot="description" class="list-disc space-y-1 pl-5">
          @for (e of edits(); track e[0]) {
            <li>Line {{ name(e[0]) }}: correct {{ labels(e[1]) }}</li>
          }
          @for (x of excluded(); track x[0]) {
            <li>Line {{ name(x[0]) }}: {{ x[1] ? "set aside (kept, out of the review)" : "put back" }}</li>
          }
          @for (f of draft().draft().findings; track $index) {
            <li>New finding: {{ f.title }}</li>
          }
        </ul>
      </ui-reason-modal>
    }
  `,
})
export class SaveBar {
  readonly draft = input.required<EstDraftApi>();
  readonly busy = input.required({ transform: booleanAttribute });
  readonly error = input<unknown>();
  readonly lines = input.required<EstLineT[]>();
  readonly save = output<string>();
  protected readonly ask = signal(false);
  protected readonly edits = computed(() => Object.entries(this.draft().draft().edits));
  protected readonly excluded = computed(() => Object.entries(this.draft().draft().excluded));
  protected readonly parts = computed(() => {
    const d = this.draft().draft();
    const e = editCount(d);
    const x = Object.keys(d.excluded).length;
    const nf = d.findings.length;
    return [e && `${e} correction${e === 1 ? "" : "s"}`, x && `${x} line${x === 1 ? "" : "s"} set aside or restored`, nf && `${nf} new finding${nf === 1 ? "" : "s"}`]
      .filter(Boolean)
      .join(", ");
  });
  protected name(id: string) {
    return this.lines().find((l) => l.output_id === id)?.code ?? id;
  }
  protected labels(f: Record<string, string>) {
    return Object.keys(f)
      .map((k) => LABEL[k] ?? k)
      .join(", ");
  }
  protected submit(reason: string) {
    this.save.emit(reason);
    this.ask.set(false);
  }
}
