import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArrowDownUp, FilePlus, RotateCcw, Search, Trash, X } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { ClaimCard, RemovedClaimT } from "../types";
import { dateTime, titleCase } from "../format";
import { ClaimTable, isOpenClaim, needsOf } from "../components/ClaimTable";
import { stageLabel } from "../stages";
import { DeleteClaimModal } from "../components/DeleteClaim";
import { setListHref, setWorkList } from "../navstate";
import { Button, Card, cx, Empty, ErrorBox, errText, PageHeader, Pill, Skeleton, toast } from "../components/ui";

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
/** The sort as the claim pager names the list ("Needs you · by amount"). */
const SORT_SHORT: Record<string, string> = { attention: "attention", loss: "loss date", amount: "amount", priority: "priority" };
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

  const { rows, counts, openN } = useMemo(() => {
    const term = q.trim().toLowerCase();
    const base = (all.data ?? []).filter(
      (c) =>
        !term ||
        [c.id, c.insured_name, c.policy_number, c.property_address, c.loss_type, c.carrier].some((v) => v?.toLowerCase().includes(term)),
    );
    const counts: Record<string, number> = {};
    base.forEach((c) => (counts[c.status] = (counts[c.status] ?? 0) + 1));
    const rows = base
      .filter((c) => !status || (status === "open" ? isOpenClaim(c) : c.status === status))
      .filter((c) => !attention || needsOf(c))
      .filter((c) => !stage || (isOpenClaim(c) && (c.current_stage ?? "intake") === stage))
      .sort(SORTS[sort].fn);
    return { rows, counts, openN: base.filter(isOpenClaim).length };
  }, [all.data, q, status, attention, stage, sort]);
  const removedRows = useMemo(() => {
    const term = q.trim().toLowerCase();
    return (removed.data ?? []).filter(
      (c) => !term || [c.id, c.insured_name, c.policy_number, c.property_address, c.removed_reason].some((v) => v?.toLowerCase().includes(term)),
    );
  }, [removed.data, q]);
  const removedCount = removed.data?.length ?? 0;

  // "Claims" (sidebar, breadcrumb, G then C) comes back to this list as it is now, and a claim opened from it steps
  // through these rows in this order (‹ 3 of 7 ›, J and K)
  const listName =
    [attention && "Needs you", status && (status === "open" ? "Open" : titleCase(status)), stage && (stageLabel(stage)), q && `“${q}”`]
      .filter(Boolean)
      .join(" · ") || "All claims";
  const listLabel = sort === "updated" ? listName : `${listName} · by ${SORT_SHORT[sort] ?? sort}`;
  const qs = params.toString();
  useEffect(() => {
    if (!removedView) setListHref(qs ? `/workbench?${qs}` : "/workbench");
  }, [qs, removedView]);
  useEffect(() => {
    if (!removedView && all.data) setWorkList(rows.map((r) => r.id), listLabel);
  }, [rows, listLabel, removedView, all.data]);

  const statuses = STATUS_ORDER.filter((s) => counts[s] || s === status);
  const total = all.data?.length ?? 0;
  const openCount = (all.data ?? []).filter(isOpenClaim).length;
  const waiting = (all.data ?? []).filter((c) => needsOf(c)).length;
  const filtered = !!(status || attention || stage || q);

  return (
    <div className="space-y-5">
      <PageHeader
        title={removedView ? "Removed claims" : "Workbench"}
        sub={
          removedView
            ? "Taken off the list, kept with their documents and audit trail, and restorable"
            : all.data
              ? `${openCount} open · ${total} in all`
              : "Loading claims…"
        }
        actions={
          can("claim.create") &&
          !removedView && (
            <Button onClick={() => nav("/intake")}>
              <FilePlus className="size-4" /> New claim
            </Button>
          )
        }
      />
      <Card flush>
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
          <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-3" aria-hidden />
            <input
              className="input !py-1.5 pr-8 pl-9"
              placeholder="Search claims"
              title="Claim number, insured, policy, address, carrier or loss type"
              value={text}
              onChange={(e) => setText(e.target.value)}
              aria-label="Search claims"
            />
            {text && (
              <button
                type="button"
                onClick={() => setText("")}
                aria-label="Clear search"
                className="absolute top-1/2 right-2 -translate-y-1/2 rounded p-0.5 text-fg-3 hover:text-fg"
              >
                <X className="size-4" />
              </button>
            )}
          </div>
          {!removedView && (
            <>
              <select
                aria-label="Filter by status"
                className="input !w-auto !py-1.5"
                value={status}
                onChange={(e) => set({ status: e.target.value || null })}
              >
                <option value="">All claims ({counts ? Object.values(counts).reduce((a, b) => a + b, 0) : 0})</option>
                <option value="open">Open ({openN})</option>
                {statuses.map((s) => (
                  <option key={s} value={s}>
                    {titleCase(s)} ({counts[s] ?? 0})
                  </option>
                ))}
              </select>
              <button
                type="button"
                aria-pressed={attention}
                onClick={() => set({ attention: attention ? null : "1" })}
                title="Open claims with exceptions or AI items for a person to check"
                className={cx(
                  "press inline-flex h-[34px] items-center gap-1.5 rounded-lg px-3 text-[13px] font-medium ring-1 ring-inset transition-colors",
                  attention ? "bg-warn-soft text-warn ring-warn/30" : "bg-surface text-fg-2 ring-line hover:bg-surface-3 hover:text-fg",
                )}
              >
                <span aria-hidden className={cx("size-2 rounded-full", attention ? "bg-warn" : "bg-warn/70")} />
                Needs you
                <span className={cx("tabular", attention ? "text-warn" : "text-fg-3")}>{waiting}</span>
              </button>
            </>
          )}
          {stage && !removedView && (
            <span className="anim-pop inline-flex h-[34px] items-center gap-1 rounded-lg bg-accent-soft pr-1.5 pl-3 text-[13px] font-medium text-accent">
              {stageLabel(stage)}
              <button type="button" aria-label="Clear the stage filter" onClick={() => set({ stage: null })} className="rounded p-0.5 hover:bg-surface/60">
                <X className="size-3.5" />
              </button>
            </span>
          )}
          <div className="ml-auto flex items-center gap-2">
            {(removedCount > 0 || removedView) && (
              <button
                type="button"
                aria-pressed={removedView}
                onClick={() => set({ removed: removedView ? null : "1", status: null, attention: null, stage: null })}
                title={removedView ? "Back to the claims" : "Claims taken off the list: kept, and restorable"}
                className={cx(
                  "press inline-flex h-[34px] items-center gap-1.5 rounded-lg px-3 text-[13px] font-medium ring-1 ring-inset transition-colors",
                  removedView ? "bg-fg text-canvas ring-fg" : "bg-surface text-fg-2 ring-line hover:bg-surface-3 hover:text-fg",
                )}
              >
                <Archive className="size-4" aria-hidden /> Removed
                <span className={cx("tabular", removedView ? "opacity-70" : "text-fg-3")}>{removedCount}</span>
                {removedView && <X className="size-3.5 opacity-70" aria-hidden />}
              </button>
            )}
            {!removedView && (
              <label className="inline-flex items-center gap-1.5 text-fg-3">
                <ArrowDownUp className="size-4" aria-hidden />
                <select
                  aria-label="Sort claims"
                  className="input !w-auto !py-1.5"
                  value={sort}
                  onChange={(e) => set({ sort: e.target.value === "updated" ? null : e.target.value })}
                >
                  {Object.entries(SORTS).map(([key, s]) => (
                    <option key={key} value={key}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
        </div>
        {removedView ? (
          removed.error ? (
            <div className="p-4">
              <ErrorBox error={removed.error} />
            </div>
          ) : (
            <RemovedTable claims={removedRows} loading={removed.isPending} canRestore={can("claim.remove")} canDelete={can("claim.purge")} />
          )
        ) : all.isPending ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} className="h-11" />
            ))}
          </div>
        ) : all.error ? (
          <div className="p-4">
            <ErrorBox error={all.error} />
          </div>
        ) : (
          <ClaimTable claims={rows} emptyText={total ? "No claims match these filters" : "No claims yet"} />
        )}
        {!removedView && all.data && rows.length > 0 && filtered && (
          <div className="flex items-center justify-between gap-3 border-t border-line px-4 py-2.5 text-[12px] text-fg-3">
            <span>
              Showing {rows.length} of {total} claims
            </span>
            <button
              type="button"
              className="link text-[12px]"
              onClick={() => {
                setText("");
                set({ q: null, status: null, attention: null, stage: null });
              }}
            >
              Clear filters
            </button>
          </div>
        )}
      </Card>
    </div>
  );
}

