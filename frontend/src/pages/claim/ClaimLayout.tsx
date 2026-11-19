import { Suspense, useState, type ReactNode } from "react";
import { Link, Outlet, useLocation, useNavigate, useOutletContext, useParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArrowLeft, ArrowRight, ChevronDown, ChevronRight, CloudUpload, FileSearch, Info, Lock, RotateCcw, Send, Sparkles, Trash } from "lucide-react";
import { api, ApiError } from "../../api";
import { useAuth } from "../../auth";
import { useDocs, useRefreshClaim, useUpload } from "../../hooks";
import type { ClaimDetail, InsightCardT, InsightSummaryT } from "../../types";
import { date, money, STAGE_ROUTES } from "../../format";
import { EvidenceProvider, SourceButton } from "../../components/Evidence";
import { JOB_LABEL, JobsBanner, useJobs } from "../../components/jobs";
import { StageTracker } from "../../components/StageTracker";
import { LossType, STAGE_LABEL } from "../../components/ClaimTable";
import { Dropzone } from "../../components/Dropzone";
import { OriginChip } from "../../components/review";
import { vars } from "../../components/motion";
import {
  btnClass,
  Button,
  cx,
  Drawer,
  Empty,
  ErrorBoundary,
  ErrorBox,
  errText,
  IconButton,
  Modal,
  Notice,
  Pill,
  ReasonModal,
  Skeleton,
  Spinner,
  STATUS_TONE,
  Tabs,
  toast,
  TONE_HEX,
  Loading,
} from "../../components/ui";

export type ClaimCtx = { claim: ClaimDetail };
/** The claim loaded by ClaimLayout, for its child routes. */
export function useClaim(): ClaimDetail {
  return useOutletContext<ClaimCtx>().claim;
}

type TabKey = "overview" | "documents" | "photos" | "descriptions" | "stage";

function Meta({ label, children }: { label: string; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="text-slate-500">{label}</span>
      <span className="font-medium text-slate-800">{children}</span>
    </span>
  );
}

function ClaimSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true">
      <Skeleton className="h-5 w-48" />
      <Skeleton className="h-36" />
      <Skeleton className="h-24" />
      <div className="grid gap-5 *:min-w-0 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Skeleton className="h-80" />
        <Skeleton className="h-80" />
      </div>
    </div>
  );
}

// the Bottom line is written by a job of its own (services/insights.py); the jobs banner names it
JOB_LABEL.bottom_line ??= "Writing the insights summary";

/** The 2-3 sentence summary over the cards: the local model's once it passes the numbers check, a template until then. */
function BottomLine({ summary }: { summary?: InsightSummaryT }) {
  if (!summary) return <Skeleton className="h-24 rounded-2xl" />;
  const b = summary.bottom_line;
  return (
    <section
      aria-label="Bottom line"
      className="reveal rounded-2xl p-px shadow-sm"
      style={{ background: "linear-gradient(135deg, rgb(139 92 246 / 0.45), rgb(37 99 235 / 0.3) 55%, rgb(14 165 233 / 0.35))" }}
    >
      <div className="rounded-[15px] bg-gradient-to-br from-white to-violet-50/60 px-4 py-3.5">
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          <h4 className="flex items-center gap-1.5 font-display text-sm font-semibold text-ink">
            <Sparkles className="size-4 text-violet-600" /> Bottom line
          </h4>
          <span className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
            {b.source === "ai" ? (
              <>
                <OriginChip origin="ai" /> {b.model ?? "Local model"}, from the cards below
              </>
            ) : b.pending ? (
              <>
                <span className="live-dot text-violet-500" />
                {b.job === "running" ? "The local model is writing it" : "Queued for the local model"}
              </>
            ) : (
              "From the cards below"
            )}
          </span>
        </div>
        <p className="mt-2 text-[13.5px] leading-relaxed text-slate-700" aria-live="polite">
          {b.text}
        </p>
      </div>
    </section>
  );
}

