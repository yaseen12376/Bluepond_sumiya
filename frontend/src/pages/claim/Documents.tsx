import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { useMutation } from "@tanstack/react-query";
import { Camera, CornerDownRight, Ellipsis, FileText, Grid2x2, Mail, RefreshCw, Rows3, Search, SquarePen, X } from "lucide-react";
import { api } from "../../api";
import { useAuth } from "../../auth";
import { useDocs, useRefreshClaim, useUpload } from "../../hooks";
import type { DocT } from "../../types";
import { ago, dateTime, fileSize } from "../../format";
import { DOC_TYPES, PACKET } from "../../docTypes";
import { AddFiles, Dropzone } from "../../components/Dropzone";
import { isActive, JOB_LABEL, useJobs } from "../../components/jobs";
import { vars } from "../../components/motion";
import { Button, cx, Empty, ErrorBox, errText, Field, IconButton, Menu, Modal, Skeleton, toast, Verdict } from "../../components/ui";
import { useClaim } from "./ClaimLayout";

const BUSY = new Set(["uploaded", "processing"]);
const typeName = (k: string | null | undefined) => DOC_TYPES.find(([t]) => t === k)?.[1];
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
/** A file name that may wrap after "_", "." and "-" (on phones), so it splits at its parts rather than mid-word. */
const breakable = (name: string) => name.split(/(?<=[_.-])/).flatMap((part, i) => (i ? [<wbr key={i} />, part] : [part]));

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
      icon={<SquarePen className="size-4" />}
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
          <div className="rounded-lg bg-surface-2 px-3 py-2.5 text-sm ring-1 ring-line ring-inset">
            <div className="truncate font-medium text-fg">{doc.filename}</div>
            {split ? (
              <div className="mt-0.5 text-xs text-fg-3">
                The AI found <b className="font-medium text-fg-2">{parts} documents</b> in this file. Treating it as one retires those parts (they stay in the record) and reads the whole file as the type below.
              </div>
            ) : (
              <div className="mt-0.5 text-xs text-fg-3">
                AI read it as <b className="font-medium text-fg-2">{typeName(doc.machine_doc_type) ?? "unclassified"}</b>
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

/** A photo printed on a page of another file, filed as its own document (fig-v1). Shown through its file's line. */
const isFigure = (d: DocT) => d.source?.channel === "figure";

/** "Scan read on page 6": a scanned paper placed on a page with text, read into that page by OCR. Not shown when every
 * page is a scan (the OCR note already says so). */
function scanNote(d: DocT): string | null {
  const f = d.meta?.figures;
  const pages = f?.document_pages ?? [];
  if (!f?.documents || (pages.length && pages.length >= d.pages)) return null;
  if (!pages.length) return `${plural(f.documents, "scan")} read by OCR`;
  return `Scan read on page${pages.length === 1 ? "" : "s"} ${pages.join(", ")}`;
}

/** What the file's one line leaves out, for its tooltip: how it was read, and when it arrived. Every fact is also on the
 * document's own page. */
function facts(d: DocT): string {
  const out: string[] = [];
  if (d.machine_doc_type && d.doc_type !== PACKET) {
    const conf = d.doc_type_confidence == null ? "" : `, ${Math.round(d.doc_type_confidence * 100)}%`;
    out.push(`AI read it as ${typeName(d.machine_doc_type) ?? "unclassified"}${conf}`);
  }
  if (d.doc_type_corrected) out.push("Type corrected by a reviewer");
  const scans = scanNote(d);
  if (scans) out.push(scans);
  else if (d.ocr_used) out.push("Text read by OCR");
  if (d.kind === "sheet" && d.doc_type === "sov") out.push("Totals added up by rules");
  if (d.status === "processed" && d.status_detail && d.doc_type !== PACKET) out.push(d.status_detail);
  out.push(`${fileSize(d.size)}, uploaded ${dateTime(d.uploaded_at)}`);
  return out.join(" · ");
}

/** The steps a file is read in. A step's place gives the bar its length; the step running gives it its sheen. */
const STEP: Record<string, number> = { ingest: 1, classify: 2, extract: 3, photo: 3, second_opinion: 3 };
const STEPS = 3;
type Reading = { label: string; step: number; running: boolean };

/** Each file's current reading step, from the claim's job list (the same request the claim header's jobs line uses). */
function useReading(claimId: string): Map<string, Reading> {
  const jobs = useJobs(claimId);
  return useMemo(() => {
    const m = new Map<string, Reading>();
    for (const j of jobs.data ?? []) {
      if (!j.document_id || !isActive(j)) continue;
      const running = j.status === "running";
      const cur = m.get(j.document_id);
      if (cur && (cur.running || !running)) continue; // a running step wins over a queued one
      m.set(j.document_id, { label: JOB_LABEL[j.kind] ?? "Reading", step: STEP[j.kind] ?? 1, running });
    }
    return m;
  }, [jobs.data]);
}

/** A thin bar: how far along a file is (its step of three, or its photos read so far), with a sheen while work runs. */
function ReadBar({ value, running, className }: { value: number; running: boolean; className?: string }) {
  return (
    <div aria-hidden className={cx("h-[3px] overflow-hidden bg-surface-3", className)}>
      <div
        className={cx("relative h-full overflow-hidden rounded-r-full bg-accent-solid transition-[width] duration-700 ease-[var(--ease-expressive)]", running && "seg-live")}
        style={{ width: `${Math.max(6, Math.min(100, value * 100))}%` }}
      />
    </div>
  );
}

type Photos = { n: number; busy: number; href: string };

/** Where a file is in its reading, for the bar and its line: null when nothing about it is being read. */
function progressOf(d: DocT, reading: Reading | undefined, photos: Photos | undefined): { value: number; running: boolean; text: string } | null {
  if (BUSY.has(d.status)) {
    const r = reading ?? { label: d.status === "uploaded" ? "Queued" : "Reading", step: 1, running: d.status === "processing" };
    return { value: (r.step - 0.5) / STEPS, running: r.running, text: `${r.running ? r.label : "Queued"} · step ${r.step} of ${STEPS}` };
  }
  if (photos?.busy) return { value: (photos.n - photos.busy) / photos.n, running: true, text: `Reading its photos · ${photos.n - photos.busy} of ${photos.n} done` };
  return null;
}

/** One quiet line: what the file is and how long it is. Photos printed in it link to them. */
/** A file's type and pages ("Invoice · 2 pages"); a part of a split packet names its pages in the packet instead. */
const metaText = (d: DocT, parent?: DocT, pages = true) =>
  [
    d.doc_type === PACKET && d.segmentation ? `Split into ${plural(d.segmentation.parts.length, "document")}` : d.doc_type_label,
    d.is_segment ? `${partPages(d)}${parent ? ` of ${parent.filename}` : ""}` : pages && d.pages > 0 ? plural(d.pages, "page") : null,
  ]
    .filter(Boolean)
    .join(" · ");

function Meta({ d, parent, photos, pages = true, className }: { d: DocT; parent?: DocT; photos?: Photos; pages?: boolean; className?: string }) {
  const tip = facts(d);
  return (
    <p className={cx("flex min-w-0 items-center gap-1.5 text-[12px] text-fg-3", className)}>
      <span className="min-w-0 truncate" title={tip}>
        {metaText(d, parent, pages)}
      </span>
      <span className="sr-only">. {tip}</span>
      {photos && photos.n > 0 && (
        <Link
          to={photos.href}
          className="press inline-flex shrink-0 items-center gap-1 rounded font-medium text-accent hover:underline focus-visible:outline-2 focus-visible:outline-accent"
          title="Open the photos printed in this file"
        >
          <span aria-hidden>·</span>
          <Camera className="size-3" aria-hidden />
          {plural(photos.n, "photo")}
        </Link>
      )}
    </p>
  );
}

/** The one thing to know about a file, when there is one: how far its reading is, a type the AI was unsure of, a failed
 * read, or a copy of another file. Nothing for a file read without a problem. */
function Note({ d, progress, canType, onType }: { d: DocT; progress: ReturnType<typeof progressOf>; canType: boolean; onType: () => void }) {
  if (progress)
    return (
      <p className="flex min-w-0 items-center gap-1.5 text-[12px] font-medium text-accent" role="status">
        <span className="live-dot shrink-0" aria-hidden />
        <span className="truncate">{progress.text}</span>
      </p>
    );
  if (d.status === "failed")
    return (
      <p className="line-clamp-2 text-[12px] text-danger" title={d.status_detail ?? undefined}>
        Couldn't be read{d.status_detail ? `: ${d.status_detail}` : ""}
      </p>
    );
  if (d.status === "duplicate")
    return (
      <p className="truncate text-[12px] text-fg-3" title={d.status_detail ?? undefined}>
        {d.status_detail ?? "A copy of another file"}, so not read twice
      </p>
    );
  if (d.classification_needs_review) {
    const body = (
      <>
        <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-warn" />
        Type to check: the AI wasn't sure
      </>
    );
    return canType ? (
      <button
        type="button"
        onClick={onType}
        className="press -mx-1 inline-flex w-fit items-center gap-1.5 rounded px-1 text-left text-[12px] font-medium text-warn hover:bg-warn-soft focus-visible:outline-2 focus-visible:outline-accent"
      >
        {body}
      </button>
    ) : (
      <p className="inline-flex items-center gap-1.5 text-[12px] font-medium text-warn">{body}</p>
    );
  }
  return null;
}

function DocActions({
  d,
  onType,
  onReprocess,
  canType,
  canRetry,
  compact = false,
}: {
  d: DocT;
  onType: () => void;
  onReprocess: () => void;
  canType: boolean;
  canRetry: boolean;
  /** a grid card: on phones the two buttons fold into one menu so the file name keeps the card's width */
  compact?: boolean;
}) {
  const typeLabel = d.doc_type === PACKET ? "Treat as one document" : "Change document type";
  const showType = canType && d.status !== "duplicate";
  const showRetry = canRetry && !BUSY.has(d.status);
  if (!showType && !showRetry) return null;
  return (
    <>
      {compact && (
        <span className="sm:hidden">
          <Menu
            label={`Actions for ${d.filename}`}
            trigger={<Ellipsis className="size-4" />}
            width="w-56"
            items={[
              ...(showType ? [{ id: "type", label: typeLabel, icon: <SquarePen />, onSelect: onType }] : []),
              ...(showRetry ? [{ id: "retry", label: "Read this document again", icon: <RefreshCw />, onSelect: onReprocess }] : []),
            ]}
            triggerClassName="press inline-flex size-8 items-center justify-center rounded-lg text-fg-3 hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent"
          />
        </span>
      )}
      <div className={cx("flex items-center gap-0.5", compact && "max-sm:hidden")}>
        {showType && (
          <IconButton title={typeLabel} onClick={onType}>
            <SquarePen className="size-4" />
          </IconButton>
        )}
        {showRetry && (
          <IconButton title="Read this document again" onClick={onReprocess}>
            <RefreshCw className="size-4" />
          </IconButton>
        )}
      </div>
    </>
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

type CardProps = {
  d: DocT;
  i: number;
  href: string;
  parent?: DocT;
  actions: ReactNode;
  photos?: Photos;
  reading?: Reading;
  canType: boolean;
  onType: () => void;
};

function DocCard({ d, i, href, parent, actions, photos, reading, canType, onType }: CardProps) {
  const progress = progressOf(d, reading, photos);
  return (
    <li
      // no overflow-hidden here: the phone menu opens below the card (the thumbnail rounds its own corners), and an
      // open menu lifts its card above the next row
      className="reveal group/doc flex flex-col rounded-xl bg-surface shadow-[var(--shadow-card)] transition-shadow duration-200 hover:shadow-[var(--shadow-raise)] has-[[aria-expanded=true]]:z-10"
      style={vars({ "--i": Math.min(i, 10) })}
    >
      <Link to={href} tabIndex={-1} aria-hidden className="relative block aspect-[4/3] overflow-hidden rounded-t-xl bg-surface-3">
        {d.thumb ? (
          <img
            src={d.thumb}
            alt=""
            loading="lazy"
            className={cx(
              "size-full object-cover object-top transition-[transform,opacity,filter] duration-500 group-hover/doc:scale-[1.02]",
              BUSY.has(d.status) && "opacity-55 saturate-50",
            )}
          />
        ) : (
          <div className="grid size-full place-items-center text-fg-3">
            <FileText className="size-9 opacity-60" />
          </div>
        )}
        {d.kind === "email" && (
          <span className="absolute top-2 left-2 inline-flex items-center gap-1 rounded-md bg-surface/95 px-1.5 py-0.5 text-[11px] font-medium text-fg-2 shadow-[var(--shadow-btn2)]">
            <Mail className="size-3" /> Email
          </span>
        )}
        {progress && <ReadBar value={progress.value} running={progress.running} className="absolute inset-x-0 bottom-0" />}
      </Link>
      <div className="flex flex-1 flex-col gap-1 px-3.5 pt-2.5 pb-3">
        <div className="flex min-h-7 items-center gap-1">
          <Link
            to={href}
            className="min-w-0 flex-1 truncate rounded text-[13.5px] font-medium text-fg hover:text-accent focus-visible:outline-2 focus-visible:outline-accent max-sm:line-clamp-2 max-sm:whitespace-normal max-sm:[overflow-wrap:anywhere]"
            title={d.filename}
          >
            {breakable(d.filename)}
          </Link>
          <span className="-mr-1.5 shrink-0 opacity-0 transition-opacity duration-150 group-focus-within/doc:opacity-100 group-hover/doc:opacity-100 pointer-coarse:opacity-100">
            {actions}
          </span>
        </div>
        {/* two columns on phones: the type and page count wrap rather than cut off */}
        <Meta d={d} parent={parent} photos={photos} className="max-sm:[&>span:first-child]:whitespace-normal" />
        <Note d={d} progress={progress} canType={canType} onType={onType} />
      </div>
    </li>
  );
}

/** Subject, sender and what intake did with the email's parts. */
function EmailHead({ email, href, files, hidden }: { email: DocT; href: string; files: number; hidden: number }) {
  const m = email.meta?.email;
  const notFiled = m?.not_filed ?? [];
  const inline = m?.inline_images_skipped ?? 0;
  const line = [m?.from, m?.date && dateTime(m.date), plural(files, "attached file")].filter(Boolean).join(" · ");
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-1 pb-3">
      <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-surface text-fg-2 shadow-[var(--shadow-btn2)]">
        <Mail className="size-4" aria-hidden />
      </span>
      <div className="min-w-0 flex-1 basis-72">
        <Link to={href} className="block truncate text-[13.5px] font-semibold text-fg hover:text-accent" title={m?.subject || email.filename}>
          {m?.subject || email.filename}
        </Link>
        <div className="truncate text-[12px] text-fg-3" title={inline ? `${plural(inline, "inline image")} in the message body skipped` : undefined}>
          {line}
        </div>
      </div>
      {notFiled.length > 0 && (
        <Verdict tone="warn" title={notFiled.map((x) => `${x.filename}: ${x.reason}`).join("\n")}>
          {notFiled.length} not filed
        </Verdict>
      )}
      {hidden > 0 && <span className="text-[12px] text-fg-3">{hidden} hidden by the filter</span>}
    </div>
  );
}

/** "Read", "Queued", "Couldn't read": a list row's status in words. */
function StatusCell({ d, progress }: { d: DocT; progress: ReturnType<typeof progressOf> }) {
  if (progress)
    return (
      <div className="w-36">
        <div className="truncate text-[12.5px] font-medium text-accent">{progress.text}</div>
        <ReadBar value={progress.value} running={progress.running} className="mt-1.5 rounded-full" />
      </div>
    );
  if (d.status === "failed") return <span className="text-[12.5px] font-medium text-danger">Couldn't read</span>;
  if (d.status === "duplicate") return <span className="text-[12.5px] text-fg-3">Duplicate</span>;
  return <span className="text-[12.5px] text-fg-3">Read</span>;
}

const N = ({ n }: { n: number }) => <span className="num font-semibold text-fg">{n}</span>;

export default function Documents() {
  const c = useClaim();
  const docs = useDocs(c.id);
  const { can } = useAuth();
  const up = useUpload(c.id);
  const refresh = useRefreshClaim(c.id);
  const reading = useReading(c.id);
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
  // photos printed in a file are counted on that file's line ("10 photos"), not listed as cards
  const { all, photosIn } = useMemo(() => {
    const n = new Map<string, { n: number; busy: number }>();
    const rest = active.filter((d) => {
      if (!isFigure(d) || !d.parent_id || !byId.has(d.parent_id)) return true;
      const x = n.get(d.parent_id) ?? { n: 0, busy: 0 };
      x.n += 1;
      if (BUSY.has(d.status)) x.busy += 1;
      n.set(d.parent_id, x);
      return false;
    });
    return { all: rest, photosIn: n };
  }, [active, byId]);
  const photosOf = (d: DocT): Photos | undefined => {
    const x = photosIn.get(d.id);
    return x ? { ...x, href: `/claims/${c.id}/photos?from=${d.id}` } : undefined;
  };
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
  const actionsFor = (d: DocT, compact = false) => (
    <DocActions d={d} compact={compact} canType={canType} canRetry={canRetry} onType={() => setFix(d)} onReprocess={() => reprocess.mutate(d)} />
  );
  const cardFor = (d: DocT, i: number) => (
    <DocCard
      key={d.id}
      d={d}
      i={i}
      href={href(d)}
      parent={parentOf(d)}
      actions={actionsFor(d, true)}
      photos={photosOf(d)}
      reading={reading.get(d.id)}
      canType={canType}
      onType={() => setFix(d)}
    />
  );
  const pages = all.reduce((n, d) => n + (d.is_segment ? 0 : d.pages), 0); // a part's pages are its file's pages
  const nDocs = all.filter((d) => d.doc_type !== PACKET).length;
  const busyFiles = all.filter((d) => BUSY.has(d.status)).length;
  const busyPhotos = [...photosIn.values()].reduce((n, x) => n + x.busy, 0);
  const toCheck = all.filter((d) => d.classification_needs_review && !BUSY.has(d.status)).length;
  const failed = all.filter((d) => d.status === "failed").length;
  const href = (d: DocT) => `/claims/${c.id}/documents/${d.id}`;

  if (docs.isPending)
    return (
      <div className="space-y-4" aria-busy="true">
        <Skeleton className="h-6 w-80 max-w-full" />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} className="h-60 rounded-xl" />
          ))}
        </div>
      </div>
    );
  if (docs.error) return <ErrorBox error={docs.error} />;

  if (!all.length)
    return (
      <div className="card p-5 sm:p-6">
        {canUpload ? (
          <>
            <Dropzone onFiles={(f) => up.mutate(f)} disabled={up.isPending} />
            <p className="mx-auto mt-3 max-w-xl text-center text-[12.5px] text-pretty text-fg-3">
              Add the FNOL, policy, adjuster report, estimates, invoices, emails, spreadsheets and photos. Each file is read on this machine, and you
              can drop files anywhere on the claim.
            </p>
          </>
        ) : (
          <Empty icon={<FileText className="size-6" />} title="No documents yet">
            Files added to this claim show here once they are uploaded.
          </Empty>
        )}
      </div>
    );

  const extra = [
    busyFiles > 0 && (
      <span key="busy" className="text-accent">
        <N n={busyFiles} /> being read
      </span>
    ),
    busyPhotos > 0 && (
      <span key="photos" className="text-accent">
        <N n={busyPhotos} /> {busyPhotos === 1 ? "photo" : "photos"} being read
      </span>
    ),
    toCheck > 0 && (
      <span key="check" className="text-warn">
        <N n={toCheck} /> {toCheck === 1 ? "type" : "types"} to check
      </span>
    ),
    failed > 0 && (
      <span key="failed" className="text-danger">
        <N n={failed} /> couldn't be read
      </span>
    ),
  ].filter(Boolean);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <p className="text-[15px] leading-snug text-fg-2">
          <N n={nDocs} /> {nDocs === 1 ? "document" : "documents"}, <N n={pages} /> {pages === 1 ? "page" : "pages"}
          {extra.map((x, i) => (
            <span key={i}>
              <span aria-hidden className="text-fg-3">
                {" · "}
              </span>
              {x}
            </span>
          ))}
        </p>
        <div className="ml-auto flex items-center gap-2 max-sm:w-full">
          <div className="relative max-sm:flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-fg-3" aria-hidden />
            <input
              className="input !w-52 !py-1.5 pr-7 pl-8 max-sm:!w-full"
              placeholder="Find a file"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              aria-label="Find a file"
            />
            {q && (
              <button type="button" aria-label="Clear" onClick={() => setQ("")} className="absolute top-1/2 right-2 -translate-y-1/2 rounded text-fg-3 hover:text-fg">
                <X className="size-3.5" />
              </button>
            )}
          </div>
          <div className="flex rounded-lg bg-surface-3 p-[3px] ring-1 ring-line ring-inset" role="group" aria-label="Layout">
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
                aria-label={label}
                onClick={() => setView(k)}
                className={cx(
                  "press grid size-7 place-items-center rounded-md transition-colors focus-visible:outline-2 focus-visible:outline-accent",
                  view === k ? "bg-surface text-fg shadow-[0_0_0_1px_var(--bd),0_1px_2px_rgb(14_20_32/0.08)]" : "text-fg-3 hover:text-fg",
                )}
              >
                <Icon className="size-4" />
              </button>
            ))}
          </div>
          {canUpload && (
            <AddFiles onFiles={(f) => up.mutate(f)} loading={up.isPending} title="Choose files, or drop them anywhere on the claim">
              <span className="max-sm:sr-only">Add files</span>
            </AddFiles>
          )}
        </div>
      </div>

      <div className="card overflow-hidden">
        {types.length > 1 && (
          <div className="flex gap-1.5 overflow-x-auto border-b border-line px-4 py-2.5 scroll-thin sm:px-5" role="group" aria-label="Filter by type">
            {[["", all.length] as [string, number], ...types].map(([t, n]) => {
              const on = type === t;
              return (
                <button
                  key={t || "all"}
                  type="button"
                  aria-pressed={on}
                  onClick={() => setType(t)}
                  className={cx(
                    "press inline-flex h-7 shrink-0 items-center gap-1.5 rounded-lg px-2.5 text-[12.5px] font-medium ring-1 ring-inset transition-colors focus-visible:outline-2 focus-visible:outline-accent",
                    on ? "bg-fg text-canvas ring-fg" : "bg-surface text-fg-2 ring-line hover:bg-surface-3 hover:text-fg",
                  )}
                >
                  {t || "All"} <span className={cx("tabular", on ? "opacity-70" : "text-fg-3")}>{n}</span>
                </button>
              );
            })}
          </div>
        )}

        {!entries.length ? (
          <Empty icon={<FileText className="size-6" />} title="No files match">
            Try another name or type.
          </Empty>
        ) : view === "grid" ? (
          <ul className="grid grid-cols-2 gap-3 p-3 sm:gap-4 sm:p-5 lg:grid-cols-3 xl:grid-cols-4">
            {entries.map((e, i) =>
              "doc" in e ? (
                cardFor(e.doc, i)
              ) : (
                <li key={e.email.id} className="reveal col-span-full rounded-xl bg-surface-2 p-3 ring-1 ring-line ring-inset sm:p-4 has-[[aria-expanded=true]]:z-10" style={vars({ "--i": Math.min(i, 10) })}>
                  <EmailHead email={e.email} href={href(e.email)} files={e.total - 1} hidden={e.total - e.items.length} />
                  <ul className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-3 xl:grid-cols-4" aria-label={`Files from the email ${e.email.meta?.email?.subject || e.email.filename}`}>
                    {e.items.map((d, j) => cardFor(d, i + j + 1))}
                  </ul>
                </li>
              ),
            )}
          </ul>
        ) : (
          <div className="overflow-x-auto">
            <table className="tbl tbl-hover [&_td]:align-middle">
              <thead>
                <tr>
                  <th>File</th>
                  <th className="max-sm:hidden">Type</th>
                  <th className="text-right max-sm:hidden">Pages</th>
                  <th className="max-sm:hidden">Status</th>
                  <th className="max-sm:hidden">Uploaded</th>
                  <th>
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {listRows.map(({ d, nested, grouped }) => {
                  const photos = photosOf(d);
                  const progress = progressOf(d, reading.get(d.id), photos);
                  return (
                    <tr key={d.id} className={cx(grouped && "bg-surface-2/70")}>
                      <td className={cx("max-w-[340px]", grouped && "shadow-[inset_2px_0_0_var(--bd2)]")}>
                        <Link to={href(d)} className={cx("flex items-center gap-3", nested && "pl-4")}>
                          {nested && <CornerDownRight className="-mr-1 size-3.5 shrink-0 text-fg-3" aria-label="Attached to the email above" />}
                          <span className="size-10 shrink-0 overflow-hidden rounded-md bg-surface-3 ring-1 ring-line ring-inset">
                            {d.thumb && <img src={d.thumb} alt="" loading="lazy" className="size-full object-cover object-top" />}
                          </span>
                          <span className="min-w-0">
                            <span
                              className="block truncate font-medium text-fg hover:text-accent max-sm:line-clamp-2 max-sm:whitespace-normal max-sm:[overflow-wrap:anywhere]"
                              title={d.filename}
                            >
                              {breakable(d.filename)}
                            </span>
                            <span className="block text-xs text-fg-3 max-sm:hidden">{fileSize(d.size)}</span>
                            {/* phones fold the Type and Pages columns into a line under the name */}
                            <span className="block truncate text-xs text-fg-3 sm:hidden">{metaText(d, parentOf(d))}</span>
                          </span>
                        </Link>
                        {/* and the Status column into its one note (reading, couldn't read, a copy, a type to check), under the name */}
                        <div className={cx("mt-1.5 empty:hidden sm:hidden", nested ? "pl-[90px]" : "pl-[52px]")}>
                          <Note d={d} progress={progress} canType={canType} onType={() => setFix(d)} />
                        </div>
                      </td>
                      <td className="min-w-[180px] max-sm:hidden">
                        <Meta d={d} pages={false} parent={parentOf(d)} photos={photos} className="!text-[13px] !text-fg-2" />
                        {!progress && d.classification_needs_review && <Note d={d} progress={null} canType={canType} onType={() => setFix(d)} />}
                      </td>
                      <td className="text-right tabular max-sm:hidden">{d.pages}</td>
                      <td className="max-sm:hidden">
                        <StatusCell d={d} progress={progress} />
                      </td>
                      <td className="text-xs whitespace-nowrap text-fg-3 max-sm:hidden" title={dateTime(d.uploaded_at)}>
                        {ago(d.uploaded_at)}
                      </td>
                      <td className="text-right">{actionsFor(d, true)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
      <TypeModal doc={fix} claimId={c.id} onClose={() => setFix(null)} />
    </div>
  );
}
