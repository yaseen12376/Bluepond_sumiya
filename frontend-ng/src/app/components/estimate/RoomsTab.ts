/* frontend/src/components/estimate/RoomsTab.tsx
 * rooms-v1 (2 Dec 2026): Estimate > Rooms. The estimate and the adjuster report are each read on their own (the lines,
 * the report's words, later each one's photos), then lined up room by room, and rules compare them item by item
 * (backend services/rooms/checks.py: D1 scope, D2 count, D3 overlap, D4 paint, D5 not described). A person decides each
 * flag here or in the review list.
 *
 * Laid out as previewed and approved on 2 Dec: rooms that need you first, then rooms to pair, rooms another check already
 * raises, then decided and checked rooms; rooms the adjuster report does not describe stay folded. Each flag puts the
 * estimate line and the report's words side by side, the advice under them and the full reasoning folded.
 *
 * An amount is at stake, never a saving (the user's choice, 2 Dec): Accept deducts nothing, and Accept and deduct takes
 * only an amount the reviewer types (review.ts DispositionDialog; api/claims.py checks it again).
 *
 * Angular notes:
 * - React's optional `onOpenTab` callback is the `openTab` output. The Estimate page always listens, so "Open in …" always
 *   shows, as it does in React (which always passes the callback).
 * - A piece that sits in a `space-y-*` list carries its root element as its host (div[uiRoomPair], div[uiRoomElsewhere],
 *   article[uiRoomFlag], div[uiRoomReads], p[uiRoomUnpair]), so the list's margins land on it; a display: contents host
 *   would drop them. React's ReportOnly is drawn inline in the tab for the same reason (its root is a Disclosure).
 * - The dialogs' hosts are hidden (display: none). In a spaced list one goes first, so the last visible child keeps no
 *   bottom margin, as in React, where dialogs are portals and take no place in the list. */
import { booleanAttribute, Component, computed, input, output, signal } from "@angular/core";
import {
  LucideArrowRight,
  LucideBan,
  LucideCheck,
  LucideCircleHelp,
  LucideFlag,
  LucideHouse,
  LucideInfo,
  LucideLink2,
  LucideRotateCcw,
  LucideScale,
  LucideUnlink,
} from "@lucide/angular";
import { injectDisposition } from "../../hooks";
import { money, plural, titleCase } from "../../lib/format";
import type { Ref } from "../../lib/types";
import type { RoomCardT, RoomCellT, RoomFlagT, RoomLineT, RoomPairT, RoomPhotoNoteT, RoomStatementT, RoomsViewT, RoomVerdict } from "../../lib/types/rooms";
import { injectPairRooms, injectRooms } from "../../queries/rooms";
import { Button } from "../../ui/button";
import { btnClass, cx, type Tone } from "../../ui/cx";
import { Disclosure } from "../../ui/disclosure";
import { Stat } from "../../ui/figures";
import { Menu, type MenuItemT } from "../../ui/menu";
import { Skeleton } from "../../ui/motion";
import { ReasonModal, type ReasonSubmit } from "../../ui/overlays";
import { Pill } from "../../ui/pill";
import { Slot } from "../../ui/slot";
import { Empty, ErrorBox } from "../../ui/states";
import { Side } from "../Discrepancy";
import { ProofChip } from "../Evidence";
import { DispositionDialog, quoted, type DispositionFinding, type DispStatus } from "../review";

export type RoomsOpenTab = "duplicates" | "rules";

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
const BY_TAB: Record<string, { tab: RoomsOpenTab; label: string }> = {
  "EST.duplicate": { tab: "duplicates", label: "Open in Duplicates" },
  "EST.X01": { tab: "rules", label: "Open in Rule results" },
};

export const itemLabel = (k: string | null | undefined) => titleCase((k ?? "").replace(/_/g, " ").trim() || "Item");
export const lineLabel = (l: RoomLineT) => (l.code ? `Line ${l.code}` : l.row !== null ? `Row ${l.row}` : `Line ${l.i + 1}`);

/** Where a photo comes from, in plain words: its caption, its document and page, and how much of the room it shows. */
export function photoWhere(n: RoomPhotoNoteT): string {
  const doc = `${n.side === "estimate" ? "Estimate" : "Adjuster report"}${n.source.page ? `, page ${n.source.page}` : ""}`;
  return [n.source.caption ?? "Photo", doc, n.view_label].filter(Boolean).join(" · ");
}

/** The room's "cannot tell" items. In a matched room, an item the report never describes has its own reference line, so
 *  it is not repeated here (a check that could not decide). */
export function unsureCells(c: RoomCardT): RoomCellT[] {
  return c.cells.filter(
    (x) =>
      x.verdict === "cannot_tell" &&
      !(c.matched.length > 0 && c.not_described.includes(x.item) && x.checks.every((ch) => ch.code === "ROOM.not_described")),
  );
}

