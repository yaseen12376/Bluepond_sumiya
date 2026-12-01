import { Link } from "react-router";
import { CircleCheck, FileSearch, Hourglass } from "lucide-react";
import { date, money } from "../../format";
import { DecidedFold, DiscrepancyBlock, Elsewhere } from "../../components/Discrepancy";
import { SourceButton } from "../../components/Evidence";
import { FindingActions } from "../../components/review";
import { useCanStage } from "../../components/StageControls";
import { NeedRow } from "../../components/StageScreen";
import { Card, cx } from "../../components/ui";
import { useDiscrepancies } from "../../queries/discrepancies";
import { useSupportingView } from "../../queries/settlement";
import type { EvidenceGroupT, ExpertInvoiceT } from "../../types/settlement";
import { useClaim } from "./ClaimLayout";
import Financials from "./Financials";

/** Stage 5, Supporting Reports & Invoices (PRD v2.1 §12): one line per report grouped by peril, the evidence still missing,
 *  expert invoices against the fee the adjuster report states, and invoices waiting for an estimate. The invoice lines,
 *  leakage and payments are the Financials screen below it. A later invoice updates invoice findings only.
 *  disc-v1 (1 Dec 2026): "Discrepancies to decide" comes first in Needs you: the photos that differ from the text about
 *  them and the documents that differ, side by side (components/Discrepancy.tsx). An expert fee that differs from its
 *  invoice is one of them, so its own row here gives way to the card. */

