import { Suspense, useEffect, useState, type ReactNode } from "react";
import { Link, Outlet, useLocation, useNavigate, useOutletContext, useParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  ArrowLeft,
  ArrowRight,
  Download,
  Ellipsis,
  FileSearch,
  Lock,
  RotateCcw,
  ListChecks,
  Send,
  Trash,
  TriangleExclamationPoint as TriangleAlert,
} from "lucide-react";
import { api, ApiError } from "../../api";
import { useAuth, useUser } from "../../auth";
import { useDocs, useRefreshClaim, useUpload } from "../../hooks";
import { pushRecent } from "../../navstate";
import type { ClaimDetail } from "../../types";
import { date, titleCase } from "../../format";
import { stageRoute } from "../../stages";
import { DeleteClaimModal } from "../../components/DeleteClaim";
import { EvidenceProvider } from "../../components/Evidence";
import { InsightsDrawer, useInsights, useInsightSummary } from "../../components/insights";
import { quickOn } from "../../components/reviewlist/model";
import { JOB_LABEL, JobsBanner, useJobs } from "../../components/jobs";
import { StageTracker } from "../../components/StageTracker";
import { AuditStatusChip, auditStatusOf } from "../../components/AuditStatus";
import { SegmentPicker } from "../../components/BusinessSegment";
import { AddFiles, DropOverlay, useDropAnywhere } from "../../components/Dropzone";
import {
  btnClass,
  Button,
  cx,
  Empty,
  ErrorBoundary,
  ErrorBox,
  errText,
  Loading,
  Menu,
  ReasonModal,
  Skeleton,
  StatusText,
  Tabs,
  toast,
  type MenuItemT,
  type VerdictTone,
} from "../../components/ui";

export type ClaimCtx = { claim: ClaimDetail; showAllInsights: () => void };
/** The claim loaded by ClaimLayout, for its child routes. */
export function useClaim(): ClaimDetail {
  return useOutletContext<ClaimCtx>().claim;
}
/** Opens the drawer with every open item; the Brief shows the top few. */
export function useShowAllInsights(): () => void {
  return useOutletContext<ClaimCtx>().showAllInsights;
}

type TabKey = "brief" | "documents" | "photos" | "stage";

const STATUS_TONE: Record<string, VerdictTone> = {
  new: "neutral",
  intake_processing: "accent",
  in_review: "accent",
  pending_information: "warn",
  pending_approval: "accent",
  approved: "ok",
  payment_processing: "accent",
  settled: "ok",
  closed: "neutral",
  on_hold: "warn",
};

/** "Review Estimate Flags" → "Review estimate flags": the workflow's action names, in the app's sentence case. */
const sentence = (s: string) => s.charAt(0) + s.slice(1).toLowerCase();

/** The claim's facts in one strip, each under a quiet label, split by hairlines (claim pages, 5 Dec 2026, after the
 *  reference board; the prototype's names, 7 Dec): the insured, the date and cause of loss, the policy and where the
 *  loss is. Wide screens give the
 *  address what is left and truncate it; phones set the facts two to a row. The Brief lists them in full. */
function Facts({ c }: { c: ClaimDetail }) {
  const cause = c.cause_of_loss || (c.loss_type ? sentence(titleCase(c.loss_type)) : null);
  const items: { k: string; label: string; value: ReactNode; title?: string | null; grow?: boolean }[] = [
    { k: "insured", label: "Insured Name", value: c.insured_name, title: c.insured_name },
    { k: "dol", label: "Date of Loss", value: c.loss_date ? date(c.loss_date) : null },
    { k: "cause", label: "Cause of Loss", value: cause, title: cause },
    {
      k: "policy",
      label: "Policy Number",
      value: c.policy_number ? (
        <>
          <span className="mono-id">{c.policy_number}</span>
          {c.carrier && <span className="font-normal text-fg-3"> · {c.carrier}</span>}
        </>
      ) : null,
      title: [c.policy_number, c.carrier].filter(Boolean).join(" · ") || null,
    },
    { k: "where", label: "Loss Location", value: c.property_address, title: c.property_address, grow: true },
    { k: "segment", label: "Business Segment", value: <SegmentPicker c={c} /> },
  ];
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 px-5 pb-4 sm:grid-cols-3 sm:px-6 lg:flex lg:gap-0">
      {items.map((it, i) => (
        <div
          key={it.k}
          className={cx(
            "min-w-0",
            i > 0 && "lg:border-l lg:border-line lg:pl-5",
            it.grow ? "col-span-2 lg:flex-1" : "lg:max-w-[15rem] lg:shrink-0 lg:pr-5",
          )}
        >
          <dt className="text-[11.5px] leading-4 text-fg-3">{it.label}</dt>
          <dd className="mt-1 truncate text-[13.5px] leading-5 font-medium text-fg tabular" title={it.title ?? undefined}>
            {it.value ?? <span className="font-normal text-fg-3">Not recorded</span>}
          </dd>
        </div>
      ))}
    </dl>
  );
}