/** The short line at the right of a room's header (React RoomCard's `right`). */
export function roomRight(c: RoomCardT): string {
  const open = c.flags.filter((f) => f.open);
  if (open.length) return `${plural(open.length, "flag")} · ${money(c.at_stake, true)} at stake`;
  if (c.state === "elsewhere")
    return c.cells
      .filter((x) => x.checks.some((ch) => ch.by))
      .map((x) => itemLabel(x.name))
      .join(", ");
  if (c.state === "pair") return "Pair to compare";
  return c.flags.length ? `${plural(c.flags.length, "flag")} decided` : `${plural(c.cells.length, "item")} checked`;
}

const quote = (t: string) => (t.length > 260 ? `${t.slice(0, 257).trimEnd()}…` : t);

/** The estimate's lines in a room (React LineList). Host: display: contents (the root is a list, or "No lines."). */
@Component({
  selector: "ui-room-lines",
  imports: [Pill, ProofChip],
  host: { class: "contents" },
  template: `
    @if (rows().length) {
      <ul class="mt-1 divide-y divide-line rounded-xl bg-surface ring-1 ring-line">
        @for (x of rows(); track x.l.key) {
          <li [class]="x.cls">
            <span class="w-16 shrink-0 text-[12px] text-fg-3">{{ x.label }}</span>
            <span class="min-w-0 flex-1 basis-[200px] truncate text-[13px] text-fg">{{ x.l.description ?? "—" }}</span>
            <span class="num shrink-0 text-[12.5px] text-fg-2">{{ x.qty }}</span>
            <span class="num w-24 shrink-0 text-right text-[13px] font-medium text-fg">{{ x.acv }}</span>
            @if (x.l.excluded) {
              <span uiPill tone="slate">Set aside</span>
            }
            <ui-proof-chip [refs]="x.l.refs" [title]="x.label" [detail]="x.l.description" btnClass="max-md:hit-44" />
          </li>
        }
      </ul>
    } @else {
      <p class="mt-1 text-[13px] text-fg-3">No lines.</p>
    }
  `,
})
export class RoomLineList {
  readonly ids = input.required<number[]>();
  readonly lines = input.required<Map<number, RoomLineT>>();
  protected readonly rows = computed(() =>
    this.ids()
      .map((i) => this.lines().get(i))
      .filter((l): l is RoomLineT => !!l)
      .map((l) => ({
        l,
        label: lineLabel(l),
        cls: cx("flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2", l.excluded && "opacity-60"),
        qty: l.qty !== null ? `${Number(l.qty).toLocaleString("en-US", { maximumFractionDigits: 2 })} ${l.unit ?? ""}`.trim() : "—",
        acv: money(l.acv, true),
      })),
  );
}

/** An item another rule already raises (EST.duplicate, EST.X01, a photo prompt): said once, where that rule lives. */
@Component({
  selector: "div[uiRoomElsewhere]",
  imports: [Button, LucideArrowRight],
  host: { class: "flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-xl bg-surface-2 px-3.5 py-3 ring-1 ring-line" },
  template: `
    <p class="min-w-0 flex-1 basis-[260px] text-[13px] text-pretty text-fg-2">
      <span class="font-medium text-fg">{{ name() }}</span> · {{ why() }}
    </p>
    @if (go(); as g) {
      <button uiButton size="sm" variant="ghost" (click)="openTab.emit(g.tab)">
        {{ g.label }} <svg lucideArrowRight class="size-3.5" aria-hidden="true"></svg>
      </button>
    }
  `,
})
export class RoomElsewhere {
  readonly x = input.required<RoomCellT>();
  readonly openTab = output<RoomsOpenTab>();
  private readonly by = computed(() => this.x().checks.find((ch) => ch.by));
  protected readonly name = computed(() => itemLabel(this.x().name));
  protected readonly why = computed(() => this.by()?.why ?? this.x().why);
  protected readonly go = computed(() => BY_TAB[this.by()?.by ?? ""] ?? null);
}

/** Accept (one click, deducts nothing), Not an issue (with a reason), or Accept and deduct (a typed amount and how it
 *  was worked out); a decided flag shows who decided it and offers Reopen. Host: display: contents. */
