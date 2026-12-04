import {
  booleanAttribute,
  Component,
  computed,
  contentChildren,
  effect,
  input,
  linkedSignal,
  output,
  signal,
  untracked,
  viewChild,
  type ElementRef,
} from "@angular/core";
import {
  LucideCamera,
  LucideCheck,
  LucideChevronLeft,
  LucideChevronRight,
  LucideCircleCheck,
  LucideCircleDashed,
  LucideExternalLink,
  LucideLoaderCircle,
  LucideEye,
  LucideEyeOff,
  LucideMapPin,
  LucidePencil,
  LucideRotateCcw,
  LucideScanSearch,
  LucideTriangleExclamationPoint,
  LucideZoomOut,
} from "@lucide/angular";
import { hotkey, isTyping, prefersReducedMotion } from "../core/motion";
import { injectDismissBox, injectPhotoEvidence, injectReview } from "../hooks";
import { titleCase } from "../lib/format";
import type { Observation, PhotoCheckT, PhotoGroup, PhotoT } from "../lib/types";
import { cx } from "../ui/cx";
import { Slot, slotSet } from "../ui/slot";
import { UI } from "../ui/index";
import { boxStyle, injectEvidence, ProofChip } from "./Evidence";
import { injectJobs, isActive } from "./jobs";
import { PhotoClaims } from "./PhotoClaims";

/* frontend/src/components/PhotoViewer.tsx */

/* ---------- what a photo shows, as the rules see it ---------- */

export const SEV_COLOR: Record<string, string> = { minor: "#d4a017", moderate: "#e8862a", severe: "#d64533" };
export const sevColor = (s: string | null | undefined) => SEV_COLOR[s ?? ""] ?? "#8891a1";
const SEV_RANK: Record<string, number> = { severe: 3, moderate: 2, minor: 1 };

/** The boxes that count, as services/photos.kept has it: none on a photo a reviewer said shows no damage; a box the
 * close-up check could not confirm only once a reviewer accepted the photo; never a box a reviewer set aside. */
export function countedBoxes(p: PhotoT): [number, Observation][] {
  if (p.review_status === "rejected" || p.review_status === "superseded") return [];
  const accepted = p.review_status === "accepted" || p.review_status === "corrected";
  const gone = new Set(p.dismissed ?? []);
  return (p.analysis?.observations ?? [])
    .map((o, i) => [i, o] as [number, Observation])
    .filter(([i, o]) => !gone.has(i) && (o.check !== "unsure" || accepted));
}

/** The worst severity among the boxes that count. */
export function worstSeverity(p: PhotoT): string | null {
  let w: string | null = null;
  for (const [, o] of countedBoxes(p)) if ((SEV_RANK[o.severity] ?? 0) > (SEV_RANK[w ?? ""] ?? 0)) w = o.severity;
  return w;
}

export type ShownGroup = PhotoGroup | "reading" | "failed";

/** Where a photo sits on the Photos page now: the AI's group (photo-v5, derived by the API for photo-v3), then what a
 * person decided. "No damage here" moves a photo to context; "Looks right" on a photo that needed a look moves it to
 * damage when it has areas that count; a damage photo whose areas were all set aside is context. */
export function shownGroup(p: PhotoT): ShownGroup {
  if (!p.analysis) return p.status === "failed" ? "failed" : "reading";
  if (p.review_status === "rejected") return "context";
  const g: PhotoGroup = p.group ?? (p.analysis.observations.length ? "damage" : "context");
  const counted = countedBoxes(p).length;
  if (g === "look" && (p.review_status === "accepted" || p.review_status === "corrected")) return counted ? "damage" : "context";
  if (g === "damage" && !counted) return "context";
  return g;
}

export const SIGNAL_TITLE: Record<string, string> = {
  no_metadata: "No capture metadata",
  captured_before_loss: "Captured before the date of loss",
  edited: "Saved by editing software",
  gps_far: "Taken far from the property",
  near_duplicate: "Very similar to another photo",
  blurry: "Blurry image",
  too_dark: "Underexposed image",
};

const STEP: Record<string, string> = {
  quick_look: "Quick look",
  full_read: "Full read",
  close_up: "Close-up check",
  second_opinion: "Second opinion",
  copy: "Copy of a photo already read",
};

/** EXIF times are local camera time: show them as written, without a timezone shift. */
export const exifTime = (v: string) => v.replace("T", " ").slice(0, 16);
const sentence = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);
/** A long file name, shortened in the middle so its start and extension stay readable. */
export const shortName = (n: string) => (n.length > 30 ? `${n.slice(0, 20)}…${n.slice(-8)}` : n);

/** The verdict sentence without the group word the pill already says ("Visible damage: …", "Needs a look: …"). */
export function verdictBody(v: string): string {
  const m = /^(visible damage|needs a look):\s*/i.exec(v);
  return m ? sentence(v.slice(m[0].length)) : v;
}

export const boxWords = (o: Observation): string | null =>
  o.check === "unsure" ? "Not confirmed close up" : o.checked_by === "second" ? "Confirmed by a second model" : o.check === "kept" ? "Confirmed close up" : null;

/** Zoom to the focused box: scale about the top-left, then translate (as a fraction of the frame) so the box centre lands
 * mid-frame. No box: no zoom. */
export function focusZoom(fb: number[] | null | undefined): { s: number; tx: number; ty: number } {
  if (!fb) return { s: 1, tx: 0, ty: 0 };
  const bw = Math.max(0.03, fb[2] - fb[0]);
  const bh = Math.max(0.03, fb[3] - fb[1]);
  const s = Math.min(4, Math.max(1.25, Math.min(0.72 / bw, 0.72 / bh)));
  return {
    s,
    tx: Math.min(0, Math.max(1 - s, 0.5 - s * ((fb[0] + fb[2]) / 2))),
    ty: Math.min(0, Math.max(1 - s, 0.5 - s * ((fb[1] + fb[3]) / 2))),
  };
}

/* ---------- one image that holds several photos (photo-v5's collage split) ---------- */

export type PanelView = { k: number; rect: number[]; name: string; group: PhotoGroup | null };

/** The photos of an image the split read one by one, in reading order; [] for a single photo. A reading stored before
 * the split kept its list has each box's panel only, so the list is rebuilt from the boxes (a photo without boxes is
 * then missing from it). */
export function panelsOf(a: PhotoT["analysis"]): PanelView[] {
  if (!a) return [];
  if (a.panels && a.panels.length > 1) return a.panels.map((p, i) => ({ k: i + 1, rect: p.rect, name: sentence(p.name), group: p.group }));
  const seen = new Map<number, number[]>();
  for (const o of [...a.observations, ...(a.withheld ?? [])]) if (o.panel && o.panel_rect?.length === 4 && !seen.has(o.panel)) seen.set(o.panel, o.panel_rect);
  if (seen.size < 2) return [];
  return [...seen].sort((x, y) => x[0] - y[0]).map(([k, rect]) => ({ k, rect, name: `Photo ${k}`, group: null }));
}

export type Seam = { at: number; from: number; to: number };

/** Where one photo meets the next: one line down the middle of each gutter (the inner edges of the panels, grouped
 * when they lie within 4 % of each other), in 0-1 image coordinates. v: vertical lines at x = at; h: horizontal. */
