import { Suspense, useState, type ReactNode } from "react";
import { Link, Outlet, useLocation, useNavigate, useOutletContext, useParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ChevronRight, CloudUpload, FileSearch, Lock, Send, Sparkles } from "lucide-react";
import { api, ApiError } from "../../api";
import { useAuth } from "../../auth";
import { useDocs, useRefreshClaim, useUpload } from "../../hooks";
import type { ClaimDetail, InsightT } from "../../types";
import { date, money, STAGE_ROUTES } from "../../format";
import { EvidenceProvider, SourceButton } from "../../components/Evidence";
import { JobsBanner, useJobs } from "../../components/jobs";
import { StageTracker } from "../../components/StageTracker";
import { LossType, STAGE_LABEL, STAGE_ORDER } from "../../components/ClaimTable";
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
  Modal,
  Notice,
  Pill,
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

function InsightsDrawer({ open, onClose, claimId, items }: { open: boolean; onClose: () => void; claimId: string; items: InsightT[] }) {
  const groups = STAGE_ORDER.map((s) => ({ stage: s, items: items.filter((i) => i.stage === s) })).filter((g) => g.items.length);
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
      subtitle={`${items.length} open item${items.length === 1 ? "" : "s"}, each linked to its source`}
    >
      <div className="space-y-6 p-5">
        <Notice tone="info">Insights are prompts for review. Rules check, people decide. Nothing here changes the claim on its own.</Notice>
        {!groups.length && (
          <Empty icon={<Sparkles className="size-6" />} title="Nothing open">
            No open findings or notable photo observations on this claim right now.
          </Empty>
        )}
        {groups.map((g) => (
          <section key={g.stage}>
            <div className="mb-2 flex items-center justify-between gap-2">
              <h4 className="font-display text-sm font-semibold text-ink">{STAGE_LABEL[g.stage] ?? g.stage}</h4>
              <Link to={`/claims/${claimId}/${STAGE_ROUTES[g.stage] ?? ""}`} onClick={onClose} className="link text-xs">
                Open stage
              </Link>
            </div>
            <ul className="space-y-2">
              {g.items.map((it, i) => (
                <li
                  key={it.id}
                  className="reveal relative overflow-hidden rounded-xl bg-white p-3 pl-4 ring-1 ring-slate-200"
                  style={vars({ "--i": i })}
                >
                  <span aria-hidden className="absolute inset-y-0 left-0 w-1" style={{ background: TONE_HEX[STATUS_TONE[it.severity] ?? "slate"] }} />
                  <div className="flex items-start justify-between gap-2">
                    <div className="text-sm font-medium text-slate-800">{it.title}</div>
                    <OriginChip origin={it.origin} />
                  </div>
                  {it.detail && <p className="mt-1 text-xs leading-relaxed text-slate-600">{it.detail}</p>}
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <Pill status={it.severity} />
                    <SourceButton refs={it.refs} title={it.title} />
                    {it.kind === "photo" && it.refs[0] && (
                      <Link to={`/claims/${claimId}/photos?photo=${it.refs[0].document_id}`} onClick={onClose} className="link text-xs">
                        Open photo
                      </Link>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        ))}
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
    queryFn: () => api.get<InsightT[]>(`/api/claims/${id}/insights`),
    enabled: !!claim.data,
  });
  const [showInsights, setShowInsights] = useState(false);
  const [showUpload, setShowUpload] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  if (claim.isPending) return <ClaimSkeleton />;
  if (claim.error || !claim.data) {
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

      <InsightsDrawer open={showInsights} onClose={() => setShowInsights(false)} claimId={c.id} items={insights.data ?? []} />
      <UploadModal open={showUpload} onClose={() => setShowUpload(false)} claimId={c.id} />
    </EvidenceProvider>
  );
}
