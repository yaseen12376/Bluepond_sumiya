import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { ArrowRight, Ban, CircleCheck, CloudUpload, Columns3, FileImage, FileSpreadsheet, FileText, FileType, Info, LoaderCircle, Mail, RefreshCw, Sigma, TriangleAlert, X } from "lucide-react";
import type { DocDetail, DocT, FieldT, RowT, SovSummaryT } from "../types";
import type { BulkResult, IntakeItemT } from "../types/intake";
import { ago, dateTime, fileSize, fmtValue } from "../format";
import { DOC_TYPES } from "../docTypes";
import { useBatchProgress, useBulkUpload, useIntakeItems, useItemAction, useMailStatus, useScan, type ItemAction } from "../queries/intake";
import { Dropzone, uploadKind } from "./Dropzone";
import { vars } from "./motion";
import { RowsTable } from "./review";
import { Button, Card, cx, Disclosure, ErrorBox, Field, KV, Loading, Notice, Pill, ReasonModal, toast, type Tone as UiTone } from "./ui";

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
            className="reveal group card flex items-center gap-3 px-4 py-3 transition-[box-shadow,transform] duration-200 hover:-translate-y-px hover:shadow-[var(--shadow-raise)]"
            style={vars({ "--i": i })}
          >
            <Sigma className="size-[18px] shrink-0 text-fg-3" aria-hidden />
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-semibold text-fg">Statement of values</span>
              <span className="block truncate text-xs text-fg-3" title={line}>
                {line}
              </span>
            </span>
            <span className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-accent">
              Open <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" />
            </span>
          </Link>
        );
      })}
    </div>
  );
}

/* ---------- PRD v2.1 §7 Claim Intake: bulk upload and the email queue ---------- */

const OUTCOME_TONE: Record<string, UiTone> = { duplicate: "amber", unreadable: "red", conflict: "orange", failed: "red", unclassified: "amber" };
const OUTCOME_LABEL: Record<string, string> = {
  duplicate: "Duplicate",
  unreadable: "Unreadable",
  conflict: "Claim number conflict",
  failed: "Failed",
  unclassified: "Unclassified",
};

type Exception = { key: string; filename: string; kind: string; message: string; documentId?: string | null; hint?: string };