function InsightCard({ c, i, claimId, onClose }: { c: InsightCardT; i: number; claimId: string; onClose: () => void }) {
  const to =
    c.page === "photos"
      ? `/claims/${claimId}/photos${c.refs[0] ? `?photo=${c.refs[0].document_id}` : ""}`
      : `/claims/${claimId}/${STAGE_ROUTES[c.stage] ?? ""}`;
  return (
    <li
      className="reveal group relative overflow-hidden rounded-xl bg-white p-3.5 pl-[18px] ring-1 ring-slate-200 transition-[box-shadow,transform] duration-200 hover:-translate-y-px hover:shadow-md hover:ring-slate-300"
      style={vars({ "--i": i })}
    >
      <span aria-hidden className="anim-grow-y absolute inset-y-0 left-0 w-1" style={{ background: TONE_HEX[STATUS_TONE[c.severity] ?? "slate"] }} />
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-[11px] text-slate-500">
            <Pill status={c.severity} />
            <span>{STAGE_LABEL[c.stage] ?? c.stage}</span>
            {c.count > 1 && <span className="tabular">· {c.count} items</span>}
          </div>
          <h5 className="mt-1.5 text-sm leading-snug font-semibold text-ink">{c.headline}</h5>
        </div>
        {c.amount && (
          <div className="shrink-0 text-right">
            <div className="num text-sm font-semibold text-ink">{money(c.amount, true)}</div>
            <div className="text-[10.5px] text-slate-500">{c.amount_label}</div>
          </div>
        )}
      </div>
      <p className="mt-1.5 text-xs leading-relaxed break-words text-slate-600">{c.evidence}</p>
      <p className="mt-2 flex items-start gap-1.5 text-xs font-medium text-slate-700">
        <ArrowRight className="mt-px size-3.5 shrink-0 text-brand-600 transition-transform duration-200 group-hover:translate-x-0.5" />
        {c.next_step}
      </p>
      <div className="mt-2.5 flex flex-wrap items-center gap-2">
        <SourceButton refs={c.refs} title={c.headline} />
        <Link to={to} onClick={onClose} className="link text-xs">
          {c.page === "photos" ? "Open photos" : "Open stage"}
        </Link>
        <span className="ml-auto">
          <OriginChip origin={c.origin} />
        </span>
      </div>
    </li>
  );
}

