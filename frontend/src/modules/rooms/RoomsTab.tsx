/* rooms-v1 (2 Dec 2026): Estimate > Rooms. The estimate and the adjuster report are each read on their own (the lines,
 * the report's words, later each one's photos), then lined up room by room, and rules compare them item by item
 * (backend services/rooms/checks.py: D1 scope, D2 count, D3 overlap, D4 paint, D5 not described). A person decides each
 * flag here or in the review list.
 *
 * Laid out as previewed and approved on 2 Dec: rooms that need you first, then rooms to pair, rooms another check already
 * raises, then decided and checked rooms; rooms the adjuster report does not describe stay folded. Each flag puts the
 * estimate line and the report's words side by side, the advice under them and the full reasoning folded.
 *
 * An amount is at stake, never a saving (the user's choice, 2 Dec): Accept deducts nothing, and Accept and deduct takes
 * only an amount the reviewer types (review.tsx DispositionDialog; api/claims.py checks it again). */
import { useMemo, useState } from "react";
import { ArrowRight, Ban, Check, CircleHelp, Flag, House, Info, Link2, RotateCcw, Scale, Unlink } from "lucide-react";
import { useDisposition } from "../../hooks";
import { money, plural, titleCase } from "../../format";
import { usePairRooms, useRooms } from "./queries";
import type { RoomCardT, RoomCellT, RoomFlagT, RoomLineT, RoomPairT, RoomPhotoNoteT, RoomStatementT, RoomsViewT, RoomVerdict } from "./types";
import { Side } from "../../components/Discrepancy";
import { ProofChip } from "../../components/Evidence";
import { DispositionDialog, quoted, type DispStatus } from "../../components/review";
import { btnClass, Button, cx, Disclosure, Empty, ErrorBox, Menu, Pill, ReasonModal, Skeleton, Stat, type Tone } from "../../components/ui";

type OpenTab = (tab: "duplicates" | "rules") => void;

const STATE_TONE: Record<RoomCardT["state"], Tone> = {
  open: "amber",
  pair: "blue",
  elsewhere: "slate",
  decided: "green",
  checked: "green",
  not_described: "slate",
};
const VERDICT_TONE: Record<RoomVerdict, Tone> = {
  additional_scope: "orange",
  count_differs: "orange",
  overlap: "orange",
  paint_vs_damage: "orange",
  consistent: "green",
  cannot_tell: "slate",
};
// the existing rule that raises an item instead of a room flag (rooms/checks.py BY_WHY): where to open it
const BY_TAB: Record<string, { tab: "duplicates" | "rules"; label: string }> = {
  "EST.duplicate": { tab: "duplicates", label: "Open in Duplicates" },
  "EST.X01": { tab: "rules", label: "Open in Rule results" },
};

const itemLabel = (k: string | null | undefined) => titleCase((k ?? "").replace(/_/g, " ").trim() || "Item");
const lineLabel = (l: RoomLineT) => (l.code ? `Line ${l.code}` : l.row !== null ? `Row ${l.row}` : `Line ${l.i + 1}`);

export function RoomsTab({ claimId, canAct, onOpenTab }: { claimId: string; canAct: boolean; onOpenTab?: OpenTab }) {
  const q = useRooms(claimId);
  if (q.isPending)
    return (
      <div className="space-y-3 p-4 sm:p-5">
        <div className="grid gap-3 sm:grid-cols-3">
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
        </div>
        <Skeleton className="h-44" />
        <Skeleton className="h-12" />
      </div>
    );
  if (q.error || !q.data)
    return (
      <div className="p-4">
        <ErrorBox error={q.error} />
      </div>
    );
  const v = q.data;
  if (!v.enabled)
    return (
      <Empty icon={<House />} title="Room-by-room checks are off">
        When they are switched on, the estimate and the adjuster report are compared room by room here.
      </Empty>
    );
  if (!v.stats.has_report)
    return (
      <Empty icon={<House />} title="No adjuster report to compare with yet">
        When the adjuster report is uploaded and read, each of its rooms is lined up with the estimate&apos;s, item by item.
      </Empty>
    );
  if (!v.rooms.length)
    return (
      <Empty icon={<House />} title="No rooms to compare">
        The estimate&apos;s lines carry no room headings, so they cannot be lined up with the adjuster report room by room.
      </Empty>
    );
  return <Rooms v={v} claimId={claimId} canAct={canAct} onOpenTab={onOpenTab} />;
}

