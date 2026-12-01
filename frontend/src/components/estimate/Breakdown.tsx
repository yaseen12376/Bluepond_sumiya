import { useMemo, useState, type ReactNode } from "react";
import { ChevronDown, CircleCheck, Hourglass, TriangleAlert } from "lucide-react";
import { andList, money, plural } from "../../format";
import type { ScopeWaitsT } from "../../types";
import type { BreakdownT, BreakRoomT, EstLineT, ProofT, SetAsideT } from "../../types/estimate";
import { ProofChip, SourceButton } from "../Evidence";
import { Amt } from "../finance";
import { vars } from "../motion";
import { cx } from "../ui";
import { LineActions } from "./ActionPanel";
import type { EstDraftApi } from "./draft";
import { itemName, lineNo, lineTitle } from "./names";

/* lines-v1 (30 Nov 2026): the estimate page leads with its total and the proof that its lines add up to it, then lists
 * only what needs a person, then shows where the money is, by area and room as the estimate prints them. */

const qty = (v: string | null) => (v === null ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }));

const KIND: Record<string, [string, string]> = {
  recap: ["recap row", "recap rows"],
  total: ["room or area total", "room and area totals"],
  summary: ["summary line (O&P, tax, RCV)", "summary lines (O&P, tax, RCV)"],
  measure: ["room measurement block", "room measurement blocks"],
  sketch: ["sketch label", "sketch labels"],
  zero: ["line at $0.00", "lines at $0.00"],
  blank: ["row with no amount", "rows with no amount"],
  fragment: ["row with neither a line number nor a description", "rows with neither a line number nor a description"],
  extra: ["row without a line number", "rows without a line number"],
};

/** The proof under the totals: the lines add up to one of the estimate's printed totals (and which), and the rows that
 * are not line items, counted but kept out of the lists. */
export function ProofLine({ proof, setAside, waits }: { proof: ProofT | null | undefined; setAside: SetAsideT[] | undefined; waits?: ScopeWaitsT | null }) {
  if (!proof && !setAside?.length && !waits) return null;
  const ok = proof?.ok;
  const aside = (setAside ?? []).filter((s) => s.rows > 0);
  return (
    <div className="card reveal flex flex-wrap items-start gap-x-3 gap-y-2 px-5 py-3.5 sm:px-6">
      <span
        aria-hidden
        className={cx(
          "mt-px grid size-6 shrink-0 place-items-center rounded-full",
          ok ? "bg-ok-soft text-ok" : ok === false ? "bg-warn-soft text-warn" : "bg-surface-3 text-fg-3",
        )}
      >
        {ok === false ? <TriangleAlert className="size-3.5" /> : <CircleCheck className="size-3.5" />}
      </span>
      <div className="min-w-0 flex-1 basis-[280px]">
        {proof && (
          <p className="text-[14px] leading-snug text-pretty text-fg">
            {ok ? (
              <>
                The <b className="font-semibold">{plural(proof.lines, "line")}</b> add up to {proof.basis}: <span className="num font-semibold">{money(proof.sum, true)}</span>{" "}
                <span className="text-fg-2">against</span> <span className="num font-semibold">{money(proof.printed, true)}</span> <span className="text-fg-2">printed.</span>
              </>
            ) : ok === false ? (
              <>
                The {plural(proof.lines, "line")} add up to <span className="num font-semibold">{money(proof.sum, true)}</span>, {proof.share}% of {proof.basis} (
                <span className="num">{money(proof.printed, true)}</span>): <span className="num font-semibold text-warn">{money(proof.difference, true)}</span> apart. A line may be
                missing or misread.
              </>
            ) : (
              <>
                The {plural(proof.lines, "line")} add up to <span className="num font-semibold">{money(proof.sum, true)}</span>. No printed total was read to check them against.
              </>
            )}
          </p>
        )}
        {aside.length > 0 && (
          <p className="mt-1 text-[12.5px] text-pretty text-fg-3" title={aside.map((s) => `${s.rows} ${s.label}`).join("; ")}>
            Not counted as lines: {andList(aside.map((s) => `${s.rows} ${(KIND[s.kind] ?? [s.label, s.label])[s.rows === 1 ? 0 : 1]}`))}. They stay on the document.
          </p>
        )}
        {/* no damage item in the file: one note instead of a "not in the inventory" flag on every line (30 Nov) */}
        {waits && (
          <p className="mt-1.5 flex items-start gap-1.5 text-[12.5px] text-pretty text-fg-2">
            <Hourglass className="mt-[3px] size-3 shrink-0 text-fg-3" aria-hidden />
            <span>
              <span className="font-medium text-fg">{waits.title}.</span> {waits.detail}
            </span>
          </p>
        )}
      </div>
      {proof && proof.refs.length > 0 && (
        <ProofChip refs={proof.refs} title={`The estimate's printed total (${(proof.basis ?? "").replace(/^the /, "")})`} value={money(proof.printed, true)} />
      )}
    </div>
  );
}

