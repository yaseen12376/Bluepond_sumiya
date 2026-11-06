import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  CircleCheck,
  CircleDashed,
  CircleX,
  ClipboardList,
  FileText,
  ListChecks,
  LoaderCircle,
  Sparkles,
  TriangleExclamationPoint as TriangleAlert,
} from "lucide-react";
import { api } from "../../api";
import type { CompletenessT, InitialReviewT, ValidationT } from "../../types";
import { SourceButton } from "../../components/Evidence";
import { STAGE_LABEL } from "../../components/ClaimTable";
import { FieldTable, ValidationList } from "../../components/review";
import { StageBar } from "../../components/StageControls";
import { Ring, vars } from "../../components/motion";
import { btnClass, Card, cx, Empty, ErrorBox, Notice, Pill, SectionHeader, Skeleton, Stat, Tabs } from "../../components/ui";
import { useClaim } from "./ClaimLayout";

type Sec = "fnol" | "validations" | "completeness" | "summary";
const SECS: Sec[] = ["fnol", "validations", "completeness", "summary"];

const DOC_ICON: Record<CompletenessT["status"], ReactNode> = {
  received: <CircleCheck className="size-5 text-emerald-500" />,
  processing: <LoaderCircle className="size-5 animate-spin text-brand-500" />,
  missing: <CircleX className="size-5 text-red-500" />,
  pending: <CircleDashed className="size-5 text-slate-400" />,
};

