import { X } from "lucide-react";
import type { AuditFacets, AuditFilters } from "../../types/audit";
import { EMPTY_FILTERS } from "../../types/audit";
import { titleCase } from "../../format";
import { Button } from "../ui";

/** Claim, date range, stage, event type, actor and status (PRD v2.1 §15.5). Wraps to rows on a phone. */
export function FilterBar({
  value,
  onChange,
  facets,
}: {
  value: AuditFilters;
  onChange: (f: AuditFilters) => void;
  facets?: AuditFacets;
}) {
  const set = (p: Partial<AuditFilters>) => onChange({ ...value, ...p });
  const active = JSON.stringify(value) !== JSON.stringify(EMPTY_FILTERS);
  const cell = "min-w-0 flex-1 basis-[9.5rem]";
  const actionGroups = Array.from(new Set((facets?.actions ?? []).map((a) => a.split(".")[0])));
  return (
    <div className="flex flex-wrap items-end gap-2.5 rounded-xl bg-surface p-3 ring-1 ring-line">
      <label className={cell}>
        <span className="label !mb-1 !text-xs">Claim</span>
        <select
          className="input"
          value={value.claim[0] ?? ""}
          onChange={(e) => set({ claim: e.target.value ? [e.target.value] : [] })}
        >
          <option value="">All claims</option>
          {facets?.claims.map((c) => (
            <option key={c.id} value={c.id}>
              {c.id}
              {c.insured ? ` · ${c.insured}` : ""}
            </option>
          ))}
        </select>
      </label>
      <label className={cell}>
        <span className="label !mb-1 !text-xs">From</span>
        <input type="date" className="input" value={value.date_from} max={value.date_to || undefined} onChange={(e) => set({ date_from: e.target.value })} />
      </label>
      <label className={cell}>
        <span className="label !mb-1 !text-xs">To</span>
        <input type="date" className="input" value={value.date_to} min={value.date_from || undefined} onChange={(e) => set({ date_to: e.target.value })} />
      </label>
      <label className={cell}>
        <span className="label !mb-1 !text-xs">Stage</span>
        <select className="input" value={value.stage} onChange={(e) => set({ stage: e.target.value })}>
          <option value="">All stages</option>
          {facets?.stages.map((s) => (
            <option key={s.key} value={s.key}>
              {s.label}
            </option>
          ))}
        </select>
      </label>
      <label className={cell}>
        <span className="label !mb-1 !text-xs">Event type</span>
        <select className="input" value={value.action} onChange={(e) => set({ action: e.target.value })}>
          <option value="">All events</option>
          {actionGroups.map((g) => (
            <optgroup key={g} label={titleCase(g)}>
              <option value={`${g}.`}>All {g} events</option>
              {facets?.actions
                .filter((a) => a.split(".")[0] === g)
                .map((a) => (
                  <option key={a} value={a}>
                    {a}
                  </option>
                ))}
            </optgroup>
          ))}
        </select>
      </label>
      <label className={cell}>
        <span className="label !mb-1 !text-xs">Actor</span>
        <select className="input" value={value.actor} onChange={(e) => set({ actor: e.target.value })}>
          <option value="">Anyone</option>
          {facets?.actors.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
      </label>
      <label className={cell}>
        <span className="label !mb-1 !text-xs">Status</span>
        <select className="input" value={value.status} onChange={(e) => set({ status: e.target.value })}>
          <option value="">Any status</option>
          {facets?.statuses.map((s) => (
            <option key={s} value={s}>
              {titleCase(s)}
            </option>
          ))}
        </select>
      </label>
      {active && (
        <Button variant="ghost" size="sm" onClick={() => onChange(EMPTY_FILTERS)}>
          <X className="size-4" /> Clear
        </Button>
      )}
    </div>
  );
}
