import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArrowDownUp, FilePlus, RotateCcw, Search, TriangleExclamationPoint as TriangleAlert, X } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { ClaimCard, RemovedClaimT } from "../types";
import { dateTime } from "../format";
import { ClaimTable, STAGE_LABEL } from "../components/ClaimTable";
import { Button, Card, cx, Empty, ErrorBox, errText, PageHeader, Pill, Skeleton, STATUS_TONE, toast, TONE_HEX } from "../components/ui";

const STATUS_ORDER = [
  "new",
  "intake_processing",
  "in_review",
  "pending_information",
  "pending_approval",
  "approved",
  "payment_processing",
  "settled",
  "closed",
  "on_hold",
];
const PRIORITY: Record<string, number> = { high: 0, normal: 1, low: 2 };
const SORTS: Record<string, { label: string; fn: (a: ClaimCard, b: ClaimCard) => number }> = {
  updated: { label: "Recently updated", fn: (a, b) => b.updated_at.localeCompare(a.updated_at) },
  attention: {
    label: "Most attention",
    fn: (a, b) => b.open_exceptions * 10 + b.items_to_review - (a.open_exceptions * 10 + a.items_to_review),
  },
  loss: { label: "Loss date (newest)", fn: (a, b) => (b.loss_date ?? "").localeCompare(a.loss_date ?? "") },
  amount: { label: "Claim amount (highest)", fn: (a, b) => Number(b.reported_amount ?? 0) - Number(a.reported_amount ?? 0) },
  priority: { label: "Priority", fn: (a, b) => (PRIORITY[a.priority] ?? 1) - (PRIORITY[b.priority] ?? 1) },
};

