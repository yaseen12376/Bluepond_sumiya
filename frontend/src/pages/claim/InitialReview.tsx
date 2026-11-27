import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, CircleDashed, CircleX, FileText, LoaderCircle } from "lucide-react";
import { api } from "../../api";
import type { CompletenessT, FnolCandidateT, InitialReviewT, ValidationT } from "../../types";
import { SourceButton } from "../../components/Evidence";
import { STAGE_LABEL } from "../../components/ClaimTable";
import { CompareTable, FieldTable, FindingActions, isOpenFinding, ValidationList } from "../../components/review";
import { isDone, StageBar } from "../../components/StageControls";
import { NeedBlock, NeedRow, OutOf, scrollToDetails, StageScreen } from "../../components/StageScreen";
import { vars } from "../../components/motion";
import { btnClass, Card, cx, Empty, ErrorBox, errText, Figure, Pill, ReasonModal, Skeleton, Tabs, toast } from "../../components/ui";
import { andList as and, plural as count } from "../../format";
import { useClaim } from "./ClaimLayout";

type Sec = "fnol" | "validations" | "completeness" | "summary";
const SECS: Sec[] = ["fnol", "validations", "completeness", "summary"];

const DOC_ICON: Record<CompletenessT["status"], ReactNode> = {
  received: <CircleCheck role="img" aria-label="Received" className="size-[18px] text-ok" />,
  processing: <LoaderCircle role="img" aria-label="Being read" className="size-[18px] animate-spin text-accent" />,
  missing: <CircleX role="img" aria-label="Missing" className="size-[18px] text-danger" />,
  pending: <CircleDashed role="img" aria-label="Pending" className="size-[18px] text-fg-3" />,
};

