import { NgTemplateOutlet } from "@angular/common";
import { Component, computed, contentChildren, inject, input, output, signal, type TemplateRef } from "@angular/core";
import { Router, RouterLink, type UrlTree } from "@angular/router";
import { LucideArrowRight, LucideCamera, LucideCheck, LucideFileText, LucideLoaderCircle, LucideX } from "@lucide/angular";
import { ProofChip } from "../../components/Evidence";
import { countedBoxes, PhotoViewer, sevColor, shownGroup, worstSeverity, type ShownGroup } from "../../components/PhotoViewer";
import { injectCanStage } from "../../components/StageControls";
import { injectAcceptPhotos, injectDescriptions, injectPhotos } from "../../hooks";
import { titleCase } from "../../lib/format";
import { stageRoute, stageShort } from "../../lib/stages";
import type { PhotoT } from "../../lib/types";
import type { PhotoReason, ScopePrompt } from "../../lib/types/adjuster";
import { injectSearch } from "../../core/router";
import { injectPhotosRelevant, injectScopePrompts } from "../../queries/adjuster";
import { breakParts, btnClass, cx } from "../../ui/cx";
import { Slot, slotSet } from "../../ui/slot";
import { UI } from "../../ui/index";
import { injectClaim } from "./claim-context";
import { DescriptionsView } from "./Descriptions";

/* frontend/src/pages/claim/Photos.tsx
 *
 * Photos (v2): one line that answers "what do the photos show", then the photos grouped the way a reviewer works
 * through them: damage (by area, worst first), the ones that need a look, and context (no damage, folded). The
 * Descriptions view (what each document says about each area) lives here too. */

type View = "photos" | "descriptions";

const SEV_RANK: Record<string, number> = { severe: 3, moderate: 2, minor: 1 };
const rank = (p: PhotoT) => (SEV_RANK[worstSeverity(p) ?? ""] ?? 0) * 100 + countedBoxes(p).length;
const areaOf = (p: PhotoT) => (p.area || p.analysis?.area || "").trim().toLowerCase();

export interface Grouped {
  areas: [string, PhotoT[]][];
  look: PhotoT[];
  context: PhotoT[];
  reading: PhotoT[];
  failed: PhotoT[];
  /** Page order: the viewer's arrows step through the photos as the groups show them. */
  order: PhotoT[];
}

/** React's `group`: the photos by where they sit now (damage by area, worst first). */
export function groupPhotos(list: PhotoT[]): Grouped {
  const by: Record<ShownGroup, PhotoT[]> = { damage: [], look: [], context: [], reading: [], failed: [] };
  for (const p of list) by[shownGroup(p)].push(p);
  const at = new Map<string, PhotoT[]>();
  for (const p of by.damage) {
    const k = areaOf(p);
    at.set(k, [...(at.get(k) ?? []), p]);
  }
  const areas = [...at.entries()].map(([k, ps]) => [k, [...ps].sort((a, b) => rank(b) - rank(a))] as [string, PhotoT[]]);
  areas.sort((a, b) => rank(b[1][0]) - rank(a[1][0]) || b[1].length - a[1].length || (a[0] || "~").localeCompare(b[0] || "~"));
  return {
    areas,
    look: by.look,
    context: by.context,
    reading: by.reading,
    failed: by.failed,
    order: [...areas.flatMap(([, ps]) => ps), ...by.look, ...by.context, ...by.reading, ...by.failed],
  };
}

/** [count, verb for one, verb for several] per group, in page order. */
export function countsOf(g: Grouped): [number, string, string][] {
  return [
    [g.areas.reduce((n, [, ps]) => n + ps.length, 0), "shows damage", "show damage"],
    [g.look.length, "needs a look", "need a look"],
    [g.context.length, "shows no damage", "show no damage"],
    [g.reading.length, "is still being read", "are still being read"],
    [g.failed.length, "could not be read", "could not be read"],
  ];
}

