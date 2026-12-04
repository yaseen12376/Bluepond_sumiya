import { booleanAttribute, Component, effect, inject, input, output, signal, untracked } from "@angular/core";
import { QueryClient } from "@tanstack/angular-query";
import { LucideTrash } from "@lucide/angular";
import { toast } from "../core/toast";
import { api } from "../lib/api";
import { Button } from "../ui/button";
import { ErrorBox, Notice } from "../ui/states";
import { Autofocus } from "../ui/autofocus";
import { Modal } from "../ui/overlays";
import { Slot } from "../ui/slot";

/* frontend/src/components/DeleteClaim.tsx */

type PurgeResult = { id: string; rows: Record<string, number>; originals_kept: number; files_removed: number };

let seq = 0;

/** Delete a claim permanently (the testing super admin, `claim.purge`): the claim number is typed again to confirm.
 * Rows and files go; the audit trail keeps the claim's history and this deletion, and the number is never reused.
 * <ui-delete-claim-modal [claimId]="id" [open]="x" (close)="x = false" (deleted)="…" /> */
@Component({
  selector: "ui-delete-claim-modal",
  imports: [Modal, Button, Notice, ErrorBox, Slot, Autofocus, LucideTrash],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="open()" (close)="close.emit()" [title]="'Delete ' + claimId() + ' permanently?'">
      <svg slot="icon" lucideTrash class="size-5"></svg>
      <form class="space-y-3" (submit)="$event.preventDefault(); submit()">
        <ui-notice tone="danger">
          This cannot be undone. The claim, its documents and page images, AI results, findings, calculations and payments are deleted
          from this machine. The audit trail keeps the claim's history and a record of this deletion, and the number is not used again.
        </ui-notice>
        <!-- ui-field takes a plain-text label; this one has markup, so the same structure is written out (label + control + hint) -->
        <div class="block">
          <label [attr.for]="typedId" class="label"
            >Type <span class="font-mono">{{ claimId() }}</span> to confirm <span aria-hidden="true" class="text-danger">*</span></label
          >
          <input
            uiAutofocus
            [id]="typedId"
            aria-required="true"
            class="input font-mono"
            [value]="typed()"
            autocomplete="off"
            [spellcheck]="false"
            [placeholder]="claimId()"
            (input)="typed.set($any($event.target).value)"
          />
        </div>
        <div class="block">
          <label [attr.for]="reasonId" class="label">Reason</label>
          <textarea
            [id]="reasonId"
            [attr.aria-describedby]="reasonId + '-msg'"
            class="input min-h-[72px]"
            [value]="reason()"
            placeholder="Why is this claim being deleted?"
            (input)="reason.set($any($event.target).value)"
          ></textarea>
          <span [id]="reasonId + '-msg'" class="mt-1 block text-xs text-fg-3">Stored in the audit trail with your name and the time.</span>
        </div>
        @if (error()) {<ui-error-box [error]="error()" />}
      </form>
      <ng-container slot="footer">
        <button uiButton variant="secondary" (click)="close.emit()">Cancel</button>
        <button uiButton variant="danger" [disabled]="!ok()" [loading]="busy()" (click)="submit()">Delete permanently</button>
      </ng-container>
    </ui-modal>
  `,
})
export class DeleteClaimModal {
  readonly claimId = input.required<string>();
  readonly open = input(false, { transform: booleanAttribute });
  readonly close = output<void>();
  readonly deleted = output<void>();

  private readonly qc = inject(QueryClient);
  protected readonly typed = signal("");
  protected readonly reason = signal("");
  protected readonly busy = signal(false);
  protected readonly error = signal<unknown>(null);
  protected readonly typedId = `dc${++seq}-typed`;
  protected readonly reasonId = `dc${seq}-reason`;

  constructor() {
    effect(() => {
      if (!this.open()) return;
      untracked(() => {
        this.typed.set("");
        this.reason.set("");
        this.error.set(null);
      });
    });
  }

  protected ok() {
    return this.typed().trim().toUpperCase() === this.claimId().toUpperCase();
  }

  protected async submit() {
    if (!this.ok() || this.busy()) return;
    const claimId = this.claimId();
    this.busy.set(true);
    this.error.set(null);
    try {
      const r = await api.post<PurgeResult>(`/api/claims/${claimId}/purge`, {
        confirm: this.typed().trim(),
        reason: this.reason().trim() || null,
      });
      const docs = r.rows["documents"] ?? 0;
      toast(`${r.id} deleted permanently${docs ? ` with ${docs} document${docs === 1 ? "" : "s"}` : ""}. The audit trail keeps a record.`);
      this.qc.removeQueries({ queryKey: ["claim", claimId] });
      void this.qc.invalidateQueries({ queryKey: ["claims"] });
      void this.qc.invalidateQueries({ queryKey: ["dashboard"] });
      this.deleted.emit();
      this.close.emit();
    } catch (e) {
      this.error.set(e);
    } finally {
      this.busy.set(false);
    }
  }
}
