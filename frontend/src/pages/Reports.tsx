/**
 * Reports (PRD §12): settlement, exception, AI quality, review productivity and audit reports, read from the same
 * audited records the claim screens use. Money arrives as exact decimal strings and is only formatted here; Number()
 * is used for bar and ring geometry and the count-up, never for arithmetic on amounts.
 */
import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  Banknote,
  BadgeCheck,
  Cpu,
  Download,
  FileArchive,
  FileText,
  Files,
  Landmark,
  ListChecks,
  RotateCcw,
  Scale,
  ScrollText,
  Sparkles,
  Timer,
  Users,
} from "lucide-react";
import { api } from "../api";
import type { EvalRun, RegisterRow, ReportFile, ReportsT } from "../types";
import { ACTION_VERB, ago, date, dateTime, money, pct, titleCase } from "../format";
import { BarList, Donut, Ring, Skeleton, useMounted, vars, type Seg } from "../components/motion";
import { btnClass, Card, cx, Empty, ErrorBox, Kpi, Notice, PageHeader, Pill, Stat, Tabs, type KpiTone, type TabDef } from "../components/ui";
import { Amt } from "../components/finance";

const TAB_KEYS = ["settlement", "exceptions", "ai", "productivity", "audit"] as const;
type TabKey = (typeof TAB_KEYS)[number];

/** Hours as a short duration. */
function dur(h: number | null | undefined): string {
  if (h === null || h === undefined) return "—";
  if (h * 60 < 1) return "under 1 min";
  if (h < 1) return `${Math.round(h * 60)} min`;
  if (h < 48) return `${h.toFixed(1)} h`;
  return `${(h / 24).toFixed(1)} days`;
}

const num = (v: string | null | undefined) => (v ? Number(v) : 0); // geometry only

const LEVEL_TONE: Record<string, string> = {
  approved: "bg-emerald-500 text-white",
  pending: "bg-amber-100 text-amber-800 ring-1 ring-inset ring-amber-300",
  rejected: "bg-red-500 text-white",
  info_requested: "bg-sky-100 text-sky-800 ring-1 ring-inset ring-sky-300",
  not_started: "bg-slate-100 text-slate-400",
};

function Chain({ levels }: { levels: RegisterRow["levels"] }) {
  if (!levels.length) return <span className="text-slate-400">—</span>;
  return (
    <span className="inline-flex items-center gap-1">
      {levels.map((l) => (
        <span
          key={l.level}
          title={`L${l.level} ${l.label}: ${titleCase(l.status)}${l.by ? ` by ${l.by}` : ""}${l.at ? `, ${dateTime(l.at)} UTC` : ""}`}
          className={cx("grid size-6 place-items-center rounded-full text-[10px] font-semibold", LEVEL_TONE[l.status] ?? LEVEL_TONE.not_started)}
        >
          L{l.level}
        </span>
      ))}
    </span>
  );
}

/* ---------- settlement report ---------- */

