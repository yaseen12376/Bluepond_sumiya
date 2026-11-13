import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { useMutation } from "@tanstack/react-query";
import { ArrowRight, Camera, Copy, CornerDownRight, FileText, Grid2x2, Layers, Mail, Paperclip, Rows3, ScanText, Search, Sigma, SquarePen, RefreshCw, X } from "lucide-react";
import { api } from "../../api";
import { useAuth } from "../../auth";
import { useDocs, useRefreshClaim, useUpload } from "../../hooks";
import type { DocT } from "../../types";
import { ago, dateTime, fileSize } from "../../format";
import { DOC_TYPES, PACKET } from "../../docTypes";
import { Dropzone } from "../../components/Dropzone";
import { vars } from "../../components/motion";
import { ReviewPill } from "../../components/review";
import { Button, Card, Confidence, cx, Empty, ErrorBox, errText, Field, IconButton, Modal, Pill, Skeleton, toast } from "../../components/ui";
import { useClaim } from "./ClaimLayout";

const BUSY = new Set(["uploaded", "processing"]);

/** Change a document's type. The machine classification is kept; the correction is stored and audited separately. */
export function TypeModal({ doc, claimId, onClose }: { doc: DocT | null; claimId: string; onClose: () => void }) {
  const refresh = useRefreshClaim(claimId);
  const [type, setType] = useState("");
  const [reason, setReason] = useState("");
  const split = doc?.doc_type === PACKET; // "treat as one document": the parts are retired, the whole file is read
  useEffect(() => {
    if (doc) {
      setType(doc.doc_type === PACKET ? (doc.segmentation?.whole_doc_type ?? "other") : (doc.doc_type ?? "other"));
      setReason("");
    }
  }, [doc]);
  const save = useMutation({
    mutationFn: () => api.patch<DocT>(`/api/documents/${doc!.id}/type`, { doc_type: type, reason: reason.trim() }),
    onSuccess: () => {
      refresh();
      toast(split ? "The file is being read as one document. Its parts are kept in the record." : type !== doc?.doc_type ? "Type corrected. The document is being re-read as its new type." : "Type confirmed");
      onClose();
    },
  });
  const ok = !!type && reason.trim().length >= 3;
  const parts = doc?.segmentation?.parts.length ?? 0;
  return (
    <Modal
      open={!!doc}
      onClose={() => !save.isPending && onClose()}
      title={split ? "Treat as one document" : "Document type"}
      icon={<SquarePen className="size-4 text-brand-600" />}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button disabled={!ok} loading={save.isPending} onClick={() => save.mutate()}>
            {split ? "Treat as one document" : type !== doc?.doc_type ? "Correct type" : "Confirm type"}
          </Button>
        </>
      }
    >
      {doc && (
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (ok) save.mutate();
          }}
        >
          <div className="rounded-lg bg-slate-50 px-3 py-2.5 text-sm ring-1 ring-slate-200/70">
            <div className="truncate font-medium text-slate-800">{doc.filename}</div>
            {split ? (
              <div className="mt-0.5 text-xs text-slate-500">
                The AI found <b className="font-medium text-slate-700">{parts} documents</b> in this file. Treating it as one retires those parts (they stay in the record) and reads the whole file as the type below.
              </div>
            ) : (
              <div className="mt-0.5 text-xs text-slate-500">
                AI read it as <b className="font-medium text-slate-700">{DOC_TYPES.find(([k]) => k === doc.machine_doc_type)?.[1] ?? "unclassified"}</b>
                {doc.doc_type_confidence !== null && ` (${Math.round(doc.doc_type_confidence * 100)}%)`}
                {doc.classification?.reason && `: ${doc.classification.reason}`}
              </div>
            )}
          </div>
          <Field label="Type" required>
            <select className="input" value={type} onChange={(e) => setType(e.target.value)} autoFocus>
              {DOC_TYPES.map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Reason" required hint="Stored in the audit trail with your name and the time.">
            <textarea className="input min-h-[72px]" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Page 1 is the policy declarations" />
          </Field>
          {save.error ? <ErrorBox error={save.error} /> : null}
        </form>
      )}
    </Modal>
  );
}

/** "pp. 12-30" for a part of a split file. */
export const partPages = (d: Pick<DocT, "page_from" | "page_to">) =>
  d.page_from == null ? "" : d.page_to && d.page_to !== d.page_from ? `pp. ${d.page_from}–${d.page_to}` : `p. ${d.page_from}`;

/** A photo printed on a page of another file, filed as its own document (fig-v1). Shown through its file's chip. */
const isFigure = (d: DocT) => d.source?.channel === "figure";

