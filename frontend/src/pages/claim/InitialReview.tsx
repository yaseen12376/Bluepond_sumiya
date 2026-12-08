import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, CircleDashed, CircleX, FileText, LoaderCircle } from "lucide-react";
import { api } from "../../api";
import type { Ref, CompletenessT, FindingT, FnolCandidateT, InitialReviewT, ValidationT } from "../../types";
import type { IcrCheck, IcrException, IcrFactRow, IcrT } from "../../types/icr";
import { useIcr, useSetDisposition } from "../../queries/icr";
import { SourceButton } from "../../components/Evidence";
import { stageLabel } from "../../stages";
import { CompareTable, FieldTable, isOpenFinding } from "../../components/review";
import { FindingHow, ReviewList, byPerson, genericRow } from "../../components/reviewlist/ReviewList";
import { findingRow, firstSentence, quickOn, readingsGroup, stageProgress, type ReviewGroupVM, type ReviewRowVM, type WaitingVM } from "../../components/reviewlist/model";
import { isDone, StageBar } from "../../components/StageControls";
import { StageScreen } from "../../components/StageScreen";
import { vars } from "../../components/motion";
import { btnClass, Button, Card, cx, Empty, ErrorBox, errText, Field, Modal, Pill, ReasonModal, Skeleton, Tabs, toast } from "../../components/ui";
import { andList as and, plural as count } from "../../format";
import { useClaim } from "./ClaimLayout";

/* Initial Claim Review (PRD v2.1 §8, one consolidated module): a compact result, only the exceptions with their proof,
 * the disposition a person confirms, and the extracted details folded. Not a building-component inventory (§8.3). */

type Sec = "fnol" | "policy" | "sov" | "endorsements" | "checks" | "completeness" | "summary";
const SECS: Sec[] = ["fnol", "policy", "sov", "endorsements", "checks", "completeness", "summary"];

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
                  Requested from {x.requested_from} · needed for {stageLabel(x.stage)}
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

/** The FNOL proposal's two decisions (rules/initial.fnol_candidate): a person confirms the document as the FNOL (a type
 *  correction: the machine's type is kept, the change is audited) or says it is not the FNOL, with a reason. The list
 *  row carries the buttons; the reason dialog lives on the page. */
function useFnolChoice(claimId: string, cand: FnolCandidateT | null) {
  const qc = useQueryClient();
  const [asking, setAsking] = useState(false);
  const done = () => qc.invalidateQueries({ queryKey: ["claim", claimId] });
  const confirm = useMutation({
    mutationFn: () => api.post(`/api/claims/${claimId}/fnol/confirm`, { document_id: cand?.document_id }),
    onSuccess: () => {
      toast(`${cand?.filename ?? "The document"} is now the FNOL. Reading its fields`);
      done();
    },
    onError: (e) => toast(errText(e), "error"),
  });
  const dismiss = useMutation({
    mutationFn: (reason: string) => api.post(`/api/claims/${claimId}/fnol/dismiss`, { document_id: cand?.document_id, reason }),
    onSuccess: () => {
      setAsking(false);
      toast("Noted. The next likely document is shown if there is one", "info");
      done();
    },
  });
  return { confirm, dismiss, asking, setAsking };
}

/** No document is typed FNOL, or the ones the model typed FNOL do not read like one, and another document reads like a
 *  first notice. The proof under the proposal's row: why this one, and what confirming does. */
function LikelyFnolProof({ cand, claimId }: { cand: FnolCandidateT; claimId: string }) {
  const cues = [cand.title && `“${cand.title}”`, ...cand.fields.slice(0, 4)].filter(Boolean) as string[];
  const instead = cand.instead_of ?? [];
  const doc = (
    <Link to={`/claims/${claimId}/documents/${cand.document_id}?page=${cand.pages[0]}`} className="link break-all">
      {cand.filename}
    </Link>
  );
  return (
    <div className="space-y-2">
      <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">
        {instead.length > 0 ? (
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
            as the FNOL, but its pages do not read like a first notice of loss. {doc} does, because of {cand.reason}.
          </>
        ) : (
          <>
            No document is typed FNOL. {doc} reads like a first notice of loss because of {cand.reason}.
          </>
        )}
      </p>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-fg-3">
        <SourceButton refs={cand.refs} title={`Likely FNOL: ${cand.filename}`} label={pagesText(cand.pages)} />
        <span className={cx(cand.level === "strong" && "text-fg-2")}>{cand.level === "strong" ? "Strong match" : "Likely match"}</span>
        {cues.length > 0 && <span className="min-w-0 truncate">Reads {cues.join(" · ")}</span>}
      </div>
      <p className="max-w-[80ch] text-[12px] text-pretty text-fg-3">
        Found by rules in the page wording. Confirming sets its type to FNOL and reads its fields
        {instead.length > 0 ? ", which replace the ones read from the other document" : ""}; the AI's type stays on record.
      </p>
    </div>
  );
}