export default function ClaimsList() {
  const [params, setParams] = useSearchParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const q = params.get("q") ?? "";
  const status = params.get("status") ?? "";
  const attention = params.get("attention") === "1";
  const stage = params.get("stage") ?? "";
  const removedView = params.get("removed") === "1";
  const sort = SORTS[params.get("sort") ?? ""] ? (params.get("sort") as string) : "updated";
  const [text, setText] = useState(q);

  const set = (patch: Record<string, string | null>) => {
    const n = new URLSearchParams(params);
    Object.entries(patch).forEach(([key, v]) => (v ? n.set(key, v) : n.delete(key)));
    setParams(n, { replace: true });
  };
  useEffect(() => setText(q), [q]);
  useEffect(() => {
    if (text === q) return;
    const t = window.setTimeout(() => set({ q: text.trim() || null }), 220);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);

  const all = useQuery({ queryKey: ["claims", "list"], queryFn: () => api.get<ClaimCard[]>("/api/claims"), refetchInterval: 30_000 });
  const removed = useQuery({
    queryKey: ["claims", "removed"],
    queryFn: () => api.get<RemovedClaimT[]>("/api/claims/removed"),
    refetchInterval: 60_000,
  });

  const { base, rows, counts } = useMemo(() => {
    const term = q.trim().toLowerCase();
    const base = (all.data ?? []).filter(
      (c) =>
        !term ||
        [c.id, c.insured_name, c.policy_number, c.property_address, c.loss_type, c.carrier].some((v) => v?.toLowerCase().includes(term)),
    );
    const counts: Record<string, number> = {};
    base.forEach((c) => (counts[c.status] = (counts[c.status] ?? 0) + 1));
    const open = (c: ClaimCard) => c.status !== "settled" && c.status !== "closed";
    const rows = base
      .filter((c) => !status || c.status === status)
      .filter((c) => !attention || (open(c) && (c.open_exceptions > 0 || c.items_to_review > 0)))
      .filter((c) => !stage || (open(c) && (c.current_stage ?? "intake") === stage))
      .sort(SORTS[sort].fn);
    return { base, rows, counts };
  }, [all.data, q, status, attention, stage, sort]);
  const removedRows = useMemo(() => {
    const term = q.trim().toLowerCase();
    return (removed.data ?? []).filter(
      (c) => !term || [c.id, c.insured_name, c.policy_number, c.property_address, c.removed_reason].some((v) => v?.toLowerCase().includes(term)),
    );
  }, [removed.data, q]);
  const removedCount = removed.data?.length ?? 0;

  const statuses = STATUS_ORDER.filter((s) => counts[s] || s === status);
  const total = all.data?.length ?? 0;
  const openCount = (all.data ?? []).filter((c) => c.status !== "settled" && c.status !== "closed").length;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Claim Workbench"
        sub={all.data ? `${total} claims · ${openCount} open` : "Loading claims…"}
        actions={
          can("claim.create") && (
            <Button onClick={() => nav("/intake")}>
              <FilePlus className="size-4" /> New claim
            </Button>
          )
        }
      />
      <Card flush>
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-4 py-3">
          <div className="relative min-w-[220px] flex-1 sm:max-w-sm">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-slate-400" />
            <input
              className="input pr-8 pl-9"
              placeholder="Search claim, insured, policy, address"
              value={text}
              onChange={(e) => setText(e.target.value)}
              aria-label="Search claims"
            />
            {text && (
              <button
                type="button"
                onClick={() => setText("")}
                aria-label="Clear search"
                className="absolute top-1/2 right-2 -translate-y-1/2 rounded p-0.5 text-slate-400 hover:text-slate-700"
              >
                <X className="size-4" />
              </button>
            )}
          </div>
          {!removedView && (
            <button
              type="button"
              aria-pressed={attention}
              onClick={() => set({ attention: attention ? null : "1" })}
              className={cx(
                "press inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium ring-1",
                attention ? "bg-amber-50 text-amber-800 ring-amber-300" : "bg-white text-slate-600 ring-slate-300 hover:bg-slate-50",
              )}
            >
              <TriangleAlert className="size-4" /> Needs attention
            </button>
          )}
          {(removedCount > 0 || removedView) && (
            <button
              type="button"
              aria-pressed={removedView}
              onClick={() => set({ removed: removedView ? null : "1", status: null })}
              title={removedView ? "Back to the workbench" : "Claims taken off the workbench: kept, and restorable"}
              aria-label={removedView ? "Close removed claims" : `Removed claims (${removedCount})`}
              className={cx(
                "press anim-pop inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium ring-1",
                removedView ? "bg-navy-900 text-white ring-navy-900" : "bg-white text-slate-600 ring-slate-300 hover:bg-slate-50",
              )}
            >
              <Archive className="size-4" /> Removed
              <span className={cx("tabular", removedView ? "text-slate-300" : "text-slate-400")}>{removedCount}</span>
              {removedView && <X className="size-3.5 text-slate-300" />}
            </button>
          )}
          {stage && !removedView && (
            <span className="anim-pop inline-flex items-center gap-1 rounded-lg bg-brand-50 py-1.5 pr-1.5 pl-3 text-sm font-medium text-brand-800 ring-1 ring-brand-200">
              Stage: {STAGE_LABEL[stage] ?? stage}
              <button type="button" aria-label="Clear stage filter" onClick={() => set({ stage: null })} className="rounded p-0.5 hover:bg-brand-100">
                <X className="size-3.5" />
              </button>
            </span>
          )}
          {!removedView && (
            <label className="ml-auto inline-flex items-center gap-2 text-sm text-slate-500">
              <ArrowDownUp className="size-4" />
              <select aria-label="Sort claims" className="input !w-auto !py-1.5" value={sort} onChange={(e) => set({ sort: e.target.value === "updated" ? null : e.target.value })}>
                {Object.entries(SORTS).map(([key, s]) => (
                  <option key={key} value={key}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        {!removedView && (
          <div className="flex gap-1.5 overflow-x-auto border-b border-slate-100 px-4 py-2.5 scroll-thin" role="group" aria-label="Filter by status">
            <StatusChip label="All" count={base.length} on={!status} onClick={() => set({ status: null })} />
            {statuses.map((s) => (
              <StatusChip
                key={s}
                label={s.replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase())}
                count={counts[s] ?? 0}
                color={TONE_HEX[STATUS_TONE[s] ?? "slate"]}
                on={status === s}
                onClick={() => set({ status: status === s ? null : s })}
              />
            ))}
          </div>
        )}
        {removedView ? (
          removed.error ? (
            <div className="p-4">
              <ErrorBox error={removed.error} />
            </div>
          ) : (
            <RemovedTable claims={removedRows} loading={removed.isPending} canRestore={can("claim.remove")} />
          )
        ) : all.isPending ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} className="h-10" />
            ))}
          </div>
        ) : all.error ? (
          <div className="p-4">
            <ErrorBox error={all.error} />
          </div>
        ) : (
          <ClaimTable claims={rows} emptyText={total ? "No claims match these filters" : "No claims yet"} />
        )}
        {removedView
          ? removedRows.length > 0 && (
              <div className="border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">
                {removedRows.length} removed {removedRows.length === 1 ? "claim" : "claims"}, kept with their documents and audit trail
              </div>
            )
          : all.data &&
            rows.length > 0 && (
              <div className="border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">
                Showing {rows.length} of {total} claims
              </div>
            )}
      </Card>
    </div>
  );
}