function Register({ s }: { s: ReportsT["settlement"] }) {
  if (!s.rows.length)
    return (
      <Empty icon={<Landmark className="size-6" />} title="No settlement calculations yet">
        A claim appears here once its settlement is calculated on the Settlement & Approval screen.
      </Empty>
    );
  return (
    <div className="overflow-x-auto">
      <table className="tbl">
        <thead>
          <tr>
            <th>Claim</th>
            <th>Status</th>
            <th className="text-right">Recommended</th>
            <th className="text-right">Approved</th>
            <th className="text-right">Paid</th>
            <th>Approvals</th>
            <th>Time to approve</th>
            <th className="text-right">Adjustments</th>
          </tr>
        </thead>
        <tbody>
          {s.rows.map((r) => (
            <tr key={r.claim_id}>
              <td>
                <Link to={`/claims/${r.claim_id}/settlement`} className="link font-mono text-xs font-semibold">
                  {r.claim_id}
                </Link>
                <div className="max-w-[16rem] truncate text-xs text-slate-500">{r.insured_name ?? "—"}</div>
              </td>
              <td>
                <Pill status={r.status}>{r.status_label}</Pill>
              </td>
              <td className="text-right">
                <Amt v={r.recommended} />
                {r.calculation_status && r.calculation_status !== "approved" && (
                  <div className="text-[11px] text-slate-400">{titleCase(r.calculation_status)}</div>
                )}
              </td>
              <td className="text-right">
                <Amt v={r.approved} strong />
              </td>
              <td className="text-right">
                {r.paid ? (
                  <Amt v={r.paid} className="text-emerald-700" />
                ) : r.processing ? (
                  <span className="text-xs text-amber-700">
                    <Amt v={r.processing} /> processing
                  </span>
                ) : (
                  <span className="text-slate-400">—</span>
                )}
                {r.payments.find((p) => p.external_ref) && (
                  <div className="font-mono text-[11px] text-slate-400">{r.payments.find((p) => p.external_ref)?.external_ref}</div>
                )}
              </td>
              <td>
                <Chain levels={r.levels} />
              </td>
              <td className="text-slate-600">{dur(r.approval_hours)}</td>
              <td className="text-right">
                {r.adjustments ? (
                  <>
                    <Amt v={r.adjustments_total} />
                    <div className="text-[11px] text-slate-400">{r.adjustments} confirmed</div>
                  </>
                ) : (
                  <span className="text-slate-400">—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t border-slate-200 font-semibold text-ink">
            <td colSpan={2} className="text-sm">
              Total, {s.rows.length} claim{s.rows.length === 1 ? "" : "s"}
            </td>
            <td className="text-right">
              <Amt v={s.totals.recommended} />
            </td>
            <td className="text-right">
              <Amt v={s.totals.approved} strong />
            </td>
            <td className="text-right">
              <Amt v={s.totals.paid} className="text-emerald-700" />
            </td>
            <td colSpan={2} className="text-xs font-normal text-slate-500">
              Median {dur(s.median_approval_hours)}
            </td>
            <td className="text-right">
              <Amt v={s.totals.adjustments} />
            </td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

function FileRow({ f, i }: { f: ReportFile; i: number }) {
  const Icon = f.kind === "report" ? FileText : FileArchive;
  return (
    <li className="reveal flex flex-wrap items-center gap-3 py-3" style={vars({ "--i": Math.min(i, 8) })}>
      <span
        className={cx(
          "grid size-9 shrink-0 place-items-center rounded-[10px] ring-1 ring-inset",
          f.latest ? "bg-brand-50 text-brand-600 ring-brand-100" : "bg-slate-50 text-slate-400 ring-slate-200",
        )}
      >
        <Icon className="size-4" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 text-sm">
          <span className="font-medium text-slate-800">{f.kind === "report" ? "Final report" : "Claim pack"}</span>
          <Link to={`/claims/${f.claim_id}/settlement`} className="link font-mono text-xs">
            {f.claim_id}
          </Link>
          <span className="truncate text-xs text-slate-500">{f.insured_name}</span>
        </div>
        <div className="mt-0.5 text-xs text-slate-500">
          {dateTime(f.at)} UTC by {f.by ?? "—"}
          {f.sha256 && (
            <span className="font-mono text-slate-400" title={`sha256 ${f.sha256}`}>
              {" · "}sha256 {f.sha256.slice(0, 10)}…
            </span>
          )}
        </div>
      </div>
      {f.url ? (
        <a href={f.url} download className={btnClass("secondary", "sm")}>
          <Download className="size-3.5" /> {f.kind === "report" ? "PDF" : "ZIP"}
        </a>
      ) : (
        <Pill tone="slate">{f.latest ? "File missing" : "Superseded"}</Pill>
      )}
    </li>
  );
}

function SettlementTab({ d }: { d: ReportsT }) {
  const s = d.settlement;
  return (
    <div className="space-y-5">
      <Card
        title="Settlement register"
        icon={<Landmark className="size-4 text-brand-600" />}
        subtitle="Recommended is the latest calculation; approved is the latest fully approved one; paid counts confirmed payments only."
        actions={<Pill tone="amber">{d.ruleset}</Pill>}
        flush
      >
        <Register s={s} />
      </Card>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)] *:min-w-0">
        <Card
          title="Adjustment reasons"
          icon={<ListChecks className="size-4 text-brand-600" />}
          subtitle="Reviewer-confirmed estimate flags, the only variances a settlement deducts"
          flush
        >
          {s.adjustments.length ? (
            <div className="overflow-x-auto">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Claim</th>
                    <th>Adjustment</th>
                    <th className="text-right">Amount</th>
                    <th>Reason</th>
                    <th>Reviewer</th>
                  </tr>
                </thead>
                <tbody>
                  {s.adjustments.map((a) => (
                    <tr key={a.finding_id}>
                      <td className="font-mono text-xs whitespace-nowrap">{a.claim_id}</td>
                      <td>
                        <div className="text-slate-800">{a.category_label ?? titleCase(a.category)}</div>
                        <div className="max-w-[18rem] truncate text-xs text-slate-500" title={a.title}>
                          {a.line && <span className="font-mono">{a.line} · </span>}
                          {a.title}
                        </div>
                      </td>
                      <td className="text-right">
                        <Amt v={a.amount} />
                      </td>
                      <td className="max-w-[16rem] text-xs text-slate-600">{a.reason ?? "—"}</td>
                      <td className="text-xs whitespace-nowrap text-slate-600">{a.by ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty title="No confirmed adjustments">Open flags are potential variances and are never deducted.</Empty>
          )}
        </Card>
        <Card
          title="Final reports and claim packs"
          icon={<FileArchive className="size-4 text-brand-600" />}
          subtitle="Each file's sha256 is in the audit trail; older versions stay listed"
          bodyClass="py-1"
        >
          {d.files.length ? (
            <ul className="divide-y divide-slate-100">
              {d.files.map((f, i) => (
                <FileRow key={`${f.claim_id}-${f.kind}-${f.at}`} f={f} i={i} />
              ))}
            </ul>
          ) : (
            <Empty title="Nothing generated yet">The final report and the claim pack are created at closure.</Empty>
          )}
        </Card>
      </div>
    </div>
  );
}

/* ---------- exception report ---------- */

function SplitBar({ parts, max }: { parts: { v: number; color: string; label: string }[]; max: number }) {
  const mounted = useMounted();
  return (
    <div className="flex h-2.5 overflow-hidden rounded-full bg-slate-100" role="img" aria-label={parts.map((p) => p.label).join(", ")}>
      {parts.map((p, i) => (
        <div
          key={i}
          title={p.label}
          style={{
            width: mounted && max ? `${(p.v / max) * 100}%` : "0%",
            background: p.color,
            transition: `width 800ms var(--ease-expressive) ${i * 90}ms`,
          }}
        />
      ))}
    </div>
  );
}

function ExceptionsTab({ d }: { d: ReportsT }) {
  const x = d.exceptions;
  const leak = x.leakage;
  const max = Math.max(1, ...leak.by_category.map((c) => num(c.identified)));
  return (
    <div className="space-y-5">
      <Card
        title="Exceptions by category"
        icon={<ScrollText className="size-4 text-brand-600" />}
        subtitle={`${x.total} raised · ${x.open} open · ${x.blocking} blocking · source: ${Object.entries(x.by_source)
          .map(([k, n]) => `${k === "ai" ? "AI" : "rules"} ${n}`)
          .join(", ")}`}
        flush
      >
        {x.rows.length ? (
          <div className="overflow-x-auto">
            <table className="tbl">
              <thead>
                <tr>
                  <th>Category</th>
                  <th className="text-right">Open</th>
                  <th className="text-right">Confirmed</th>
                  <th className="text-right">Dismissed</th>
                  <th className="text-right">Resolved</th>
                  <th className="text-right">Open amount</th>
                  <th className="text-right">Confirmed amount</th>
                </tr>
              </thead>
              <tbody>
                {x.rows.map((r) => (
                  <tr key={r.category}>
                    <td>
                      <div className="text-slate-800">{r.label}</div>
                      <div className="text-[11px] text-slate-400">{r.stages.join(", ")}</div>
                    </td>
                    <td className={cx("text-right tabular", r.open ? "font-semibold text-amber-700" : "text-slate-400")}>{r.open}</td>
                    <td className="text-right tabular">{r.confirmed}</td>
                    <td className="text-right tabular">{r.dismissed}</td>
                    <td className="text-right tabular text-slate-500">{r.resolved}</td>
                    <td className="text-right">{num(r.open_amount) ? <Amt v={r.open_amount} /> : <span className="text-slate-300">—</span>}</td>
                    <td className="text-right">
                      {num(r.confirmed_amount) ? <Amt v={r.confirmed_amount} /> : <span className="text-slate-300">—</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No exceptions raised">Rules raise exceptions as documents are read and reviewed.</Empty>
        )}
      </Card>

      <div className="grid gap-5 lg:grid-cols-2 xl:grid-cols-3 *:min-w-0">
        <Card title="Leakage: flagged vs confirmed" icon={<Scale className="size-4 text-brand-600" />} subtitle="Invoices & Financials, all claims">
          <div className="grid grid-cols-3 gap-3 *:min-w-0">
            <div>
              <div className="text-xs text-slate-500">Under review</div>
              <div className="num text-lg font-semibold text-amber-700">{money(leak.total.under_review, true)}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">Confirmed</div>
              <div className="num text-lg font-semibold text-emerald-700">{money(leak.total.confirmed, true)}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">Dismissed</div>
              <div className="num text-lg font-semibold text-slate-500">{money(leak.total.dismissed, true)}</div>
            </div>
          </div>
          <ul className="mt-5 space-y-3.5">
            {leak.by_category.map((c) => (
              <li key={c.category}>
                <div className="mb-1 flex items-baseline justify-between gap-3 text-sm">
                  <span className="truncate text-slate-700">{c.label}</span>
                  <span className="shrink-0 text-xs text-slate-500">
                    <Amt v={c.under_review} className="text-amber-700" /> · <Amt v={c.confirmed} className="text-emerald-700" />
                  </span>
                </div>
                <SplitBar
                  max={max}
                  parts={[
                    { v: num(c.under_review), color: "#f59e0b", label: `${money(c.under_review, true)} under review` },
                    { v: num(c.confirmed), color: "#10b981", label: `${money(c.confirmed, true)} confirmed` },
                    { v: num(c.dismissed), color: "#cbd5e1", label: `${money(c.dismissed, true)} dismissed` },
                  ]}
                />
              </li>
            ))}
          </ul>
          <Notice className="mt-5">
            Potential leakage is an investigative figure, never savings. Settlements deduct only reviewer-confirmed estimate
            adjustments, <b className="num">{money(x.confirmed_adjustments, true)}</b> across all claims.
          </Notice>
        </Card>
        <Card title="Open exceptions by stage" icon={<ListChecks className="size-4 text-brand-600" />}>
          <BarList
            items={x.by_stage
              .filter((s) => s.open || s.closed)
              .map((s) => ({ key: s.stage, label: s.label, value: s.open, color: "#f59e0b", sub: `${s.closed} decided or resolved` }))}
          />
        </Card>
        <Card title="Decisions by reviewer" icon={<Users className="size-4 text-brand-600" />} subtitle="Flags confirmed, dismissed or waived" flush>
          {x.reviewers.length ? (
            <div className="overflow-x-auto">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Reviewer</th>
                    <th className="text-right">Decided</th>
                    <th className="text-right">Confirmed</th>
                    <th className="text-right" title="Dismissed or waived">
                      Dismissed
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {x.reviewers.map((r) => (
                    <tr key={r.name}>
                      <td className="font-medium whitespace-nowrap text-slate-800">{r.name}</td>
                      <td className="text-right tabular">{r.decided}</td>
                      <td className="text-right tabular">{r.confirmed ?? 0}</td>
                      <td className="text-right tabular">{(r.dismissed ?? 0) + (r.waived ?? 0)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty title="No decisions recorded yet" />
          )}
        </Card>
      </div>
    </div>
  );
}

/* ---------- AI quality report ---------- */

function EvalCard({ e, i }: { e: EvalRun; i: number }) {
  const rows: [string, ReactNode][] = [
    ["Table cells", pct(e.cell_accuracy)],
    ["Document class", pct(e.class_accuracy)],
    ["Verified precision", pct(e.verified_precision)],
    ["Digital / scanned", `${pct(e.digital)} / ${pct(e.scanned)}`],
    ["Wrong values", `${e.wrong} of ${e.fields}`],
    ["Missed values", `${e.missed} of ${e.fields}`],
  ];
  return (
    <div className="reveal rounded-xl bg-slate-50/70 p-4 ring-1 ring-slate-200/70" style={vars({ "--i": i })}>
      <div className="flex items-center gap-4">
        <Ring value={e.field_accuracy ?? 0} size={76} stroke={8} color="#335ce5">
          <span className="num text-base font-semibold text-ink">{pct(e.field_accuracy)}</span>
        </Ring>
        <div className="min-w-0">
          <div className="font-mono text-sm font-semibold text-ink">{e.model}</div>
          <div className="text-xs text-slate-500">
            Field accuracy · {e.documents} documents · images {e.images ?? "—"}
          </div>
          <div className="text-[11px] text-slate-400">
            Run {e.started ?? "—"}
            {e.extract_seconds !== null && ` · ${dur(e.extract_seconds / 3600)} extracting`}
          </div>
        </div>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
        {rows.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-2">
            <dt className="text-slate-500">{k}</dt>
            <dd className="num font-medium text-slate-800">{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function AiTab({ d }: { d: ReportsT }) {
  const a = d.ai;
  const [hover, setHover] = useState<string | null>(null);
  const segs: Seg[] = [
    { key: "rule", label: "Verified by rules", value: a.rule_verified, color: "#38bdf8" },
    { key: "waiting", label: "Waiting for a person", value: a.waiting, color: "#f59e0b" },
    { key: "accepted", label: "Accepted", value: a.by_status.accepted, color: "#10b981" },
    { key: "corrected", label: "Corrected", value: a.by_status.corrected, color: "#8b5cf6" },
    { key: "rejected", label: "Rejected", value: a.by_status.rejected, color: "#f43f5e" },
  ];
  const shown = segs.find((s) => s.key === hover);
  return (
    <div className="space-y-5">
      <Card
        title="Extraction quality on the labelled sample set"
        icon={<Sparkles className="size-4 text-brand-600" />}
        subtitle="Synthetic CLM-78452 documents with ground truth, scored by python -m app.eval. Verified precision: of the values the evidence check marked verified, the share that were right."
      >
        {a.evals.length ? (
          <div className="grid gap-4 md:grid-cols-2 *:min-w-0">
            {a.evals.map((e, i) => (
              <EvalCard key={`${e.model}-${e.images}`} e={e} i={i} />
            ))}
          </div>
        ) : (
          <Empty title="No evaluation runs yet">
            From backend/, run <code className="rounded bg-slate-100 px-1 text-xs">python -m app.eval --model qwen3.5:9b</code>
          </Empty>
        )}
      </Card>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] *:min-w-0">
        <Card title="Human review of AI output" icon={<BadgeCheck className="size-4 text-brand-600" />} subtitle="Current values (superseded runs excluded)">
          <div className="flex flex-wrap items-center gap-6">
            <Donut segs={segs} size={176} stroke={20} active={hover} onActive={setHover}>
              <div>
                <div className="num text-2xl font-semibold text-ink">{shown ? shown.value : a.outputs}</div>
                <div className="max-w-[7rem] text-[11px] text-slate-500">{shown ? shown.label : "AI outputs"}</div>
              </div>
            </Donut>
            <ul className="min-w-0 flex-1 space-y-1.5 text-sm">
              {segs.map((s) => (
                <li
                  key={s.key}
                  onMouseEnter={() => setHover(s.key)}
                  onMouseLeave={() => setHover(null)}
                  className={cx("flex items-center justify-between gap-3 rounded-md px-1.5 py-0.5", hover === s.key && "bg-slate-50")}
                >
                  <span className="flex items-center gap-2 text-slate-600">
                    <span className="size-2.5 rounded-full" style={{ background: s.color }} />
                    {s.label}
                  </span>
                  <span className="num font-semibold text-slate-900">{s.value}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="mt-5 grid grid-cols-3 gap-3 border-t border-slate-100 pt-4 text-center *:min-w-0">
            <div>
              <div className="num text-lg font-semibold text-ink">{pct(a.correction_rate)}</div>
              <div className="text-[11px] text-slate-500">corrected, of {a.reviewed} reviewed</div>
            </div>
            <div>
              <div className="num text-lg font-semibold text-ink">{pct(a.rejection_rate)}</div>
              <div className="text-[11px] text-slate-500">rejected (false positives)</div>
            </div>
            <div>
              <div className="num text-lg font-semibold text-ink">{a.filled_blank}</div>
              <div className="text-[11px] text-slate-500">blanks a reviewer filled (missed)</div>
            </div>
          </div>
        </Card>
        <div className="space-y-5">
          <Card title="Confidence distribution" icon={<Cpu className="size-4 text-brand-600" />} subtitle="Model-reported confidence, before the evidence check">
            <BarList items={a.confidence.map((c, i) => ({ key: c.band, label: c.band, value: c.count, color: ["#f43f5e", "#f59e0b", "#a3a3a3", "#60a5fa", "#335ce5"][i] }))} />
          </Card>
          <Card title="By output type" flush>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Type</th>
                  <th className="text-right">Outputs</th>
                  <th className="text-right">Waiting</th>
                  <th className="text-right">Reviewed</th>
                </tr>
              </thead>
              <tbody>
                {a.by_type.map((t) => (
                  <tr key={t.type}>
                    <td className="text-slate-800">{t.label}</td>
                    <td className="text-right tabular">{t.count}</td>
                    <td className={cx("text-right tabular", t.waiting ? "font-semibold text-amber-700" : "text-slate-400")}>{t.waiting}</td>
                    <td className="text-right tabular">{t.reviewed}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="flex flex-wrap gap-1.5 border-t border-slate-100 px-5 py-3">
              {a.models.map((m) => (
                <span key={m.model} className="chip font-mono">
                  {m.model} · {m.count}
                </span>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}

/* ---------- review productivity report ---------- */

function ProductivityTab({ d }: { d: ReportsT }) {
  const p = d.productivity;
  const rw = p.rework;
  return (
    <div className="space-y-5">
      <Card
        title="Stage cycle time"
        icon={<Timer className="size-4 text-brand-600" />}
        subtitle="Median time from a stage starting to its sign-off, over stages with both times recorded"
        flush
      >
        <div className="overflow-x-auto">
          <table className="tbl">
            <thead>
              <tr>
                <th>Stage</th>
                <th className="text-right">Done</th>
                <th className="text-right">In progress</th>
                <th className="text-right">Blocked</th>
                <th className="text-right">AI items waiting</th>
                <th className="text-right">Median time</th>
              </tr>
            </thead>
            <tbody>
              {p.stages.map((s) => (
                <tr key={s.stage}>
                  <td className="font-medium text-slate-800">{s.label}</td>
                  <td className="text-right tabular">{s.completed}</td>
                  <td className="text-right tabular">{s.active}</td>
                  <td className={cx("text-right tabular", s.blocked ? "font-semibold text-red-600" : "text-slate-400")}>{s.blocked}</td>
                  <td className={cx("text-right tabular", s.waiting_items ? "font-semibold text-amber-700" : "text-slate-400")}>{s.waiting_items}</td>
                  <td className="text-right whitespace-nowrap text-slate-700">
                    {dur(s.median_hours)}
                    {s.timed > 0 && <span className="ml-1 text-[11px] text-slate-400">n={s.timed}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5 *:min-w-0">
        <Stat label="Stages reopened" value={rw.stages_reopened} icon={<RotateCcw className="size-4" />} tone="amber" />
        <Stat label="Claims reopened" value={rw.claims_reopened} icon={<RotateCcw className="size-4" />} tone="orange" />
        <Stat label="Decisions withdrawn" value={rw.decisions_withdrawn} icon={<Scale className="size-4" />} tone="purple" />
        <Stat label="Reviews reset" value={rw.reviews_reset} icon={<BadgeCheck className="size-4" />} tone="slate" />
        <Stat label="Documents re-read" value={rw.documents_reprocessed} icon={<Files className="size-4" />} tone="sky" />
      </div>
      <Card title="Reviewer throughput" icon={<Users className="size-4 text-brand-600" />} subtitle="Actions people took on claims, from the audit trail" flush>
        {p.people.length ? (
          <div className="overflow-x-auto">
            <table className="tbl">
              <thead>
                <tr>
                  <th>Person</th>
                  <th className="text-right">Actions</th>
                  <th className="text-right">Claims</th>
                  <th>What they did</th>
                  <th>Last active</th>
                </tr>
              </thead>
              <tbody>
                {p.people.map((u) => (
                  <tr key={u.name}>
                    <td>
                      <div className="font-medium text-slate-800">{u.name}</div>
                      <div className="text-[11px] text-slate-400">{u.role}</div>
                    </td>
                    <td className="text-right tabular font-semibold">{u.actions}</td>
                    <td className="text-right tabular">{u.claims}</td>
                    <td>
                      <div className="flex flex-wrap gap-1">
                        {u.groups.map((g) => (
                          <span key={g.label} className="chip">
                            {g.label} {g.count}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="text-xs whitespace-nowrap text-slate-500" title={dateTime(u.last)}>
                      {ago(u.last)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No reviewer actions yet" />
        )}
      </Card>
    </div>
  );
}

/* ---------- audit report ---------- */

function AuditTab({ d }: { d: ReportsT }) {
  return (
    <Card
      title="Claim activity"
      icon={<ScrollText className="size-4 text-brand-600" />}
      subtitle={`Latest ${d.activity.length} of ${d.events} events, newest first. The export has every event in order, with its before and after values.`}
      actions={
        d.can_export ? (
          <a href="/api/reports/audit.csv" download className={btnClass("secondary", "sm")}>
            <Download className="size-3.5" /> Export CSV
          </a>
        ) : (
          <Pill tone="slate">Export: auditors, managers and admins</Pill>
        )
      }
    >
      {d.activity.length ? (
        <ol className="relative space-y-3.5">
          <span aria-hidden className="absolute top-2 bottom-2 left-[5px] w-px bg-slate-200" />
          {d.activity.map((e, i) => (
            <li key={e.id} className="reveal relative flex gap-3 pl-0.5" style={vars({ "--i": Math.min(i, 10) })}>
              <span className="relative mt-1.5 size-2.5 shrink-0 rounded-full bg-brand-500 ring-4 ring-white" />
              <div className="min-w-0 flex-1 text-sm">
                <p className="text-slate-600">
                  <b className="font-medium text-slate-900">{e.actor ?? "System"}</b>
                  {e.role && <span className="text-xs text-slate-400"> · {e.role}</span>} {ACTION_VERB[e.action] ?? titleCase(e.action.replace(".", " "))}
                  {e.entity_id && e.entity !== "claim" && <span className="font-mono text-xs text-slate-400"> {e.entity_id}</span>}
                </p>
                {e.reason && <p className="mt-0.5 border-l-2 border-slate-200 pl-2 text-xs text-slate-500 italic">“{e.reason}”</p>}
                <div className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-slate-400">
                  <Link to={`/claims/${e.claim_id}`} className="link font-mono">
                    {e.claim_id}
                  </Link>
                  <time title={`${dateTime(e.at)} UTC`}>{ago(e.at)}</time>
                </div>
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <Empty title="No activity yet" />
      )}
    </Card>
  );
}

/* ---------- page ---------- */

export default function Reports() {
  const q = useQuery({ queryKey: ["reports"], queryFn: () => api.get<ReportsT>("/api/reports"), staleTime: 15_000 });
  const [params, setParams] = useSearchParams();
  const raw = params.get("tab");
  const tab: TabKey = TAB_KEYS.find((k) => k === raw) ?? "settlement";
  const setTab = (k: TabKey) =>
    setParams(
      (p) => {
        p.set("tab", k);
        return p;
      },
      { replace: true },
    );
  const d = q.data;

  if (q.isPending)
    return (
      <div className="space-y-5">
        <PageHeader title="Reports" sub="Loading the portfolio" />
        <div className="grid grid-cols-1 gap-4 min-[520px]:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} className="h-[108px] rounded-[14px]" />
          ))}
        </div>
        <Skeleton className="h-80 rounded-[14px]" />
      </div>
    );
  if (!d) return <ErrorBox error={q.error} />;

  const t = d.settlement.totals;
  const lk = d.exceptions.leakage.total;
  const p = d.portfolio;
  const tabs: TabDef<TabKey>[] = [
    { key: "settlement", label: "Settlement", count: d.settlement.rows.length },
    { key: "exceptions", label: "Exceptions", count: d.exceptions.open, tone: d.exceptions.blocking ? "red" : d.exceptions.open ? "amber" : undefined },
    { key: "ai", label: "AI quality", count: d.ai.waiting, tone: d.ai.waiting ? "amber" : undefined },
    { key: "productivity", label: "Productivity" },
    { key: "audit", label: "Audit trail", count: d.events },
  ];
  const kpis: { id: string; label: string; value: number; final?: string; title?: string; tone: KpiTone; icon: ReactNode; sub: ReactNode; money?: boolean }[] = [
    { id: "claims", label: "Claims in scope", value: p.claims, tone: "blue", icon: <Files />, sub: `${p.open} open · ${p.settled} settled · ${p.closed} closed` },
    { id: "approved", label: "Approved settlements", value: num(t.approved), final: money(t.approved), title: money(t.approved, true), tone: "violet", icon: <Landmark />, sub: `${money(t.recommended)} recommended`, money: true },
    { id: "paid", label: "Paid, confirmed", value: num(t.paid), final: money(t.paid), title: money(t.paid, true), tone: "green", icon: <Banknote />, sub: num(t.processing) ? `${money(t.processing)} still processing` : "Settled only once a payment is confirmed", money: true },
    { id: "leak", label: "Leakage under review", value: num(lk.under_review), final: money(lk.under_review), title: money(lk.under_review, true), tone: "amber", icon: <Scale />, sub: `${money(lk.confirmed)} confirmed · not savings`, money: true },
  ];
  const statuses = p.by_status.map((s) => `${s.label} ${s.count}`).join(" · ");

  return (
    <div className="space-y-5">
      <PageHeader
        title="Reports"
        sub="Settlement, exception, AI quality, productivity and audit reports, read from the same audited records as the claim screens."
        actions={
          d.can_export && (
            <a href="/api/reports/audit.csv" download className={btnClass("secondary")}>
              <Download className="size-4" /> Audit trail CSV
            </a>
          )
        }
      />
      <div className="reveal flex flex-wrap items-center gap-x-5 gap-y-1 rounded-[14px] bg-white px-4 py-2.5 text-xs text-slate-500 shadow-[var(--shadow-card)]">
        <span>
          <b className="font-medium text-slate-700">Period</b> {date(d.period.from)} to {date(d.period.to)}
        </span>
        <span>
          <b className="font-medium text-slate-700">Currency</b> {d.currencies.join(", ")}
        </span>
        <span className="min-w-0">
          <b className="font-medium text-slate-700">Statuses</b> all: {statuses || "no claims"}
        </span>
        <span>
          <b className="font-medium text-slate-700">Rule set</b> {d.ruleset}, demo methodology pending carrier approval
        </span>
        <span className="sm:ml-auto">As of {dateTime(d.as_of)} UTC</span>
      </div>
      <div className="grid grid-cols-1 gap-4 min-[520px]:grid-cols-2 xl:grid-cols-4 *:min-w-0">
        {kpis.map((k, i) => (
          <Kpi
            key={k.id}
            id={`rep-${k.id}`}
            i={i}
            label={k.label}
            value={k.value}
            final={k.final}
            title={k.title}
            format={k.money ? (n) => money(n) : undefined}
            tone={k.tone}
            icon={k.icon}
            sub={k.sub}
          />
        ))}
      </div>
      <Tabs tabs={tabs} value={tab} onChange={setTab} variant="underline" />
      <div key={tab} className="anim-fade">
        {tab === "settlement" && <SettlementTab d={d} />}
        {tab === "exceptions" && <ExceptionsTab d={d} />}
        {tab === "ai" && <AiTab d={d} />}
        {tab === "productivity" && <ProductivityTab d={d} />}
        {tab === "audit" && <AuditTab d={d} />}
      </div>
    </div>
  );
}