export function seamsOf(panels: PanelView[]): { v: Seam[]; h: Seam[] } {
  const v: Seam[] = [];
  const h: Seam[] = [];
  for (const { rect } of panels) {
    const [x0, y0, x1, y1] = rect;
    if (x0 > 0.02) v.push({ at: x0, from: y0, to: y1 });
    if (x1 < 0.98) v.push({ at: x1, from: y0, to: y1 });
    if (y0 > 0.02) h.push({ at: y0, from: x0, to: x1 });
    if (y1 < 0.98) h.push({ at: y1, from: x0, to: x1 });
  }
  const join = (edges: Seam[]) => {
    const out: Seam[] = [];
    let run: Seam[] = [];
    const flush = () => {
      if (run.length) out.push({ at: run.reduce((t, e) => t + e.at, 0) / run.length, from: Math.min(...run.map((e) => e.from)), to: Math.max(...run.map((e) => e.to)) });
      run = [];
    };
    for (const e of edges.sort((x, y) => x.at - y.at)) {
      if (run.length && e.at - run[run.length - 1].at > 0.04) flush();
      run.push(e);
    }
    flush();
    return out;
  };
  return { v: join(v), h: join(h) };
}

let pen: CanvasRenderingContext2D | null = null;
/** The width of a tag's text at 11.5px in the page's font (a canvas measure: no layout pass). */
function tagWidth(text: string, weight = 400): number {
  pen ??= document.createElement("canvas").getContext("2d");
  if (!pen) return text.length * 6.6;
  pen.font = `${weight} 11.5px ${getComputedStyle(document.body).fontFamily}`;
  return pen.measureText(text).width;
}

/** A photo of a collage, in a few words for its tag and its heading: "2 areas", "no damage seen". */
export function panelWords(n: number, group: PhotoGroup | null): string {
  if (n) return `${n} area${n === 1 ? "" : "s"}`;
  return group === "look" ? "needs a look" : "no damage seen";
}

/* ---------- small parts ---------- */

/** The AI's answer for a photo, in the page's three words. <ui-group-verdict [p]="photo" boxClass="shrink-0" /> (the host
 * takes no room; React's `className` is `boxClass`, on the verdict chip). */