/** A v1 check's proof (FNOL received, policy number, loss date, address, duplicates): what was found, the values
 *  compared, the source, and whether it still blocks sign-off. */
function CheckProof({ v, blocking, claimId }: { v: ValidationT; blocking: boolean; claimId: string }) {
  return (
    <div className="space-y-2.5">
      {v.detail && <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{v.detail}</p>}
      {(v.compare ?? []).length > 0 && <CompareTable rows={v.compare} />}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs">
        {blocking && <span className="font-medium text-danger">Blocks sign-off until it is decided</span>}
        {(v.refs ?? []).length > 0 && <SourceButton refs={v.refs} title={v.title} />}
        {v.code === "fnol_received" && (
          <Link to={`/claims/${claimId}/documents`} className="link">
            Open documents
          </Link>
        )}
      </div>
    </div>
  );
}

/** A missing document's proof: who it was requested from, which stage needs it, and the two ways it closes. */
function DocProof({ s, claimId }: { s: CompletenessT; claimId: string }) {
  return (
    <div className="space-y-2">
      <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">
        Requested from {s.requested_from} for {stageLabel(s.stage)}. Uploading it closes this item by itself; waive it, with a reason, if this claim
        does not need it.
      </p>
      <Link to={`/claims/${claimId}/documents`} className="link inline-flex text-xs">
        Open documents
      </Link>
    </div>
  );
}

/* ---------------------------------------------------------------- PRD v2.1 §8.5-§8.6 */

const fmtDate = (s: string | null | undefined) => {
  if (!s) return null;
  const d = new Date(`${s}T00:00:00`);
  return Number.isNaN(d.getTime()) ? s : d.toLocaleDateString("en-US", { day: "numeric", month: "short", year: "numeric" });
};

const RESULT_TONE: Record<string, { bar: string; text: string }> = {
  eligible: { bar: "bg-ok", text: "text-ok" },
  needs_review: { bar: "bg-warn", text: "text-warn" },
  ineligible_candidate: { bar: "bg-danger", text: "text-danger" },
  ineligible_confirmed: { bar: "bg-danger", text: "text-danger" },
  on_hold: { bar: "bg-fg-3", text: "text-fg-2" },
  processing_failed: { bar: "bg-danger", text: "text-danger" },
};

function Meta({
  label,
  value,
  refs,
  title,
  note,
  warn,
  proof,
}: {
  label: string;
  value: ReactNode;
  refs?: Ref[];
  title?: string;
  /** Where the value came from, when it is not the document the label implies (ICR-v2.2: the loss location). */
  note?: string | null;
  warn?: boolean;
  /** The printed value the source button looks for (default: `value` when it is text). The viewer then marks the box
   *  that holds it on a ruled form, not the whole stored line (form-v1). `null` when the shown text is not a reading. */
  proof?: string | null;
}) {
  const find = proof !== undefined ? proof : typeof value === "string" ? value : null;
  return (
    <div className="min-w-0">
      <dt className="text-[11.5px] font-medium text-fg-3">{label}</dt>
      <dd className="mt-0.5 flex min-w-0 items-center gap-1.5 text-[13.5px] text-fg">
        <span className="min-w-0 break-words">{value ?? <span className="text-fg-3">Not read yet</span>}</span>
        {refs && refs.length > 0 && <SourceButton refs={refs} title={title ?? label} value={find} />}
      </dd>
      {note && <dd className={cx("mt-0.5 text-[11.5px] leading-snug text-pretty", warn ? "text-warn" : "text-fg-3")}>{note}</dd>}
    </div>
  );
}

