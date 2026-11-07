import type { ReactNode } from "react";
import { Link } from "react-router";
import { ArrowRight, Ban, CircleCheck, Columns3, FileImage, FileSpreadsheet, FileText, FileType, Info, Mail, Sigma, TriangleAlert } from "lucide-react";
import type { DocDetail, DocT, FieldT, RowT, SovSummaryT } from "../types";
import { dateTime, fmtValue } from "../format";
import { DOC_TYPES } from "../docTypes";
import { vars } from "./motion";
import { RowsTable } from "./review";
import { Card, cx, KV, Pill } from "./ui";

/** How an email, sheet or Word file is read: through its PDF reading copy. */
export function copyText(d: DocT): string {
  if (d.kind === "email") return "Reading copy of the email";
  if (d.kind === "sheet") return "Reading copy of the sheet";
  if (d.kind === "docx") return d.meta?.docx?.renderer === "word" ? "Reading copy, converted by Word" : "Text-only reading copy";
  return "Reading copy";
}

export function KindIcon({ kind, className = "size-4 shrink-0 text-slate-400" }: { kind?: string; className?: string }) {
  const Icon = kind === "email" ? Mail : kind === "image" ? FileImage : kind === "sheet" ? FileSpreadsheet : kind === "docx" ? FileType : FileText;
  return <Icon className={className} aria-hidden />;
}

const typeLabel = (t: string | null) => DOC_TYPES.find(([k]) => k === t)?.[1] ?? "Not read yet";

