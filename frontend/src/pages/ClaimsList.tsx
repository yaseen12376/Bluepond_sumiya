import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowDownUp, FilePlus, Search, TriangleExclamationPoint as TriangleAlert, X } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { ClaimCard } from "../types";
import { ClaimTable, STAGE_LABEL } from "../components/ClaimTable";
import { Button, Card, cx, ErrorBox, PageHeader, Skeleton, STATUS_TONE, TONE_HEX } from "../components/ui";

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
          {stage && (
            <span className="anim-pop inline-flex items-center gap-1 rounded-lg bg-brand-50 py-1.5 pr-1.5 pl-3 text-sm font-medium text-brand-800 ring-1 ring-brand-200">
              Stage: {STAGE_LABEL[stage] ?? stage}
              <button type="button" aria-label="Clear stage filter" onClick={() => set({ stage: null })} className="rounded p-0.5 hover:bg-brand-100">
                <X className="size-3.5" />
              </button>
            </span>
          )}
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
        </div>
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
        {all.isPending ? (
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
        {all.data && rows.length > 0 && (
          <div className="border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">
            Showing {rows.length} of {total} claims
          </div>
        )}
      </Card>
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