@Component({
  selector: "ui-group-verdict",
  imports: [UI],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (g() === "damage") {
      <span uiVerdict tone="neutral" [class]="boxClass()">
        <span slot="icon" class="block size-2 rounded-full" [style.background]="col()"></span>
        Damage{{ sev() ? " · " + sev() : "" }}
      </span>
    } @else if (g() === "look") {
      <span uiVerdict tone="warn" [class]="boxClass()">Needs a look</span>
    } @else if (g()) {
      <span uiVerdict tone="neutral" [class]="boxClass()">No damage</span>
    }
  `,
})
export class GroupVerdict {
  readonly p = input.required<PhotoT>();
  readonly boxClass = input<string>();
  protected readonly g = computed(() => {
    const p = this.p();
    return p.group ?? (p.analysis ? (p.analysis.observations.length ? "damage" : "context") : null);
  });
  protected readonly sev = computed(() => worstSeverity(this.p()) ?? this.p().severity);
  protected readonly col = computed(() => sevColor(this.sev()));
}

/** What a person decided about the photo (the AI's answer stays next to it). */
@Component({
  selector: "ui-decision-pill",
  imports: [UI, LucideCheck],
  host: { class: "contents" },
  template: `
    @switch (status()) {
      @case ("accepted") {
        <span uiPill tone="green"><svg lucideCheck class="size-3" aria-hidden="true"></svg> Looks right</span>
      }
      @case ("rejected") {
        <span uiPill tone="slate">No damage, per reviewer</span>
      }
      @case ("corrected") {
        <span uiPill tone="blue">Edited</span>
      }
      @default {
        @if (p().needs_review) {
          <span uiPill tone="amber" dot>Needs review</span>
        }
      }
    }
  `,
})
export class DecisionPill {
  readonly p = input.required<PhotoT>();
  protected readonly status = computed(() => this.p().review_status ?? "unreviewed");
}

/** The round number of a marked area. <span uiAreaBadge [n]="1" sev="severe" [unsure]="false" [off]="false"></span> */
@Component({
  selector: "span[uiAreaBadge]",
  host: {
    "aria-hidden": "true",
    class: "grid size-[22px] shrink-0 place-items-center rounded-full text-[11px] font-semibold tabular-nums",
    "[style.box-shadow]": "hollow() ? 'inset 0 0 0 1.5px ' + col() : null",
    "[style.background]": "hollow() ? null : col()",
    "[style.color]": "hollow() ? col() : '#fff'",
  },
  template: `{{ n() }}`,
})
export class AreaBadge {
  readonly n = input.required<number>();
  readonly sev = input.required<string>();
  readonly unsure = input(false, { transform: booleanAttribute });
  readonly off = input(false, { transform: booleanAttribute });
  protected readonly col = computed(() => (this.off() ? "#8891a1" : sevColor(this.sev())));
  protected readonly hollow = computed(() => this.unsure() || this.off());
}

/** A round tool button of the photo stage. <button uiStageButton title="Reset zoom" [disabled]="x" [on]="y">icon</button> */
@Component({
  selector: "button[uiStageButton]",
  host: {
    type: "button",
    "[attr.title]": "title()",
    "[attr.aria-label]": "title()",
    "[attr.aria-pressed]": "on()",
    "[disabled]": "disabled()",
    class: "stage-btn press grid size-8 place-items-center rounded-lg disabled:opacity-30",
  },
  template: `<ng-content />`,
})
export class StageButton {
  readonly title = input.required<string>();
  readonly on = input<boolean | undefined>(undefined);
  readonly disabled = input(false, { transform: booleanAttribute });
}

/** The steps of a photo's reading, as a timeline. <ol uiPhotoSteps [checks]="photo.checks"></ol> (call it only when there
 * are checks). */
@Component({
  selector: "ol[uiPhotoSteps]",
  host: { class: "relative space-y-3 before:absolute before:top-2 before:bottom-2 before:left-[3px] before:w-px before:bg-line" },
  template: `
    @for (c of checks(); track $index) {
      <li class="relative grid grid-cols-[7px_minmax(0,1fr)_auto] gap-x-3">
        <span aria-hidden="true" class="mt-[7px] size-[7px] rounded-full bg-surface shadow-[inset_0_0_0_1.5px_var(--t3)]"></span>
        <div class="min-w-0">
          <div class="text-[13px] font-medium text-fg">{{ stepName(c.step) }}</div>
          <div class="text-[12.5px] text-fg-2">{{ sentence(c.answer) }}</div>
          @if (c.model) {<div class="mt-0.5 truncate font-mono text-[11px] text-fg-3">{{ c.model }}</div>}
        </div>
        <span class="num pt-0.5 text-[12px] text-fg-3">{{ secs(c.seconds) }}</span>
      </li>
    }
  `,
})
export class PhotoSteps {
  readonly checks = input.required<PhotoCheckT[]>();
  protected readonly sentence = sentence;
  protected stepName(step: string) {
    return STEP[step] ?? sentence(step.replace(/_/g, " "));
  }
  protected secs(s: number | null | undefined) {
    return s !== null && s !== undefined ? `${s < 0.1 ? "<0.1" : s.toFixed(1)} s` : "";
  }
}

type AreaItem = { kind: "head"; key: string; p: PanelView; none: boolean } | { kind: "row"; key: string; i: number; o: Observation; off: boolean; words: string | null };

interface BoxView {
  i: number;
  x: number;
  y: number;
  w: number;
  h: number;
  col: string;
  on: boolean;
  dim: boolean;
  unsure: boolean;
  bx: number;
  by: number;
  j: number;
  label: number;
}

interface TagView {
  key: string;
  left: string;
  bottom: string;
  maxW: number;
  name: string;
  words: string;
  both: boolean;
}

const sub = "text-[12px] font-semibold text-fg-2";

/* ---------- the viewer ---------- */

/** The photo on a darkroom stage, the answer and decision beside it, and the folded details.
 * <ui-photo-viewer [claimId]="id" [photos]="ordered" [canReview]="can" [selected]="sel" (picked)="pick($event)">
 *   <ui-photo-groups slot="below" … />   (optional: shown under the photo; on a phone it comes after the panel)
 * </ui-photo-viewer>
 * React's `onSelect` is the `picked` output (a DOM `select` event would clash with a name of `select`). The host takes no
 * room (the grid is inside). */
@Component({
  selector: "ui-photo-viewer",
  imports: [
    UI,
    GroupVerdict,
    DecisionPill,
    AreaBadge,
    StageButton,
    PhotoSteps,
    PhotoClaims,
    ProofChip,
    LucideCamera,
    LucideCheck,
    LucideChevronLeft,
    LucideChevronRight,
    LucideCircleCheck,
    LucideCircleDashed,
    LucideExternalLink,
    LucideLoaderCircle,
    LucideEye,
    LucideEyeOff,
    LucideMapPin,
    LucidePencil,
    LucideRotateCcw,
    LucideScanSearch,
    LucideTriangleExclamationPoint,
    LucideZoomOut,
  ],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (photo(); as ph) {
      <div class="viewer-grid">
        <!-- the photo, on a darkroom stage in both themes -->
        <div #stage class="v-stage min-w-0 scroll-mt-8">
          <div class="stage overflow-hidden rounded-[14px] shadow-[var(--shadow-card)]">
            <div class="stage-bar flex flex-wrap items-center gap-2 border-b px-3.5 py-2 text-[13px]">
              <span class="stage-title max-w-[40ch] truncate font-medium" [attr.title]="ph.filename">{{ ph.filename }}</span>
              <span class="text-[12px] tabular-nums opacity-70">{{ idx() + 1 }} of {{ photos().length }}</span>
              @if (multi()) {
                <span class="rounded-full bg-white/[0.08] px-2 py-0.5 text-[11.5px] whitespace-nowrap" title="The image was split and each photo read on its own">
                  {{ panels().length }} photos in one image
                </span>
              }
              <div class="ml-auto flex items-center gap-0.5">
                <button uiStageButton [title]="showBoxes() ? 'Hide the marked areas' : 'Show the marked areas'" [on]="showBoxes()" (click)="showBoxes.set(!showBoxes())">
                  @if (showBoxes()) {<svg lucideEye class="size-4"></svg>} @else {<svg lucideEyeOff class="size-4"></svg>}
                </button>
                <button uiStageButton title="Reset zoom" [disabled]="focus() === null" (click)="focus.set(null)"><svg lucideZoomOut class="size-4"></svg></button>
                <button uiStageButton title="Open in Lens: zoom, pan, every photo and the original" (click)="openLens()"><svg lucideScanSearch class="size-4"></svg></button>
                <a [href]="ph.image" target="_blank" rel="noreferrer" title="Open full size" aria-label="Open full size" class="stage-btn grid size-8 place-items-center rounded-lg">
                  <svg lucideExternalLink class="size-4"></svg>
                </a>
              </div>
            </div>

            <!-- One stage height across photos from sm up. On a phone the photo is width-bound, so the stage follows it. -->
            <div class="relative grid min-h-56 place-items-center px-3 py-4 sm:min-h-[min(62vh,560px)] sm:px-12">
              <div
                #frame
                class="stage-frame relative overflow-hidden rounded-[8px]"
                [style.width]="'min(100%, calc(min(58vh, 520px) * ' + ratio() + '))'"
                [style.aspect-ratio]="'' + ratio()"
              >
                <div
                  class="absolute inset-0 origin-top-left"
                  [style.transform]="transform()"
                  style="transition: transform 650ms var(--ease-expressive)"
                >
                  @for (key of [ph.document_id]; track key) {
                    <img
                      [src]="ph.image"
                      [alt]="'Claim photo ' + ph.filename"
                      draggable="false"
                      class="anim-fade absolute inset-0 size-full object-cover select-none"
                      (load)="onLoad($event)"
                    />
                  }
                  @if (overlay()) {
                    @for (key of [ph.document_id]; track key) {
                      <svg aria-hidden="true" class="pointer-events-none absolute inset-0 size-full overflow-visible" [attr.viewBox]="viewBox()">
                        @for (p of panels(); track p.k) {
                          <rect
                            [attr.x]="p.rect[0] * size().w"
                            [attr.y]="p.rect[1] * size().h"
                            [attr.width]="(p.rect[2] - p.rect[0]) * size().w"
                            [attr.height]="(p.rect[3] - p.rect[1]) * size().h"
                            fill="#0e1117"
                            [style.opacity]="activePanel() && activePanel()!.k !== p.k ? 0.55 : 0"
                            style="transition: opacity 220ms var(--ease-standard)"
                          />
                        }
                        @for (l of seams().v; track $index) {
                          <line
                            [attr.x1]="l.at * size().w"
                            [attr.x2]="l.at * size().w"
                            [attr.y1]="l.from * size().h"
                            [attr.y2]="l.to * size().h"
                            stroke="#fff"
                            stroke-opacity="0.55"
                            [attr.stroke-width]="1.5 * k()"
                            [attr.stroke-dasharray]="5 * k() + ' ' + 5 * k()"
                          />
                        }
                        @for (l of seams().h; track $index) {
                          <line
                            [attr.y1]="l.at * size().h"
                            [attr.y2]="l.at * size().h"
                            [attr.x1]="l.from * size().w"
                            [attr.x2]="l.to * size().w"
                            stroke="#fff"
                            stroke-opacity="0.55"
                            [attr.stroke-width]="1.5 * k()"
                            [attr.stroke-dasharray]="5 * k() + ' ' + 5 * k()"
                          />
                        }
                      </svg>
                    }
                  }
                  @if (showBoxes() && loaded() === ph.image && size().w > 0 && drawn().length > 0) {
                    @for (key of [ph.document_id]; track key) {
                      <svg [class]="boxesCls()" [attr.viewBox]="viewBox()">
                        @for (b of boxes(); track b.i) {
                          <g
                            class="cursor-pointer"
                            [style.--i]="b.j"
                            [style.opacity]="b.dim ? 0.3 : 1"
                            style="transition: opacity 150ms"
                            (mouseenter)="hover.set(b.i)"
                            (mouseleave)="hover.set(null)"
                            (click)="toggleFocus(b.i)"
                          >
                            <rect
                              class="mk-fill"
                              [attr.x]="b.x"
                              [attr.y]="b.y"
                              [attr.width]="b.w"
                              [attr.height]="b.h"
                              [attr.rx]="6 * k()"
                              [attr.fill]="b.col"
                              [attr.fill-opacity]="b.on ? 0.2 : b.unsure ? 0.04 : 0.08"
                            />
                            <rect
                              [class]="b.unsure ? 'mk-rect-unsure' : 'mk-rect'"
                              pathLength="1"
                              [attr.x]="b.x"
                              [attr.y]="b.y"
                              [attr.width]="b.w"
                              [attr.height]="b.h"
                              [attr.rx]="6 * k()"
                              fill="none"
                              [attr.stroke]="b.col"
                              [attr.stroke-width]="(b.on ? 3 : 2.2) * k()"
                            />
                            <g class="mk-badge">
                              <circle
                                [attr.cx]="b.bx"
                                [attr.cy]="b.by"
                                [attr.r]="11 * k()"
                                [attr.fill]="b.unsure ? '#0e1117' : b.col"
                                [attr.stroke]="b.unsure ? b.col : '#fff'"
                                [attr.stroke-width]="(b.unsure ? 1.8 : 2) * k()"
                              />
                              <text
                                [attr.x]="b.bx"
                                [attr.y]="b.by"
                                dy="0.35em"
                                text-anchor="middle"
                                [attr.font-size]="11.5 * k()"
                                font-weight="650"
                                [attr.fill]="b.unsure ? b.col : '#fff'"
                              >
                                {{ b.label }}
                              </text>
                            </g>
                          </g>
                        }
                      </svg>
                    }
                  }
                  <!-- a tag at each photo's bottom-left, kept at screen size while zoomed (scale k), hidden while a box is active -->
                  @for (t of tags(); track t.key) {
                    <div
                      aria-hidden="true"
                      class="pointer-events-none absolute origin-bottom-left"
                      [style.left]="t.left"
                      [style.bottom]="t.bottom"
                      [style.transform]="'scale(' + k() + ')'"
                      [style.opacity]="active() !== null ? 0 : 1"
                      style="transition: opacity 200ms"
                    >
                      <span class="stage-tip m-2 flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11.5px] leading-none whitespace-nowrap" [style.max-width.px]="t.maxW">
                        <span class="truncate font-medium">{{ t.name }}</span>
                        @if (t.both) {<span class="shrink-0 opacity-60">{{ t.words }}</span>}
                      </span>
                    </div>
                  }
                  @if (lit() && loaded() === ph.image) {
                    @for (key of [lit()!.join()]; track key) {
                      <div class="claim-box" [style]="boxStyle(lit()!, 0.004)"></div>
                    }
                  }
                </div>
                @if (analyzing()) {
                  <div class="pointer-events-none absolute inset-0 bg-[rgb(14_17_23/0.38)]">
                    <div class="stage-tip absolute bottom-3 left-3 flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-[12px]">
                      <svg lucideLoaderCircle class="size-3.5 animate-spin text-current"></svg> Reading this photo on the local model
                    </div>
                    <div class="stage-progress absolute inset-x-0 bottom-0 h-[2px]"></div>
                  </div>
                }
                @if (activeObs(); as ao) {
                  <div class="stage-tip anim-fade pointer-events-none absolute right-3 bottom-3 left-3 flex items-center gap-2 rounded-lg px-3 py-2 text-[12px]">
                    <span uiAreaBadge [n]="active()! + 1" [sev]="ao.severity" [unsure]="ao.check === 'unsure'"></span>
                    <span class="truncate">
                      <b class="font-semibold">{{ titleCase(ao.component) }}</b> · {{ titleCase(ao.damage_type) }} · {{ ao.severity }}
                      @if (ao.check === "unsure") {<span class="opacity-70"> · not confirmed close up</span>}
                      @if (activePanel(); as ap) {<span class="opacity-70"> · {{ ap.name.toLowerCase() }}</span>}
                    </span>
                  </div>
                }
              </div>
              @if (photos().length > 1) {
                <button
                  type="button"
                  aria-label="Previous photo"
                  (click)="step(-1)"
                  class="stage-btn press absolute top-1/2 left-2 hidden size-9 -translate-y-1/2 place-items-center rounded-full sm:grid"
                >
                  <svg lucideChevronLeft class="size-5"></svg>
                </button>
                <button
                  type="button"
                  aria-label="Next photo"
                  (click)="step(1)"
                  class="stage-btn press absolute top-1/2 right-2 hidden size-9 -translate-y-1/2 place-items-center rounded-full sm:grid"
                >
                  <svg lucideChevronRight class="size-5"></svg>
                </button>
              }
            </div>

            <div class="stage-bar flex flex-wrap items-center gap-x-4 gap-y-1 border-t px-3.5 py-2 text-[11.5px] opacity-90">
              @for (e of sevEntries; track e[0]) {
                <span class="inline-flex items-center gap-1.5">
                  <span class="size-2 rounded-full" [style.background]="e[1]"></span> {{ titleCase(e[0]) }}
                </span>
              }
              @if (anyUnsure()) {
                <span class="inline-flex items-center gap-1.5">
                  <span class="size-2 rounded-full shadow-[inset_0_0_0_1.5px_#aeb5c2]"></span> Not confirmed close up
                </span>
              }
              <span class="ml-auto hidden opacity-70 sm:inline">Click an area to zoom · ← → for the next photo</span>
            </div>
          </div>
        </div>

        <!-- the answer, the decision, what else to know with the source, then how it was found, folded (calm review,
             2 Dec 2026: one look gives the verdict and its buttons; provenance, marked areas and the model sit in Details) -->
        <aside class="v-panel card flex min-w-0 flex-col divide-y divide-line overflow-hidden" aria-label="This photo">
          <div class="px-5 pt-4 pb-4">
            <div class="flex min-h-[24px] items-center gap-2">
              @if (analyzing()) {
                <span uiVerdict tone="neutral">Being read</span>
              } @else {
                <ui-group-verdict [p]="ph" boxClass="shrink-0" />
              }
              @if (ph.area) {
                <span class="min-w-0 truncate text-[12.5px] text-fg-2" [attr.title]="titleCase(ph.area)">{{ titleCase(ph.area) }}</span>
              }
              <span class="ml-auto shrink-0"><ui-decision-pill [p]="ph" /></span>
            </div>

            @if (analyzing()) {
              <p class="mt-3 text-[14px] leading-relaxed text-fg-2">The local vision model is describing what it can see. A photo takes about half a minute on this GPU.</p>
            } @else if (failed()) {
              <ui-notice tone="danger" class="mt-3">The photo could not be read. Reprocess it from the Documents tab.</ui-notice>
            } @else if (!a()) {
              <p class="mt-3 text-[14px] text-fg-2">Waiting for the vision model.</p>
            } @else {
              <p [class]="cx('mt-3 text-[15px] leading-[1.55] text-pretty', rejected() ? 'text-fg-2' : 'text-fg')">
                {{ ph.verdict ? verdictBody(ph.verdict) : a()!.summary || "No reading for this photo." }}
              </p>
              @if (shownAgreement()) {
                <p class="mt-2 flex items-start gap-1.5 text-[12.5px] leading-snug text-fg-2">
                  @if (group() === "damage" && agreementConfirmed()) {
                    <svg lucideCircleCheck class="mt-px size-3.5 shrink-0 text-ok" aria-hidden="true"></svg>
                  } @else if (group() === "look") {
                    <svg lucideCircleDashed class="mt-px size-3.5 shrink-0 text-warn" aria-hidden="true"></svg>
                  } @else {
                    <span aria-hidden="true" class="mt-[5px] size-1.5 shrink-0 rounded-full bg-fg-3"></span>
                  }
                  <span>{{ shownAgreement() }}</span>
                </p>
              }
            }
          </div>

          @if (canReview() && ph.output_id && a()) {
            <div class="flex flex-wrap items-center gap-2 bg-surface-2 px-5 py-3">
              @if (status() !== "accepted") {
                <button uiButton size="sm" [loading]="doing('accept')" [disabled]="busy()" (click)="act('accept')">
                  <svg lucideCheck class="size-3.5"></svg> Looks right
                </button>
              }
              @if (status() !== "rejected" && group() !== "context") {
                <button uiButton size="sm" variant="secondary" [disabled]="busy()" (click)="ask.set('reject')">No damage here</button>
              }
              @if (drawn().length > 0 && !rejected()) {
                <button uiButton size="sm" variant="ghost" [disabled]="busy()" [attr.aria-pressed]="editing()" (click)="toggleEdit()">
                  <svg lucidePencil class="size-3.5"></svg> {{ editing() ? "Done" : "Edit" }}
                </button>
              }
              @if (status() !== "unreviewed") {
                <button uiButton size="sm" variant="ghost" class="ml-auto" [loading]="doing('reset')" [disabled]="busy()" (click)="act('reset')">
                  <svg lucideRotateCcw class="size-3.5"></svg> Undo
                </button>
              }
            </div>
          }

          @if (src() || flagged().length > 0) {
            <div class="space-y-2.5 px-5 py-3.5">
              @if (ph.caption_mismatch && src()?.caption) {
                <figure class="rounded-lg bg-warn-soft px-3 py-2.5">
                  <figcaption class="text-[12px] font-medium text-warn">The file's caption does not fit what the photo shows</figcaption>
                  <blockquote class="mt-1 text-[13px] text-fg">“{{ src()!.caption }}”</blockquote>
                  @if (a()?.caption_note) {<p class="mt-1 text-[12px] text-fg-2">{{ a()!.caption_note }}</p>}
                </figure>
              }
              @for (sg of flagged(); track sg.code) {
                <p class="flex items-start gap-1.5 text-[12.5px] leading-snug text-warn">
                  <svg lucideTriangleExclamationPoint class="mt-px size-3.5 shrink-0" aria-hidden="true"></svg>
                  <span>
                    <b class="font-medium">{{ signalTitle(sg.code) }}.</b>&ngsp;<span class="text-fg-2">{{ sg.message }}</span>
                  </span>
                </p>
              }
              @if (src(); as sr) {
                <div class="flex min-w-0">
                  <ui-proof-chip
                    [refs]="srcRefs()"
                    title="Where this photo is printed"
                    [value]="sr.caption || null"
                    [label]="shortName(sr.parent_filename ?? 'File') + ' · p.' + sr.page"
                    btnClass="max-w-full [&>span]:truncate"
                  />
                </div>
              }
            </div>
          }

          @if (a(); as an) {
            <div class="divide-y divide-line px-4">
              @for (dk of [discKey()]; track dk) {
                <section uiDisclosure plain [defaultOpen]="v5() && differs() > 0" title="Texts vs this photo" [summary]="textsSummary()">
                  <ng-template uiLazy>
                    <div class="px-1 pb-2">
                      <ui-photo-claims [claimId]="claimId()" [documentId]="ph.document_id" [lit]="lit()" (light)="lit.set($event)" />
                    </div>
                  </ng-template>
                </section>
              }

              <!-- held open while editing: the marked areas are where an area is set aside -->
              <section uiDisclosure plain title="Details" [summary]="detailsSummary() || undefined" [open]="editing() || detailsOpen()" (openChange)="detailsOpen.set($event)">
                <ng-template uiLazy>
                  <div class="space-y-5 px-1 pb-2">
                    @if (src(); as sr) {
                      <p class="text-[12.5px] text-fg-2">Photo {{ sr.k }} of {{ sr.of }} on page {{ sr.page }} of {{ sr.parent_filename ?? "its file" }}.</p>
                    }
                    @if (obs().length > 0) {
                      <section aria-label="Marked areas">
                        <div class="flex items-baseline justify-between gap-2">
                          <h4 [class]="sub">Marked areas <span class="font-normal text-fg-3 tabular-nums">{{ drawn().length }}</span></h4>
                          @if (editing()) {<span class="text-[11.5px] text-fg-3">Set aside an area that is not damage</span>}
                        </div>
                        <ul class="-mx-2 mt-1.5 space-y-0.5">
                          @for (it of areaItems(); track it.key) {
                            @if (it.kind === "head") {
                              <li [class]="'flex items-baseline justify-between gap-2 px-2 pb-0.5 text-[12px] ' + (it.p.k > 1 ? 'pt-2.5' : 'pt-1')">
                                <span class="font-medium text-fg-2">{{ it.p.name }}</span>
                                @if (it.none) {<span class="text-fg-3">{{ panelWords(0, it.p.group) }}</span>}
                              </li>
                            } @else {
                              <li class="flex items-start gap-1">
                                <button
                                  type="button"
                                  [disabled]="it.off"
                                  (mouseenter)="hover.set(it.i)"
                                  (mouseleave)="hover.set(null)"
                                  (focusin)="hover.set(it.i)"
                                  (focusout)="hover.set(null)"
                                  (click)="it.o.bbox && toggleFocus(it.i)"
                                  [attr.aria-pressed]="focus() === it.i"
                                  [attr.title]="areaTitle(it.i, it.o, it.off)"
                                  [class]="areaCls(it.i, it.off)"
                                >
                                  <span uiAreaBadge [n]="it.i + 1" [sev]="it.o.severity" [unsure]="it.o.check === 'unsure'" [off]="it.off"></span>
                                  <span class="min-w-0 flex-1">
                                    <span class="flex items-baseline gap-2">
                                      <span [class]="cx('truncate text-[13.5px] font-medium text-fg', it.off && 'line-through decoration-fg-3')">
                                        {{ titleCase(it.o.component) }} · {{ titleCase(it.o.damage_type) }}
                                      </span>
                                      <span class="ml-auto shrink-0 text-[12px] text-fg-3">{{ it.o.severity }}</span>
                                    </span>
                                    @if (it.o.description && !it.off) {<span class="mt-0.5 line-clamp-2 block text-[12.5px] text-fg-2">{{ it.o.description }}</span>}
                                    @if (it.o.also && it.o.also.length > 0 && !it.off) {
                                      <span class="mt-0.5 block text-[12px] text-fg-3">Could also be {{ alsoText(it.o) }}</span>
                                    }
                                    @if (it.words) {
                                      <span [class]="cx('mt-1 flex items-center gap-1 text-[11.5px]', it.o.check === 'unsure' && !it.off ? 'text-warn' : 'text-fg-3')">
                                        @if (it.o.check === "unsure" && !it.off) {
                                          <svg lucideCircleDashed class="size-3" aria-hidden="true"></svg>
                                        } @else if (it.o.check === "kept" && !it.off) {
                                          <svg lucideCheck class="size-3" aria-hidden="true"></svg>
                                        }
                                        {{ it.words }}
                                      </span>
                                    }
                                  </span>
                                </button>
                                @if (editing() && !it.off) {
                                  <button uiButton size="sm" variant="secondary" class="mt-1.5 shrink-0" (click)="ask.set({ n: it.i })">Not damage</button>
                                }
                              </li>
                            }
                          }
                        </ul>
                      </section>
                    }
                    <section aria-label="How the AI read this">
                      <h4 [class]="sub">How the AI read this</h4>
                      <div class="mt-2 space-y-4">
                        @if (ph.checks.length) {<ol uiPhotoSteps [checks]="ph.checks"></ol>}
                        @if (an.copy_of) {<p class="text-[12.5px] text-fg-2">The same picture as a photo already read, so its result is reused and not sent to review.</p>}
                        @if (withheldText()) {<p class="text-[12.5px] text-fg-2">{{ withheldText() }}</p>}
                        <dl class="divide-y divide-line">
                          <div uiKv label="Reading">{{ an.pipeline === "v5" ? "photo-v5" : "photo-v3" }}</div>
                          @if (ph.model) {
                            <div uiKv label="Model"><span class="font-mono text-[12px]">{{ ph.model }}</span></div>
                          }
                          @if (an.image_quality) {<div uiKv label="Image quality">{{ titleCase(an.image_quality) }}</div>}
                          @if (an.subject) {<div uiKv label="Subject">{{ an.subject }}</div>}
                        </dl>
                        @if (len(an.limitations) > 0) {
                          <div>
                            <div [class]="sub">Limitations</div>
                            <ul class="mt-1 list-disc space-y-0.5 pl-4 text-[12.5px] text-fg-2">
                              @for (l of an.limitations; track $index) {<li>{{ l }}</li>}
                            </ul>
                          </div>
                        }
                        <p class="text-[12px] text-fg-3">{{ footnote() }}</p>
                        @if (an.context?.text) {
                          <div>
                            <div [class]="sub">Context given to the model</div>
                            <p class="mt-1 text-[12px] whitespace-pre-line text-fg-2">{{ an.context!.text }}</p>
                          </div>
                        }
                      </div>
                    </section>
                    <section aria-label="Photo details">
                      <h4 [class]="sub">Photo details</h4>
                      <div class="mt-1 space-y-3">
                        <dl class="divide-y divide-line">
                          <div uiKv label="Captured">{{ exif()?.captured_at ? exifTime(exif()!.captured_at!) : "Not recorded" }}</div>
                          <div uiKv label="Camera">{{ camera() }}</div>
                          <div uiKv label="Software">{{ exif()?.software || "None recorded" }}</div>
                          <div uiKv label="Location">
                            @if (gps(); as g) {
                              <span class="inline-flex items-center gap-1">
                                <svg lucideMapPin class="size-3.5 text-fg-3"></svg>
                                {{ g }}
                              </span>
                            } @else {
                              Not recorded
                            }
                          </div>
                          <div uiKv label="Pixels">{{ exif()?.width && exif()?.height ? exif()!.width + " × " + exif()!.height : "—" }}</div>
                          <div uiKv label="Sharpness">{{ sharpness() }}</div>
                          <div uiKv label="Exposure">{{ exposure() }}</div>
                          <div uiKv label="Image hash">
                            @if (ph.meta?.phash) {<span class="font-mono text-[11.5px]">{{ ph.meta!.phash }}</span>} @else {—}
                          </div>
                        </dl>
                        @if (signals().length > 0) {
                          <div>
                            <div [class]="sub">Review signals</div>
                            <ul class="mt-1.5 space-y-1.5">
                              @for (sg of signals(); track sg.code) {
                                <li class="text-[12.5px]">
                                  <span [class]="cx('font-medium', sg.severity === 'review' ? 'text-warn' : 'text-fg')">{{ signalTitle(sg.code) }}</span>
                                  <span class="text-fg-2"> · {{ sg.message }}</span>
                                </li>
                              }
                            </ul>
                            <p class="mt-1.5 text-[12px] text-fg-3">Signals are prompts for review, not findings of misconduct.</p>
                          </div>
                        }
                      </div>
                    </section>
                  </div>
                </ng-template>
              </section>
            </div>
          }
        </aside>

        @if (s.has("below")) {
          <div class="v-groups min-w-0"><ng-content select="[slot=below]" /></div>
        }

        <ui-reason-modal
          [open]="ask() === 'reject'"
          [title]="'No damage here: ' + ph.filename"
          confirmLabel="Record no damage"
          confirmVariant="danger"
          description="The photo's marked areas are left out of the checks. The AI reading stays in the history, and you can undo this."
          [busy]="busy()"
          [error]="ask() === 'reject' ? review.error() : null"
          (close)="ask.set(null)"
          (confirm)="act('reject', $event.reason)"
        />
        <ui-reason-modal
          [open]="!!askBox()"
          [title]="askTitle()"
          confirmLabel="Set aside"
          description="This area is left out of the checks and of the photo's severity. The AI reading stays in the history, and the audit trail records who set it aside and why."
          [busy]="dismiss.isPending()"
          [error]="askBox() ? dismiss.error() : null"
          (close)="ask.set(null)"
          (confirm)="setAside($event.reason)"
        />
      </div>
    } @else {
      <ui-empty title="No photos yet">
        <svg lucideCamera slot="icon" class="size-6"></svg>
        Upload damage photos on the Documents tab.
      </ui-empty>
    }
  `,
})
export class PhotoViewer {
  readonly claimId = input.required<string>();
  /** In page order: the arrows and ← → step through them. */
  readonly photos = input.required<PhotoT[]>();
  readonly canReview = input.required<boolean>();
  readonly selected = input<string | null | undefined>();
  /** React's onSelect: a photo was picked (an arrow, ← →). */
  readonly picked = output<string>();

  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);

  private readonly lens = injectEvidence();
  private readonly jobs = injectJobs(() => this.claimId());
  protected readonly review = injectReview(() => this.claimId());
  protected readonly dismiss = injectDismissBox(() => this.claimId());
  private readonly ev = injectPhotoEvidence(() => this.claimId());

  protected readonly cx = cx;
  protected readonly sub = sub;
  protected readonly titleCase = titleCase;
  protected readonly verdictBody = verdictBody;
  protected readonly shortName = shortName;
  protected readonly exifTime = exifTime;
  protected readonly panelWords = panelWords;
  protected readonly boxStyle = boxStyle;
  protected readonly sevEntries = Object.entries(SEV_COLOR);

  private readonly own = signal<string | null>(null);
  protected readonly wanted = computed(() => this.selected() ?? this.own());
  protected readonly idx = computed(() => {
    const w = this.wanted();
    return Math.max(0, this.photos().findIndex((p) => p.document_id === w));
  });
  protected readonly photo = computed<PhotoT | undefined>(() => this.photos()[this.idx()]);
  private readonly docId = computed(() => this.photo()?.document_id);

  // another photo: drop the zoom, the lit claim and edit mode (they reset as soon as the photo changes)
  protected readonly hover = linkedSignal<string | undefined, number | null>({ source: this.docId, computation: () => null });
  protected readonly focus = linkedSignal<string | undefined, number | null>({ source: this.docId, computation: () => null });
  // the region a text's claim is about, lit while the claim is hovered or focused (PhotoClaims)
  protected readonly lit = linkedSignal<string | undefined, number[] | null>({ source: this.docId, computation: () => null });
  protected readonly editing = linkedSignal<string | undefined, boolean>({ source: this.docId, computation: () => false });
  protected readonly showBoxes = signal(true);
  // the folded Details (provenance, marked areas, the model, photo details): kept as set from photo to photo
  protected readonly detailsOpen = signal(false);
  protected readonly ask = signal<null | "reject" | { n: number }>(null);
  protected readonly ratio = signal(4 / 3);
  protected readonly loaded = signal("");
  protected readonly size = signal({ w: 0, h: 0 });
  private readonly frame = viewChild<ElementRef<HTMLDivElement>>("frame");
  private readonly stage = viewChild<ElementRef<HTMLDivElement>>("stage");

  protected readonly a = computed(() => this.photo()?.analysis ?? null);
  protected readonly obs = computed(() => this.a()?.observations ?? []);
  private readonly gone = computed(() => new Set(this.photo()?.dismissed ?? []));
  protected readonly drawn = computed(() => this.obs().map((o, i) => ({ i, o })).filter((x) => !this.gone().has(x.i)));
  private readonly running = computed(() => {
    const id = this.docId();
    return (this.jobs.data() ?? []).some((j) => isActive(j) && j.document_id === id);
  });
  protected readonly analyzing = computed(() => {
    const p = this.photo();
    return !!p && !this.a() && (this.running() || p.status === "processing" || p.status === "uploaded");
  });
  protected readonly failed = computed(() => !this.a() && !this.analyzing() && this.photo()?.status === "failed");
  protected readonly status = computed(() => this.photo()?.review_status ?? "unreviewed");
  protected readonly rejected = computed(() => this.status() === "rejected");
  protected readonly group = computed(() => this.photo()?.group ?? (this.a() ? (this.obs().length ? "damage" : "context") : null));
  protected readonly anyUnsure = computed(() => this.drawn().some((x) => x.o.check === "unsure"));

  // Zoom to the focused box: scale about the top-left, then translate so the box centre lands mid-frame.
  private readonly zoom = computed(() => {
    const f = this.focus();
    return focusZoom(f !== null ? this.obs()[f]?.bbox : null);
  });
  protected readonly transform = computed(() => {
    const z = this.zoom();
    return `translate(${z.tx * 100}%, ${z.ty * 100}%) scale(${z.s})`;
  });
  protected readonly k = computed(() => 1 / this.zoom().s);
  protected readonly active = computed(() => this.hover() ?? this.focus());
  protected readonly activeObs = computed(() => {
    const i = this.active();
    return i !== null ? this.obs()[i] : undefined;
  });
  protected readonly signals = computed(() => this.photo()?.meta?.signals ?? []);
  protected readonly flagged = computed(() => this.signals().filter((x) => x.severity === "review"));
  protected readonly exif = computed(() => this.photo()?.meta?.exif);
  protected readonly src = computed(() => this.photo()?.source ?? null);
  protected readonly srcRefs = computed(() => {
    const src = this.src();
    return src ? [{ document_id: src.parent_id, page: src.page, bbox: src.bbox, lines: src.caption_lines }] : [];
  });
  private readonly withheld = computed(() => this.a()?.withheld ?? []);

  // a collage read photo by photo: dividers, a tag per photo, the other photos dimmed while a box is active
  protected readonly panels = computed(() => panelsOf(this.a()));
  protected readonly multi = computed(() => this.panels().length > 1);
  protected readonly seams = computed(() => (this.multi() ? seamsOf(this.panels()) : { v: [] as Seam[], h: [] as Seam[] }));
  protected readonly activePanel = computed(() => {
    const o = this.activeObs();
    return this.multi() && o?.panel ? this.panels().find((p) => p.k === o.panel) : undefined;
  });
  protected readonly overlay = computed(() => this.showBoxes() && this.multi() && this.loaded() === this.photo()?.image && this.size().w > 0);
  protected readonly viewBox = computed(() => `0 0 ${this.size().w} ${this.size().h}`);
  protected readonly boxesCls = computed(() => cx("absolute inset-0 size-full overflow-visible", this.rejected() && "opacity-45"));

  protected readonly boxes = computed<BoxView[]>(() => {
    const { w: W, h: H } = this.size();
    const k = this.k();
    const active = this.active();
    const out: BoxView[] = [];
    this.drawn().forEach(({ i, o }, j) => {
      if (!o.bbox || o.bbox.length < 4) return;
      const [x0, y0, x1, y1] = o.bbox;
      const x = x0 * W;
      const y = y0 * H;
      const on = active === i;
      out.push({
        i,
        j,
        x,
        y,
        w: Math.max(4, (x1 - x0) * W),
        h: Math.max(4, (y1 - y0) * H),
        col: sevColor(o.severity),
        on,
        dim: active !== null && !on,
        unsure: o.check === "unsure",
        bx: Math.max(x, 13 * k),
        by: Math.max(y, 13 * k),
        label: i + 1,
      });
    });
    return out;
  });

  protected readonly tags = computed<TagView[]>(() => {
    if (!this.overlay()) return [];
    const { w: W } = this.size();
    const drawn = this.drawn();
    return this.panels().map((p) => {
      const [x0, , x1, y1] = p.rect;
      // a narrow photo (a phone, three photos in a row) drops the count, then "photo", rather than cut a word
      const words = panelWords(drawn.filter((x) => x.o.panel === p.k).length, p.group);
      const room = (x1 - x0) * W - 16 - 22; // the tag's margin, then its padding
      const whole = tagWidth(p.name, 500);
      const name = whole <= room ? p.name : p.name.replace(/ photo$/i, "");
      const both = whole + 6 + tagWidth(words) <= room;
      return { key: `t-${p.k}`, left: `${x0 * 100}%`, bottom: `${(1 - y1) * 100}%`, maxW: Math.max(48, (x1 - x0) * W - 16), name, words, both };
    });
  });

  // ---- what the texts say against this photo (claims-v2)
  private readonly evp = computed(() => {
    const id = this.docId();
    return this.ev.data()?.photos.find((x) => x.document_id === id || x.copies.some((c) => c.document_id === id));
  });
  protected readonly v5 = computed(() => this.ev.data()?.mode === "v5");
  // claims-v2: only flags count as differing: the photo's flagged statements, and the statements about a set of photos
  // read together that the photos differ from (a photo inside such a set is read with the others, never on its own)
  protected readonly differs = computed(() => {
    const evp = this.evp();
    const notSeen = evp?.counts?.not_supported ?? 0;
    if (!this.v5()) return notSeen;
    const setFlags = evp
      ? (this.ev.data()?.sets ?? []).filter((s) => s.verdict === "set_not_supported" && s.scope !== "each" && s.members.includes(evp.document_id)).length
      : 0;
    return (evp?.claims.filter((c) => c.flag).length ?? 0) + setFlags;
  });
  protected readonly discKey = computed(() => (this.v5() && this.differs() > 0 ? "differs" : "quiet"));
  // "9 statements checked, none differs" once a full check is current (calm review, 2 Dec 2026): the panel's one line
  protected readonly textsSummary = computed(() => {
    const evp = this.evp();
    if (!evp) return undefined;
    const v5 = this.v5();
    const differs = this.differs();
    const checkedN = v5 ? evp.claims.filter((c) => c.verdict !== "not_checked").length : evp.claims.length;
    const settled = v5 && evp.check === "full" && !evp.job && !evp.stale;
    return checkedN
      ? `${checkedN} statement${checkedN === 1 ? "" : "s"} checked${differs ? ` · ${differs} ${v5 ? (differs === 1 ? "differs" : "differ") : "not seen"}` : settled ? ", none differs" : ""}`
      : evp.texts.length
        ? `${evp.texts.length === 1 ? "One text" : `${evp.texts.length} texts`} describe it`
        : "No text describes it";
  });
  protected readonly detailsSummary = computed(() => {
    const exif = this.exif();
    const text = [
      this.drawn().length ? `${this.drawn().length} marked area${this.drawn().length === 1 ? "" : "s"}` : null,
      exif?.captured_at ? `taken ${exifTime(exif.captured_at)}` : null,
    ]
      .filter(Boolean)
      .join(" · ");
    return text.charAt(0).toUpperCase() + text.slice(1);
  });

  protected readonly busy = computed(() => this.review.isPending());
  protected doing(x: string) {
    return this.busy() && this.review.variables()?.action === x;
  }
  protected readonly askBox = computed(() => {
    const a = this.ask();
    return a && typeof a === "object" ? this.obs()[a.n] : null;
  });
  protected readonly askTitle = computed(() => {
    const b = this.askBox();
    const a = this.ask();
    return b && a && typeof a === "object" ? `Not damage: area ${a.n + 1}, ${titleCase(b.component).toLowerCase()} · ${titleCase(b.damage_type).toLowerCase()}` : "";
  });
  // how the steps agree, unless it only repeats the verdict (a photo that needs a look gives its reason in both)
  private readonly agreement = computed(() => {
    const ag = this.photo()?.agreement;
    return ag ? ag.replace(/\s*\(photo-v\d+\)/g, "") : "";
  });
  protected readonly agreementConfirmed = computed(() => /confirmed close up/i.test(this.agreement()));
  protected readonly shownAgreement = computed(() => {
    const norm = (t: string) => t.toLowerCase().replace(/[.\s]+$/, "").trim();
    const v = this.photo()?.verdict;
    const ag = this.agreement();
    return ag && (!v || norm(verdictBody(v)) !== norm(ag)) ? ag : "";
  });

  // ---- the folded Details
  protected readonly areaItems = computed<AreaItem[]>(() => {
    const all = this.obs().map((o, i) => ({ i, o }));
    const gone = this.gone();
    const row = ({ i, o }: { i: number; o: Observation }): AreaItem => {
      const off = gone.has(i);
      return { kind: "row", key: `r${i}`, i, o, off, words: off ? "Set aside by a reviewer" : boxWords(o) };
    };
    if (!this.multi()) return all.map(row);
    const panels = this.panels();
    return [
      ...panels.flatMap((p) => {
        const rows = all.filter(({ o }) => o.panel === p.k);
        return [{ kind: "head", key: `p${p.k}`, p, none: !rows.length } as AreaItem, ...rows.map(row)];
      }),
      // a box with no photo of the list (not expected): listed last, without a heading
      ...all.filter(({ o }) => !panels.some((p) => p.k === o.panel)).map(row),
    ];
  });
  protected areaCls(i: number, off: boolean) {
    return cx(
      "flex min-w-0 flex-1 gap-3 rounded-lg px-2 py-2 text-left transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-accent disabled:cursor-default",
      off ? "opacity-55" : this.focus() === i ? "bg-accent-soft" : this.hover() === i ? "bg-surface-2" : "",
    );
  }
  protected areaTitle(i: number, o: Observation, off: boolean): string | null {
    return o.bbox && !off ? (this.focus() === i ? "Zoomed in: click to zoom out" : "Zoom to this area") : null;
  }
  protected alsoText(o: Observation) {
    return (o.also ?? []).map((x) => titleCase(x.damage_type).toLowerCase()).join(", ");
  }
  protected readonly withheldText = computed(() => {
    const n = this.withheld().length;
    return n > 0
      ? `The close-up check found no damage in ${n === 1 ? "one more area" : `${n} more areas`} the full read marked. ${n === 1 ? "It is" : "They are"} kept in the audit trail and not shown.`
      : "";
  });
  protected len(x: unknown[] | undefined | null) {
    return x?.length ?? 0;
  }
  protected readonly footnote = computed(() => {
    const a = this.a();
    if (!a) return "";
    const g = a.guardrail_flags?.length ?? 0;
    const m = a.merged_duplicates ?? 0;
    return (
      "Photo readings describe visible damage only: never cause, coverage or safety." +
      (g > 0 ? ` ${g} statement${g === 1 ? " that went" : "s that went"} beyond that ${g === 1 ? "was" : "were"} removed.` : "") +
      (m > 0 ? ` ${m} overlapping area${m === 1 ? " was" : "s were"} merged into the ones shown.` : "") +
      (this.src()?.heading_removed ? " The file's page heading was not used as this photo's caption." : "")
    );
  });
  protected signalTitle(code: string) {
    return SIGNAL_TITLE[code] ?? titleCase(code);
  }
  protected readonly camera = computed(() => [this.exif()?.make, this.exif()?.model].filter(Boolean).join(" ") || "Unknown");
  protected readonly gps = computed(() => {
    const g = this.exif()?.gps;
    return g?.length ? g.map((n) => n.toFixed(4)).join(", ") : "";
  });
  protected readonly sharpness = computed(() => {
    const q = this.photo()?.meta?.quality;
    return q ? `${q.blurry ? "Blurry" : "Sharp"} (${Math.round(q.blur_var)})` : "—";
  });
  protected readonly exposure = computed(() => {
    const q = this.photo()?.meta?.quality;
    return q ? (q.too_dark ? "Too dark" : q.overexposed ? "Overexposed" : "OK") : "—";
  });

  constructor() {
    // the stage frame's size, measured now and whenever it changes
    effect((onCleanup) => {
      const el = this.frame()?.nativeElement;
      this.docId();
      if (!el) return;
      const measure = () => this.size.set({ w: el.clientWidth, h: el.clientHeight });
      const ro = new ResizeObserver(measure);
      ro.observe(el);
      measure();
      onCleanup(() => ro.disconnect());
    });

    // picked from the groups below while the photo is scrolled away: bring it back into view
    effect(() => {
      const el = this.stage()?.nativeElement;
      const w = this.wanted();
      if (!el || !w) return;
      untracked(() => {
        const r = el.getBoundingClientRect();
        if (r.bottom < 120 || r.top > window.innerHeight - 120) el.scrollIntoView({ behavior: prefersReducedMotion() ? "auto" : "smooth", block: "start" });
      });
    });

    hotkey(
      (e) => !e.defaultPrevented && !isTyping(e) && !e.ctrlKey && !e.metaKey && (e.key === "ArrowRight" || e.key === "ArrowLeft"),
      (e) => {
        if (this.photos().length < 2) return;
        e.preventDefault();
        this.step(e.key === "ArrowRight" ? 1 : -1);
      },
    );
  }

  protected select(id: string) {
    this.own.set(id);
    this.picked.emit(id);
  }
  protected step(d: number) {
    const ps = this.photos();
    this.select(ps[(this.idx() + d + ps.length) % ps.length].document_id);
  }
  protected toggleFocus(i: number) {
    this.focus.set(this.focus() === i ? null : i);
  }
  protected toggleEdit() {
    if (!this.editing()) this.detailsOpen.set(true);
    this.editing.set(!this.editing());
  }
  protected openLens() {
    const p = this.photo();
    if (p) this.lens({ refs: [{ document_id: p.document_id, page: 1 }], documentId: p.document_id, title: p.filename });
  }
  protected onLoad(e: Event) {
    const im = e.currentTarget as HTMLImageElement;
    if (im.naturalWidth && im.naturalHeight) this.ratio.set(im.naturalWidth / im.naturalHeight);
    this.loaded.set(this.photo()?.image ?? "");
  }
  protected act(action: "accept" | "reject" | "reset", reason?: string) {
    const id = this.photo()?.output_id;
    if (id) this.review.mutate({ id, action, reason }, { onSuccess: () => this.ask.set(null) });
  }
  protected setAside(reason: string) {
    const id = this.photo()?.output_id;
    const a = this.ask();
    if (id && a && typeof a === "object") this.dismiss.mutate({ outputId: id, n: a.n, reason }, { onSuccess: () => this.ask.set(null) });
  }
}