/** The email's headers, the files filed from it, and what was left out. */
export function EmailCard({ d, claimId }: { d: DocDetail; claimId: string }) {
  const m = d.meta?.email;
  if (!m) return null;
  const kids = (d.children ?? []).filter((k) => k.status !== "retired" && k.page_from == null);
  const notFiled = m.not_filed ?? [];
  const left = [
    m.inline_images_skipped > 0 && `${m.inline_images_skipped} small inline image${m.inline_images_skipped === 1 ? "" : "s"} (logos, signatures)`,
    m.other_parts_skipped > 0 && `${m.other_parts_skipped} other part${m.other_parts_skipped === 1 ? "" : "s"} (calendar invites, Outlook data)`,
  ].filter(Boolean);
  return (
    <Card title="Email" icon={<Mail className="size-4 text-brand-600" />} actions={<Pill tone="slate">{m.body_type === "html" ? "HTML body" : "Plain text body"}</Pill>}>
      <dl className="-mt-2 divide-y divide-slate-100">
        {m.from && (
          <KV label="From">
            <span className="break-words">{m.from}</span>
          </KV>
        )}
        {m.to && (
          <KV label="To">
            <span className="break-words">{m.to}</span>
          </KV>
        )}
        {m.cc && (
          <KV label="Cc">
            <span className="break-words">{m.cc}</span>
          </KV>
        )}
        {m.date && <KV label="Sent">{dateTime(m.date)}</KV>}
        {m.subject && (
          <KV label="Subject">
            <span className="break-words">{m.subject}</span>
          </KV>
        )}
      </dl>
      {(kids.length > 0 || notFiled.length > 0) && (
        <>
          <div className="mt-3 text-xs font-medium text-slate-500">{kids.length ? `${kids.length} attachment${kids.length === 1 ? "" : "s"} filed as documents` : "Attachments"}</div>
          <ul className="mt-1.5 divide-y divide-slate-100 overflow-hidden rounded-lg ring-1 ring-slate-200">
            {kids.map((k, i) => (
              <li key={k.id} className="anim-fade" style={vars({ "--i": Math.min(i, 8) })}>
                <Link to={`/claims/${claimId}/documents/${k.id}`} className="flex items-center gap-2.5 px-3 py-2 text-sm transition-colors hover:bg-slate-50">
                  <KindIcon kind={k.kind} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-slate-800" title={typeLabel(k.doc_type)}>
                      {typeLabel(k.doc_type)}
                    </span>
                    <span className="block truncate text-xs text-slate-500">{k.filename}</span>
                  </span>
                  <Pill status={k.status} />
                </Link>
              </li>
            ))}
            {notFiled.map((n, i) => (
              <li key={`nf-${i}`} className="flex items-start gap-2.5 bg-slate-50/60 px-3 py-2 text-xs text-slate-500">
                <Ban className="mt-0.5 size-3.5 shrink-0 text-slate-400" aria-hidden />
                <span className="min-w-0">
                  <span className="block truncate font-medium text-slate-600">{n.filename}</span>
                  Not filed: {n.reason}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      {left.length > 0 && <p className="mt-2 text-xs leading-relaxed text-slate-500">Left in the email: {left.join(" and ")}.</p>}
    </Card>
  );
}

const PARTS: [string, string][] = [
  ["building_value", "building"],
  ["contents_value", "contents"],
  ["bi_value", "BI"],
  ["other_value", "other"],
];

const compactUsd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 2 });
function short(v: string | null | undefined): string {
  const n = Number(String(v ?? "").replace(/[^0-9.-]/g, ""));
  return v && /\d/.test(v) && Number.isFinite(n) ? compactUsd.format(n) : "—";
}

type Tone = "ok" | "warn" | "info";
const TONE_ICON: Record<Tone, ReactNode> = {
  ok: <CircleCheck className="mt-0.5 size-4 shrink-0 text-emerald-600" aria-hidden />,
  warn: <TriangleAlert className="mt-0.5 size-4 shrink-0 text-amber-600" aria-hidden />,
  info: <Info className="mt-0.5 size-4 shrink-0 text-slate-400" aria-hidden />,
};

/** A statement of values read by rules: totals, how the value columns add up, and every location with its sheet row. */
export function SovCard({ sov, fields, rows, total, claimId, canReview }: { sov: SovSummaryT; fields: FieldT[]; rows: RowT[]; total?: number; claimId: string; canReview: boolean }) {
  const field = (k: string) => fields.find((f) => f.name === k);
  const tiles: { key: string; label: string; value: string; exact?: string; status?: string }[] = [
    { key: "locations", label: "Locations", value: sov.locations.toLocaleString("en-US") },
    ...(
      [
        ["total_tiv", "tiv", "Total TIV"],
        ["total_building", "building_value", "Building"],
        ["total_contents", "contents_value", "Contents"],
        ["total_bi", "bi_value", "Business income"],
      ] as const
    )
      .filter(([k, col]) => field(k) || sov.columns.includes(col))
      .map(([k, col, label]) => {
        const f = field(k);
        const v = f ? f.value : (sov.sums[col] ?? null);
        return { key: k, label, value: short(v), exact: fmtValue(v, "money"), status: f?.check.status };
      }),
  ];
  const parts = PARTS.filter(([c]) => sov.columns.includes(c)).map(([, w]) => w);
  const partsText = parts.join(" + ");
  const vals = sov.values;
  const totalsChecks = fields.filter((f) => f.name.startsWith("total_")).map((f) => f.check.status);
  const checks: { tone: Tone; text: string }[] = [];
  if (vals.method === "sum" && parts.length) {
    // counted over every sheet row with a TIV, so subtotal and totals rows are included
    const [a, n] = [vals.rows_adding_up ?? 0, vals.rows ?? 0].map((x) => x.toLocaleString("en-US"));
    const lead = `${partsText[0].toUpperCase()}${partsText.slice(1)} equals the TIV`;
    checks.push({
      tone: vals.rows_adding_up === vals.rows ? "ok" : "warn",
      text: vals.rows_adding_up === vals.rows ? `${lead} on every row that has one (${n})` : `${lead} on ${a} of the ${n} rows that have one`,
    });
  }
  else checks.push({ tone: "info", text: "No set of value columns adds up to the TIV, so the columns were picked by their names" });
  if (vals.other_sets)
    checks.push({ tone: "warn", text: `Another set of columns also adds up to the TIV on ${vals.other_set_rows ?? "some"} rows. Check which values are current.` });
  if (sov.totals_row)
    checks.push(
      totalsChecks.includes("conflict")
        ? { tone: "warn", text: `The totals row (R${sov.totals_row}) differs from the sum of the rows. A reviewer decides which is right.` }
        : { tone: "ok", text: `The sheet's totals row (R${sov.totals_row}) matches the sum of the rows` },
    );
  else checks.push({ tone: "info", text: "The sheet has no totals row, so the totals are added up from the cited rows" });
  checks.push({
    tone: "info",
    text:
      `${sov.columns.length} columns read from the header on row ${sov.header_row}` +
      (sov.subtotal_rows ? `, ${sov.subtotal_rows} subtotal row${sov.subtotal_rows === 1 ? "" : "s"} skipped` : "") +
      (sov.unmapped_columns ? ` · ${sov.unmapped_columns} other column${sov.unmapped_columns === 1 ? "" : "s"} not used` : ""),
  });

  return (
    <Card
      title="Statement of values"
      icon={<Sigma className="size-4 text-brand-600" />}
      subtitle={`Read by rules from the sheet "${sov.sheet}". Every number cites its row.`}
      actions={<Pill tone="teal">Rules sov-v1</Pill>}
      flush
    >
      <div className="grid grid-cols-2 gap-2.5 p-5 pb-0 sm:grid-cols-3 lg:grid-cols-5">
        {tiles.map((t, i) => (
          <div key={t.key} className="reveal min-w-0 rounded-xl bg-slate-50 px-3.5 py-3 ring-1 ring-slate-200/70" style={vars({ "--i": i })} title={t.exact || undefined}>
            <div className="truncate text-xs text-slate-500">{t.label}</div>
            <div className="mt-0.5 truncate font-display text-xl font-semibold tracking-[-0.02em] text-ink tabular">{t.value}</div>
            {t.status && (
              <div className={cx("mt-0.5 text-[11px]", t.status === "conflict" ? "text-amber-700" : "text-slate-400")}>
                {t.status === "verified" ? "Matches the totals row" : t.status === "conflict" ? "Differs from the totals row" : "Added up from the rows"}
              </div>
            )}
          </div>
        ))}
      </div>
      <ul className="space-y-1.5 px-5 py-4 text-sm">
        {checks.map((c, i) => (
          <li key={i} className={cx("anim-fade flex items-start gap-2", c.tone === "warn" ? "text-amber-900" : c.tone === "ok" ? "text-slate-700" : "text-slate-500")} style={vars({ "--i": i + 2 })}>
            {TONE_ICON[c.tone]}
            <span>{c.text}</span>
          </li>
        ))}
      </ul>
      {rows.length > 0 ? (
        <div className="max-h-[560px] overflow-auto border-t border-slate-100 scroll-thin">
          <RowsTable rows={rows} total={total} claimId={claimId} canReview={canReview} title="Locations" />
        </div>
      ) : (
        <p className="flex items-center gap-2 border-t border-slate-100 px-5 py-4 text-sm text-slate-500">
          <Columns3 className="size-4" /> The location rows appear here once the sheet is read.
        </p>
      )}
    </Card>
  );
}

const INACTIVE = new Set(["duplicate", "failed", "retired"]);

/** On the coverage page: each statement of values on the claim, with a link to its rows. */
export function SovLinks({ docs, claimId }: { docs: DocT[]; claimId: string }) {
  const sovs = docs.filter((d) => d.doc_type === "sov" && !INACTIVE.has(d.status) && d.meta?.sheet?.sov);
  if (!sovs.length) return null;
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      {sovs.map((d, i) => {
        const s = d.meta!.sheet!.sov!;
        const tiv = s.sums.tiv ?? s.totals.tiv;
        const line = `${d.filename} · ${s.locations.toLocaleString("en-US")} location${s.locations === 1 ? "" : "s"}${tiv ? ` · TIV ${short(tiv)}` : ""} · read by rules`;
        return (
          <Link
            key={d.id}
            to={`/claims/${claimId}/documents/${d.id}`}
            className="reveal group card flex items-center gap-3 px-4 py-3 transition-shadow duration-200 hover:shadow-[0_12px_28px_-18px_rgb(15_26_61/0.5)]"
            style={vars({ "--i": i })}
          >
            <span className="grid size-9 shrink-0 place-items-center rounded-[10px] bg-teal-50 text-teal-700 ring-1 ring-teal-600/15 ring-inset">
              <Sigma className="size-4" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-semibold text-ink">Statement of values</span>
              <span className="block truncate text-xs text-slate-500" title={line}>
                {line}
              </span>
            </span>
            <span className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-brand-700">
              Open <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" />
            </span>
          </Link>
        );
      })}
    </div>
  );
}
