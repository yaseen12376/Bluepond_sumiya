import { useMemo, useState, type ReactNode } from "react";
import { Link, Navigate } from "react-router";
import { Camera, GitCompareArrows } from "lucide-react";
import { useDescriptions } from "../../hooks";
import type { DescCardT, DescDifferenceT, DescStatementT, PhotoVerdict } from "../../types";
import { SourceButton } from "../../components/Evidence";
import { VerdictPill } from "../../components/PhotoClaims";
import { Skeleton, vars } from "../../components/motion";
import { Card, cx, Empty, ErrorBox, Pill } from "../../components/ui";
import { useClaim } from "./ClaimLayout";

const KIND: Record<DescDifferenceT["kind"], string> = {
  extent: "Extent",
  severity: "Severity",
  quantity: "Quantity",
  presence: "Damage or none",
  damage: "Kind of damage",
  action: "Repair or replace",
  photo: "Photo",
};
/** The column a difference of each kind is about. */
const COLUMN: Record<DescDifferenceT["kind"], "says" | "extent" | "severity" | "quantity" | "photo"> = {
  extent: "extent",
  severity: "severity",
  quantity: "quantity",
  presence: "says",
  damage: "says",
  action: "says",
  photo: "photo",
};
/** What a photo claim is about (vision/photo_claims.py attributes). */
const ATTR: Record<string, string> = { component: "Part", damage: "Damage", extent: "Extent", severity: "Severity", count: "Count" };
const DOUBT_FIRST: PhotoVerdict[] = ["not_supported", "partly_supported", "cannot_tell", "supported"];
const PHOTO_SHOWN = 4;

type Col = (typeof COLUMN)[keyof typeof COLUMN];
type PhotoResult = DescStatementT["photo_results"][number];
type Chip = { label: string; no: boolean };
/** One row per sentence: the rules make a statement per damage word, and a sentence with two words is still one row. */
type Row = { s: DescStatementT; chips: Chip[]; results: PhotoResult[]; cols: Set<Col>; kinds: Set<string> };

function rowsOf(card: DescCardT): Row[] {
  const rows: Row[] = [];
  const at = new Map<string, number>();
  const rowOf = card.statements.map((s) => {
    const k = `${s.document_id}|${s.refs[0]?.page ?? ""}|${s.says}`;
    let i = at.get(k);
    if (i === undefined) {
      i = rows.length;
      at.set(k, i);
      rows.push({ s: { ...s, photos: [...s.photos] }, chips: [], results: [], cols: new Set(), kinds: new Set() });
    }
    const r = rows[i];
    for (const label of s.damage) {
      const no = s.present === false;
      if (!r.chips.some((c) => c.label === label && c.no === no)) r.chips.push({ label, no });
    }
    for (const p of s.photo_results) if (!r.results.some((x) => x.output_id === p.output_id)) r.results.push(p);
    for (const p of s.photos) if (!r.s.photos.includes(p)) r.s.photos.push(p);
    r.s.extent ??= s.extent;
    r.s.severity ??= s.severity;
    r.s.quantity ??= s.quantity;
    r.s.action ??= s.action;
    return i;
  });
  for (const d of card.differences) {
    if (d.kind === "photo") {
      for (const r of rows) {
        if (r.results.some((x) => x.output_id === d.output_id)) {
          r.cols.add("photo");
          r.kinds.add(KIND.photo);
        }
      }
      continue;
    }
    for (const i of [d.a, d.b]) {
      const r = i === undefined ? undefined : rows[rowOf[i]];
      if (!r) continue;
      r.cols.add(COLUMN[d.kind]);
      r.kinds.add(KIND[d.kind]);
    }
  }
  const rank = (v: PhotoVerdict | null) => DOUBT_FIRST.indexOf(v ?? "cannot_tell");
  for (const r of rows) r.results.sort((a, b) => rank(a.verdict) - rank(b.verdict));
  return rows;
}

const MARK = "bg-amber-50 font-medium text-amber-950 shadow-[inset_2px_0_0_rgb(245_158_11)]";

function Cell({ on, children, className }: { on: boolean; children: ReactNode; className?: string }) {
  return <td className={cx(on && MARK, className)}>{children}</td>;
}

const dash = <span className="text-slate-400">—</span>;

function DocCell({ s }: { s: DescStatementT }) {
  return (
    <div className="min-w-0">
      <div className="text-xs font-semibold text-slate-700">{s.doc_type_label ?? "Document"}</div>
      <div className="max-w-[22ch] truncate text-xs text-slate-500" title={s.document ?? undefined}>
        {s.document}
      </div>
      <div className="mt-1">
        <SourceButton refs={s.refs} documentId={s.document_id} title={s.doc_type_label ?? "Document"} value={s.says} />
      </div>
    </div>
  );
}

