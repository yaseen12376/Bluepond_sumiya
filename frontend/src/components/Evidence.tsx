import { createContext, useContext, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, FileSearch, Rows3, ZoomIn, ZoomOut } from "lucide-react";
import { api } from "../api";
import { useDocs } from "../hooks";
import type { DocDetail, LineT, Ref } from "../types";
import { EvidenceCrop } from "./EvidenceCrop";
import { cx, Disclosure, Drawer, ErrorBox, IconButton, Loading } from "./ui";
import { vars } from "./motion";

export interface EvidenceReq {
  refs: Ref[];
  documentId?: string | null;
  title?: string;
  /** The value or amount the item states, shown over the page. */
  value?: string | null;
  /** One line on what the item says (an insight's evidence line). */
  detail?: string | null;
  /** Where the item came from (the rule and its version, or the model and the checks it passed): "How this was found". */
  how?: ReactNode;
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
const union = (bs: number[][]) => [
  Math.min(...bs.map((b) => b[0])),
  Math.min(...bs.map((b) => b[1])),
  Math.max(...bs.map((b) => b[2])),
  Math.max(...bs.map((b) => b[3])),
];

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

/** The proof panel: the cited region first (enlarged), then the whole page with every cited line marked, the cited
 * text, and how the item was found. */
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

  const { boxes, cited, region } = useMemo(() => {
    const boxes: number[][] = [];
    const cited: LineT[] = [];
    let region: number[] | null = null;
    if (!pg) return { boxes, cited, region };
    const byId = new Map(pg.lines.map((l) => [l.id, l]));
    for (const r of refs.filter((x) => x.page === page)) {
      const ls = (r.lines ?? []).map((id) => byId.get(id)).filter((l): l is LineT => !!l);
      const own = ls.length ? ls.map((l) => l.bbox) : r.bbox ? [r.bbox] : [];
      if (!own.length) continue;
      boxes.push(...own);
      cited.push(...ls);
      region ??= union(own); // the first source's own lines: one readable spot, not the span of every citation
    }
    return { boxes, cited, region };
  }, [pg, refs, page]);

  const first = useRef<HTMLDivElement>(null);
  const [loadedSrc, setLoadedSrc] = useState("");
  useEffect(() => {
    if (loadedSrc) first.current?.scrollIntoView({ block: "center", inline: "center", behavior: "smooth" });
  }, [loadedSrc, boxes]);

  const name = (id: string) => docs.data?.find((d) => d.id === id)?.filename ?? id;
  const pageCells = uniq(refs.filter((r) => r.page === page && r.cell).map((r) => r.cell as string));
  const pages = doc.data?.page_list ?? [];
  const isImage = doc.data?.kind === "image";

  return (
    <Drawer
      open
      onClose={onClose}
      width="max-w-3xl"
      z="z-[60]"
      title={
        <span className="flex items-center gap-2">
          <FileSearch className="size-4 shrink-0 text-accent" />
          <span className="min-w-0 truncate">{req.title || "Source"}</span>
        </span>
      }
      subtitle={
        doc.data
          ? `${doc.data.filename} · ${isImage ? "photo" : `page ${page} of ${doc.data.pages}`}${pageCells.length ? ` · cells ${pageCells.join(", ")}` : ""}`
          : undefined
      }
    >
      {(req.value || req.detail) && (
        <div className="space-y-0.5 border-b border-line bg-surface-2 px-5 py-3 text-sm">
          {req.value && (
            <div>
              <span className="text-fg-3">Value shown: </span>
              <span className="num font-medium text-fg">{req.value}</span>
            </div>
          )}
          {req.detail && <p className="text-fg-2">{req.detail}</p>}
        </div>
      )}
      <div className="sticky top-0 z-10 flex flex-wrap items-center gap-2 border-b border-line bg-surface/95 px-5 py-2 backdrop-blur">
        {docIds.length > 1 && (
          <select aria-label="Document" className="input !w-auto !py-1" value={docId} onChange={(e) => setDocId(e.target.value)}>
            {docIds.map((id) => (
              <option key={id} value={id}>
                {name(id)}
              </option>
            ))}
          </select>
        )}
        {pages.length > 1 && (
          <div className="flex flex-wrap items-center gap-1" aria-label="Pages">
            {pages.map((p) => (
              <button
                key={p.number}
                type="button"
                onClick={() => setPage(p.number)}
                aria-current={p.number === page ? "page" : undefined}
                title={refPages.includes(p.number) ? "Cited page" : undefined}
                className={cx(
                  "min-w-7 rounded-md px-1.5 py-0.5 text-xs font-medium tabular transition-colors",
                  p.number === page
                    ? "bg-accent-solid text-on-accent"
                    : refPages.includes(p.number)
                      ? "bg-warn-soft text-warn hover:brightness-95"
                      : "text-fg-3 hover:bg-surface-3 hover:text-fg",
                )}
              >
                {p.number}
              </button>
            ))}
          </div>
        )}
        <div className="ml-auto flex items-center gap-1">
          <IconButton title="Show all text lines" onClick={() => setAllLines((v) => !v)} className={allLines ? "bg-accent-soft text-accent" : ""}>
            <Rows3 className="size-4" />
          </IconButton>
          <IconButton title="Zoom out" onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))}>
            <ZoomOut className="size-4" />
          </IconButton>
          <span className="w-10 text-center text-xs text-fg-3 tabular">{Math.round(zoom * 100)}%</span>
          <IconButton title="Zoom in" onClick={() => setZoom((z) => Math.min(3, z + 0.25))}>
            <ZoomIn className="size-4" />
          </IconButton>
          {docId && (
            <Link
              to={`/claims/${claimId}/documents/${docId}?page=${page}`}
              onClick={onClose}
              className="ml-1 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
            >
              Open <ExternalLink className="size-3.5" />
            </Link>
          )}
        </div>
      </div>
      {!docId ? (
        <div className="p-5 text-sm text-fg-3">No source document recorded for this item.</div>
      ) : doc.isPending ? (
        <Loading />
      ) : doc.error ? (
        <div className="p-5">
          <ErrorBox error={doc.error} />
        </div>
      ) : !pg ? (
        <div className="p-5 text-sm text-fg-3">This page has not been rendered yet.</div>
      ) : (
        <div className="overflow-auto bg-surface-3 p-4">
          {region && (
            <div className="anim-fade mx-auto mb-4 max-w-xl">
              <EvidenceCrop src={pg.image} box={region} alt={`Cited region of ${doc.data?.filename ?? "the document"}`} label="Cited region" />
              <p className="mt-1.5 text-center text-xs text-fg-3">
                Enlarged. The whole {isImage ? "photo" : "page"} is below, with the source marked.
              </p>
            </div>
          )}
          <div className="relative mx-auto bg-white shadow-[var(--shadow-raise)]" style={{ width: `${zoom * 100}%` }}>
            <img src={pg.image} alt={isImage ? (doc.data?.filename ?? "Photo") : `Page ${page}`} className="block w-full" onLoad={() => setLoadedSrc(pg.image)} />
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
        <div className="border-t border-line px-5 py-3">
          <div className="mb-1.5 text-xs font-medium text-fg-3">Cited text</div>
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
        </div>
      )}
      {req.how && (
        <div className="border-t border-line px-4 py-2">
          <Disclosure plain title="How this was found" bodyClassName="px-1 text-sm text-fg-2">
            {req.how}
          </Disclosure>
        </div>
      )}
    </Drawer>
  );
}

