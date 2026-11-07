import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { useMutation } from "@tanstack/react-query";
import { Copy, FileText, Grid2x2, Layers, Rows3, ScanText, Search, SquarePen, RefreshCw, X } from "lucide-react";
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

function Badges({ d, parent }: { d: DocT; parent?: DocT }) {
  return (
    <div className="flex flex-wrap gap-1">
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
  const all = useMemo(() => (docs.data ?? []).filter((d) => d.status !== "retired"), [docs.data]);
  const byId = useMemo(() => new Map(all.map((d) => [d.id, d])), [all]);
  const types = useMemo(() => {
    const m = new Map<string, number>();
    all.forEach((d) => m.set(d.doc_type_label, (m.get(d.doc_type_label) ?? 0) + 1));
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }, [all]);
  const term = q.trim().toLowerCase();
  const list = all.filter((d) => (!type || d.doc_type_label === type) && (!term || d.filename.toLowerCase().includes(term)));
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
        ) : !list.length ? (
          <Empty icon={<FileText className="size-6" />} title={all.length ? "No files match" : "No documents yet"}>
            {all.length ? "Try another name or type." : "Drop the FNOL, policy, adjuster report, estimates, invoices and photos above."}
          </Empty>
        ) : view === "grid" ? (
          <ul className="grid gap-4 p-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {list.map((d, i) => {
              const busy = BUSY.has(d.status);
              return (
                <li key={d.id} className="reveal group flex flex-col overflow-hidden rounded-xl bg-white ring-1 ring-slate-200 transition-shadow duration-200 hover:shadow-[0_12px_28px_-18px_rgb(15_26_61/0.5)]" style={vars({ "--i": Math.min(i, 10) })}>
                  <Link to={href(d)} className="relative block aspect-[4/3] overflow-hidden bg-slate-100" aria-label={`Open ${d.filename}`}>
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
                      <Link to={href(d)} className="block truncate text-sm font-medium text-slate-800 hover:text-brand-700" title={d.filename}>
                        {d.filename}
                      </Link>
                      <div className="mt-1 flex items-center gap-2 text-xs text-slate-500">
                        <span className="truncate">{d.doc_type_label}</span>
                        {d.doc_type && <Confidence value={d.doc_type_confidence} />}
                      </div>
                    </div>
                    <Badges d={d} parent={d.parent_id ? byId.get(d.parent_id) : undefined} />
                    {d.status_detail && <p className="line-clamp-2 text-xs text-slate-500">{d.status_detail}</p>}
                    <div className="mt-auto flex items-center justify-between pt-1 text-[11px] text-slate-400">
                      <span title={dateTime(d.uploaded_at)}>
                        {fileSize(d.size)} · {ago(d.uploaded_at)}
                      </span>
                      <DocActions d={d} canType={canType} canRetry={canRetry} onType={() => setFix(d)} onReprocess={() => reprocess.mutate(d)} />
                    </div>
                  </div>
                </li>
              );
            })}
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
                {list.map((d) => (
                  <tr key={d.id}>
                    <td className="max-w-[320px]">
                      <Link to={href(d)} className="flex items-center gap-3">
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
                      <Badges d={d} parent={d.parent_id ? byId.get(d.parent_id) : undefined} />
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
