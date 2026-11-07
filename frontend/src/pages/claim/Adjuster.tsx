import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { BriefcaseBusiness, Camera, FileText, Flag, Images, Scale, Wallet } from "lucide-react";
import { api } from "../../api";
import type { AdjusterViewT, FieldT, FindingT, InventoryItemT, ReserveT } from "../../types";
import { date, money, titleCase } from "../../format";
import { SourceButton } from "../../components/Evidence";
import { FindingList } from "../../components/review";
import { StageBar, useCanStage } from "../../components/StageControls";
import { sevColor } from "../../components/PhotoViewer";
import { DecisionControl, type DecisionOption, OutcomeIcon, outcomeTone, StageTitle, VarianceGauge } from "../../components/decisions";
import { vars } from "../../components/motion";
import { btnClass, Card, cx, Empty, ErrorBox, Notice, Pill, Skeleton } from "../../components/ui";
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

function show(f: FieldT | undefined, kind?: "money" | "date"): string | null {
  if (!f?.value) return null;
  return kind === "money" ? money(f.value) : kind === "date" ? date(f.value) : f.value;
}

function ReportSummary({ v, claimId }: { v: AdjusterViewT; claimId: string }) {
  const F = new Map(v.fields.map((f) => [f.name, f]));
  return (
    <Card
      title="Adjuster report summary"
      icon={<FileText className="size-4 text-slate-400" />}
      subtitle={v.report ? `${v.report.filename} · ${v.report.pages} page${v.report.pages === 1 ? "" : "s"}` : undefined}
      actions={
        v.report && (
          <Link to={`/claims/${claimId}/documents/${v.report.id}`} className={btnClass("secondary", "sm")}>
            Review fields
          </Link>
        )
      }
      className="h-full"
      flush
    >
      <dl className="divide-y divide-slate-100/90">
        {SUMMARY.map((s, i) => {
          const f = F.get(s.key);
          const sub = s.sub ? F.get(s.sub) : undefined;
          const shown = show(f, s.kind);
          return (
            <div key={s.key} className="reveal grid grid-cols-[118px_minmax(0,1fr)_auto] items-start gap-3 px-5 py-2.5" style={vars({ "--i": i })}>
              <dt className="pt-px text-[13px] text-slate-500">{s.label}</dt>
              <dd className="min-w-0 text-[13.5px] text-ink">
                {shown ? (
                  <span
                    className={cx(s.kind === "money" ? "num text-[15px] font-semibold" : "", s.clamp && "line-clamp-2")}
                    title={f?.value ?? undefined}
                  >
                    {shown}
                  </span>
                ) : (
                  <span className="text-slate-400">Not in the report</span>
                )}
                {sub?.value && (
                  <span className="mt-0.5 line-clamp-1 block text-xs text-slate-500" title={sub.value}>
                    {sub.value}
                  </span>
                )}
                {f?.needs_review && f.review_status === "unreviewed" && <span className="mt-0.5 block text-[11px] text-amber-700">Needs review</span>}
              </dd>
              <dd>{f && <SourceButton refs={f.refs} documentId={f.document_id} title={s.label} value={shown} />}</dd>
            </div>
          );
        })}
      </dl>
    </Card>
  );
}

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
          className="group reveal relative overflow-hidden rounded-[14px] bg-navy-900 shadow-[var(--shadow-card)]"
          style={vars({ "--i": 2 + i })}
          title={`Open ${p.filename}`}
        >
          <img
            src={p.thumb}
            alt={`Damage photo ${p.filename}`}
            className="absolute inset-0 size-full object-cover transition-transform duration-700 ease-[var(--ease-spring-soft)] group-hover:scale-[1.05]"
          />
          <span className="absolute inset-x-0 bottom-0 truncate bg-gradient-to-t from-navy-950/75 to-transparent px-3 pt-8 pb-2 text-[11px] font-medium text-white/90">
            {p.filename}
          </span>
          {i === shown.length - 1 && v.photos.length > shown.length && (
            <span className="absolute top-2.5 right-2.5 inline-flex items-center gap-1 rounded-full bg-navy-950/65 px-2 py-0.5 text-[11px] font-medium text-white backdrop-blur-sm">
              <Images className="size-3" /> +{v.photos.length - shown.length} more
            </span>
          )}
        </Link>
      ))}
    </div>
  );
}

