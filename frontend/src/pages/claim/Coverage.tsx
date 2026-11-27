import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { BookOpenText, CalendarCheck2, CalendarX2, CheckCheck, Droplets, FileText } from "lucide-react";
import { api } from "../../api";
import type { ClauseT, CoverageItemT, CoverageViewT, FieldT } from "../../types";
import { andList, date, money, plural, titleCase } from "../../format";
import { SourceButton } from "../../components/Evidence";
import { FieldTable, FindingList, isOpenFinding } from "../../components/review";
import { isDone, StageBar, useCanStage } from "../../components/StageControls";
import { DecisionControl, type DecisionOption } from "../../components/decisions";
import { NeedBlock, NeedRow, OutOf, scrollToDetails, StageScreen } from "../../components/StageScreen";
import { vars } from "../../components/motion";
import { Amount, btnClass, Button, Card, cx, Empty, ErrorBox, Figure, Pill, Progress, ReasonModal, Skeleton, Tabs, type Tone } from "../../components/ui";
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

/* Old keys stay valid (summary, validation, source) so earlier links still open the right place. */
type TabKey = "summary" | "validation" | "clauses" | "source" | "findings";
const TABS: TabKey[] = ["summary", "validation", "clauses", "source", "findings"];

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
      title="Policy"
      subtitle={v.policy_document ? `${v.policy_document.filename} · ${plural(v.policy_document.pages, "page")}` : undefined}
      actions={
        v.policy_document && (
          <Link to={`/claims/${claimId}/documents/${v.policy_document.id}`} className="link inline-flex items-center gap-1.5 text-[13px]">
            <BookOpenText className="size-3.5" aria-hidden /> Open
          </Link>
        )
      }
      className="h-full"
      flush
    >
      <dl className="divide-y divide-line">
        {rows.map((r, i) => (
          <div key={r.key} className="reveal grid grid-cols-[124px_minmax(0,1fr)_auto] items-center gap-3 px-5 py-2.5" style={vars({ "--i": i })}>
            <dt className="text-[13px] text-fg-3">{r.label}</dt>
            <dd className={cx("min-w-0 truncate text-[13.5px] text-fg", r.kind === "money" && "num font-semibold")} title={r.value ?? undefined}>
              {r.value ?? <span className="font-normal text-fg-3">Not found</span>}
            </dd>
            <dd>{r.f && <SourceButton refs={r.f.refs} documentId={r.f.document_id} title={r.label} value={r.value} />}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

/** The loss date against the policy term, and the cause of loss as read: two plain rows, each with its source. */
function CauseTerm({ v }: { v: CoverageViewT }) {
  const t = v.term;
  const tags = [v.cause.sudden && "Sudden discharge", v.cause.water && "Water", v.cause.gradual && "Gradual", v.cause.flood && "Flood"].filter(Boolean) as string[];
  const TermIcon = t.inside === false ? CalendarX2 : CalendarCheck2;
  return (
    <Card title="Loss" className="h-full" flush>
      <dl className="divide-y divide-line">
        <div className="reveal flex items-start gap-3 px-5 py-3.5" style={vars({ "--i": 1 })}>
          <TermIcon aria-hidden className={cx("mt-0.5 size-[18px] shrink-0", t.inside === false ? "text-danger" : t.inside ? "text-ok" : "text-fg-3")} />
          <div className="min-w-0 flex-1">
            <dt className="text-[13.5px] font-medium text-fg">
              {t.inside === null ? "Policy term not checked" : t.inside ? "Loss date inside the policy term" : "Loss date outside the policy term"}
            </dt>
            <dd className="mt-0.5 text-xs text-fg-3">
              Loss {date(t.loss_date)} · term {date(t.start)} – {date(t.end)}
            </dd>
          </div>
          {t.refs.length > 0 && <SourceButton refs={t.refs} title="Policy term" />}
        </div>
        <div className="reveal flex items-start gap-3 px-5 py-3.5" style={vars({ "--i": 2 })}>
          <Droplets aria-hidden className="mt-0.5 size-[18px] shrink-0 text-fg-3" />
          <div className="min-w-0 flex-1">
            <dt className="line-clamp-2 text-[13.5px] font-medium text-fg" title={v.cause.text ?? undefined}>
              {v.cause.text ?? "Cause of loss not read yet"}
            </dt>
            <dd className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-fg-3">
              {v.cause.by && <span>per {v.cause.by === "adjuster" ? "the adjuster" : v.cause.by}</span>}
              {tags.map((x) => (
                <span key={x} className="chip">
                  {x}
                </span>
              ))}
            </dd>
          </div>
          {v.cause.refs.length > 0 && <SourceButton refs={v.cause.refs} title="Cause of loss" value={v.cause.text} />}
        </div>
      </dl>
    </Card>
  );
}

const SETTLED = new Set(["covered", "not_covered", "not_applicable"]); // "needs review" proposals are decided one by one

/** Accept the rule proposals the rules could settle, with one rationale; each still becomes its own decision. */
function AcceptProposals({ ready, left, claimId }: { ready: CoverageItemT[]; left: number; claimId: string }) {
  const [open, setOpen] = useState(false);
  const acc = useAcceptProposals(claimId);
  if (!ready.length) return null;
  return (
    <>
      <Button variant="subtle" size="sm" onClick={() => setOpen(true)}>
        <CheckCheck className="size-3.5" /> Accept {plural(ready.length, "proposal")}
      </Button>
      <ReasonModal
        open={open}
        title={`Accept ${plural(ready.length, "rule proposal")}`}
        confirmLabel={`Accept ${ready.length}`}
        busy={acc.isPending}
        error={acc.error}
        onClose={() => {
          setOpen(false);
          acc.reset();
        }}
        onSubmit={(reason) => acc.mutate({ subjects: ready.map((i) => i.subject), rationale: reason }, { onSuccess: () => setOpen(false) })}
        description={
          <>
            <p>Each item below becomes your decision, with this rationale, as its own entry in the audit trail.</p>
            <ul className="mt-3 max-h-56 divide-y divide-line overflow-y-auto rounded-lg shadow-[0_0_0_1px_var(--bd)]">
              {ready.map((i) => (
                <li key={i.subject} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium text-fg">{i.label}</span>
                    <span className="block truncate text-xs text-fg-3" title={i.proposal.rationale}>
                      {i.proposal.rationale}
                    </span>
                  </span>
                  <Pill tone={STATUS_TONE[i.proposal.status] ?? "slate"}>{i.proposal.label}</Pill>
                </li>
              ))}
            </ul>
            {left > 0 && (
              <p className="mt-2 text-xs text-warn">
                {plural(left, "item")} the rules could not settle stay{left === 1 ? "s" : ""} for you to decide one by one.
              </p>
            )}
          </>
        }
      />
    </>
  );
}

function ItemsTable({ items, claimId, canAct }: { items: CoverageItemT[]; claimId: string; canAct: boolean }) {
  return (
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
          {items.map((i, k) => {
            const label = [i.item_id, i.label].filter(Boolean).join(" ") || i.subject;
            return (
              <tr key={i.subject} className="reveal align-top" style={vars({ "--i": Math.min(k, 12) })}>
                <td className="min-w-[220px]">
                  <div className="flex items-start gap-2.5">
                    <span className="mono-id mt-px shrink-0 rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">
                      {i.item_id || titleCase(i.source)}
                    </span>
                    <div className="min-w-0">
                      <div className="font-medium text-fg">{i.label ?? "Unnamed item"}</div>
                      <div className="mt-0.5 line-clamp-2 text-xs text-fg-3" title={[i.location, i.detail].filter(Boolean).join(" · ")}>
                        {[i.location, i.detail].filter(Boolean).join(" · ") || "—"}
                      </div>
                      {i.evidence_refs.length > 0 && <SourceButton refs={i.evidence_refs} title={label} value={i.label} label="Evidence" className="mt-1" />}
                    </div>
                  </div>
                </td>
                <td className="min-w-[150px]">
                  <div className="text-fg-2">{i.category_label}</div>
                  {i.limit && (
                    <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-fg-3">
                      {i.limit.label}
                      {i.limit.amount && <span className="num font-medium text-fg-2">{money(i.limit.amount)}</span>}
                      {i.limit.refs.length > 0 && <SourceButton refs={i.limit.refs} title={i.limit.label} value={money(i.limit.amount)} />}
                    </div>
                  )}
                </td>
                <td className="max-w-[340px] min-w-[220px]">
                  <Pill tone={STATUS_TONE[i.proposal.status] ?? "slate"}>{i.proposal.label}</Pill>
                  <p className="mt-1 line-clamp-3 text-xs text-pretty text-fg-2" title={i.proposal.rationale}>
                    {i.proposal.rationale}
                  </p>
                  {i.proposal.refs.length > 0 && <SourceButton refs={i.proposal.refs} title={`Proposal: ${label}`} value={i.proposal.label} className="mt-1" />}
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
  );
}

function ClauseCard({ c, i }: { c: ClauseT; i: number }) {
  const rel = RELEVANCE[c.relevance] ?? { label: titleCase(c.relevance), tone: "slate" as Tone };
  return (
    <article className="reveal card flex flex-col p-4" style={vars({ "--i": Math.min(i, 10) })}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mono-id rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2 ring-1 ring-line ring-inset">{c.ref}</span>
            <span className="text-[11.5px] text-fg-3">{titleCase(c.type)}</span>
          </div>
          <h3 className="mt-2 text-[14px] leading-snug font-semibold text-fg" title={c.title}>
            {clauseTitle(c.ref, c.title)}
          </h3>
        </div>
        <Pill tone={rel.tone} dot>
          {rel.label}
        </Pill>
      </div>
      {c.note && <p className="mt-2 text-[13px] text-pretty text-fg-2">{c.note}</p>}
      {c.parts.length > 0 && (
        <ul className="mt-3 space-y-1.5 border-t border-line pt-3">
          {c.parts.map((p) => (
            <li key={p.output_id} className="text-xs text-fg-3">
              {p.title && <span className="font-medium text-fg-2">{p.title}: </span>}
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
  const tab = (TABS.includes(params.get("tab") as TabKey) ? params.get("tab") : "summary") as TabKey;
  const setTab = (t: TabKey) => setParams(t === "summary" ? {} : { tab: t }, { replace: true });
  const [detailsOpen, setDetailsOpen] = useState(() => params.has("tab"));
  const openTab = (t: TabKey) => {
    setTab(t);
    setDetailsOpen(true);
    scrollToDetails();
  };
  const q = useQuery({
    queryKey: ["claim", c.id, "coverage"],
    queryFn: () => api.get<CoverageViewT>(`/api/claims/${c.id}/coverage`),
  });
  const docs = useDocs(c.id);
  if (q.isPending)
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Skeleton className="h-6 w-48" />
          <Skeleton className="h-4 w-[30rem] max-w-full" />
        </div>
        <Skeleton className="h-56" />
        <Skeleton className="h-[92px]" />
      </div>
    );
  if (q.error || !q.data) return <ErrorBox error={q.error} />;
  const v = q.data;
  const canAct = canStage && v.can_decide && !c.locked;
  const n = (k: string) => v.counts[k] ?? 0;
  const F = new Map(v.fields.map((f) => [f.name, f]));
  const ded = F.get("deductible")?.value;
  const building = F.get("limit_building")?.value;
  const undecided = v.items.filter((i) => !i.decision);
  // the ones the rules could not settle first, then the proposals a person only has to confirm
  const toDecide = [...undecided].sort((a, b) => Number(SETTLED.has(a.proposal.status)) - Number(SETTLED.has(b.proposal.status)));
  const ready = undecided.filter((i) => SETTLED.has(i.proposal.status));
  const openFindings = v.findings.filter((f) => isOpenFinding(f.status));
  const toCheck = v.fields.filter((f) => f.needs_review && f.review_status === "unreviewed");
  const relevant = v.clauses.filter((x) => x.relevance !== "not_indicated").length;
  const outside = v.term.inside === false;
  const done = isDone(v.stage.status);
  const pct = v.items.length ? Math.round((v.decided / v.items.length) * 100) : 0;

  const open = [
    undecided.length > 0 && `${plural(undecided.length, "item")} to decide`,
    openFindings.length > 0 && `${plural(openFindings.length, "finding")} open`,
    toCheck.length > 0 && `${plural(toCheck.length, "policy field")} to check`,
  ].filter(Boolean) as string[];
  const lead = !v.policy_document
    ? "No policy on this claim yet. Once it is uploaded and read, its limits, deductible and clauses appear here with their sources."
    : !v.items.length
      ? "Nothing to decide yet. Items appear once the adjuster's inventory and the policy are read."
      : [
          outside && `The loss date (${date(v.term.loss_date)}) is outside the policy term.`,
          `${n("covered")} of ${plural(v.items.length, "item")} proposed covered${ded ? `, subject to the ${money(ded)} deductible` : ""}.`,
          open.length ? `${andList(open)}.` : done ? "Every item is decided." : "Every item is decided. Ready to sign off.",
        ]
          .filter(Boolean)
          .join(" ");

  let k = 0;
  const needs = (
    <>
      {outside && (
        <ul>
          <NeedRow
            tone="danger"
            i={k++}
            title="Loss date is outside the policy term"
            detail={`Loss ${date(v.term.loss_date)} · term ${date(v.term.start)} – ${date(v.term.end)}. Decide each item with this in mind.`}
            proof={v.term.refs.length > 0 ? <SourceButton refs={v.term.refs} title="Policy term" /> : null}
          />
        </ul>
      )}
      {toDecide.length > 0 && (
        <NeedBlock
          title={`${plural(toDecide.length, "item")} to decide`}
          i={k++}
          actions={canAct && <AcceptProposals ready={ready} left={undecided.length - ready.length} claimId={c.id} />}
        >
          <ItemsTable items={toDecide} claimId={c.id} canAct={canAct} />
        </NeedBlock>
      )}
      {openFindings.length > 0 && <FindingList inset findings={openFindings} claimId={c.id} canAct={canAct} />}
      {toCheck.length > 0 && (
        <NeedBlock title={`${plural(toCheck.length, "policy field")} to check`} i={k++}>
          <FieldTable fields={toCheck} claimId={c.id} canReview={canAct} />
        </NeedBlock>
      )}
    </>
  );
  const needsCount = (outside ? 1 : 0) + toDecide.length + openFindings.length + toCheck.length;

  return (
    <StageScreen
      title="Coverage"
      status={v.stage.status}
      lead={lead}
      aside={
        v.policy_document && (
          <Link to={`/claims/${c.id}/documents/${v.policy_document.id}`} className={btnClass("secondary", "sm")}>
            <BookOpenText className="size-3.5" aria-hidden /> Policy
          </Link>
        )
      }
      before={<SovLinks docs={docs.data ?? []} claimId={c.id} />}
      needs={v.policy_document ? needs : <NoPolicy claimId={c.id} />}
      needsCount={v.policy_document ? needsCount : 1}
      allClear={done ? null : `Nothing here needs you. All ${plural(v.items.length, "item")} decided.`}
      figures={
        v.policy_document && (
          <>
            <Figure
              i={0}
              label="Proposed covered"
              value={<OutOf n={n("covered")} of={v.items.length} />}
              sub={
                n("not_covered")
                  ? `${n("not_covered")} proposed not covered`
                  : n("needs_review")
                    ? `${n("needs_review")} the rules could not settle`
                    : v.items.length
                      ? "The rules settled every item"
                      : "No items yet"
              }
              onClick={() => openTab("validation")}
              title="Show every item and its proposal"
            />
            <Figure
              i={1}
              label="Decided"
              value={<OutOf n={v.decided} of={v.items.length} />}
              sub={undecided.length ? `${undecided.length} to go` : v.items.length ? "All decided" : "Nothing to decide"}
              extra={<Progress value={pct} tone={pct === 100 ? "bg-ok" : "bg-accent-solid"} className="mt-2.5" />}
              onClick={() => openTab("validation")}
              title="Show every item and its decision"
            />
            <Figure
              i={2}
              label="Deductible"
              value={ded ? <Amount value={money(ded, true)} /> : <span className="text-fg-3">Not found</span>}
              sub={building ? `Building limit ${money(building)}` : undefined}
              onClick={() => openTab("summary")}
              title="Show the policy terms"
            />
            <Figure
              i={3}
              label="Clauses in play"
              value={<OutOf n={relevant} of={v.clauses.length} />}
              sub="Exclusions and endorsements that may apply"
              onClick={() => openTab("clauses")}
              title="Show the clauses read from the policy"
            />
          </>
        )
      }
      detailsSummary={v.policy_document ? "The policy terms, every item, the clauses, the fields read and every finding" : undefined}
      detailsOpen={detailsOpen}
      onDetailsOpen={setDetailsOpen}
      details={
        v.policy_document ? (
          <>
            <Tabs<TabKey>
              value={tab}
              onChange={setTab}
              tabs={[
                { key: "summary", label: "Policy and loss" },
                { key: "validation", label: "All items", count: v.items.length || undefined },
                { key: "clauses", label: "Clauses", count: v.clauses.length || undefined },
                { key: "source", label: "Fields read" },
                { key: "findings", label: "Findings", count: v.findings.length || undefined },
              ]}
            />
            <div key={tab} className="anim-fade">
              {tab === "summary" && (
                <div className="grid items-stretch gap-4 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] *:min-w-0">
                  <PolicySummary v={v} claimId={c.id} />
                  <CauseTerm v={v} />
                </div>
              )}
              {tab === "validation" && (
                <Card
                  title="All items"
                  subtitle={`Rule set ${v.rule_version} proposes; a person decides each item, with a rationale kept in the audit trail.`}
                  actions={canAct && <AcceptProposals ready={ready} left={undecided.length - ready.length} claimId={c.id} />}
                  flush
                >
                  {!v.items.length ? (
                    <Empty title="Nothing to validate yet">Items appear once the adjuster's inventory and the policy are read.</Empty>
                  ) : (
                    <ItemsTable items={v.items} claimId={c.id} canAct={canAct} />
                  )}
                </Card>
              )}
              {tab === "clauses" &&
                (v.clauses.length ? (
                  <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                    {v.clauses.map((cl, i) => (
                      <ClauseCard key={cl.ref} c={cl} i={i} />
                    ))}
                  </div>
                ) : (
                  <div className="card">
                    <Empty title="No clauses read from the policy">Exclusions and endorsements appear here once the policy wording is read.</Empty>
                  </div>
                ))}
              {tab === "source" && (
                <Card title="Fields read from the policy" subtitle="Check, accept or correct each one. Corrections are kept next to the machine reading." flush>
                  <FieldTable fields={v.fields} claimId={c.id} canReview={canAct} />
                </Card>
              )}
              {tab === "findings" && (
                <Card title="Findings" subtitle="Rules flag, a person decides">
                  <FindingList findings={v.findings} claimId={c.id} canAct={canAct} />
                </Card>
              )}
            </div>
          </>
        ) : null
      }
      bar={
        <StageBar
          claimId={c.id}
          stage="coverage"
          status={v.stage.status}
          completedAt={v.stage.completed_at}
          note={v.stage.note}
          locked={c.locked}
          hint={
            <span className={cx(undecided.length || openFindings.length ? "text-warn" : "text-fg-2")}>
              {undecided.length || openFindings.length
                ? [undecided.length && `${plural(undecided.length, "item")} to decide`, openFindings.length && `${plural(openFindings.length, "finding")} open`]
                    .filter(Boolean)
                    .join(" · ")
                : "All items decided. Decisions save as you go."}
            </span>
          }
        />
      }
    />
  );
}

/** Shown in Needs you while the claim has no policy: the one thing to do is upload it. */
function NoPolicy({ claimId }: { claimId: string }) {
  return (
    <ul>
      <NeedRow
        tone="accent"
        title="No policy on this claim yet"
        detail="Upload the policy in Documents. When it is read, its limits, deductible and clauses appear here, each with its source."
        actions={
          <Link to={`/claims/${claimId}/documents`} className={btnClass("secondary", "sm")}>
            <FileText className="size-3.5" aria-hidden /> Open documents
          </Link>
        }
      />
    </ul>
  );
}