/** §8.6: "Eligible - Proceed", "Needs Review" or "Ineligible - Rule Confirmed", the Flags and Reviews, and the §8.1 key metadata. */
function ResultHeader({ d }: { d: IcrT }) {
  const r = d.result;
  const h = d.header;
  const tone = RESULT_TONE[r.disposition] ?? RESULT_TONE.needs_review;
  return (
    <section className="card reveal overflow-hidden" aria-label="Initial claim review result">
      <div className="flex flex-wrap items-stretch gap-x-6 gap-y-3 px-5 py-4 sm:px-6">
        <span aria-hidden className={cx("hidden w-[3px] shrink-0 rounded-full sm:block", tone.bar)} />
        <div className="min-w-0 flex-1 basis-[240px]">
          <div className="text-[12px] font-medium text-fg-3">Eligibility</div>
          <div className={cx("mt-0.5 text-[22px] leading-tight font-semibold tracking-[-0.015em]", tone.text)}>{r.label}</div>
          {r.reason && <p className="mt-1 max-w-[70ch] text-[13px] leading-snug text-pretty text-fg-2">{r.reason}</p>}
          {r.set_by_person ? (
            <p className="mt-1 text-[12px] text-fg-3">
              Confirmed by {r.by ?? "a reviewer"}
              {r.hold_until ? ` · review again ${fmtDate(r.hold_until)}` : ""}
            </p>
          ) : (
            <p className="mt-1 text-[12px] text-fg-3">Proposed by the rules; a person confirms it below.</p>
          )}
        </div>
        <div className="flex items-stretch gap-6 self-center">
          <div>
            <div className="text-[12px] font-medium text-fg-3">Flags</div>
            <div className={cx("num mt-0.5 text-[26px] leading-none font-semibold", r.flags ? "text-danger" : "text-fg")}>{r.flags}</div>
          </div>
          <div>
            <div className="text-[12px] font-medium text-fg-3">Reviews</div>
            <div className={cx("num mt-0.5 text-[26px] leading-none font-semibold", r.reviews ? "text-warn" : "text-fg")}>{r.reviews}</div>
          </div>
        </div>
      </div>
      <dl className="grid grid-cols-1 gap-x-6 gap-y-3 border-t border-line bg-surface-2 px-5 py-3.5 sm:grid-cols-2 sm:px-6 lg:grid-cols-3">
        <Meta label="Claim number" value={<span className="mono-id">{h.claim_number}</span>} />
        <Meta label="Insured name" value={h.insured} refs={h.refs.insured} />
        <Meta label="Cause of loss" value={h.cause} refs={h.refs.cause} />
        <Meta label="Date of loss" value={fmtDate(h.date_of_loss)} refs={h.refs.date_of_loss} />
        <Meta
          label="Loss location"
          value={h.loss_location ?? (h.loss_location_from === "not_taken" ? "To confirm" : null)}
          refs={h.refs.loss_location}
          proof={h.loss_location}
          note={h.loss_location_from === "fnol" ? null : h.loss_location_note}
          warn={h.loss_location_from === "not_taken"}
        />
        <Meta label="Policy period" value={h.policy_start || h.policy_end ? `${fmtDate(h.policy_start) ?? "?"} to ${fmtDate(h.policy_end) ?? "?"}` : null} refs={h.refs.policy_start} title="Policy period" />
        <Meta
          label="Applicable deductible"
          value={h.deductible ? `${h.deductible.value}${h.deductible.basis ? ` · ${h.deductible.basis}` : ""}` : null}
          refs={h.deductible?.refs}
        />
        <Meta label="Participation" value={h.participation ? (h.participation.percent ? `${h.participation.percent}%` : h.participation.value) : null} refs={h.participation?.refs} />
      </dl>
    </section>
  );
}

function FactLines({ facts }: { facts: { label: string; value: string | null }[] }) {
  return (
    <dl className="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-4 gap-y-1 rounded-lg bg-surface-2 px-3.5 py-2.5 text-[13px] ring-1 ring-line ring-inset">
      {facts.map((f, i) => (
        <div key={i} className="contents">
          <dt className="text-fg-3">{f.label}</dt>
          <dd className="min-w-0 break-words text-fg">{f.value ?? "-"}</dd>
        </div>
      ))}
    </dl>
  );
}

/** One exception's proof: why it is here, for an endorsement change before / after with the source clause, the facts
 *  compared and the sources. */
