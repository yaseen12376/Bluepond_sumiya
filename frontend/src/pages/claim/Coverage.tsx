import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, BookOpenText, CheckCheck, CalendarCheck2, CalendarX2, Droplets, FileText, Flag, ShieldCheck, Sparkles, UserRoundCheck } from "lucide-react";
import { api } from "../../api";
import type { ClauseT, CoverageItemT, CoverageViewT, FieldT } from "../../types";
import { date, money, titleCase } from "../../format";
import { SourceButton } from "../../components/Evidence";
import { FieldTable, FindingList } from "../../components/review";
import { StageBar, useCanStage } from "../../components/StageControls";
import { DecisionControl, type DecisionOption, StageTitle } from "../../components/decisions";
import { vars } from "../../components/motion";
import { btnClass, Button, Card, cx, Empty, ErrorBox, Kpi, Pill, Progress, ReasonModal, Skeleton, Tabs, type Tone } from "../../components/ui";
import { useAcceptProposals, useDocs } from "../../hooks";
import { SovLinks } from "../../components/intake";
import { useClaim } from "./ClaimLayout";

/** Every coverage decision asks for a rationale (PRD 5.5): it is what a later reviewer reads. */
const OPTIONS: DecisionOption[] = [
  { value: "covered", label: "Covered", tone: "green", reason: true },
  { value: "not_covered", label: "Not covered", tone: "red", reason: true },
  { value: "needs_review", label: "Needs review", tone: "amber", reason: true },
  { value: "not_applicable", label: "N/A", tone: "slate", reason: true },
];
const STATUS_TONE: Record<string, Tone> = { covered: "green", not_covered: "red", needs_review: "amber", not_applicable: "slate" };
const STATUS_LABEL: Record<string, string> = {
  covered: "Covered",
  not_covered: "Not covered",
  needs_review: "Needs review",
  not_applicable: "Not applicable",
};

const POLICY: { key: string; label: string; kind?: "money" }[] = [
  { key: "policy_number", label: "Policy number" },
  { key: "named_insured", label: "Named insured" },
  { key: "carrier", label: "Carrier" },
  { key: "valuation", label: "Valuation" },
  { key: "limit_building", label: "Building limit", kind: "money" },
  { key: "limit_contents", label: "Contents limit", kind: "money" },
  { key: "deductible", label: "Deductible", kind: "money" },
  { key: "mold_sublimit", label: "Fungus sub-limit", kind: "money" },
  { key: "business_income", label: "Business income" },
];

const RELEVANCE: Record<string, { label: string; tone: Tone }> = {
  supports: { label: "Supports coverage", tone: "green" },
  applies: { label: "Applies", tone: "blue" },
  potential: { label: "May apply", tone: "amber" },
  not_indicated: { label: "Not indicated", tone: "slate" },
};

/** Short names for the compact table; the full policy wording is the cell's tooltip. */
const SHORT_CATEGORY: Record<string, string> = {
  building: "Building",
  contents: "Contents",
  fungus: "Fungus sub-limit",
  business_income: "Business income",
  split: "Building + contents",
};

type TabKey = "summary" | "validation" | "clauses" | "source";

/** Display only: drop a repeated "ENDORSEMENT WD-01 -" prefix and soften ALL-CAPS policy headings to sentence case. */
function clauseTitle(ref: string, title: string): string {
  const esc = ref.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const t = title.replace(new RegExp(String.raw`^(endorsement\s+)?${esc}\s*[-–:]\s*`, "i"), "").trim() || title;
  if (t !== t.toUpperCase()) return t;
  const lower = t.toLowerCase();
  return lower.replace(/(^|[:.]\s+)([a-z])/g, (_m, p: string, c: string) => p + c.toUpperCase());
}

const shown = (f: FieldT | undefined, kind?: "money") => (f?.value ? (kind === "money" ? money(f.value) : f.value) : null);

