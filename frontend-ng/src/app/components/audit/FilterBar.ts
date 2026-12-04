import { Component, computed, input, output } from "@angular/core";
import { LucideX } from "@lucide/angular";
import { titleCase } from "../../lib/format";
import { EMPTY_FILTERS, type AuditFacets, type AuditFilters } from "../../lib/types/audit";
import { Button } from "../../ui/button";

/* frontend/src/components/audit/FilterBar.tsx */

/** Claim, date range, stage, event type, actor and status (PRD v2.1 §15.5). Wraps to rows on a phone.
 * <ui-audit-filter-bar [value]="filters" (valueChange)="change($event)" [facets]="facets.data()" /> */
@Component({
  selector: "ui-audit-filter-bar",
  imports: [Button, LucideX],
  host: { class: "flex flex-wrap items-end gap-2.5 rounded-xl bg-surface p-3 ring-1 ring-line" },
  template: `
    <label class="min-w-0 flex-1 basis-[9.5rem]">
      <span class="label !mb-1 !text-xs">Claim</span>
      <select class="input" (change)="set({ claim: $any($event.target).value ? [$any($event.target).value] : [] })">
        <option value="" [selected]="!value().claim[0]">All claims</option>
        @for (c of facets()?.claims; track c.id) {
          <option [value]="c.id" [selected]="c.id === value().claim[0]">{{ c.id }}{{ c.insured ? " · " + c.insured : "" }}</option>
        }
      </select>
    </label>
    <label class="min-w-0 flex-1 basis-[9.5rem]">
      <span class="label !mb-1 !text-xs">From</span>
      <input
        type="date"
        class="input"
        [value]="value().date_from"
        [attr.max]="value().date_to || null"
        (input)="set({ date_from: $any($event.target).value })"
      />
    </label>
    <label class="min-w-0 flex-1 basis-[9.5rem]">
      <span class="label !mb-1 !text-xs">To</span>
      <input
        type="date"
        class="input"
        [value]="value().date_to"
        [attr.min]="value().date_from || null"
        (input)="set({ date_to: $any($event.target).value })"
      />
    </label>
    <label class="min-w-0 flex-1 basis-[9.5rem]">
      <span class="label !mb-1 !text-xs">Stage</span>
      <select class="input" (change)="set({ stage: $any($event.target).value })">
        <option value="" [selected]="!value().stage">All stages</option>
        @for (s of facets()?.stages; track s.key) {
          <option [value]="s.key" [selected]="s.key === value().stage">{{ s.label }}</option>
        }
      </select>
    </label>
    <label class="min-w-0 flex-1 basis-[9.5rem]">
      <span class="label !mb-1 !text-xs">Event type</span>
      <select class="input" (change)="set({ action: $any($event.target).value })">
        <option value="" [selected]="!value().action">All events</option>
        @for (g of actionGroups(); track g) {
          <optgroup [label]="titleCase(g)">
            <option [value]="g + '.'" [selected]="g + '.' === value().action">All {{ g }} events</option>
            @for (a of actionsOf(g); track a) {
              <option [value]="a" [selected]="a === value().action">{{ a }}</option>
            }
          </optgroup>
        }
      </select>
    </label>
    <label class="min-w-0 flex-1 basis-[9.5rem]">
      <span class="label !mb-1 !text-xs">Actor</span>
      <select class="input" (change)="set({ actor: $any($event.target).value })">
        <option value="" [selected]="!value().actor">Anyone</option>
        @for (a of facets()?.actors; track a) {
          <option [value]="a" [selected]="a === value().actor">{{ a }}</option>
        }
      </select>
    </label>
    <label class="min-w-0 flex-1 basis-[9.5rem]">
      <span class="label !mb-1 !text-xs">Status</span>
      <select class="input" (change)="set({ status: $any($event.target).value })">
        <option value="" [selected]="!value().status">Any status</option>
        @for (s of facets()?.statuses; track s) {
          <option [value]="s" [selected]="s === value().status">{{ titleCase(s) }}</option>
        }
      </select>
    </label>
    @if (active()) {
      <button uiButton variant="ghost" size="sm" (click)="valueChange.emit(empty)"><svg lucideX class="size-4"></svg> Clear</button>
    }
  `,
})
export class FilterBar {
  readonly value = input.required<AuditFilters>();
  readonly facets = input<AuditFacets>();
  readonly valueChange = output<AuditFilters>();
  protected readonly empty = EMPTY_FILTERS;
  protected readonly titleCase = titleCase;
  protected readonly active = computed(() => JSON.stringify(this.value()) !== JSON.stringify(EMPTY_FILTERS));
  protected readonly actionGroups = computed(() => Array.from(new Set((this.facets()?.actions ?? []).map((a) => a.split(".")[0]))));

  protected actionsOf(g: string) {
    return (this.facets()?.actions ?? []).filter((a) => a.split(".")[0] === g);
  }

  protected set(p: Partial<AuditFilters>) {
    this.valueChange.emit({ ...this.value(), ...p });
  }
}
