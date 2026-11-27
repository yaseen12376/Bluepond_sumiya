import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { Camera, FileText, Images } from "lucide-react";
import { api } from "../../api";
import type { AdjusterViewT, FieldT, FindingT, InventoryItemT, ReserveT } from "../../types";
import { andList, date, money, plural, titleCase } from "../../format";
import { SourceButton } from "../../components/Evidence";
import { FieldTable, FindingList, isOpenFinding } from "../../components/review";
import { isDone, StageBar, useCanStage } from "../../components/StageControls";
import { sevColor } from "../../components/PhotoViewer";
import { DecisionControl, type DecisionOption, OutcomeIcon, outcomeTone, VarianceGauge } from "../../components/decisions";
import { NeedBlock, NeedRow, OutOf, scrollToDetails, StageScreen } from "../../components/StageScreen";
import { vars } from "../../components/motion";
import { Amount, btnClass, Card, cx, Empty, ErrorBox, Figure, Pill, Skeleton, Tabs } from "../../components/ui";
import { useClaim } from "./ClaimLayout";

const OPTIONS: DecisionOption[] = [
  { value: "confirmed", label: "Confirm", tone: "green", reason: false },
  { value: "needs_evidence", label: "Needs evidence", tone: "amber", reason: true },
  { value: "rejected", label: "Reject", tone: "red", reason: true },
];

const SUMMARY: { key: string; label: string; sub?: string; kind?: "money" | "date"; clamp?: boolean }[] = [
  { key: "adjuster_name", label: "Adjuster", sub: "organization" },
  { key: "inspection_date", label: "Inspection", kind: "date", sub: "inspection_method" },
  { key: "date_of_loss", label: "Date of loss", kind: "date" },
  { key: "cause_of_loss", label: "Cause of loss", clamp: true },
  { key: "damage_scope", label: "Damage scope", clamp: true },
  { key: "recommended_reserve", label: "Recommended reserve", kind: "money" },
];

/** Display only: the API sends exact decimal strings, the browser never does money arithmetic. */
const signed = (s: string) => (s.startsWith("-") ? `−${money(s.slice(1))}` : `+${money(s)}`);
const signedPct = (s: string | null) => (s === null ? "—" : `${s.startsWith("-") ? `−${s.slice(1)}` : `+${s}`}%`);

const GROUPS: { key: string; label: string; note?: string }[] = [
  { key: "comparison", label: "FNOL vs adjuster" },
  { key: "scope", label: "Scope" },
  { key: "evidence", label: "Evidence gaps" },
  { key: "reserve", label: "Reserve" },
  {
    key: "authenticity",
    label: "Photo review signals",
    note: "Signals for a person to check, such as capture dates or editing software. They are not conclusions about the claim.",
  },
];
const KNOWN = new Set(GROUPS.map((g) => g.key));

function grouped(findings: FindingT[]) {
  return [
    ...GROUPS.map((g) => ({ ...g, items: findings.filter((f) => f.category === g.key) })),
    { key: "other", label: "Other", note: undefined, items: findings.filter((f) => !KNOWN.has(f.category ?? "")) },
  ].filter((g) => g.items.length);
}

type TabKey = "report" | "inventory" | "reserve" | "findings";
const TABS: TabKey[] = ["report", "inventory", "reserve", "findings"];

function show(f: FieldT | undefined, kind?: "money" | "date"): string | null {
  if (!f?.value) return null;
  return kind === "money" ? money(f.value) : kind === "date" ? date(f.value) : f.value;
}

