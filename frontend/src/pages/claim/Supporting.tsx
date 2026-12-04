import { Link } from "react-router";
import { CircleCheck, FileSearch } from "lucide-react";
import { date, money } from "../../format";
import { DecidedFold, DiscrepancyBlock, Elsewhere } from "../../components/Discrepancy";
import { SourceButton } from "../../components/Evidence";
import { isOpenFinding } from "../../components/review";
import { byPerson, genericRow } from "../../components/reviewlist/ReviewList";
import type { ReviewGroupVM, ReviewRowVM, WaitingVM } from "../../components/reviewlist/model";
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

/** An expert invoice against the fee the adjuster report states, as one review row (calm review, 1 Dec 2026). */
function expertRow(e: ExpertInvoiceT): ReviewRowVM {
  const differs = e.status === "fee_differs";
  const base = {
    key: e.finding?.id ?? `expert-${e.document_id}`,
    tone: "warn" as const,
    name: `Expert invoice ${e.invoice ?? ""}`.trim(),
    reason: differs
      ? `${money(e.difference?.replace("-", ""), true)} ${e.difference?.startsWith("-") ? "below" : "above"} the fee in the adjuster report`
      : "Not clearly tied to a reported expert",
    amount: e.amount,
    panel: () => (
      <div className="space-y-2">
        <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">
          {differs
            ? `${e.vendor} bills ${money(e.amount, true)}; the report states ${money(e.fee, true)} for ${e.expert}. Review the engagement and scope. The invoice is not assumed invalid.`
            : `${e.vendor} looks like an expert fee, but the adjuster report does not name it. Review the engagement; the fee is not assumed invalid.`}
        </p>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <SourceButton refs={[...e.refs, ...(e.expert_refs ?? [])]} documentId={e.document_id} title={`Invoice ${e.invoice ?? ""}`} value={e.amount} />
        </div>
      </div>
    ),
  };
  return e.finding ? genericRow(e.finding, base) : { ...base, open: true };
}

export default function Supporting() {
  const c = useClaim();
  const q = useSupportingView(c.id);
  const v = q.data;
  const dq = useDiscrepancies(c.id);
  const dv = dq.data;

  // the findings the discrepancy cards carry (an expert fee that differs from its invoice is one of them)
  const onCards = new Set((dv ? [...dv.open, ...dv.decided].flatMap((x) => [x, ...x.also]) : []).map((x) => x.id));
  const missing = (v?.groups ?? []).flatMap((g) => (g.reported ? g.missing.map((m) => ({ ...m, peril: g.label })) : []));
  // an expert fee raised as a discrepancy shows on its card, not twice
  const experts = (v?.expert_invoices ?? [])
    .filter((e) => e.status === "fee_differs" || e.status === "not_tied")
    .filter((e) => !e.finding || (!onCards.has(e.finding.id) && (isOpenFinding(e.finding.status) || byPerson(e.finding))));
  const pending = v?.pending_reconciliation ?? [];
  const discOpen = dv?.counts.open_findings ?? 0;
  const extraGroups: ReviewGroupVM[] = experts.length
    ? [{ key: "experts", label: "Expert invoices", shared: "Each against the fee the adjuster report states", rows: experts.map(expertRow) }]
    : [];
  // not decisions: what is still to come in, outside the count and with no buttons
  const waiting: WaitingVM[] = [
    ...missing.map((m) => ({
      key: `${m.peril}-${m.key}`,
      text: (
        <>
          {m.label} not received <span className="text-fg-3">· {m.peril}. Request it, or note why it is not needed.</span>
        </>
      ),
      link: (
        <Link to={`/claims/${c.id}/documents`} className="link shrink-0 text-[12.5px]">
          Documents
        </Link>
      ),
    })),
    ...(pending.length
      ? [
          {
            key: "pending",
            text:
              (pending.length === 1 ? `Invoice ${pending[0]} waits for an estimate` : `${pending.length} invoices wait for an estimate`) +
              ". Reconciliation is pending; nothing is discarded or flagged meanwhile.",
          },
        ]
      : []),
  ];
  // the findings shown on a discrepancy card or an expert row stay out of the list's "Other checks"
  const shownHere = new Set([...onCards, ...experts.flatMap((e) => (e.finding ? [e.finding.id] : []))]);
  const extraNeeds = dv && dv.open.length > 0 ? <DiscrepancyBlock v={dv} claimId={c.id} i={0} /> : undefined;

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
      extraNeedsCount={discOpen}
      extraGroups={extraGroups}
      waiting={waiting}
      exclude={shownHere}
      // one skeleton until all three answers are in, so cards and counts do not jump in one after another
      loading={q.isPending || dq.isPending}
    />
  );
}