function Rooms({ v, claimId, canAct, onOpenTab }: { v: RoomsViewT; claimId: string; canAct: boolean; onOpenTab?: OpenTab }) {
  const s = v.stats;
  const open = s.open_flags ?? 0;
  const lines = useMemo(() => new Map(v.lines.map((l) => [l.i, l])), [v.lines]);
  const statements = useMemo(() => new Map(v.statements.map((x) => [x.i, x])), [v.statements]);
  const folded = v.rooms.filter((c) => c.state === "not_described");
  const shown = v.rooms.filter((c) => c.state !== "not_described");
  const flaggedRooms = shown.filter((c) => c.state === "open").length;
  return (
    <div className="space-y-4 p-4 sm:p-5">
      <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">
        The estimate and the adjuster report were read apart, then lined up room by room.{" "}
        {open > 0
          ? `${plural(open, "flag")} in ${plural(flaggedRooms, "room")} ${open === 1 ? "needs" : "need"} you. A flag's amount is what is at stake, not a saving.`
          : "Nothing here needs you."}
      </p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat
          icon={<House />}
          tone="blue"
          label="Rooms checked"
          value={`${s.matched ?? 0} of ${s.rooms ?? v.rooms.length}`}
          hint={v.report_only.length ? `${plural(v.report_only.length, "report room")} not paired` : undefined}
        />
        <Stat icon={<Flag />} tone={open ? "amber" : "green"} label="Need you" value={plural(open, "flag")} />
        <Stat icon={<Scale />} tone="slate" label="At stake, not savings" value={money(s.at_stake ?? "0", true)} hint="Deducted only as an amount you type" />
      </div>
      <ul className="space-y-2.5">
        {shown.map((c) => (
          <li key={c.id}>
            <RoomCard c={c} lines={lines} statements={statements} claimId={claimId} canAct={canAct} onOpenTab={onOpenTab} photos={v.photos} />
          </li>
        ))}
      </ul>
      {folded.length > 0 && (
        <Disclosure title="Not in the adjuster report" summary={plural(folded.length, "room")} bodyClassName="space-y-3">
          <p className="max-w-[80ch] text-[13px] text-pretty text-fg-2">
            The adjuster report does not describe {folded.length === 1 ? "this room" : "these rooms"}, so {folded.length === 1 ? "its" : "their"} lines were not
            compared and raise nothing.
          </p>
          <ul className="space-y-3">
            {folded.map((c) => (
              <li key={c.id}>
                <div className="text-[13.5px] font-medium text-fg">
                  {c.name.label} <span className="font-normal text-fg-3">· {plural(c.lines.length, "line")}</span>
                </div>
                <LineList ids={c.lines} lines={lines} />
              </li>
            ))}
          </ul>
        </Disclosure>
      )}
      {v.report_only.length > 0 && <ReportOnly v={v} statements={statements} claimId={claimId} canAct={canAct} />}
      {v.no_room_lines.length > 0 && (
        <p className="flex items-start gap-1.5 text-[12.5px] text-fg-3">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          {plural(v.no_room_lines.length, "line")} of the estimate {v.no_room_lines.length === 1 ? "has" : "have"} no room heading, so{" "}
          {v.no_room_lines.length === 1 ? "it was" : "they were"} not compared room by room.
        </p>
      )}
    </div>
  );
}