function IcrProof({ e }: { e: IcrException }) {
  const clause = typeof e.clause === "string" ? e.clause : e.clause ? `${e.clause.ref}: ${e.clause.text || e.clause.title}` : null;
  return (
    <div className="space-y-2.5">
      {e.reason && <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{e.reason}</p>}
      {(e.before || e.after) && (
        <div className="grid gap-2 text-[13px] sm:grid-cols-2">
          <div className="rounded-lg bg-surface-2 px-3.5 py-2.5 ring-1 ring-line ring-inset">
            <div className="text-[11.5px] font-medium text-fg-3">Before</div>
            <div className="mt-0.5 text-fg">{e.before ?? "-"}</div>
          </div>
          <div className="rounded-lg bg-surface-2 px-3.5 py-2.5 ring-1 ring-line ring-inset">
            <div className="text-[11.5px] font-medium text-fg-3">After</div>
            <div className="mt-0.5 text-fg">{e.after ?? "-"}</div>
          </div>
        </div>
      )}
      {clause && <p className="text-[12.5px] text-fg-2">Source clause: “{clause}”</p>}
      {e.facts && e.facts.length > 0 && <FactLines facts={e.facts} />}
      {e.ineligible_candidate && (
        <p className="max-w-[80ch] text-[12.5px] text-pretty text-fg-2">
          This check makes the claim an ineligible candidate. Accept records that you reviewed it; the claim's eligibility is confirmed under
          Disposition below.
        </p>
      )}
      {e.refs.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <SourceButton refs={e.refs} title={e.title} />
        </div>
      )}
    </div>
  );
}

const CHOICES = [
  { value: "ineligible_confirmed", label: "Confirm ineligible", variant: "danger", hint: "The rule is confirmed and the claim is ineligible." },
  { value: "eligible", label: "Mark eligible", variant: "secondary", hint: "Proceed. The checks above stay on record." },
  { value: "needs_review", label: "Needs review", variant: "secondary", hint: "Keep it with a reviewer." },
  { value: "on_hold", label: "Put on hold", variant: "secondary", hint: "Wait for information; set a date to look again." },
] as const;

