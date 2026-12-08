import { useState } from "react";
import { date, money, plural } from "../../format";
import { SourceButton } from "../../components/Evidence";
import { FindingHow, ReviewList } from "../../components/reviewlist/ReviewList";
import { findingRow, firstSentence, quickOn, readingsGroup, stageProgress, type ReviewGroupVM, type WaitingVM } from "../../components/reviewlist/model";
import { isDone, StageBar, useCanStage } from "../../components/StageControls";
import { StageScreen } from "../../components/StageScreen";
import { BridgeProof, BridgeTable } from "../../components/finance";
import { Amount, Card, cx, ErrorBox, Figure, Pill, Skeleton } from "../../components/ui";
import { useSolView } from "../../queries/settlement";
import type { BridgeRowT, SolVersionT } from "../../types/settlement";
import { useClaim } from "./ClaimLayout";
import { SettlementViews } from "../../components/SettlementViews";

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

  // calm review (2 Dec 2026): one row per line that differs, decided as its finding; the server's count for the stage
  // (the tracker and the sign-off bar read it too) is these rows plus the statement's readings. Which statement is the
  // latest is a check of the ledger, not a decision, so it waits outside the count, as a line whose finding the rules
  // have not written yet does.
  const st = c.stages.find((x) => x.key === "sol");
  const lines: ReviewGroupVM = {
    key: "bridge",
    label: "Lines that differ from the app",
    shared: "Each line of the Statement of Loss against the app's own figures: the estimate, the policy and the payment records.",
    rows: exceptions.flatMap((r) => {
      const f = r.finding;
      if (!f) return [];
      return [
        findingRow(f, {
          tone: r.status === "flag" ? "danger" : "warn",
          name: r.label,
          full: `${r.label}: ${r.reason}`,
          reason: firstSentence(r.reason),
          deduct: false, // a Statement of Loss line is not leakage
          panel: () => <BridgeProof r={r} claimId={c.id} doc="Statement of Loss" />,
          how: () => <FindingHow f={f} />,
        }),
      ];
    }),
  };
  const reads = readingsGroup(c.id, st);
  const groups = [lines, ...(reads ? [reads] : [])].filter((g) => g.rows.length);
  const waiting: WaitingVM[] = [
    ...(v.ambiguity
      ? [
          {
            key: "latest",
            text: (
              <>
                <span className="font-medium text-fg">Which statement is the latest?</span> {v.ambiguity}
              </>
            ),
          },
        ]
      : []),
    ...exceptions.filter((r) => !r.finding).map((r) => ({ key: r.key, text: `${r.label}: waiting for the rules to record this line.` })),
  ];
  const progress = stageProgress(c.stages, "sol");
  const openRows = groups.reduce((n, g) => n + g.rows.filter((r) => r.open).length, 0);
  const readN = (st?.readings ?? []).reduce((n, d) => n + d.n, 0);
  const lineN = (progress ? progress.open : openRows) - readN;
  const needsCount = openRows;

  const lead = !latest
    ? "No Statement of Loss has been received. When one is uploaded and read, its bridge is compared with the estimate, the policy and the payment records."
    : [
        `Statement of Loss ${latest.label}${latest.status ? ` (${STATUS_LABEL[latest.status].toLowerCase()})` : ""}${v.versions.length > 1 ? `, ${plural(v.versions.length - 1, "earlier version")} superseded` : ""}.`,
        lineN > 0
          ? `${plural(lineN, "line")} ${lineN === 1 ? "differs" : "differ"} from the app's own figures and ${lineN === 1 ? "needs" : "need"} a decision.`
          : exceptions.length > 0
            ? "Every line that differs from the app's own figures is decided."
            : "Every line agrees with the app's own figures.",
        readN > 0 && `${plural(readN, "reading")} of the statement to check.`,
        unable.length > 0 && `${plural(unable.length, "line")} could not be verified.`,
      ]
        .filter(Boolean)
        .join(" ");

  return (
    <StageScreen
      checks={{ claimId: c.id, stage: c.stages.find((s) => s.key === "sol") }}
      title="Statement of Loss"
      reviewTitle="Statement of Loss – Review"
      views={<SettlementViews c={c} here="sol" />}
      status={v.stage.status}
      lead={lead}
      needsCount={needsCount}
      progress={progress}
      list={<ReviewList dock claimId={c.id} groups={groups} canAct={canAct} quick={quickOn(c.stages)} waiting={waiting} />}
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
          progress={progress}
          hint={
            progress && progress.total > 0 ? (
              unable.length > 0 && <span className="text-fg-3">· {plural(unable.length, "line")} could not be verified</span>
            ) : (
              <span className={cx(openRows ? "text-warn" : "text-fg-2")}>
                {!latest ? "No Statement of Loss received" : openRows ? `${plural(openRows, "line")} to decide` : "Every line agrees or is decided"}
              </span>
            )
          }
        />
      }
    />
  );
}