@Component({
  selector: "ui-room-flag-decision",
  imports: [Button, Pill, DispositionDialog, LucideBan, LucideCheck, LucideRotateCcw, LucideScale],
  host: { class: "contents" },
  template: `
    @if (f().finding_id) {
      <div class="mt-3 flex flex-wrap items-center gap-1.5">
        @if (f().open) {
          @if (canAct()) {
            <button uiButton size="sm" variant="secondary" [loading]="disp.isPending()" (click)="accept()">
              <svg lucideCheck class="size-3.5 text-ok" aria-hidden="true"></svg> Accept
            </button>
            <button uiButton size="sm" variant="ghost" (click)="mode.set({ status: 'rejected' })">
              <svg lucideBan class="size-3.5" aria-hidden="true"></svg> Not an issue
            </button>
            <button uiButton size="sm" variant="ghost" (click)="mode.set({ status: 'accepted', deduct: true })">
              <svg lucideScale class="size-3.5" aria-hidden="true"></svg> Accept and deduct…
            </button>
          } @else {
            <p class="text-[12.5px] text-fg-3">Open. A reviewer of the estimate decides it.</p>
          }
        } @else {
          @if (deducted(); as amount) {
            <span uiPill tone="green">Deducts {{ money(amount, true) }}</span>
          } @else {
            <span uiPill [status]="f().status"></span>
          }
          @if (f().disposition?.by; as by) {
            <span class="text-[12.5px] text-pretty text-fg-3">{{ by }}{{ quoted(f().disposition?.reason) }}</span>
          }
          @if (canAct()) {
            <button uiButton size="sm" variant="ghost" (click)="mode.set({ status: 'open' })">
              <svg lucideRotateCcw class="size-3.5" aria-hidden="true"></svg> Reopen
            </button>
          }
        }
        <ui-disposition-dialog
          [claimId]="claimId()"
          [finding]="finding()"
          [status]="mode()?.status ?? null"
          [deduct]="!!mode()?.deduct"
          (close)="mode.set(null)"
        />
      </div>
    } @else {
      <p class="mt-3 text-[12.5px] text-fg-3">Not in the review list yet: the checks run again on this claim shortly.</p>
    }
  `,
})
export class RoomFlagDecision {
  readonly f = input.required<RoomFlagT>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  protected readonly disp = injectDisposition(() => this.claimId());
  protected readonly mode = signal<{ status: DispStatus; deduct?: boolean } | null>(null);
  protected readonly money = money;
  protected readonly quoted = quoted;
  protected readonly deducted = computed(() => {
    const f = this.f();
    const d = f.disposition;
    return f.status === "accepted" && d?.treatment === "adjust" && d.amount ? d.amount : null;
  });
  protected readonly finding = computed<DispositionFinding>(() => {
    const f = this.f();
    return { id: f.finding_id ?? "", title: f.title, amount: f.amount, category: "room", code: f.code, status: f.status };
  });

  protected accept() {
    const f = this.f();
    if (f.finding_id) this.disp.mutate({ id: f.finding_id, status: "accepted", prev: f.status ?? undefined, label: f.title });
  }
}

/** One room flag: the two sides, the advice, the reasoning folded, and the decision. */
@Component({
  selector: "article[uiRoomFlag]",
  imports: [Pill, Side, ProofChip, Disclosure, RoomFlagDecision, LucideBan, LucideCheck],
  host: { "[class]": "cls()" },
  template: `
    <header class="flex flex-wrap items-center gap-x-2 gap-y-1">
      <h4 class="text-[14px] font-semibold text-fg">{{ name() }}</h4>
      <span uiPill [tone]="tone()">{{ verdictLabel() }}</span>
      @if (f().amount; as amount) {
        <span class="num ml-auto text-[13.5px] font-medium text-fg">{{ money(amount, true) }} <span class="text-[11.5px] font-normal text-fg-3">at stake</span></span>
      }
    </header>
    @if (f().data.compare; as cmp) {
      <div class="mt-3 grid gap-2.5 md:grid-cols-2">
        <ui-disc-side [s]="cmp.left" kind="text_text" />
        <ui-disc-side [s]="cmp.right" kind="text_text" />
      </div>
    } @else {
      <div class="mt-2 flex flex-wrap items-start gap-x-3 gap-y-1.5">
        <p class="min-w-0 flex-1 basis-[280px] text-[13px] leading-snug text-pretty text-fg-2">{{ f().detail }}</p>
        <ui-proof-chip [refs]="f().refs" [title]="f().title" [detail]="f().detail" btnClass="max-md:hit-44" />
      </div>
    }
    @if (advice(); as a) {
      <p class="mt-2.5 max-w-[80ch] text-[13px] text-pretty text-fg-2">{{ a }}@if (f().check_line?.source === "ai") {<span class="ml-1.5 text-[11.5px] text-fg-3">· Worded by the local AI from this flag's facts</span>}</p>
    }
    <section uiDisclosure plain title="How this was checked" class="mt-1">
      <div class="space-y-2 text-[13px] text-pretty text-fg-2">
        <p class="max-w-[80ch]">{{ f().detail }}</p>
        @if (exceptions().length) {
          <div>
            <p class="text-[12.5px] text-fg-3">Reasons that would justify the work, looked for in the file:</p>
            <ul class="mt-1 space-y-0.5">
              @for (e of exceptions(); track e.exception) {
                <li class="flex items-start gap-1.5 text-[12.5px]">
                  @if (e.applies) {
                    <svg lucideCheck class="mt-0.5 size-3.5 shrink-0 text-ok" aria-hidden="true"></svg>
                  } @else {
                    <svg lucideBan class="mt-0.5 size-3.5 shrink-0 text-fg-3" aria-hidden="true"></svg>
                  }
                  <span [class]="e.applies ? 'text-fg' : 'text-fg-3'">{{ e.why }}<span class="sr-only">{{ e.applies ? ": found" : ": not found" }}</span></span>
                </li>
              }
            </ul>
          </div>
        }
      </div>
    </section>
    <ui-room-flag-decision [f]="f()" [claimId]="claimId()" [canAct]="canAct()" />
  `,
})
export class RoomFlag {
  readonly f = input.required<RoomFlagT>();
  readonly c = input.required<RoomCardT>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  protected readonly money = money;
  private readonly cell = computed(() => this.c().cells.find((x) => x.checks.some((ch) => ch.key === this.f().key)));
  protected readonly name = computed(() => itemLabel(this.cell()?.name ?? this.f().item));
  protected readonly tone = computed<Tone>(() => (this.f().open ? VERDICT_TONE[this.cell()?.verdict ?? "additional_scope"] : "slate"));
  protected readonly verdictLabel = computed(() => this.f().data.verdict_label ?? this.cell()?.verdict_label ?? "Flag");
  // the local AI's wording once it passed its checks against this flag's facts; else the rule's own template
  protected readonly advice = computed(() => this.f().check_line?.text ?? this.f().data.check);
  protected readonly exceptions = computed(() => this.f().data.exceptions_checked ?? []);
  protected readonly cls = computed(() => cx("rounded-xl p-3.5 ring-1 ring-line sm:p-4", this.f().open ? "bg-surface" : "bg-surface-2"));
}