/** "Scan read on page 6": a scanned paper placed on a page with text, read into that page by OCR. Not shown when every
 * page is a scan (the OCR badge already says so). */
function scanNote(d: DocT): string | null {
  const f = d.meta?.figures;
  const pages = f?.document_pages ?? [];
  if (!f?.documents || (pages.length && pages.length >= d.pages)) return null;
  if (!pages.length) return `${f.documents} scan${f.documents === 1 ? "" : "s"} read by OCR`;
  return `Scan read on page${pages.length === 1 ? "" : "s"} ${pages.join(", ")}`;
}

function Badges({ d, parent, photos }: { d: DocT; parent?: DocT; photos?: { n: number; href: string } }) {
  const scans = scanNote(d);
  return (
    <div className="flex flex-wrap gap-1">
      {photos && photos.n > 0 && (
        <Link
          to={photos.href}
          className="press group/ph inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-0.5 text-xs font-medium whitespace-nowrap text-brand-700 ring-1 ring-brand-600/20 ring-inset transition-colors hover:bg-brand-100"
        >
          <Camera className="size-3" /> {photos.n} photo{photos.n === 1 ? "" : "s"} found in this file
          <ArrowRight className="size-3 transition-transform duration-200 group-hover/ph:translate-x-0.5 motion-reduce:transition-none" />
        </Link>
      )}
      {scans && (
        <Pill tone="slate">
          <ScanText className="size-3" /> {scans}
        </Pill>
      )}
      {d.kind === "email" && (
        <Pill tone="blue">
          <Mail className="size-3" /> Email
        </Pill>
      )}
      {d.kind === "sheet" && d.doc_type === "sov" && (
        <Pill tone="teal">
          <Sigma className="size-3" /> Read by rules
        </Pill>
      )}
      {d.is_segment && (
        <Pill tone="slate">
          <Layers className="size-3" /> Part of {parent ? parent.filename : "a file"}, {partPages(d)}
        </Pill>
      )}
      {d.doc_type === PACKET && d.segmentation && (
        <Pill tone="blue">
          <Layers className="size-3" /> Split into {d.segmentation.parts.length}
        </Pill>
      )}
      {d.classification_needs_review && <ReviewPill status="unreviewed" needs />}
      {d.doc_type_corrected && <Pill tone="blue">Type corrected</Pill>}
      {d.ocr_used && (
        <Pill tone="slate">
          <ScanText className="size-3" /> OCR
        </Pill>
      )}
      {d.duplicate_of && (
        <Pill tone="purple">
          <Copy className="size-3" /> Duplicate
        </Pill>
      )}
    </div>
  );
}

function DocActions({ d, onType, onReprocess, canType, canRetry }: { d: DocT; onType: () => void; onReprocess: () => void; canType: boolean; canRetry: boolean }) {
  return (
    <div className="flex items-center gap-0.5">
      {canType && d.status !== "duplicate" && (
        <IconButton title={d.doc_type === PACKET ? "Treat as one document" : "Change document type"} onClick={onType}>
          <SquarePen className="size-4" />
        </IconButton>
      )}
      {canRetry && !BUSY.has(d.status) && (
        <IconButton title="Read this document again" onClick={onReprocess}>
          <RefreshCw className="size-4" />
        </IconButton>
      )}
    </div>
  );
}

/** The outermost email above a document (an attachment, a nested email, a part of an attachment), or null. */
function emailOf(d: DocT, byId: Map<string, DocT>): DocT | null {
  let root: DocT | null = null;
  const seen = new Set<string>();
  for (let cur = d; cur.parent_id && !seen.has(cur.id); ) {
    seen.add(cur.id);
    const p = byId.get(cur.parent_id);
    if (!p) break;
    if (p.kind === "email") root = p;
    cur = p;
  }
  return root;
}

/** One card in the file grid, or an email with every file that arrived with it. */
type Entry = { doc: DocT } | { email: DocT; items: DocT[]; total: number };

