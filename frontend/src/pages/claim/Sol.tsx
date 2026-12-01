import { useState } from "react";
import { Link } from "react-router";
import { ArrowRight } from "lucide-react";
import { date, money, plural } from "../../format";
import { SourceButton } from "../../components/Evidence";
import { FindingActions } from "../../components/review";
import { isDone, StageBar, useCanStage } from "../../components/StageControls";
import { NeedRow, StageScreen } from "../../components/StageScreen";
import { BridgeTable, RowChip } from "../../components/finance";
import { Amount, btnClass, Card, cx, ErrorBox, Figure, Pill, Skeleton } from "../../components/ui";
import { useSolView } from "../../queries/settlement";
import type { BridgeRowT, SolVersionT } from "../../types/settlement";
import { useClaim } from "./ClaimLayout";

/** Stage 6, Statement of Loss (PRD v2.1 §13). The latest version is reconciled line by line to the app's own figures. */

const STATUS_LABEL: Record<string, string> = { draft: "Draft", preliminary: "Preliminary", approved: "Approved", final: "Final", revised: "Revised" };

function Versions({ versions }: { versions: SolVersionT[] }) {
  return (
    <Card title="Version history" subtitle="The latest version is the one reconciled; earlier versions are kept as superseded" flush>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-[13px]">
          <thead className="border-b border-line text-[11.5px] tracking-wide text-fg-3 uppercase">
            <tr>
              <th className="px-5 py-2 font-medium">Version</th>
              <th className="px-3 py-2 font-medium">Date</th>
              <th className="px-3 py-2 font-medium">Status</th>
              <th className="px-3 py-2 text-right font-medium">Estimate amount</th>
              <th className="px-3 py-2 text-right font-medium">Net payable</th>
              <th className="px-5 py-2 font-medium">Source</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {versions.map((v) => (
              <tr key={v.document_id} className={cx(v.superseded && "text-fg-3")}>
                <td className="px-5 py-2.5">
                  <span className="font-medium text-fg">{v.label}</span>{" "}
                  {v.latest ? <Pill tone="green">Latest</Pill> : <Pill tone="slate">Superseded</Pill>}
                </td>
                <td className="px-3 py-2.5">{date(v.date)}</td>
                <td className="px-3 py-2.5">{v.status ? STATUS_LABEL[v.status] : (v.version_text ?? "—")}</td>
                <td className="num px-3 py-2.5 text-right">
                  {money(v.basis, true)}
                  {v.estimate_version && <span className="ml-1.5 text-[11px] text-fg-3">estimate {v.estimate_version}</span>}
                </td>
                <td className="num px-3 py-2.5 text-right">{money(v.net, true)}</td>
                <td className="px-5 py-2.5">
                  <SourceButton refs={v.refs} documentId={v.document_id} title={`Statement of Loss ${v.label}`} value={v.net} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function Need({ r, claimId, canAct, i }: { r: BridgeRowT; claimId: string; canAct: boolean; i: number }) {
  return (
    <NeedRow
      i={i}
      tone={r.status === "flag" ? "danger" : "warn"}
      title={
        <span className="flex flex-wrap items-center gap-2">
          {r.label} <RowChip status={r.status} />
        </span>
      }
      detail={r.reason}
      proof={r.refs.length > 0 ? <SourceButton refs={r.refs} title={r.label} value={r.sol} /> : undefined}
      meta={
        <span className="num">
          SOL {money(r.sol, true)} · App {money(r.app, true)}
          {r.difference && r.difference !== "0.00" ? ` · Difference ${money(r.difference, true)}` : ""}
        </span>
      }
      actions={
        r.link && (
          <Link to={`/claims/${claimId}/${r.link}`} className={btnClass("secondary", "sm")}>
            Open <ArrowRight className="size-3.5" />
          </Link>
        )
      }
    >
      {r.finding && canAct && <FindingActions f={r.finding} claimId={claimId} />}
    </NeedRow>
  );
}

export default function Sol() {
  const c = useClaim();
  const canStage = useCanStage("sol");
  const q = useSolView(c.id);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const v = q.data;
  if (q.isPending)
    return (
      <div className="space-y-5">
        <Skeleton className="h-6 w-56" />
        <Skeleton className="h-4 w-[30rem] max-w-full" />
        <Skeleton className="h-48" />
      </div>
    );
  if (q.error || !v) return <ErrorBox error={q.error} />;

  const canAct = canStage && v.can_review && !c.locked;
  const exceptions = v.bridge.filter((r) => r.status === "flag" || r.status === "review");
  const unable = v.bridge.filter((r) => r.status === "unable");
  const net = v.bridge.find((r) => r.key === "net");
  const latest = v.latest;
  const done = isDone(v.stage.status);
  const needsCount = exceptions.length + (v.ambiguity ? 1 : 0);

  const lead = !latest
    ? "No Statement of Loss has been received. When one is uploaded and read, its bridge is compared with the estimate, the policy and the payment records."
    : [
        `Statement of Loss ${latest.label}${latest.status ? ` (${STATUS_LABEL[latest.status].toLowerCase()})` : ""}${v.versions.length > 1 ? `, ${plural(v.versions.length - 1, "earlier version")} superseded` : ""}.`,
        exceptions.length > 0
          ? `${plural(exceptions.length, "line")} differ from the app's own figures and need a decision.`
          : "Every line agrees with the app's own figures.",
        unable.length > 0 && `${plural(unable.length, "line")} could not be verified.`,
      ]
        .filter(Boolean)
        .join(" ");

  const needs = (
    <>
      {v.ambiguity && (
        <ul>
          <NeedRow tone="warn" title="Which statement is the latest?" detail={v.ambiguity} i={0} />
        </ul>
      )}
      {exceptions.length > 0 && (
        <ul className="divide-y divide-line">
          {exceptions.map((r, i) => (
            <Need key={r.key} r={r} claimId={c.id} canAct={canAct} i={i + 1} />
          ))}
        </ul>
      )}
    </>
  );

  return (
    <StageScreen
      title="Statement of Loss"
      status={v.stage.status}
      lead={lead}
      needs={needs}
      needsCount={needsCount}
      allClear={done ? null : latest ? `Nothing here needs you. ${v.counts.pass} lines pass${unable.length ? `, ${unable.length} could not be verified` : ""}.` : "No Statement of Loss to review yet."}
      figureCols={4}
      figures={
        latest && (
          <>
            <Figure i={0} label="SOL net payable" value={<Amount value={money(latest.net, true)} />} sub={`${latest.label} · ${date(latest.date)}`} />
            <Figure
              i={1}
              label="Net rebuilt by the app"
              value={net?.app ? <Amount value={money(net.app, true)} /> : <span className="text-fg-3">—</span>}
              sub="From the estimate, policy and payments"
            />
            <Figure
              i={2}
              label="Difference"
              value={net?.difference ? <Amount value={money(net.difference, true)} /> : <span className="text-fg-3">—</span>}
              sub={net?.status === "pass" ? "None beyond $1.00" : "SOL minus the app's net"}
            />
            <Figure i={3} label="Lines" value={`${v.counts.pass} / ${v.bridge.length}`} sub={`${v.counts.flag} flag · ${v.counts.review} review · ${v.counts.unable} unable`} />
          </>
        )
      }
      detailsSummary="Every line of the bridge, the version history and how participation is treated"
      detailsOpen={detailsOpen}
      onDetailsOpen={setDetailsOpen}
      details={
        latest && (
          <>
            <Card
              title="Bridge: estimate to net payable"
              subtitle={`Statement of Loss ${latest.label} against ${v.estimate ? `estimate ${v.estimate.label}` : "the estimate"}, the policy and the payment records`}
              flush
            >
              <BridgeTable rows={v.bridge} claimId={c.id} canAct={canAct} />
            </Card>
            {v.participation?.pct != null && (
              <p className="rounded-xl bg-surface px-4 py-3 text-[13px] text-fg-2 shadow-[var(--shadow-card)]">
                <span className="font-medium text-fg">Participation {v.participation.pct}%.</span> {v.participation.note}
              </p>
            )}
            <Versions versions={v.versions} />
          </>
        )
      }
      bar={
        <StageBar
          claimId={c.id}
          stage="sol"
          status={v.stage.status}
          completedAt={v.stage.completed_at}
          note={v.stage.note}
          locked={c.locked}
          hint={
            <span className={cx(exceptions.length ? "text-warn" : "text-fg-2")}>
              {!latest ? "No Statement of Loss received" : exceptions.length ? `${plural(exceptions.length, "line")} to decide` : "Every line agrees or is decided"}
            </span>
          }
        />
      }
    />
  );
}