/** Bulk upload: the claim number is the only thing typed. Normal files are linked automatically; only exceptions show. */
export function BulkPanel() {
  const [claimNo, setClaimNo] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [result, setResult] = useState<BulkResult | null>(null);
  const bulk = useBulkUpload();
  const progress = useBatchProgress(result?.claim_id, result?.since);

  const add = (incoming: File[]) =>
    setFiles((cur) => {
      const seen = new Set(cur.map((f) => `${f.name}:${f.size}`));
      return [...cur, ...incoming.filter((f) => !seen.has(`${f.name}:${f.size}`))];
    });
  const bytes = files.reduce((n, f) => n + f.size, 0);
  const ready = claimNo.trim().length >= 4 && files.length > 0;

  const send = () =>
    bulk.mutate(
      { claimNumber: claimNo.trim(), files },
      {
        onSuccess: (r) => {
          setResult(r);
          setFiles([]);
          toast(r.claim_created ? `${r.claim_id} created and submitted` : `Files added to ${r.claim_id}`);
        },
      },
    );

  // exceptions: what the upload itself rejected or held, then what reading found (unclassified, failed, duplicates)
  const exceptions: Exception[] = [];
  const seen = new Set<string>();
  for (const f of result?.files ?? []) {
    if (!f.needs_action) continue;
    const k = `${f.filename}|${f.outcome}`;
    seen.add(`${f.filename}|${f.outcome}`);
    exceptions.push({
      key: k + exceptions.length,
      filename: f.filename,
      kind: f.outcome,
      message: f.message,
      documentId: f.document_id,
      hint: f.outcome === "conflict" ? "Held in the Email intake queue: assign it to the right claim there." : undefined,
    });
  }
  for (const n of progress.data?.needs_action ?? []) {
    if (n.kind === "duplicate" && seen.has(`${n.filename}|duplicate`)) continue;
    exceptions.push({ key: n.document_id, filename: n.filename, kind: n.kind, message: n.message, documentId: n.document_id });
  }
  const reading = progress.data && progress.data.pending > 0 ? progress.data : null;

  return (
    <Card title="Bulk upload" subtitle="Enter the claim number and drop the documents. Everything else is read from them.">
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-[minmax(0,16rem)_minmax(0,1fr)]">
          <Field label="Claim number" required hint="An existing claim is used; a new number creates a provisional claim.">
            <input
              className="input"
              value={claimNo}
              placeholder="CLM-78452"
              autoComplete="off"
              disabled={bulk.isPending}
              onChange={(e) => setClaimNo(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && ready && send()}
            />
          </Field>
          <div className="min-w-0 self-end text-sm text-fg-2">
            {files.length ? (
              <span>
                <span className="font-medium text-fg">{files.length} file{files.length === 1 ? "" : "s"}</span> · {fileSize(bytes)}
                <button type="button" className="ml-2 text-accent underline underline-offset-2" onClick={() => setFiles([])}>
                  Clear
                </button>
              </span>
            ) : (
              <span className="text-fg-3">No files chosen yet</span>
            )}
          </div>
        </div>
        <Dropzone onFiles={add} disabled={bulk.isPending} compact={!!files.length} />
        {files.length > 0 && (
          <ul className="max-h-40 divide-y divide-line overflow-auto rounded-lg ring-1 ring-line ring-inset">
            {files.map((f) => (
              <li key={f.name + f.size} className="flex items-center gap-2 px-3 py-1.5 text-sm">
                <KindIcon kind={uploadKind(f) ?? undefined} />
                <span className="min-w-0 flex-1 truncate">{f.name}</span>
                <span className="text-xs text-fg-3">{fileSize(f.size)}</span>
                <button
                  type="button"
                  aria-label={`Remove ${f.name}`}
                  className="text-fg-3 hover:text-fg"
                  onClick={() => setFiles((c) => c.filter((x) => x !== f))}
                >
                  <X className="size-4" />
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="flex flex-wrap items-center justify-end gap-3">
          {bulk.isError && <ErrorBox error={bulk.error} className="mr-auto" />}
          <Button disabled={!ready} loading={bulk.isPending} onClick={send}>
            <CloudUpload className="size-4" /> Upload{files.length ? ` ${files.length} file${files.length === 1 ? "" : "s"}` : ""}
          </Button>
        </div>

        {result && (
          <div className="anim-fade space-y-3 border-t border-line pt-4">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
              <span className="font-display text-[15px] font-semibold text-fg">{result.claim_id}</span>
              <span className="text-fg-2">
                {result.counts.filed + result.counts.duplicate} filed
                {result.claim_created ? " · provisional claim created" : ""}
                {result.submitted ? " · submitted for processing" : ""}
              </span>
              <Link to={`/claims/${result.claim_id}`} className="ml-auto inline-flex items-center gap-1 text-accent hover:underline">
                Open claim <ArrowRight className="size-3.5" />
              </Link>
            </div>
            {reading && (
              <div className="flex items-center gap-2 text-sm text-fg-2">
                <LoaderCircle className="size-4 animate-spin text-accent" /> Reading {reading.done} of {reading.total}
              </div>
            )}
            {exceptions.length === 0 ? (
              <Notice tone="ok">
                {reading ? "No file needs you so far." : "Every file was linked automatically. Nothing needs you."}
              </Notice>
            ) : (
              <div>
                <div className="mb-1.5 text-xs font-semibold tracking-wide text-fg-3 uppercase">Needs you · {exceptions.length}</div>
                <ul className="divide-y divide-line rounded-lg ring-1 ring-line ring-inset">
                  {exceptions.map((x) => (
                    <li key={x.key} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2">
                      <KindIcon kind={undefined} />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-sm font-medium text-fg">{x.filename}</div>
                        <div className="text-xs text-fg-2">{x.hint ?? x.message}</div>
                      </div>
                      <Pill tone={OUTCOME_TONE[x.kind] ?? "slate"}>{OUTCOME_LABEL[x.kind] ?? x.kind}</Pill>
                      {x.documentId && (
                        <Link to={`/claims/${result.claim_id}/documents/${x.documentId}`} className="text-xs text-accent hover:underline">
                          Open
                        </Link>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}

const WHERE: Record<string, string> = { subject: "subject", filename: "file name", body: "message", attachment: "attachment text" };

/** Email intake: poller status, "Check inbox now" and the Ambiguous Intake queue with its three actions. */
export function EmailPanel() {
  const status = useMailStatus();
  const items = useIntakeItems();
  const scan = useScan();
  const act = useItemAction();
  const [dialog, setDialog] = useState<{ item: IntakeItemT; action: ItemAction } | null>(null);
  const s = status.data;
  const queue = items.data ?? [];

  const check = () =>
    scan.mutate(undefined, {
      onSuccess: (r) => {
        const c = r.counts;
        const total = c.attached + c.ambiguous + c.duplicate + c.failed;
        toast(total ? `${c.attached} attached, ${c.ambiguous} to review${c.duplicate ? `, ${c.duplicate} duplicate` : ""}${c.failed ? `, ${c.failed} failed` : ""}` : "Inbox checked: nothing new");
      },
    });

  const run = (reason: string, value: string) => {
    if (!dialog) return;
    const body: Record<string, string> = { reason };
    if (dialog.action !== "discard") body.claim_id = value;
    act.mutate(
      { id: dialog.item.id, action: dialog.action, body },
      {
        onSuccess: (r) => {
          setDialog(null);
          toast(dialog.action === "discard" ? "Discarded" : `Filed to ${r.claim_id}`);
        },
      },
    );
  };

  const first = dialog?.item.candidates[0]?.claim_id ?? "";
  return (
    <Card
      title="Email intake"
      subtitle="Claim emails are read automatically. Anything that cannot be tied to exactly one claim waits here."
      actions={
        <Button variant="secondary" size="sm" loading={scan.isPending} onClick={check}>
          <RefreshCw className="size-3.5" /> Check inbox now
        </Button>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm text-fg-2">
          <span className="inline-flex items-center gap-1.5">
            <span className={cx("size-2 rounded-full", s?.running ? "bg-ok" : "bg-fg-3")} />
            {s ? (s.running ? `Watching every ${s.interval_seconds}s` : "Checks run on request") : "Loading"}
          </span>
          {s && <span>Folder{s.imap.enabled ? " + IMAP" : ""}: {s.imap.enabled ? s.imap.host : "IMAP off"}</span>}
          {s?.last_run && <span>Last check {ago(s.last_run)}</span>}
          {s?.last_result && (
            <span>
              Last: {s.last_result.attached} attached · {s.last_result.ambiguous} to review
              {s.last_result.duplicate ? ` · ${s.last_result.duplicate} duplicate` : ""}
              {s.last_result.failed ? ` · ${s.last_result.failed} failed` : ""}
            </span>
          )}
        </div>
        {s?.last_error && <Notice tone="warn">Mailbox problem: {s.last_error}</Notice>}

        {items.isLoading ? (
          <Loading label="Loading the queue" />
        ) : queue.length === 0 ? (
          <Notice tone="ok">Nothing waiting. Emails with one known claim number are attached automatically.</Notice>
        ) : (
          <div>
            <div className="mb-1.5 text-xs font-semibold tracking-wide text-fg-3 uppercase">Ambiguous intake · {queue.length}</div>
            <ul className="space-y-2">
              {queue.map((it) => (
                <li key={it.id} className="rounded-lg p-3 ring-1 ring-line ring-inset">
                  <div className="flex flex-wrap items-start gap-x-3 gap-y-1">
                    <Mail className="mt-0.5 size-4 shrink-0 text-fg-3" aria-hidden />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium text-fg">{it.subject || "(no subject)"}</div>
                      <div className="truncate text-xs text-fg-3">
                        {it.sender ?? "unknown sender"}
                        {it.received_at ? ` · ${dateTime(it.received_at)}` : ""}
                        {it.attachments.length ? ` · ${it.attachments.length} attachment${it.attachments.length === 1 ? "" : "s"}` : ""}
                      </div>
                    </div>
                    <Pill tone="amber">{it.channel === "upload" ? "Claim number conflict" : "Needs a claim"}</Pill>
                  </div>
                  <div className="mt-2 text-sm text-fg-2">{it.reason}</div>
                  {it.candidates.length > 0 && (
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {it.candidates.map((c) => (
                        <span key={c.claim_id} className="rounded-md bg-surface-3 px-2 py-0.5 text-xs text-fg-2 ring-1 ring-line ring-inset">
                          {c.claim_id} · in {WHERE[c.where] ?? c.where}
                          {c.known ? "" : " · not in system"}
                        </span>
                      ))}
                    </div>
                  )}
                  {it.body_excerpt && it.channel !== "upload" && (
                    <Disclosure title="Message" plain className="mt-2">
                      <p className="max-h-40 overflow-auto text-xs whitespace-pre-wrap text-fg-2">{it.body_excerpt}</p>
                      {it.attachments.length > 0 && (
                        <ul className="mt-2 text-xs text-fg-3">
                          {it.attachments.map((a) => (
                            <li key={a.sha256}>
                              {a.filename} · {fileSize(a.size)}
                            </li>
                          ))}
                        </ul>
                      )}
                    </Disclosure>
                  )}
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button size="sm" onClick={() => setDialog({ item: it, action: "assign" })}>
                      Assign to claim
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => setDialog({ item: it, action: "create-claim" })}>
                      Create claim
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setDialog({ item: it, action: "discard" })}>
                      Discard
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <ReasonModal
        open={!!dialog}
        title={dialog?.action === "assign" ? "Assign to a claim" : dialog?.action === "create-claim" ? "Create a claim from this item" : "Discard this item"}
        description={
          dialog?.action === "discard"
            ? "The original stays stored; nothing is attached to any claim."
            : "The email and its attachments are filed to the claim and it is submitted for processing."
        }
        valueLabel={dialog?.action === "discard" ? undefined : dialog?.action === "create-claim" ? "New claim number (leave the suggestion or change it)" : "Claim number"}
        initialValue={first}
        reasonRequired
        confirmLabel={dialog?.action === "discard" ? "Discard" : dialog?.action === "create-claim" ? "Create and file" : "Assign"}
        confirmVariant={dialog?.action === "discard" ? "danger" : "primary"}
        busy={act.isPending}
        error={act.error}
        onClose={() => setDialog(null)}
        onSubmit={run}
      />
    </Card>
  );
}