function ReportSummary({ v, claimId }: { v: AdjusterViewT; claimId: string }) {
  const F = new Map(v.fields.map((f) => [f.name, f]));
  return (
    <Card
      title="Report"
      subtitle={v.report ? `${v.report.filename} · ${plural(v.report.pages, "page")}` : undefined}
      actions={
        v.report && (
          <Link to={`/claims/${claimId}/documents/${v.report.id}`} className="link text-[13px]">
            Open
          </Link>
        )
      }
      className="h-full"
      flush
    >
      <dl className="divide-y divide-line">
        {SUMMARY.map((s, i) => {
          const f = F.get(s.key);
          const sub = s.sub ? F.get(s.sub) : undefined;
          const shown = show(f, s.kind);
          return (
            <div key={s.key} className="reveal grid grid-cols-[118px_minmax(0,1fr)_auto] items-start gap-3 px-5 py-2.5" style={vars({ "--i": i })}>
              <dt className="pt-px text-[13px] text-fg-3">{s.label}</dt>
              <dd className="min-w-0 text-[13.5px] text-fg">
                {shown ? (
                  <span className={cx(s.kind === "money" ? "num text-[15px] font-semibold" : "", s.clamp && "line-clamp-2")} title={f?.value ?? undefined}>
                    {shown}
                  </span>
                ) : (
                  <span className="text-fg-3">Not in the report</span>
                )}
                {sub?.value && (
                  <span className="mt-0.5 line-clamp-1 block text-xs text-fg-3" title={sub.value}>
                    {sub.value}
                  </span>
                )}
                {f?.needs_review && f.review_status === "unreviewed" && <span className="mt-0.5 block text-[11px] text-warn">Needs review</span>}
              </dd>
              <dd>{f && <SourceButton refs={f.refs} documentId={f.document_id} title={s.label} value={shown} />}</dd>
            </div>
          );
        })}
      </dl>
    </Card>
  );
}

/* Photo captions sit on the image itself, so their colours are fixed (not theme tokens, which flip in dark mode). */
function PhotoStack({ v, claimId }: { v: AdjusterViewT; claimId: string }) {
  const shown = v.photos.slice(0, 2);
  if (!shown.length)
    return (
      <div className="card grid h-full place-items-center">
        <Empty icon={<Camera className="size-6" />} title="No damage photos yet">
          Upload photos on the Documents tab to compare them with the report.
        </Empty>
      </div>
    );
  return (
    <div className="grid h-full min-h-[300px] grid-rows-2 gap-3">
      {shown.map((p, i) => (
        <Link
          key={p.document_id}
          to={`/claims/${claimId}/photos?photo=${p.document_id}`}
          className="group reveal relative overflow-hidden rounded-[14px] bg-[#0e1117] shadow-[var(--shadow-card)]"
          style={vars({ "--i": 2 + i })}
          title={`Open ${p.filename}`}
        >
          <img
            src={p.thumb}
            alt={`Damage photo ${p.filename}`}
            className="absolute inset-0 size-full object-cover transition-transform duration-700 ease-[var(--ease-spring-soft)] group-hover:scale-[1.04]"
          />
          <span className="absolute inset-x-0 bottom-0 truncate bg-gradient-to-t from-[rgb(8_11_17/0.78)] to-transparent px-3 pt-8 pb-2 text-[11px] font-medium text-[rgb(255_255_255/0.92)]">
            {p.filename}
          </span>
          {i === shown.length - 1 && v.photos.length > shown.length && (
            <span className="absolute top-2.5 right-2.5 inline-flex items-center gap-1 rounded-md bg-[rgb(8_11_17/0.66)] px-2 py-0.5 text-[11px] font-medium text-[rgb(255_255_255/0.95)] backdrop-blur-sm">
              <Images className="size-3" aria-hidden /> +{v.photos.length - shown.length} more
            </span>
          )}
        </Link>
      ))}
    </div>
  );
}