/** A room the checks think the report names differently: confirm the suggested pair in one click (an audited correction;
 *  the checks run again). */
@Component({
  selector: "div[uiRoomPair]",
  imports: [Button, LucideLink2],
  host: { class: "space-y-2" },
  template: `
    @for (p of c().suggested; track p.report) {
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl bg-accent-soft px-3.5 py-3 ring-1 ring-accent/15 ring-inset">
        <svg lucideLink2 class="size-4 shrink-0 text-accent" aria-hidden="true"></svg>
        <p class="min-w-0 flex-1 basis-[240px] text-[13px] text-pretty text-fg">{{ ask(p) }}</p>
        @if (canAct()) {
          <button uiButton size="sm" variant="secondary" [loading]="pair.isPending()" (click)="pair.mutate({ report_room: p.report, estimate_room: p.estimate })">
            Pair them
          </button>
        }
      </div>
    }
  `,
})
export class RoomPairPrompt {
  readonly c = input.required<RoomCardT>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  protected readonly pair = injectPairRooms(() => this.claimId());

  protected ask(p: RoomPairT): string {
    return `The adjuster report's “${p.report_name ?? p.report}” may be this room${p.why ? ` (${p.why})` : ""}. Pair them to compare their items.`;
  }
}

/** A reviewer's pairing, with Unpair (a reason, then the rooms are matched by name again). */
@Component({
  selector: "p[uiRoomUnpair]",
  imports: [Button, ReasonModal, LucideLink2, LucideUnlink],
  host: { class: "flex flex-wrap items-center gap-2 text-[12.5px] text-fg-3" },
  template: `
    <svg lucideLink2 class="size-3.5" aria-hidden="true"></svg>
    Paired with the adjuster report's “{{ name() }}” by a reviewer.
    @if (canAct()) {
      <button uiButton size="sm" variant="ghost" (click)="asking.set(true)">
        <svg lucideUnlink class="size-3.5" aria-hidden="true"></svg> Unpair
      </button>
      <ui-reason-modal
        [open]="asking()"
        [title]="'Unpair “' + name() + '”'"
        description="The rooms are matched by name again, and the checks run again."
        confirmLabel="Unpair"
        [busy]="pair.isPending()"
        [error]="pair.error()"
        (close)="asking.set(false)"
        (confirm)="unpair($event)"
      />
    }
  `,
})
export class RoomUnpair {
  readonly p = input.required<RoomPairT>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  protected readonly pair = injectPairRooms(() => this.claimId());
  protected readonly asking = signal(false);
  protected readonly name = computed(() => this.p().report_name ?? this.p().report);

  protected unpair(e: ReasonSubmit) {
    this.pair.mutate({ report_room: this.p().report, estimate_room: null, reason: e.reason }, { onSuccess: () => this.asking.set(false) });
  }
}

/** The separate reads behind the room: the estimate's lines, the report's words, and (once photos are read room by room)
 *  each document's photos; plus the items the two agree on. */