/** The one line that answers "what do the photos show". <p uiPhotosLead [g]="g" [total]="n"></p> */
@Component({
  selector: "p[uiPhotosLead]",
  host: { class: "text-[15px] leading-snug text-fg-2" },
  template: `
    @if (parts().length === 1) {
      @if (total() === 1) {
        The photo {{ parts()[0][1] }}.
      } @else {
        All <span class="num font-semibold text-fg">{{ total() }}</span> photos {{ parts()[0][2] }}.
      }
    } @else {
      <span class="num font-semibold text-fg">{{ total() }}</span> photos:
      @for (x of parts(); track $index) {
        <span>{{ sep($index) }}<span class="num font-semibold text-fg">{{ x[0] }}</span> {{ x[0] === 1 ? x[1] : x[2] }}</span>
      }.
    }
  `,
})
export class PhotosLead {
  readonly g = input.required<Grouped>();
  readonly total = input.required<number>();
  protected readonly parts = computed(() => countsOf(this.g()).filter(([n]) => n > 0));
  /** "a, b and c" */
  protected sep(i: number) {
    return i > 0 ? (i === this.parts().length - 1 ? " and " : ", ") : "";
  }
}

/** A photo's thumbnail button. <button uiThumb [p]="p" [on]="selected" (pick)="…"></button> */
@Component({
  selector: "button[uiThumb]",
  imports: [LucideCheck, LucideLoaderCircle],
  host: {
    type: "button",
    "(click)": "pick.emit()",
    "[attr.aria-current]": "on() || null",
    "[attr.aria-label]": "label()",
    "[attr.title]": "tip()",
    "[class]": "cls()",
  },
  template: `
    <img [src]="p().thumb" alt="" loading="lazy" class="size-full object-cover" />
    @if (sev()) {
      <span aria-hidden="true" class="absolute top-1.5 left-1.5 size-2 rounded-full shadow-[0_0_0_1.5px_rgb(255_255_255/0.9)]" [style.background]="col()"></span>
    }
    @if (p().source; as s) {
      <span aria-hidden="true" class="absolute bottom-1 left-1 rounded-[4px] bg-[rgb(14_17_23/0.72)] px-1 text-[10px] leading-[15px] font-medium text-[#f3f5f8]">p.{{ s.page }}</span>
    }
    @if (ok()) {
      <span aria-hidden="true" class="absolute right-1 bottom-1 grid size-4 place-items-center rounded-full bg-[#0d7a4e] text-[#fff] shadow-[0_0_0_1.5px_rgb(255_255_255/0.9)]">
        <svg lucideCheck class="size-2.5" [strokeWidth]="3"></svg>
      </span>
    }
    @if (busy()) {
      <span class="absolute inset-0 grid place-items-center bg-[rgb(14_17_23/0.5)]">
        <svg lucideLoaderCircle class="size-4 animate-spin text-[#f3f5f8]"></svg>
      </span>
    }
  `,
})
export class Thumb {
  readonly p = input.required<PhotoT>();
  readonly on = input.required<boolean>();
  readonly pick = output<void>();
  protected readonly sev = computed(() => worstSeverity(this.p()));
  protected readonly col = computed(() => sevColor(this.sev()));
  protected readonly ok = computed(() => this.p().review_status === "accepted" || this.p().review_status === "corrected");
  protected readonly busy = computed(() => !this.p().analysis && (this.p().status === "processing" || this.p().status === "uploaded"));
  protected readonly label = computed(() => {
    const p = this.p();
    return `${p.analysis?.subject || p.filename}${this.sev() ? `, ${this.sev()} damage` : ""}${this.ok() ? ", reviewed" : ""}`;
  });
  protected readonly tip = computed(() => {
    const p = this.p();
    return p.analysis?.subject ? `${p.analysis.subject} · ${p.filename}` : p.filename;
  });
  protected readonly cls = computed(() =>
    cx(
      "press relative h-16 w-[88px] shrink-0 overflow-hidden rounded-[8px] bg-surface-3 transition-[box-shadow,opacity] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
      this.on()
        ? "shadow-[0_0_0_2px_var(--sf),0_0_0_4px_var(--ac)]"
        : "shadow-[inset_0_0_0_1px_rgb(16_24_40/0.08)] hover:shadow-[0_0_0_2px_var(--sf),0_0_0_3.5px_var(--bd2)]",
    ),
  );
}

/** One group of the photo list, with a heading. Slot right: what sits at the right of the heading.
 * <section uiPhotoGroup title="Damage" [count]="n" hint="…" [i]="0">…</section> */