/** §8.5: the rules propose, an authorised reviewer confirms. A reason is required; the change is audited. */
function DispositionPanel({ d, claimId }: { d: IcrT; claimId: string }) {
  const m = useSetDisposition(claimId);
  const [pick, setPick] = useState<{ value: (typeof CHOICES)[number]["value"] | "auto"; label: string } | null>(null);
  const [reason, setReason] = useState("");
  const [until, setUntil] = useState("");
  const r = d.result;
  const proposedIneligible = r.proposed.disposition === "ineligible_candidate";
  const close = () => {
    setPick(null);
    setReason("");
    setUntil("");
  };
  const submit = () =>
    pick &&
    m.mutate(
      { disposition: pick.value, reason: reason.trim(), hold_until: pick.value === "on_hold" && until ? until : null },
      {
        onSuccess: () => {
          toast(pick.value === "auto" ? "Handed back to the rules" : `Disposition recorded: ${pick.label}`);
          close();
        },
      },
    );
  return (
    <Card
      title="Disposition"
      subtitle={
        r.set_by_person
          ? `${r.label}, confirmed by ${r.by ?? "a reviewer"}${r.at ? ` on ${fmtDate(r.at.slice(0, 10))}` : ""}${r.hold_until ? `, review again ${fmtDate(r.hold_until)}` : ""}.`
          : `The rules propose “${r.proposed.label}”. Nothing is final until a person confirms it.`
      }
    >
      {d.can_disposition ? (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            {CHOICES.filter((c) => c.value !== r.disposition || !r.set_by_person).map((c) => (
              <Button
                key={c.value}
                size="sm"
                variant={c.value === "ineligible_confirmed" && proposedIneligible ? "danger" : c.value === "eligible" && r.proposed.disposition === "eligible" ? "primary" : "secondary"}
                title={c.hint}
                onClick={() => setPick({ value: c.value, label: c.label })}
              >
                {c.label}
              </Button>
            ))}
            {r.set_by_person && (
              <Button size="sm" variant="ghost" onClick={() => setPick({ value: "auto", label: "Hand back to the rules" })}>
                Hand back to the rules
              </Button>
            )}
          </div>
          <p className="text-xs text-fg-3">A reason is required and is stored in the audit trail with the rules' proposal and the config version.</p>
        </div>
      ) : (
        <p className="text-sm text-fg-2">Your role can view the disposition but not change it.</p>
      )}
      <Modal
        open={!!pick}
        onClose={close}
        title={pick ? pick.label : ""}
        footer={
          <>
            <Button variant="secondary" onClick={close}>
              Cancel
            </Button>
            <Button variant={pick?.value === "ineligible_confirmed" ? "danger" : "primary"} loading={m.isPending} disabled={reason.trim().length < 3} onClick={submit}>
              Record
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <p className="rounded-lg bg-surface-2 px-3 py-2 text-[13px] text-fg-2 ring-1 ring-line ring-inset">
            <span className="font-medium text-fg">Rules propose:</span> {r.proposed.label}
            {r.proposed.reason ? `. ${r.proposed.reason}` : ""}
          </p>
          {pick?.value === "on_hold" && (
            <Field label="Review again on" hint="Optional.">
              <input type="date" className="input" value={until} onChange={(e) => setUntil(e.target.value)} />
            </Field>
          )}
          <Field label="Reason" required hint="Stored in the audit trail with your name and the time.">
            <textarea className="input min-h-[84px]" value={reason} autoFocus onChange={(e) => setReason(e.target.value)} placeholder="Why is this the right disposition?" />
          </Field>
          {m.error ? <ErrorBox error={m.error} /> : null}
        </div>
      </Modal>
    </Card>
  );
}

/* ---- folded details: only facts, read-only, each with its source ---- */

function FactRows({ rows, empty }: { rows: IcrFactRow[]; empty: string }) {
  if (!rows.length) return <Empty title={empty} />;
  return (
    <ul className="divide-y divide-line">
      {rows.map((f) => (
        <li key={f.name} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-2.5 text-[13.5px]">
          <span className="w-44 shrink-0 text-fg-3">{f.label}</span>
          <span className="min-w-0 flex-1 break-words text-fg">{f.value ?? "-"}</span>
          {f.refs.length > 0 && <SourceButton refs={f.refs} title={f.label} value={f.value} />}
        </li>
      ))}
    </ul>
  );
}

const OUTCOME_TONE: Record<IcrCheck["outcome"], "green" | "red" | "amber" | "slate"> = {
  pass: "green",
  flag: "red",
  review: "amber",
  missing: "slate",
  unable: "slate",
  na: "slate",
};

function CheckLedger({ checks }: { checks: IcrCheck[] }) {
  return (
    <ul className="divide-y divide-line">
      {checks.map((c) => (
        <li key={c.code} className="px-5 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <Pill tone={OUTCOME_TONE[c.outcome]}>{c.outcome === "na" ? "n/a" : c.outcome}</Pill>
            <span className="text-[13.5px] font-medium text-fg">{c.label}</span>
          </div>
          {(c.value || c.reference) && (
            <div className="mt-1 text-[12.5px] text-fg-2">
              {c.value}
              {c.reference ? <span className="text-fg-3"> · reference {c.reference}</span> : null}
            </div>
          )}
          {c.reason && <div className="mt-0.5 text-[12px] text-fg-3">{c.reason}</div>}
        </li>
      ))}
    </ul>
  );
}

export default function InitialReview() {
  const c = useClaim();
  const [params, setParams] = useSearchParams();
  const sec: Sec = SECS.includes(params.get("tab") as Sec) ? (params.get("tab") as Sec) : "fnol";
  const setSec = (s: Sec) => setParams(s === "fnol" ? {} : { tab: s }, { replace: true });
  const [detailsOpen, setDetailsOpen] = useState(() => params.has("tab"));
  const q = useQuery({
    queryKey: ["claim", c.id, "initial-review"],
    queryFn: () => api.get<InitialReviewT>(`/api/claims/${c.id}/initial-review`),
  });
  const icr = useIcr(c.id);
  const fnol = useFnolChoice(c.id, q.data?.fnol_candidate ?? null);

  if (q.isPending || icr.isPending)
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
  if (icr.error || !icr.data) return <ErrorBox error={icr.error} />;

  const d = q.data;
  const x = icr.data;
  const canAct = d.can_review && !c.locked;
  const cand = d.fnol_candidate ?? null;
  const toCheck = d.fields.filter((f) => f.needs_review && f.review_status === "unreviewed");
  // v1 checks the §8.2 rules did not replace (the insured and term comparisons now live in the exceptions)
  const SUPERSEDED = new Set(["insured_policy_match", "loss_in_term"]);
  const applicable = d.validations.filter((v) => v.outcome !== "not_applicable" && !SUPERSEDED.has(v.code));
  const blockingCodes = new Set(d.blocking.map((v) => v.code));
  const fnolDoc = d.fields.find((f) => f.document_id)?.document_id;
  const fnolReading = d.completeness.some((s) => s.doc_type === "fnol" && s.status === "processing");
  const noFnol = !d.fields.length && !cand;
  const done = isDone(d.stage.status);
  const doneEx = x.exceptions.filter((e) => !e.open).length;
  const st = c.stages.find((s) => s.key === "initial_review");

  // calm review (2 Dec 2026): every finding of the stage is one row, decided in place; the server's count for the stage
  // (the tracker and the sign-off bar read it too) is these rows plus the documents' readings to check. A finding the
  // rules closed themselves (its condition went away) is no row; a person's decision folds under "Decided".
  const live = (f: FindingT | null | undefined): f is FindingT => !!f && (isOpenFinding(f.status) || byPerson(f));
  const candCheck = cand ? applicable.find((v) => v.candidate) : undefined;
  const fnolRows: ReviewRowVM[] = cand
    ? [
        {
          key: candCheck?.finding?.id ?? `fnol-${cand.document_id}`,
          tone: "accent",
          name: "This looks like the FNOL",
          full: `This looks like the FNOL: ${cand.filename}`,
          reason: cand.filename,
          open: true,
          own: {
            accept: () => fnol.confirm.mutateAsync(),
            acceptLabel: "Confirm as FNOL",
            acceptedLabel: "Confirmed as FNOL",
            reject: () => fnol.setAsking(true),
            rejectLabel: "Not the FNOL…",
            busy: fnol.confirm.isPending || fnol.dismiss.isPending,
          },
          panel: () => <LikelyFnolProof cand={cand} claimId={c.id} />,
        },
      ]
    : [];
  const icrRows = x.exceptions.flatMap((e) => {
    const f = e.finding;
    if (!live(f)) return [];
    return [
      findingRow(f, {
        tone: e.outcome === "flag" ? "danger" : "warn",
        name: e.label,
        full: e.title,
        reason: firstSentence(e.reason),
        deduct: false,
        panel: () => <IcrProof e={e} />,
        how: () => <FindingHow f={f} />,
      }),
    ];
  });
  // a blocking check holds sign-off while its finding is open (claims.complete_stage)
  const blocksNow = (v: ValidationT) => blockingCodes.has(v.code) && (!v.finding || isOpenFinding(v.finding.status));
  const checkRows = applicable.flatMap((v) => {
    const f = v.finding;
    if (v === candCheck || !live(f)) return [];
    const blocks = blocksNow(v);
    return [
      findingRow(f, {
        tone: blocks || v.outcome === "fail" ? "danger" : "warn",
        name: v.title,
        full: v.title,
        reason: blocks ? `Blocks sign-off. ${firstSentence(v.detail) ?? ""}`.trim() : firstSentence(v.detail),
        deduct: false,
        panel: () => <CheckProof v={v} blocking={blocks} claimId={c.id} />,
        how: () => <FindingHow f={f} />,
      }),
    ];
  });
  // the user's choice (2 Dec 2026): a missing document is a counted row to waive; the upload closes it by itself
  const docRows = d.completeness.flatMap((s) => {
    const f = s.finding;
    if (!live(f)) return [];
    return [
      findingRow(f, {
        name: s.label,
        full: `Missing document: ${s.label}`,
        reason: s.status === "missing" ? `Requested from ${s.requested_from}, not on file` : "Received, waiting for the rules to close it",
        deduct: false,
        promote: ["waived"],
        panel: () => <DocProof s={s} claimId={c.id} />,
        how: () => <FindingHow f={f} />,
      }),
    ];
  });
  // findings no check above carries: a coverage sub-limit from the coverage rules, a check the rules no longer run
  const shownIds = new Set([...fnolRows, ...icrRows, ...checkRows, ...docRows].map((r) => r.key));
  const rest = (d.findings ?? []).filter((f) => live(f) && !shownIds.has(f.id));
  // the FNOL's fields can be checked here; a document with other readings (lines, types) is checked in the document
  const fieldsOnly = (docId: string) => Object.keys(st?.readings?.find((r) => r.document_id === docId)?.kinds ?? {}).every((k) => k === "extraction");
  const reads = readingsGroup(c.id, st, (docId) =>
    docId === fnolDoc && toCheck.length && fieldsOnly(docId)
      ? () => (
          <div className="space-y-2">
            <FieldTable fields={toCheck} claimId={c.id} canReview={canAct} />
            <Link to={`/claims/${c.id}/documents/${docId}`} className="link inline-flex text-xs">
              Open the FNOL
            </Link>
          </div>
        )
      : undefined,
  );
  const groups = (
    [
      {
        key: "icr",
        label: "Policy and FNOL checks",
        shared: "Each checked against the policy, the SOV and the endorsements in force on the date of loss.",
        rows: [...fnolRows, ...icrRows],
      },
      {
        key: "checks",
        label: "Other checks",
        shared: "The FNOL's own details: the policy number, the dates, the address and possible duplicates.",
        rows: [...checkRows, ...rest.filter((f) => f.category !== "coverage").map((f) => genericRow(f, { deduct: false }))],
      },
      {
        key: "coverage",
        label: "Coverage",
        shared: "Raised by the coverage rules against the policy. A reviewer decides; nothing is excluded automatically.",
        rows: rest.filter((f) => f.category === "coverage").map((f) => genericRow(f, { deduct: false })),
      },
      {
        key: "docs",
        label: "Missing documents",
        shared: "Requested and not on file. Uploading one closes its item; waive it, with a reason, if this claim does not need it.",
        rows: docRows,
      },
      ...(reads ? [reads] : []),
    ] as ReviewGroupVM[]
  ).filter((g) => g.rows.length);
  const docsLink = (
    <Link to={`/claims/${c.id}/documents`} className="link shrink-0 text-[12.5px]">
      Documents
    </Link>
  );
  // what cannot be decided here: a check with no finding to decide (the rules have not written one)
  const waiting: WaitingVM[] = [
    ...x.exceptions.filter((e) => !e.finding).map((e) => ({ key: `ex-${e.code}`, text: `${e.label}: ${firstSentence(e.reason) ?? e.title}` })),
    ...applicable
      .filter((v) => !v.finding && v.outcome !== "pass" && v !== candCheck)
      .map((v) => ({
        key: `v-${v.code}`,
        text: `${v.title}: ${firstSentence(v.detail) ?? ""}${blocksNow(v) ? " Blocks sign-off." : ""}`,
        link: v.code === "fnol_received" ? docsLink : undefined,
      })),
  ];
  const progress = stageProgress(c.stages, "initial_review");
  const openRows = groups.reduce((n, g) => n + g.rows.filter((r) => r.open).length, 0);
  const readN = (st?.readings ?? []).reduce((n, r) => n + r.n, 0);
  const decideN = Math.max(0, (progress ? progress.open : openRows) - readN);
  const blockN = applicable.filter(blocksNow).length;

  const lead = (() => {
    if (noFnol) return fnolReading ? "The FNOL is being read. Its fields and checks appear here when the local model is done." : "No FNOL has been read on this claim yet.";
    if (!d.fields.length) return "No document is typed FNOL yet, but one reads like it. Confirm it below and its fields are read.";
    if (cand) return "The document typed FNOL may not be the first notice of loss. Check the likely one below.";
    if (blockN) return `${count(blockN, "check")} block${blockN === 1 ? "s" : ""} sign-off. Decide ${blockN === 1 ? "it" : "them"} below, then sign off.`;
    const open = [decideN > 0 && `${count(decideN, "item")} to decide`, readN > 0 && `${count(readN, "reading")} to check`].filter(Boolean) as string[];
    if (open.length) return `${and(open)}, then sign off.`;
    if (done) return "The FNOL was checked against the policy, the SOV and the endorsements effective on the date of loss.";
    return "The FNOL checks out against the policy, the SOV and the endorsements effective on the date of loss. Ready to sign off.";
  })();

  return (
    <>
    <StageScreen
      checks={{ claimId: c.id, stage: c.stages.find((s) => s.key === "initial_review") }}
      title="Claim Overview"
      reviewTitle="Initial Claim Review"
      status={d.stage.status}
      lead={lead}
      aside={
        fnolDoc && (
          <Link to={`/claims/${c.id}/documents/${fnolDoc}`} className={btnClass("secondary", "sm")}>
            <FileText className="size-3.5" aria-hidden /> View FNOL
          </Link>
        )
      }
      before={noFnol && !x.details.policy.length ? null : <ResultHeader d={x} />}
      needsCount={openRows}
      progress={progress}
      list={<ReviewList dock claimId={c.id} groups={groups} canAct={canAct} quick={quickOn(c.stages)} waiting={waiting} />}
      allClear={
        done
          ? null
          : `Nothing here needs you. ${x.result.passed} of ${x.result.checked} checks passed${doneEx ? `; ${doneEx} exception${doneEx === 1 ? " was" : "s were"} already decided` : ""}.`
      }
      after={<DispositionPanel d={x} claimId={c.id} />}
      detailsSummary="View extracted details: FNOL, policy, SOV, endorsements and every check"
      detailsOpen={detailsOpen}
      onDetailsOpen={setDetailsOpen}
      details={
        <>
          <Tabs<Sec>
            value={sec}
            onChange={setSec}
            tabs={[
              { key: "fnol", label: "FNOL" },
              { key: "policy", label: "Policy" },
              { key: "sov", label: "SOV" },
              { key: "endorsements", label: "Endorsements" },
              { key: "checks", label: "All checks", count: x.checks.length },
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
            {sec === "policy" && (
              <Card title="Policy" subtitle="As read from the policy. Business Income content is left out of this workflow." flush>
                <FactRows rows={x.details.policy} empty="No policy fields read yet" />
              </Card>
            )}
            {sec === "sov" && (
              <Card title="Statement of values" subtitle="The scheduled locations. Endorsement additions and deletions are applied in the checks, not here." flush>
                <FactRows rows={x.details.sov_fields} empty="No statement of values read yet" />
                {x.details.sov_locations.length > 0 && (
                  <ul className="divide-y divide-line border-t border-line">
                    {x.details.sov_locations.map((l, i) => (
                      <li key={i} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-2.5 text-[13.5px]">
                        <span className="w-44 shrink-0 text-fg-3">
                          Location {l.location_no ?? i + 1}
                          {l.building_no ? ` · building ${l.building_no}` : ""}
                        </span>
                        <span className="min-w-0 flex-1 break-words text-fg">{l.address}</span>
                        {l.refs.length > 0 && <SourceButton refs={l.refs} title={`Location ${l.location_no ?? i + 1}`} value={l.address} />}
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            )}
            {sec === "endorsements" && (
              <Card title="Endorsements" subtitle="Every endorsement on file with its effective date. Only the ones that change this claim appear as exceptions." flush>
                {x.details.endorsements.length === 0 ? (
                  <Empty title="No endorsement documents on file" />
                ) : (
                  <ul className="divide-y divide-line">
                    {x.details.endorsements.map((e) => (
                      <li key={e.document_id} className="px-5 py-3 text-[13.5px]">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-medium text-fg">{e.number ?? e.filename}</span>
                          <span className="text-fg-3">effective {e.effective ? fmtDate(e.effective) : (e.effective_text ?? "date not read")}</span>
                          {e.effective_on_dol === false && <Pill tone="slate">After the date of loss</Pill>}
                          {e.refs.length > 0 && <SourceButton refs={e.refs} title={e.number ?? e.filename} />}
                        </div>
                        <p className="mt-0.5 text-fg-2">{e.summary || "Change not read"}</p>
                        {e.address && <p className="text-[12.5px] text-fg-3">{e.address}</p>}
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            )}
            {sec === "checks" && (
              <Card
                title="Every check"
                subtitle={`Rules ${x.config.rule_version}, config ${x.config.config_version}. Near-inception ${x.config.near_inception_days} days, near-expiry ${x.config.near_expiry_days} days. ${x.config.timezone_assumption}`}
                flush
              >
                <CheckLedger checks={x.checks} />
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
          progress={progress}
          hint={
            progress && progress.total > 0 ? (
              blockN > 0 && <span className="text-danger">· {count(blockN, "check")} blocking</span>
            ) : (
              <span className={cx(openRows || blockN ? "text-warn" : "text-fg-2")}>
                {openRows || blockN
                  ? [openRows > 0 && `${openRows} open`, blockN > 0 && `${blockN} blocking`].filter(Boolean).join(" · ")
                  : "All set. Reviews save as you go."}
              </span>
            )
          }
        />
      }
    />
    {cand && (
      <ReasonModal
        open={fnol.asking}
        title="Not the FNOL"
        description={`${cand.filename} will no longer be proposed as the first notice of loss.`}
        confirmLabel="Turn down"
        busy={fnol.dismiss.isPending}
        error={fnol.dismiss.error}
        onClose={() => fnol.setAsking(false)}
        onSubmit={(reason) => fnol.dismiss.mutate(reason)}
      />
    )}
    </>
  );
}