function Says({ r }: { r: Row }) {
  return (
    <>
      <p className="line-clamp-3 text-sm text-ink" title={r.s.says}>
        {r.s.says}
      </p>
      {r.chips.length > 0 && (
        <div className="mt-1 flex flex-wrap gap-1">
          {r.chips.map((c) => (
            <span
              key={`${c.no}-${c.label}`}
              className={cx("chip", c.no && "text-slate-500 line-through decoration-slate-400/70")}
              title={c.no ? `Says there is no ${c.label}` : undefined}
            >
              {c.no ? `no ${c.label}` : c.label}
            </span>
          ))}
        </div>
      )}
      {r.s.action && <div className="mt-1 text-xs text-slate-500">Action: {r.s.action}</div>}
    </>
  );
}

/** A photo result's chip. claims-v2 shows "Photo differs" for flags only: a photo of a set read together that does not
 * show it is one photo of the set ("In a set"; the set's verdict is on the photo page), and a flag a reviewer marked
 * "Not an issue" says so. */
function ResultPill({ p }: { p: PhotoResult }) {
  if (p.verdict === "not_supported" && p.flag === false)
    return (
      <span title="Read with the other photos its text cites: the set has the verdict, on the photo page.">
        <Pill tone="slate" dot>
          In a set
        </Pill>
      </span>
    );
  if (p.flag && p.review_status === "rejected")
    return (
      <span title="The photo differed from the text; a reviewer marked it not an issue.">
        <Pill tone="slate" dot>
          Not an issue
        </Pill>
      </span>
    );
  return <VerdictPill v={p.verdict} />;
}

function PhotoCell({ r, claimId }: { r: Row; claimId: string }) {
  if (r.results.length) {
    return (
      <ul className="space-y-1">
        {r.results.slice(0, PHOTO_SHOWN).map((p) => (
          <li key={p.output_id}>
            <Link
              to={`/claims/${claimId}/photos?photo=${p.photo}`}
              className="group flex items-center justify-between gap-2 rounded-md"
              title={`Text says ${p.says}${p.observed ? ` · photo shows ${p.observed}` : ""}`}
            >
              <span className="text-[11px] text-slate-500 transition-colors group-hover:text-ink">{ATTR[p.attribute ?? ""] ?? "Claim"}</span>
              <ResultPill p={p} />
            </Link>
          </li>
        ))}
        {r.results.length > PHOTO_SHOWN && (
          <li>
            <Link to={`/claims/${claimId}/photos?photo=${r.results[PHOTO_SHOWN].photo}`} className="link text-[11px]">
              +{r.results.length - PHOTO_SHOWN} more on the photo
            </Link>
          </li>
        )}
      </ul>
    );
  }
  if (r.s.photos.length) {
    return (
      <Link to={`/claims/${claimId}/photos?photo=${r.s.photos[0]}`} className="link inline-flex items-center gap-1 text-xs">
        <Camera className="size-3.5" aria-hidden /> {r.s.photos.length === 1 ? "Photo, not checked" : `${r.s.photos.length} photos, not checked`}
      </Link>
    );
  }
  return dash;
}

function Result({ r }: { r: Row }) {
  return r.kinds.size ? (
    <span title={[...r.kinds].join(", ")}>
      <Pill tone="amber" dot>
        Differs
      </Pill>
    </span>
  ) : (
    <span className="text-xs whitespace-nowrap text-slate-400">No difference</span>
  );
}

function StatementRow({ r, i, claimId }: { r: Row; i: number; claimId: string }) {
  return (
    <tr className="reveal align-top" style={vars({ "--i": Math.min(i, 12) })}>
      <td className="min-w-[150px]">
        <DocCell s={r.s} />
      </td>
      <Cell on={r.cols.has("says")} className="min-w-[240px]">
        <Says r={r} />
      </Cell>
      <Cell on={r.cols.has("extent")} className="whitespace-nowrap">
        {r.s.extent ?? dash}
      </Cell>
      <Cell on={r.cols.has("severity")} className="whitespace-nowrap">
        {r.s.severity ?? dash}
      </Cell>
      <Cell on={r.cols.has("quantity")} className="num whitespace-nowrap">
        {r.s.quantity ?? dash}
      </Cell>
      <Cell on={r.cols.has("photo")} className="min-w-[170px]">
        <PhotoCell r={r} claimId={claimId} />
      </Cell>
      <td>
        <Result r={r} />
      </td>
    </tr>
  );
}