@Component({
  selector: "div[uiRoomReads]",
  imports: [RoomLineList, ProofChip, RoomUnpair, LucideCheck],
  host: { class: "space-y-3.5" },
  template: `
    @if (fine().length) {
      <section>
        <h5 class="text-[12px] font-medium tracking-[0.04em] text-fg-3 uppercase">Consistent</h5>
        <ul class="mt-1 space-y-0.5">
          @for (x of fine(); track x.item) {
            <li class="flex items-start gap-1.5 text-[13px] text-fg-2">
              <svg lucideCheck class="mt-0.5 size-3.5 shrink-0 text-ok" aria-hidden="true"></svg>
              <span><span class="text-fg">{{ itemLabel(x.name) }}</span>{{ x.why ? " · " + x.why : "" }}</span>
            </li>
          }
        </ul>
      </section>
    }
    <section>
      <h5 class="text-[12px] font-medium tracking-[0.04em] text-fg-3 uppercase">The estimate's lines</h5>
      <ui-room-lines [ids]="c().lines" [lines]="lines()" />
    </section>
    <section>
      <h5 class="text-[12px] font-medium tracking-[0.04em] text-fg-3 uppercase">The adjuster report's words</h5>
      @if (said().length) {
        <ul class="mt-1 space-y-2">
          @for (x of said(); track x.s.i) {
            <li class="flex flex-wrap items-start gap-x-3 gap-y-1">
              <div class="min-w-0 flex-1 basis-[260px]">
                <p class="text-[13px] leading-snug text-pretty text-fg">“{{ x.text }}”</p>
                @if (x.notes) {
                  <p class="mt-0.5 text-[12px] text-fg-3">{{ x.notes }}</p>
                }
              </div>
              <ui-proof-chip
                [refs]="x.refs"
                [documentId]="x.s.document_id"
                [title]="x.s.room ?? 'Adjuster report'"
                [detail]="x.s.text"
                btnClass="max-md:hit-44"
              />
            </li>
          }
        </ul>
      } @else {
        <p class="mt-1 text-[13px] text-fg-3">Nothing about this room.</p>
      }
    </section>
    @if (photos().state !== "off") {
      <section>
        <h5 class="text-[12px] font-medium tracking-[0.04em] text-fg-3 uppercase">Photos</h5>
        @if (shots().length) {
          <ul class="mt-1 space-y-2">
            @for (x of shots(); track x.n.document_id) {
              <li class="flex flex-wrap items-start gap-x-3 gap-y-1">
                <div class="min-w-0 flex-1 basis-[260px]">
                  <p class="text-[12px] text-fg-3">{{ x.where }}</p>
                  <p class="text-[13px] leading-snug text-pretty text-fg">{{ x.n.text }}</p>
                  @if (x.n.conflict) {
                    <p class="mt-0.5 text-[12px] text-pretty text-fg-3">Left out of the checks: the photo looks like a different kind of room than its caption says.</p>
                  }
                </div>
                <ui-proof-chip
                  [refs]="x.refs"
                  [documentId]="x.n.source.parent_id ?? x.n.document_id"
                  [title]="x.n.source.caption ?? 'Photo'"
                  [detail]="x.n.text"
                  btnClass="max-md:hit-44"
                />
              </li>
            }
          </ul>
        }
        <p class="mt-1 text-[12px] text-pretty text-fg-3">{{ photoCount() }} photos read room by room so far. What a photo seems to show is a note for you, never a flag.</p>
      </section>
    }
    @for (p of byReviewer(); track p.report) {
      <p uiRoomUnpair [p]="p" [claimId]="claimId()" [canAct]="canAct()"></p>
    }
  `,
})
export class RoomReads {
  readonly c = input.required<RoomCardT>();
  readonly fine = input.required<RoomCellT[]>();
  readonly lines = input.required<Map<number, RoomLineT>>();
  readonly statements = input.required<Map<number, RoomStatementT>>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  readonly photos = input.required<RoomsViewT["photos"]>();
  protected readonly itemLabel = itemLabel;
  protected readonly said = computed(() =>
    this.c()
      .statements.map((i) => this.statements().get(i))
      .filter((s): s is RoomStatementT => !!s)
      .map((s) => {
        const refs: Ref[] = s.document_id ? [{ document_id: s.document_id, page: s.page ?? 1, bbox: s.bbox }] : [];
        const notes = s.notes.map((n) => `${itemLabel(n.item)}: ${n.grade ? n.grade.replace(/_/g, " ") : "no grade"}${n.wet ? ", wet" : ""}`).join(" · ");
        return { s, refs, notes, text: quote(s.text) };
      }),
  );
  protected readonly shots = computed(() =>
    (this.c().photos ?? []).map((n) => {
      const refs: Ref[] =
        n.source.parent_id && n.source.page
          ? [{ document_id: n.source.parent_id, page: n.source.page, bbox: n.source.bbox ?? undefined }]
          : [{ document_id: n.document_id, page: 1 }];
      return { n, refs, where: photoWhere(n) };
    }),
  );
  protected readonly photoCount = computed(() => {
    const p = this.photos();
    return `${p.read ?? 0} of ${(p.estimate ?? 0) + (p.report ?? 0)}`;
  });
  protected readonly byReviewer = computed(() => this.c().matched.filter((p) => p.how === "reviewer"));
}

