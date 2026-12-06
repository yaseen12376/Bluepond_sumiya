import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CircleCheck, FileSearch, ScanText, Sigma } from "lucide-react";
import { api } from "../api";
import { money, plural } from "../format";
import type { CmpLineT, CmpSideT, CmpStepT, DocDetail, FinFlagT, Ref } from "../types";
import { useEvidence } from "./Evidence";
import { EvidenceCrop } from "./EvidenceCrop";
import { FlagChip } from "./finance";
import { FindingActions, isOpenFinding } from "./review";
import { Drawer, Pill, Skeleton, cx } from "./ui";

/* leak-v1 (30 Nov 2026): a leakage flag side by side, so a reviewer can confirm or deny it in one view. The invoice
 * charge sits on one side and what it is checked against on the other: the estimate line, the earlier invoice's charge,
 * the estimate's O&P, or, for a charge in no line, the estimate lines nearest it. Each side shows the cited part of
 * its page with the line marked. Above them, how the amount is worked out, step by step. An amount its page does not
 * print where the line points is the model's reading: it still counts as potential leakage, and says so here. */

const qty = (v: string | null | undefined) => (v === null || v === undefined ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }));
const OP: Record<string, { sign: string; word: string }> = {
  "−": { sign: "−", word: "minus" },
  "-": { sign: "−", word: "minus" },
  "×": { sign: "×", word: "times" },
  "=": { sign: "=", word: "equals" },
  vs: { sign: "vs", word: "against" },
};
const union = (bs: number[][]) => [Math.min(...bs.map((b) => b[0])), Math.min(...bs.map((b) => b[1])), Math.max(...bs.map((b) => b[2])), Math.max(...bs.map((b) => b[3]))];
const NOT_PRINTED = "The page does not print this amount where the line points: it is the model's reading.";

/** Whether a value is printed where its line points: a quiet tick, or the "model reading" mark. Nothing when unchecked. */
export function PrintedMark({ printed, compact, className }: { printed: boolean | null | undefined; compact?: boolean; className?: string }) {
  if (printed === false)
    return (
      <span title={NOT_PRINTED} className={cx("inline-flex items-center gap-1 rounded-full bg-warn-soft px-1.5 py-px text-[11px] font-medium whitespace-nowrap text-warn", className)}>
        <ScanText className="size-3" aria-hidden />
        {compact ? "model reading" : "amount not printed: model reading"}
      </span>
    );
  if (printed === true)
    return (
      <span title="Printed on the page where the line points" className={cx("inline-flex items-center gap-0.5 text-[11px] whitespace-nowrap text-ok", className)}>
        <CircleCheck className="size-3" aria-hidden /> printed
      </span>
    );
  return null;
}

function stepValue(s: CmpStepT): string {
  return s.qty ? `${qty(s.value)} ${s.unit ?? ""}`.trim() : money(s.value, true);
}

/** How the amount is worked out: "Billed 4 EA" − "Estimate allows 1 EA" = "3 EA over" × "$66.35" = "$199.05".
 *  Also used by the discrepancy cards on Supporting (components/Discrepancy.tsx). */