function RoomCard({
  c,
  lines,
  statements,
  claimId,
  canAct,
  onOpenTab,
  photos,
}: {
  c: RoomCardT;
  lines: Map<number, RoomLineT>;
  statements: Map<number, RoomStatementT>;
  claimId: string;
  canAct: boolean;
  onOpenTab?: OpenTab;
  photos: RoomsViewT["photos"];
}) {
  const openFlags = c.flags.filter((f) => f.open);
  const elsewhere = c.cells.filter((x) => x.checks.some((ch) => ch.by));
  // in a matched room, an item the report never describes has its own reference line below: it is not repeated as
  // "cannot tell" (a check that could not decide)
  const unsure = c.cells.filter(
    (x) =>
      x.verdict === "cannot_tell" &&
      !(c.matched.length > 0 && c.not_described.includes(x.item) && x.checks.every((ch) => ch.code === "ROOM.not_described")),
  );
  const fine = c.cells.filter((x) => x.verdict === "consistent");
  const flags = [...c.flags].sort((a, b) => Number(b.open) - Number(a.open));
  const right = openFlags.length
    ? `${plural(openFlags.length, "flag")} · ${money(c.at_stake, true)} at stake`
    : c.state === "elsewhere"
      ? elsewhere.map((x) => itemLabel(x.name)).join(", ")
      : c.state === "pair"
        ? "Pair to compare"
        : c.flags.length
          ? `${plural(c.flags.length, "flag")} decided`
          : `${plural(c.cells.length, "item")} checked`;
  return (
    <Disclosure
      defaultOpen={c.state === "open" || c.state === "pair"}
      title={c.name.label}
      summary={<Pill tone={STATE_TONE[c.state]}>{c.state_label}</Pill>}
      right={<span className="text-[12.5px] text-fg-3 max-sm:hidden">{right}</span>}
      bodyClassName="space-y-3"
    >
      <p className="text-[12.5px] text-fg-3 sm:hidden">{right}</p>
      {c.state === "pair" && <PairPrompt c={c} claimId={claimId} canAct={canAct} />}
      {flags.length > 0 && (
        <ul className="space-y-3">
          {flags.map((f) => (
            <li key={f.key}>
              <FlagCard f={f} c={c} claimId={claimId} canAct={canAct} />
            </li>
          ))}
        </ul>
      )}
      {elsewhere.map((x) => (
        <Elsewhere key={x.item} x={x} onOpenTab={onOpenTab} />
      ))}
      {unsure.length > 0 && (
        <div className="flex items-start gap-1.5 text-[12.5px] text-pretty text-fg-3">
          <CircleHelp className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <p>
            Cannot tell from the documents:{" "}
            {unsure.map((x, i) => (
              <span key={x.item}>
                {i > 0 && "; "}
                <span className="font-medium text-fg-2">{itemLabel(x.name)}</span>
                {x.why ? ` (${x.why.charAt(0).toLowerCase()}${x.why.slice(1)})` : ""}
              </span>
            ))}
            . Never a flag.
          </p>
        </div>
      )}
      {c.notes.map((n) => (
        <p key={n} className="flex items-start gap-1.5 text-[12.5px] text-pretty text-fg-3">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          {n}
        </p>
      ))}
      {c.matched.length > 0 && c.not_described.length > 0 && (
        <p className="flex items-start gap-1.5 text-[12.5px] text-pretty text-fg-3">
          <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          The adjuster report does not mention {c.not_described.map((k) => itemLabel(k).toLowerCase()).join(", ")} in this room. For your reference only.
        </p>
      )}
      <Disclosure plain title="What each document says about this room" summary={fine.length ? `${plural(fine.length, "item")} consistent` : undefined}>
        <Reads c={c} fine={fine} lines={lines} statements={statements} claimId={claimId} canAct={canAct} photos={photos} />
      </Disclosure>
    </Disclosure>
  );
}