/** One room: its state, what it needs, and the reads behind it (folded). Host: display: contents (the root is a
 *  Disclosure, inside the room list's <li>). */
@Component({
  selector: "ui-room-card",
  imports: [Disclosure, Slot, Pill, RoomPairPrompt, RoomFlag, RoomElsewhere, RoomReads, LucideCircleHelp, LucideInfo],
  host: { class: "contents" },
  template: `
    <section uiDisclosure [defaultOpen]="c().state === 'open' || c().state === 'pair'" [title]="c().name.label" bodyClass="space-y-3">
      <span uiPill slot="summary" [tone]="stateTone()">{{ c().state_label }}</span>
      <span slot="right" class="text-[12.5px] text-fg-3 max-sm:hidden">{{ right() }}</span>
      <p class="text-[12.5px] text-fg-3 sm:hidden">{{ right() }}</p>
      @if (c().state === "pair") {
        <div uiRoomPair [c]="c()" [claimId]="claimId()" [canAct]="canAct()"></div>
      }
      @if (flags().length) {
        <ul class="space-y-3">
          @for (f of flags(); track f.key) {
            <li><article uiRoomFlag [f]="f" [c]="c()" [claimId]="claimId()" [canAct]="canAct()"></article></li>
          }
        </ul>
      }
      @for (x of elsewhere(); track x.item) {
        <div uiRoomElsewhere [x]="x" (openTab)="openTab.emit($event)"></div>
      }
      @if (unsure().length) {
        <div class="flex items-start gap-1.5 text-[12.5px] text-pretty text-fg-3">
          <svg lucideCircleHelp class="mt-0.5 size-3.5 shrink-0" aria-hidden="true"></svg>
          <p>Cannot tell from the documents: @for (x of unsure(); track x.item; let i = $index) {<span>@if (i > 0) {; }<span class="font-medium text-fg-2">{{ itemLabel(x.name) }}</span>{{ whyOf(x) }}</span>}. Never a flag.</p>
        </div>
      }
      @for (n of c().notes; track n) {
        <p class="flex items-start gap-1.5 text-[12.5px] text-pretty text-fg-3"><svg lucideInfo class="mt-0.5 size-3.5 shrink-0" aria-hidden="true"></svg>{{ n }}</p>
      }
      @if (c().matched.length && c().not_described.length) {
        <p class="flex items-start gap-1.5 text-[12.5px] text-pretty text-fg-3"><svg lucideInfo class="mt-0.5 size-3.5 shrink-0" aria-hidden="true"></svg>{{ notDescribed() }}</p>
      }
      <section uiDisclosure plain title="What each document says about this room" [summary]="fine().length ? plural(fine().length, 'item') + ' consistent' : null">
        <div uiRoomReads [c]="c()" [fine]="fine()" [lines]="lines()" [statements]="statements()" [claimId]="claimId()" [canAct]="canAct()" [photos]="photos()"></div>
      </section>
    </section>
  `,
})
export class RoomCard {
  readonly c = input.required<RoomCardT>();
  readonly lines = input.required<Map<number, RoomLineT>>();
  readonly statements = input.required<Map<number, RoomStatementT>>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  readonly photos = input.required<RoomsViewT["photos"]>();
  readonly openTab = output<RoomsOpenTab>();
  protected readonly itemLabel = itemLabel;
  protected readonly plural = plural;
  protected readonly stateTone = computed(() => STATE_TONE[this.c().state]);
  protected readonly elsewhere = computed(() => this.c().cells.filter((x) => x.checks.some((ch) => ch.by)));
  protected readonly unsure = computed(() => unsureCells(this.c()));
  protected readonly fine = computed(() => this.c().cells.filter((x) => x.verdict === "consistent"));
  protected readonly flags = computed(() => [...this.c().flags].sort((a, b) => Number(b.open) - Number(a.open)));
  protected readonly right = computed(() => roomRight(this.c()));
  protected readonly notDescribed = computed(
    () => `The adjuster report does not mention ${this.c().not_described.map((k) => itemLabel(k).toLowerCase()).join(", ")} in this room. For your reference only.`,
  );

  protected whyOf(x: RoomCellT): string {
    return x.why ? ` (${x.why.charAt(0).toLowerCase()}${x.why.slice(1)})` : "";
  }
}

type Asking = { report: string; label: string; estimate: string; estimateLabel: string };

/** Estimate > Rooms. React's Rooms and ReportOnly are drawn here (see the notes at the top).
 *  <ui-rooms-tab [claimId]="c.id" [canAct]="canAct()" (openTab)="…" />  Host: display: contents. */