function DocCard({ d, i, href, parent, actions, photos }: { d: DocT; i: number; href: string; parent?: DocT; actions: ReactNode; photos?: { n: number; href: string } }) {
  const busy = BUSY.has(d.status);
  return (
    <li className="reveal group flex flex-col overflow-hidden rounded-xl bg-white ring-1 ring-slate-200 transition-shadow duration-200 hover:shadow-[0_12px_28px_-18px_rgb(15_26_61/0.5)]" style={vars({ "--i": Math.min(i, 10) })}>
      <Link to={href} className="relative block aspect-[4/3] overflow-hidden bg-slate-100" aria-label={`Open ${d.filename}`}>
        {d.thumb ? (
          <img src={d.thumb} alt="" loading="lazy" className="size-full object-cover object-top transition-transform duration-[600ms] group-hover:scale-[1.03]" />
        ) : (
          <div className="grid size-full place-items-center text-slate-300">
            <FileText className="size-10" />
          </div>
        )}
        {busy && (
          <div className="absolute inset-0 overflow-hidden bg-navy-950/35">
            <div className="scan-grid absolute inset-0" />
            <div className="scan-beam" />
          </div>
        )}
        <span className="absolute top-2 left-2">
          <Pill status={d.status} className="shadow-sm" />
        </span>
        {d.pages > 1 && (
          <span className="absolute right-2 bottom-2 rounded-md bg-navy-950/75 px-1.5 py-0.5 text-[11px] font-medium text-white backdrop-blur">
            {d.pages} pages
          </span>
        )}
      </Link>
      <div className="flex flex-1 flex-col gap-2 p-3.5">
        <div className="min-w-0">
          <Link to={href} className="block truncate text-sm font-medium text-slate-800 hover:text-brand-700" title={d.filename}>
            {d.filename}
          </Link>
          <div className="mt-1 flex items-center gap-2 text-xs text-slate-500">
            <span className="truncate">{d.doc_type_label}</span>
            {d.doc_type && <Confidence value={d.doc_type_confidence} />}
          </div>
        </div>
        <Badges d={d} parent={parent} photos={photos} />
        {d.status_detail && <p className="line-clamp-2 text-xs text-slate-500">{d.status_detail}</p>}
        <div className="mt-auto flex items-center justify-between pt-1 text-[11px] text-slate-400">
          <span title={dateTime(d.uploaded_at)}>
            {fileSize(d.size)} · {ago(d.uploaded_at)}
          </span>
          {actions}
        </div>
      </div>
    </li>
  );
}

/** Subject, sender and what intake did with the email's parts. */
function EmailHead({ email, href, files, hidden }: { email: DocT; href: string; files: number; hidden: number }) {
  const m = email.meta?.email;
  const notFiled = m?.not_filed?.length ?? 0;
  const inline = m?.inline_images_skipped ?? 0;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-1 pb-3">
      <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-white text-brand-600 shadow-sm ring-1 ring-brand-200/70">
        <Mail className="size-4" />
      </span>
      <div className="min-w-0 flex-1 basis-80">
        <Link to={href} className="block truncate text-sm font-semibold text-ink hover:text-brand-700" title={m?.subject || email.filename}>
          {m?.subject || email.filename}
        </Link>
        <div className="truncate text-xs text-slate-500">{[m?.from, m?.date && dateTime(m.date)].filter(Boolean).join(" · ") || email.filename}</div>
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        <Pill tone="blue">
          <Paperclip className="size-3" /> {files} attached file{files === 1 ? "" : "s"}
        </Pill>
        {inline > 0 && (
          <Pill tone="slate" className="hidden sm:inline-flex">
            {inline} inline image{inline === 1 ? "" : "s"} skipped
          </Pill>
        )}
        {notFiled > 0 && <Pill tone="amber">{notFiled} not filed</Pill>}
        {hidden > 0 && <span className="text-xs text-slate-500">{hidden} hidden by the filter</span>}
      </div>
    </div>
  );
}