/* ---------- "Needs you": one group per kind ---------- */

/** One kind of open item in "Needs you": its count and money in the header, its items under it. */
export function NeedGroup({
  label,
  count,
  amount,
  note,
  color,
  initiallyOpen,
  i = 0,
  children,
}: {
  label: ReactNode;
  count: string;
  amount?: string | null;
  note?: ReactNode;
  color: string;
  initiallyOpen: boolean;
  i?: number;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(initiallyOpen);
  return (
    <div className="reveal" style={vars({ "--i": Math.min(i, 8) })}>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((x) => !x)}
        className="flex w-full flex-wrap items-center gap-x-2.5 gap-y-1 px-5 py-3 text-left transition-colors hover:bg-surface-2 sm:px-6"
      >
        <span aria-hidden className="size-2 shrink-0 rounded-[2px]" style={{ background: color }} />
        <span className="text-[14px] font-medium text-fg">{label}</span>
        <span className="num text-[12.5px] text-fg-3">{count}</span>
        {note}
        <span className="ml-auto flex items-center gap-2">
          {amount && Number(amount) !== 0 && <span className="num text-[15px] font-semibold text-fg">{money(amount, true)}</span>}
          <ChevronDown className={cx("size-4 text-fg-3 transition-transform duration-200", open && "rotate-180")} aria-hidden />
        </span>
      </button>
      {open && <div className="anim-fade border-t border-line [&>ul]:divide-y [&>ul]:divide-line">{children}</div>}
    </div>
  );
}

/** Why the reading of a line is not sure, in words. */
export function unsureWhy(l: EstLineT): string[] {
  const why: string[] = [];
  if (l.arith_ok === false) why.push("quantity × unit price does not give the total");
  const p = l.printed ?? {};
  const missing = (["qty", "unit_price", "total"] as const).filter((k) => p[k] === false).map((k) => ({ qty: "quantity", unit_price: "unit price", total: "total" })[k]);
  if (missing.length) why.push(`the ${andList(missing)} ${missing.length > 1 ? "are" : "is"} not printed where the line points`);
  if (!why.length && l.needs_review) why.push("the reader was not sure of this row");
  return why;
}

export const isUnsure = (l: EstLineT) => !l.excluded && unsureWhy(l).length > 0;

const SHOW = 8;

/** The lines whose reading is not sure: the only lines a person needs to look at when the total is proven. */
export function UnsureLines({
  lines,
  canEdit,
  draft,
  onEdit,
}: {
  lines: EstLineT[];
  canEdit: boolean;
  draft: EstDraftApi;
  onEdit: (l: EstLineT) => void;
}) {
  const [all, setAll] = useState(false);
  const shown = all ? lines : lines.slice(0, SHOW);
  return (
    <>
      <ul>
        {shown.map((l) => (
          <li key={l.output_id} className="flex flex-wrap items-start gap-x-4 gap-y-2 px-5 py-3 sm:px-6">
            <span className="mono-id mt-0.5 rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">{lineNo(l)}</span>
            <div className="min-w-0 flex-1 basis-[240px]">
              <div className="text-[13.5px] leading-snug font-medium text-fg">{itemName(l)}</div>
              <div className="mt-0.5 text-[12.5px] text-fg-2">
                Read as <span className="num">{qty(l.qty)} {l.unit ?? ""}</span> × <span className="num">{money(l.unit_price, true)}</span> ={" "}
                <span className="num font-medium text-fg">{money(l.total, true)}</span>
                {l.room ? <span className="text-fg-3"> · {l.room}</span> : null}
              </div>
              <div className="mt-0.5 text-[12px] text-warn">{unsureWhy(l).join("; ")}</div>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <LineActions line={draft.view(l)} canEdit={canEdit} draft={draft} onEdit={onEdit} />
            </div>
          </li>
        ))}
      </ul>
      {lines.length > SHOW && (
        <div className="border-t border-line px-5 py-2.5 sm:px-6">
          <button type="button" className="link text-[12.5px]" onClick={() => setAll((x) => !x)}>
            {all ? "Show fewer" : `Show all ${lines.length}`}
          </button>
        </div>
      )}
    </>
  );
}