function Comparison({ v }: { v: AdjusterViewT }) {
  return (
    <Card
      title="FNOL vs adjuster"
      subtitle="What was reported, next to what was inspected"
      icon={<Scale className="size-4 text-slate-400" />}
      className="h-full"
      flush
    >
      <ul className="divide-y divide-slate-100/90">
        {v.comparison.map((c, i) => (
          <li key={c.key} className="reveal flex gap-3 px-5 py-3" style={vars({ "--i": 3 + i })}>
            <OutcomeIcon outcome={c.outcome} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span className="text-[13.5px] font-medium text-ink">{c.label}</span>
                <span className="text-slate-300">—</span>
                <Pill tone={outcomeTone(c.outcome)}>{c.outcome_label}</Pill>
              </div>
              <p className="mt-0.5 text-xs text-pretty text-slate-500">{c.summary}</p>
              {c.details.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {c.details.map((d, k) => (
                    <span
                      key={k}
                      title={d.text}
                      className={cx("chip", d.kind === "added" ? "bg-amber-50 text-amber-800" : "bg-red-50 text-red-700")}
                    >
                      {d.kind === "added" ? "+" : "−"} <span className="mono-id">{d.item ?? d.text}</span>
                    </span>
                  ))}
                </div>
              )}
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                {c.fnol.refs.length > 0 && <SourceButton refs={c.fnol.refs} title={`FNOL: ${c.label}`} value={c.fnol.text} label="FNOL" />}
                {c.adjuster.refs.length > 0 && (
                  <SourceButton refs={c.adjuster.refs} title={`Adjuster report: ${c.label}`} value={c.adjuster.text} label="Report" />
                )}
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
    <span className="mt-1 inline-flex items-center gap-1.5 text-xs font-medium text-slate-600">
      <span className="size-2 rounded-full" style={{ background: sevColor(s), boxShadow: `0 0 0 3px ${sevColor(s)}22` }} />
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
              className={cx(
                "chip mono-id ring-1 ring-inset",
                inFile.has(p) ? "bg-emerald-50 text-emerald-700 ring-emerald-600/15" : "bg-amber-50 text-amber-800 ring-amber-600/20",
              )}
              title={inFile.has(p) ? `${p} is in the claim file` : `${p} is cited in the report but is not in the claim file`}
            >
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
                className="relative block size-8 overflow-hidden rounded-lg bg-slate-200 ring-2 ring-white transition-transform duration-200 hover:z-10 hover:scale-[1.15]"
              >
                <img src={s.thumb} alt={`Possible match: ${s.filename}`} className="size-full object-cover" />
                {s.severity && (
                  <span className="absolute right-0.5 bottom-0.5 size-1.5 rounded-full ring-1 ring-white" style={{ background: sevColor(s.severity) }} />
                )}
              </Link>
            ))}
          </div>
          <span className="text-[11px] whitespace-nowrap text-slate-400">AI match</span>
        </div>
      )}
      {!it.photo_ids.length && !it.suggested_photos.length && <span className="text-xs text-slate-400">No photo</span>}
    </div>
  );
}

