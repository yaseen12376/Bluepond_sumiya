import { booleanAttribute, Component, computed, input, OnInit, output, signal } from "@angular/core";
import { LucideChevronDown, LucideCircleCheck, LucideHourglass, LucideTriangleExclamationPoint } from "@lucide/angular";
import { itemName, lineNo, lineTitle } from "../../lib/components/estimate/names";
import { andList, money, plural } from "../../lib/format";
import type { ScopeWaitsT } from "../../lib/types";
import type { BreakdownT, BreakRoomT, EstLineT, ProofT, SetAsideT } from "../../lib/types/estimate";
import { cx } from "../../ui/cx";
import { UI } from "../../ui/index";
import { ProofChip, SourceButton } from "../Evidence";
import { Amt } from "../finance";
import { LineActions } from "./ActionPanel";
import type { EstDraftApi } from "./draft";

/* frontend/src/components/estimate/Breakdown.tsx.
 *
 * lines-v1 (30 Nov 2026): the estimate page leads with its total and the proof that its lines add up to it, then lists
 * only what needs a person, then shows where the money is, by area and room as the estimate prints them.
 * React's `onEdit` is the output `edit`; a ReactNode prop (`label`, `note`, `children`) is a slot or the content. */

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
 * are not line items, counted but kept out of the lists. Renders nothing when there is nothing to say.
 * <ui-proof-line [proof]="rv.proof" [setAside]="rv.set_aside" [waits]="v.scope_waits" /> Host: display: contents. */