function PolicySummary({ v, claimId }: { v: CoverageViewT; claimId: string }) {
  const F = new Map(v.fields.map((f) => [f.name, f]));
  const start = F.get("period_start");
  const end = F.get("period_end");
  const rows: { key: string; label: string; value: string | null; f?: FieldT; kind?: "money" }[] = [
    ...POLICY.slice(0, 3).map((p) => ({ ...p, value: shown(F.get(p.key), p.kind), f: F.get(p.key) })),
    {
      key: "period",
      label: "Policy period",
      value: start?.value || end?.value ? `${date(start?.value)} – ${date(end?.value)}` : null,
      f: start ?? end,
    },
    ...POLICY.slice(3).map((p) => ({ ...p, value: shown(F.get(p.key), p.kind), f: F.get(p.key) })),
  ];
  return (
    <Card
      title="Policy summary"
      icon={<FileText className="size-4 text-slate-400" />}
      subtitle={v.policy_document ? `${v.policy_document.filename} · ${v.policy_document.pages} pages` : undefined}
      className="h-full"
      flush
    >
      <dl className="divide-y divide-slate-100/90">
        {rows.map((r, i) => (
          <div key={r.key} className="reveal grid grid-cols-[124px_minmax(0,1fr)_auto] items-center gap-3 px-5 py-2.5" style={vars({ "--i": i })}>
            <dt className="text-[13px] text-slate-500">{r.label}</dt>
            <dd className={cx("min-w-0 truncate text-[13.5px] text-ink", r.kind === "money" && "num font-semibold")} title={r.value ?? undefined}>
              {r.value ?? <span className="font-normal text-slate-400">Not found</span>}
            </dd>
            <dd>{r.f && <SourceButton refs={r.f.refs} documentId={r.f.document_id} title={r.label} value={r.value} />}</dd>
          </div>
        ))}
      </dl>
      {v.policy_document && (
        <div className="border-t border-slate-100 px-5 py-3">
          <Link
            to={`/claims/${claimId}/documents/${v.policy_document.id}`}
            className="inline-flex items-center gap-1.5 text-[13px] font-medium text-brand-700 hover:text-brand-800"
          >
            <BookOpenText className="size-4" /> View policy document
          </Link>
        </div>
      )}
    </Card>
  );
}

/** Proposal, or the person's decision once there is one. */
function StatusCell({ item }: { item: CoverageItemT }) {
  const d = item.decision?.decision;
  const s = d ?? item.proposal.status;
  return (
    <span className="inline-flex flex-col items-end gap-0.5">
      <Pill tone={STATUS_TONE[s] ?? "slate"} dot>
        {STATUS_LABEL[s] ?? titleCase(s)}
      </Pill>
      <span className="text-[10.5px] text-slate-400">{d ? `decided by ${item.decision!.by}` : "rule proposal"}</span>
    </span>
  );
}