function Completeness({ items, claimId }: { items: CompletenessT[]; claimId: string }) {
  const received = items.filter((x) => x.status === "received").length;
  const share = items.length ? received / items.length : 0;
  return (
    <div className="grid gap-5 lg:grid-cols-[300px_minmax(0,1fr)]">
      <Card>
        <div className="flex flex-col items-center py-2 text-center">
          <Ring value={share} size={156} stroke={14} color={share === 1 ? "#10b981" : "#2563eb"}>
            <div>
              <div className="num text-[34px] leading-none font-semibold text-ink">{Math.round(share * 100)}%</div>
              <div className="mt-1 text-xs text-slate-500">received</div>
            </div>
          </Ring>
          <p className="mt-4 text-sm text-slate-600">
            {received} of {items.length} requested document{items.length === 1 ? "" : "s"} on file.
          </p>
          {received < items.length && <p className="mt-1 text-xs text-slate-500">Missing documents block the stage that needs them, not this one.</p>}
        </div>
      </Card>
      <Card title="Requested documents" flush>
        {!items.length ? (
          <Empty title="No document requirements for this claim" />
        ) : (
          <ul className="divide-y divide-slate-100">
            {items.map((x, i) => (
              <li key={x.doc_type} className="reveal flex items-start gap-3 px-5 py-3.5" style={vars({ "--i": i })}>
                <span className="mt-0.5 shrink-0">{DOC_ICON[x.status]}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-medium text-slate-800">{x.label}</span>
                    <Pill status={x.status} />
                  </div>
                  <div className="mt-0.5 text-xs text-slate-500">
                    Requested from {x.requested_from} · needed for {STAGE_LABEL[x.stage] ?? x.stage}
                  </div>
                  {x.documents.length > 0 && (
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {x.documents.map((d) => (
                        <Link key={d.id} to={`/claims/${claimId}/documents/${d.id}`} className="chip hover:bg-slate-200">
                          <FileText className="size-3" /> {d.filename}
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function Summary({ summary }: { summary: InitialReviewT["summary"] }) {
  return (
    <Card
      title={
        <span className="flex items-center gap-2">
          <Sparkles className="size-4 text-violet-600" /> AI Summary
        </span>
      }
      subtitle={summary.method}
    >
      {!summary.sentences.length ? (
        <Empty title="No summary yet">The summary is written once the FNOL has been read.</Empty>
      ) : (
        <ol className="space-y-4">
          {summary.sentences.map((s, i) => (
            <li key={i} className="reveal flex gap-3" style={vars({ "--i": i })}>
              <span className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-full bg-violet-50 text-[11px] font-semibold text-violet-700 ring-1 ring-violet-200 tabular">
                {i + 1}
              </span>
              <div className="min-w-0">
                <p className="text-[15px] leading-relaxed text-slate-800">{s.text}</p>
                <div className="mt-1 flex flex-wrap items-center gap-2">
                  <span className="text-xs text-slate-500">{s.label}</span>
                  <SourceButton refs={s.refs} title={s.label} />
                </div>
              </div>
            </li>
          ))}
        </ol>
      )}
      <Notice tone="info" className="mt-5">
        Each sentence is assembled from cited lines, so every claim in it can be checked. It is a reading aid, not a coverage decision.
      </Notice>
    </Card>
  );
}

function BlockingNotice({ items, onOpen }: { items: ValidationT[]; onOpen: () => void }) {
  if (!items.length) return null;
  return (
    <div className="anim-fade flex flex-wrap items-center gap-3 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-800 ring-1 ring-red-200">
      <TriangleAlert className="size-4 shrink-0 text-red-500" />
      <span className="min-w-0 flex-1">
        <b className="font-semibold">
          {items.length} check{items.length === 1 ? "" : "s"} block sign-off:
        </b>{" "}
        {items.map((v) => v.title).join(" · ")}
      </span>
      <button type="button" onClick={onOpen} className="font-medium text-red-700 underline-offset-2 hover:underline">
        Review validations
      </button>
    </div>
  );
}

export default function InitialReview() {
  const c = useClaim();
  const [params, setParams] = useSearchParams();
  const sec: Sec = SECS.includes(params.get("tab") as Sec) ? (params.get("tab") as Sec) : "fnol";
  const setSec = (s: Sec) => setParams(s === "fnol" ? {} : { tab: s }, { replace: true });
  const q = useQuery({
    queryKey: ["claim", c.id, "initial-review"],
    queryFn: () => api.get<InitialReviewT>(`/api/claims/${c.id}/initial-review`),
  });

  if (q.isPending)
    return (
      <div className="space-y-5">
        <Skeleton className="h-10 w-80" />
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-[68px]" />
          ))}
        </div>
        <Skeleton className="h-96" />
      </div>
    );
  if (q.error || !q.data) return <ErrorBox error={q.error} />;

  const d = q.data;
  const toReview = d.fields.filter((f) => f.needs_review && f.review_status === "unreviewed").length;
  const applicable = d.validations.filter((v) => v.outcome !== "not_applicable");
  const passed = applicable.filter((v) => v.outcome === "pass").length;
  const failing = applicable.filter((v) => v.outcome === "fail").length;
  const warnings = applicable.filter((v) => v.outcome === "warning").length;
  const received = d.completeness.filter((x) => x.status === "received").length;
  const missing = d.completeness.filter((x) => x.status === "missing").length;
  const fnolDoc = d.fields.find((f) => f.document_id)?.document_id;

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Initial Claim Review"
        sub="Check what the AI read from the FNOL against the policy and the claim record, then sign off."
        actions={<Pill status={d.stage.status} dot />}
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label="Fields extracted" value={d.fields.length} icon={<ClipboardList className="size-4" />} tone="blue" />
        <Stat label="Waiting for review" value={toReview} icon={<TriangleAlert className="size-4" />} tone={toReview ? "amber" : "green"} />
        <Stat label="Validations passed" value={`${passed} / ${applicable.length}`} icon={<ListChecks className="size-4" />} tone={failing ? "red" : warnings ? "amber" : "green"} />
        <Stat label="Blocking issues" value={d.blocking.length} icon={<CircleX className="size-4" />} tone={d.blocking.length ? "red" : "slate"} />
        <Stat label="Documents received" value={`${received} / ${d.completeness.length}`} icon={<FileText className="size-4" />} tone={missing ? "orange" : "green"} />
      </div>

      <BlockingNotice items={d.blocking} onOpen={() => setSec("validations")} />

      <Tabs<Sec>
        value={sec}
        onChange={setSec}
        tabs={[
          { key: "fnol", label: "FNOL Details", count: toReview || undefined, tone: "amber", title: toReview ? `${toReview} waiting for review` : undefined },
          { key: "validations", label: "Validations", count: failing + warnings || undefined, tone: failing ? "red" : "amber" },
          { key: "completeness", label: "Document Completeness", count: missing || undefined, tone: "red" },
          { key: "summary", label: "AI Summary" },
        ]}
      />

      <div key={sec} className="anim-fade">
        {sec === "fnol" && (
          <Card
            title="Extracted FNOL Information"
            subtitle="Machine values stay as read. Corrections are stored beside them with your reason."
            actions={
              fnolDoc && (
                <Link to={`/claims/${c.id}/documents/${fnolDoc}`} className={btnClass("secondary", "sm")}>
                  <FileText className="size-3.5" /> View FNOL document
                </Link>
              )
            }
            flush
          >
            <FieldTable fields={d.fields} claimId={c.id} canReview={d.can_review && !c.locked} empty="No FNOL fields extracted yet" />
          </Card>
        )}
        {sec === "validations" && (
          <Card title="Validations" subtitle="Rule checks across the FNOL, the policy and the claim record" flush>
            <ValidationList validations={d.validations} claimId={c.id} canAct={d.can_review && !c.locked} />
          </Card>
        )}
        {sec === "completeness" && <Completeness items={d.completeness} claimId={c.id} />}
        {sec === "summary" && <Summary summary={d.summary} />}
      </div>

      <StageBar
        claimId={c.id}
        stage="initial_review"
        status={d.stage.status}
        completedAt={d.stage.completed_at}
        note={d.stage.note}
        locked={c.locked}
        hint={
          <span className={cx(toReview || d.blocking.length ? "text-amber-800" : "text-slate-600")}>
            {toReview || d.blocking.length
              ? `${toReview} to review${d.blocking.length ? ` · ${d.blocking.length} blocking` : ""}`
              : "All set. Reviews save as you go."}
          </span>
        }
      />
    </div>
  );
}