/** The detailed source link (pages listed): for tables of fields and rows. Statements on the Brief and the stage
 * summaries use ProofChip. */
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
  if (!refs || refs.length === 0) return <span className="text-xs text-fg-3">No source</span>;
  const pages = uniq(refs.map((r) => r.page)).sort((a, b) => a - b);
  const cell = cellLabel(refs);
  return (
    <button
      type="button"
      onClick={() => show({ refs, documentId, title, value })}
      title="Show where this came from"
      className={cx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-md bg-accent-soft px-1.5 py-0.5 text-xs font-medium text-accent transition-[filter] hover:brightness-95",
        "focus-visible:outline-2 focus-visible:outline-accent",
        className,
      )}
    >
      <FileSearch className="size-3.5" />
      {label ?? cell ?? `p.${pages.slice(0, 3).join(",")}${pages.length > 3 ? "…" : ""}`}
    </button>
  );
}

/** One proof per statement: where its first source is ("p.3", "SOV!A5"), and "+N" for the other places it was read.
 * A click opens the proof panel. Renders nothing for an item without a source (its note says where the value came
 * from), unless `empty` is given. */
export function ProofChip({
  refs,
  documentId,
  title,
  value,
  detail,
  how,
  label,
  empty = null,
  className,
}: {
  refs: Ref[] | null | undefined;
  documentId?: string | null;
  title?: string;
  value?: string | null;
  detail?: string | null;
  how?: ReactNode;
  label?: string;
  empty?: ReactNode;
  className?: string;
}) {
  const show = useEvidence();
  if (!refs?.length) return <>{empty}</>;
  const places = uniq(refs.map((r) => `${docOf(r, documentId)}:${r.page}`));
  const head = refs[0];
  const text = label ?? (head.cell ? (cellLabel([head]) ?? head.cell) : `p.${head.page}`);
  const more = places.length - 1;
  return (
    <button
      type="button"
      onClick={() => show({ refs, documentId, title, value, detail, how })}
      title={more ? `Show the source (${places.length} places)` : "Show the source"}
      className={cx(
        // a reference tag, like a page cite in the margin: neutral at rest, the source's page in the accent
        "group/proof press inline-flex h-[22px] shrink-0 items-center gap-1 rounded-[6px] bg-surface px-1.5 text-[11.5px] font-medium whitespace-nowrap text-fg-2",
        "shadow-[0_0_0_1px_var(--bd2),0_1px_1px_rgb(16_24_40/0.04)] transition-[box-shadow,color,background-color] duration-150 hover:bg-accent-soft hover:text-accent hover:shadow-[0_0_0_1px_color-mix(in_oklab,var(--ac)_35%,transparent)]",
        "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent",
        className,
      )}
    >
      <FileSearch className="size-3.5 text-fg-3 transition-colors group-hover/proof:text-accent" aria-hidden />
      <span className="sr-only">Source, </span>
      <span className="font-mono text-[11px] tracking-[-0.01em] text-accent">{text}</span>
      {more > 0 && (
        <span className="text-fg-3">
          +{more}
          <span className="sr-only"> more</span>
        </span>
      )}
    </button>
  );
}