function ValidationPreview({ v, onOpen }: { v: CoverageViewT; onOpen: () => void }) {
  return (
    <Card
      title="Coverage validation"
      icon={<ShieldCheck className="size-4 text-slate-400" />}
      subtitle={`${v.decided} of ${v.items.length} decided`}
      actions={
        <button type="button" onClick={onOpen} className={btnClass("secondary", "sm")}>
          Decide items <ArrowRight className="size-3.5" />
        </button>
      }
      className="h-full"
      flush
    >
      <div className="max-h-[440px] overflow-y-auto">
        <table className="tbl w-full">
          <thead className="sticky top-0 z-10 bg-white">
            <tr>
              <th>Damaged item</th>
              <th>Coverage</th>
              <th className="text-right">Status</th>
            </tr>
          </thead>
          <tbody>
            {v.items.map((i, k) => (
              <tr key={i.subject} className="reveal" style={vars({ "--i": Math.min(k, 12) })}>
                <td>
                  <div className="font-medium text-ink">{i.label ?? "Unnamed item"}</div>
                  <div className="line-clamp-1 text-[11px] text-slate-500" title={i.location ?? undefined}>
                    {[i.item_id, i.location].filter(Boolean).join(" · ") || titleCase(i.source)}
                  </div>
                </td>
                <td className="whitespace-nowrap text-slate-600" title={i.category_label}>
                  {SHORT_CATEGORY[i.category] ?? i.category_label}
                </td>
                <td className="text-right">
                  <StatusCell item={i} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function Proposal({ v }: { v: CoverageViewT }) {
  const F = new Map(v.fields.map((f) => [f.name, f]));
  const n = (k: string) => v.counts[k] ?? 0;
  const ded = F.get("deductible")?.value;
  const parts = [
    `${n("covered")} of ${v.items.length} items are proposed covered under the active policy` +
      (ded ? `, subject to the ${money(ded)} deductible and policy limits.` : ", subject to the policy limits."),
    n("needs_review") && `${n("needs_review")} need a reviewer's decision.`,
    n("not_covered") && `${n("not_covered")} proposed not covered.`,
    n("not_applicable") && `${n("not_applicable")} not applicable.`,
  ].filter(Boolean);
  const warn = n("needs_review") > 0 || n("not_covered") > 0 || v.term.inside === false;
  return (
    <div
      className={cx(
        "reveal flex gap-3.5 rounded-[14px] p-4 ring-1 ring-inset",
        warn ? "bg-gradient-to-br from-amber-50 to-white ring-amber-600/15" : "bg-gradient-to-br from-emerald-50 to-white ring-emerald-600/15",
      )}
      style={vars({ "--i": 4 })}
    >
      <span
        className={cx(
          "grid size-9 shrink-0 place-items-center rounded-[10px] text-white",
          warn ? "bg-gradient-to-br from-amber-400 to-orange-600" : "bg-gradient-to-br from-emerald-400 to-emerald-600",
        )}
      >
        <Sparkles className="size-[17px]" />
      </span>
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2 text-[13.5px] font-semibold text-ink">
          Rule proposal <span className="chip mono-id font-normal">{v.rule_version}</span>
        </div>
        <p className="mt-1 text-[13px] text-pretty text-slate-700">{parts.join(" ")}</p>
        <p className="mt-1 text-[11.5px] text-slate-500">A proposal, not a decision. Each item is decided by a person, with a rationale.</p>
      </div>
    </div>
  );
}

function CauseTerm({ v }: { v: CoverageViewT }) {
  const t = v.term;
  const tags = [
    v.cause.sudden && "Sudden discharge",
    v.cause.water && "Water",
    v.cause.gradual && "Gradual",
    v.cause.flood && "Flood",
  ].filter(Boolean) as string[];
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="reveal card flex gap-3 p-4" style={vars({ "--i": 2 })}>
        <span
          className={cx(
            "grid size-9 shrink-0 place-items-center rounded-[10px] ring-1 ring-inset",
            t.inside === false ? "bg-red-50 text-red-600 ring-red-600/15" : t.inside ? "bg-emerald-50 text-emerald-600 ring-emerald-600/15" : "bg-slate-50 text-slate-400 ring-slate-400/20",
          )}
        >
          {t.inside === false ? <CalendarX2 className="size-[18px]" /> : <CalendarCheck2 className="size-[18px]" />}
        </span>
        <div className="min-w-0 flex-1">
          <div className="text-[13.5px] font-medium text-ink">
            {t.inside === null ? "Policy term not checked" : t.inside ? "Loss date inside the policy term" : "Loss date outside the policy term"}
          </div>
          <div className="mt-0.5 text-xs text-slate-500">
            Loss {date(t.loss_date)} · term {date(t.start)} – {date(t.end)}
          </div>
          {t.refs.length > 0 && <SourceButton refs={t.refs} title="Policy term" className="mt-1.5" />}
        </div>
      </div>
      <div className="reveal card flex gap-3 p-4" style={vars({ "--i": 3 })}>
        <span className="grid size-9 shrink-0 place-items-center rounded-[10px] bg-brand-50 text-brand-600 ring-1 ring-brand-600/15 ring-inset">
          <Droplets className="size-[18px]" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="line-clamp-2 text-[13.5px] font-medium text-ink" title={v.cause.text ?? undefined}>
            {v.cause.text ?? "Cause of loss not read yet"}
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-1">
            {v.cause.by && <span className="text-xs text-slate-500">per {v.cause.by === "adjuster" ? "the adjuster" : v.cause.by}</span>}
            {tags.map((x) => (
              <span key={x} className="chip">
                {x}
              </span>
            ))}
            {v.cause.refs.length > 0 && <SourceButton refs={v.cause.refs} title="Cause of loss" value={v.cause.text} />}
          </div>
        </div>
      </div>
    </div>
  );
}

const SETTLED = new Set(["covered", "not_covered", "not_applicable"]); // "needs review" proposals are decided one by one

function ValidationTable({ v, claimId, canAct }: { v: CoverageViewT; claimId: string; canAct: boolean }) {
  const pct = v.items.length ? Math.round((v.decided / v.items.length) * 100) : 0;
  const ready = v.items.filter((i) => !i.decision && SETTLED.has(i.proposal.status));
  const left = v.items.filter((i) => !i.decision).length - ready.length;
  const [bulk, setBulk] = useState(false);
  const acc = useAcceptProposals(claimId);
  return (
    <Card
      title="Coverage validation"
      subtitle="The rule set proposes; you decide each item. Every decision needs a rationale and is kept in the audit trail."
      icon={<ShieldCheck className="size-4 text-slate-400" />}
      actions={
        <div className="flex flex-wrap items-center gap-3">
          {canAct && ready.length > 0 && (
            <Button variant="subtle" size="sm" onClick={() => setBulk(true)}>
              <CheckCheck className="size-3.5" /> Accept {ready.length} proposal{ready.length === 1 ? "" : "s"}
            </Button>
          )}
          <div className="flex w-44 flex-col gap-1">
            <span className="text-right text-xs text-slate-500 tabular">
              {v.decided} of {v.items.length} decided
            </span>
            <Progress value={pct} tone={pct === 100 ? "bg-emerald-500" : "bg-brand-500"} />
          </div>
        </div>
      }
      flush
    >
      <ReasonModal
        open={bulk}
        title={`Accept ${ready.length} rule proposal${ready.length === 1 ? "" : "s"}`}
        confirmLabel={`Accept ${ready.length}`}
        busy={acc.isPending}
        error={acc.error}
        onClose={() => {
          setBulk(false);
          acc.reset();
        }}
        onSubmit={(reason) => acc.mutate({ subjects: ready.map((i) => i.subject), rationale: reason }, { onSuccess: () => setBulk(false) })}
        description={
          <>
            <p>Each item below becomes your decision, with this rationale, as its own entry in the audit trail.</p>
            <ul className="mt-3 max-h-56 divide-y divide-slate-100 overflow-y-auto rounded-lg ring-1 ring-slate-200">
              {ready.map((i) => (
                <li key={i.subject} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium text-slate-800">{i.label}</span>
                    <span className="block truncate text-xs text-slate-500" title={i.proposal.rationale}>
                      {i.proposal.rationale}
                    </span>
                  </span>
                  <Pill tone={STATUS_TONE[i.proposal.status] ?? "slate"}>{i.proposal.label}</Pill>
                </li>
              ))}
            </ul>
            {left > 0 && (
              <p className="mt-2 text-xs text-amber-800">
                {left} item{left === 1 ? "" : "s"} the rules could not settle stay{left === 1 ? "s" : ""} for you to decide one by one.
              </p>
            )}
          </>
        }
      />
      {!v.items.length ? (
        <Empty icon={<ShieldCheck className="size-6" />} title="Nothing to validate yet">
          Items appear once the adjuster's inventory and the policy are read.
        </Empty>
      ) : (
        <div className="overflow-x-auto">
          <table className="tbl tbl-hover w-full">
            <thead>
              <tr>
                <th>Item</th>
                <th>Coverage</th>
                <th>Rule proposal</th>
                <th className="text-right">Decision</th>
              </tr>
            </thead>
            <tbody>
              {v.items.map((i, k) => {
                const label = [i.item_id, i.label].filter(Boolean).join(" ") || i.subject;
                return (
                  <tr key={i.subject} className="reveal align-top" style={vars({ "--i": Math.min(k, 12) })}>
                    <td className="min-w-[220px]">
                      <div className="flex items-start gap-2.5">
                        {i.item_id ? (
                          <span className="mono-id mt-px shrink-0 rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
                            {i.item_id}
                          </span>
                        ) : (
                          <span className="mt-px shrink-0 rounded-md bg-brand-50 px-1.5 py-0.5 text-[11px] font-medium text-brand-700">
                            {titleCase(i.source)}
                          </span>
                        )}
                        <div className="min-w-0">
                          <div className="font-medium text-ink">{i.label ?? "Unnamed item"}</div>
                          <div className="mt-0.5 line-clamp-2 text-xs text-slate-500" title={[i.location, i.detail].filter(Boolean).join(" · ")}>
                            {[i.location, i.detail].filter(Boolean).join(" · ") || "—"}
                          </div>
                          {i.evidence_refs.length > 0 && (
                            <SourceButton refs={i.evidence_refs} title={label} value={i.label} label="Evidence" className="mt-1" />
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="min-w-[150px]">
                      <div className="text-slate-700">{i.category_label}</div>
                      {i.limit && (
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
                          {i.limit.label}
                          {i.limit.amount && <span className="num font-medium text-slate-700">{money(i.limit.amount)}</span>}
                          {i.limit.refs.length > 0 && <SourceButton refs={i.limit.refs} title={i.limit.label} value={money(i.limit.amount)} />}
                        </div>
                      )}
                    </td>
                    <td className="max-w-[340px] min-w-[220px]">
                      <Pill tone={STATUS_TONE[i.proposal.status] ?? "slate"}>{i.proposal.label}</Pill>
                      <p className="mt-1 line-clamp-3 text-xs text-pretty text-slate-600" title={i.proposal.rationale}>
                        {i.proposal.rationale}
                      </p>
                      {i.proposal.refs.length > 0 && (
                        <SourceButton refs={i.proposal.refs} title={`Proposal: ${label}`} value={i.proposal.label} className="mt-1" />
                      )}
                    </td>
                    <td className="text-right">
                      <DecisionControl
                        claimId={claimId}
                        stage="coverage"
                        subject={i.subject}
                        options={OPTIONS}
                        current={i.decision}
                        canDecide={canAct}
                        itemLabel={label}
                        proposal={`${i.proposal.label}. ${i.proposal.rationale}`}
                      />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function ClauseCard({ c, i }: { c: ClauseT; i: number }) {
  const rel = RELEVANCE[c.relevance] ?? { label: titleCase(c.relevance), tone: "slate" as Tone };
  return (
    <article
      className={cx("reveal card flex flex-col p-4", c.relevance === "potential" && "ring-1 ring-amber-500/25", c.relevance === "supports" && "ring-1 ring-emerald-500/20")}
      style={vars({ "--i": Math.min(i, 10) })}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mono-id rounded-md bg-navy-900 px-1.5 py-0.5 text-[11px] font-medium text-white">{c.ref}</span>
            <span className="chip">{titleCase(c.type)}</span>
          </div>
          <h3 className="mt-2 text-[14px] leading-snug font-semibold text-ink" title={c.title}>
            {clauseTitle(c.ref, c.title)}
          </h3>
        </div>
        <Pill tone={rel.tone} dot>
          {rel.label}
        </Pill>
      </div>
      {c.note && <p className="mt-2 text-[13px] text-pretty text-slate-600">{c.note}</p>}
      {c.parts.length > 0 && (
        <ul className="mt-3 space-y-1.5 border-t border-slate-100 pt-3">
          {c.parts.map((p) => (
            <li key={p.output_id} className="text-xs text-slate-500">
              {p.title && <span className="font-medium text-slate-700">{p.title}: </span>}
              {p.summary}
            </li>
          ))}
        </ul>
      )}
      <div className="mt-auto flex justify-end pt-3">
        <SourceButton refs={c.refs} title={`${c.ref} ${c.title}`} />
      </div>
    </article>
  );
}

export default function Coverage() {
  const c = useClaim();
  const canStage = useCanStage("coverage");
  const [params, setParams] = useSearchParams();
  const tab = (["summary", "validation", "clauses", "source"].includes(params.get("tab") ?? "") ? params.get("tab") : "summary") as TabKey;
  const setTab = (t: TabKey) => setParams(t === "summary" ? {} : { tab: t }, { replace: true });
  const q = useQuery({
    queryKey: ["claim", c.id, "coverage"],
    queryFn: () => api.get<CoverageViewT>(`/api/claims/${c.id}/coverage`),
  });
  const docs = useDocs(c.id);
  if (q.isPending)
    return (
      <div className="space-y-5">
        <Skeleton className="h-12 w-[420px]" />
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {[0, 1, 2, 3].map((k) => (
            <Skeleton key={k} className="h-[108px]" />
          ))}
        </div>
        <Skeleton className="h-96" />
      </div>
    );
  if (q.error || !q.data) return <ErrorBox error={q.error} />;
  const v = q.data;
  const canAct = canStage && v.can_decide && !c.locked;
  const n = (k: string) => v.counts[k] ?? 0;
  const undecided = v.items.length - v.decided;
  const open = v.findings.filter((f) => f.status === "open").length;
  const relevant = v.clauses.filter((x) => x.relevance !== "not_indicated").length;

  return (
    <div className="space-y-5">
      <StageTitle
        icon={<ShieldCheck />}
        title="Policy & coverage review"
        sub="Policy terms read from the policy, each cited. The rule set proposes coverage for each item; you decide."
        right={
          <>
            {v.policy_document && (
              <Link to={`/claims/${c.id}/documents/${v.policy_document.id}`} className={btnClass("secondary", "sm")}>
                <BookOpenText className="size-3.5" /> Policy
              </Link>
            )}
            <Pill status={v.stage.status} dot />
          </>
        }
      />

      <SovLinks docs={docs.data ?? []} claimId={c.id} />

      {!v.policy_document ? (
        <div className="card">
          <Empty
            icon={<FileText className="size-6" />}
            title="No policy on this claim yet"
            action={
              <Link to={`/claims/${c.id}/documents`} className={btnClass("secondary")}>
                Go to Documents
              </Link>
            }
          >
            When the policy is uploaded and read, its limits, deductible and clauses appear here with their sources.
          </Empty>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi i={0} id="cov-covered" label="Proposed covered" tone="green" value={n("covered")} sub={`of ${v.items.length} items`} icon={<ShieldCheck />} />
            <Kpi
              i={1}
              id="cov-review"
              label="Flagged for review"
              tone="amber"
              value={n("needs_review") + n("not_covered")}
              sub={n("not_covered") ? `${n("not_covered")} proposed not covered` : "Rules could not settle these"}
              icon={<Flag />}
              onClick={() => setTab("validation")}
            />
            <Kpi
              i={2}
              id="cov-decided"
              label="Decided by a reviewer"
              tone="blue"
              value={v.decided}
              sub={undecided ? `${undecided} to go` : "All decided"}
              icon={<UserRoundCheck />}
              onClick={() => setTab("validation")}
            />
            <Kpi
              i={3}
              id="cov-clauses"
              label="Clauses in play"
              tone="violet"
              value={relevant}
              sub={`of ${v.clauses.length} read from the policy`}
              icon={<BookOpenText />}
              onClick={() => setTab("clauses")}
            />
          </div>

          <Tabs<TabKey>
            value={tab}
            onChange={setTab}
            tabs={[
              { key: "summary", label: "Policy summary" },
              { key: "validation", label: "Coverage validation", count: undecided || undefined, tone: undecided ? "amber" : undefined },
              { key: "clauses", label: "Exclusions & endorsements", count: v.clauses.length || undefined },
              { key: "source", label: "Source document" },
            ]}
          />

          {tab === "summary" && (
            <div className="space-y-4">
              <CauseTerm v={v} />
              <div className="grid items-stretch gap-4 lg:grid-cols-12 *:min-w-0">
                <div className="lg:col-span-5">
                  <PolicySummary v={v} claimId={c.id} />
                </div>
                <div className="flex flex-col gap-4 lg:col-span-7">
                  <ValidationPreview v={v} onOpen={() => setTab("validation")} />
                </div>
              </div>
              <Proposal v={v} />
              <Card
                title="Findings"
                subtitle="Rules flag, a person decides"
                icon={<Flag className="size-4 text-slate-400" />}
                actions={<Pill tone={open ? "amber" : "green"}>{open ? `${open} open` : "None open"}</Pill>}
                flush
              >
                <div className="p-5">
                  <FindingList findings={v.findings} claimId={c.id} canAct={canAct} />
                </div>
              </Card>
            </div>
          )}

          {tab === "validation" && <ValidationTable v={v} claimId={c.id} canAct={canAct} />}

          {tab === "clauses" &&
            (v.clauses.length ? (
              <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {v.clauses.map((cl, i) => (
                  <ClauseCard key={cl.ref} c={cl} i={i} />
                ))}
              </div>
            ) : (
              <div className="card">
                <Empty icon={<BookOpenText className="size-6" />} title="No clauses read from the policy">
                  Exclusions and endorsements appear here once the policy wording is read.
                </Empty>
              </div>
            ))}

          {tab === "source" && (
            <Card
              title={v.policy_document.filename}
              icon={<FileText className="size-4 text-slate-400" />}
              subtitle="Fields read from the policy. Check, accept or correct each one; corrections are kept next to the machine reading."
              actions={
                <Link to={`/claims/${c.id}/documents/${v.policy_document.id}`} className={btnClass("secondary", "sm")}>
                  Open document
                </Link>
              }
              flush
            >
              <FieldTable fields={v.fields} claimId={c.id} canReview={canAct} />
            </Card>
          )}
        </>
      )}

      <StageBar
        claimId={c.id}
        stage="coverage"
        status={v.stage.status}
        completedAt={v.stage.completed_at}
        note={v.stage.note}
        locked={c.locked}
        hint={
          <span className={cx(undecided || open ? "text-amber-800" : "text-slate-600")}>
            {undecided || open
              ? [undecided && `${undecided} item${undecided === 1 ? "" : "s"} to decide`, open && `${open} finding${open === 1 ? "" : "s"} open`]
                  .filter(Boolean)
                  .join(" · ")
              : "All items decided. Decisions save as you go."}
          </span>
        }
      />
    </div>
  );
}
