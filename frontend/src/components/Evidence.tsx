import { createContext, useContext, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, FileSearch, Rows3, ZoomIn, ZoomOut } from "lucide-react";
import { api } from "../api";
import { useDocs } from "../hooks";
import type { DocDetail, LineT, Ref } from "../types";
import { EvidenceCrop } from "./EvidenceCrop";
import { cx, Drawer, ErrorBox, IconButton, Loading } from "./ui";
import { vars } from "./motion";

export interface EvidenceReq {
  refs: Ref[];
  documentId?: string | null;
  title?: string;
  value?: string | null;
}

const Ctx = createContext<(r: EvidenceReq) => void>(() => {});
export const useEvidence = () => useContext(Ctx);

export function EvidenceProvider({ claimId, children }: { claimId: string; children: ReactNode }) {
  const [req, setReq] = useState<EvidenceReq | null>(null);
  return (
    <Ctx.Provider value={setReq}>
      {children}
      {req && <EvidenceDrawer req={req} claimId={claimId} onClose={() => setReq(null)} />}
    </Ctx.Provider>
  );
}

const uniq = <T,>(xs: T[]) => Array.from(new Set(xs));
const docOf = (r: Ref, fallback?: string | null) => r.document_id || fallback || "";

/** A spreadsheet citation by its cells ("SOV!A5:K5"), or null. A long sheet name is left to the drawer ("A5:K5"). */
export function cellLabel(refs: Ref[] | null | undefined): string | null {
  const cells = uniq((refs ?? []).map((r) => r.cell ?? ""));
  if (cells.length !== 1 || !cells[0]) return null;
  return cells[0].length > 16 ? cells[0].slice(cells[0].lastIndexOf("!") + 1) : cells[0];
}

export function boxStyle(b: number[], pad = 0): CSSProperties {
  return {
    left: `${(b[0] - pad) * 100}%`,
    top: `${(b[1] - pad) * 100}%`,
    width: `${(b[2] - b[0] + 2 * pad) * 100}%`,
    height: `${(b[3] - b[1] + 2 * pad) * 100}%`,
  };
}