@Component({
  selector: "ui-rooms-tab",
  imports: [Skeleton, ErrorBox, Empty, Slot, Stat, Disclosure, Button, Menu, ReasonModal, RoomCard, RoomLineList, LucideFlag, LucideHouse, LucideInfo, LucideLink2, LucideScale],
  host: { class: "contents" },
  template: `
    @if (q.isPending()) {
      <div class="space-y-3 p-4 sm:p-5">
        <div class="grid gap-3 sm:grid-cols-3">
          <div uiSkeleton class="h-16"></div>
          <div uiSkeleton class="h-16"></div>
          <div uiSkeleton class="h-16"></div>
        </div>
        <div uiSkeleton class="h-44"></div>
        <div uiSkeleton class="h-12"></div>
      </div>
    } @else if (q.error() || !q.data()) {
      <div class="p-4"><ui-error-box [error]="q.error()" /></div>
    } @else if (q.data(); as v) {
      @if (!v.enabled) {
        <ui-empty title="Room-by-room checks are off">
          <svg lucideHouse slot="icon"></svg>
          When they are switched on, the estimate and the adjuster report are compared room by room here.
        </ui-empty>
      } @else if (!v.stats.has_report) {
        <ui-empty title="No adjuster report to compare with yet">
          <svg lucideHouse slot="icon"></svg>
          When the adjuster report is uploaded and read, each of its rooms is lined up with the estimate's, item by item.
        </ui-empty>
      } @else if (!v.rooms.length) {
        <ui-empty title="No rooms to compare">
          <svg lucideHouse slot="icon"></svg>
          The estimate's lines carry no room headings, so they cannot be lined up with the adjuster report room by room.
        </ui-empty>
      } @else {
        <div class="space-y-4 p-4 sm:p-5">
          <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{{ intro() }}</p>
          <div class="grid gap-3 sm:grid-cols-3">
            <ui-stat tone="blue" label="Rooms checked" [value]="checked()" [hint]="unpaired()"><svg lucideHouse slot="icon"></svg></ui-stat>
            <ui-stat [tone]="open() ? 'amber' : 'green'" label="Need you" [value]="plural(open(), 'flag')"><svg lucideFlag slot="icon"></svg></ui-stat>
            <ui-stat tone="slate" label="At stake, not savings" [value]="money(v.stats.at_stake ?? '0', true)" hint="Deducted only as an amount you type">
              <svg lucideScale slot="icon"></svg>
            </ui-stat>
          </div>
          <ul class="space-y-2.5">
            @for (c of shown(); track c.id) {
              <li>
                <ui-room-card
                  [c]="c"
                  [lines]="lines()"
                  [statements]="statements()"
                  [claimId]="claimId()"
                  [canAct]="canAct()"
                  [photos]="v.photos"
                  (openTab)="openTab.emit($event)"
                />
              </li>
            }
          </ul>
          @if (folded().length) {
            <section uiDisclosure title="Not in the adjuster report" [summary]="plural(folded().length, 'room')" bodyClass="space-y-3">
              <p class="max-w-[80ch] text-[13px] text-pretty text-fg-2">{{ foldedWhy() }}</p>
              <ul class="space-y-3">
                @for (c of folded(); track c.id) {
                  <li>
                    <div class="text-[13.5px] font-medium text-fg">
                      {{ c.name.label }} <span class="font-normal text-fg-3">· {{ plural(c.lines.length, "line") }}</span>
                    </div>
                    <ui-room-lines [ids]="c.lines" [lines]="lines()" />
                  </li>
                }
              </ul>
            </section>
          }
          @if (v.report_only.length) {
            <section uiDisclosure title="Rooms only the adjuster report names" [summary]="plural(v.report_only.length, 'room')" [defaultOpen]="reportSuggested()" bodyClass="space-y-3">
              <!-- first in the spaced body: its host is hidden, and the list below stays the last child (React: a portal) -->
              <ui-reason-modal
                [open]="!!asking()"
                [title]="askTitle()"
                description="The checks did not suggest this pair, so say why they are the same room. The checks run again."
                confirmLabel="Pair them"
                [busy]="pair.isPending()"
                [error]="pair.error()"
                (close)="asking.set(null)"
                (confirm)="pairAsked($event)"
              />
              <p class="max-w-[80ch] text-[13px] text-pretty text-fg-2">
                The estimate has no room by these names. If one is an estimate room under another name, pair them so their items are compared.
              </p>
              <ul class="space-y-2.5">
                @for (row of reportRows(); track row.r.id) {
                  <li class="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl bg-surface-2 px-3.5 py-3 ring-1 ring-line">
                    <div class="min-w-0 flex-1 basis-[240px]">
                      <div class="text-[13.5px] font-medium text-fg">{{ row.r.name.label }}</div>
                      @if (row.first; as first) {
                        <p class="truncate text-[12.5px] text-fg-3">“{{ first.text }}”</p>
                      }
                    </div>
                    @if (canAct()) {
                      @for (x of row.pairs; track x.p.estimate) {
                        <button uiButton size="sm" variant="secondary" [loading]="pair.isPending()" (click)="pair.mutate({ report_room: row.r.id, estimate_room: x.p.estimate })">
                          {{ x.label }}
                        </button>
                      }
                      @if (row.items.length) {
                        <ui-menu [label]="'Pair ' + row.r.name.label + ' with an estimate room'" width="w-56" [triggerClass]="ghostSm" [items]="row.items">
                          <svg lucideLink2 class="size-3.5" aria-hidden="true"></svg> Pair with…
                        </ui-menu>
                      }
                    }
                  </li>
                }
              </ul>
            </section>
          }
          @if (v.no_room_lines.length) {
            <p class="flex items-start gap-1.5 text-[12.5px] text-fg-3"><svg lucideInfo class="mt-0.5 size-3.5 shrink-0" aria-hidden="true"></svg>{{ noRoom() }}</p>
          }
        </div>
      }
    }
  `,
})
export class RoomsTab {
  readonly claimId = input.required<string>();
  readonly canAct = input.required({ transform: booleanAttribute });
  readonly openTab = output<RoomsOpenTab>();