function Group({ g }: { g: EvidenceGroupT }) {
  return (
    <section className="px-5 py-4 sm:px-6">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <h4 className="text-[13.5px] font-semibold text-fg">{g.label}</h4>
        {g.reported && <span className="chip">Reported peril</span>}
      </div>
      {g.reports.length > 0 ? (
        <ul className="mt-2 space-y-2">
          {g.reports.map((r) => (
            <li key={r.document_id} className="flex flex-wrap items-start gap-x-3 gap-y-1 text-[13.5px] text-fg-2">
              <span className="min-w-0 flex-1 basis-[280px] text-pretty">{r.one_line}</span>
              <span className="flex shrink-0 items-center gap-3 text-[12px] text-fg-3">
                {r.date && <span>{date(r.date)}</span>}
                <SourceButton refs={r.refs} documentId={r.document_id} title={`${r.kind_label} report`} value={r.company} />
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-1.5 text-[13px] text-fg-3">No report of this kind received.</p>
      )}
      {g.received.length > 0 && (
        <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-fg-3">
          {g.received.map((x) => (
            <span key={x.key} className="inline-flex items-center gap-1">
              <CircleCheck className="size-3.5 text-ok" aria-hidden /> {x.label}
            </span>
          ))}
        </p>
      )}
    </section>
  );
}

function Expert({ e, claimId, canAct, i }: { e: ExpertInvoiceT; claimId: string; canAct: boolean; i: number }) {
  return (
    <NeedRow
      i={i}
      tone="warn"
      title={
        e.status === "fee_differs"
          ? `Expert invoice ${e.invoice ?? ""} is ${money(e.difference?.replace("-", ""), true)} ${e.difference?.startsWith("-") ? "below" : "above"} the fee the adjuster report states`
          : `Expert invoice ${e.invoice ?? ""} is not clearly tied to a reported expert`
      }
      detail={
        e.status === "fee_differs"
          ? `${e.vendor} bills ${money(e.amount, true)}; the report states ${money(e.fee, true)} for ${e.expert}. Review the engagement and scope. The invoice is not assumed invalid.`
          : `${e.vendor} looks like an expert fee, but the adjuster report does not name it. Review the engagement; the fee is not assumed invalid.`
      }
      proof={<SourceButton refs={[...e.refs, ...(e.expert_refs ?? [])]} documentId={e.document_id} title={`Invoice ${e.invoice ?? ""}`} value={e.amount} />}
    >
      {e.finding && canAct && <FindingActions f={e.finding} claimId={claimId} />}
    </NeedRow>
  );
}

export default function Supporting() {
  const c = useClaim();
  const canStage = useCanStage("supporting");
  const q = useSupportingView(c.id);
  const v = q.data;
  const dv = useDiscrepancies(c.id).data;
  const canAct = canStage && !!v?.can_review && !c.locked;

  // the findings the discrepancy cards carry (an expert fee that differs from its invoice is one of them)
  const onCards = new Set((dv ? [...dv.open, ...dv.decided].flatMap((x) => [x, ...x.also]) : []).map((x) => x.id));
  const missing = (v?.groups ?? []).flatMap((g) => (g.reported ? g.missing.map((m) => ({ ...m, peril: g.label })) : []));
  const experts = (v?.expert_invoices ?? [])
    .filter((e) => e.status === "fee_differs" || e.status === "not_tied")
    .filter((e) => !e.finding || (["open", "under_review"].includes(e.finding.status) && !onCards.has(e.finding.id)));
  const pending = v?.pending_reconciliation ?? [];
  const discOpen = dv?.counts.open_findings ?? 0;
  let k = 0;
  const extraNeeds = v && (
    <>
      {dv && dv.open.length > 0 && <DiscrepancyBlock v={dv} claimId={c.id} i={k++} />}
      {missing.length > 0 && (
        <ul>
          {missing.map((m) => (
            <NeedRow
              key={`${m.peril}-${m.key}`}
              i={k++}
              tone="warn"
              title={`${m.label} not received`}
              detail={`${m.peril}: this is usually part of the evidence. Request it, or note why it is not needed.`}
              meta={
                <Link to={`/claims/${c.id}/documents`} className="link">
                  Documents
                </Link>
              }
            />
          ))}
        </ul>
      )}
      {experts.length > 0 && (
        <ul>
          {experts.map((e) => (
            <Expert key={e.document_id} e={e} claimId={c.id} canAct={canAct} i={k++} />
          ))}
        </ul>
      )}
      {pending.length > 0 && (
        <ul>
          <NeedRow
            i={k++}
            tone="neutral"
            title={
              <span className="inline-flex items-center gap-2">
                <Hourglass className="size-4 text-fg-3" aria-hidden />
                {pending.length === 1 ? `Invoice ${pending[0]} is kept and waits for an estimate` : `${pending.length} invoices are kept and wait for an estimate`}
              </span>
            }
            detail="Reconciliation is pending until a comparable estimate or supported scope is available. Nothing is discarded or flagged meanwhile."
          />
        </ul>
      )}
    </>
  );
  const extraCount = discOpen + missing.length + experts.length + (pending.length > 0 ? 1 : 0);

  // nothing left to decide: the decided cards and the links to the other pages stay one fold away
  const discDone = dv && dv.open.length === 0 && (dv.decided.length > 0 || dv.elsewhere.length > 0) && (
    <section aria-label="Discrepancies" className="space-y-2">
      <DecidedFold cards={dv.decided} claimId={c.id} />
      <Elsewhere v={dv} claimId={c.id} className="px-1" />
    </section>
  );

  const reports = v && (
    <Card
      title="Supporting reports"
      subtitle={v.reports.length ? `${v.reports.length} received, grouped by peril. One line each; open the source for the full report.` : "No supporting report received yet"}
      icon={<FileSearch className="size-4" aria-hidden />}
      flush
    >
      {v.groups.length > 0 ? (
        <div className={cx("divide-y divide-line")}>
          {v.groups.map((g) => (
            <Group key={g.peril} g={g} />
          ))}
        </div>
      ) : (
        <p className="px-5 py-4 text-[13px] text-fg-3">
          {v.peril_label ? `Reported peril: ${v.peril_label}. ` : ""}Reports such as a plumber, fire, police or weather report appear here with a one-line summary and a link to the source.
        </p>
      )}
      <p className="border-t border-line px-5 py-2.5 text-[12px] text-fg-3">{v.estimate_untouched}</p>
    </Card>
  );

  return (
    <Financials
      title="Supporting reports & invoices"
      after={
        <>
          {discDone}
          {reports}
        </>
      }
      extraNeeds={extraNeeds}
      extraNeedsCount={extraCount}
    />
  );
}
