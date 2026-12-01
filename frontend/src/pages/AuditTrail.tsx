import { useState } from "react";
import { Download } from "lucide-react";
import { useAuth } from "../auth";
import { btnClass, Button, Empty, ErrorBox, Loading, Notice, PageHeader } from "../components/ui";
import { EventTable } from "../components/audit/EventTable";
import { FilterBar } from "../components/audit/FilterBar";
import { auditQuery, useAuditEvents, useAuditFacets } from "../queries/audit";
import { EMPTY_FILTERS, type AuditFilters } from "../types/audit";

/** Central Audit Trail (PRD v2.1 §15.5): every recorded action across claims, filterable, with the one export. */
export default function AuditTrail() {
  const { can } = useAuth();
  const [filters, setFilters] = useState<AuditFilters>(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const facets = useAuditFacets();
  const events = useAuditEvents(filters, page);
  const data = events.data;
  const change = (f: AuditFilters) => {
    setFilters(f);
    setPage(1);
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Audit Trail"
        sub="Every recorded action across claims: who did it, what changed, and why"
        actions={
          can("audit.export") && (
            <a
              className={btnClass("secondary")}
              href={`/api/audit/export.xlsx?${auditQuery(filters)}`}
              download
              title="Downloads one workbook for the filters below"
            >
              <Download className="size-4" /> Export Audit Trail (.xlsx)
            </a>
          )
        }
      />
      <FilterBar value={filters} onChange={change} facets={facets.data} />
      {events.isPending ? (
        <Loading />
      ) : events.isError ? (
        <ErrorBox error={events.error} />
      ) : !data || data.items.length === 0 ? (
        <Empty title="No events match these filters">Widen the date range or clear a filter.</Empty>
      ) : (
        <>
          <p className="text-sm text-fg-3">
            {data.total.toLocaleString("en-US")} event{data.total === 1 ? "" : "s"}
            {filters.claim.length ? ` for ${filters.claim.join(", ")}` : " across all claims"} · newest first · select a row for the before / after values
          </p>
          <EventTable items={data.items} />
          {data.pages > 1 && (
            <div className="flex items-center justify-between gap-3">
              <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                Previous
              </Button>
              <span className="text-sm text-fg-3">
                Page {data.page} of {data.pages}
              </span>
              <Button variant="secondary" size="sm" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>
                Next
              </Button>
            </div>
          )}
        </>
      )}
      <Notice tone="info">The export holds the full event sequence for the filters above. Exporting is itself recorded here.</Notice>
    </div>
  );
}
