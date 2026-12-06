import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, ChevronLeft, ChevronRight, Download, Images, Rows3, Search, SquarePen, X, ZoomIn, ZoomOut } from "lucide-react";
import { api } from "../../api";
import { useAuth } from "../../auth";
import type { DocDetail, DocT, FieldT, LineT, StageViewT } from "../../types";
import { dateTime, fileSize, fmtValue, titleCase } from "../../format";
import { stageLabel, stageRoute } from "../../stages";
import { DOC_STAGE, DOC_TYPES, PACKET } from "../../docTypes";
import { boxStyle, cellLabel } from "../../components/Evidence";
import { isTyping, useHotkey, vars } from "../../components/motion";
import { ReviewActions } from "../../components/review";
import { copyText, EmailCard, SovCard } from "../../components/intake";
import { useCanStage } from "../../components/StageControls";
import { btnClass, Button, Card, Confidence, cx, Disclosure, Empty, ErrorBox, errText, IconButton, KV, Pill, Skeleton, toast } from "../../components/ui";
import { useRefreshClaim } from "../../hooks";
import { useClaim } from "./ClaimLayout";
import { partPages, TypeModal } from "./Documents";

const clamp = (n: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, n));

/** A file's reading state in words, when it is not simply "read". */
const READ_STATUS: Record<string, string> = {
  uploaded: "Queued to be read",
  processing: "Being read",
  failed: "Couldn't be read",
  duplicate: "Duplicate",
  retired: "Replaced",
};

/** A picture of a page of another file of the claim (pagecopy-v1, the user's choice 6 Dec: "treat as a copy of that
 * page"). It links to that page; a reviewer can say it is not a copy, with a reason (kept in the audit trail). */
function PageCopyNote({ d, claimId, canReview }: { d: DocT; claimId: string; canReview: boolean }) {
  const pc = d.meta?.page_copy;
  const refresh = useRefreshClaim(claimId);
  const qc = useQueryClient();
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState("");
  const dismiss = useMutation({
    mutationFn: () => api.post<DocT>(`/api/documents/${d.id}/page-copy/dismiss`, { reason: reason.trim() }),
    onSuccess: () => {
      refresh();
      void qc.invalidateQueries({ queryKey: ["doc", d.id] });
      toast("Kept as a document of its own. The checks run again.");
      setAsking(false);
    },
  });
  if (!pc?.of || !pc.page) return null;
  const twins = pc.same_as?.length ? ` (p. ${pc.same_as.join(", ")} look the same)` : "";
  if (pc.dismissed)
    return (
      <p className="mt-2 text-xs text-fg-3">
        Looked like page {pc.page} of {pc.file}; {pc.dismissed.by} said it is not a copy: {pc.dismissed.reason}
      </p>
    );
  return (
    <div className="mt-3 rounded-lg bg-accent-soft px-3 py-2 ring-1 ring-accent/20 ring-inset">
      <div className="text-xs text-fg-2">
        A picture of{" "}
        <Link to={`/claims/${claimId}/documents/${pc.of}?page=${pc.page}`} className="link font-medium">
          page {pc.page} of {pc.file}
        </Link>
        {twins}
      </div>
      <div className="mt-0.5 text-[11.5px] text-fg-3">
        {d.active === false ? "Counted once: the checks read that page, not this picture." : "The checks still read it on its own (page-copy switch off)."}
      </div>
      {canReview &&
        (asking ? (
          <div className="mt-2 space-y-1.5">
            <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why is it not a copy?" autoFocus />
            {dismiss.error && <p className="text-xs text-danger">{errText(dismiss.error)}</p>}
            <div className="flex justify-end gap-1.5">
              <Button variant="ghost" size="sm" onClick={() => setAsking(false)}>
                Cancel
              </Button>
              <Button variant="secondary" size="sm" loading={dismiss.isPending} disabled={reason.trim().length < 3} onClick={() => dismiss.mutate()}>
                Not a copy
              </Button>
            </div>
          </div>
        ) : (
          <button type="button" className="mt-1 text-[11.5px] font-medium text-accent hover:underline" onClick={() => setAsking(true)}>
            Not a copy?
          </button>
        ))}
    </div>
  );
}