export default function Documents() {
  const c = useClaim();
  const docs = useDocs(c.id);
  const { can } = useAuth();
  const up = useUpload(c.id);
  const refresh = useRefreshClaim(c.id);
  const [view, setView] = useState<"grid" | "list">("grid");
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [fix, setFix] = useState<DocT | null>(null);
  const reprocess = useMutation({
    mutationFn: (d: DocT) => api.post(`/api/documents/${d.id}/reprocess`),
    onSuccess: () => {
      refresh();
      toast("Queued to be read again");
    },
    onError: (e) => toast(errText(e), "error"),
  });
  const canUpload = can("document.upload") && !c.locked;
  const canType = can("intake.review") && !c.locked;
  const canRetry = can("job.retry") && !c.locked;

  // parts replaced by a re-split or "treat as one document" stay in the record but not in the file list
  const active = useMemo(() => (docs.data ?? []).filter((d) => d.status !== "retired"), [docs.data]);
  const byId = useMemo(() => new Map(active.map((d) => [d.id, d])), [active]);
  // photos printed in a file are listed once, as a chip on that file ("10 photos found in this file"), not as cards
  const { all, photosIn } = useMemo(() => {
    const n = new Map<string, number>();
    const rest = active.filter((d) => {
      if (!isFigure(d) || !d.parent_id || !byId.has(d.parent_id)) return true;
      n.set(d.parent_id, (n.get(d.parent_id) ?? 0) + 1);
      return false;
    });
    return { all: rest, photosIn: n };
  }, [active, byId]);
  const photosOf = (d: DocT) => (photosIn.get(d.id) ? { n: photosIn.get(d.id)!, href: `/claims/${c.id}/photos?from=${d.id}` } : undefined);
  const types = useMemo(() => {
    const m = new Map<string, number>();
    all.forEach((d) => m.set(d.doc_type_label, (m.get(d.doc_type_label) ?? 0) + 1));
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }, [all]);
  const term = q.trim().toLowerCase();
  // an email and the files that came with it stay together; the type filter and search apply to each file
  const entries = useMemo(() => {
    const match = (d: DocT) =>
      (!type || d.doc_type_label === type) && (!term || d.filename.toLowerCase().includes(term) || !!d.meta?.email?.subject?.toLowerCase().includes(term));
    const owner = new Map(all.map((d) => [d.id, emailOf(d, byId)]));
    const members = new Map<string, DocT[]>();
    all.forEach((d) => {
      const e = owner.get(d.id) ?? (d.kind === "email" ? d : null);
      if (!e) return;
      const m = members.get(e.id);
      if (m) m.push(d);
      else members.set(e.id, [d]);
    });
    const out: Entry[] = [];
    all.forEach((d) => {
      if (owner.get(d.id)) return; // shown inside its email's group
      const group = d.kind === "email" ? (members.get(d.id) ?? []) : [];
      if (group.length > 1) {
        const items = group.filter(match);
        if (items.length) out.push({ email: d, items, total: group.length });
      } else if (match(d)) out.push({ doc: d });
    });
    return out;
  }, [all, byId, type, term]);
  const listRows = entries.flatMap((e) =>
    "doc" in e ? [{ d: e.doc, nested: false, grouped: false }] : e.items.map((d) => ({ d, nested: d.id !== e.email.id, grouped: true })),
  );
  const parentOf = (d: DocT) => (d.parent_id ? byId.get(d.parent_id) : undefined);
  const actionsFor = (d: DocT) => <DocActions d={d} canType={canType} canRetry={canRetry} onType={() => setFix(d)} onReprocess={() => reprocess.mutate(d)} />;
  const pages = all.reduce((n, d) => n + (d.is_segment ? 0 : d.pages), 0); // a part's pages are its file's pages
  const nDocs = all.filter((d) => d.doc_type !== PACKET).length;
  const href = (d: DocT) => `/claims/${c.id}/documents/${d.id}`;

  return (
    <div className="space-y-5">
      {canUpload && (
        <Card
          title="Add documents"
          subtitle="Each file is read on this machine: pages, type, fields with their sources, and damage photos."
          actions={up.isPending && <Pill status="processing">Uploading</Pill>}
        >
          <Dropzone onFiles={(f) => up.mutate(f)} disabled={up.isPending} compact={all.length > 0} />
        </Card>
      )}

      <Card
        title="Claim file"
        subtitle={docs.data ? `${nDocs} document${nDocs === 1 ? "" : "s"} · ${pages} page${pages === 1 ? "" : "s"}` : "Loading…"}
        actions={
          <>
            <div className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-slate-400" />
              <input className="input !w-56 !py-1.5 pr-7 pl-8" placeholder="Find a file" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Find a file" />
              {q && (
                <button type="button" aria-label="Clear" onClick={() => setQ("")} className="absolute top-1/2 right-2 -translate-y-1/2 text-slate-400 hover:text-slate-700">
                  <X className="size-3.5" />
                </button>
              )}
            </div>
            <div className="flex rounded-lg bg-slate-100 p-0.5 ring-1 ring-slate-200/60" role="group" aria-label="Layout">
              {(
                [
                  ["grid", Grid2x2, "Grid"],
                  ["list", Rows3, "List"],
                ] as const
              ).map(([k, Icon, label]) => (
                <button
                  key={k}
                  type="button"
                  aria-pressed={view === k}
                  title={label}
                  onClick={() => setView(k)}
                  className={cx("press grid size-7 place-items-center rounded-md", view === k ? "bg-white text-brand-700 shadow-sm" : "text-slate-500 hover:text-slate-800")}
                >
                  <Icon className="size-4" />
                </button>
              ))}
            </div>
          </>
        }
        flush
      >
        {types.length > 1 && (
          <div className="flex gap-1.5 overflow-x-auto border-b border-slate-100 px-5 py-2.5 scroll-thin" role="group" aria-label="Filter by type">
            {[["", all.length] as [string, number], ...types].map(([t, n]) => (
              <button
                key={t || "all"}
                type="button"
                aria-pressed={type === t}
                onClick={() => setType(t)}
                className={cx(
                  "press shrink-0 rounded-full px-3 py-1 text-xs font-medium ring-1",
                  type === t ? "bg-navy-900 text-white ring-navy-900" : "bg-white text-slate-600 ring-slate-200 hover:bg-slate-50",
                )}
              >
                {t || "All"} <span className={cx("tabular", type === t ? "text-slate-300" : "text-slate-400")}>{n}</span>
              </button>
            ))}
          </div>
        )}

        {docs.isPending ? (
          <div className="grid gap-4 p-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {Array.from({ length: 4 }, (_, i) => (
              <Skeleton key={i} className="h-64" />
            ))}
          </div>
        ) : docs.error ? (
          <div className="p-5">
            <ErrorBox error={docs.error} />
          </div>
        ) : !entries.length ? (
          <Empty icon={<FileText className="size-6" />} title={all.length ? "No files match" : "No documents yet"}>
            {all.length ? "Try another name or type." : "Drop the FNOL, policy, adjuster report, estimates, invoices, emails, spreadsheets and photos above."}
          </Empty>
        ) : view === "grid" ? (
          <ul className="grid gap-4 p-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {entries.map((e, i) =>
              "doc" in e ? (
                <DocCard key={e.doc.id} d={e.doc} i={i} href={href(e.doc)} parent={parentOf(e.doc)} actions={actionsFor(e.doc)} photos={photosOf(e.doc)} />
              ) : (
                <li key={e.email.id} className="reveal col-span-full rounded-2xl bg-brand-50/45 p-3 ring-1 ring-brand-200/60 sm:p-4" style={vars({ "--i": Math.min(i, 10) })}>
                  <EmailHead email={e.email} href={href(e.email)} files={e.total - 1} hidden={e.total - e.items.length} />
                  <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" aria-label={`Files from the email ${e.email.meta?.email?.subject || e.email.filename}`}>
                    {e.items.map((d, j) => (
                      <DocCard key={d.id} d={d} i={i + j + 1} href={href(d)} parent={parentOf(d)} actions={actionsFor(d)} photos={photosOf(d)} />
                    ))}
                  </ul>
                </li>
              ),
            )}
          </ul>
        ) : (
          <div className="overflow-x-auto">
            <table className="tbl tbl-hover">
              <thead>
                <tr>
                  <th>File</th>
                  <th>Type</th>
                  <th>Confidence</th>
                  <th className="text-right">Pages</th>
                  <th>Status</th>
                  <th>Uploaded</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {listRows.map(({ d, nested, grouped }) => (
                  <tr key={d.id} className={cx(grouped && "bg-brand-50/35")}>
                    <td className={cx("max-w-[320px]", grouped && "shadow-[inset_3px_0_0_var(--color-brand-300)]")}>
                      <Link to={href(d)} className={cx("flex items-center gap-3", nested && "pl-4")}>
                        {nested && <CornerDownRight className="-mr-1 size-3.5 shrink-0 text-brand-400" aria-label="Attached to the email above" />}
                        <span className="size-10 shrink-0 overflow-hidden rounded-md bg-slate-100 ring-1 ring-slate-200">
                          {d.thumb && <img src={d.thumb} alt="" loading="lazy" className="size-full object-cover object-top" />}
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate font-medium text-slate-800 hover:text-brand-700">{d.filename}</span>
                          <span className="block text-xs text-slate-500">{fileSize(d.size)}</span>
                        </span>
                      </Link>
                    </td>
                    <td>
                      <div className="text-slate-700">{d.doc_type_label}</div>
                      <Badges d={d} parent={d.parent_id ? byId.get(d.parent_id) : undefined} photos={photosOf(d)} />
                    </td>
                    <td>{d.doc_type ? <Confidence value={d.doc_type_confidence} /> : <span className="text-xs text-slate-400">—</span>}</td>
                    <td className="text-right tabular">{d.pages}</td>
                    <td>
                      <Pill status={d.status} />
                    </td>
                    <td className="text-xs whitespace-nowrap text-slate-500">{dateTime(d.uploaded_at)}</td>
                    <td className="text-right">
                      <DocActions d={d} canType={canType} canRetry={canRetry} onType={() => setFix(d)} onReprocess={() => reprocess.mutate(d)} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <TypeModal doc={fix} claimId={c.id} onClose={() => setFix(null)} />
    </div>
  );
}
