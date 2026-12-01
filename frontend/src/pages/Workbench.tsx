import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { FilePlus, Inbox, List, Search, X } from "lucide-react";
import { useAuth } from "../auth";
import { setListHref, setWorkList } from "../navstate";
import { stageLabel } from "../stages";
import { titleCase } from "../format";
import { useRetry, useWorkbench } from "../queries/workbench";
import { FILTER_KEYS, type QueueKey } from "../types/workbench";
import { WorkbenchTable } from "../components/WorkbenchTable";
import { Button, Card, Empty, ErrorBox, errText, PageHeader, Skeleton, Tabs, toast, type TabDef } from "../components/ui";
import ClaimsList from "./ClaimsList";

/** Workbench (PRD v2.1 §6): Proceeding, Needs Review, Ineligible / Hold, Processing Issues and My Queue. Filters are URL
 *  params, so a Leadership metric drills through to exactly the claims behind it. `?view=all` is the full claims list
 *  (search, removed claims, restore). */

const QUEUES: QueueKey[] = ["needs_review", "proceeding", "ineligible_hold", "processing_issues", "my_queue", "all"];
const LABEL: Record<QueueKey, string> = {
  needs_review: "Needs Review",
  proceeding: "Proceeding",
  ineligible_hold: "Ineligible / Hold",
  processing_issues: "Processing Issues",
  my_queue: "My Queue",
  all: "All open",
};
const LEAD: Record<QueueKey, string> = {
  needs_review: "Claims where a reviewer decision, missing document or low-confidence read is holding things up.",
  proceeding: "Eligible claims with nothing open. They can move on to Adjuster Findings.",
  ineligible_hold: "A rule candidate for ineligibility or an authorised hold. Nothing is final until a person confirms it.",
  processing_issues: "A document or step failed technically. This is not a coverage decision: retry it or open the claim.",
  my_queue: "Claims assigned to you.",
  all: "Every claim that is not settled or closed.",
};

function chipText(k: string, v: string): string {
  if (k === "category") return `Category: ${titleCase(v)}`;
  if (k === "adjuster") return `Adjuster: ${v === "unassigned" ? "Unassigned" : titleCase(v)}`;
  if (k === "month") return `Received ${v}`;
  if (k === "stage") return `Stage: ${stageLabel(v)}`;
  if (k === "loss_type") return `Loss: ${titleCase(v)}`;
  if (k === "reopened") return "Reopened";
  return `"${v}"`;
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
  const queue: QueueKey = raw && QUEUES.includes(raw) ? raw : "needs_review";
  const filters = useMemo(() => {
    const o: Record<string, string> = {};
    FILTER_KEYS.forEach((k) => {
      const v = params.get(k);
      if (v) o[k] = v;
    });
    return o;
  }, [params]);
  const q = useWorkbench(queue, filters);
  const retry = useRetry();
  const [text, setText] = useState(filters.q ?? "");

  const set = (patch: Record<string, string | null>) => {
    const n = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? n.set(k, v) : n.delete(k)));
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

  const tabs: TabDef<QueueKey>[] = QUEUES.map((k) => ({
    key: k,
    label: LABEL[k],
    count: d?.counts[k],
    tone: k === "processing_issues" && d?.counts[k] ? "red" : k === "needs_review" && d?.counts[k] ? "amber" : undefined,
  }));
  const chips = Object.entries(filters).filter(([k]) => k !== "q");

  const doRetry = (url: string) =>
    retry.mutate(url, {
      onSuccess: () => toast("Queued again. It will be picked up shortly"),
      onError: (e) => toast(errText(e), "error"),
    });

  return (
    <div className="space-y-4">
      <PageHeader
        title="Workbench"
        sub={LEAD[queue]}
        actions={
          <>
            <Button variant="secondary" onClick={() => nav("/workbench?view=all")}>
              <List className="size-4" /> All claims
            </Button>
            {can("claim.create") && (
              <Button onClick={() => nav("/intake")}>
                <FilePlus className="size-4" /> New claim
              </Button>
            )}
          </>
        }
      />
      <Tabs tabs={tabs} value={queue} onChange={(k) => set({ queue: k })} variant="underline" />
      <div className="flex flex-wrap items-center gap-2">
        <label className="relative min-w-[200px] flex-1 sm:max-w-xs">
          <span className="sr-only">Search the queue</span>
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-fg-3" aria-hidden />
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Claim, insured, policy"
            className="h-9 w-full rounded-lg bg-surface pr-3 pl-8 text-sm shadow-[var(--shadow-btn2)] outline-none focus-visible:outline-2 focus-visible:outline-accent"
          />
        </label>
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
        {chips.length > 1 && (
          <button type="button" className="link text-[12px]" onClick={() => setParams(new URLSearchParams({ queue }), { replace: true })}>
            Clear filters
          </button>
        )}
      </div>
      <Card flush>
        {q.isPending ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 5 }, (_, i) => (
              <Skeleton key={i} className="h-11" />
            ))}
          </div>
        ) : !d ? (
          <ErrorBox error={q.error} />
        ) : d.rows.length ? (
          <div className="page-enter" key={queue + qs}>
            <WorkbenchTable rows={d.rows} queue={queue} onRetry={doRetry} retrying={retry.isPending} />
            {d.total > d.rows.length && <div className="border-t border-line px-4 py-2.5 text-[12px] text-fg-3">Showing {d.rows.length} of {d.total}. Narrow it with a filter.</div>}
          </div>
        ) : (
          <Empty icon={<Inbox />} title={chips.length || filters.q ? "No claims match these filters" : "Nothing in this queue"}>
            {chips.length || filters.q ? "Remove a filter to see more." : "New items appear here as claims are processed."}
          </Empty>
        )}
      </Card>
    </div>
  );
}