/** One room flag: the two sides, the advice, the reasoning folded, and the decision. */
function FlagCard({ f, c, claimId, canAct }: { f: RoomFlagT; c: RoomCardT; claimId: string; canAct: boolean }) {
  const cell = c.cells.find((x) => x.checks.some((ch) => ch.key === f.key));
  const cmp = f.data.compare;
  // the local AI's wording once it passed its checks against this flag's facts; else the rule's own template
  const advice = f.check_line?.text ?? f.data.check;
  return (
    <article className={cx("rounded-xl p-3.5 ring-1 ring-line sm:p-4", f.open ? "bg-surface" : "bg-surface-2")}>
      <header className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <h4 className="text-[14px] font-semibold text-fg">{itemLabel(cell?.name ?? f.item)}</h4>
        <Pill tone={f.open ? VERDICT_TONE[cell?.verdict ?? "additional_scope"] : "slate"}>{f.data.verdict_label ?? cell?.verdict_label ?? "Flag"}</Pill>
        {f.amount && (
          <span className="num ml-auto text-[13.5px] font-medium text-fg">
            {money(f.amount, true)} <span className="text-[11.5px] font-normal text-fg-3">at stake</span>
          </span>
        )}
      </header>
      {cmp ? (
        <div className="mt-3 grid gap-2.5 md:grid-cols-2">
          <Side s={cmp.left} kind={f.data.disc === "photo_text" ? "photo_text" : "text_text"} />
          <Side s={cmp.right} kind={f.data.disc === "photo_text" ? "photo_text" : "text_text"} />
        </div>
      ) : (
        <div className="mt-2 flex flex-wrap items-start gap-x-3 gap-y-1.5">
          <p className="min-w-0 flex-1 basis-[280px] text-[13px] leading-snug text-pretty text-fg-2">{f.detail}</p>
          <ProofChip refs={f.refs} title={f.title} detail={f.detail} className="max-md:hit-44" />
        </div>
      )}
      {advice && (
        <p className="mt-2.5 max-w-[80ch] text-[13px] text-pretty text-fg-2">
          {advice}
          {f.check_line?.source === "ai" && <span className="ml-1.5 text-[11.5px] text-fg-3">· Worded by the local AI from this flag&apos;s facts</span>}
        </p>
      )}
      <Disclosure plain title="How this was checked" className="mt-1">
        <div className="space-y-2 text-[13px] text-pretty text-fg-2">
          <p className="max-w-[80ch]">{f.detail}</p>
          {!!f.data.exceptions_checked?.length && (
            <div>
              <p className="text-[12.5px] text-fg-3">Reasons that would justify the work, looked for in the file:</p>
              <ul className="mt-1 space-y-0.5">
                {f.data.exceptions_checked.map((e) => (
                  <li key={e.exception} className="flex items-start gap-1.5 text-[12.5px]">
                    {e.applies ? <Check className="mt-0.5 size-3.5 shrink-0 text-ok" aria-hidden /> : <Ban className="mt-0.5 size-3.5 shrink-0 text-fg-3" aria-hidden />}
                    <span className={e.applies ? "text-fg" : "text-fg-3"}>
                      {e.why}
                      <span className="sr-only">{e.applies ? ": found" : ": not found"}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </Disclosure>
      <FlagDecision f={f} claimId={claimId} canAct={canAct} />
    </article>
  );
}

/** Accept (one click, deducts nothing), Not an issue (with a reason), or Accept and deduct (a typed amount and how it
 *  was worked out); a decided flag shows who decided it and offers Reopen. */
function FlagDecision({ f, claimId, canAct }: { f: RoomFlagT; claimId: string; canAct: boolean }) {
  const disp = useDisposition(claimId);
  const [mode, setMode] = useState<{ status: DispStatus; deduct?: boolean } | null>(null);
  if (!f.finding_id)
    return <p className="mt-3 text-[12.5px] text-fg-3">Not in the review list yet: the checks run again on this claim shortly.</p>;
  const id = f.finding_id;
  const d = f.disposition;
  const deducted = f.status === "accepted" && d?.treatment === "adjust" && d.amount;
  return (
    <div className="mt-3 flex flex-wrap items-center gap-1.5">
      {f.open ? (
        canAct ? (
          <>
            <Button
              size="sm"
              variant="secondary"
              loading={disp.isPending}
              onClick={() => disp.mutate({ id, status: "accepted", prev: f.status ?? undefined, label: f.title })}
            >
              <Check className="size-3.5 text-ok" aria-hidden /> Accept
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setMode({ status: "rejected" })}>
              <Ban className="size-3.5" aria-hidden /> Not an issue
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setMode({ status: "accepted", deduct: true })}>
              <Scale className="size-3.5" aria-hidden /> Accept and deduct…
            </Button>
          </>
        ) : (
          <p className="text-[12.5px] text-fg-3">Open. A reviewer of the estimate decides it.</p>
        )
      ) : (
        <>
          {deducted ? <Pill tone="green">Deducts {money(d.amount, true)}</Pill> : <Pill status={f.status} />}
          {d?.by && (
            <span className="text-[12.5px] text-pretty text-fg-3">
              {d.by}
              {quoted(d.reason)}
            </span>
          )}
          {canAct && (
            <Button size="sm" variant="ghost" onClick={() => setMode({ status: "open" })}>
              <RotateCcw className="size-3.5" aria-hidden /> Reopen
            </Button>
          )}
        </>
      )}
      <DispositionDialog
        claimId={claimId}
        finding={{ id, title: f.title, amount: f.amount, category: "room", code: f.code, status: f.status }}
        status={mode?.status ?? null}
        deduct={mode?.deduct}
        onClose={() => setMode(null)}
      />
    </div>
  );
}

/** An item another rule already raises (EST.duplicate, EST.X01, a photo prompt): said once, where that rule lives. */
function Elsewhere({ x, onOpenTab }: { x: RoomCellT; onOpenTab?: OpenTab }) {
  const by = x.checks.find((ch) => ch.by)?.by ?? "";
  const go = BY_TAB[by];
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-xl bg-surface-2 px-3.5 py-3 ring-1 ring-line">
      <p className="min-w-0 flex-1 basis-[260px] text-[13px] text-pretty text-fg-2">
        <span className="font-medium text-fg">{itemLabel(x.name)}</span> · {x.checks.find((ch) => ch.by)?.why ?? x.why}
      </p>
      {go && onOpenTab && (
        <Button size="sm" variant="ghost" onClick={() => onOpenTab(go.tab)}>
          {go.label} <ArrowRight className="size-3.5" aria-hidden />
        </Button>
      )}
    </div>
  );
}

/** The four separate reads behind the room: the estimate's lines, the report's words, and (once photos are read room by
 *  room) each document's photos; plus the items the two agree on. */
function Reads({
  c,
  fine,
  lines,
  statements,
  claimId,
  canAct,
  photos,
}: {
  c: RoomCardT;
  fine: RoomCellT[];
  lines: Map<number, RoomLineT>;
  statements: Map<number, RoomStatementT>;
  claimId: string;
  canAct: boolean;
  photos: RoomsViewT["photos"];
}) {
  const said = c.statements.map((i) => statements.get(i)).filter((x): x is RoomStatementT => !!x);
  const byReviewer = c.matched.filter((p) => p.how === "reviewer");
  return (
    <div className="space-y-3.5">
      {fine.length > 0 && (
        <section>
          <h5 className="text-[12px] font-medium tracking-[0.04em] text-fg-3 uppercase">Consistent</h5>
          <ul className="mt-1 space-y-0.5">
            {fine.map((x) => (
              <li key={x.item} className="flex items-start gap-1.5 text-[13px] text-fg-2">
                <Check className="mt-0.5 size-3.5 shrink-0 text-ok" aria-hidden />
                <span>
                  <span className="text-fg">{itemLabel(x.name)}</span>
                  {x.why ? ` · ${x.why}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section>
        <h5 className="text-[12px] font-medium tracking-[0.04em] text-fg-3 uppercase">The estimate&apos;s lines</h5>
        <LineList ids={c.lines} lines={lines} />
      </section>
      <section>
        <h5 className="text-[12px] font-medium tracking-[0.04em] text-fg-3 uppercase">The adjuster report&apos;s words</h5>
        {said.length ? (
          <ul className="mt-1 space-y-2">
            {said.map((x) => (
              <li key={x.i} className="flex flex-wrap items-start gap-x-3 gap-y-1">
                <div className="min-w-0 flex-1 basis-[260px]">
                  <p className="text-[13px] leading-snug text-pretty text-fg">“{x.text.length > 260 ? `${x.text.slice(0, 257).trimEnd()}…` : x.text}”</p>
                  {x.notes.length > 0 && (
                    <p className="mt-0.5 text-[12px] text-fg-3">
                      {x.notes.map((n) => `${itemLabel(n.item)}: ${n.grade ? n.grade.replace(/_/g, " ") : "no grade"}${n.wet ? ", wet" : ""}`).join(" · ")}
                    </p>
                  )}
                </div>
                <ProofChip
                  refs={x.document_id ? [{ document_id: x.document_id, page: x.page ?? 1, bbox: x.bbox }] : []}
                  documentId={x.document_id}
                  title={x.room ?? "Adjuster report"}
                  detail={x.text}
                  className="max-md:hit-44"
                />
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1 text-[13px] text-fg-3">Nothing about this room.</p>
        )}
      </section>
      {photos.state !== "off" && (
        <section>
          <h5 className="text-[12px] font-medium tracking-[0.04em] text-fg-3 uppercase">Photos</h5>
          {!!c.photos?.length && (
            <ul className="mt-1 space-y-2">
              {c.photos.map((n) => (
                <li key={n.document_id} className="flex flex-wrap items-start gap-x-3 gap-y-1">
                  <div className="min-w-0 flex-1 basis-[260px]">
                    <p className="text-[12px] text-fg-3">{photoWhere(n)}</p>
                    <p className="text-[13px] leading-snug text-pretty text-fg">{n.text}</p>
                    {n.conflict && (
                      <p className="mt-0.5 text-[12px] text-pretty text-fg-3">Left out of the checks: the photo looks like a different kind of room than its caption says.</p>
                    )}
                  </div>
                  <ProofChip
                    refs={
                      n.source.parent_id && n.source.page
                        ? [{ document_id: n.source.parent_id, page: n.source.page, bbox: n.source.bbox ?? undefined }]
                        : [{ document_id: n.document_id, page: 1 }]
                    }
                    documentId={n.source.parent_id ?? n.document_id}
                    title={n.source.caption ?? "Photo"}
                    detail={n.text}
                    className="max-md:hit-44"
                  />
                </li>
              ))}
            </ul>
          )}
          <p className="mt-1 text-[12px] text-pretty text-fg-3">
            {photos.read ?? 0} of {(photos.estimate ?? 0) + (photos.report ?? 0)} photos read room by room so far.{" "}
            {photos.paired
              ? "Two photo readers check each photo. Where carpet, flooring, walls or a ceiling is replaced or repainted and the room's photos show little or no damage, it is flagged; anything else a photo seems to show is a note for you."
              : "What a photo seems to show is a note for you, never a flag."}
          </p>
        </section>
      )}
      {byReviewer.map((p) => (
        <Unpair key={p.report} p={p} claimId={claimId} canAct={canAct} />
      ))}
    </div>
  );
}

/** Where a photo comes from, in plain words: its caption, its document and page, and how much of the room it shows. */
function photoWhere(n: RoomPhotoNoteT): string {
  const doc = `${n.side === "estimate" ? "Estimate" : "Adjuster report"}${n.source.page ? `, page ${n.source.page}` : ""}`;
  return [n.source.caption ?? "Photo", doc, n.view_label].filter(Boolean).join(" · ");
}

function LineList({ ids, lines }: { ids: number[]; lines: Map<number, RoomLineT> }) {
  const ls = ids.map((i) => lines.get(i)).filter((x): x is RoomLineT => !!x);
  if (!ls.length) return <p className="mt-1 text-[13px] text-fg-3">No lines.</p>;
  return (
    <ul className="mt-1 divide-y divide-line rounded-xl bg-surface ring-1 ring-line">
      {ls.map((l) => (
        <li key={l.key} className={cx("flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2", l.excluded && "opacity-60")}>
          <span className="w-16 shrink-0 text-[12px] text-fg-3">{lineLabel(l)}</span>
          <span className="min-w-0 flex-1 basis-[200px] truncate text-[13px] text-fg">{l.description ?? "—"}</span>
          <span className="num shrink-0 text-[12.5px] text-fg-2">
            {l.qty !== null ? `${Number(l.qty).toLocaleString("en-US", { maximumFractionDigits: 2 })} ${l.unit ?? ""}`.trim() : "—"}
          </span>
          <span className="num w-24 shrink-0 text-right text-[13px] font-medium text-fg">{money(l.acv, true)}</span>
          {l.excluded && <Pill tone="slate">Set aside</Pill>}
          <ProofChip refs={l.refs} title={lineLabel(l)} detail={l.description} className="max-md:hit-44" />
        </li>
      ))}
    </ul>
  );
}

/** A room the checks think the report names differently: confirm the suggested pair in one click (an audited correction;
 *  the checks run again). */
function PairPrompt({ c, claimId, canAct }: { c: RoomCardT; claimId: string; canAct: boolean }) {
  const pair = usePairRooms(claimId);
  return (
    <div className="space-y-2">
      {c.suggested.map((p) => (
        <div key={p.report} className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl bg-accent-soft px-3.5 py-3 ring-1 ring-accent/15 ring-inset">
          <Link2 className="size-4 shrink-0 text-accent" aria-hidden />
          <p className="min-w-0 flex-1 basis-[240px] text-[13px] text-pretty text-fg">
            The adjuster report&apos;s “{p.report_name ?? p.report}” may be this room{p.why ? ` (${p.why})` : ""}. Pair them to compare their items.
          </p>
          {canAct && (
            <Button size="sm" variant="secondary" loading={pair.isPending} onClick={() => pair.mutate({ report_room: p.report, estimate_room: p.estimate })}>
              Pair them
            </Button>
          )}
        </div>
      ))}
    </div>
  );
}

function Unpair({ p, claimId, canAct }: { p: RoomPairT; claimId: string; canAct: boolean }) {
  const pair = usePairRooms(claimId);
  const [asking, setAsking] = useState(false);
  return (
    <p className="flex flex-wrap items-center gap-2 text-[12.5px] text-fg-3">
      <Link2 className="size-3.5" aria-hidden />
      Paired with the adjuster report&apos;s “{p.report_name ?? p.report}” by a reviewer.
      {canAct && (
        <>
          <Button size="sm" variant="ghost" onClick={() => setAsking(true)}>
            <Unlink className="size-3.5" aria-hidden /> Unpair
          </Button>
          <ReasonModal
            open={asking}
            title={`Unpair “${p.report_name ?? p.report}”`}
            description="The rooms are matched by name again, and the checks run again."
            confirmLabel="Unpair"
            busy={pair.isPending}
            error={pair.error}
            onClose={() => setAsking(false)}
            onSubmit={(reason) => pair.mutate({ report_room: p.report, estimate_room: null, reason }, { onSuccess: () => setAsking(false) })}
          />
        </>
      )}
    </p>
  );
}

/** Rooms only the adjuster report names: pair each with an estimate room (a suggestion in one click; any other pairing
 *  with a reason). */
function ReportOnly({ v, statements, claimId, canAct }: { v: RoomsViewT; statements: Map<number, RoomStatementT>; claimId: string; canAct: boolean }) {
  const pair = usePairRooms(claimId);
  const [asking, setAsking] = useState<{ report: string; label: string; estimate: string; estimateLabel: string } | null>(null);
  const rooms = v.rooms.map((c) => ({ id: c.id, label: c.name.label }));
  return (
    <Disclosure
      title="Rooms only the adjuster report names"
      summary={plural(v.report_only.length, "room")}
      defaultOpen={v.report_only.some((r) => r.suggested.length > 0)}
      bodyClassName="space-y-3"
    >
      <p className="max-w-[80ch] text-[13px] text-pretty text-fg-2">
        The estimate has no room by these names. If one is an estimate room under another name, pair them so their items are compared.
      </p>
      <ul className="space-y-2.5">
        {v.report_only.map((r) => {
          const first = r.statements.map((i) => statements.get(i)).find(Boolean);
          return (
            <li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl bg-surface-2 px-3.5 py-3 ring-1 ring-line">
              <div className="min-w-0 flex-1 basis-[240px]">
                <div className="text-[13.5px] font-medium text-fg">{r.name.label}</div>
                {first && <p className="truncate text-[12.5px] text-fg-3">“{first.text}”</p>}
              </div>
              {canAct &&
                r.suggested.map((p) => (
                  <Button key={p.estimate} size="sm" variant="secondary" loading={pair.isPending} onClick={() => pair.mutate({ report_room: r.id, estimate_room: p.estimate })}>
                    Pair with {rooms.find((x) => x.id === p.estimate)?.label ?? p.estimate}
                  </Button>
                ))}
              {canAct && rooms.length > 0 && (
                <Menu
                  label={`Pair ${r.name.label} with an estimate room`}
                  width="w-56"
                  triggerClassName={btnClass("ghost", "sm")}
                  trigger={
                    <>
                      <Link2 className="size-3.5" aria-hidden /> Pair with…
                    </>
                  }
                  items={rooms.map((x) => ({
                    id: x.id,
                    label: x.label,
                    onSelect: () => setAsking({ report: r.id, label: r.name.label, estimate: x.id, estimateLabel: x.label }),
                  }))}
                />
              )}
            </li>
          );
        })}
      </ul>
      <ReasonModal
        open={!!asking}
        title={asking ? `Pair “${asking.label}” with ${asking.estimateLabel}` : ""}
        description="The checks did not suggest this pair, so say why they are the same room. The checks run again."
        confirmLabel="Pair them"
        busy={pair.isPending}
        error={pair.error}
        onClose={() => setAsking(null)}
        onSubmit={(reason) => asking && pair.mutate({ report_room: asking.report, estimate_room: asking.estimate, reason }, { onSuccess: () => setAsking(null) })}
      />
    </Disclosure>
  );
}