// the Bottom line is written by a job of its own (services/insights.py); the jobs line names it
JOB_LABEL.bottom_line ??= "Writing the Bottom line";

function ClaimSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true">
      <Skeleton className="h-[118px] rounded-2xl" />
      <Skeleton className="h-8 w-72" />
      <div className="grid gap-5 *:min-w-0 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-5">
          <Skeleton className="h-28 rounded-2xl" />
          <Skeleton className="h-72 rounded-2xl" />
        </div>
        <div className="space-y-5">
          <Skeleton className="h-52 rounded-2xl" />
          <Skeleton className="h-40 rounded-2xl" />
        </div>
      </div>
    </div>
  );
}

/** Where the claim's next workflow step is done, or null: none while the AI works, or when it is the page you are on. */
function nextStepTo(c: ClaimDetail, path: string): string | null {
  const na = c.next_action;
  if (na.kind === "done" || na.kind === "wait" || !na.stage) return null;
  const to = `/claims/${c.id}/${stageRoute(na.stage)}`;
  return path === to ? null : to;
}

/** The claim's next workflow step as the header's one call to action. */
function NextStep({ c, path }: { c: ClaimDetail; path: string }) {
  const na = c.next_action;
  const to = nextStepTo(c, path);
  if (!to) return null;
  // on phones it shares a line with Upload: a label too long for the width ends in "…" rather than running out
  return (
    <Link to={to} title={na.detail ?? sentence(na.label)} className={cx(btnClass(na.kind === "blocked" ? "danger" : "primary"), "min-w-0")}>
      {na.kind === "blocked" && <TriangleAlert className="size-4 shrink-0" aria-hidden />}
      <span className="truncate">{sentence(na.label)}</span>
      <ArrowRight className="size-4 shrink-0" aria-hidden />
    </Link>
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
          <Link to="/workbench?removed=1" className={btnClass("secondary")}>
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
  const user = useUser();
  const refresh = useRefreshClaim(id);
  const claim = useQuery({
    queryKey: ["claim", id],
    queryFn: () => api.get<ClaimDetail>(`/api/claims/${id}`),
    refetchInterval: 15_000,
    retry: (n, e) => !(e instanceof ApiError && e.status < 500) && n < 2,
  });
  useJobs(id, true);
  const openedId = claim.data?.id;
  useEffect(() => {
    if (openedId) pushRecent(user.id, openedId); // for "Recently viewed" in search and on Home
  }, [openedId, user.id]);
  const docs = useDocs(id);
  const insights = useInsights(id, !!claim.data);
  const [showInsights, setShowInsights] = useState(false);
  // the drawer's notes come with the Bottom line; the Brief asks for it anyway, so this is usually cached
  const summary = useInsightSummary(id, showInsights && !!claim.data);
  // files are added by the header's Upload (the system file picker) or by dropping them anywhere on a claim's pages;
  // a file identical to one already on the claim is recorded, but not read twice (the toast says so)
  const up = useUpload(id);
  const dropping = useDropAnywhere(
    (f) => {
      toast(`Uploading ${f.length} file${f.length === 1 ? "" : "s"}…`, "info");
      up.mutate(f);
    },
    !!claim.data && can("document.upload") && !claim.data.locked,
  );
  const [submitting, setSubmitting] = useState(false);
  const qc = useQueryClient();
  const [showRemove, setShowRemove] = useState(false);
  const [showDelete, setShowDelete] = useState(false);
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
          <Link to="/workbench" className={btnClass("secondary")}>
            <ArrowLeft className="size-4" /> All claims
          </Link>
        }
      >
        Check the claim number, or find it in the claims list.
      </Empty>
    ) : (
      <ErrorBox error={claim.error} />
    );
  }

  const c = claim.data;
  const base = `/claims/${c.id}`;
  const path = decodeURIComponent(loc.pathname).replace(/\/+$/, "");
  const rest = path.slice(base.length).replace(/^\/+/, "");
  const tab: TabKey = !rest
    ? "brief"
    : rest.startsWith("documents")
      ? "documents"
      : rest.startsWith("photos") || rest.startsWith("descriptions")
        ? "photos"
        : "stage";
  const photoCount = (docs.data ?? []).filter((d) => d.doc_type === "photo").length;
  const openGroups = insights.data?.length ?? 0;
  const canUpload = can("document.upload") && !c.locked;
  const canSubmit = c.status === "new" && can("document.upload");
  // one next step (calm review, 2 Dec 2026): on a stage page its sign-off bar is the way on, so the header offers the
  // workflow's next step only on Brief, Documents and Photos
  const hasNext = !canSubmit && tab !== "stage" && !!nextStepTo(c, path);
  const showUpload = canUpload && tab !== "documents";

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
      nav("/workbench");
    } catch (e) {
      setRemoveError(e);
    } finally {
      setRemoving(false);
    }
  };

  const actions: MenuItemT[] = [
    {
      id: "all",
      label: "All open items",
      icon: <ListChecks />,
      hint: openGroups ? `${openGroups} group${openGroups === 1 ? "" : "s"}, ranked` : "Nothing open",
      onSelect: () => setShowInsights(true),
    },
  ];
  actions.push({
    id: "audit-checklist",
    label: "Download Audit Checklist",
    icon: <Download />,
    hint: "Excel workbook of every check on this claim",
    href: `/api/claims/${c.id}/audit-checklist.xlsx`,
    download: true,
  });
  if (can("claim.remove") || can("claim.purge")) actions.push({ divider: true, id: "d1" });
  if (can("claim.remove"))
    actions.push({ id: "remove", label: "Remove claim", icon: <Archive />, hint: "Restorable from Removed", onSelect: () => setShowRemove(true) });
  if (can("claim.purge"))
    actions.push({
      id: "delete",
      label: "Delete permanently",
      icon: <Trash />,
      hint: "Erases its data; cannot be undone",
      danger: true,
      onSelect: () => setShowDelete(true),
    });

  return (
    <EvidenceProvider claimId={c.id}>
      <div className="space-y-4">
        <header className="reveal rounded-[14px] bg-surface shadow-[var(--shadow-card)]">
          {/* Phones: the name with the ⋯ menu at its right, then the next step and Upload on a line of their own (27 Nov:
              the menu used to wrap alone under them). Wider: the name, then next step, Upload and ⋯ in one row.
              The identity is one line where it fits (2 Dec): name, status, id, then the loss and address, which
              truncate first; a long name truncates rather than pushing the menu off a phone. */}
          <div className="flex flex-wrap items-center gap-x-2 gap-y-3 px-5 pt-4 pb-3 sm:px-6">
            <div className="order-1 flex min-w-0 flex-1 flex-wrap items-center gap-x-2.5 gap-y-1 sm:mr-4 sm:min-w-[min(100%,16rem)]">
              <Link
                to="/workbench"
                aria-label="Back to the Claims Workbench"
                title="Claims Workbench"
                className="-ml-1.5 inline-flex size-8 shrink-0 items-center justify-center rounded-lg text-fg-2 hover:bg-surface-2 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent"
              >
                <ArrowLeft className="size-[18px]" aria-hidden />
              </Link>
              <h1 className="max-w-full min-w-0 truncate font-display text-[21px] leading-[1.3] font-semibold tracking-[-0.025em] text-fg sm:text-[23px]">
                {c.id}
              </h1>
              {/* the prototype's audit status (Valid / Invalid / Failed / Processing), then the workflow status as a
                  dot and a word (5 Dec 2026): colour only where something is wrong */}
              <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <AuditStatusChip status={auditStatusOf(c)} />
                <StatusText tone={STATUS_TONE[c.status] ?? "neutral"} status={c.status === "intake_processing" ? c.status : undefined}>
                  {c.status_label}
                </StatusText>
                {c.priority === "high" && <StatusText tone="danger">High priority</StatusText>}
                {c.locked && (
                  <span className="inline-flex items-center gap-1 text-[12.5px] font-medium text-fg-2">
                    <Lock className="size-3.5 text-fg-3" aria-hidden /> Locked
                  </span>
                )}
              </span>
            </div>
            {(canSubmit || hasNext || showUpload) && (
              <div
                className={cx(
                  "order-3 flex min-w-0 items-center gap-2 max-sm:basis-full sm:order-2",
                  (canSubmit || hasNext) && "max-sm:[&>:first-child]:flex-1",
                )}
              >
                {canSubmit ? (
                  <Button
                    loading={submitting}
                    disabled={!c.documents}
                    title={c.documents ? undefined : "Add at least one document first"}
                    onClick={() => void submit()}
                  >
                    <Send className="size-4" /> Submit for processing
                  </Button>
                ) : hasNext ? (
                  <NextStep c={c} path={path} />
                ) : null}
                {/* the Documents tab has its own Add files beside the list */}
                {showUpload && (
                  <AddFiles onFiles={(f) => up.mutate(f)} loading={up.isPending} title="Choose files, or drop them anywhere on the claim">
                    {/* alone on its line, Upload keeps its word */}
                    <span className={cx((canSubmit || hasNext) && "max-sm:sr-only")}>Upload Documents</span>
                  </AddFiles>
                )}
              </div>
            )}
            <div className="order-2 shrink-0 max-sm:self-start sm:order-3">
              <Menu
                label="Claim actions"
                trigger={<Ellipsis className="size-4" />}
                items={actions}
                width="w-64"
                triggerClassName="press inline-flex size-9 items-center justify-center rounded-lg bg-surface text-fg-2 shadow-[var(--shadow-btn2)] hover:bg-surface-2 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent"
              />
            </div>
          </div>
          <div className="border-t border-line px-5 sm:px-6">
            <StageTracker claim={c} />
          </div>
          <div className="border-t border-line pt-3.5">
            <Facts c={c} />
          </div>
        </header>

        <JobsBanner claimId={c.id} />

        <Tabs<TabKey>
          variant="underline"
          value={tab}
          onChange={(k) => nav(k === "brief" ? base : `${base}/${k}`)}
          tabs={[
            { key: "brief", label: "Brief" },
            { key: "documents", label: "Documents", count: docs.data?.length ?? c.documents },
            { key: "photos", label: "Photos", count: photoCount },
          ]}
        />

        <div key={rest || "brief"} className="page-enter">
          <ErrorBoundary resetKey={rest}>
            <Suspense fallback={<Loading />}>
              <Outlet context={{ claim: c, showAllInsights: () => setShowInsights(true) } satisfies ClaimCtx} />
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
        locked={c.locked}
        quick={quickOn(c.stages)}
      />
      <DropOverlay show={dropping} title={`Drop to add to ${c.id}`} hint="Each file is read on this machine." />
      <ReasonModal
        open={showRemove}
        title={`Remove ${c.id}?`}
        description={
          <>
            It leaves the claims list, the home page, search and reports, and its queued steps are put on hold. Nothing is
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
      <DeleteClaimModal claimId={c.id} open={showDelete} onClose={() => setShowDelete(false)} onDeleted={() => nav("/workbench")} />
    </EvidenceProvider>
  );
}