/** Below the sm breakpoint a row is a stacked block, so a phone never scrolls a seven-column table sideways. */
function StatementBlock({ r, i, claimId }: { r: Row; i: number; claimId: string }) {
  const facts: [Col, string, ReactNode][] = [
    ["extent", "Extent", r.s.extent],
    ["severity", "Severity", r.s.severity],
    ["quantity", "Quantity", r.s.quantity],
  ];
  return (
    <li className="reveal space-y-2 px-4 py-3" style={vars({ "--i": Math.min(i, 12) })}>
      <div className="flex items-start justify-between gap-3">
        <DocCell s={r.s} />
        <Result r={r} />
      </div>
      <div className={cx("rounded-lg px-2.5 py-2", r.cols.has("says") ? MARK : "bg-slate-50")}>
        <Says r={r} />
      </div>
      <dl className="grid grid-cols-3 gap-1.5 text-xs">
        {facts.map(([col, label, v]) => (
          <div key={col} className={cx("min-w-0 rounded-lg px-2 py-1.5", r.cols.has(col) ? MARK : "bg-slate-50")}>
            <dt className="text-[11px] text-slate-500">{label}</dt>
            <dd className={cx("truncate font-medium text-ink", col === "quantity" && "num")}>{v ?? dash}</dd>
          </div>
        ))}
      </dl>
      {(r.results.length > 0 || r.s.photos.length > 0) && (
        <div className={cx("rounded-lg px-2.5 py-2", r.cols.has("photo") ? MARK : "bg-slate-50")}>
          <div className="mb-1 text-[11px] text-slate-500">Photo</div>
          <PhotoCell r={r} claimId={claimId} />
        </div>
      )}
    </li>
  );
}