function EvidenceDrawer({ req, claimId, onClose }: { req: EvidenceReq; claimId: string; onClose: () => void }) {
  const docs = useDocs(claimId);
  const docIds = useMemo(() => {
    const ids = uniq(req.refs.map((r) => docOf(r, req.documentId)).filter(Boolean));
    return ids.length ? ids : req.documentId ? [req.documentId] : [];
  }, [req]);
  const [docId, setDocId] = useState(docIds[0] ?? "");
  const refs = useMemo(() => req.refs.filter((r) => docOf(r, req.documentId) === docId), [req, docId]);
  const refPages = useMemo(() => uniq(refs.map((r) => r.page)).sort((a, b) => a - b), [refs]);
  const [page, setPage] = useState(refPages[0] ?? 1);
  useEffect(() => setPage(refPages[0] ?? 1), [refPages]);
  const [zoom, setZoom] = useState(1);
  const [allLines, setAllLines] = useState(false);
  const doc = useQuery({
    queryKey: ["doc", docId],
    queryFn: () => api.get<DocDetail>(`/api/documents/${docId}`),
    enabled: !!docId,
  });
  const pg = doc.data?.page_list.find((p) => p.number === page);

  const { boxes, cited } = useMemo(() => {
    const boxes: number[][] = [];
    const cited: LineT[] = [];
    if (!pg) return { boxes, cited };
    const byId = new Map(pg.lines.map((l) => [l.id, l]));
    for (const r of refs.filter((x) => x.page === page)) {
      const ls = (r.lines ?? []).map((id) => byId.get(id)).filter((l): l is LineT => !!l);
      if (ls.length) {
        boxes.push(...ls.map((l) => l.bbox));
        cited.push(...ls);
      } else if (r.bbox) boxes.push(r.bbox);
    }
    return { boxes, cited };
  }, [pg, refs, page]);

  const first = useRef<HTMLDivElement>(null);
  const [loadedSrc, setLoadedSrc] = useState("");
  useEffect(() => {
    if (loadedSrc) first.current?.scrollIntoView({ block: "center", inline: "center", behavior: "smooth" });
  }, [loadedSrc, boxes]);

  const name = (id: string) => docs.data?.find((d) => d.id === id)?.filename ?? id;
  const pageCells = uniq(refs.filter((r) => r.page === page && r.cell).map((r) => r.cell as string));
  const pages = doc.data?.page_list ?? [];

  return (
    <Drawer
      open
      onClose={onClose}
      width="max-w-3xl"
      z="z-[60]"
      title={
        <span className="flex items-center gap-2">
          <FileSearch className="size-4 text-brand-600" />
          Source evidence{req.title ? `: ${req.title}` : ""}
        </span>
      }
      subtitle={
        doc.data
          ? `${doc.data.filename} · page ${page} of ${doc.data.pages}${pageCells.length ? ` · cells ${pageCells.join(", ")}` : ""}`
          : undefined
      }
    >
      {req.value ? (
        <div className="border-b border-amber-100 bg-amber-50/70 px-5 py-2.5 text-sm">
          <span className="text-slate-500">Value shown: </span>
          <span className="font-medium text-slate-900">{req.value}</span>
        </div>
      ) : null}
      <div className="sticky top-0 z-10 flex flex-wrap items-center gap-2 border-b border-slate-100 bg-white/95 px-5 py-2 backdrop-blur">
        {docIds.length > 1 && (
          <select aria-label="Document" className="input !w-auto !py-1" value={docId} onChange={(e) => setDocId(e.target.value)}>
            {docIds.map((id) => (
              <option key={id} value={id}>
                {name(id)}
              </option>
            ))}
          </select>
        )}
        <div className="flex flex-wrap items-center gap-1" aria-label="Pages">
          {pages.map((p) => (
            <button
              key={p.number}
              type="button"
              onClick={() => setPage(p.number)}
              title={refPages.includes(p.number) ? "Cited page" : undefined}
              className={cx(
                "min-w-7 rounded-md px-1.5 py-0.5 text-xs font-medium tabular",
                p.number === page
                  ? "bg-brand-600 text-white"
                  : refPages.includes(p.number)
                    ? "bg-amber-100 text-amber-900 hover:bg-amber-200"
                    : "text-slate-500 hover:bg-slate-100",
              )}
            >
              {p.number}
            </button>
          ))}
        </div>
        <div className="ml-auto flex items-center gap-1">
          <IconButton title="Show all text lines" onClick={() => setAllLines((v) => !v)} className={allLines ? "bg-brand-50 text-brand-700" : ""}>
            <Rows3 className="size-4" />
          </IconButton>
          <IconButton title="Zoom out" onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))}>
            <ZoomOut className="size-4" />
          </IconButton>
          <span className="w-10 text-center text-xs text-slate-500 tabular">{Math.round(zoom * 100)}%</span>
          <IconButton title="Zoom in" onClick={() => setZoom((z) => Math.min(3, z + 0.25))}>
            <ZoomIn className="size-4" />
          </IconButton>
          {docId && (
            <Link
              to={`/claims/${claimId}/documents/${docId}?page=${page}`}
              onClick={onClose}
              className="ml-1 inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline"
            >
              Open <ExternalLink className="size-3.5" />
            </Link>
          )}
        </div>
      </div>
      {!docId ? (
        <div className="p-5 text-sm text-slate-500">No source document recorded for this item.</div>
      ) : doc.isPending ? (
        <Loading />
      ) : doc.error ? (
        <div className="p-5">
          <ErrorBox error={doc.error} />
        </div>
      ) : !pg ? (
        <div className="p-5 text-sm text-slate-500">This page has not been rendered yet.</div>
      ) : (
        <div className="overflow-auto bg-slate-100 p-4">
          {doc.data?.kind === "image" && boxes.length > 0 && (
            <div className="mx-auto mb-3 max-w-xl">
              <EvidenceCrop src={pg.image} box={boxes[0]} alt={`Region of ${doc.data.filename}`} label="Cited region" />
              <p className="mt-1.5 text-center text-xs text-slate-500">The cited region, enlarged. The whole photo is below.</p>
            </div>
          )}
          <div className="relative mx-auto bg-white shadow-md" style={{ width: `${zoom * 100}%` }}>
            <img src={pg.image} alt={`Page ${page}`} className="block w-full" onLoad={() => setLoadedSrc(pg.image)} />
            {allLines &&
              pg.lines.map((l) => (
                <div
                  key={l.id}
                  title={`${l.id}: ${l.text}`}
                  className="absolute rounded-sm border border-sky-400/60 bg-sky-300/10 hover:bg-sky-300/35"
                  style={boxStyle(l.bbox)}
                />
              ))}
            {loadedSrc === pg.image &&
              boxes.map((b, i) => (
                <div
                  key={`${docId}-${page}-${i}`}
                  ref={i === 0 ? first : undefined}
                  className="hl-box"
                  style={{ ...boxStyle(b, 0.004), ...vars({ "--i": i }) }}
                />
              ))}
          </div>
        </div>
      )}
      {cited.length > 0 && (
        <div className="border-t border-slate-100 px-5 py-3">
          <div className="mb-1.5 text-xs font-semibold tracking-wide text-slate-500 uppercase">Cited text</div>
          <ul className="space-y-1">
            {cited.map((l) => (
              <li key={l.id} className="flex gap-2 text-sm">
                <span className="w-16 shrink-0 pt-0.5 font-mono text-xs text-slate-400">{l.id}</span>
                <span className="text-slate-800">{l.text}</span>
                {l.conf !== null && l.conf !== undefined && (
                  <span className="ml-auto shrink-0 text-xs text-slate-400 tabular">OCR {Math.round(l.conf * 100)}%</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Drawer>
  );
}

export function SourceButton({
  refs,
  documentId,
  title,
  value,
  label,
  className,
}: {
  refs: Ref[] | null | undefined;
  documentId?: string | null;
  title?: string;
  value?: string | null;
  label?: string;
  className?: string;
}) {
  const show = useEvidence();
  if (!refs || refs.length === 0) return <span className="text-xs text-slate-400">No source</span>;
  const pages = uniq(refs.map((r) => r.page)).sort((a, b) => a - b);
  const cell = cellLabel(refs);
  return (
    <button
      type="button"
      onClick={() => show({ refs, documentId, title, value })}
      title="Show where this came from"
      className={cx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-md bg-brand-50 px-1.5 py-0.5 text-xs font-medium text-brand-700 hover:bg-brand-100",
        className,
      )}
    >
      <FileSearch className="size-3.5" />
      {label ?? cell ?? `p.${pages.slice(0, 3).join(",")}${pages.length > 3 ? "…" : ""}`}
    </button>
  );
}
