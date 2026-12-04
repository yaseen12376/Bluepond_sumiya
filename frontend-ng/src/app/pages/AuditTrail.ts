import { Component, inject, signal } from "@angular/core";
import { LucideDownload } from "@lucide/angular";
import { Auth } from "../core/auth";
import { EventTable } from "../components/audit/EventTable";
import { FilterBar } from "../components/audit/FilterBar";
import { EMPTY_FILTERS, type AuditFilters } from "../lib/types/audit";
import { auditQuery, injectAuditEvents, injectAuditFacets } from "../queries/audit";
import { btnClass } from "../ui/cx";
import { Empty, ErrorBox, Loading, Notice } from "../ui/states";
import { Button } from "../ui/button";
import { Slot } from "../ui/slot";
import { PageHeader } from "../ui/surfaces";

/* frontend/src/pages/AuditTrail.tsx
 * Central Audit Trail (PRD v2.1 §15.5): every recorded action across claims, filterable, with the one export. */
@Component({
  selector: "app-audit-trail",
  imports: [PageHeader, Slot, Button, Empty, ErrorBox, Loading, Notice, EventTable, FilterBar, LucideDownload],
  host: { class: "block space-y-4" },
  template: `
    <ui-page-header title="Audit Trail" sub="Every recorded action across claims: who did it, what changed, and why">
      @if (auth.can("audit.export")) {
        <a
          slot="actions"
          [class]="btn"
          [href]="'/api/audit/export.xlsx?' + auditQuery(filters())"
          download
          title="Downloads one workbook for the filters below"
        >
          <svg lucideDownload class="size-4"></svg> Export Audit Trail (.xlsx)
        </a>
      }
    </ui-page-header>
    <ui-audit-filter-bar [value]="filters()" (valueChange)="change($event)" [facets]="facets.data()" />
    @if (events.isPending()) {
      <ui-loading />
    } @else if (events.isError()) {
      <ui-error-box [error]="events.error()" />
    } @else if (!events.data() || events.data()!.items.length === 0) {
      <ui-empty title="No events match these filters">Widen the date range or clear a filter.</ui-empty>
    } @else {
      @let data = events.data()!;
      <p class="text-sm text-fg-3">
        {{ data.total.toLocaleString("en-US") }} event{{ data.total === 1 ? "" : "s" }}{{ filters().claim.length ? " for " + filters().claim.join(", ") : " across all claims" }}
        · newest first · select a row for the before / after values
      </p>
      <ul uiEventTable [items]="data.items"></ul>
      @if (data.pages > 1) {
        <div class="flex items-center justify-between gap-3">
          <button uiButton variant="secondary" size="sm" [disabled]="page() <= 1" (click)="page.set(page() - 1)">Previous</button>
          <span class="text-sm text-fg-3">Page {{ data.page }} of {{ data.pages }}</span>
          <button uiButton variant="secondary" size="sm" [disabled]="page() >= data.pages" (click)="page.set(page() + 1)">Next</button>
        </div>
      }
    }
    <ui-notice tone="info">The export holds the full event sequence for the filters above. Exporting is itself recorded here.</ui-notice>
  `,
})
export class AuditTrail {
  protected readonly auth = inject(Auth);
  protected readonly filters = signal<AuditFilters>(EMPTY_FILTERS);
  protected readonly page = signal(1);
  protected readonly facets = injectAuditFacets();
  protected readonly events = injectAuditEvents(
    () => this.filters(),
    () => this.page(),
  );
  protected readonly btn = btnClass("secondary");
  protected readonly auditQuery = auditQuery;

  protected change(f: AuditFilters) {
    this.filters.set(f);
    this.page.set(1);
  }
}