  protected readonly q = injectRooms(() => this.claimId());
  protected readonly pair = injectPairRooms(() => this.claimId());
  protected readonly asking = signal<Asking | null>(null);
  protected readonly money = money;
  protected readonly plural = plural;
  protected readonly ghostSm = btnClass("ghost", "sm");

  private readonly rooms = computed(() => this.q.data()?.rooms ?? []);
  protected readonly lines = computed(() => new Map((this.q.data()?.lines ?? []).map((l) => [l.i, l] as const)));
  protected readonly statements = computed(() => new Map((this.q.data()?.statements ?? []).map((x) => [x.i, x] as const)));
  protected readonly folded = computed(() => this.rooms().filter((c) => c.state === "not_described"));
  protected readonly shown = computed(() => this.rooms().filter((c) => c.state !== "not_described"));
  protected readonly open = computed(() => this.q.data()?.stats.open_flags ?? 0);
  protected readonly intro = computed(() => {
    const open = this.open();
    const rooms = this.shown().filter((c) => c.state === "open").length;
    const need =
      open > 0
        ? `${plural(open, "flag")} in ${plural(rooms, "room")} ${open === 1 ? "needs" : "need"} you. A flag's amount is what is at stake, not a saving.`
        : "Nothing here needs you.";
    return `The estimate and the adjuster report were read apart, then lined up room by room. ${need}`;
  });
  protected readonly checked = computed(() => {
    const v = this.q.data();
    return v ? `${v.stats.matched ?? 0} of ${v.stats.rooms ?? v.rooms.length}` : "";
  });
  protected readonly unpaired = computed(() => {
    const n = this.q.data()?.report_only.length ?? 0;
    return n ? `${plural(n, "report room")} not paired` : null;
  });
  protected readonly foldedWhy = computed(() => {
    const one = this.folded().length === 1;
    return `The adjuster report does not describe ${one ? "this room" : "these rooms"}, so ${one ? "its" : "their"} lines were not compared and raise nothing.`;
  });
  protected readonly noRoom = computed(() => {
    const n = this.q.data()?.no_room_lines.length ?? 0;
    return `${plural(n, "line")} of the estimate ${n === 1 ? "has" : "have"} no room heading, so ${n === 1 ? "it was" : "they were"} not compared room by room.`;
  });
  protected readonly reportSuggested = computed(() => (this.q.data()?.report_only ?? []).some((r) => r.suggested.length > 0));
  // each report-only room: its first sentence, its suggested pairs (one click) and any other pairing (a menu, then a reason)
  protected readonly reportRows = computed(() => {
    const st = this.statements();
    const rooms = this.rooms().map((c) => ({ id: c.id, label: c.name.label }));
    return (this.q.data()?.report_only ?? []).map((r) => ({
      r,
      first: r.statements.map((i) => st.get(i)).find(Boolean) ?? null,
      pairs: r.suggested.map((p) => ({ p, label: `Pair with ${rooms.find((x) => x.id === p.estimate)?.label ?? p.estimate}` })),
      items: rooms.map(
        (x): MenuItemT => ({
          id: x.id,
          label: x.label,
          onSelect: () => this.asking.set({ report: r.id, label: r.name.label, estimate: x.id, estimateLabel: x.label }),
        }),
      ),
    }));
  });
  protected readonly askTitle = computed(() => {
    const a = this.asking();
    return a ? `Pair “${a.label}” with ${a.estimateLabel}` : "";
  });

  protected pairAsked(e: ReasonSubmit) {
    const a = this.asking();
    if (a) this.pair.mutate({ report_room: a.report, estimate_room: a.estimate, reason: e.reason }, { onSuccess: () => this.asking.set(null) });
  }
}
