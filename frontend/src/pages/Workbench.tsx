import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { Archive, ChevronDown, ChevronLeft, ChevronRight, CircleCheck, CircleX, Inbox, Layers, Plus, Search, TriangleAlert, X } from "lucide-react";
import { useAuth } from "../auth";
import { setListHref, setWorkList } from "../navstate";
import { STEPS, stageLabel } from "../stages";
import { titleCase } from "../format";
import { useRetry, useWorkbench, WB_PAGE, WB_SIZES } from "../queries/workbench";
import { FILTER_KEYS, type AuditKey, type QueueKey } from "../types/workbench";
import { AllClaimsTable, WorkbenchTable } from "../components/WorkbenchTable";
import { Button, cx, Empty, ErrorBox, errText, Figure, Figures, PageHeader, Skeleton, toast } from "../components/ui";
import ClaimsList from "./ClaimsList";

/** Claims Workbench in the client's "Claim Audit System" prototype (7 Dec 2026), in our look: every claim by audit status
 *  (All / Valid / Invalid / Failed Claims), one filter row (search, Business Segment, Audit Stage, Date of Loss, Clear
 *  Filters), the claims in the prototype's columns, and "Rows per page". The PRD's work queues (Needs review,
 *  Proceeding, Ineligible / hold, Processing issues, My queue) stay one click away above the table. Filters are URL
 *  params, so a dashboard figure drills through to exactly the claims behind it. `?removed=1` is the removed claims. */

const QUEUES: QueueKey[] = ["all", "needs_review", "proceeding", "ineligible_hold", "processing_issues", "my_queue"];
const LABEL: Record<QueueKey, string> = {
  all: "All Claims",
  needs_review: "Needs review",
  proceeding: "Proceeding",
  ineligible_hold: "Ineligible / hold",
  processing_issues: "Processing issues",
  my_queue: "My queue",
};
const LEAD: Record<QueueKey, string> = {
  all: "Every claim across the audit, closed ones included.",
  needs_review: "Claims where a reviewer decision, missing document or low-confidence read is holding things up.",
  proceeding: "Eligible claims with nothing open. They can move on to the Adjuster Report.",
  ineligible_hold: "A rule candidate for ineligibility or an authorised hold. Nothing is final until a person confirms it.",
  processing_issues: "A document or step failed technically. This is not a coverage decision: retry it or open the claim.",
  my_queue: "Claims assigned to you.",
};

type Tile = { key: AuditKey | "all"; label: string; icon: ReactNode; sub: string };
const TILES: Tile[] = [
  { key: "all", label: "All Claims", icon: <Layers className="size-4 text-accent" aria-hidden />, sub: "Every claim in the audit" },
  { key: "valid", label: "Valid Claims", icon: <CircleCheck className="size-4 text-ok" aria-hidden />, sub: "Nothing open" },
  { key: "invalid", label: "Invalid Claims", icon: <CircleX className="size-4 text-danger" aria-hidden />, sub: "Flagged findings open" },
  { key: "failed", label: "Failed Claims", icon: <TriangleAlert className="size-4 text-warn" aria-hidden />, sub: "Could not be processed" },
];

// filters with a control of their own; the rest (from a dashboard drill) show as removable chips
const OWN = new Set(["q", "segment", "step", "dol_from", "dol_to", "audit", "sort"]);

function chipText(k: string, v: string): string {
  if (k === "category") return `Category: ${titleCase(v)}`;
  if (k === "adjuster") return `Adjuster: ${v === "unassigned" ? "Unassigned" : titleCase(v)}`;
  if (k === "month") return `Received ${v}`;
  if (k === "from") return `Received from ${v}`;
  if (k === "to") return `Received up to ${v}`;
  if (k === "stage") return `Stage: ${stageLabel(v)}`;
  if (k === "loss_type") return `Loss: ${titleCase(v)}`;
  if (k === "reopened") return "Reopened";
  return `"${v}"`;
}

/** A filter field in the reference's style: a small label over its value, in one quiet box. */
function FilterBox({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div className={cx("relative min-w-0 rounded-[10px] bg-surface px-3 pt-1.5 pb-1 shadow-[var(--shadow-btn2)] focus-within:shadow-[var(--focus)]", className)}>
      <div className="text-[11px] font-medium text-fg-3">{label}</div>
      {children}
    </div>
  );
}