function DiffList({ card, claimId }: { card: DescCardT; claimId: string }) {
  const lines = useMemo(() => {
    const attr = new Map(card.statements.flatMap((s) => s.photo_results.map((p) => [p.output_id, p.attribute] as const)));
    const who = (i: number | undefined) => (i === undefined ? "A document" : (card.statements[i]?.doc_type_label ?? "A document"));
    const out = new Map<string, { d: DescDifferenceT; label: string; n: number; whoA: string; whoB: string }>();
    for (const d of card.differences) {
      const a = d.kind === "photo" ? attr.get(d.output_id ?? "") : null;
      const label = d.kind === "photo" ? `Photo${a && ATTR[a] ? ` · ${ATTR[a]}` : ""}` : KIND[d.kind];
      const whoA = who(d.a);
      const whoB = who(d.b);
      const k = [d.kind, label, whoA, whoB, d.a_says, d.b_says, d.verdict ?? ""].join("|");
      const seen = out.get(k);
      if (seen) seen.n += 1;
      else out.set(k, { d, label, n: 1, whoA, whoB });
    }
    return [...out.values()];
  }, [card]);
  if (!lines.length) return null;
  return (
    <ul className="space-y-2 border-t border-slate-100 px-5 py-3 text-sm">
      {lines.map(({ d, label, n, whoA, whoB }, i) => (
        <li key={i} className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-[11px] font-semibold tracking-wide text-amber-700 uppercase">{label}</span>
          {d.kind === "photo" ? (
            <>
              <span className="text-slate-700">
                Text says <b className="font-medium text-ink">{d.a_says}</b>
                {d.b_says && d.b_says !== d.verdict && (
                  <>
                    {" "}
                    · photo shows <b className="font-medium text-ink">{d.b_says}</b>
                  </>
                )}
              </span>
              <VerdictPill v={d.verdict ?? null} />
              {d.photo && (
                <Link to={`/claims/${claimId}/photos?photo=${d.photo}`} className="link text-xs">
                  Open photo
                </Link>
              )}
            </>
          ) : (
            <span className="text-slate-700">
              {whoA} says <b className="font-medium text-ink">{d.a_says}</b> · {whoB} says <b className="font-medium text-ink">{d.b_says}</b>
              {d.gap_pct !== undefined && <span className="text-slate-500 tabular"> ({Math.round(d.gap_pct)}% apart)</span>}
              {d.steps !== undefined && <span className="text-slate-500"> ({d.steps === 1 ? "one step" : `${d.steps} steps`} apart)</span>}
            </span>
          )}
          {n > 1 && (
            <span className="text-xs text-slate-400 tabular" title={`${n} claims say this`}>
              ×{n}
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

function TopicCard({ card, i, claimId }: { card: DescCardT; i: number; claimId: string }) {
  const rows = useMemo(() => rowsOf(card), [card]);
  return (
    <div className="reveal" style={vars({ "--i": Math.min(i, 10) })}>
      <Card
        flush
        icon={<GitCompareArrows className="size-4" />}
        title={card.title}
        subtitle={`${card.documents === 1 ? "One document" : `${card.documents} documents`} · ${rows.length === 1 ? "one statement" : `${rows.length} statements`}`}
        actions={
          card.result === "differs" ? (
            <Pill tone="amber" dot>
              {card.differences.length === 1 ? "1 difference" : `${card.differences.length} differences`}
            </Pill>
          ) : (
            <Pill tone="green" dot>
              Consistent
            </Pill>
          )
        }
      >
        <div className="hidden overflow-x-auto sm:block">
          <table className="tbl w-full">
            <thead>
              <tr>
                <th>Document</th>
                <th>Says</th>
                <th>Extent</th>
                <th>Severity</th>
                <th>Quantity</th>
                <th>Photo</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, j) => (
                <StatementRow key={`${r.s.document_id}-${j}`} r={r} i={j} claimId={claimId} />
              ))}
            </tbody>
          </table>
        </div>
        <ul className="divide-y divide-slate-100 sm:hidden">
          {rows.map((r, j) => (
            <StatementBlock key={`${r.s.document_id}-${j}`} r={r} i={j} claimId={claimId} />
          ))}
        </ul>
        <DiffList card={card} claimId={claimId} />
      </Card>
    </div>
  );
}

/** Descriptions (v2, inside the Photos tab): what each document says about each area and part, side by side, the areas
 * where they differ first. Read by rules from the stored text: no model, nothing rewritten. */
export function DescriptionsView({ claimId, aside }: { claimId: string; aside?: ReactNode }) {
  const q = useDescriptions(claimId);
  const cards = q.data?.cards ?? [];
  const differing = cards.filter((x) => x.result === "differs");
  const [all, setAll] = useState(false);
  const list = all || !differing.length ? cards : differing;
  const st = q.data?.stats;
  const consistent = cards.length - differing.length;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        {q.isPending ? (
          <Skeleton className="h-6 w-[24rem] max-w-full" />
        ) : (
          <p className="text-[15px] leading-snug text-fg-2">
            {cards.length ? (
              <>
                <span className="num font-semibold text-fg">{cards.length}</span> area{cards.length === 1 ? "" : "s"} described in more than one place:{" "}
                {differing.length ? (
                  <>
                    <span className="num font-semibold text-fg">{differing.length}</span> where the documents differ.
                  </>
                ) : (
                  "the documents agree on all of them."
                )}
              </>
            ) : (
              "Nothing to compare yet."
            )}
          </p>
        )}
        {aside && <div className="ml-auto">{aside}</div>}
      </div>
      {q.isPending ? (
        <Skeleton className="h-72 rounded-xl" />
      ) : q.error ? (
        <ErrorBox error={q.error} />
      ) : !cards.length ? (
        <div className="card">
          <Empty icon={<GitCompareArrows className="size-6" />} title="Nothing to compare yet">
            A comparison appears when two documents describe the same area and part, or when a photo check doubts what a text says
            about it.
          </Empty>
        </div>
      ) : (
        <>
          <p className="max-w-[78ch] text-[12.5px] text-fg-3">
            Documents are written at different times and for different purposes, so a difference is a question for a person, not an
            error. Read by rules from the stored text{st?.no_area ? `; ${st.no_area} statement${st.no_area === 1 ? " names" : "s name"} no area and ${st.no_area === 1 ? "is" : "are"} not compared` : ""}.
          </p>
          <div className="space-y-4">
            {list.map((card, i) => (
              <TopicCard key={card.key} card={card} i={i} claimId={claimId} />
            ))}
          </div>
          {differing.length > 0 && consistent > 0 && (
            <button type="button" onClick={() => setAll((v) => !v)} className="link text-[13px]">
              {all ? "Show only the areas that differ" : `Show the ${consistent} area${consistent === 1 ? "" : "s"} where they agree`}
            </button>
          )}
        </>
      )}
    </div>
  );
}

/** The old Descriptions tab: now a view of the Photos tab. */
export default function Descriptions() {
  const c = useClaim();
  return <Navigate to={`/claims/${c.id}/photos?view=descriptions`} replace />;
}