@Component({
  selector: "ui-proof-line",
  imports: [ProofChip, LucideCircleCheck, LucideHourglass, LucideTriangleExclamationPoint],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (proof() || setAside()?.length || waits()) {
      <div class="card reveal flex flex-wrap items-start gap-x-3 gap-y-2 px-5 py-3.5 sm:px-6">
        <span aria-hidden="true" [class]="markCls()">
          @if (proof()?.ok === false) {
            <svg lucideTriangleExclamationPoint class="size-3.5"></svg>
          } @else {
            <svg lucideCircleCheck class="size-3.5"></svg>
          }
        </span>
        <div class="min-w-0 flex-1 basis-[280px]">
          @if (proof(); as p) {
            <p class="text-[14px] leading-snug text-pretty text-fg">
              @if (p.ok) {
                The <b class="font-semibold">{{ plural(p.lines, "line") }}</b> add up to {{ p.basis }}: <span class="num font-semibold">{{ money(p.sum, true) }}</span
                >{{ " " }}<span class="text-fg-2">against</span>{{ " " }}<span class="num font-semibold">{{ money(p.printed, true) }}</span>{{ " " }}<span class="text-fg-2">printed.</span>
              } @else if (p.ok === false) {
                The {{ plural(p.lines, "line") }} add up to <span class="num font-semibold">{{ money(p.sum, true) }}</span
                >, {{ p.share }}% of {{ p.basis }} (<span class="num">{{ money(p.printed, true) }}</span
                >): <span class="num font-semibold text-warn">{{ money(p.difference, true) }}</span> apart. A line may be missing or misread.
              } @else {
                The {{ plural(p.lines, "line") }} add up to <span class="num font-semibold">{{ money(p.sum, true) }}</span
                >. No printed total was read to check them against.
              }
            </p>
          }
          @if (aside().length > 0) {
            <p class="mt-1 text-[12.5px] text-pretty text-fg-3" [attr.title]="asideTip()">Not counted as lines: {{ asideText() }}. They stay on the document.</p>
          }
          <!-- no damage item in the file: one note instead of a "not in the inventory" flag on every line (30 Nov) -->
          @if (waits(); as w) {
            <p class="mt-1.5 flex items-start gap-1.5 text-[12.5px] text-pretty text-fg-2">
              <svg lucideHourglass class="mt-[3px] size-3 shrink-0 text-fg-3" aria-hidden="true"></svg>
              <span
                ><span class="font-medium text-fg">{{ w.title }}.</span> {{ w.detail }}</span
              >
            </p>
          }
        </div>
        @if (proof(); as p) {
          @if (p.refs.length > 0) {
            <ui-proof-chip [refs]="p.refs" [title]="chipTitle()" [value]="money(p.printed, true)" />
          }
        }
      </div>
    }
  `,
})
export class ProofLine {
  readonly proof = input<ProofT | null>();
  readonly setAside = input<SetAsideT[]>();
  readonly waits = input<ScopeWaitsT | null>();
  protected readonly money = money;
  protected readonly plural = plural;
  protected readonly aside = computed(() => (this.setAside() ?? []).filter((s) => s.rows > 0));
  protected readonly asideTip = computed(() => this.aside().map((s) => `${s.rows} ${s.label}`).join("; "));
  protected readonly asideText = computed(() => andList(this.aside().map((s) => `${s.rows} ${(KIND[s.kind] ?? [s.label, s.label])[s.rows === 1 ? 0 : 1]}`)));
  protected readonly chipTitle = computed(() => `The estimate's printed total (${(this.proof()?.basis ?? "").replace(/^the /, "")})`);
  protected readonly markCls = computed(() => {
    const ok = this.proof()?.ok;
    return cx("mt-px grid size-6 shrink-0 place-items-center rounded-full", ok ? "bg-ok-soft text-ok" : ok === false ? "bg-warn-soft text-warn" : "bg-surface-3 text-fg-3");
  });
}

/* ---------- "Needs you": one group per kind ---------- */

/** One kind of open item in "Needs you": its count and money in the header, its items under it.
 * <ui-need-group color="#f59e0b" count="3 lines" [amount]="x" [initiallyOpen]="true" [i]="0"><span slot="label">…</span>
 *   <span slot="note">…</span> …items… </ui-need-group>   `label` also takes plain text. */
@Component({
  selector: "ui-need-group",
  imports: [UI, LucideChevronDown],
  host: { class: "reveal block", "[style.--i]": "min(i(), 8)", "[attr.title]": "null" },
  template: `
    <button
      type="button"
      [attr.aria-expanded]="open()"
      (click)="open.set(!open())"
      class="flex w-full flex-wrap items-center gap-x-2.5 gap-y-1 px-5 py-3 text-left transition-colors hover:bg-surface-2 sm:px-6"
    >
      <span aria-hidden="true" class="size-2 shrink-0 rounded-[2px]" [style.background]="color()"></span>
      <span class="text-[14px] font-medium text-fg">{{ label() }}<ng-content select="[slot=label]" /></span>
      <span class="num text-[12.5px] text-fg-3">{{ count() }}</span>
      <ng-content select="[slot=note]" />
      <span class="ml-auto flex items-center gap-2">
        @if (amount() && Number(amount()) !== 0) {
          <span class="num text-[15px] font-semibold text-fg">{{ money(amount(), true) }}</span>
        }
        <svg lucideChevronDown [class]="chevCls()" aria-hidden="true"></svg>
      </span>
    </button>
    @if (open()) {
      <div class="anim-fade border-t border-line [&>ul]:divide-y [&>ul]:divide-line"><ng-content /></div>
    }
  `,
})
export class NeedGroup implements OnInit {
  readonly label = input<string>();
  readonly count = input.required<string>();
  readonly amount = input<string | null>();
  readonly color = input.required<string>();
  readonly initiallyOpen = input.required({ transform: booleanAttribute });
  readonly i = input(0);
  protected readonly open = signal(false);
  protected readonly min = Math.min;
  protected readonly Number = Number;
  protected readonly money = money;
  protected readonly chevCls = computed(() => cx("size-4 text-fg-3 transition-transform duration-200", this.open() && "rotate-180"));
  ngOnInit() {
    this.open.set(this.initiallyOpen());
  }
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

/** The lines whose reading is not sure: the only lines a person needs to look at when the total is proven.
 * <ui-unsure-lines [lines]="unsure" [canEdit]="c" [draft]="draft" (edit)="editing.set($event)" /> Host: display: contents. */
@Component({
  selector: "ui-unsure-lines",
  imports: [LineActions],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <ul>
      @for (l of shown(); track l.output_id) {
        <li class="flex flex-wrap items-start gap-x-4 gap-y-2 px-5 py-3 sm:px-6">
          <span class="mono-id mt-0.5 rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">{{ lineNo(l) }}</span>
          <div class="min-w-0 flex-1 basis-[240px]">
            <div class="text-[13.5px] leading-snug font-medium text-fg">{{ itemName(l) }}</div>
            <div class="mt-0.5 text-[12.5px] text-fg-2">
              Read as <span class="num">{{ qty(l.qty) }} {{ l.unit ?? "" }}</span> × <span class="num">{{ money(l.unit_price, true) }}</span> ={{ " " }}
              <span class="num font-medium text-fg">{{ money(l.total, true) }}</span>
              @if (l.room) {
                <span class="text-fg-3"> · {{ l.room }}</span>
              }
            </div>
            <div class="mt-0.5 text-[12px] text-warn">{{ why(l) }}</div>
          </div>
          <div class="flex shrink-0 items-center gap-2">
            <span uiLineActions [line]="draft().view(l)" [canEdit]="canEdit()" [draft]="draft()" (edit)="edit.emit($event)"></span>
          </div>
        </li>
      }
    </ul>
    @if (lines().length > SHOW) {
      <div class="border-t border-line px-5 py-2.5 sm:px-6">
        <button type="button" class="link text-[12.5px]" (click)="all.set(!all())">{{ all() ? "Show fewer" : "Show all " + lines().length }}</button>
      </div>
    }
  `,
})
export class UnsureLines {
  readonly lines = input.required<EstLineT[]>();
  readonly canEdit = input.required({ transform: booleanAttribute });
  readonly draft = input.required<EstDraftApi>();
  readonly edit = output<EstLineT>();
  protected readonly SHOW = SHOW;
  protected readonly all = signal(false);
  protected readonly shown = computed(() => (this.all() ? this.lines() : this.lines().slice(0, SHOW)));
  protected readonly lineNo = lineNo;
  protected readonly itemName = itemName;
  protected readonly qty = qty;
  protected readonly money = money;
  protected why(l: EstLineT) {
    return unsureWhy(l).join("; ");
  }
}

/* ---------- where the money is: by area and room ---------- */

/** The share of the total as a thin bar. <span uiShare [v]="r.share"></span> */
@Component({
  selector: "span[uiShare]",
  host: { class: "hidden w-20 shrink-0 items-center gap-2 sm:flex", "aria-hidden": "true" },
  template: `<span class="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-3"><span class="block h-full rounded-full bg-accent/70" [style.width.%]="w()"></span></span>`,
})
export class Share {
  readonly v = input.required<number | null>();
  protected readonly w = computed(() => Math.max(2, Math.min(100, this.v() ?? 0)));
}

/** Whether a room's lines add up to the total it prints. <ui-break-check [r]="r" /> Host: display: contents. */
@Component({
  selector: "ui-break-check",
  imports: [LucideCircleCheck, LucideTriangleExclamationPoint],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (r().ok === true) {
      <span
        class="inline-flex w-[4.5rem] shrink-0 items-center justify-end gap-1 text-[11.5px] whitespace-nowrap text-ok max-sm:w-5"
        [attr.title]="'Its lines add up to the ' + money(r().printed, true) + ' it prints'"
      >
        <svg lucideCircleCheck class="size-3.5" aria-hidden="true"></svg>{{ " " }}<span class="max-sm:sr-only">adds up</span>
      </span>
    } @else if (r().ok === false) {
      <span class="inline-flex shrink-0 items-center justify-end gap-1 text-[11.5px] whitespace-nowrap text-warn" title="Its lines do not add up to the total it prints">
        <svg lucideTriangleExclamationPoint class="size-3.5" aria-hidden="true"></svg> prints {{ money(r().printed, true) }}
      </span>
    } @else {
      <span class="w-[4.5rem] shrink-0 max-sm:w-5" aria-hidden="true"></span>
    }
  `,
})
export class BreakCheck {
  readonly r = input.required<BreakRoomT>();
  protected readonly money = money;
}

/** One line under a room. <li uiBreakLine [l]="l"></li> */
@Component({
  selector: "li[uiBreakLine]",
  imports: [Amt, SourceButton, LucideTriangleExclamationPoint],
  host: { class: "flex items-center gap-2 py-1.5 pr-4 pl-9 text-[13px] sm:gap-3 sm:pr-6 sm:pl-[60px]" },
  template: `
    <span class="mono-id shrink-0 rounded-md bg-surface-3 px-1.5 py-0.5 text-[11px] font-medium text-fg-2">{{ lineNo(l()) }}</span>
    <!-- a phone wraps the name to two lines rather than cutting it to a word -->
    <span [class]="nameCls()" [attr.title]="l().description ?? null">{{ itemName(l()) }}</span>
    @if (why().length > 0) {
      <span class="inline-flex shrink-0 items-center gap-1 text-[11.5px] text-warn" [attr.title]="'Check this reading: ' + why().join('; ')">
        <svg lucideTriangleExclamationPoint class="size-3.5" aria-hidden="true"></svg>
        <span class="max-sm:sr-only">check</span>
      </span>
    }
    <span class="num shrink-0 text-[12px] text-fg-3 max-md:hidden">{{ qty(l().qty) }} {{ l().unit ?? "" }} × {{ money(l().unit_price, true) }}</span>
    <span uiAmt [v]="l().total" class="w-[4.5rem] shrink-0 text-right sm:w-24"></span>
    <ui-source-button [refs]="l().refs" [documentId]="l().document_id" [title]="lineTitle(l())" [value]="money(l().total, true)" btnClass="shrink-0" />
  `,
})
export class BreakLine {
  readonly l = input.required<EstLineT>();
  protected readonly lineNo = lineNo;
  protected readonly itemName = itemName;
  protected readonly lineTitle = lineTitle;
  protected readonly qty = qty;
  protected readonly money = money;
  // a reading in doubt is marked where it sits too, with its reason ("Readings to check" lists it for a decision)
  protected readonly why = computed(() => (this.l().excluded ? [] : unsureWhy(this.l())));
  protected readonly nameCls = computed(() => cx("min-w-0 flex-1 max-sm:line-clamp-2 sm:truncate", this.l().excluded ? "text-fg-3 line-through" : "text-fg"));
}

/** A room and, opened, its lines. <li uiBreakRoom [r]="r" [byId]="byId" [nested]="true"></li> */
@Component({
  selector: "li[uiBreakRoom]",
  imports: [Amt, ProofChip, Share, BreakCheck, BreakLine, LucideChevronDown],
  host: { "[attr.title]": "null" },
  template: `
    <div [class]="rowCls()">
      <button type="button" [attr.aria-expanded]="open()" (click)="open.set(!open())" class="flex min-w-0 flex-1 items-center gap-2 text-left">
        <svg lucideChevronDown [class]="chevCls()" aria-hidden="true"></svg>
        <span [class]="nameCls()">{{ r().name ?? "Not under a room total" }}</span>
        <span class="num shrink-0 text-[12px] text-fg-3">{{ plural(lines().length, "line") }}</span>
      </button>
      <span uiShare [v]="r().share"></span>
      <span class="num w-12 shrink-0 text-right text-[12px] text-fg-3 max-sm:hidden">{{ r().share !== null ? r().share + "%" : "" }}</span>
      <span uiAmt [v]="r().total" strong class="w-24 shrink-0 text-right"></span>
      <ui-break-check [r]="r()" />
      <span class="w-12 shrink-0 text-right max-sm:hidden">
        @if (r().ref) {
          <ui-proof-chip [refs]="[r().ref!]" [title]="(r().name ?? 'Room') + ': its printed totals line'" [value]="money(r().printed, true)" />
        }
      </span>
    </div>
    @if (open()) {
      <ul class="anim-fade divide-y divide-line/60 border-t border-line/60 bg-surface-2/50">
        @for (l of lines(); track l.output_id) {
          <li uiBreakLine [l]="l"></li>
        }
      </ul>
    }
  `,
})
export class BreakRoom {
  readonly r = input.required<BreakRoomT>();
  readonly byId = input.required<Map<string, EstLineT>>();
  readonly nested = input(false, { transform: booleanAttribute });
  protected readonly open = signal(false);
  protected readonly plural = plural;
  protected readonly money = money;
  protected readonly lines = computed(() =>
    this.r()
      .lines.map((id) => this.byId().get(id))
      .filter((l): l is EstLineT => !!l),
  );
  protected readonly rowCls = computed(() => cx("flex items-center gap-3 py-2 pr-5 sm:pr-6", this.nested() ? "pl-9 sm:pl-10" : "pl-5 sm:pl-6"));
  protected readonly chevCls = computed(() => cx("size-3.5 shrink-0 text-fg-3 transition-transform duration-200", !this.open() && "-rotate-90"));
  protected readonly nameCls = computed(() => cx("min-w-0 truncate text-[13.5px]", this.r().name ? "text-fg" : "text-fg-2 italic"));
}

/** An area and, opened, its rooms. <li uiBreakArea [a]="a" [byId]="byId" [initiallyOpen]="true"></li> */
@Component({
  selector: "li[uiBreakArea]",
  imports: [Amt, ProofChip, Share, BreakCheck, BreakRoom, LucideChevronDown],
  host: { "[attr.title]": "null" },
  template: `
    <div class="flex items-center gap-3 py-2.5 pr-5 pl-5 sm:pr-6 sm:pl-6">
      <button type="button" [attr.aria-expanded]="open()" (click)="open.set(!open())" class="flex min-w-0 flex-1 items-center gap-2 text-left">
        <svg lucideChevronDown [class]="chevCls()" aria-hidden="true"></svg>
        <span [class]="nameCls()">{{ a().name ?? "Not under an area total" }}</span>
        <span class="num shrink-0 text-[12px] text-fg-3">{{ plural(a().rooms.length, "room") }}{{ extra() }}</span>
      </button>
      <span uiShare [v]="a().share"></span>
      <span class="num w-12 shrink-0 text-right text-[12px] text-fg-3 max-sm:hidden">{{ a().share !== null ? a().share + "%" : "" }}</span>
      <span uiAmt [v]="a().total" strong class="w-24 shrink-0 text-right"></span>
      <ui-break-check [r]="a()" />
      <span class="w-12 shrink-0 text-right max-sm:hidden">
        @if (a().ref) {
          <ui-proof-chip [refs]="[a().ref!]" [title]="(a().name ?? 'Area') + ': its printed total'" [value]="money(a().printed, true)" />
        }
      </span>
    </div>
    @if (open()) {
      <ul class="anim-fade divide-y divide-line/60 border-t border-line/60">
        @for (r of a().rooms; track $index) {
          <li uiBreakRoom [r]="r" [byId]="byId()" nested></li>
        }
      </ul>
    }
  `,
})
export class BreakArea implements OnInit {
  readonly a = input.required<BreakdownT["areas"][number]>();
  readonly byId = input.required<Map<string, EstLineT>>();
  readonly initiallyOpen = input.required({ transform: booleanAttribute });
  protected readonly open = signal(false);
  protected readonly plural = plural;
  protected readonly money = money;
  protected readonly extra = computed(() => {
    const rooms = this.a().rooms;
    const okRooms = rooms.filter((r) => r.ok === true).length;
    const checked = rooms.filter((r) => r.ok !== null).length;
    return checked > 0 && okRooms < checked ? ` · ${okRooms} of ${checked} add up` : "";
  });
  protected readonly chevCls = computed(() => cx("size-4 shrink-0 text-fg-3 transition-transform duration-200", !this.open() && "-rotate-90"));
  protected readonly nameCls = computed(() => cx("min-w-0 truncate text-[14px] font-medium", this.a().name ? "text-fg" : "text-fg-2 italic"));
  ngOnInit() {
    this.open.set(this.initiallyOpen());
  }
}

/** Where the money is: the estimate by area and room, each room checked against the total it prints, each opening to its
 * lines. Rooms and areas keep the estimate's own order. <section uiBreakdown [b]="rv.breakdown" [lines]="rv.lines"></section> */
@Component({
  selector: "section[uiBreakdown]",
  imports: [BreakRoom, BreakArea, LucideCircleCheck, LucideTriangleExclamationPoint],
  host: { class: "card reveal overflow-hidden", "aria-labelledby": "where-money", "[attr.title]": "null" },
  template: `
    <header class="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-5 py-3 sm:px-6">
      <h3 id="where-money" class="text-[14px] font-semibold text-fg">Where the money is</h3>
      <span class="num text-[12.5px] text-fg-3">{{ count() }}</span>
      @if (checked().length > 0) {
        <span [class]="statusCls()">
          @if (allOk()) {
            <svg lucideCircleCheck class="size-3.5" aria-hidden="true"></svg>
          } @else {
            <svg lucideTriangleExclamationPoint class="size-3.5" aria-hidden="true"></svg>
          }
          {{ allOk() ? "Every room adds up to the total it prints" : okN() + " of " + checked().length + " rooms add up to the total they print" }}
        </span>
      }
    </header>
    <ul class="divide-y divide-line">
      @if (flat()) {
        @for (r of b().areas[0].rooms; track $index) {
          <li uiBreakRoom [r]="r" [byId]="byId()"></li>
        }
      } @else {
        @for (a of b().areas; track $index) {
          <li uiBreakArea [a]="a" [byId]="byId()" [initiallyOpen]="b().areas.length <= 2"></li>
        }
      }
    </ul>
    <p class="border-t border-line px-5 py-2.5 text-[12px] text-pretty text-fg-3 sm:px-6">
      {{
        b().basis === "printed"
          ? "Areas and rooms as the estimate prints them. Each room is checked against its own “Totals” line; open one to see its lines."
          : "Rooms from the room named on each line. The estimate prints no room totals to check them against."
      }}
    </p>
  `,
})
export class Breakdown {
  readonly b = input.required<BreakdownT>();
  readonly lines = input.required<EstLineT[]>();
  protected readonly byId = computed(() => new Map(this.lines().map((l) => [l.output_id, l])));
  private readonly rooms = computed(() => this.b().areas.flatMap((a) => a.rooms));
  protected readonly checked = computed(() => this.rooms().filter((r) => r.ok !== null));
  protected readonly okN = computed(() => this.checked().filter((r) => r.ok).length);
  protected readonly allOk = computed(() => this.okN() === this.checked().length);
  protected readonly flat = computed(() => this.b().areas.length === 1 && !this.b().areas[0].name);
  protected readonly count = computed(() => (this.flat() ? plural(this.rooms().length, "room") : `${plural(this.b().areas.length, "area")} · ${plural(this.rooms().length, "room")}`));
  protected readonly statusCls = computed(() => cx("ml-auto inline-flex items-center gap-1 text-[12.5px]", this.allOk() ? "text-ok" : "text-warn"));
}