function Comparison({ v }: { v: AdjusterViewT }) {
  return (
    <Card title="FNOL vs adjuster" subtitle="What was reported, next to what was inspected" className="h-full" flush>
      <ul className="divide-y divide-line">
        {v.comparison.map((c, i) => (
          <li key={c.key} className="reveal flex gap-3 px-5 py-3" style={vars({ "--i": 3 + i })}>
            <OutcomeIcon outcome={c.outcome} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span className="text-[13.5px] font-medium text-fg">{c.label}</span>
                <Pill tone={outcomeTone(c.outcome)}>{c.outcome_label}</Pill>
              </div>
              <p className="mt-0.5 text-xs text-pretty text-fg-2">{c.summary}</p>
              {c.details.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-x-2.5 gap-y-1">
                  {c.details.map((d, k) => (
                    <span key={k} title={d.text} className={cx("mono-id text-[11.5px]", d.kind === "added" ? "text-warn" : "text-danger")}>
                      {d.kind === "added" ? "+" : "−"} {d.item ?? d.text}
                    </span>
                  ))}
                </div>
              )}
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                {c.fnol.refs.length > 0 && <SourceButton refs={c.fnol.refs} title={`FNOL: ${c.label}`} value={c.fnol.text} label="FNOL" />}
                {c.adjuster.refs.length > 0 && <SourceButton refs={c.adjuster.refs} title={`Adjuster report: ${c.label}`} value={c.adjuster.text} label="Report" />}
              </div>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Severity({ s }: { s: string }) {
  return (
    <span className="mt-1 inline-flex items-center gap-1.5 text-xs font-medium text-fg-2">
      <span aria-hidden className="size-2 rounded-full" style={{ background: sevColor(s) }} />
      {titleCase(s)}
    </span>
  );
}

function PhotoEvidence({ it, claimId }: { it: InventoryItemT; claimId: string }) {
  const inFile = new Set(it.photo_ids_in_file);
  return (
    <div className="space-y-1.5">
      {it.photo_ids.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {it.photo_ids.map((p) => (
            <span
              key={p}
              className={cx("chip mono-id", !inFile.has(p) && "text-warn")}
              title={inFile.has(p) ? `${p} is in the claim file` : `${p} is cited in the report but is not in the claim file`}
            >
              {!inFile.has(p) && <span aria-hidden className="size-1.5 rounded-full bg-warn" />}
              {p}
            </span>
          ))}
        </div>
      )}
      {it.suggested_photos.length > 0 && (
        <div className="flex items-center gap-2">
          <div className="flex -space-x-2">
            {it.suggested_photos.map((s) => (
              <Link
                key={s.document_id}
                to={`/claims/${claimId}/photos?photo=${s.document_id}`}
                title={`AI match, not reviewed: ${[s.component, s.damage_type].filter(Boolean).join(", ")} in ${s.filename}`}
                className="relative block size-8 overflow-hidden rounded-lg bg-surface-3 ring-2 ring-[var(--sf)] transition-transform duration-200 hover:z-10 hover:scale-[1.15]"
              >
                <img src={s.thumb} alt={`Possible match: ${s.filename}`} className="size-full object-cover" />
                {s.severity && (
                  <span className="absolute right-0.5 bottom-0.5 size-1.5 rounded-full ring-1 ring-[rgb(255_255_255/0.9)]" style={{ background: sevColor(s.severity) }} />
                )}
              </Link>
            ))}
          </div>
          <span className="text-[11px] whitespace-nowrap text-fg-3">AI match</span>
        </div>
      )}
      {!it.photo_ids.length && !it.suggested_photos.length && <span className="text-xs text-fg-3">No photo</span>}
    </div>
  );
}

function InventoryTable({ items, claimId, canAct }: { items: InventoryItemT[]; claimId: string; canAct: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className="tbl tbl-hover w-full">
        <thead>
          <tr>
            <th>Item</th>
            <th>Location</th>
            <th>Damage</th>
            <th className="text-right">Measured</th>
            <th>Photos</th>
            <th className="text-right">Decision</th>
          </tr>
        </thead>
        <tbody>
          {items.map((it, i) => {
            const val = it.values;
            const label = [it.item_id, val.component].filter(Boolean).join(" ") || `Row ${it.row}`;
            return (
              <tr key={it.subject} className={cx("reveal align-top", it.pre_existing && "bg-warn-soft/40")} style={vars({ "--i": Math.min(i, 12) })}>
                <td className="min-w-[230px]">
                  <div className="flex items-start gap-2.5">
                    <span
                      className={cx("mono-id mt-px shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-medium", it.item_id ? "bg-surface-3 text-fg-2" : "bg-warn-soft text-warn")}
                      title={it.item_id ? undefined : "No item id was read for this row"}
                    >
                      {it.item_id ?? `Row ${it.row}`}
                    </span>
                    <div className="min-w-0">
                      <div className="font-medium text-fg">{val.component ?? "—"}</div>
                      {it.continuation.length > 0 && (
                        <div
                          className="mt-0.5 text-[11px] text-fg-3"
                          title="A wrapped line of the report table that the model read as its own row. It is shown here instead of as an item."
                        >
                          Next line: “{it.continuation.map((c) => c.text).join(" ")}”
                        </div>
                      )}
                      {(it.pre_existing || (it.needs_review && it.review_status === "unreviewed")) && (
                        <div className="mt-1 flex flex-wrap gap-1">
                          {it.pre_existing && (
                            <Pill tone="amber" dot>
                              Pre-existing noted
                            </Pill>
                          )}
                          {it.needs_review && it.review_status === "unreviewed" && <Pill tone="slate">Check the reading</Pill>}
                        </div>
                      )}
                    </div>
                  </div>
                </td>
                <td className="min-w-[140px] text-fg-2">{val.location ?? "—"}</td>
                <td className="min-w-[170px]">
                  <div className="text-fg-2">{val.damage_type ?? "—"}</div>
                  {val.severity && <Severity s={val.severity} />}
                </td>
                <td className="num text-right whitespace-nowrap text-fg-2">{val.measured ?? "—"}</td>
                <td className="min-w-[130px]">
                  <PhotoEvidence it={it} claimId={claimId} />
                </td>
                <td className="text-right">
                  <DecisionControl claimId={claimId} stage="adjuster" subject={it.subject} options={OPTIONS} current={it.decision} canDecide={canAct} itemLabel={label} />
                  <div className="mt-1.5 flex justify-end">
                    <SourceButton refs={it.refs} documentId={it.document_id} title={label} value={val.component} />
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function ReserveCard({ r }: { r: ReserveT }) {
  return (
    <Card title="Reserve check" subtitle={`${r.basis} · band ±${r.band_pct}%`} actions={r.refs.length > 0 && <SourceButton refs={r.refs} title="Recommended reserve" value={money(r.amount)} />}>
      <div className="flex items-end justify-between gap-4">
        <div>
          <div className="num text-[30px] leading-none font-semibold text-fg">{r.amount ? <Amount value={money(r.amount, true)} /> : "—"}</div>
          <div className="mt-1.5 text-xs text-fg-3">Recommended indemnity reserve{r.date ? ` · ${date(r.date)}` : ""}</div>
        </div>
        {r.expense && (
          <div className="text-right">
            <div className="num text-lg font-semibold text-fg-2">{money(r.expense)}</div>
            <div className="text-xs text-fg-3">Expense reserve</div>
          </div>
        )}
      </div>
      {r.comparisons.length > 0 ? (
        <ul className="mt-6 space-y-5">
          {r.comparisons.map((c) => (
            <li key={c.label}>
              <div className="mb-1 flex items-baseline justify-between gap-3 text-[13px]">
                <span className="min-w-0 truncate text-fg-2" title={c.label}>
                  vs {c.label}
                </span>
                <span className={cx("num shrink-0 font-medium", c.within ? "text-ok" : "text-warn")}>
                  {signed(c.variance)} · {signedPct(c.variance_pct)}
                </span>
              </div>
              <VarianceGauge pct={c.variance_pct} band={r.band_pct} within={c.within} />
              <div className="mt-2 flex items-center justify-between gap-2 text-[11px] text-fg-3">
                <span>
                  {money(c.amount)} · {c.within ? "within band" : "outside band"}
                </span>
                {c.refs.length > 0 && <SourceButton refs={c.refs} title={c.label} value={money(c.amount)} />}
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-4 text-xs text-fg-3">No FNOL amount or estimate to compare with yet.</p>
      )}
      <p className="mt-5 border-t border-line pt-3 text-xs text-pretty text-fg-3">
        {r.note} How this was found: rule set {r.rule_version}.
      </p>
    </Card>
  );
}

function AllFindings({ findings, claimId, canAct }: { findings: FindingT[]; claimId: string; canAct: boolean }) {
  const groups = grouped(findings);
  return (
    <Card title="Findings" subtitle="Rules flag, a person decides. Resolve or dismiss each with a reason." flush>
      {!groups.length ? (
        <FindingList findings={[]} claimId={claimId} canAct={canAct} />
      ) : (
        <div className="divide-y divide-line">
          {groups.map((g) => (
            <section key={g.key} className="px-5 py-4">
              <h3 className="mb-1 flex items-center gap-2 text-[12.5px] font-medium text-fg-2">
                {g.label}
                <span className="num text-fg-3">{g.items.length}</span>
              </h3>
              {g.note && <p className="mb-2.5 text-xs text-pretty text-fg-3">{g.note}</p>}
              <FindingList findings={g.items} claimId={claimId} canAct={canAct} />
            </section>
          ))}
        </div>
      )}
    </Card>
  );
}

export default function Adjuster() {
  const c = useClaim();
  const navigate = useNavigate();
  const canStage = useCanStage("adjuster");
  const [params, setParams] = useSearchParams();
  const tab = (TABS.includes(params.get("tab") as TabKey) ? params.get("tab") : "report") as TabKey;
  const setTab = (t: TabKey) => setParams(t === "report" ? {} : { tab: t }, { replace: true });
  const [detailsOpen, setDetailsOpen] = useState(() => params.has("tab"));
  const openTab = (t: TabKey) => {
    setTab(t);
    setDetailsOpen(true);
    scrollToDetails();
  };
  const q = useQuery({
    queryKey: ["claim", c.id, "adjuster"],
    queryFn: () => api.get<AdjusterViewT>(`/api/claims/${c.id}/adjuster`),
  });
  if (q.isPending)
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Skeleton className="h-6 w-52" />
          <Skeleton className="h-4 w-[30rem] max-w-full" />
        </div>
        <Skeleton className="h-56" />
        <Skeleton className="h-[92px]" />
      </div>
    );
  if (q.error || !q.data) return <ErrorBox error={q.error} />;
  const v = q.data;
  const canAct = canStage && v.can_review && !c.locked;
  const undecided = v.inventory.filter((i) => !i.decision);
  // pre-existing damage and readings to check first: those are the ones a person must look at
  const toDecide = [...undecided].sort((a, b) => Number(b.pre_existing) - Number(a.pre_existing));
  const confirmed = v.inventory.filter((i) => i.decision?.decision === "confirmed").length;
  const openFindings = v.findings.filter((f) => isOpenFinding(f.status));
  const openGroups = grouped(openFindings);
  const toCheck = v.fields.filter((f) => f.needs_review && f.review_status === "unreviewed");
  const matches = v.comparison.filter((x) => x.outcome === "match").length;
  const differ = v.comparison.filter((x) => x.outcome !== "match" && x.outcome !== "unavailable").length;
  const outside = v.reserve.comparisons.filter((x) => !x.within);
  const cited = new Set(v.inventory.flatMap((i) => i.photo_ids));
  const missingPhotos = new Set(v.inventory.flatMap((i) => i.photo_ids.filter((p) => !i.photo_ids_in_file.includes(p)))).size;
  const done = isDone(v.stage.status);

  const open = [
    undecided.length > 0 && `${plural(undecided.length, "item")} to decide`,
    openFindings.length > 0 && `${plural(openFindings.length, "finding")} open`,
    toCheck.length > 0 && `${plural(toCheck.length, "field")} to check`,
  ].filter(Boolean) as string[];
  const lead = !v.report
    ? "No adjuster report on this claim yet. When one is uploaded and read, its summary, inventory and the FNOL comparison appear here."
    : [
        `${plural(v.inventory.length, "damage item")} read from the report${differ ? `, and it differs from the FNOL on ${plural(differ, "point")}` : v.comparison.length ? ", in line with the FNOL" : ""}.`,
        open.length ? `${andList(open)}.` : done ? "Every item is decided." : "Every item is decided. Ready to sign off.",
      ].join(" ");

  let k = 0;
  const needs = !v.report ? (
    <ul>
      <NeedRow
        tone="accent"
        title="No adjuster report yet"
        detail="Upload the adjuster's or engineer's report in Documents. When it is read, its inventory and the FNOL comparison appear here."
        actions={
          <Link to={`/claims/${c.id}/documents`} className={btnClass("secondary", "sm")}>
            <FileText className="size-3.5" aria-hidden /> Open documents
          </Link>
        }
      />
    </ul>
  ) : (
    <>
      {toDecide.length > 0 && (
        <NeedBlock title={`${plural(toDecide.length, "item")} to decide`} i={k++}>
          <InventoryTable items={toDecide} claimId={c.id} canAct={canAct} />
        </NeedBlock>
      )}
      {openGroups.map((g) => (
        <div key={g.key}>
          <div className="reveal px-5 pt-3.5 text-[12.5px] sm:px-6" style={vars({ "--i": k++ })}>
            <span className="font-medium text-fg-2">{g.label}</span>
            {g.note && <span className="text-fg-3"> · {g.note}</span>}
          </div>
          <FindingList inset limit={3} findings={g.items} claimId={c.id} canAct={canAct} />
        </div>
      ))}
      {toCheck.length > 0 && (
        <NeedBlock title={`${plural(toCheck.length, "report field")} to check`} i={k++}>
          <FieldTable fields={toCheck} claimId={c.id} canReview={canAct} />
        </NeedBlock>
      )}
    </>
  );
  const needsCount = !v.report ? 1 : toDecide.length + openFindings.length + toCheck.length;

  return (
    <StageScreen
      title="Adjuster report"
      status={v.stage.status}
      lead={lead}
      aside={
        v.report && (
          <Link to={`/claims/${c.id}/documents/${v.report.id}`} className={btnClass("secondary", "sm")}>
            <FileText className="size-3.5" aria-hidden /> Report
          </Link>
        )
      }
      needs={needs}
      needsCount={needsCount}
      allClear={done ? null : `Nothing here needs you. All ${plural(v.inventory.length, "item")} decided.`}
      figures={
        v.report && (
          <>
            <Figure
              i={0}
              label="Items confirmed"
              value={<OutOf n={confirmed} of={v.inventory.length} />}
              sub={undecided.length ? `${undecided.length} to decide` : v.inventory.length ? "All decided" : "No items read"}
              onClick={() => openTab("inventory")}
              title="Show the whole inventory"
            />
            <Figure
              i={1}
              label="FNOL vs report"
              value={<OutOf n={matches} of={v.comparison.length} />}
              sub={differ ? `${plural(differ, "point differs", "points differ")}` : v.comparison.length ? "They agree" : "Nothing to compare yet"}
              onClick={() => openTab("report")}
              title="Show the comparison with the FNOL"
            />
            <Figure
              i={2}
              label="Recommended reserve"
              value={v.reserve.amount ? <Amount value={money(v.reserve.amount, true)} /> : <span className="text-fg-3">Not read</span>}
              sub={
                !v.reserve.comparisons.length
                  ? "Nothing to compare with yet"
                  : outside.length
                    ? `Outside the ±${v.reserve.band_pct}% band vs ${outside[0].label}`
                    : `Within ±${v.reserve.band_pct}% of ${andList(v.reserve.comparisons.map((x) => x.label))}`
              }
              onClick={() => openTab("reserve")}
              title="Show the reserve check"
            />
            <Figure
              i={3}
              label="Photos"
              value={v.photos.length}
              sub={missingPhotos ? `${plural(missingPhotos, "cited photo")} not in the file` : cited.size ? "Every cited photo is in the file" : "None cited by the report"}
              onClick={() => navigate(`/claims/${c.id}/photos`)}
              title="Open the photos"
            />
          </>
        )
      }
      detailsSummary={v.report ? "The report, the FNOL comparison, the whole inventory, the reserve check and every finding" : undefined}
      detailsOpen={detailsOpen}
      onDetailsOpen={setDetailsOpen}
      details={
        v.report ? (
          <>
            <Tabs<TabKey>
              value={tab}
              onChange={setTab}
              tabs={[
                { key: "report", label: "Report and FNOL" },
                { key: "inventory", label: "Inventory", count: v.inventory.length || undefined },
                { key: "reserve", label: "Reserve" },
                { key: "findings", label: "Findings", count: v.findings.length || undefined },
              ]}
            />
            <div key={tab} className="anim-fade">
              {tab === "report" && (
                <div className="grid gap-4 lg:grid-cols-12 *:min-w-0">
                  <div className="lg:col-span-5">
                    <ReportSummary v={v} claimId={c.id} />
                  </div>
                  <div className="lg:col-span-3">
                    <PhotoStack v={v} claimId={c.id} />
                  </div>
                  <div className="lg:col-span-4">
                    <Comparison v={v} />
                  </div>
                </div>
              )}
              {tab === "inventory" && (
                <Card title="Damage inventory" subtitle="Items from the adjuster's report. Confirm each one, or ask for evidence." flush>
                  {!v.inventory.length ? (
                    <Empty title="No damage items read yet">The inventory appears once the adjuster's report is read.</Empty>
                  ) : (
                    <InventoryTable items={v.inventory} claimId={c.id} canAct={canAct} />
                  )}
                </Card>
              )}
              {tab === "reserve" && (
                <div className="max-w-2xl">
                  <ReserveCard r={v.reserve} />
                </div>
              )}
              {tab === "findings" && <AllFindings findings={v.findings} claimId={c.id} canAct={canAct} />}
            </div>
          </>
        ) : null
      }
      bar={
        <StageBar
          claimId={c.id}
          stage="adjuster"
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
