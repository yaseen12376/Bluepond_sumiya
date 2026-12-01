import { CircleCheck } from "lucide-react";
import { money, titleCase } from "../../format";
import type { FindingT } from "../../types";
import type { EstimateReviewT, RuleOutcome, RuleResultT } from "../../types/estimate";
import { SourceButton } from "../Evidence";
import { FindingActions, isOpenFinding } from "../review";
import { NeedRow } from "../StageScreen";
import { Pill, type Tone } from "../ui";
import { LineActions } from "./ActionPanel";
import type { EstDraftApi } from "./draft";
import type { EstLineT } from "../../types/estimate";

const OUTCOME: Record<RuleOutcome, { label: string; tone: Tone }> = {
  pass: { label: "Passed", tone: "green" },
  flag: { label: "Flag", tone: "amber" },
  review: { label: "Review", tone: "sky" },
  unable: { label: "Unable to verify", tone: "slate" },
  missing: { label: "Not found", tone: "slate" },
  na: { label: "Not applicable", tone: "slate" },
};
const EXTRA = (f: FindingT) => f.code.startsWith("EST.X") || f.code === "EST.manual";

/** Every open exception of the estimate, with its proof and the action panel. The ten legacy rules and the extra
 * controls (R&R vs D&R, depreciation, Estimate of Loss) share one list: nothing that passed is shown here. */
export function openExceptions(d: EstimateReviewT): number {
  const hits = d.rules.flatMap((r) => r.hits).filter((h) => !h.finding || isOpenFinding(h.finding.status)).length;
  return hits + d.findings.filter((f) => EXTRA(f) && isOpenFinding(f.status)).length;
}

export function RuleExceptions({
  d,
  claimId,
  canEdit,
  draft,
  onEdit,
  start = 0,
}: {
  d: EstimateReviewT;
  claimId: string;
  canEdit: boolean;
  draft: EstDraftApi;
  onEdit: (l: EstLineT) => void;
  start?: number;
}) {
  const lineOf = (id: string | null) => (id ? d.lines.find((l) => l.output_id === id) : undefined);
  let i = start;
  return (
    <ul>
      {d.rules.flatMap((r) =>
        r.hits
          .filter((h) => !h.finding || isOpenFinding(h.finding.status))
          .map((h) => {
            const l = lineOf(h.output_id);
            return (
              <NeedRow
                key={`${r.id}-${h.line ?? "h"}-${h.title}`}
                i={i++}
                tone={h.severity === "low" ? "accent" : "warn"}
                title={h.title}
                detail={h.detail}
                meta={
                  <span>
                    Rule {r.no} · {r.name}
                  </span>
                }
                proof={<SourceButton refs={h.refs} documentId={l?.document_id} title={h.title} value={h.value ? money(h.value, true) : undefined} />}
                actions={l ? <LineActions line={draft.view(l)} refs={h.refs} canEdit={canEdit} draft={draft} onEdit={onEdit} /> : undefined}
              >
                {h.finding && canEdit && <FindingActions f={h.finding} claimId={claimId} />}
              </NeedRow>
            );
          }),
      )}
      {d.findings
        .filter((f) => EXTRA(f) && isOpenFinding(f.status))
        .map((f) => (
          <NeedRow
            key={f.id}
            i={i++}
            tone={f.severity === "low" || f.severity === "info" ? "accent" : "warn"}
            title={f.title}
            detail={f.detail}
            meta={<span>{f.origin === "manual" ? "Added by a reviewer" : titleCase(f.code.replace("EST.", ""))}</span>}
            proof={<SourceButton refs={f.refs} title={f.title} />}
          >
            {canEdit && <FindingActions f={f} claimId={claimId} />}
          </NeedRow>
        ))}
    </ul>
  );
}

/** All checks in one ledger: what each rule looked at and what it found, passes included (the folded view). */
export function RuleLedger({ rules }: { rules: RuleResultT[] }) {
  return (
    <ul className="divide-y divide-line">
      {rules.map((r) => {
        const o = OUTCOME[r.outcome] ?? OUTCOME.review;
        return (
          <li key={r.id} className="flex flex-wrap items-start gap-x-4 gap-y-1 px-5 py-3 sm:px-6">
            <span className="num w-5 shrink-0 pt-0.5 text-[12px] text-fg-3">{r.no}</span>
            <div className="min-w-0 flex-1 basis-[260px]">
              <div className="text-[13.5px] font-medium text-fg">{r.name}</div>
              <div className="text-[12.5px] text-fg-3">Legacy trigger: {r.trigger}</div>
              <div className="mt-0.5 text-[13px] text-fg-2">{r.reason}</div>
            </div>
            <Pill tone={o.tone}>{r.outcome === "pass" && <CircleCheck className="size-3.5" aria-hidden />} {o.label}</Pill>
          </li>
        );
      })}
    </ul>
  );
}