/** The Removed list: claims taken off the workbench, kept with all their data, each with Restore. */
function RemovedTable({
  claims,
  loading,
  canRestore,
  canDelete,
}: {
  claims: RemovedClaimT[];
  loading: boolean;
  canRestore: boolean;
  canDelete: boolean;
}) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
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
                <Link to={`/claims/${c.id}`} className="mono-id font-medium text-fg hover:text-accent hover:underline">
                  {c.id}
                </Link>
                <div className="max-w-[260px] truncate text-xs text-fg-3">{c.insured_name ?? "Insured not recorded"}</div>
              </td>
              <td>
                <Pill status={c.status}>{c.status_label}</Pill>
              </td>
              <td className="text-right text-fg-2 tabular">{c.documents}</td>
              <td className="whitespace-nowrap">
                <div className="text-sm text-fg-2 tabular">{dateTime(c.removed_at)}</div>
                <div className="text-xs text-fg-3">{c.removed_by ?? "Unknown"}</div>
              </td>
              <td className="max-w-[320px] min-w-[160px]">
                {c.removed_reason ? (
                  <span className="line-clamp-2 text-sm text-fg-2">{c.removed_reason}</span>
                ) : (
                  <span className="text-sm text-fg-3">No reason given</span>
                )}
              </td>
              <td className="text-right whitespace-nowrap">
                <div className="inline-flex items-center gap-1.5">
                  {canRestore && (
                    <Button size="sm" variant="secondary" loading={busy === c.id} disabled={!!busy && busy !== c.id} onClick={() => void restore(c.id)}>
                      {busy !== c.id && <RotateCcw className="size-3.5" />} Restore
                    </Button>
                  )}
                  {canDelete && (
                    <Button size="sm" variant="ghost" className="text-danger hover:bg-danger-soft hover:text-danger" disabled={!!busy} onClick={() => setDeleting(c.id)}>
                      <Trash className="size-3.5" /> Delete
                    </Button>
                  )}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <DeleteClaimModal claimId={deleting ?? ""} open={!!deleting} onClose={() => setDeleting(null)} />
    </div>
  );
}
