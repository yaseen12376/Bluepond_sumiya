import { Component, computed, contentChildren, effect, inject, input, signal } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { LucideCamera, LucideGitCompareArrows } from "@lucide/angular";
import { SourceButton } from "../../components/Evidence";
import { VerdictPill } from "../../components/PhotoClaims";
import { injectDescriptions } from "../../hooks";
import type { DescCardT, DescDifferenceT, DescStatementT, PhotoVerdict } from "../../lib/types";
import { cx } from "../../ui/cx";
import { Slot, slotSet } from "../../ui/slot";
import { UI } from "../../ui/index";
import { injectClaim } from "./claim-context";

/* frontend/src/pages/claim/Descriptions.tsx */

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
export type Row = { s: DescStatementT; chips: Chip[]; results: PhotoResult[]; cols: Set<Col>; kinds: Set<string> };

export function rowsOf(card: DescCardT): Row[] {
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

export interface DiffLine {
  d: DescDifferenceT;
  label: string;
  n: number;
  whoA: string;
  whoB: string;
}

/** The card's differences as lines, the same difference said by several claims shown once with its count. */
export function diffLines(card: DescCardT): DiffLine[] {
  const attr = new Map(card.statements.flatMap((s) => s.photo_results.map((p) => [p.output_id, p.attribute] as const)));
  const who = (i: number | undefined) => (i === undefined ? "A document" : (card.statements[i]?.doc_type_label ?? "A document"));
  const out = new Map<string, DiffLine>();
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
}

const MARK = "bg-amber-50 font-medium text-amber-950 shadow-[inset_2px_0_0_rgb(245_158_11)]";

/** A table cell that is highlighted when it is where the documents differ. <td uiCell [on]="x" cellClass="…"> */
@Component({
  selector: "td[uiCell]",
  host: { "[class]": "cls()" },
  template: `<ng-content />`,
})
export class Cell {
  readonly on = input.required<boolean>();
  readonly cellClass = input<string>();
  protected readonly cls = computed(() => cx(this.on() && MARK, this.cellClass()));
}

/** Which document says it: its kind, its name and the proof button. */
@Component({
  selector: "ui-doc-cell",
  imports: [SourceButton],
  host: { class: "block min-w-0" },
  template: `
    <div class="text-xs font-semibold text-slate-700">{{ s().doc_type_label ?? "Document" }}</div>
    <div class="max-w-[22ch] truncate text-xs text-slate-500" [attr.title]="s().document ?? null">{{ s().document }}</div>
    <div class="mt-1">
      <ui-source-button [refs]="s().refs" [documentId]="s().document_id" [title]="s().doc_type_label ?? 'Document'" [value]="s().says" />
    </div>
  `,
})
export class DocCell {
  readonly s = input.required<DescStatementT>();
}

/** What the statement says, with its damage words. Host: display: contents (a fragment of three blocks). */
@Component({
  selector: "ui-says",
  host: { class: "contents" },
  template: `
    <p class="line-clamp-3 text-sm text-ink" [attr.title]="r().s.says">{{ r().s.says }}</p>
    @if (r().chips.length > 0) {
      <div class="mt-1 flex flex-wrap gap-1">
        @for (c of r().chips; track c.no + "-" + c.label) {
          <span [class]="cx('chip', c.no && 'text-slate-500 line-through decoration-slate-400/70')" [attr.title]="c.no ? 'Says there is no ' + c.label : null">{{
            c.no ? "no " + c.label : c.label
          }}</span>
        }
      </div>
    }
    @if (r().s.action) {<div class="mt-1 text-xs text-slate-500">Action: {{ r().s.action }}</div>}
  `,
})
export class Says {
  readonly r = input.required<Row>();
  protected readonly cx = cx;
}

/** A photo result's chip. claims-v2 shows "Photo differs" for flags only: a photo of a set read together that does not
 * show it is one photo of the set ("In a set"; the set's verdict is on the photo page), and a flag a reviewer marked
 * "Not an issue" says so. Host: display: contents. */
@Component({
  selector: "ui-result-pill",
  imports: [UI, VerdictPill],
  host: { class: "contents" },
  template: `
    @if (p().verdict === "not_supported" && p().flag === false) {
      <span title="Read with the other photos its text cites: the set has the verdict, on the photo page.">
        <span uiPill tone="slate" dot>In a set</span>
      </span>
    } @else if (p().flag && p().review_status === "rejected") {
      <span title="The photo differed from the text; a reviewer marked it not an issue.">
        <span uiPill tone="slate" dot>Not an issue</span>
      </span>
    } @else {
      <ui-verdict-pill [v]="p().verdict" />
    }
  `,
})
export class ResultPill {
  readonly p = input.required<PhotoResult>();
}

/** The photo column of a statement: each photo claim checked, or a link to its photos. Host: display: contents. */
@Component({
  selector: "ui-photo-cell",
  imports: [RouterLink, ResultPill, LucideCamera],
  host: { class: "contents" },
  template: `
    @if (r().results.length) {
      <ul class="space-y-1">
        @for (p of shown(); track p.output_id) {
          <li>
            <a
              [routerLink]="['/claims', claimId(), 'photos']"
              [queryParams]="{ photo: p.photo }"
              class="group flex items-center justify-between gap-2 rounded-md"
              [attr.title]="'Text says ' + p.says + (p.observed ? ' · photo shows ' + p.observed : '')"
            >
              <span class="text-[11px] text-slate-500 transition-colors group-hover:text-ink">{{ attr(p.attribute) }}</span>
              <ui-result-pill [p]="p" />
            </a>
          </li>
        }
        @if (r().results.length > PHOTO_SHOWN) {
          <li>
            <a [routerLink]="['/claims', claimId(), 'photos']" [queryParams]="{ photo: r().results[PHOTO_SHOWN].photo }" class="link text-[11px]">
              +{{ r().results.length - PHOTO_SHOWN }} more on the photo
            </a>
          </li>
        }
      </ul>
    } @else if (r().s.photos.length) {
      <a [routerLink]="['/claims', claimId(), 'photos']" [queryParams]="{ photo: r().s.photos[0] }" class="link inline-flex items-center gap-1 text-xs">
        <svg lucideCamera class="size-3.5" aria-hidden="true"></svg> {{ r().s.photos.length === 1 ? "Photo, not checked" : r().s.photos.length + " photos, not checked" }}
      </a>
    } @else {
      <span class="text-slate-400">—</span>
    }
  `,
})
export class PhotoCell {
  readonly r = input.required<Row>();
  readonly claimId = input.required<string>();
  protected readonly PHOTO_SHOWN = PHOTO_SHOWN;
  protected readonly shown = computed(() => this.r().results.slice(0, PHOTO_SHOWN));
  protected attr(a: string | null) {
    return ATTR[a ?? ""] ?? "Claim";
  }
}

/** "Differs" with the kinds of difference, or "No difference". Host: display: contents. */
@Component({
  selector: "ui-desc-result",
  imports: [UI],
  host: { class: "contents" },
  template: `
    @if (r().kinds.size) {
      <span [attr.title]="kinds()"><span uiPill tone="amber" dot>Differs</span></span>
    } @else {
      <span class="text-xs whitespace-nowrap text-slate-400">No difference</span>
    }
  `,
})
export class DescResult {
  readonly r = input.required<Row>();
  protected readonly kinds = computed(() => [...this.r().kinds].join(", "));
}

/** One statement as a table row. <tr uiStatementRow [r]="r" [i]="j" [claimId]="id"> */
@Component({
  selector: "tr[uiStatementRow]",
  imports: [DocCell, Says, PhotoCell, DescResult, Cell],
  host: { class: "reveal align-top", "[style.--i]": "ix()" },
  template: `
    <td class="min-w-[150px]"><ui-doc-cell [s]="r().s" /></td>
    <td uiCell [on]="r().cols.has('says')" cellClass="min-w-[240px]"><ui-says [r]="r()" /></td>
    <td uiCell [on]="r().cols.has('extent')" cellClass="whitespace-nowrap">
      @if (has(r().s.extent)) { {{ r().s.extent }} } @else { <span class="text-slate-400">—</span> }
    </td>
    <td uiCell [on]="r().cols.has('severity')" cellClass="whitespace-nowrap">
      @if (has(r().s.severity)) { {{ r().s.severity }} } @else { <span class="text-slate-400">—</span> }
    </td>
    <td uiCell [on]="r().cols.has('quantity')" cellClass="num whitespace-nowrap">
      @if (has(r().s.quantity)) { {{ r().s.quantity }} } @else { <span class="text-slate-400">—</span> }
    </td>
    <td uiCell [on]="r().cols.has('photo')" cellClass="min-w-[170px]"><ui-photo-cell [r]="r()" [claimId]="claimId()" /></td>
    <td><ui-desc-result [r]="r()" /></td>
  `,
})
export class StatementRow {
  readonly r = input.required<Row>();
  readonly i = input.required<number>();
  readonly claimId = input.required<string>();
  protected readonly ix = computed(() => Math.min(this.i(), 12));
  protected has(v: string | null | undefined) {
    return v !== null && v !== undefined;
  }
}

/** Below the sm breakpoint a row is a stacked block, so a phone never scrolls a seven-column table sideways. */
@Component({
  selector: "li[uiStatementBlock]",
  imports: [DocCell, Says, PhotoCell, DescResult],
  host: { class: "reveal block space-y-2 px-4 py-3", "[style.--i]": "ix()" },
  template: `
    <div class="flex items-start justify-between gap-3">
      <ui-doc-cell [s]="r().s" />
      <ui-desc-result [r]="r()" />
    </div>
    <div [class]="cx('rounded-lg px-2.5 py-2', r().cols.has('says') ? MARK : 'bg-slate-50')">
      <ui-says [r]="r()" />
    </div>
    <dl class="grid grid-cols-3 gap-1.5 text-xs">
      @for (f of facts(); track f.col) {
        <div [class]="cx('min-w-0 rounded-lg px-2 py-1.5', r().cols.has(f.col) ? MARK : 'bg-slate-50')">
          <dt class="text-[11px] text-slate-500">{{ f.label }}</dt>
          <dd [class]="cx('truncate font-medium text-ink', f.col === 'quantity' && 'num')">
            @if (f.v !== null && f.v !== undefined) { {{ f.v }} } @else { <span class="text-slate-400">—</span> }
          </dd>
        </div>
      }
    </dl>
    @if (r().results.length > 0 || r().s.photos.length > 0) {
      <div [class]="cx('rounded-lg px-2.5 py-2', r().cols.has('photo') ? MARK : 'bg-slate-50')">
        <div class="mb-1 text-[11px] text-slate-500">Photo</div>
        <ui-photo-cell [r]="r()" [claimId]="claimId()" />
      </div>
    }
  `,
})
export class StatementBlock {
  readonly r = input.required<Row>();
  readonly i = input.required<number>();
  readonly claimId = input.required<string>();
  protected readonly cx = cx;
  protected readonly MARK = MARK;
  protected readonly ix = computed(() => Math.min(this.i(), 12));
  protected readonly facts = computed<{ col: Col; label: string; v: string | null | undefined }[]>(() => {
    const s = this.r().s;
    return [
      { col: "extent", label: "Extent", v: s.extent },
      { col: "severity", label: "Severity", v: s.severity },
      { col: "quantity", label: "Quantity", v: s.quantity },
    ];
  });
}

/** The card's differences as lines (call it only when there are some). <ul uiDiffList [lines]="…" [claimId]="id"> */
@Component({
  selector: "ul[uiDiffList]",
  imports: [RouterLink, VerdictPill],
  host: { class: "block space-y-2 border-t border-slate-100 px-5 py-3 text-sm" },
  template: `
    @for (l of lines(); track $index) {
      <li class="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span class="text-[11px] font-semibold tracking-wide text-amber-700 uppercase">{{ l.label }}</span>
        @if (l.d.kind === "photo") {
          <span class="text-slate-700">
            Text says <b class="font-medium text-ink">{{ l.d.a_says }}</b>
            @if (l.d.b_says && l.d.b_says !== l.d.verdict) { · photo shows <b class="font-medium text-ink">{{ l.d.b_says }}</b> }
          </span>
          <ui-verdict-pill [v]="l.d.verdict ?? null" />
          @if (l.d.photo) {
            <a [routerLink]="['/claims', claimId(), 'photos']" [queryParams]="{ photo: l.d.photo }" class="link text-xs">Open photo</a>
          }
        } @else {
          <span class="text-slate-700">
            {{ l.whoA }} says <b class="font-medium text-ink">{{ l.d.a_says }}</b> · {{ l.whoB }} says <b class="font-medium text-ink">{{ l.d.b_says }}</b>
            @if (l.d.gap_pct !== undefined) {<span class="text-slate-500 tabular"> ({{ round(l.d.gap_pct) }}% apart)</span>}
            @if (l.d.steps !== undefined) {<span class="text-slate-500"> ({{ l.d.steps === 1 ? "one step" : l.d.steps + " steps" }} apart)</span>}
          </span>
        }
        @if (l.n > 1) {
          <span class="text-xs text-slate-400 tabular" [attr.title]="l.n + ' claims say this'">×{{ l.n }}</span>
        }
      </li>
    }
  `,
})
export class DiffList {
  readonly lines = input.required<DiffLine[]>();
  readonly claimId = input.required<string>();
  protected round(n: number) {
    return Math.round(n);
  }
}

/** One topic (an area and part) with what each document says about it. */
@Component({
  selector: "ui-topic-card",
  imports: [UI, StatementRow, StatementBlock, DiffList, LucideGitCompareArrows],
  host: { class: "reveal block", "[style.--i]": "ix()" },
  template: `
    <section uiCard flush [title]="card().title" [subtitle]="subtitle()">
      <svg slot="icon" lucideGitCompareArrows class="size-4"></svg>
      <ng-container slot="actions">
        @if (card().result === "differs") {
          <span uiPill tone="amber" dot>{{ card().differences.length === 1 ? "1 difference" : card().differences.length + " differences" }}</span>
        } @else {
          <span uiPill tone="green" dot>Consistent</span>
        }
      </ng-container>
      <div class="hidden overflow-x-auto sm:block">
        <table class="tbl w-full">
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
            @for (r of rows(); track $index) {
              <tr uiStatementRow [r]="r" [i]="$index" [claimId]="claimId()"></tr>
            }
          </tbody>
        </table>
      </div>
      <ul class="divide-y divide-slate-100 sm:hidden">
        @for (r of rows(); track $index) {
          <li uiStatementBlock [r]="r" [i]="$index" [claimId]="claimId()"></li>
        }
      </ul>
      @if (lines().length) {<ul uiDiffList [lines]="lines()" [claimId]="claimId()"></ul>}
    </section>
  `,
})
export class TopicCard {
  readonly card = input.required<DescCardT>();
  readonly i = input.required<number>();
  readonly claimId = input.required<string>();
  protected readonly ix = computed(() => Math.min(this.i(), 10));
  protected readonly rows = computed(() => rowsOf(this.card()));
  protected readonly lines = computed(() => diffLines(this.card()));
  protected readonly subtitle = computed(() => {
    const c = this.card();
    const n = this.rows().length;
    return `${c.documents === 1 ? "One document" : `${c.documents} documents`} · ${n === 1 ? "one statement" : `${n} statements`}`;
  });
}

/** Descriptions (v2, inside the Photos tab): what each document says about each area and part, side by side, the areas
 * where they differ first. Read by rules from the stored text: no model, nothing rewritten.
 * <app-descriptions-view [claimId]="id"><div uiTabs slot="aside" …></div></app-descriptions-view>  (slot aside: the
 * view switcher, shown at the right of the lead line) */
@Component({
  selector: "app-descriptions-view",
  imports: [UI, TopicCard, LucideGitCompareArrows],
  host: { class: "block space-y-4" },
  template: `
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
      @if (q.isPending()) {
        <div uiSkeleton class="h-6 w-[24rem] max-w-full"></div>
      } @else {
        <p class="text-[15px] leading-snug text-fg-2">
          @if (cards().length) {
            <span class="num font-semibold text-fg">{{ cards().length }}</span> area{{ cards().length === 1 ? "" : "s" }} described in more than one place:
            @if (differing().length) {
              <span class="num font-semibold text-fg">{{ differing().length }}</span> where the documents differ.
            } @else {
              the documents agree on all of them.
            }
          } @else {
            Nothing to compare yet.
          }
        </p>
      }
      @if (s.has("aside")) {<div class="ml-auto"><ng-content select="[slot=aside]" /></div>}
    </div>
    @if (q.isPending()) {
      <div uiSkeleton class="h-72 rounded-xl"></div>
    } @else if (q.error()) {
      <ui-error-box [error]="q.error()" />
    } @else if (!cards().length) {
      <div class="card">
        <ui-empty title="Nothing to compare yet">
          <svg lucideGitCompareArrows slot="icon" class="size-6"></svg>
          A comparison appears when two documents describe the same area and part, or when a photo check doubts what a text says about it.
        </ui-empty>
      </div>
    } @else {
      <p class="max-w-[78ch] text-[12.5px] text-fg-3">
        Documents are written at different times and for different purposes, so a difference is a question for a person, not an error. Read by rules from the stored text{{ noArea() }}.
      </p>
      <div class="space-y-4">
        @for (card of list(); track card.key; let i = $index) {
          <ui-topic-card [card]="card" [i]="i" [claimId]="claimId()" />
        }
      </div>
      @if (differing().length > 0 && consistent() > 0) {
        <button type="button" (click)="all.set(!all())" class="link text-[13px]">
          {{ all() ? "Show only the areas that differ" : "Show the " + consistent() + " area" + (consistent() === 1 ? "" : "s") + " where they agree" }}
        </button>
      }
    }
  `,
})
export class DescriptionsView {
  readonly claimId = input.required<string>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);

  protected readonly q = injectDescriptions(() => this.claimId());
  protected readonly cards = computed(() => this.q.data()?.cards ?? []);
  protected readonly differing = computed(() => this.cards().filter((x) => x.result === "differs"));
  protected readonly all = signal(false);
  protected readonly list = computed(() => (this.all() || !this.differing().length ? this.cards() : this.differing()));
  protected readonly consistent = computed(() => this.cards().length - this.differing().length);
  protected readonly noArea = computed(() => {
    const n = this.q.data()?.stats?.no_area;
    return n ? `; ${n} statement${n === 1 ? " names" : "s name"} no area and ${n === 1 ? "is" : "are"} not compared` : "";
  });
}

/** The old Descriptions tab: now a view of the Photos tab. */
@Component({ selector: "app-descriptions", template: `` })
export class Descriptions {
  private readonly router = inject(Router);
  private readonly claim = injectClaim();
  constructor() {
    effect(() => void this.router.navigateByUrl(`/claims/${this.claim().id}/photos?view=descriptions`, { replaceUrl: true }));
  }
}