export function Steps({ steps }: { steps: CmpStepT[] }) {
  return (
    <ol className="flex flex-wrap items-center gap-x-2 gap-y-2.5" aria-label="How the amount is worked out">
      {steps.map((s, i) => (
        <li key={i} className="flex items-center gap-2">
          {s.op && (
            <span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full bg-surface-3 text-[13px] font-semibold text-fg-2">
              {OP[s.op]?.sign ?? s.op}
            </span>
          )}
          {s.op && <span className="sr-only">{OP[s.op]?.word ?? s.op}</span>}
          <div
            className={cx(
              "min-w-[92px] rounded-xl px-3 py-2 ring-1",
              s.result ? "bg-accent-soft ring-[color-mix(in_oklab,var(--ac)_30%,transparent)]" : s.printed === false ? "bg-warn-soft/50 ring-[color-mix(in_oklab,var(--am)_35%,transparent)]" : "bg-surface ring-line",
            )}
          >
            <div className="text-[11px] leading-tight text-fg-3">{s.label}</div>
            <div className={cx("num mt-0.5 text-[15px] leading-tight font-semibold whitespace-nowrap", s.result ? "text-accent" : "text-fg")}>{stepValue(s)}</div>
            {s.printed === false && (
              <div className="mt-0.5 text-[10.5px] font-medium whitespace-nowrap text-warn" title={NOT_PRINTED}>
                not printed: model reading
              </div>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}

/** The cited part of a page, with the cited lines marked (the page as the Lens shows it; boxes in its shown frame). */
export function RefCrop({ refs, documentId, label }: { refs: Ref[]; documentId: string | null; label?: string }) {
  const head = refs.find((r) => r.page);
  const docId = head?.document_id || documentId || "";
  const doc = useQuery({ queryKey: ["doc", docId], queryFn: () => api.get<DocDetail>(`/api/documents/${docId}`), enabled: !!docId, staleTime: 5 * 60_000 });
  const pg = doc.data?.page_list.find((p) => p.number === head?.page);
  const box = useMemo(() => {
    if (!pg || !head) return null;
    const here = refs.filter((r) => (r.document_id || documentId) === docId && r.page === head.page);
    const ids = new Set(here.flatMap((r) => r.lines ?? []));
    const bs = pg.lines.filter((l) => ids.has(l.id)).map((l) => l.bbox);
    return bs.length ? union(bs) : (here.find((r) => r.bbox)?.bbox ?? null);
  }, [pg, head, refs, documentId, docId]);
  if (!head || !docId) return null;
  if (doc.isPending) return <Skeleton className="aspect-[12/5] w-full rounded-xl" />;
  if (!pg) return null;
  return <EvidenceCrop src={pg.image} box={box} alt={`${label ?? "Source"}, page ${head.page}`} label={`Page ${head.page}`} pad={0.6} />;
}

function Cell({ label, value, printed, strong }: { label: string; value: string; printed?: boolean | null; strong?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className="text-[11px] text-fg-3">{label}</dt>
      <dd className={cx("num text-[14px] whitespace-nowrap", strong ? "font-semibold text-fg" : "text-fg")}>{value}</dd>
      <dd className="min-h-4">
        <PrintedMark printed={printed} compact />
      </dd>
    </div>
  );
}

function LineCard({ l }: { l: CmpLineT }) {
  return (
    <div className="space-y-2.5">
      <RefCrop refs={l.refs} documentId={l.document_id} label={l.name} />
      <div>
        <div className="text-[13.5px] leading-snug font-medium text-pretty text-fg">{l.name}</div>
        {l.room && <div className="text-[12px] text-fg-3">{l.room}</div>}
      </div>
      <dl className="grid grid-cols-3 gap-2">
        <Cell label="Qty" value={l.qty === null ? "—" : `${qty(l.qty)} ${l.unit ?? ""}`.trim()} printed={l.printed.qty} />
        <Cell label="Unit price" value={money(l.unit_price, true)} printed={l.printed.unit_price} />
        <Cell label="Total" value={money(l.total, true)} printed={l.printed.total} strong />
      </dl>
    </div>
  );
}

/** The estimate lines nearest a charge that matches none: pick one to see it on its page. */
function Closest({ lines, label }: { lines: CmpLineT[]; label: string }) {
  const [pick, setPick] = useState(0);
  if (!lines.length) return <p className="text-[13px] text-fg-2">No line of {label} shares a word with this charge.</p>;
  const cur = lines[Math.min(pick, lines.length - 1)];
  return (
    <div className="space-y-3">
      <div className="text-[12px] font-medium text-fg-2">Nearest lines in {label}, by words in common</div>
      <ul className="space-y-1.5">
        {lines.map((l, i) => (
          <li key={l.output_id}>
            <button
              type="button"
              aria-pressed={i === pick}
              onClick={() => setPick(i)}
              className={cx(
                "press flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] ring-1 transition-colors",
                i === pick ? "bg-surface text-fg ring-[color-mix(in_oklab,var(--ac)_40%,transparent)]" : "text-fg-2 ring-line hover:bg-surface",
              )}
            >
              <span className="min-w-0 flex-1 truncate">{l.name}</span>
              <span className="num shrink-0 text-[11.5px] text-fg-3">{Math.round((l.score ?? 0) * 100)}% words</span>
              <span className="num shrink-0 text-[12.5px]">{money(l.total, true)}</span>
            </button>
          </li>
        ))}
      </ul>
      <LineCard l={cur} />
    </div>
  );
}

function SidePanel({ side, tone, closest }: { side: CmpSideT; tone: "left" | "right"; closest?: CmpLineT[] }) {
  const show = useEvidence();
  const [all, setAll] = useState(false);
  const lines = all ? side.lines : side.lines.slice(0, 3);
  const refs = side.refs.length ? side.refs : side.lines.flatMap((l) => l.refs);
  return (
    <section aria-label={`${side.role}: ${side.label}`} className="flex min-w-0 flex-col gap-3.5 rounded-2xl bg-surface-2 p-3.5 ring-1 ring-line sm:p-4">
      <header className="flex flex-wrap items-center gap-2">
        <span
          className={cx(
            "rounded-md px-1.5 py-0.5 text-[10.5px] font-semibold tracking-[0.06em] uppercase",
            tone === "left" ? "bg-warn-soft text-warn" : "bg-accent-soft text-accent",
          )}
        >
          {side.role}
        </span>
        <span className="min-w-0 truncate text-[13.5px] font-medium text-fg">{side.label}</span>
        {refs.length > 0 && (
          <button
            type="button"
            onClick={() => show({ refs, documentId: side.document_id, title: side.label })}
            className="press ml-auto inline-flex items-center gap-1 rounded-md bg-surface px-2 py-1 text-[12px] font-medium text-accent shadow-[0_0_0_1px_var(--bd2)] hover:bg-accent-soft"
          >
            <FileSearch className="size-3.5" aria-hidden /> Open page
          </button>
        )}
      </header>
      {lines.map((l) => (
        <LineCard key={l.output_id} l={l} />
      ))}
      {side.lines.length > 3 && !all && (
        <button type="button" className="link self-start text-[12.5px]" onClick={() => setAll(true)}>
          Show the other {plural(side.lines.length - 3, "line")}
        </button>
      )}
      {!side.lines.length && side.values.length > 0 && <RefCrop refs={side.refs} documentId={side.document_id} label={side.label} />}
      {side.values.length > 0 && (
        <dl className="divide-y divide-line rounded-xl bg-surface ring-1 ring-line">
          {side.values.map((x) => (
            <div key={x.label} className="flex items-center gap-3 px-3 py-2">
              <dt className="w-28 shrink-0 text-[12px] text-fg-3">{x.label}</dt>
              <dd className={cx("min-w-0 flex-1 truncate text-[13.5px] text-fg", x.money && "num font-medium")}>{x.value ? (x.money ? money(x.value, true) : x.value) : "—"}</dd>
              <dd>
                <PrintedMark printed={x.printed} compact />
              </dd>
            </div>
          ))}
        </dl>
      )}
      {side.note && <p className="text-[13px] text-pretty text-fg-2">{side.note}</p>}
      {closest && <Closest lines={closest} label={side.label} />}
    </section>
  );
}

/** The side-by-side drawer of one leakage flag, with the decision under it. */
export function CompareDrawer({ f, claimId, canAct, onClose }: { f: FinFlagT | null; claimId: string; canAct: boolean; onClose: () => void }) {
  // keep the flag while the drawer slides out
  const [last, setLast] = useState<FinFlagT | null>(f);
  useEffect(() => {
    if (f) setLast(f);
  }, [f]);
  const x = f ?? last;
  const cmp = x?.compare;
  const fd = x?.finding;
  const group = x?.group && x.group.lines > 1 ? x.group : null;
  return (
    <Drawer
      open={!!f}
      onClose={onClose}
      width="max-w-6xl"
      title={
        x ? (
          <span className="flex flex-wrap items-center gap-2">
            {x.category === "total" ? (
              <span className="chip gap-1.5">
                <Sigma className="size-3" aria-hidden /> Total mismatch
              </span>
            ) : (
              <FlagChip category={x.category} />
            )}
            <span className="text-pretty">{x.title}</span>
          </span>
        ) : (
          ""
        )
      }
      subtitle={
        x ? (
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            {x.invoice && <span className="mono-id">{x.invoice}</span>}
            {x.category !== "total" && (
              <span>
                · Potential leakage <span className="num font-medium text-fg">{money(x.amount, true)}</span>
              </span>
            )}
            {x.amount_printed === false && <PrintedMark printed={false} />}
          </span>
        ) : undefined
      }
      footer={
        x && (
          <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
            <div className="min-w-0 text-[12.5px] text-pretty text-fg-3">
              {group
                ? `One decision covers the ${group.lines} charges on ${x.invoice ?? "this invoice"} that match no estimate line (${money(group.amount, true)}).`
                : "Potential leakage is not savings until a reviewer confirms it."}
            </div>
            {fd && canAct ? (
              <div className="-mt-2.5">
                <FindingActions f={fd} claimId={claimId} />
              </div>
            ) : fd && !isOpenFinding(fd.status) ? (
              <Pill status={fd.status} />
            ) : null}
          </div>
        )
      }
    >
      {x && cmp ? (
        <div className="space-y-5 p-4 sm:p-5">
          <section>
            <h4 className="eyebrow mb-2">How the amount is worked out</h4>
            <Steps steps={cmp.steps} />
            {cmp.same && <p className="mt-2.5 text-[13px] text-fg-2">Both carry {cmp.same}.</p>}
          </section>
          <div className="grid items-start gap-4 md:grid-cols-2">
            <SidePanel side={cmp.left} tone="left" />
            {cmp.right && <SidePanel side={cmp.right} tone="right" closest={cmp.closest} />}
          </div>
        </div>
      ) : x ? (
        <p className="p-5 text-[13px] text-fg-2">{x.detail}</p>
      ) : null}
    </Drawer>
  );
}