@Component({
  selector: "section[uiPhotoGroup]",
  host: { class: "reveal block px-4 py-3.5 sm:px-5", "[style.--i]": "i()", "[attr.title]": "null" },
  template: `
    <header class="mb-2.5 flex min-h-8 flex-wrap items-center gap-x-2 gap-y-1">
      <h3 class="text-[13.5px] font-semibold text-fg">{{ title() }}</h3>
      <span class="num text-[12.5px] text-fg-3">{{ count() }}</span>
      @if (hint()) {<span class="text-[12.5px] text-fg-3">· {{ hint() }}</span>}
      @if (s.has("right")) {<span class="ml-auto"><ng-content select="[slot=right]" /></span>}
    </header>
    <ng-content />
  `,
})
export class PhotoGroupSection {
  readonly title = input.required<string>();
  readonly count = input.required<number>();
  readonly hint = input<string>();
  readonly i = input.required<number>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
}

/** The photos as groups under the viewer (every photo of the claim). <ui-photo-groups slot="below" [g]="g" [selected]="id"
 * [canReview]="can" [claimId]="id" (pick)="…" />. The host takes no room: the card is inside, and the confirm dialog
 * beside it (a dialog inside the card would take part in its dividers). */
@Component({
  selector: "ui-photo-groups",
  imports: [UI, Thumb, PhotoGroupSection, LucideCheck],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <div class="card divide-y divide-line">
      @if (damage().length > 0) {
        <section
          uiPhotoGroup
          title="Damage"
          [count]="damage().length"
          [hint]="pending().length ? pending().length + ' not reviewed yet' : 'all reviewed'"
          [i]="ix().damage"
        >
          @if (canReview() && pending().length > 1) {
            <button slot="right" uiButton size="sm" variant="secondary" (click)="confirm.set(true)">
              <svg lucideCheck class="size-3.5"></svg> Looks right for all {{ pending().length }}
            </button>
          }
          <div class="flex flex-wrap gap-x-6 gap-y-3">
            @for (a of g().areas; track a[0] || "none") {
              <div class="min-w-0">
                <div class="mb-1.5 text-[12.5px] text-fg-2">{{ a[0] ? titleCase(a[0]) : "Area not named" }} <span class="num text-fg-3">{{ a[1].length }}</span></div>
                <div class="flex flex-wrap gap-2">
                  @for (p of a[1]; track p.document_id) {
                    <button uiThumb [p]="p" [on]="p.document_id === selected()" (pick)="pickPhoto.emit(p.document_id)"></button>
                  }
                </div>
              </div>
            }
          </div>
        </section>
      }
      @if (g().look.length > 0) {
        <section uiPhotoGroup title="Needs a look" [count]="g().look.length" hint="the checks did not agree, so a person decides" [i]="ix().look">
          <div class="flex flex-wrap gap-2">
            @for (p of g().look; track p.document_id) {
              <button uiThumb [p]="p" [on]="p.document_id === selected()" (pick)="pickPhoto.emit(p.document_id)"></button>
            }
          </div>
        </section>
      }
      @if (g().reading.length > 0) {
        <section uiPhotoGroup title="Being read" [count]="g().reading.length" hint="on the local model, one at a time" [i]="ix().reading">
          <div class="flex flex-wrap gap-2">
            @for (p of g().reading; track p.document_id) {
              <button uiThumb [p]="p" [on]="p.document_id === selected()" (pick)="pickPhoto.emit(p.document_id)"></button>
            }
          </div>
        </section>
      }
      @if (g().failed.length > 0) {
        <section uiPhotoGroup title="Could not be read" [count]="g().failed.length" hint="reprocess them from the Documents tab" [i]="ix().failed">
          <div class="flex flex-wrap gap-2">
            @for (p of g().failed; track p.document_id) {
              <button uiThumb [p]="p" [on]="p.document_id === selected()" (pick)="pickPhoto.emit(p.document_id)"></button>
            }
          </div>
        </section>
      }
      @if (g().context.length > 0) {
        <div class="reveal px-3 py-1.5 sm:px-4" [style.--i]="ix().context">
          <section
            uiDisclosure
            plain
            title="Context"
            [summary]="g().context.length + ' photo' + (g().context.length === 1 ? '' : 's') + ' with no damage visible'"
            [open]="ctxOpen() ?? ctxHasSelected()"
            (openChange)="ctxOpen.set($event)"
          >
            <div class="px-1 pb-1.5">
              <div class="flex flex-wrap gap-2">
                @for (p of g().context; track p.document_id) {
                  <button uiThumb [p]="p" [on]="p.document_id === selected()" (pick)="pickPhoto.emit(p.document_id)"></button>
                }
              </div>
            </div>
          </section>
        </div>
      }
    </div>
    <ui-modal [open]="confirm()" (close)="confirm.set(false)" [title]="'Mark ' + pending().length + ' damage photos as looking right?'">
      <ng-container slot="footer">
        <button uiButton variant="secondary" (click)="confirm.set(false)">Cancel</button>
        <button uiButton [loading]="bulk.isPending()" (click)="acceptAll()">
          <svg lucideCheck class="size-4"></svg> Looks right for all {{ pending().length }}
        </button>
      </ng-container>
      <p class="text-sm text-fg-2">
        Each photo is recorded as reviewed, under your name, in the audit trail. Areas the close-up check could not confirm then count
        too. You can undo any photo on its own.
      </p>
    </ui-modal>
  `,
})
export class PhotoGroups {
  readonly g = input.required<Grouped>();
  readonly selected = input.required<string | null>();
  readonly canReview = input.required<boolean>();
  readonly claimId = input.required<string>();
  /** React's onPick. */
  readonly pickPhoto = output<string>();

  protected readonly titleCase = titleCase;
  protected readonly ctxOpen = signal<boolean | null>(null);
  protected readonly confirm = signal(false);
  protected readonly bulk = injectAcceptPhotos(() => this.claimId());
  protected readonly damage = computed(() => this.g().areas.flatMap(([, ps]) => ps));
  protected readonly pending = computed(() => this.damage().filter((p) => p.output_id && (p.review_status ?? "unreviewed") === "unreviewed"));
  protected readonly ctxHasSelected = computed(() => this.g().context.some((p) => p.document_id === this.selected()));
  /** The reveal stagger: the groups that are shown, numbered in page order. */
  protected readonly ix = computed(() => {
    const g = this.g();
    let i = 0;
    const next = (on: boolean) => (on ? i++ : 0);
    return {
      damage: next(this.damage().length > 0),
      look: next(g.look.length > 0),
      reading: next(g.reading.length > 0),
      failed: next(g.failed.length > 0),
      context: next(g.context.length > 0),
    };
  });
  protected acceptAll() {
    this.bulk.mutate(
      this.pending().map((p) => p.output_id as string),
      { onSettled: () => this.confirm.set(false) },
    );
  }
}

const SEV_DOT: Record<string, string> = { blocker: "#d64533", high: "#d64533", medium: "#e8862a", low: "#d4a017", info: "#8891a1" };
const SEV_ORDER: Record<string, number> = { blocker: 4, high: 3, medium: 2, low: 1, info: 0 };

/** "Photo dated before the loss: ceiling_water_damage.jpg" → "Photo dated before the loss": a tail of one word (a file
 *  name, an id) names the photo, which the thumbnails show. A tail with spaces is part of the reason and stays. */
export const reasonLabel = (title: string) => {
  const i = title.lastIndexOf(": ");
  return i > 0 && !/\s/.test(title.slice(i + 2).trim()) ? title.slice(0, i) : title;
};

export interface ReasonRow {
  key: string;
  label: string;
  severity: string;
  photos: PhotoT[];
  findings: PhotoReason[];
}

/** One row per reason (its check and label), worst first, then the photos that need a look without one. */
export function reasonRows(tied: PhotoT[], reasons: Map<string, PhotoReason[]>): ReasonRow[] {
  const at = new Map<string, ReasonRow>();
  const look: PhotoT[] = [];
  for (const p of tied) {
    const rs = reasons.get(p.document_id) ?? [];
    if (!rs.length) look.push(p);
    for (const r of rs) {
      const label = reasonLabel(r.title);
      const key = `${r.code}|${label}`;
      const row = at.get(key) ?? { key, label, severity: r.severity, photos: [], findings: [] };
      if (!row.photos.includes(p)) row.photos.push(p);
      if (!row.findings.some((f) => f.finding_id === r.finding_id)) row.findings.push(r);
      if ((SEV_ORDER[r.severity] ?? 0) > (SEV_ORDER[row.severity] ?? 0)) row.severity = r.severity;
      at.set(key, row);
    }
  }
  const rows = [...at.values()].sort((a, b) => (SEV_ORDER[b.severity] ?? 0) - (SEV_ORDER[a.severity] ?? 0) || b.photos.length - a.photos.length);
  return look.length ? [...rows, { key: "look", label: "Needs a look", severity: "info", photos: look, findings: [] }] : rows;
}

/** Where a reason's findings are decided: a discrepancy on Supporting, else its stage's list (null on an old server). */
export function decidedAt(claimId: string, r: ReasonRow): { to: string; where: string } | null {
  const f = r.findings[0];
  if (!f) return null;
  if (f.disc) return { to: `/claims/${claimId}/${stageRoute("supporting")}#d-${f.finding_id}`, where: stageShort("supporting") };
  if (!f.stage) return null;
  return { to: `/claims/${claimId}/${stageRoute(f.stage)}?item=${encodeURIComponent(f.finding_id)}`, where: stageShort(f.stage) };
}

const STRIP = 8;

/** PRD v2.1 §10.1: the default view lists only the photos tied to a finding, grouped by why (calm review, 2 Dec 2026):
 *  "Photo dated before the loss" once with its five photos, not five times. A thumbnail opens the photo below; the
 *  link goes to the row where the finding is decided.
 * <ul uiWhyList [claimId]="id" [tied]="photos" [reasons]="map" [selected]="id" (pick)="…"></ul> */
@Component({
  selector: "ul[uiWhyList]",
  imports: [RouterLink, Thumb, LucideArrowRight],
  host: { class: "card block divide-y divide-line" },
  template: `
    @for (r of rows(); track r.key; let i = $index) {
      <li class="reveal px-4 py-3 sm:px-5" [style.--i]="min10(i)">
        <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <!-- labels can still quote a file name: they wrap at its "_" and "." (breakable), and anywhere as a last
               resort, never past a phone's edge -->
          <p class="flex min-w-0 flex-1 basis-56 items-baseline gap-2 text-[13.5px] [overflow-wrap:anywhere]">
            <span aria-hidden="true" class="size-2 shrink-0 translate-y-[-1px] rounded-full" [style.background]="dot(r.severity)"></span>
            <span class="min-w-0 text-pretty">
              <span class="font-medium text-fg">@for (p of parts(r.label); track $index) {@if ($index) {<wbr />}{{ p }}}</span>
              <span class="text-fg-3">
                · <span class="num">{{ r.photos.length }}</span> {{ r.photos.length === 1 ? "photo" : "photos" }}{{ r.key === "look" ? ": the checks did not agree, so a person decides" : "" }}
              </span>
            </span>
          </p>
          @if (r.at; as at) {
            <a [routerLink]="at.tree" class="link inline-flex shrink-0 items-center gap-1 text-[12.5px] font-medium" [attr.aria-label]="'Decide &quot;' + r.label + '&quot; in ' + at.where">
              Decide in {{ at.where }}
              <svg lucideArrowRight class="size-3.5" aria-hidden="true"></svg>
            </a>
          }
        </div>
        <div class="mt-2.5 flex flex-wrap gap-2 pl-4">
          @for (p of shown(r); track p.document_id) {
            <button uiThumb [p]="p" [on]="p.document_id === selected()" (pick)="pickPhoto.emit(p.document_id)"></button>
          }
          @if (r.photos.length > STRIP && !more()[r.key]) {
            <button
              type="button"
              (click)="expand(r.key)"
              class="press grid h-16 w-[88px] place-items-center rounded-[8px] bg-surface-3 text-[12.5px] font-medium text-fg-2 hover:text-fg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
            >
              +{{ r.photos.length - STRIP }} more
            </button>
          }
        </div>
      </li>
    }
  `,
})
export class WhyList {
  readonly claimId = input.required<string>();
  readonly tied = input.required<PhotoT[]>();
  readonly reasons = input.required<Map<string, PhotoReason[]>>();
  readonly selected = input.required<string | null>();
  /** React's onPick. */
  readonly pickPhoto = output<string>();

  private readonly router = inject(Router);
  protected readonly STRIP = STRIP;
  protected readonly more = signal<Record<string, boolean>>({});
  protected readonly rows = computed(() =>
    reasonRows(this.tied(), this.reasons()).map((r) => {
      const at = decidedAt(this.claimId(), r);
      return { ...r, at: at ? { where: at.where, tree: this.router.parseUrl(at.to) as UrlTree } : null };
    }),
  );
  protected readonly parts = breakParts;
  protected min10(i: number) {
    return Math.min(i, 10);
  }
  protected dot(sev: string) {
    return SEV_DOT[sev] ?? "#8891a1";
  }
  protected shown(r: ReasonRow) {
    return this.more()[r.key] ? r.photos : r.photos.slice(0, STRIP);
  }
  protected expand(key: string) {
    this.more.update((m) => ({ ...m, [key]: true }));
  }
}

/** Where the images and the estimate scope differ. Visible conditions only; "not evidenced in the supplied images" is an
 * evidence gap, never "no damage". Call it only when there are prompts. <section uiScopePrompts [prompts]="…"></section> */
@Component({
  selector: "section[uiScopePrompts]",
  imports: [ProofChip],
  host: { class: "card block" },
  template: `
    <header class="border-b border-line px-5 py-3">
      <h3 class="text-[13.5px] font-semibold text-fg">Review prompts from the images</h3>
      <p class="text-xs text-fg-3">Where what the supplied images show and the estimate scope differ. They describe visible conditions only.</p>
    </header>
    <ul class="divide-y divide-line">
      @for (p of prompts(); track p.code + p.key) {
        <li class="flex items-start gap-3 px-5 py-3">
          <span aria-hidden="true" class="mt-1.5 size-2 shrink-0 rounded-full" [style.background]="dot(p.severity)"></span>
          <div class="min-w-0 flex-1">
            <div class="text-[13.5px] font-medium text-pretty text-fg">{{ p.title }}</div>
            <p class="mt-0.5 text-[13px] text-pretty text-fg-2">{{ p.detail }}</p>
          </div>
          <ui-proof-chip [refs]="p.refs" [title]="p.title" [detail]="p.detail" />
        </li>
      }
    </ul>
  `,
})
export class ScopePrompts {
  readonly prompts = input.required<ScopePrompt[]>();
  protected dot(sev: string) {
    return SEV_DOT[sev] ?? "#8891a1";
  }
}

/** The photos view of the Photos tab. `switcher` is the Photos / Descriptions tab strip (a template, drawn where React
 * drew its `switcher` node). <app-photos-view [switcher]="tpl" /> */
@Component({
  selector: "app-photos-view",
  imports: [
    NgTemplateOutlet,
    RouterLink,
    UI,
    PhotosLead,
    PhotoGroups,
    WhyList,
    ScopePrompts,
    PhotoViewer,
    LucideCamera,
    LucideFileText,
    LucideX,
  ],
  host: { class: "block space-y-4" },
  template: `
    @if (photos.isPending()) {
      <div class="flex items-center justify-between gap-4">
        <div uiSkeleton class="h-6 w-[26rem] max-w-full"></div>
        <ng-container *ngTemplateOutlet="switcher()" />
      </div>
      <div class="viewer-grid">
        <div uiSkeleton class="v-stage h-[540px] rounded-[14px]"></div>
        <div uiSkeleton class="v-panel h-[420px] rounded-xl"></div>
      </div>
    } @else if (photos.error()) {
      <div class="flex justify-end"><ng-container *ngTemplateOutlet="switcher()" /></div>
      <ui-error-box [error]="photos.error()" />
    } @else if (!inFile().length) {
      <div class="flex justify-end"><ng-container *ngTemplateOutlet="switcher()" /></div>
      <div class="card">
        <ui-empty title="No photos on this claim">
          <svg lucideCamera slot="icon" class="size-6"></svg>
          <a slot="action" [routerLink]="['/claims', c().id, 'documents']" [class]="secondary">Add photos in Documents</a>
          Upload JPEG, PNG or HEIC photos, or a report with photos in it. Each photo is read for visible damage, with capture-time and duplicate
          checks.
        </ui-empty>
      </div>
    } @else {
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
        @if (showAll()) {
          <p uiPhotosLead [g]="g()" [total]="list().length"></p>
        } @else {
          <p class="text-[15px] leading-snug text-fg-2">
            <span class="num font-semibold text-fg">{{ tied().length }}</span> of <span class="num font-semibold text-fg">{{ inFile().length }}</span> {{ inFile().length === 1 ? "photo is" : "photos are" }} tied to a finding. The rest are under All photos.
          </p>
        }
        @if (!fromFile()) {
          <span class="inline-flex rounded-lg bg-surface-3 p-0.5 text-[12.5px]" role="group" aria-label="Which photos to show">
            @for (t of toggles(); track t.label) {
              <button
                type="button"
                [attr.aria-pressed]="showAll() === t.all"
                (click)="setAll(t.all)"
                [class]="toggleCls(t.all)"
              >
                {{ t.label }}
              </button>
            }
          </span>
        }
        @if (fromFile(); as ff) {
          <span class="anim-fade inline-flex items-center gap-1.5 rounded-lg bg-surface py-0.5 pr-0.5 pl-2.5 text-[12.5px] text-fg shadow-[var(--shadow-btn2)]">
            <svg lucideFileText class="size-3.5 text-fg-3" aria-hidden="true"></svg> Printed in {{ ff.parent_filename ?? "one file" }}
            <span class="text-fg-3">· of {{ every().length }} on the claim</span>
            <button
              type="button"
              aria-label="Show every photo of this claim"
              title="Show every photo"
              (click)="clearFrom()"
              class="press grid size-6 place-items-center rounded-md text-fg-3 hover:bg-surface-3 hover:text-fg"
            >
              <svg lucideX class="size-3.5"></svg>
            </button>
          </span>
        }
        <div class="ml-auto"><ng-container *ngTemplateOutlet="switcher()" /></div>
      </div>
      @if (!showAll() && prompts().length) {<section uiScopePrompts [prompts]="prompts()"></section>}
      @if (!showAll() && !tied().length) {
        <div class="card">
          <ui-empty title="No photo is tied to a finding">
            <button slot="action" uiButton variant="secondary" (click)="setAll(true)">Show all {{ inFile().length }} photos</button>
            Photos appear here when a finding cites them or a check needs a person to look. Every photo stays available under All photos and in the Lens.
          </ui-empty>
        </div>
      } @else {
        @if (!showAll()) {
          <ul uiWhyList [claimId]="c().id" [tied]="g().order" [reasons]="reasons()" [selected]="current()" (pickPhoto)="pick($event)"></ul>
        }
        <ui-photo-viewer [claimId]="c().id" [photos]="g().order" [canReview]="canReview()" [selected]="selected()" (picked)="pick($event)">
          @if (showAll()) {
            <ui-photo-groups slot="below" [g]="g()" [selected]="current()" [canReview]="canReview()" [claimId]="c().id" (pickPhoto)="pick($event)" />
          }
        </ui-photo-viewer>
      }
    }
  `,
})
export class PhotosView {
  readonly switcher = input.required<TemplateRef<unknown>>();

  protected readonly c = injectClaim();
  protected readonly photos = injectPhotos(() => this.c().id);
  private readonly relevant = injectPhotosRelevant(() => this.c().id);
  private readonly scope = injectScopePrompts(() => this.c().id);
  private readonly router = inject(Router);
  private readonly search = injectSearch();
  private readonly params = computed(() => new URLSearchParams(this.search()));
  private readonly stageOk = injectCanStage(() => "adjuster");
  protected readonly canReview = computed(() => this.stageOk() && !this.c().locked);
  protected readonly secondary = btnClass("secondary");

  protected readonly every = computed(() => this.photos.data() ?? []);
  // ?from=<document id>: only the photos printed in that file (the "photos found in this file" chip on Documents)
  private readonly from = computed(() => this.params().get("from"));
  protected readonly fromFile = computed(() => {
    const from = this.from();
    return from ? this.every().find((p) => p.source?.parent_id === from)?.source : undefined;
  });
  protected readonly inFile = computed(() => (this.fromFile() ? this.every().filter((p) => p.source?.parent_id === this.from()) : this.every()));
  // PRD v2.1 §10.1: by default only the photos tied to a finding (or that need a look); the rest sit behind "All photos".
  protected readonly reasons = computed(() => new Map((this.relevant.data()?.items ?? []).map((x) => [x.document_id, x.findings] as const)));
  protected readonly tied = computed(() => this.inFile().filter((p) => this.reasons().has(p.document_id) || p.group === "look"));
  protected readonly selected = computed(() => this.params().get("photo"));
  protected readonly showAll = computed(() => {
    const selected = this.selected();
    return this.params().get("all") === "1" || !!this.fromFile() || (!!selected && !this.tied().some((p) => p.document_id === selected));
  });
  protected readonly list = computed(() => (this.showAll() ? this.inFile() : this.tied()));
  protected readonly g = computed(() => groupPhotos(this.list()));
  /** The photo drawn as selected: the picked one, else the first. */
  protected readonly current = computed(() => this.selected() ?? this.g().order[0]?.document_id ?? null);
  protected readonly prompts = computed(() => this.scope.data() ?? []);
  protected readonly toggles = computed(() => [
    { all: false, label: `Tied to findings (${this.tied().length})` },
    { all: true, label: `All photos (${this.inFile().length})` },
  ]);

  protected toggleCls(all: boolean) {
    return cx(
      "press rounded-md px-2.5 py-1 font-medium transition-colors",
      this.showAll() === all ? "bg-surface text-fg shadow-[var(--shadow-btn2)]" : "text-fg-3 hover:text-fg",
    );
  }

  private set(change: (x: URLSearchParams) => void) {
    const x = new URLSearchParams(this.params());
    change(x);
    void this.router.navigate([], { queryParams: Object.fromEntries(x.entries()), replaceUrl: true });
  }
  protected setAll(on: boolean) {
    this.set((x) => {
      if (on) x.set("all", "1");
      else {
        x.delete("all");
        x.delete("photo");
      }
    });
  }
  protected pick(id: string) {
    this.set((x) => x.set("photo", id));
  }
  protected clearFrom() {
    this.set((x) => {
      x.delete("from");
      x.delete("photo");
    });
  }
}

/** The Photos tab: the photos, or (?view=descriptions) what each document says about each area. */
@Component({
  selector: "app-photos",
  imports: [NgTemplateOutlet, UI, PhotosView, DescriptionsView],
  host: { class: "contents" },
  template: `
    <ng-template #switcher>
      <div uiTabs [tabs]="tabs()" [value]="view()" (valueChange)="setView($event)"></div>
    </ng-template>
    @if (view() === "descriptions") {
      <app-descriptions-view [claimId]="c().id">
        <ng-container slot="aside"><ng-container *ngTemplateOutlet="switcher" /></ng-container>
      </app-descriptions-view>
    } @else {
      <app-photos-view [switcher]="switcher" />
    }
  `,
})
export class Photos {
  protected readonly c = injectClaim();
  private readonly router = inject(Router);
  private readonly search = injectSearch();
  private readonly params = computed(() => new URLSearchParams(this.search()));
  private readonly desc = injectDescriptions(() => this.c().id);
  protected readonly view = computed<View>(() => (this.params().get("view") === "descriptions" ? "descriptions" : "photos"));
  protected readonly tabs = computed(() => {
    const differing = this.desc.data()?.stats?.differing ?? 0;
    return [
      { key: "photos", label: "Photos" },
      {
        key: "descriptions",
        label: "Descriptions",
        count: differing || undefined,
        tone: differing ? ("amber" as const) : undefined,
        title: differing ? `${differing} area${differing === 1 ? "" : "s"} where the documents differ` : "What each document says about each area",
      },
    ];
  });

  protected setView(v: string) {
    const x = new URLSearchParams(this.params());
    if (v === "descriptions") x.set("view", v);
    else x.delete("view");
    void this.router.navigate([], { queryParams: Object.fromEntries(x.entries()), replaceUrl: true });
  }
}