function Inventory({ v, claimId, canAct }: { v: AdjusterViewT; claimId: string; canAct: boolean }) {
  const decided = v.inventory.filter((i) => i.decision).length;
  const counts = OPTIONS.map((o) => ({ ...o, n: v.inventory.filter((i) => i.decision?.decision === o.value).length })).filter((o) => o.n);
  return (
    <Card
      title="Damage inventory"
      subtitle="Items from the adjuster's report. Confirm each one, or ask for evidence."
      icon={<BriefcaseBusiness className="size-4 text-slate-400" />}
      actions={
        <>
          {counts.map((o) => (
            <Pill key={o.value} tone={o.tone}>
              {o.n} {o.label === "Confirm" ? "confirmed" : o.label.toLowerCase()}
            </Pill>
          ))}
          <span className="text-xs text-slate-500 tabular">
            {decided} of {v.inventory.length} decided
          </span>
        </>
      }
      flush
    >
      {!v.inventory.length ? (
        <Empty icon={<BriefcaseBusiness className="size-6" />} title="No damage items read yet">
          The inventory appears once the adjuster's report is read.
        </Empty>
      ) : (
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
              {v.inventory.map((it, i) => {
                const val = it.values;
                const label = [it.item_id, val.component].filter(Boolean).join(" ") || `Row ${it.row}`;
                return (
                  <tr key={it.subject} className={cx("reveal align-top", it.pre_existing && "bg-amber-50/35")} style={vars({ "--i": Math.min(i, 12) })}>
                    <td className="min-w-[230px]">
                      <div className="flex items-start gap-2.5">
                        <span
                          className={cx(
                            "mono-id mt-px shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-medium",
                            it.item_id ? "bg-slate-100 text-slate-600" : "bg-amber-50 text-amber-800",
                          )}
                          title={it.item_id ? undefined : "No item id was read for this row"}
                        >
                          {it.item_id ?? `Row ${it.row}`}
                        </span>
                        <div className="min-w-0">
                          <div className="font-medium text-ink">{val.component ?? "—"}</div>
                          {it.continuation.length > 0 && (
                            <div
                              className="mt-0.5 text-[11px] text-slate-500"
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
                    <td className="min-w-[140px] text-slate-600">{val.location ?? "—"}</td>
                    <td className="min-w-[170px]">
                      <div className="text-slate-700">{val.damage_type ?? "—"}</div>
                      {val.severity && <Severity s={val.severity} />}
                    </td>
                    <td className="num text-right whitespace-nowrap text-slate-700">{val.measured ?? "—"}</td>
                    <td className="min-w-[130px]">
                      <PhotoEvidence it={it} claimId={claimId} />
                    </td>
                    <td className="text-right">
                      <DecisionControl
                        claimId={claimId}
                        stage="adjuster"
                        subject={it.subject}
                        options={OPTIONS}
                        current={it.decision}
                        canDecide={canAct}
                        itemLabel={label}
                      />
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
      )}
    </Card>
  );
}

function ReserveCard({ r }: { r: ReserveT }) {
  return (
    <Card
      title="Reserve check"
      subtitle={`${r.basis} · band ±${r.band_pct}% (${r.rule_version})`}
      icon={<Wallet className="size-4 text-slate-400" />}
      actions={r.refs.length > 0 && <SourceButton refs={r.refs} title="Recommended reserve" value={money(r.amount)} />}
    >
      <div className="flex items-end justify-between gap-4">
        <div>
          <div className="num text-[32px] leading-none font-semibold text-ink">{r.amount ? money(r.amount) : "—"}</div>
          <div className="mt-1.5 text-xs text-slate-500">Recommended indemnity reserve{r.date ? ` · ${date(r.date)}` : ""}</div>
        </div>
        {r.expense && (
          <div className="text-right">
            <div className="num text-lg font-semibold text-slate-700">{money(r.expense)}</div>
            <div className="text-xs text-slate-500">Expense reserve</div>
          </div>
        )}
      </div>
      {r.comparisons.length > 0 ? (
        <ul className="mt-6 space-y-5">
          {r.comparisons.map((c) => (
            <li key={c.label}>
              <div className="mb-1 flex items-baseline justify-between gap-3 text-[13px]">
                <span className="min-w-0 truncate text-slate-600" title={c.label}>
                  vs {c.label}
                </span>
                <span className={cx("num shrink-0 font-medium", c.within ? "text-emerald-700" : "text-amber-700")}>
                  {signed(c.variance)} · {signedPct(c.variance_pct)}
                </span>
              </div>
              <VarianceGauge pct={c.variance_pct} band={r.band_pct} within={c.within} />
              <div className="mt-2 flex items-center justify-between gap-2 text-[11px] text-slate-500">
                <span>
                  {money(c.amount)} · {c.within ? "within band" : "outside band"}
                </span>
                {c.refs.length > 0 && <SourceButton refs={c.refs} title={c.label} value={money(c.amount)} />}
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-4 text-xs text-slate-500">No FNOL amount or estimate to compare with yet.</p>
      )}
      <Notice tone="info" className="mt-5">
        {r.note}
      </Notice>
    </Card>
  );
}

function Findings({ findings, claimId, canAct }: { findings: FindingT[]; claimId: string; canAct: boolean }) {
  const open = findings.filter((f) => f.status === "open").length;
  const known = new Set(GROUPS.map((g) => g.key));
  const groups = [
    ...GROUPS.map((g) => ({ ...g, items: findings.filter((f) => f.category === g.key) })),
    { key: "other", label: "Other", note: undefined, items: findings.filter((f) => !known.has(f.category ?? "")) },
  ].filter((g) => g.items.length);
  return (
    <Card
      title="Findings"
      subtitle="Rules flag, a person decides. Resolve or dismiss each with a reason."
      icon={<Flag className="size-4 text-slate-400" />}
      actions={<Pill tone={open ? "amber" : "green"}>{open ? `${open} open` : "None open"}</Pill>}
      flush
    >
      {!groups.length ? (
        <FindingList findings={[]} claimId={claimId} canAct={canAct} />
      ) : (
        <div className="divide-y divide-slate-100">
          {groups.map((g) => (
            <section key={g.key} className="px-5 py-4">
              <h3 className="eyebrow mb-1 flex items-center gap-2">
                {g.label}
                <span className="rounded-full bg-slate-100 px-1.5 text-[10px] text-slate-500 tabular">{g.items.length}</span>
              </h3>
              {g.note && <p className="mb-2.5 text-xs text-pretty text-slate-500">{g.note}</p>}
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
  const canStage = useCanStage("adjuster");
  const q = useQuery({
    queryKey: ["claim", c.id, "adjuster"],
    queryFn: () => api.get<AdjusterViewT>(`/api/claims/${c.id}/adjuster`),
  });
  if (q.isPending)
    return (
      <div className="space-y-5">
        <Skeleton className="h-12 w-[420px]" />
        <div className="grid gap-4 lg:grid-cols-12 *:min-w-0">
          <Skeleton className="h-80 lg:col-span-5" />
          <Skeleton className="h-80 lg:col-span-3" />
          <Skeleton className="h-80 lg:col-span-4" />
        </div>
        <Skeleton className="h-96" />
      </div>
    );
  if (q.error || !q.data) return <ErrorBox error={q.error} />;
  const v = q.data;
  const canAct = canStage && v.can_review && !c.locked;
  const undecided = v.inventory.filter((i) => !i.decision).length;
  const open = v.findings.filter((f) => f.status === "open").length;

  return (
    <div className="space-y-5">
      <StageTitle
        icon={<BriefcaseBusiness />}
        title="Adjuster findings review"
        sub="The adjuster's report next to the FNOL and the damage photos. Rules compare; you confirm each item."
        right={
          <>
            <span className="chip mono-id" title="Rule set that produced the comparisons and checks">
              {v.rule_version}
            </span>
            <Pill status={v.stage.status} dot />
          </>
        }
      />

      {!v.report ? (
        <div className="card">
          <Empty
            icon={<FileText className="size-6" />}
            title="No adjuster report on this claim yet"
            action={
              <Link to={`/claims/${c.id}/documents`} className={btnClass("secondary")}>
                Go to Documents
              </Link>
            }
          >
            When an adjuster or engineering report is uploaded and read, its summary, inventory and the FNOL comparison appear here.
          </Empty>
        </div>
      ) : (
        <>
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

          <Inventory v={v} claimId={c.id} canAct={canAct} />

          <div className="grid items-start gap-4 lg:grid-cols-12 *:min-w-0">
            <div className="lg:col-span-8">
              <Findings findings={v.findings} claimId={c.id} canAct={canAct} />
            </div>
            <div className="lg:sticky lg:top-[76px] lg:col-span-4">
              <ReserveCard r={v.reserve} />
            </div>
          </div>
        </>
      )}

      <StageBar
        claimId={c.id}
        stage="adjuster"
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
