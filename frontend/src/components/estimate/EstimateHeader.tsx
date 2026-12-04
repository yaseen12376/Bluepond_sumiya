import { Download, Scale } from "lucide-react";
import { date, money } from "../../format";
import { estimateXlsxUrl } from "../../queries/estimate";
import type { EstimateReviewT, TotalT } from "../../types/estimate";
import { SourceButton } from "../Evidence";
import { Amount, Figure, Figures, Notice, btnClass } from "../ui";

const Total = ({ t, label, sub, i, tone }: { t: TotalT | undefined; label: string; sub?: string; i: number; tone?: string }) => (
  <Figure
    i={i}
    label={label}
    action={t?.refs?.length ? <SourceButton refs={t.refs} title={label} value={money(t.value, true)} /> : undefined}
    value={t?.value ? <Amount value={money(t.value, true)} className={tone} /> : <span className="text-[17px] font-medium text-fg-3">Not shown</span>}
    sub={t?.value && t.from === "lines" ? `Added up from the lines. ${sub ?? ""}` : sub}
  />
);

/** The estimate header (PRD v2.1 §11.1, §11.8): version picker, the headline totals with recoverable and non-recoverable
 * depreciation kept apart, and the Estimate of Loss comparison. Values are the estimate summary's, never the adjuster's scalar. */
export function EstimateHeader({
  d,
  onVersion,
  onCompare,
}: {
  d: EstimateReviewT;
  onVersion: (label: string) => void;
  onCompare: (label: string) => void;
}) {
  const t = d.totals;
  const sel = d.versions.find((v) => v.label === d.selected);
  const earlier = d.versions.filter((v) => d.versions.indexOf(v) < (sel ? d.versions.indexOf(sel) : 0));
  const dep = d.controls?.depreciation;
  const eol = d.controls?.eol;
  return (
    <div className="space-y-3">
      <div className="card flex flex-wrap items-center gap-x-5 gap-y-3 px-5 py-3.5">
        <label className="flex items-center gap-2.5">
          <span className="text-[13px] text-fg-3">Estimate version</span>
          <select aria-label="Estimate version" className="input h-9 w-auto min-w-[150px] py-0 pr-8 font-medium" value={d.selected ?? ""} onChange={(e) => onVersion(e.target.value)}>
            {d.versions.map((v) => (
              <option key={v.document_id} value={v.label}>
                {v.label}
                {v.current ? " (current)" : ""}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2.5">
          <span className="text-[13px] text-fg-3">Changes since</span>
          <select aria-label="Compare with" className="input h-9 w-auto min-w-[120px] py-0 pr-8" value={d.compare ?? ""} onChange={(e) => onCompare(e.target.value)} disabled={!earlier.length}>
            <option value="">Nothing</option>
            {earlier.map((v) => (
              <option key={v.document_id} value={v.label}>
                {v.label}
              </option>
            ))}
          </select>
        </label>
        {/* min-w-fit: on a phone the export link wraps to its own line instead of sliding over "Changes since" */}
        <div className="flex min-w-fit flex-1 flex-wrap items-center justify-end gap-2 text-xs text-fg-3">
          {sel?.estimate_id && <span className="mono-id chip">{sel.estimate_id}</span>}
          {sel?.date && <span>{date(sel.date)}</span>}
          <a href={estimateXlsxUrl(d.claim_id, d.selected)} download className={btnClass("secondary", "sm")} title="Export the findings of this estimate version to Excel">
            <Download className="size-3.5" /> Export findings (.xlsx)
          </a>
        </div>
      </div>

      <Figures cols={5}>
        <Total i={0} t={t?.rcv} label="RCV" sub={sel ? `${d.selected}, ${sel.lines} lines` : undefined} />
        <Total i={1} t={t?.rec_depreciation} label="Recoverable depreciation" sub="May be recoverable after qualifying repairs, under the policy terms" />
        <Total i={2} t={t?.nonrec_depreciation} label="Non-recoverable depreciation" sub="A separate deduction" />
        <Total i={3} t={t?.acv} label="ACV" />
        <Total i={4} t={t?.op} label="Overhead & profit" />
      </Figures>

      {dep && !dep.verified && (
        <Notice tone="info">
          Depreciation type not verified
          {dep.unlabelled ? (
            <>: {money(dep.unlabelled, true)} of depreciation shows neither the recoverable ( ) nor the non-recoverable &lt; &gt; mark</>
          ) : (
            ": the estimate does not label it"
          )}
          . It is not assumed to be either.
        </Notice>
      )}
      {dep?.checks.filter((c) => c.ok === false).map((c) => (
        <Notice key={c.kind} tone="warn">
          {c.label}: printed {money(c.printed, true)}, the lines marked this way add up to {money(c.lines, true)}.
        </Notice>
      ))}
      {eol && eol.status !== "missing" && (
        <Notice tone={eol.status === "mismatch" ? "warn" : eol.status === "match" ? "ok" : "info"}>
          <span className="inline-flex items-start gap-2">
            <Scale className="mt-0.5 size-4 shrink-0" aria-hidden />
            <span>
              <strong className="font-medium">{eol.status === "unable" ? "Estimate of Loss: Unable to Verify. " : "Estimate of Loss. "}</strong>
              {eol.reason}
              {eol.refs.length > 0 && (
                <>
                  {" "}
                  <SourceButton refs={eol.refs} title="Estimate of Loss (adjuster report)" value={money(eol.value, true)} />
                </>
              )}
            </span>
          </span>
        </Notice>
      )}
    </div>
  );
}