function Completeness({ items, claimId }: { items: CompletenessT[]; claimId: string }) {
  const received = items.filter((x) => x.status === "received").length;
  return (
    <Card
      title="Requested documents"
      subtitle={items.length ? `${received} of ${items.length} on file. A missing document blocks the stage that needs it, not this one.` : undefined}
      flush
    >
      {!items.length ? (
        <Empty title="No document requirements for this claim" />
      ) : (
        <ul className="divide-y divide-line">
          {items.map((x, i) => (
            <li key={x.doc_type} className="reveal flex items-start gap-3 px-5 py-3.5" style={vars({ "--i": i })}>
              <span className="mt-px shrink-0">{DOC_ICON[x.status]}</span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-fg">{x.label}</span>
                  {x.status !== "received" && <Pill status={x.status} />}
                </div>
                <div className="mt-0.5 text-xs text-fg-3">
                  Requested from {x.requested_from} · needed for {STAGE_LABEL[x.stage] ?? x.stage}
                </div>
                {x.documents.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {x.documents.map((d) => (
                      <Link key={d.id} to={`/claims/${claimId}/documents/${d.id}`} className="chip transition-colors hover:text-fg">
                        <FileText className="size-3" aria-hidden /> {d.filename}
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
  );
}

function Summary({ summary }: { summary: InitialReviewT["summary"] }) {
  return (
    <Card title="Summary" subtitle="Each sentence is put together from cited lines, so every statement can be checked. A reading aid, not a coverage decision.">
      {!summary.sentences.length ? (
        <Empty title="No summary yet">The summary is written once the FNOL has been read.</Empty>
      ) : (
        <ol className="space-y-3.5">
          {summary.sentences.map((s, i) => (
            <li key={i} className="reveal grid grid-cols-[1.25rem_minmax(0,1fr)] gap-x-2" style={vars({ "--i": i })}>
              <span className="num pt-[3px] text-[12px] text-fg-3">{i + 1}</span>
              <div className="min-w-0">
                <p className="max-w-[72ch] text-[15px] leading-relaxed text-pretty text-fg">{s.text}</p>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-fg-3">
                  <span>{s.label}</span>
                  <SourceButton refs={s.refs} title={s.label} />
                </div>
              </div>
            </li>
          ))}
        </ol>
      )}
      {summary.method && <p className="mt-5 border-t border-line pt-3 text-xs text-fg-3">How this was found: {summary.method}</p>}
    </Card>
  );
}

const pagesText = (p: [number, number]) => (p[0] === p[1] ? `p.${p[0]}` : `pp.${p[0]}–${p[1]}`);

/** No document is typed FNOL, or the ones the model typed FNOL do not read like one, and another document reads like a
 *  first notice (rules/initial.fnol_candidate). A person confirms it (a type correction: the machine's type is kept, the
 *  change is audited) or says it is not the FNOL. */
function LikelyFnol({ cand, claimId, canAct, i }: { cand: FnolCandidateT; claimId: string; canAct: boolean; i: number }) {
  const qc = useQueryClient();
  const [asking, setAsking] = useState(false);
  const done = () => qc.invalidateQueries({ queryKey: ["claim", claimId] });
  const confirm = useMutation({
    mutationFn: () => api.post(`/api/claims/${claimId}/fnol/confirm`, { document_id: cand.document_id }),
    onSuccess: () => {
      toast(`${cand.filename} is now the FNOL. Reading its fields`);
      done();
    },
    onError: (e) => toast(errText(e), "error"),
  });
  const dismiss = useMutation({
    mutationFn: (reason: string) => api.post(`/api/claims/${claimId}/fnol/dismiss`, { document_id: cand.document_id, reason }),
    onSuccess: () => {
      setAsking(false);
      toast("Noted. The next likely document is shown if there is one", "info");
      done();
    },
  });
  const cues = [cand.title && `“${cand.title}”`, ...cand.fields.slice(0, 4)].filter(Boolean) as string[];
  const instead = cand.instead_of ?? [];
  return (
    <>
      <NeedRow
        tone="accent"
        i={i}
        title={
          <>
            This looks like the FNOL:{" "}
            <Link to={`/claims/${claimId}/documents/${cand.document_id}?page=${cand.pages[0]}`} className="link break-all">
              {cand.filename}
            </Link>
          </>
        }
        detail={
          instead.length > 0 ? (
            <>
              The AI typed{" "}
              {instead.map((x, k) => (
                <span key={x.document_id}>
                  {k > 0 && ", "}
                  <Link to={`/claims/${claimId}/documents/${x.document_id}`} className="link break-all">
                    {x.filename}
                  </Link>
                </span>
              ))}{" "}
              as the FNOL, but its pages do not read like a first notice of loss. This one does, because of {cand.reason}.
            </>
          ) : (
            <>No document is typed FNOL. This one reads like a first notice of loss because of {cand.reason}.</>
          )
        }
        proof={<SourceButton refs={cand.refs} title={`Likely FNOL: ${cand.filename}`} label={pagesText(cand.pages)} />}
        meta={
          <>
            <span className={cx(cand.level === "strong" && "text-fg-2")}>{cand.level === "strong" ? "Strong match" : "Likely match"}</span>
            {cues.length > 0 && <span className="min-w-0 truncate">Reads {cues.join(" · ")}</span>}
            <span>
              Found by rules in the page wording. Confirming sets its type to FNOL and reads its fields
              {instead.length > 0 ? ", which replace the ones read from the other document" : ""}; the AI's type stays on record.
            </span>
          </>
        }
        actions={
          canAct && (
            <>
              <button type="button" className={btnClass("primary", "sm")} disabled={confirm.isPending} onClick={() => confirm.mutate()}>
                {confirm.isPending ? <LoaderCircle className="size-3.5 animate-spin" /> : <CircleCheck className="size-3.5" />} Confirm as FNOL
              </button>
              <button type="button" className={btnClass("secondary", "sm")} onClick={() => setAsking(true)}>
                Not the FNOL
              </button>
            </>
          )
        }
      />
      <ReasonModal
        open={asking}
        title="Not the FNOL"
        description={`${cand.filename} will no longer be proposed as the first notice of loss.`}
        confirmLabel="Turn down"
        busy={dismiss.isPending}
        error={dismiss.error}
        onClose={() => setAsking(false)}
        onSubmit={(reason) => dismiss.mutate(reason)}
      />
    </>
  );
}

/** A check that failed or warned and still waits on a person, with its comparison and the decision buttons. */
function CheckNeed({ v, blocking, claimId, canAct, i }: { v: ValidationT; blocking: boolean; claimId: string; canAct: boolean; i: number }) {
  const fail = v.outcome === "fail";
  const extra = (v.compare ?? []).length > 0 || (v.finding && canAct);
  return (
    <NeedRow
      tone={fail || blocking ? "danger" : "warn"}
      i={i}
      title={v.title}
      detail={v.detail}
      proof={(v.refs ?? []).length > 0 ? <SourceButton refs={v.refs} title={v.title} /> : null}
      meta={
        <>
          <span className={cx(blocking && "font-medium text-danger")}>{blocking ? "Blocks sign-off" : fail ? "Failed" : "Warning"}</span>
          {v.finding?.status === "evidence_requested" && <span>Evidence requested</span>}
        </>
      }
    >
      {extra ? (
        <>
          {(v.compare ?? []).length > 0 && <CompareTable rows={v.compare} />}
          {v.finding && canAct && <FindingActions f={v.finding} claimId={claimId} />}
        </>
      ) : null}
    </NeedRow>
  );
}

export default function InitialReview() {
  const c = useClaim();
  const [params, setParams] = useSearchParams();
  const sec: Sec = SECS.includes(params.get("tab") as Sec) ? (params.get("tab") as Sec) : "fnol";
  const setSec = (s: Sec) => setParams(s === "fnol" ? {} : { tab: s }, { replace: true });
  const [detailsOpen, setDetailsOpen] = useState(() => params.has("tab"));
  const openTab = (s: Sec) => {
    setSec(s);
    setDetailsOpen(true);
    scrollToDetails();
  };
  const q = useQuery({
    queryKey: ["claim", c.id, "initial-review"],
    queryFn: () => api.get<InitialReviewT>(`/api/claims/${c.id}/initial-review`),
  });

  if (q.isPending)
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Skeleton className="h-6 w-56" />
          <Skeleton className="h-4 w-[28rem] max-w-full" />
        </div>
        <Skeleton className="h-44" />
        <Skeleton className="h-[92px]" />
      </div>
    );
  if (q.error || !q.data) return <ErrorBox error={q.error} />;

  const d = q.data;
  const canAct = d.can_review && !c.locked;
  const cand = d.fnol_candidate ?? null;
  const toCheck = d.fields.filter((f) => f.needs_review && f.review_status === "unreviewed");
  const applicable = d.validations.filter((v) => v.outcome !== "not_applicable");
  const passed = applicable.filter((v) => v.outcome === "pass").length;
  const failing = applicable.filter((v) => v.outcome === "fail").length;
  const warnings = applicable.filter((v) => v.outcome === "warning").length;
  const blockingCodes = new Set(d.blocking.map((v) => v.code));
  // still waiting on a person: anything that blocks sign-off, and a failed or warned check nobody has decided yet
  const openChecks = applicable
    .filter((v) => blockingCodes.has(v.code) || (v.outcome !== "pass" && (!v.finding || isOpenFinding(v.finding.status))))
    .sort((a, b) => Number(blockingCodes.has(b.code)) - Number(blockingCodes.has(a.code)) || Number(b.outcome === "fail") - Number(a.outcome === "fail"));
  const received = d.completeness.filter((x) => x.status === "received").length;
  const missingDocs = d.completeness.filter((x) => x.status === "missing");
  const fnolDoc = d.fields.find((f) => f.document_id)?.document_id;
  const fnolReading = d.completeness.some((x) => x.doc_type === "fnol" && x.status === "processing");
  const noFnol = !d.fields.length && !cand;
  const done = isDone(d.stage.status);

  const lead = (() => {
    if (noFnol) return fnolReading ? "The FNOL is being read. Its fields and checks appear here when the local model is done." : "No FNOL has been read on this claim yet.";
    if (!d.fields.length) return "No document is typed FNOL yet, but one reads like it. Confirm it below and its fields are read.";
    if (cand) return "The document typed FNOL may not be the first notice of loss. Check the likely one below.";
    if (d.blocking.length) return `${count(d.blocking.length, "check")} block${d.blocking.length === 1 ? "s" : ""} sign-off. Resolve ${d.blocking.length === 1 ? "it" : "them"} below, then sign off.`;
    const open = [toCheck.length > 0 && `${count(toCheck.length, "field")} to check`, openChecks.length > 0 && `${count(openChecks.length, "check")} to decide`].filter(Boolean) as string[];
    if (open.length) return `${and(open)}, then sign off.`;
    if (done) return "Everything read from the FNOL was checked against the policy and the claim record.";
    return "What the AI read from the FNOL checks out against the policy and the claim record. Ready to sign off.";
  })();

  let n = 0;
  const needs = (
    <>
      {(cand || noFnol) && (
        <ul>
          {cand && <LikelyFnol cand={cand} claimId={c.id} canAct={canAct} i={n++} />}
          {noFnol && (
            <NeedRow
              tone="accent"
              i={n++}
              title="No FNOL read yet"
              detail={
                fnolReading
                  ? "The first notice of loss is on the claim and being read."
                  : "Upload the first notice of loss in Documents. The local model reads it, then its fields and checks appear here."
              }
              actions={
                <Link to={`/claims/${c.id}/documents`} className={btnClass("secondary", "sm")}>
                  Open documents
                </Link>
              }
            />
          )}
        </ul>
      )}
      {openChecks.length > 0 && (
        <ul>
          {openChecks.map((v) => (
            <CheckNeed key={v.code} v={v} blocking={blockingCodes.has(v.code)} claimId={c.id} canAct={canAct} i={n++} />
          ))}
        </ul>
      )}
      {toCheck.length > 0 && (
        <NeedBlock
          title={`${count(toCheck.length, "field")} to check`}
          i={n++}
          actions={
            fnolDoc && (
              <Link to={`/claims/${c.id}/documents/${fnolDoc}`} className="link text-[12.5px]">
                Open the FNOL
              </Link>
            )
          }
        >
          <FieldTable fields={toCheck} claimId={c.id} canReview={canAct} />
        </NeedBlock>
      )}
      {missingDocs.length > 0 && (
        <ul>
          <NeedRow
            tone="neutral"
            i={n++}
            title={`${count(missingDocs.length, "requested document")} missing`}
            detail={missingDocs.map((x) => `${x.label}, from ${x.requested_from}, for ${STAGE_LABEL[x.stage] ?? x.stage}`).join(" · ")}
            meta="A missing document blocks the stage that needs it, not this one."
            actions={
              <Link to={`/claims/${c.id}/documents`} className={btnClass("secondary", "sm")}>
                Open documents
              </Link>
            }
          />
        </ul>
      )}
    </>
  );
  const needsCount = (cand ? 1 : 0) + (noFnol ? 1 : 0) + openChecks.length + toCheck.length + missingDocs.length;

  return (
    <StageScreen
      title="Initial review"
      status={d.stage.status}
      lead={lead}
      aside={
        fnolDoc && (
          <Link to={`/claims/${c.id}/documents/${fnolDoc}`} className={btnClass("secondary", "sm")}>
            <FileText className="size-3.5" aria-hidden /> View FNOL
          </Link>
        )
      }
      needs={needs}
      needsCount={needsCount}
      allClear={done ? null : `Nothing here needs you. ${passed} of ${applicable.length} checks passed.`}
      figureCols={3}
      figures={
        <>
          <Figure
            i={0}
            label="Fields read"
            value={d.fields.length}
            sub={toCheck.length ? `${toCheck.length} to check` : d.fields.length ? "None waiting" : "Nothing read yet"}
            onClick={() => openTab("fnol")}
            title="Show every field read from the FNOL"
          />
          <Figure
            i={1}
            label="Checks passed"
            value={<OutOf n={passed} of={applicable.length} />}
            sub={
              failing || warnings
                ? [failing > 0 && `${failing} failed`, warnings > 0 && count(warnings, "warning")].filter(Boolean).join(" · ")
                : applicable.length
                  ? "All passed"
                  : "None run yet"
            }
            onClick={() => openTab("validations")}
            title="Show every check"
          />
          <Figure
            i={2}
            label="Documents on file"
            value={<OutOf n={received} of={d.completeness.length} />}
            sub={missingDocs.length ? `${missingDocs.length} missing` : d.completeness.length ? "All received" : "None requested"}
            onClick={() => openTab("completeness")}
            title="Show the requested documents"
          />
        </>
      }
      detailsSummary="Every field read, every check, the requested documents and the summary"
      detailsOpen={detailsOpen}
      onDetailsOpen={setDetailsOpen}
      details={
        <>
          <Tabs<Sec>
            value={sec}
            onChange={setSec}
            tabs={[
              { key: "fnol", label: "FNOL fields" },
              { key: "validations", label: "Checks" },
              { key: "completeness", label: "Documents" },
              { key: "summary", label: "Summary" },
            ]}
          />
          <div key={sec} className="anim-fade">
            {sec === "fnol" && (
              <Card title="Read from the FNOL" subtitle="Machine values stay as read. Corrections are stored beside them with your reason." flush>
                <FieldTable
                  fields={d.fields}
                  claimId={c.id}
                  canReview={canAct}
                  empty={cand ? "No FNOL fields yet. Confirm the likely FNOL above to read them" : "No FNOL fields extracted yet"}
                />
              </Card>
            )}
            {sec === "validations" && (
              <Card title="Checks" subtitle="Rule checks across the FNOL, the policy and the claim record">
                <ValidationList validations={d.validations} claimId={c.id} canAct={canAct} />
              </Card>
            )}
            {sec === "completeness" && <Completeness items={d.completeness} claimId={c.id} />}
            {sec === "summary" && <Summary summary={d.summary} />}
          </div>
        </>
      }
      bar={
        <StageBar
          claimId={c.id}
          stage="initial_review"
          status={d.stage.status}
          completedAt={d.stage.completed_at}
          note={d.stage.note}
          locked={c.locked}
          hint={
            <span className={cx(toCheck.length || d.blocking.length ? "text-warn" : "text-fg-2")}>
              {toCheck.length || d.blocking.length
                ? `${toCheck.length} to review${d.blocking.length ? ` · ${d.blocking.length} blocking` : ""}`
                : "All set. Reviews save as you go."}
            </span>
          }
        />
      }
    />
  );
}
