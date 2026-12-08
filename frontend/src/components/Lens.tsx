import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent as RPointerEvent } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Eye, EyeOff, ExternalLink, FileSearch, Focus, Maximize2, RotateCcw, Ruler, ScanSearch, X, ZoomIn, ZoomOut } from "lucide-react";
import { api } from "../api";
import { useDismissBox, useDocs, usePhotos } from "../hooks";
import type { DocDetail, LineT, PhotoT, Ref } from "../types";
import type { EvidenceReq } from "./Evidence";
import { btnClass, cx, Disclosure, ErrorBox, IconButton, Loading, Pill, errText, toast } from "./ui";
import { usePresence, vars } from "./motion";

/* Lens (PRD v2.1 §10.4): the large slide-over every eye / proof button opens. It shows the cited document page or a photo
 * with zoom, pan, fit and reset, a thumbnail strip, the original file, the caption, the AI observation with its limitation,
 * and bounding boxes that are only pointers: a reviewer can hide any of them (view only), or set one aside with a reason,
 * which is stored as an audited correction. The image itself and the AI reading are never changed. */

const uniq = <T,>(xs: T[]) => Array.from(new Set(xs));
const docOf = (r: Ref, fallback?: string | null) => r.document_id || fallback || "";
const SEV: Record<string, string> = { minor: "#d4a017", moderate: "#e8862a", severe: "#d64533" };
const MIN_S = 0.05;
const MAX_S = 14;

interface Marker {
  id: string;
  box: number[];
  label: string;
  color: string;
  /** a cited source (the thing the finding is about) rather than other findings on the image */
  focus?: boolean;
  /** photo box index, when the box can be set aside */
  index?: number;
}

interface View {
  s: number;
  x: number;
  y: number;
}

/** GET /api/documents/{id}/cite (cite-v1): one page read again from the PDF's text layer by rules. Boxes are in the frame
 * the page image is shown in; `lines` carry the cited lines' text without reprinted words; on a drawing, `match` is the
 * label that prints the value, `near` the labels around it and `describe` one line for a person. On a ruled form
 * (form-v1, FORM_CHECK on), a stored line that runs across several boxes carries `piece`: the part that holds the value
 * and that part's own box, so the highlight covers that box and not its neighbours; `text` is then "BOX LABEL: value". */
interface CiteT {
  version: string;
  page: number;
  rotation: number;
  reprints_dropped: number;
  lines: { id: string; box: number[] | null; text: string; piece?: { text: string; box: number[]; label: string | null; version: string } }[];
  boxes: number[][];
  drawing: { kind: string; label: string; title: string | null } | null;
  match: { text: string; label: string; how: string; box: number[] } | null;
  near: { text: string; box: number[] }[];
  describe: string | null;
}