/** A select drawn by us, not the browser (5 Dec: in the dark theme the native box looked out of place). */
function Choice({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: ReactNode }) {
  return (
    <FilterBox label={label}>
      <ChevronDown aria-hidden className="pointer-events-none absolute right-3 bottom-[9px] size-4 text-fg-3" />
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-6 w-full cursor-pointer appearance-none bg-transparent pr-6 text-[13.5px] text-fg outline-none"
        aria-label={label}
      >
        {children}
      </select>
    </FilterBox>
  );
}

/** Page numbers: the first, the last, and the two either side of the current one. */
function pageList(page: number, pages: number): (number | "…")[] {
  const keep = new Set([1, pages, page - 1, page, page + 1].filter((n) => n >= 1 && n <= pages));
  const out: (number | "…")[] = [];
  [...keep].sort((a, b) => a - b).forEach((n, i, all) => {
    if (i && n - all[i - 1] > 1) out.push("…");
    out.push(n);
  });
  return out;
}

export default function Workbench() {
  const [params, setParams] = useSearchParams();
  if (params.get("view") === "all" || params.get("removed") === "1") return <ClaimsList />;
  return <Queues params={params} setParams={setParams} />;
}

function Queues({ params, setParams }: { params: URLSearchParams; setParams: ReturnType<typeof useSearchParams>[1] }) {
  const nav = useNavigate();
  const { can } = useAuth();
  const raw = params.get("queue") as QueueKey | null;
  const queue: QueueKey = raw && QUEUES.includes(raw) ? raw : "all";
  const page = Math.max(1, Number(params.get("page")) || 1);
  const sizeRaw = Number(params.get("size"));
  const size = (WB_SIZES as readonly number[]).includes(sizeRaw) ? sizeRaw : WB_PAGE;
  const filters = useMemo(() => {
    const o: Record<string, string> = {};
    FILTER_KEYS.forEach((k) => {
      const v = params.get(k);
      if (v) o[k] = v;
    });
    return o;
  }, [params]);
  const q = useWorkbench(queue, filters, page, size);
  const retry = useRetry();
  const [text, setText] = useState(filters.q ?? "");

  /** Change filters (a new filter starts again from page 1). */
  const set = (patch: Record<string, string | null>) => {
    const n = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? n.set(k, v) : n.delete(k)));
    if (!("page" in patch)) n.delete("page");
    setParams(n, { replace: true });
  };
  useEffect(() => setText(filters.q ?? ""), [filters.q]);
  useEffect(() => {
    if (text === (filters.q ?? "")) return;
    const t = window.setTimeout(() => set({ q: text.trim() || null }), 250);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);

  const qs = params.toString();
  useEffect(() => setListHref(qs ? `/workbench?${qs}` : "/workbench"), [qs]);
  const d = q.data;
  useEffect(() => {
    if (d) setWorkList([...new Set(d.rows.map((r) => r.claim_id))], LABEL[queue]);
  }, [d, queue]);

  const chips = Object.entries(filters).filter(([k]) => !OWN.has(k));
  const filtered = Object.keys(filters).some((k) => k !== "sort");
  const pages = d ? Math.max(1, Math.ceil(d.total / size)) : 1;
  const first = (page - 1) * size + 1;
  const audit = queue === "all" ? (filters.audit ?? "all") : null;

  const doRetry = (url: string) =>
    retry.mutate(url, {
      onSuccess: () => toast("Queued again. It will be picked up shortly"),
      onError: (e) => toast(errText(e), "error"),
    });

  return (
    <div className="space-y-5">
      <PageHeader
        title="Claims Workbench"
        sub="View and manage all claims across the audit process"
        actions={
          <>
            <Button variant="secondary" onClick={() => nav("/workbench?removed=1")} title="Claims removed from every list, restorable">
              <Archive className="size-4" /> Removed claims
            </Button>
            {can("claim.create") && (
              <Button onClick={() => nav("/intake")}>
                <Plus className="size-4" /> New Claim
              </Button>
            )}
          </>
        }
      />

      <Figures>
        {TILES.map((t, i) => (
          <Figure
            key={t.key}
            i={i}
            label={
              <span className="inline-flex items-center gap-2">
                {t.icon}
                {t.label}
              </span>
            }
            value={d?.audit_counts?.[t.key] ?? 0}
            sub={t.key === "all" && d?.audit_counts?.processing ? `${d.audit_counts.processing} still processing` : t.sub}
            onClick={() => set({ queue: null, audit: t.key === "all" ? null : t.key })}
            className={cx("relative", audit === t.key && "bg-surface-2 after:absolute after:inset-x-0 after:bottom-0 after:h-[2px] after:bg-fg")}
          />
        ))}
      </Figures>

      <div className="grid gap-2.5 md:grid-cols-2 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1.3fr)_auto] xl:items-stretch">
        <label className="flex min-w-0 items-center gap-2.5 rounded-[10px] bg-surface px-3 shadow-[var(--shadow-btn2)] focus-within:shadow-[var(--focus)] md:col-span-2 xl:col-span-1">
          <span className="sr-only">Search by Claim Number or Insured Name</span>
          <Search className="size-4 shrink-0 text-fg-3" aria-hidden />
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Search by Claim Number or Insured Name"
            className="h-11 w-full min-w-0 bg-transparent text-[13.5px] outline-none placeholder:text-fg-3"
          />
          {text && (
            <button type="button" onClick={() => setText("")} className="text-fg-3 hover:text-fg" title="Clear the search">
              <X className="size-4" aria-hidden />
            </button>
          )}
        </label>
        <Choice label="Business Segment" value={filters.segment ?? ""} onChange={(v) => set({ segment: v || null })}>
          <option value="">All (SMB &amp; MMB)</option>
          <option value="SMB">SMB</option>
          <option value="MMB">MMB</option>
          <option value="none">Not set</option>
        </Choice>
        <Choice label="Audit Stage" value={filters.step ?? ""} onChange={(v) => set({ step: v || null })}>
          <option value="">All Stages</option>
          {STEPS.map((s) => (
            <option key={s.key} value={s.key}>
              {s.label}
            </option>
          ))}
        </Choice>
        <FilterBox label="Date of Loss">
          <div className="flex items-center gap-1.5 text-[13px] text-fg">
            <input
              type="date"
              aria-label="Date of Loss from"
              value={filters.dol_from ?? ""}
              max={filters.dol_to}
              onChange={(e) => set({ dol_from: e.target.value || null })}
              className={cx("date-quiet h-6 w-full min-w-0 bg-transparent outline-none", !filters.dol_from && "text-fg-3")}
            />
            <span aria-hidden className="text-fg-3">
              –
            </span>
            <input
              type="date"
              aria-label="Date of Loss to"
              value={filters.dol_to ?? ""}
              min={filters.dol_from}
              onChange={(e) => set({ dol_to: e.target.value || null })}
              className={cx("date-quiet h-6 w-full min-w-0 bg-transparent outline-none", !filters.dol_to && "text-fg-3")}
            />
          </div>
        </FilterBox>
        <button
          type="button"
          disabled={!filtered}
          onClick={() => {
            setText("");
            setParams(new URLSearchParams(queue === "all" ? {} : { queue }), { replace: true });
          }}
          className={cx(
            "h-11 px-2 text-[13px] font-medium whitespace-nowrap text-accent hover:underline disabled:cursor-default disabled:text-fg-3 disabled:no-underline",
            !filtered && "max-xl:hidden",
          )}
        >
          Clear Filters
        </button>
      </div>

      {chips.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          {chips.map(([k, v]) => (
            <button
              key={k}
              type="button"
              onClick={() => set({ [k]: null })}
              title="Remove this filter"
              className="press inline-flex h-8 items-center gap-1.5 rounded-full bg-accent-soft pr-2 pl-3 text-[12.5px] font-medium text-accent"
            >
              {chipText(k, v)}
              <X className="size-3.5" aria-hidden />
            </button>
          ))}
        </div>
      )}

      <section className="card overflow-hidden">
        <header className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2 px-5 pt-4 pb-3.5">
          <div className="min-w-0">
            <h2 className="text-[14.5px] font-semibold tracking-[-0.01em] text-fg">
              {LABEL[queue]}
              {d && <span className="num ml-2 font-normal text-fg-3">{d.total}</span>}
            </h2>
            <p className="mt-0.5 text-[12px] text-pretty text-fg-3">{LEAD[queue]}</p>
          </div>
          <nav aria-label="Work queues" className="flex flex-wrap items-center gap-1 text-[12.5px]">
            {QUEUES.map((k) => (
              <button
                key={k}
                type="button"
                aria-current={queue === k ? "true" : undefined}
                onClick={() => set({ queue: k === "all" ? null : k, audit: null })}
                className={cx(
                  "rounded-md px-2.5 py-1 font-medium transition-colors",
                  queue === k ? "bg-surface-3 text-fg" : "text-fg-3 hover:bg-surface-2 hover:text-fg",
                )}
              >
                {LABEL[k]}
                {d && k !== "all" && <span className="num ml-1.5 text-fg-3">{d.counts[k]}</span>}
              </button>
            ))}
          </nav>
        </header>
        {q.isPending ? (
          <div className="space-y-2 border-t border-line p-4">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} className="h-11" />
            ))}
          </div>
        ) : !d ? (
          <ErrorBox error={q.error} />
        ) : d.rows.length ? (
          <div className="page-enter border-t border-line sm:border-t-0" key={queue + qs}>
            {queue === "all" ? (
              <AllClaimsTable rows={d.rows} sort={filters.sort} onSort={(s) => set({ sort: s })} onRetry={doRetry} retrying={retry.isPending} />
            ) : (
              <WorkbenchTable rows={d.rows} queue={queue} onRetry={doRetry} retrying={retry.isPending} />
            )}
            <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3 text-[12.5px] text-fg-3">
              <span className="num">
                Showing {first} – {first + d.rows.length - 1} of {d.total} claims
              </span>
              <div className="flex flex-wrap items-center gap-3">
                <label className="flex items-center gap-2">
                  Rows per page:
                  <span className="relative">
                    <select
                      value={size}
                      onChange={(e) => set({ size: Number(e.target.value) === WB_PAGE ? null : e.target.value })}
                      className="num h-8 cursor-pointer appearance-none rounded-lg bg-surface pr-7 pl-2.5 font-medium text-fg shadow-[var(--shadow-btn2)] outline-none focus:shadow-[var(--focus)]"
                    >
                      {WB_SIZES.map((n) => (
                        <option key={n} value={n}>
                          {n}
                        </option>
                      ))}
                    </select>
                    <ChevronDown aria-hidden className="pointer-events-none absolute top-2 right-2 size-4 text-fg-3" />
                  </span>
                </label>
                {pages > 1 && (
                  <nav aria-label="Pages" className="flex items-center gap-1">
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() => set({ page: String(page - 1) })}
                      className="grid size-8 place-items-center rounded-lg text-fg-2 hover:bg-surface-2 disabled:opacity-40"
                      aria-label="Previous page"
                    >
                      <ChevronLeft className="size-4" aria-hidden />
                    </button>
                    {pageList(page, pages).map((p, i) =>
                      p === "…" ? (
                        <span key={`gap-${i}`} className="px-1">
                          …
                        </span>
                      ) : (
                        <button
                          key={p}
                          type="button"
                          aria-current={p === page ? "page" : undefined}
                          onClick={() => set({ page: p === 1 ? null : String(p) })}
                          className={cx(
                            "num grid h-8 min-w-8 place-items-center rounded-lg px-2 font-medium",
                            p === page ? "bg-fg text-surface" : "text-fg-2 hover:bg-surface-2",
                          )}
                        >
                          {p}
                        </button>
                      ),
                    )}
                    <button
                      type="button"
                      disabled={page >= pages}
                      onClick={() => set({ page: String(page + 1) })}
                      className="grid size-8 place-items-center rounded-lg text-fg-2 hover:bg-surface-2 disabled:opacity-40"
                      aria-label="Next page"
                    >
                      <ChevronRight className="size-4" aria-hidden />
                    </button>
                  </nav>
                )}
              </div>
            </footer>
          </div>
        ) : (
          <div className="border-t border-line">
            <Empty icon={<Inbox />} title={filtered ? "No claims match these filters." : "Nothing in this queue"}>
              {filtered ? "Remove a filter to see more." : "New items appear here as claims are processed."}
            </Empty>
          </div>
        )}
      </section>
    </div>
  );
}