/** The Removed list: claims taken off the workbench, kept with all their data, each with Restore. */
function RemovedTable({ claims, loading, canRestore }: { claims: RemovedClaimT[]; loading: boolean; canRestore: boolean }) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState<string | null>(null);
  const restore = async (id: string) => {
    setBusy(id);
    try {
      await api.post(`/api/claims/${id}/restore`);
      toast(`${id} restored to the workbench`);
      await qc.invalidateQueries({ queryKey: ["claims"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["claim", id] });
    } catch (e) {
      toast(errText(e), "error");
    } finally {
      setBusy(null);
    }
  };
  if (loading)
    return (
      <div className="space-y-2 p-4">
        {Array.from({ length: 3 }, (_, i) => (
          <Skeleton key={i} className="h-10" />
        ))}
      </div>
    );
  if (!claims.length)
    return (
      <Empty icon={<Archive className="size-6" />} title="No removed claims">
        A claim you remove is kept here with its documents and audit trail, and can be restored.
      </Empty>
    );
  return (
    <div className="page-enter overflow-x-auto">
      <table className="tbl">
        <thead>
          <tr>
            <th>Claim</th>
            <th>Status</th>
            <th className="text-right">Documents</th>
            <th>Removed</th>
            <th>Reason</th>
            <th className="w-0" />
          </tr>
        </thead>
        <tbody>
          {claims.map((c) => (
            <tr key={c.id}>
              <td className="whitespace-nowrap">
                <Link to={`/claims/${c.id}`} className="font-display font-semibold text-slate-700 hover:text-brand-700 hover:underline">
                  {c.id}
                </Link>
                <div className="max-w-[260px] truncate text-xs text-slate-500">{c.insured_name ?? "Insured not recorded"}</div>
              </td>
              <td>
                <Pill status={c.status}>{c.status_label}</Pill>
              </td>
              <td className="text-right text-slate-700 tabular">{c.documents}</td>
              <td className="whitespace-nowrap">
                <div className="text-sm text-slate-700 tabular">{dateTime(c.removed_at)}</div>
                <div className="text-xs text-slate-500">{c.removed_by ?? "Unknown"}</div>
              </td>
              <td className="max-w-[320px] min-w-[160px]">
                {c.removed_reason ? (
                  <span className="line-clamp-2 text-sm text-slate-600">{c.removed_reason}</span>
                ) : (
                  <span className="text-sm text-slate-400">No reason given</span>
                )}
              </td>
              <td className="text-right whitespace-nowrap">
                {canRestore && (
                  <Button size="sm" variant="secondary" loading={busy === c.id} disabled={!!busy && busy !== c.id} onClick={() => void restore(c.id)}>
                    {busy !== c.id && <RotateCcw className="size-3.5" />} Restore
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function StatusChip({ label, count, on, onClick, color }: { label: string; count: number; on: boolean; onClick: () => void; color?: string }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={cx(
        "press inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ring-1",
        on ? "bg-navy-900 text-white ring-navy-900" : "bg-white text-slate-600 ring-slate-200 hover:bg-slate-50 hover:text-slate-900",
      )}
    >
      {color && <span className="size-2 rounded-full" style={{ background: color }} />}
      {label}
      <span className={cx("tabular", on ? "text-slate-300" : "text-slate-400")}>{count}</span>
    </button>
  );
}