/* ---------- where the money is: by area and room ---------- */

function Share({ v }: { v: number | null }) {
  return (
    <span className="hidden w-20 shrink-0 items-center gap-2 sm:flex" aria-hidden>
      <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-3">
        <span className="block h-full rounded-full bg-accent/70" style={{ width: `${Math.max(2, Math.min(100, v ?? 0))}%` }} />
      </span>
    </span>
  );
}

function Check({ r }: { r: BreakRoomT }) {
  if (r.ok === true)
    return (
      <span className="inline-flex w-[4.5rem] shrink-0 items-center justify-end gap-1 text-[11.5px] whitespace-nowrap text-ok max-sm:w-5" title={`Its lines add up to the ${money(r.printed, true)} it prints`}>
        <CircleCheck className="size-3.5" aria-hidden /> <span className="max-sm:sr-only">adds up</span>
      </span>
    );
  if (r.ok === false)
    return (
      <span className="inline-flex shrink-0 items-center justify-end gap-1 text-[11.5px] whitespace-nowrap text-warn" title="Its lines do not add up to the total it prints">
        <TriangleAlert className="size-3.5" aria-hidden /> prints {money(r.printed, true)}
      </span>
    );
  return <span className="w-[4.5rem] shrink-0 max-sm:w-5" aria-hidden />;
}

function LineRow({ l }: { l: EstLineT }) {
  // a reading in doubt is marked where it sits too, with its reason ("Readings to check" lists it for a decision)
  const why = l.excluded ? [] : unsureWhy(l);
  return (
    <li className="flex items-center gap-2 py-1.5 pr-4 pl-9 text-[13px] sm:gap-3 sm:pr-6 sm:pl-[60px]">
      <span className="mono-id shrink-0 rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">{lineNo(l)}</span>
      {/* a phone wraps the name to two lines rather than cutting it to a word */}
      <span className={cx("min-w-0 flex-1 max-sm:line-clamp-2 sm:truncate", l.excluded ? "text-fg-3 line-through" : "text-fg")} title={l.description ?? undefined}>
        {itemName(l)}
      </span>
      {why.length > 0 && (
        <span className="inline-flex shrink-0 items-center gap-1 text-[11.5px] text-warn" title={`Check this reading: ${why.join("; ")}`}>
          <TriangleAlert className="size-3.5" aria-hidden />
          <span className="max-sm:sr-only">check</span>
        </span>
      )}
      <span className="num shrink-0 text-[12px] text-fg-3 max-md:hidden">
        {qty(l.qty)} {l.unit ?? ""} × {money(l.unit_price, true)}
      </span>
      <Amt v={l.total} className="w-[4.5rem] shrink-0 text-right sm:w-24" />
      <SourceButton refs={l.refs} documentId={l.document_id} title={lineTitle(l)} value={money(l.total, true)} className="shrink-0" />
    </li>
  );
}

function RoomRow({ r, byId, nested }: { r: BreakRoomT; byId: Map<string, EstLineT>; nested: boolean }) {
  const [open, setOpen] = useState(false);
  const lines = r.lines.map((id) => byId.get(id)).filter((l): l is EstLineT => !!l);
  return (
    <li>
      <div className={cx("flex items-center gap-3 py-2 pr-5 sm:pr-6", nested ? "pl-9 sm:pl-10" : "pl-5 sm:pl-6")}>
        <button type="button" aria-expanded={open} onClick={() => setOpen((x) => !x)} className="flex min-w-0 flex-1 items-center gap-2 text-left">
          <ChevronDown className={cx("size-3.5 shrink-0 text-fg-3 transition-transform duration-200", !open && "-rotate-90")} aria-hidden />
          <span className={cx("min-w-0 truncate text-[13.5px]", r.name ? "text-fg" : "text-fg-2 italic")}>{r.name ?? "Not under a room total"}</span>
          <span className="num shrink-0 text-[12px] text-fg-3">{plural(lines.length, "line")}</span>
        </button>
        <Share v={r.share} />
        <span className="num w-12 shrink-0 text-right text-[12px] text-fg-3 max-sm:hidden">{r.share !== null ? `${r.share}%` : ""}</span>
        <Amt v={r.total} strong className="w-24 shrink-0 text-right" />
        <Check r={r} />
        <span className="w-12 shrink-0 text-right max-sm:hidden">{r.ref && <ProofChip refs={[r.ref]} title={`${r.name ?? "Room"}: its printed totals line`} value={money(r.printed, true)} />}</span>
      </div>
      {open && (
        <ul className="anim-fade divide-y divide-line/60 border-t border-line/60 bg-surface-2/50">
          {lines.map((l) => (
            <LineRow key={l.output_id} l={l} />
          ))}
        </ul>
      )}
    </li>
  );
}