function InsightsDrawer({
  open,
  onClose,
  claimId,
  cards,
  summary,
}: {
  open: boolean;
  onClose: () => void;
  claimId: string;
  cards: InsightCardT[];
  summary?: InsightSummaryT;
}) {
  const [all, setAll] = useState(false);
  const top = cards.filter((c) => c.top);
  const more = cards.length - top.length;
  const shown = all ? cards : top;
  const raw = summary?.raw ?? 0;
  return (
    <Drawer
      open={open}
      onClose={onClose}
      width="max-w-lg"
      title={
        <span className="flex items-center gap-2">
          <Sparkles className="size-4 text-violet-600" /> AI Insights
        </span>
      }
      subtitle={
        // wraps on a phone instead of the drawer's usual one-line ellipsis: the ranking basis is part of the message
        <span className="whitespace-normal">
          {cards.length
            ? `${cards.length} group${cards.length === 1 ? "" : "s"}${raw > cards.length ? ` from ${raw} open items` : ""}, ranked by severity and money at stake`
            : "Nothing open right now"}
        </span>
      }
    >
      <div className="space-y-5 p-5">
        {cards.length > 0 && <BottomLine summary={summary} />}
        <Notice tone="info">Insights are prompts for review. Rules check, people decide. Nothing here changes the claim on its own.</Notice>
        {!cards.length && (
          <Empty icon={<Sparkles className="size-6" />} title="Nothing open">
            No open findings or notable photo observations on this claim right now.
          </Empty>
        )}
        {cards.length > 0 && (
          <ol className="space-y-2.5" aria-label="Insights, most important first">
            {shown.map((c, i) => (
              <InsightCard key={c.id} c={c} i={i} claimId={claimId} onClose={onClose} />
            ))}
          </ol>
        )}
        {more > 0 && (
          <button
            type="button"
            onClick={() => setAll((v) => !v)}
            aria-expanded={all}
            className="press flex w-full items-center justify-center gap-1.5 rounded-xl border border-dashed border-slate-300 py-2 text-xs font-medium text-slate-600 hover:border-slate-400 hover:bg-slate-50 hover:text-slate-800"
          >
            {all ? "Show the top ones only" : `${more} more`}
            <ChevronDown className={cx("size-3.5 transition-transform duration-200", all && "rotate-180")} />
          </button>
        )}
        {!!summary?.notes.length && cards.length > 0 && (
          <ul className="space-y-1.5 border-t border-slate-100 pt-4 text-[11.5px] leading-relaxed text-slate-500">
            {summary.notes.map((n) => (
              <li key={n} className="flex items-start gap-1.5">
                <Info className="mt-0.5 size-3.5 shrink-0 text-slate-400" /> {n}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Drawer>
  );
}

function UploadModal({ open, onClose, claimId }: { open: boolean; onClose: () => void; claimId: string }) {
  const up = useUpload(claimId);
  return (
    <Modal open={open} onClose={() => !up.isPending && onClose()} title="Upload documents" icon={<CloudUpload className="size-4 text-brand-600" />}>
      <Dropzone onFiles={(f) => up.mutate(f, { onSuccess: onClose })} disabled={up.isPending} />
      {up.isPending && (
        <div className="mt-3 flex items-center gap-2 text-sm text-slate-600">
          <Spinner /> Uploading and queuing for the local read…
        </div>
      )}
      <p className="mt-3 text-xs text-slate-500">
        A file identical to one already on the claim is recorded, but not read twice.
      </p>
    </Modal>
  );
}

/** A removed claim's address (the API answers 410): what removal kept, and Restore for the roles that may. */
function RemovedClaim({ id, canRestore }: { id: string; canRestore: boolean }) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const restore = async () => {
    setBusy(true);
    try {
      await api.post(`/api/claims/${id}/restore`);
      toast(`${id} restored`);
      void qc.invalidateQueries({ queryKey: ["claims"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      await qc.invalidateQueries({ queryKey: ["claim", id] });
    } catch (e) {
      toast(errText(e), "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Empty
      icon={<Archive className="size-6" />}
      title={`${id} was removed`}
      action={
        <div className="flex flex-wrap justify-center gap-2">
          {canRestore && (
            <Button loading={busy} onClick={() => void restore()}>
              <RotateCcw className="size-4" /> Restore claim
            </Button>
          )}
          <Link to="/claims?removed=1" className={btnClass("secondary")}>
            <ArrowLeft className="size-4" /> Removed claims
          </Link>
        </div>
      }
    >
      It is kept with its documents, AI results and audit trail, and its queued steps are on hold. Restore it to work on it again.
    </Empty>
  );
}

export default function ClaimLayout() {
  const { id = "" } = useParams();
  const loc = useLocation();
  const nav = useNavigate();
  const { can } = useAuth();
  const refresh = useRefreshClaim(id);
  const claim = useQuery({
    queryKey: ["claim", id],
    queryFn: () => api.get<ClaimDetail>(`/api/claims/${id}`),
    refetchInterval: 15_000,
    retry: (n, e) => !(e instanceof ApiError && e.status < 500) && n < 2,
  });
  useJobs(id, true);
  const docs = useDocs(id);
  const insights = useQuery({
    queryKey: ["claim", id, "insights"],
    queryFn: () => api.get<InsightCardT[]>(`/api/claims/${id}/insights`),
    enabled: !!claim.data,
  });
  const [showInsights, setShowInsights] = useState(false);
  // asked for only while the drawer is open: asking queues the local model's Bottom line once per set of facts
  const summary = useQuery({
    queryKey: ["claim", id, "insights", "summary"],
    queryFn: () => api.get<InsightSummaryT>(`/api/claims/${id}/insights/summary`),
    enabled: showInsights && !!claim.data,
    refetchInterval: (q) => (q.state.data?.bottom_line.pending ? 4000 : false),
  });
  const [showUpload, setShowUpload] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const qc = useQueryClient();
  const [showRemove, setShowRemove] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [removeError, setRemoveError] = useState<unknown>(null);

  if (claim.isPending) return <ClaimSkeleton />;
  if (claim.error || !claim.data) {
    if (claim.error instanceof ApiError && claim.error.status === 410) return <RemovedClaim id={id} canRestore={can("claim.remove")} />;
    const missing = claim.error instanceof ApiError && claim.error.status === 404;
    return missing ? (
      <Empty
        icon={<FileSearch className="size-6" />}
        title={`No claim ${id}`}
        action={
          <Link to="/claims" className={btnClass("secondary")}>
            <ArrowLeft className="size-4" /> All claims
          </Link>
        }
      >
        Check the claim number, or find it in the workbench.
      </Empty>
    ) : (
      <ErrorBox error={claim.error} />
    );
  }

  const c = claim.data;
  const base = `/claims/${c.id}`;
  const rest = decodeURIComponent(loc.pathname).slice(base.length).replace(/^\/+|\/+$/g, "");
  const tab: TabKey = !rest ? "overview" : rest.startsWith("documents") ? "documents" : rest.startsWith("photos")
          ? "photos"
          : rest.startsWith("descriptions")
            ? "descriptions"
            : "stage";
  const stageKey = tab === "stage" ? Object.keys(STAGE_ROUTES).find((k) => STAGE_ROUTES[k] === rest) : undefined;
  const crumb = tab === "documents" ? "Documents" : tab === "photos" ? "Photos" : tab === "descriptions" ? "Descriptions" : stageKey ? STAGE_LABEL[stageKey] : null;
  const photoCount = (docs.data ?? []).filter((d) => d.doc_type === "photo").length;
  const openInsights = insights.data?.length ?? 0;
  const canUpload = can("document.upload") && !c.locked;

  const submit = async () => {
    setSubmitting(true);
    try {
      await api.post(`/api/claims/${c.id}/submit`);
      refresh();
      toast(`${c.id} submitted for intake processing`);
    } catch (e) {
      toast(errText(e), "error");
    } finally {
      setSubmitting(false);
    }
  };

  const remove = async (reason: string) => {
    setRemoving(true);
    setRemoveError(null);
    try {
      await api.post(`/api/claims/${c.id}/remove`, { reason });
      setShowRemove(false);
      toast(`${c.id} removed. Restore it from Removed in the claims list.`);
      qc.removeQueries({ queryKey: ["claim", c.id] });
      void qc.invalidateQueries({ queryKey: ["claims"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      nav("/claims");
    } catch (e) {
      setRemoveError(e);
    } finally {
      setRemoving(false);
    }
  };

  return (
    <EvidenceProvider claimId={c.id}>
      <div className="space-y-4">
        <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-sm text-slate-500">
          <Link to="/claims" className="inline-flex items-center gap-1 rounded hover:text-slate-800">
            <ArrowLeft className="size-4" /> Claims
          </Link>
          <ChevronRight className="size-3.5 shrink-0 text-slate-300" />
          <Link to={base} className={cx("rounded", crumb ? "hover:text-slate-800" : "font-medium text-slate-800")} aria-current={crumb ? undefined : "page"}>
            {c.id}
          </Link>
          {crumb && (
            <>
              <ChevronRight className="size-3.5 shrink-0 text-slate-300" />
              <span className="truncate font-medium text-slate-800" aria-current="page">
                {crumb}
              </span>
            </>
          )}
        </nav>

        <header className="card px-5 py-5 sm:px-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className="font-display text-[30px] leading-none font-semibold tracking-[-0.02em] text-ink">{c.id}</h1>
                <Pill status={c.status} dot>
                  {c.status_label}
                </Pill>
                {c.priority === "high" && <Pill tone="red">High priority</Pill>}
                {c.locked && (
                  <Pill tone="slate">
                    <Lock className="size-3" /> Locked
                  </Pill>
                )}
              </div>
              <div className="mt-2 truncate text-base font-medium text-slate-700">{c.insured_name ?? "Insured not recorded"}</div>
              {c.property_address && <div className="truncate text-sm text-slate-500">{c.property_address}</div>}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {c.status === "new" && can("document.upload") && (
                <Button
                  variant="success"
                  loading={submitting}
                  disabled={!c.documents}
                  title={c.documents ? undefined : "Add at least one document first"}
                  onClick={() => void submit()}
                >
                  <Send className="size-4" /> Submit for processing
                </Button>
              )}
              <Button variant="secondary" onClick={() => setShowInsights(true)}>
                <Sparkles className="size-4 text-violet-600" /> AI Insights
                {openInsights > 0 && (
                  <span className="rounded-full bg-violet-100 px-1.5 text-[11px] font-semibold text-violet-700 tabular">{openInsights}</span>
                )}
              </Button>
              {canUpload && (
                <Button onClick={() => setShowUpload(true)}>
                  <CloudUpload className="size-4" /> Upload
                </Button>
              )}
              {can("claim.remove") && (
                <IconButton
                  title="Remove claim"
                  className="size-9 rounded-[10px] text-slate-400 hover:bg-red-50 hover:text-red-600"
                  onClick={() => setShowRemove(true)}
                >
                  <Trash className="size-4" />
                </IconButton>
              )}
            </div>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-slate-100 pt-3.5 text-sm [&>span+span]:border-l [&>span+span]:border-slate-200 [&>span+span]:pl-4">
            <Meta label="Policy">{c.policy_number ?? "—"}</Meta>
            <Meta label="Loss type">
              <LossType value={c.loss_type} />
            </Meta>
            <Meta label="Loss date">{date(c.loss_date)}</Meta>
            <Meta label="Reported">{date(c.reported_date)}</Meta>
            <Meta label="Claim amount">
              <span className="num">{money(c.reported_amount)}</span>
            </Meta>
            {c.carrier && <Meta label="Carrier">{c.carrier}</Meta>}
          </div>
        </header>

        <StageTracker claim={c} />
        <JobsBanner claimId={c.id} />

        <Tabs<TabKey>
          variant="underline"
          value={tab}
          onChange={(k) => nav(k === "overview" ? base : `${base}/${k}`)}
          tabs={[
            { key: "overview", label: "Overview" },
            { key: "documents", label: "Documents", count: docs.data?.length ?? c.documents },
            { key: "photos", label: "Photos", count: photoCount },
            { key: "descriptions", label: "Descriptions" },
          ]}
        />

        <div key={rest || "overview"} className="page-enter">
          <ErrorBoundary>
            <Suspense fallback={<Loading />}>
              <Outlet context={{ claim: c } satisfies ClaimCtx} />
            </Suspense>
          </ErrorBoundary>
        </div>
      </div>

      <InsightsDrawer
        open={showInsights}
        onClose={() => setShowInsights(false)}
        claimId={c.id}
        cards={insights.data ?? []}
        summary={summary.data}
      />
      <UploadModal open={showUpload} onClose={() => setShowUpload(false)} claimId={c.id} />
      <ReasonModal
        open={showRemove}
        title={`Remove ${c.id}?`}
        description={
          <>
            It leaves the claims list, the dashboard, search and reports, and its queued steps are put on hold. Nothing is
            deleted: its documents, AI results and audit trail stay, and you can restore it from <b>Removed</b> in the claims
            list.
          </>
        }
        confirmLabel="Remove claim"
        confirmVariant="danger"
        reasonRequired={false}
        busy={removing}
        error={removeError}
        onClose={() => {
          setShowRemove(false);
          setRemoveError(null);
        }}
        onSubmit={(reason) => void remove(reason)}
      />
    </EvidenceProvider>
  );
}