const union = (bs: number[][]) => [Math.min(...bs.map((b) => b[0])), Math.min(...bs.map((b) => b[1])), Math.max(...bs.map((b) => b[2])), Math.max(...bs.map((b) => b[3]))];
const pos = (b: number[]): CSSProperties => ({ left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${(b[2] - b[0]) * 100}%`, height: `${(b[3] - b[1]) * 100}%` });

export function Lens({ req, claimId, onClose }: { req: EvidenceReq; claimId: string; onClose: () => void }) {
  const [open, setOpen] = useState(true);
  const p = usePresence(open, 240);
  const close = useCallback(() => setOpen(false), []);
  useEffect(() => {
    if (!open && !p.mounted) onClose();
  }, [open, p.mounted, onClose]);
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", k);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", k);
      document.body.style.overflow = prev;
    };
  }, [close]);
  if (!p.mounted) return null;
  return createPortal(
    <div className="fixed inset-0 z-[60]">
      <div data-state={p.state} className="ov-backdrop absolute inset-0" onClick={close} />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Source Documents"
        data-state={p.state}
        className="ov-drawer absolute inset-y-0 right-0 flex w-full max-w-none flex-col overflow-hidden bg-surface shadow-[var(--shadow-pop)] sm:w-[90vw]"
      >
        <LensBody req={req} claimId={claimId} onClose={close} />
      </aside>
    </div>,
    document.body,
  );
}

function LensBody({ req, claimId, onClose }: { req: EvidenceReq; claimId: string; onClose: () => void }) {
  const docs = useDocs(claimId);
  const photos = usePhotos(claimId);
  const docIds = useMemo(() => {
    const ids = uniq(req.refs.map((r) => docOf(r, req.documentId)).filter(Boolean));
    return ids.length ? ids : req.documentId ? [req.documentId] : [];
  }, [req]);
  const [docId, setDocId] = useState(docIds[0] ?? "");
  const refs = useMemo(() => req.refs.filter((r) => docOf(r, req.documentId) === docId), [req, docId]);
  const refPages = useMemo(() => uniq(refs.map((r) => r.page)).sort((a, b) => a - b), [refs]);
  const [page, setPage] = useState(refPages[0] ?? 1);
  useEffect(() => setPage(refPages[0] ?? 1), [refPages]);
  const doc = useQuery({ queryKey: ["doc", docId], queryFn: () => api.get<DocDetail>(`/api/documents/${docId}`), enabled: !!docId });
  const isImage = doc.data?.kind === "image";
  const photo: PhotoT | undefined = isImage ? photos.data?.find((x) => x.document_id === docId) : undefined;
  const pg = doc.data?.page_list.find((x) => x.number === (isImage ? 1 : page));
  const name = (id: string) => docs.data?.find((d) => d.id === id)?.filename ?? photos.data?.find((x) => x.document_id === id)?.filename ?? id;

  // ---- a document page read again from its text layer (cite-v1): is it a drawing, where is the value printed, and the
  // cited lines without reprinted words. Rules only, nothing stored changes; images skip it.
  const citeQs = useMemo(() => {
    const here = refs.filter((r) => r.page === page);
    const q = new URLSearchParams({ page: String(page) });
    if (req.value) q.set("value", req.value);
    const ids = uniq(here.flatMap((r) => r.lines ?? []));
    if (ids.length) q.set("lines", ids.join(","));
    const box = here.find((r) => r.bbox && !(r.lines ?? []).length)?.bbox;
    if (box) q.set("box", box.join(","));
    return q.toString();
  }, [refs, page, req.value]);
  const citeQ = useQuery({
    queryKey: ["cite", docId, citeQs],
    queryFn: () => api.get<CiteT>(`/api/documents/${docId}/cite?${citeQs}`),
    enabled: !!docId && !!pg && !isImage,
    staleTime: 5 * 60_000,
    retry: false,
  });
  const cite = !isImage && citeQ.data?.page === page ? citeQ.data : undefined;

  // ---- markers: cited lines (documents) and the photo's boxes (images)
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [allOff, setAllOff] = useState(false);
  const { markers, cited } = useMemo(() => {
    const markers: Marker[] = [];
    let cited: LineT[] = [];
    if (!pg) return { markers, cited };
    const byId = new Map(pg.lines.map((l) => [l.id, l]));
    // form-v1: a cited line that runs across ruled boxes is marked over the box that holds the value, not the whole line
    const pieces = new Map<string, number[]>();
    for (const l of cite?.lines ?? []) if (l.piece?.box?.length === 4) pieces.set(l.id, l.piece.box);
    const pageRefs = refs.filter((r) => r.page === (isImage ? 1 : page));
    pageRefs.forEach((r, ri) => {
      const ls = (r.lines ?? []).map((id) => byId.get(id)).filter((l): l is LineT => !!l);
      const own = ls.length
        ? ls.map((l) => ({ box: pieces.get(l.id) ?? l.bbox, piece: pieces.has(l.id) }))
        : r.bbox && !(isImage && r.observation !== undefined)
          ? [{ box: r.bbox, piece: false }]
          : [];
      // a narrowed box gets its own key, so the marker draws in again over the piece instead of jumping
      own.forEach((o, i) => markers.push({ id: `cite-${ri}-${i}${o.piece ? "-piece" : ""}`, box: o.box, label: "Cited source", color: "#eab308", focus: true }));
      cited.push(...ls);
    });
    if (cite?.drawing && cite.match) {
      // on a drawing the value is marked where its label is printed, not over the row the reader grouped it into
      markers.splice(0, markers.length, { id: "cite-label", box: cite.match.box, label: "Cited source", color: "#eab308", focus: true });
    }
    const clean = new Map((cite?.lines ?? []).map((l) => [l.id, l.text]));
    if (clean.size) cited = cited.map((l) => (clean.has(l.id) ? { ...l, text: clean.get(l.id) ?? l.text } : l));
    if (isImage && photo?.analysis) {
      const gone = new Set(photo.dismissed ?? []);
      const focusIdx = new Set(pageRefs.map((r) => r.observation).filter((n): n is number => typeof n === "number"));
      photo.analysis.observations.forEach((o, i) => {
        if (!o.bbox || gone.has(i)) return;
        markers.push({
          id: `obs-${i}`,
          box: o.bbox,
          index: i,
          label: [o.component, o.damage_type].filter(Boolean).join(" · ") || `Area ${i + 1}`,
          color: SEV[o.severity] ?? "#8891a1",
          focus: focusIdx.has(i),
        });
      });
    }
    return { markers, cited };
  }, [pg, refs, page, isImage, photo, cite]);
  const visible = allOff ? [] : markers.filter((m) => !hidden.has(m.id));
  const region = useMemo(() => {
    const f = markers.filter((m) => m.focus);
    return f.length ? union(f.map((m) => m.box)) : null;
  }, [markers]);

  // ---- the viewport: wheel zoom, drag pan, fit, reset
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [nat, setNat] = useState({ w: 0, h: 0, src: "" });
  const [view, setView] = useState<View>({ s: 1, x: 0, y: 0 });
  const drag = useRef<{ id: number; x: number; y: number; vx: number; vy: number } | null>(null);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    setSize({ w: el.clientWidth, h: el.clientHeight });
    return () => ro.disconnect();
  }, [pg?.image]);
  const fitView = useCallback((): View => {
    if (!nat.w || !size.w) return { s: 1, x: 0, y: 0 };
    const s = Math.min(size.w / nat.w, size.h / nat.h) * 0.98;
    return { s, x: (size.w - nat.w * s) / 2, y: (size.h - nat.h * s) / 2 };
  }, [nat, size]);
  const focusView = useCallback(
    (b: number[]): View => {
      const bw = Math.max(0.02, b[2] - b[0]) * nat.w;
      const bh = Math.max(0.02, b[3] - b[1]) * nat.h;
      const s = Math.min(Math.max(Math.min((size.w * 0.7) / bw, (size.h * 0.6) / bh), fitView().s), 4);
      return { s, x: size.w / 2 - ((b[0] + b[2]) / 2) * nat.w * s, y: size.h / 2 - ((b[1] + b[3]) / 2) * nat.h * s };
    },
    [nat, size, fitView],
  );
  // first view of an image: on the cited region when there is one, else the whole image
  const shown = useRef("");
  useEffect(() => {
    if (!nat.w || !size.w || shown.current === nat.src) return;
    shown.current = nat.src;
    setView(region && !isImage ? focusView(region) : fitView());
  }, [nat, size, region, isImage, fitView, focusView]);

  const zoomAt = useCallback((f: number, cx: number, cy: number) => {
    setView((v) => {
      const s = Math.min(MAX_S, Math.max(MIN_S, v.s * f));
      const k = s / v.s;
      return { s, x: cx - (cx - v.x) * k, y: cy - (cy - v.y) * k };
    });
  }, []);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      zoomAt(Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0016)), e.clientX - r.left, e.clientY - r.top);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, [zoomAt, pg?.image]);
  const down = (e: RPointerEvent) => {
    drag.current = { id: e.pointerId, x: e.clientX, y: e.clientY, vx: view.x, vy: view.y };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  };
  const move = (e: RPointerEvent) => {
    const d = drag.current;
    if (d && d.id === e.pointerId) setView((v) => ({ ...v, x: d.vx + e.clientX - d.x, y: d.vy + e.clientY - d.y }));
  };
  const up = () => (drag.current = null);
  const zoomBtn = (f: number) => zoomAt(f, size.w / 2, size.h / 2);

  // ---- the strip: every photo of the claim (images) or every page (documents)
  const strip: { key: string; thumb: string; label: string; on: boolean; go: () => void; cited?: boolean }[] = isImage
    ? (photos.data ?? []).map((x) => ({ key: x.document_id, thumb: x.thumb, label: x.filename, on: x.document_id === docId, go: () => (setDocId(x.document_id), setPage(1)) }))
    : (doc.data?.page_list ?? []).map((x) => ({
        key: String(x.number),
        thumb: `/files/documents/${docId}/thumb/${x.number}`,
        label: `Page ${x.number}`,
        on: x.number === page,
        go: () => setPage(x.number),
        cited: refPages.includes(x.number),
      }));
  const at = strip.findIndex((x) => x.on);
  const step = useCallback(
    (d: number) => {
      const n = strip[at + d];
      if (n) n.go();
    },
    [strip, at],
  );
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) return;
      if (e.key === "ArrowRight") step(1);
      else if (e.key === "ArrowLeft") step(-1);
      else if (e.key === "+" || e.key === "=") zoomBtn(1.3);
      else if (e.key === "-") zoomBtn(1 / 1.3);
      else if (e.key === "0") setView(fitView());
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  });

  const total = doc.data?.pages ?? 1;
  const subtitle = doc.data ? `${doc.data.filename} · ${isImage ? (photo?.source ? `image ${photo.source.k} of ${photo.source.of} on page ${photo.source.page}` : "photo") : `page ${page} of ${total}`}` : "";

  return (
    <>
      <header className="flex items-start justify-between gap-3 border-b border-line px-4 py-3 sm:px-5">
        <div className="min-w-0">
          <h3 className="flex items-center gap-2 font-semibold text-fg">
            <ScanSearch className="size-4 shrink-0 text-accent" aria-hidden />
            Source Documents
          </h3>
          {req.title && (
            <div className="mt-0.5 truncate text-[13.5px] text-fg-2" title={req.title}>
              <span className={cx("font-semibold", req.verified ? "text-ok" : "text-danger")}>{req.verified ? "Verified" : "Finding"}:</span> {req.title}
            </div>
          )}
          {subtitle && <div className="mt-0.5 truncate text-[12.5px] text-fg-3">{subtitle}</div>}
        </div>
        <IconButton title="Close (Esc)" onClick={onClose}>
          <X className="size-4" />
        </IconButton>
      </header>
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
        <div className="flex min-h-[56vh] min-w-0 flex-1 flex-col bg-[#0e1117] lg:min-h-0">
          <div className="flex flex-wrap items-center gap-1.5 border-b border-[rgb(255_255_255/0.08)] px-3 py-1.5 text-[#e6e9ef]">
            {docIds.length > 1 && !isImage && (
              <select aria-label="Document" className="input !w-auto !py-1 text-fg" value={docId} onChange={(e) => (setDocId(e.target.value), setPage(1))}>
                {docIds.map((id) => (
                  <option key={id} value={id}>
                    {name(id)}
                  </option>
                ))}
              </select>
            )}
            {!isImage && total > 1 && (
              <span className="inline-flex items-center gap-0.5">
                <ToolBtn title="Previous page" onClick={() => step(-1)} disabled={at <= 0}>
                  <ChevronLeft className="size-4" />
                </ToolBtn>
                <span className="w-14 text-center text-xs tabular-nums">
                  {page} / {total}
                </span>
                <ToolBtn title="Next page" onClick={() => step(1)} disabled={at >= strip.length - 1}>
                  <ChevronRight className="size-4" />
                </ToolBtn>
              </span>
            )}
            {!isImage && refPages.length > 0 && (
              <span className="px-1.5 text-xs text-[#aab1bf]">
                Evidence on p.{refPages[0]}
                {page !== refPages[0] && (
                  <>
                    {" · "}
                    <button type="button" onClick={() => setPage(refPages[0])} className="font-medium text-[#9db8ff] hover:underline">
                      Go to evidence
                    </button>
                  </>
                )}
              </span>
            )}
            {isImage && strip.length > 1 && (
              <span className="inline-flex items-center gap-0.5">
                <ToolBtn title="Previous image" onClick={() => step(-1)} disabled={at <= 0}>
                  <ChevronLeft className="size-4" />
                </ToolBtn>
                <span className="w-14 text-center text-xs tabular-nums">
                  {at + 1} / {strip.length}
                </span>
                <ToolBtn title="Next image" onClick={() => step(1)} disabled={at >= strip.length - 1}>
                  <ChevronRight className="size-4" />
                </ToolBtn>
              </span>
            )}
            <span className="ml-auto inline-flex items-center gap-0.5">
              <ToolBtn title="Zoom out (-)" onClick={() => zoomBtn(1 / 1.3)}>
                <ZoomOut className="size-4" />
              </ToolBtn>
              <span className="w-11 text-center text-xs tabular-nums">{Math.round(view.s * (nat.w ? 100 : 0))}%</span>
              <ToolBtn title="Zoom in (+)" onClick={() => zoomBtn(1.3)}>
                <ZoomIn className="size-4" />
              </ToolBtn>
              <ToolBtn title="Fit to screen (0)" onClick={() => setView(fitView())}>
                <Maximize2 className="size-4" />
              </ToolBtn>
              {region && (
                <ToolBtn title="Zoom to the cited region" onClick={() => setView(focusView(region))}>
                  <Focus className="size-4" />
                </ToolBtn>
              )}
              <ToolBtn title="Reset view" onClick={() => setView(fitView())}>
                <RotateCcw className="size-4" />
              </ToolBtn>
              {markers.length > 0 && (
                <ToolBtn title={allOff ? "Show boxes" : "Hide boxes"} onClick={() => setAllOff((v) => !v)} on={!allOff}>
                  {allOff ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </ToolBtn>
              )}
            </span>
          </div>
          <div
            ref={box}
            className="relative min-h-0 flex-1 cursor-grab touch-none overflow-hidden select-none active:cursor-grabbing"
            onPointerDown={down}
            onPointerMove={move}
            onPointerUp={up}
            onPointerCancel={up}
            onDoubleClick={() => setView(fitView())}
          >
            {!docId ? (
              <div className="p-5 text-sm text-[#aab1be]">No source document recorded for this item.</div>
            ) : doc.isPending ? (
              <div className="grid h-full place-items-center">
                <Loading />
              </div>
            ) : doc.error ? (
              <div className="p-5">
                <ErrorBox error={doc.error} />
              </div>
            ) : !pg ? (
              <div className="p-5 text-sm text-[#aab1be]">This page has not been rendered yet.</div>
            ) : (
              <div
                className="absolute top-0 left-0 bg-white shadow-[0_8px_40px_rgb(0_0_0/0.5)]"
                style={{ width: nat.w || undefined, height: nat.h || undefined, transform: `translate(${view.x}px, ${view.y}px) scale(${view.s})`, transformOrigin: "0 0", opacity: nat.w ? 1 : 0 }}
              >
                <img
                  src={pg.image}
                  alt={isImage ? (doc.data?.filename ?? "Photo") : `Page ${page}`}
                  draggable={false}
                  className="block size-full max-w-none"
                  onLoad={(e) => setNat({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight, src: pg.image })}
                />
                {nat.src === pg.image &&
                  visible.map((m, i) =>
                    m.focus && !isImage ? (
                      <div key={m.id} className="hl-box" style={{ ...pos(m.box), ...vars({ "--i": i }) }} />
                    ) : (
                      <div
                        key={m.id}
                        title={m.label}
                        className="absolute"
                        style={{ ...pos(m.box), outline: `${(m.focus ? 3 : 2) / view.s}px solid ${m.color}`, outlineOffset: `${1 / view.s}px`, background: m.focus ? `${m.color}26` : "transparent" }}
                      >
                        <span
                          className="absolute left-0 whitespace-nowrap text-[#0e1117]"
                          style={{ bottom: "100%", background: m.color, fontSize: 11 / view.s, lineHeight: 1.35, padding: `0 ${4 / view.s}px`, borderRadius: 3 / view.s }}
                        >
                          {m.label}
                        </span>
                      </div>
                    ),
                  )}
              </div>
            )}
          </div>
          {strip.length > 1 && (
            <div className="flex gap-1.5 overflow-x-auto border-t border-[rgb(255_255_255/0.08)] px-3 py-2 scroll-thin" aria-label={isImage ? "Images" : "Pages"}>
              {strip.map((x) => (
                <button
                  key={x.key}
                  type="button"
                  onClick={x.go}
                  title={x.label}
                  aria-current={x.on || undefined}
                  className={cx(
                    "press relative h-14 w-[72px] shrink-0 overflow-hidden rounded-md bg-[#1b212b] focus-visible:outline-2 focus-visible:outline-accent",
                    x.on ? "ring-2 ring-[#7aa7ff]" : "opacity-75 ring-1 ring-[rgb(255_255_255/0.12)] hover:opacity-100",
                  )}
                >
                  <img src={x.thumb} alt="" loading="lazy" className="size-full object-cover" />
                  {x.cited && <span aria-hidden className="absolute top-1 right-1 size-2 rounded-full bg-[#eab308] ring-1 ring-black/40" />}
                  {!isImage && <span className="absolute bottom-0.5 left-1 rounded bg-black/60 px-1 text-[10px] text-white">{x.label.replace("Page ", "p.")}</span>}
                </button>
              ))}
            </div>
          )}
        </div>
        <Side req={req} docId={docId} page={page} claimId={claimId} filename={doc.data?.filename} isImage={isImage} photo={photo} markers={markers} hidden={hidden} setHidden={setHidden} cited={cited} cite={cite} onClose={onClose} />
      </div>
    </>
  );
}

function ToolBtn({ title, onClick, children, disabled, on }: { title: string; onClick: () => void; children: React.ReactNode; disabled?: boolean; on?: boolean }) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      disabled={disabled}
      onClick={onClick}
      onPointerDown={(e) => e.stopPropagation()}
      className={cx("press grid size-7 place-items-center rounded-md transition-colors hover:bg-[rgb(255_255_255/0.12)] disabled:opacity-30", on && "bg-[rgb(255_255_255/0.14)]")}
    >
      {children}
    </button>
  );
}

const QUALITY_NOTE: Record<string, string> = {
  poor: "Image quality is poor, so a reviewer should treat the reading as unverified.",
  blurry: "The image is blurry, so a reviewer should treat the reading as unverified.",
  low: "Image quality is low, so a reviewer should treat the reading as unverified.",
};

function Side({
  req,
  docId,
  page,
  claimId,
  filename,
  isImage,
  photo,
  markers,
  hidden,
  setHidden,
  cited,
  cite,
  onClose,
}: {
  req: EvidenceReq;
  docId: string;
  page: number;
  claimId: string;
  filename?: string;
  isImage: boolean;
  photo?: PhotoT;
  markers: Marker[];
  hidden: Set<string>;
  setHidden: (s: Set<string>) => void;
  cited: LineT[];
  cite?: CiteT;
  onClose: () => void;
}) {
  const dismiss = useDismissBox(claimId);
  const [asking, setAsking] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const a = photo?.analysis;
  const caption = photo?.source?.caption?.trim();
  const exif = photo?.meta?.exif;
  const edited = photo?.meta?.signals?.some((s) => s.code === "edited" || s.code === "captured_before_loss");
  const limits = [...(a?.limitations ?? []), ...(a?.image_quality && QUALITY_NOTE[a.image_quality] ? [QUALITY_NOTE[a.image_quality]] : [])];
  const boxes = markers.filter((m) => m.index !== undefined);
  const toggle = (id: string) => {
    const n = new Set(hidden);
    if (n.has(id)) n.delete(id);
    else n.add(id);
    setHidden(n);
  };
  const setAside = (m: Marker) => {
    if (!photo?.output_id || m.index === undefined || !reason.trim()) return;
    dismiss.mutate(
      { outputId: photo.output_id, n: m.index, reason: reason.trim() },
      { onSuccess: () => (setAsking(null), setReason("")), onError: (e) => toast(errText(e), "error") },
    );
  };
  return (
    <div className="w-full shrink-0 border-t border-line bg-surface lg:w-[340px] lg:overflow-y-auto lg:border-t-0 lg:border-l scroll-thin">
      {(req.value || req.detail) && (
        <section className="space-y-0.5 border-b border-line bg-surface-2 px-4 py-3 text-sm">
          {req.value && (
            <div>
              <span className="text-fg-3">Value shown: </span>
              <span className="num font-medium text-fg">{req.value}</span>
            </div>
          )}
          {req.detail && <p className="text-fg-2">{req.detail}</p>}
        </section>
      )}
      {isImage && (
        <>
          <Panel title="Caption">
            {caption ? <p className="text-sm text-pretty text-fg">{caption}</p> : <p className="text-sm text-fg-3">No caption was supplied with this image.</p>}
            {a?.caption_note && <p className="mt-1 text-xs text-fg-3">{a.caption_note}</p>}
          </Panel>
          <Panel title="AI observation">
            {a ? (
              <>
                <p className="text-sm text-pretty text-fg">{photo?.verdict || a.summary || "No observation recorded."}</p>
                {a.summary && photo?.verdict && a.summary !== photo.verdict && <p className="mt-1 text-xs text-pretty text-fg-2">{a.summary}</p>}
                {(photo?.area || a.area) && <p className="mt-1 text-xs text-fg-3">Area: {photo?.area || a.area}</p>}
              </>
            ) : (
              <p className="text-sm text-fg-3">This image has not been read yet.</p>
            )}
            <div className="mt-2 rounded-lg bg-surface-2 px-3 py-2 text-xs text-pretty text-fg-2">
              <span className="font-medium text-fg">Limitation. </span>
              {limits.length ? limits.join(" ") : "A visual description only."} It does not show cause, age, dimensions, coverage or safety.
              {limits.length > 0 && <span className="mt-1 block font-medium text-warn">Route to review.</span>}
            </div>
          </Panel>
          {boxes.length > 0 && (
            <Panel title={`Marked areas (${boxes.length})`} note="Pointers to what the observation is about. Hiding one only changes this view.">
              <ul className="space-y-1.5">
                {boxes.map((m) => (
                  <li key={m.id} className="rounded-lg bg-surface-2 px-2.5 py-1.5">
                    <div className="flex items-center gap-2">
                      <span aria-hidden className="size-2.5 shrink-0 rounded-full" style={{ background: m.color }} />
                      <span className={cx("min-w-0 flex-1 truncate text-[13px]", hidden.has(m.id) ? "text-fg-3 line-through" : "text-fg")} title={m.label}>
                        {m.label}
                      </span>
                      <IconButton title={hidden.has(m.id) ? "Show this box" : "Hide this box"} onClick={() => toggle(m.id)} className="!size-7">
                        {hidden.has(m.id) ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
                      </IconButton>
                      {photo?.output_id && (
                        <button type="button" className="link text-xs" onClick={() => (setAsking(asking === m.id ? null : m.id), setReason(""))}>
                          Not damage
                        </button>
                      )}
                    </div>
                    {asking === m.id && (
                      <form
                        className="mt-1.5 flex gap-1.5"
                        onSubmit={(e) => {
                          e.preventDefault();
                          setAside(m);
                        }}
                      >
                        <input className="input !py-1 text-[13px]" autoFocus placeholder="Reason (kept in the audit trail)" value={reason} onChange={(e) => setReason(e.target.value)} />
                        <button type="submit" disabled={!reason.trim() || dismiss.isPending} className={btnClass("secondary", "sm")}>
                          Set aside
                        </button>
                      </form>
                    )}
                  </li>
                ))}
              </ul>
            </Panel>
          )}
          <Panel title="Source">
            <dl className="grid grid-cols-[88px_minmax(0,1fr)] gap-x-2 gap-y-1 text-[13px]">
              <dt className="text-fg-3">File</dt>
              <dd className="truncate text-fg" title={filename}>
                {filename}
              </dd>
              <dt className="text-fg-3">Image</dt>
              <dd className="text-fg">{photo?.source ? `${photo.source.k} of ${photo.source.of} on page ${photo.source.page}` : "Single image"}</dd>
              <dt className="text-fg-3">Uploaded as</dt>
              <dd className="truncate text-fg">{photo?.source?.parent_filename ? `Printed in ${photo.source.parent_filename}` : "Uploaded photo"}</dd>
              {exif?.captured_at && !edited && (
                <>
                  <dt className="text-fg-3">Captured</dt>
                  <dd className="text-fg">{exif.captured_at.replace("T", " ").slice(0, 16)}</dd>
                </>
              )}
            </dl>
            {exif?.captured_at && edited && <p className="mt-1.5 text-xs text-fg-3">Capture date not shown: the file&apos;s metadata raised a review signal.</p>}
          </Panel>
        </>
      )}
      {!isImage && cite?.drawing && <OnTheDrawing cite={cite} cited={cited} />}
      {!isImage && !cite?.drawing && cited.length > 0 && (
        <Panel title="Cited text">
          <ul className="space-y-1">
            {cited.map((l) => (
              <li key={l.id} className="flex gap-2 text-sm">
                <span className="w-16 shrink-0 pt-0.5 font-mono text-xs text-fg-3">{l.id}</span>
                <span className="text-fg">{l.text}</span>
                {l.conf !== null && l.conf !== undefined && (
                  <span className="ml-auto shrink-0 text-xs text-fg-3 tabular" title="How sure the text reader was of this line">
                    read {Math.round(l.conf * 100)}%
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Panel>
      )}
      <Panel title="Original">
        <div className="flex flex-wrap gap-2">
          {docId && (
            <a href={`/files/documents/${docId}/original`} target="_blank" rel="noreferrer" className={cx(btnClass("secondary", "sm"), "inline-flex items-center gap-1.5")}>
              <FileSearch className="size-3.5" aria-hidden /> Open original file
            </a>
          )}
          {docId && (
            <Link to={`/claims/${claimId}/documents/${docId}?page=${page}`} onClick={onClose} className={cx(btnClass("secondary", "sm"), "inline-flex items-center gap-1.5")}>
              <ExternalLink className="size-3.5" aria-hidden /> In documents
            </Link>
          )}
        </div>
      </Panel>
      {req.how && (
        <div className="border-t border-line px-3 py-2">
          <Disclosure plain title="How this was found" bodyClassName="px-1 text-sm text-fg-2">
            {req.how}
          </Disclosure>
        </div>
      )}
    </div>
  );
}

/** A drawing (a floor-plan sketch) prints labels and measurements, not rows: what the cited spot is, the labels around
 * it, and that the drawing is context. The text the reader grouped into "lines" there is folded away (cite-v1). */
function OnTheDrawing({ cite, cited }: { cite: CiteT; cited: LineT[] }) {
  return (
    <>
      <section className="border-b border-line px-4 py-3">
        <h4 className="mb-1.5 flex items-center gap-1.5 text-[12.5px] font-medium text-fg-3">
          <Ruler className="size-3.5" aria-hidden /> On the drawing
        </h4>
        <p className="text-sm text-pretty text-fg">{cite.describe ?? `A ${cite.drawing?.label ?? "drawing"}, p. ${cite.page}`}</p>
        {cite.near.length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <span className="text-xs text-fg-3">Next to</span>
            {cite.near.map((n) => (
              <Pill key={n.text} tone="slate">
                {n.text}
              </Pill>
            ))}
          </div>
        )}
        <div className="mt-2.5 rounded-lg bg-surface-2 px-3 py-2 text-xs text-pretty text-fg-2">
          <span className="font-medium text-fg">Used as context. </span>A drawing prints labels and measurements, not priced lines, so none of its labels is
          counted as a line.
        </div>
      </section>
      {cited.length > 0 && (
        <div className="border-b border-line px-3 py-0.5">
          <Disclosure
            plain
            title={<span className="text-[12.5px] font-normal text-fg-3">Text as read</span>}
            summary={<span className="font-mono text-[11px]">{cited.map((l) => l.id).join(", ")}</span>}
            bodyClassName="px-1 pb-2"
          >
            <ul className="space-y-1">
              {cited.map((l) => (
                <li key={l.id} className="text-[13px] text-pretty text-fg-2">
                  {l.text}
                </li>
              ))}
            </ul>
          </Disclosure>
        </div>
      )}
    </>
  );
}

function Panel({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="border-b border-line px-4 py-3">
      <h4 className="mb-1.5 text-[12.5px] font-medium text-fg-3">{title}</h4>
      {note && <p className="mb-2 text-xs text-fg-3">{note}</p>}
      {children}
    </section>
  );
}
