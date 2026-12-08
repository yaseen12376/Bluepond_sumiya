import { createContext, useContext, useState, type CSSProperties, type ReactNode } from "react";
import { FileSearch } from "lucide-react";
import type { Ref } from "../types";
import { Lens } from "./Lens";
import { cx } from "./ui";

export interface EvidenceReq {
  refs: Ref[];
  documentId?: string | null;
  title?: string;
  /** A passed check rather than a finding: the header reads "Verified:" instead of "Finding:" (7 Dec 2026). */
  verified?: boolean;
  /** The value or amount the item states, shown over the page. */
  value?: string | null;
  /** One line on what the item says (an insight's evidence line). */
  detail?: string | null;
  /** Where the item came from (the rule and its version, or the model and the checks it passed): "How this was found". */
  how?: ReactNode;
}

const Ctx = createContext<(r: EvidenceReq) => void>(() => {});
export const useEvidence = () => useContext(Ctx);

/** Every eye / proof button calls `useEvidence()`; the request opens the Lens (PRD v2.1 §10.4, components/Lens.tsx). */
export function EvidenceProvider({ claimId, children }: { claimId: string; children: ReactNode }) {
  const [req, setReq] = useState<EvidenceReq | null>(null);
  return (
    <Ctx.Provider value={setReq}>
      {children}
      {req && <Lens req={req} claimId={claimId} onClose={() => setReq(null)} />}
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