function AreaRow({ a, byId, initiallyOpen }: { a: BreakdownT["areas"][number]; byId: Map<string, EstLineT>; initiallyOpen: boolean }) {
  const [open, setOpen] = useState(initiallyOpen);
  const okRooms = a.rooms.filter((r) => r.ok === true).length;
  const checked = a.rooms.filter((r) => r.ok !== null).length;
  return (
    <li>
      <div className="flex items-center gap-3 py-2.5 pr-5 pl-5 sm:pr-6 sm:pl-6">
        <button type="button" aria-expanded={open} onClick={() => setOpen((x) => !x)} className="flex min-w-0 flex-1 items-center gap-2 text-left">
          <ChevronDown className={cx("size-4 shrink-0 text-fg-3 transition-transform duration-200", !open && "-rotate-90")} aria-hidden />
          <span className={cx("min-w-0 truncate text-[14px] font-medium", a.name ? "text-fg" : "text-fg-2 italic")}>{a.name ?? "Not under an area total"}</span>
          <span className="num shrink-0 text-[12px] text-fg-3">
            {plural(a.rooms.length, "room")}
            {checked > 0 && okRooms < checked ? ` · ${okRooms} of ${checked} add up` : ""}
          </span>
        </button>
        <Share v={a.share} />
        <span className="num w-12 shrink-0 text-right text-[12px] text-fg-3 max-sm:hidden">{a.share !== null ? `${a.share}%` : ""}</span>
        <Amt v={a.total} strong className="w-24 shrink-0 text-right" />
        <Check r={a} />
        <span className="w-12 shrink-0 text-right max-sm:hidden">{a.ref && <ProofChip refs={[a.ref]} title={`${a.name ?? "Area"}: its printed total`} value={money(a.printed, true)} />}</span>
      </div>
      {open && (
        <ul className="anim-fade divide-y divide-line/60 border-t border-line/60">
          {a.rooms.map((r, i) => (
            <RoomRow key={`${r.name}-${i}`} r={r} byId={byId} nested />
          ))}
        </ul>
      )}
    </li>
  );
}

/** Where the money is: the estimate by area and room, each room checked against the total it prints, each opening to its
 * lines. Rooms and areas keep the estimate's own order. */
export function Breakdown({ b, lines }: { b: BreakdownT; lines: EstLineT[] }) {
  const byId = useMemo(() => new Map(lines.map((l) => [l.output_id, l])), [lines]);
  const rooms = b.areas.flatMap((a) => a.rooms);
  const checked = rooms.filter((r) => r.ok !== null);
  const okN = checked.filter((r) => r.ok).length;
  const flat = b.areas.length === 1 && !b.areas[0].name;
  return (
    <section aria-labelledby="where-money" className="card reveal overflow-hidden">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-5 py-3 sm:px-6">
        <h3 id="where-money" className="text-[14px] font-semibold text-fg">
          Where the money is
        </h3>
        <span className="num text-[12.5px] text-fg-3">{flat ? plural(rooms.length, "room") : `${plural(b.areas.length, "area")} · ${plural(rooms.length, "room")}`}</span>
        {checked.length > 0 && (
          <span className={cx("ml-auto inline-flex items-center gap-1 text-[12.5px]", okN === checked.length ? "text-ok" : "text-warn")}>
            {okN === checked.length ? <CircleCheck className="size-3.5" aria-hidden /> : <TriangleAlert className="size-3.5" aria-hidden />}
            {okN === checked.length ? `Every room adds up to the total it prints` : `${okN} of ${checked.length} rooms add up to the total they print`}
          </span>
        )}
      </header>
      <ul className="divide-y divide-line">
        {flat
          ? b.areas[0].rooms.map((r, i) => <RoomRow key={`${r.name}-${i}`} r={r} byId={byId} nested={false} />)
          : b.areas.map((a, i) => <AreaRow key={`${a.name}-${i}`} a={a} byId={byId} initiallyOpen={b.areas.length <= 2} />)}
      </ul>
      <p className="border-t border-line px-5 py-2.5 text-[12px] text-pretty text-fg-3 sm:px-6">
        {b.basis === "printed"
          ? "Areas and rooms as the estimate prints them. Each room is checked against its own “Totals” line; open one to see its lines."
          : "Rooms from the room named on each line. The estimate prints no room totals to check them against."}
      </p>
    </section>
  );
}