export default function DocumentView() {
  const c = useClaim();
  const { docId = "" } = useParams();
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const doc = useQuery({ queryKey: ["doc", docId], queryFn: () => api.get<DocDetail>(`/api/documents/${docId}`) });
  const d = doc.data;
  const total = d?.page_list.length ?? 0;
  // a part of a split file shows the file's real page numbers (p. 57-80), so citations open the right page
  const lo = d?.page_list[0]?.number ?? 1;
  const hi = d?.page_list[total - 1]?.number ?? 1;
  const page = clamp(Number(params.get("page")) || lo, lo, Math.max(lo, hi));
  const setPage = (n: number) =>
    setParams(
      (p) => {
        const x = new URLSearchParams(p);
        x.set("page", String(clamp(n, lo, Math.max(lo, hi))));
        return x;
      },
      { replace: true },
    );

  const stageKey = d?.doc_type ? DOC_STAGE[d.doc_type] : undefined;
  const view = useQuery({
    queryKey: ["claim", c.id, "stage", stageKey],
    queryFn: () => api.get<StageViewT>(`/api/claims/${c.id}/stage/${stageKey}`),
    enabled: !!stageKey,
  });
  const group = view.data?.groups.find((g) => g.document.id === docId);
  const fields = group?.fields ?? [];
  const canReviewRows = useCanStage(stageKey ?? "") && !c.locked;

  const [zoom, setZoom] = useState(1);
  const [showLines, setShowLines] = useState(false);
  const [term, setTerm] = useState("");
  const [hit, setHit] = useState(0);
  const [active, setActive] = useState<string | null>(null);
  const [fix, setFix] = useState<DocT | null>(null);
  const [loaded, setLoaded] = useState("");
  const focusEl = useRef<HTMLDivElement>(null);
  const pg = d?.page_list.find((p) => p.number === page);

  const matches = useMemo(() => {
    const t = term.trim().toLowerCase();
    if (!d || t.length < 2) return [];
    return d.page_list.flatMap((p) => p.lines.filter((l) => l.text.toLowerCase().includes(t)).map((l) => ({ page: p.number, line: l })));
  }, [d, term]);
  useEffect(() => setHit(0), [term]);
  const goHit = (i: number) => {
    if (!matches.length) return;
    const k = (i + matches.length) % matches.length;
    setHit(k);
    if (matches[k].page !== page) setPage(matches[k].page);
  };

  const activeField = fields.find((f) => f.output_id === active) ?? null;
  const ownRefs = (f: FieldT) => f.refs.filter((r) => !r.document_id || r.document_id === docId);
  const activeBoxes = useMemo(() => {
    if (!activeField || !pg) return [] as number[][];
    const byId = new Map(pg.lines.map((l) => [l.id, l]));
    return ownRefs(activeField)
      .filter((r) => r.page === page)
      .flatMap((r) => {
        const ls = (r.lines ?? []).map((id) => byId.get(id)).filter((l): l is LineT => !!l);
        return ls.length ? ls.map((l) => l.bbox) : r.bbox ? [r.bbox] : [];
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeField, pg, page]);
  const pageMatches = matches.map((m, i) => ({ ...m, i })).filter((m) => m.page === page);
  const activePages = new Set(activeField ? ownRefs(activeField).map((r) => r.page) : []);
  const matchPages = new Set(matches.map((m) => m.page));

  useEffect(() => {
    if (loaded && loaded === pg?.image) focusEl.current?.scrollIntoView({ block: "center", inline: "nearest", behavior: "smooth" });
  }, [loaded, pg?.image, active, hit]);

  useHotkey(
    (e) => (e.key === "ArrowRight" || e.key === "ArrowLeft") && !e.defaultPrevented && !isTyping(e) && !e.ctrlKey && !e.metaKey && !e.altKey,
    (e) => {
      e.preventDefault();
      setPage(page + (e.key === "ArrowRight" ? 1 : -1));
    },
    total > 1,
  );

  const pick = (f: FieldT) => {
    if (active === f.output_id) return setActive(null);
    setActive(f.output_id);
    const p = ownRefs(f)[0]?.page;
    if (p && p !== page) setPage(p);
  };

  if (doc.isPending)
    return (
      <div className="grid gap-4 *:min-w-0 lg:grid-cols-[minmax(0,1fr)_340px] xl:grid-cols-[88px_minmax(0,1fr)_340px]">
        <Skeleton className="hidden h-96 xl:block" />
        <Skeleton className="h-[70vh]" />
        <Skeleton className="h-96" />
      </div>
    );
  if (doc.error || !d) return <ErrorBox error={doc.error} />;
  if (d.claim_id !== c.id) return <Empty title="This document belongs to another claim" />;

  const canType = can("intake.review") && !c.locked;
  const firstActive = activeBoxes.length ? 0 : -1;

  return (
    // the page thumbnails need 1280 px: at 1024 they left the page itself 260 px and pushed the zoom buttons under the
    // side panel (27 Nov); the arrows and "Page 1 / 4" still move between pages there
    <div className="grid gap-4 *:min-w-0 lg:grid-cols-[minmax(0,1fr)_340px] xl:grid-cols-[88px_minmax(0,1fr)_340px]">
      <nav aria-label="Pages" className="hidden xl:block">
        <div className="sticky top-4 max-h-[calc(100vh-6rem)] space-y-2 overflow-y-auto p-0.5 scroll-thin">
          {d.page_list.map((p) => (
            <button
              key={p.number}
              type="button"
              onClick={() => setPage(p.number)}
              aria-current={p.number === page ? "page" : undefined}
              className={cx(
                "press relative block w-full overflow-hidden rounded-lg bg-[#fff] ring-2 transition-shadow",
                p.number === page ? "ring-accent" : "ring-line hover:ring-line-2",
              )}
            >
              <img src={`/files/documents/${d.id}/thumb/${p.number}`} alt="" loading="lazy" className="block w-full" />
              <span className="block border-t border-line bg-surface py-0.5 text-center text-[11px] text-fg-3 tabular">{p.number}</span>
              {(activePages.has(p.number) || matchPages.has(p.number)) && (
                <span className="absolute top-1 right-1 flex gap-0.5">
                  {activePages.has(p.number) && <span className="size-2 rounded-full bg-warn ring-2 ring-surface" title="Cited by the selected field" />}
                  {matchPages.has(p.number) && <span className="size-2 rounded-full bg-accent ring-2 ring-surface" title="Search matches" />}
                </span>
              )}
            </button>
          ))}
        </div>
      </nav>

      <section className="min-w-0 space-y-3">
        <div className="flex flex-wrap items-center gap-2 rounded-xl bg-surface px-3 py-2 shadow-[var(--shadow-card)]">
          <Link to={`/claims/${c.id}/documents`} className="inline-flex items-center gap-1 rounded text-sm text-fg-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent">
            <ArrowLeft className="size-4" /> <span className="max-sm:sr-only">Documents</span>
          </Link>
          <span className="h-5 w-px bg-line" aria-hidden />
          <span className="min-w-0 flex-1 truncate text-sm font-medium text-fg" title={d.filename}>
            {d.filename}
          </span>
          <div className="flex items-center gap-0.5">
            <IconButton title="Previous page" disabled={page <= lo} onClick={() => setPage(page - 1)}>
              <ChevronLeft className="size-4" />
            </IconButton>
            <span className="min-w-16 text-center text-xs text-fg-2 tabular">
              {d.is_segment ? `p. ${page} · ${page - lo + 1} of ${total}` : `Page ${page} / ${total || 1}`}
            </span>
            <IconButton title="Next page" disabled={page >= hi} onClick={() => setPage(page + 1)}>
              <ChevronRight className="size-4" />
            </IconButton>
          </div>
          {/* find and zoom stay together; on phones they take their own row, and in a narrow column the zoom buttons
              wrap under the search box rather than run out of the bar */}
          <div className="flex min-w-0 flex-wrap items-center gap-1 max-sm:basis-full">
            <div className="relative max-sm:flex-1">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-fg-3" />
              <input
                className="input !w-48 !py-1 pr-14 pl-8 text-xs max-sm:!w-full"
                placeholder="Find in document"
                value={term}
                onChange={(e) => setTerm(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    goHit(hit + (e.shiftKey ? -1 : 1));
                  } else if (e.key === "Escape") setTerm("");
                }}
                aria-label="Find in document"
              />
              {term && (
                <span className="absolute top-1/2 right-2 flex -translate-y-1/2 items-center gap-1 text-[11px] text-fg-3 tabular">
                  {matches.length ? `${hit + 1}/${matches.length}` : term.trim().length < 2 ? "" : "0"}
                  <button type="button" aria-label="Clear search" onClick={() => setTerm("")} className="hover:text-fg">
                    <X className="size-3.5" />
                  </button>
                </span>
              )}
            </div>
            <IconButton title={showLines ? "Hide text lines" : "Show text lines"} aria-pressed={showLines} onClick={() => setShowLines((v) => !v)} className={showLines ? "bg-accent-soft text-accent" : ""}>
              <Rows3 className="size-4" />
            </IconButton>
            <IconButton title="Zoom out" disabled={zoom <= 0.5} onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))}>
              <ZoomOut className="size-4" />
            </IconButton>
            <button type="button" onClick={() => setZoom(1)} className="w-11 rounded text-center text-xs text-fg-3 tabular hover:text-fg" title="Fit width">
              {Math.round(zoom * 100)}%
            </button>
            <IconButton title="Zoom in" disabled={zoom >= 3} onClick={() => setZoom((z) => Math.min(3, z + 0.25))}>
              <ZoomIn className="size-4" />
            </IconButton>
          </div>
        </div>

        <div className="relative max-h-[calc(100vh-13rem)] min-h-[420px] overflow-auto rounded-xl bg-surface-3 p-4 ring-1 ring-line ring-inset scroll-thin">
          {!pg ? (
            <Empty title={d.status === "failed" ? "This document could not be read" : "Pages are still being rendered"}>{d.status_detail}</Empty>
          ) : (
            <div
              className="relative mx-auto bg-[#fff] shadow-[var(--shadow-raise)]"
              style={{ width: `${zoom * 100}%`, maxWidth: zoom === 1 ? 980 : undefined, aspectRatio: `${pg.width} / ${pg.height}` }}
            >
              <img src={pg.image} alt={`Page ${page} of ${d.filename}`} className="absolute inset-0 block size-full" onLoad={() => setLoaded(pg.image)} />
              {loaded !== pg.image && <div className="skeleton absolute inset-0" />}
              {loaded === pg.image && (
                <>
                  {showLines &&
                    pg.lines.map((l) => (
                      <div
                        key={l.id}
                        title={`${l.id}: ${l.text}`}
                        className="absolute rounded-sm border border-[rgb(56_189_248/0.6)] bg-[rgb(125_211_252/0.1)] hover:bg-[rgb(125_211_252/0.35)]"
                        style={boxStyle(l.bbox)}
                      />
                    ))}
                  {pageMatches.map((m, j) => (
                    <div
                      key={`m-${page}-${m.line.id}-${term}`}
                      ref={m.i === hit && firstActive < 0 ? focusEl : undefined}
                      title={m.line.text}
                      className={cx("hl-box find", m.i === hit && "ring-2 ring-[#0ea5e9]")}
                      style={{ ...boxStyle(m.line.bbox, 0.003), ...vars({ "--i": Math.min(j, 6) }) }}
                    />
                  ))}
                  {activeBoxes.map((b, i) => (
                    <div
                      key={`a-${active}-${page}-${i}`}
                      ref={i === firstActive ? focusEl : undefined}
                      className="hl-box"
                      style={{ ...boxStyle(b, 0.004), ...vars({ "--i": i }) }}
                    />
                  ))}
                </>
              )}
            </div>
          )}
        </div>
        <p className="text-xs text-fg-3">
          ← → turn pages · Enter in the search box jumps to the next match ·{" "}
          {pg?.source === "ocr" ? "text from OCR" : d.has_copy ? "text from the reading copy" : "text from the PDF text layer"}
        </p>
      </section>

      <aside className="space-y-4">
        <Card
          title="Document"
          actions={
            canType &&
            d.status !== "retired" &&
            d.status !== "duplicate" && (
              <Button size="sm" variant="secondary" onClick={() => setFix(d)}>
                <SquarePen className="size-3.5" /> {d.doc_type === PACKET ? "Treat as one document" : "Change type"}
              </Button>
            )
          }
        >
          <div className="font-display text-lg leading-tight font-semibold text-fg">{d.doc_type_label}</div>
          <p className="mt-0.5 text-[12.5px] text-fg-3">
            {[
              d.is_segment ? `${partPages(d)} of the file` : `${d.pages} page${d.pages === 1 ? "" : "s"}`,
              d.status === "processed" ? null : (READ_STATUS[d.status] ?? titleCase(d.status)),
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          {d.doc_type_corrected && <p className="mt-1.5 text-xs text-accent">Type set by a reviewer. The AI's original reading is kept.</p>}
          {d.classification_output_id && d.classification_needs_review && (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-warn-soft px-3 py-2 ring-1 ring-warn/25 ring-inset">
              <span className="text-xs font-medium text-warn">The AI wasn't sure of the type</span>
              <ReviewActions outputId={d.classification_output_id} claimId={c.id} status="unreviewed" label="Document type" value={d.doc_type_label} allowCorrect={false} />
            </div>
          )}
          {d.meta?.page_copy?.of && <PageCopyNote d={d} claimId={c.id} canReview={canType} />}
          {d.photo_log && (
            // context-v1: the AI suggests which photo-log entry this photo is; it links texts only once accepted
            <div className="mt-3 rounded-lg bg-surface-2 px-3 py-2 ring-1 ring-line ring-inset">
              <div className="text-xs text-fg-3">
                {d.photo_log.review_status === "accepted" ? "Photo log entry (accepted)" : "The AI suggests this is photo-log entry"}{" "}
                <b className="mono-id text-fg">{d.photo_log.key.replace(/^P(\d+)$/, "P-$1")}</b>
              </div>
              {d.photo_log.entry && <p className="mt-0.5 text-[13px] text-fg">{d.photo_log.entry}</p>}
              <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2">
                {d.photo_log.refs[0]?.document_id && d.photo_log.refs[0].document_id !== d.id ? (
                  <Link to={`/claims/${c.id}/documents/${d.photo_log.refs[0].document_id}?page=${d.photo_log.refs[0].page ?? 1}`} className="link text-xs">
                    Where the log prints it
                  </Link>
                ) : (
                  <span />
                )}
                <ReviewActions outputId={d.photo_log.output_id} claimId={c.id} status={d.photo_log.review_status} label="Photo-log entry" value={d.photo_log.key} allowCorrect={false} onDone={() => void doc.refetch()} />
              </div>
            </div>
          )}
          {(d.parent || d.duplicate_of) && (
            <dl className="mt-2 divide-y divide-line">
              {d.is_segment && d.parent && (
                <KV label="Part of">
                  <Link to={`/claims/${c.id}/documents/${d.parent.id}`} className="link break-all">
                    {d.parent.filename}
                  </Link>
                </KV>
              )}
              {d.parent && !d.is_segment && d.source?.channel === "figure" && (
                // a photo cut from a page of another file (fig-v1): it points back to that page, not to an email
                <KV label={`From PDF p. ${Number(d.source.page) || 1}`}>
                  <Link to={`/claims/${c.id}/documents/${d.parent.id}?page=${Number(d.source.page) || 1}`} className="link break-all">
                    {d.parent.filename}
                  </Link>
                </KV>
              )}
              {d.parent && !d.is_segment && d.source?.channel !== "figure" && (
                <KV label="From email">
                  <Link to={`/claims/${c.id}/documents/${d.parent.id}`} className="link break-all">
                    {d.parent.filename}
                  </Link>
                </KV>
              )}
              {d.duplicate_of && <KV label="Duplicate of">{d.status_detail ?? d.duplicate_of}</KV>}
            </dl>
          )}
          {d.doc_type === PACKET && d.children && (
            <div className="mt-3">
              <div className="text-xs font-medium text-fg-3">Documents found in this file</div>
              <ul className="mt-1.5 divide-y divide-line rounded-lg ring-1 ring-line ring-inset">
                {d.children
                  .filter((k) => k.status !== "retired")
                  .map((k) => (
                    <li key={k.id}>
                      <Link
                        to={`/claims/${c.id}/documents/${k.id}`}
                        className="flex items-center gap-2 px-3 py-2 text-sm first:rounded-t-lg last:rounded-b-lg hover:bg-surface-2"
                      >
                        <span className="min-w-0 flex-1 truncate text-fg">{DOC_TYPES.find(([t]) => t === k.doc_type)?.[1] ?? "Unclassified"}</span>
                        <span className="chip shrink-0 tabular">{partPages(k)}</span>
                        {k.status === "duplicate" && <Pill tone="amber">Repeat</Pill>}
                      </Link>
                    </li>
                  ))}
              </ul>
            </div>
          )}
          {d.has_copy ? (
            <div className="mt-3 grid grid-cols-2 gap-2">
              <a
                href={`/files/documents/${d.id}/copy`}
                download={`${d.filename.replace(/\.[^.]+$/, "")} (reading copy).pdf`}
                title="The PDF this page shows. Citations point at its lines."
                className={btnClass("secondary", "sm", "w-full")}
              >
                <Download className="size-3.5" /> Reading copy
              </a>
              <a href={`/files/documents/${d.id}/original`} download={d.filename} title={`The file as received: ${d.filename}`} className={btnClass("secondary", "sm", "w-full")}>
                <Download className="size-3.5" /> Original
              </a>
            </div>
          ) : (
            <a href={`/files/documents/${d.id}/original`} download={d.is_segment && d.parent ? d.parent.filename : d.filename} className={btnClass("secondary", "sm", "mt-3 w-full")}>
              <Download className="size-3.5" /> {d.is_segment ? "Download the whole file" : "Download original"}
            </a>
          )}
          <Disclosure plain title="How this was read" className="mt-3 border-t border-line pt-1" bodyClassName="pt-0 pb-1">
            <dl className="divide-y divide-line">
              {d.machine_doc_type && d.doc_type !== PACKET && (
                <KV label="AI's reading">
                  <span className="inline-flex flex-wrap items-center justify-end gap-1.5">
                    {DOC_TYPES.find(([t]) => t === d.machine_doc_type)?.[1] ?? "Unclassified"}
                    <Confidence value={d.doc_type_confidence} />
                  </span>
                </KV>
              )}
              {d.classification?.reason && <p className="py-2 text-xs leading-relaxed text-fg-3">{d.classification.reason}</p>}
              <KV label="Text">{d.has_copy ? copyText(d) : d.ocr_used ? "OCR (scanned)" : "PDF text layer"}</KV>
              <KV label="Status">
                <Pill status={d.status} />
              </KV>
              {!d.is_segment && <KV label="Size">{fileSize(d.size)}</KV>}
              <KV label="Uploaded">{dateTime(d.uploaded_at)}</KV>
            </dl>
          </Disclosure>
        </Card>

        {d.kind === "email" && <EmailCard d={d} claimId={c.id} />}

        {d.doc_type === "photo" && (
          <Link to={`/claims/${c.id}/photos?photo=${d.id}`} className={btnClass("subtle", "md", "w-full")}>
            <Images className="size-4" /> Open in photo analysis
          </Link>
        )}

        {stageKey && (
          <Card
            title="Read from this document"
            subtitle="Select a field to highlight its source lines"
            flush
            actions={
              <Link to={`/claims/${c.id}/${stageRoute(stageKey)}`} className="link inline-flex items-center gap-1 text-xs">
                Review in {stageLabel(stageKey)} <ArrowRight className="size-3" />
              </Link>
            }
          >
            {view.isPending ? (
              <div className="space-y-2 p-4">
                {Array.from({ length: 5 }, (_, i) => (
                  <Skeleton key={i} className="h-9" />
                ))}
              </div>
            ) : !fields.length ? (
              <p className="px-5 py-4 text-sm text-fg-3">No fields extracted from this document yet.</p>
            ) : (
              <ul className="max-h-[52vh] divide-y divide-line overflow-y-auto scroll-thin">
                {fields.map((f) => {
                  const v = fmtValue(f.value, f.kind, f.name);
                  const on = active === f.output_id;
                  return (
                    <li key={f.output_id}>
                      <button
                        type="button"
                        onClick={() => pick(f)}
                        aria-pressed={on}
                        className={cx(
                          "flex w-full items-start gap-3 px-5 py-2.5 text-left text-sm transition-colors hover:bg-surface-2 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent",
                          on && "bg-warn-soft shadow-[inset_3px_0_0_var(--am)] hover:bg-warn-soft",
                        )}
                      >
                        <span className="min-w-0 flex-1">
                          <span className="block text-xs text-fg-3">{f.label || titleCase(f.name)}</span>
                          <span className={cx("block truncate font-medium", v ? "text-fg" : "text-fg-3")}>{v || "Not found"}</span>
                          {f.corrected_value !== null && <span className="block text-[11px] text-accent">Corrected by a reviewer</span>}
                        </span>
                        {f.needs_review && f.review_status === "unreviewed" && <span className="mt-1.5 size-2 shrink-0 rounded-full bg-warn" title="Needs review" />}
                        {f.page && <span className="chip shrink-0">{cellLabel(f.refs) ?? `p.${f.page}`}</span>}
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>
        )}
      </aside>
      {d.doc_type === "sov" && d.meta?.sheet?.sov && (
        <div className="lg:col-span-3">
          <SovCard sov={d.meta.sheet.sov} fields={fields} rows={group?.rows ?? []} total={group?.rows_total} claimId={c.id} canReview={canReviewRows} />
        </div>
      )}
      <TypeModal doc={fix} claimId={c.id} onClose={() => setFix(null)} />
    </div>
  );
}
