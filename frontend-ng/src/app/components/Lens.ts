import { NgTemplateOutlet } from "@angular/common";
import {
  Component,
  computed,
  DestroyRef,
  effect,
  inject,
  Injector,
  input,
  linkedSignal,
  model,
  output,
  signal,
  TemplateRef,
  untracked,
  viewChild,
  ViewContainerRef,
  type ElementRef,
} from "@angular/core";
import type { OverlayRef } from "@angular/cdk/overlay";
import { RouterLink } from "@angular/router";
import { injectQuery } from "@tanstack/angular-query";
import {
  LucideChevronLeft,
  LucideChevronRight,
  LucideExternalLink,
  LucideEye,
  LucideEyeOff,
  LucideFileSearch,
  LucideFocus,
  LucideMaximize2,
  LucideRotateCcw,
  LucideRuler,
  LucideScanSearch,
  LucideX,
  LucideZoomIn,
  LucideZoomOut,
} from "@lucide/angular";
import { listen, presence } from "../core/motion";
import { openLayer } from "../core/overlay";
import { errText, toast } from "../core/toast";
import { injectDismissBox, injectDocs, injectPhotos } from "../hooks";
import { api } from "../lib/api";
import type { DocDetail, LineT, PhotoT, Ref } from "../lib/types";
import { Autofocus } from "../ui/autofocus";
import { Button, IconButton } from "../ui/button";
import { btnClass, cx } from "../ui/cx";
import { Disclosure } from "../ui/disclosure";
import { Pill } from "../ui/pill";
import { Slot } from "../ui/slot";
import { ErrorBox, Loading } from "../ui/states";
import type { EvidenceReq } from "./Evidence";

/* frontend/src/components/Lens.tsx
 * Lens (PRD v2.1 §10.4): the large slide-over every eye / proof button opens. It shows the cited document page or a photo
 * with zoom, pan, fit and reset, a thumbnail strip, the original file, the caption, the AI observation with its limitation,
 * and bounding boxes that are only pointers: a reviewer can hide any of them (view only), or set one aside with a reason,
 * which is stored as an audited correction. The image itself and the AI reading are never changed. */

const uniq = <T>(xs: T[]) => Array.from(new Set(xs));
const docOf = (r: Ref, fallback?: string | null) => r.document_id || fallback || "";
const SEV: Record<string, string> = { minor: "#d4a017", moderate: "#e8862a", severe: "#d64533" };
export const MIN_S = 0.05;
export const MAX_S = 14;

export interface Marker {
  id: string;
  box: number[];
  label: string;
  color: string;
  /** a cited source (the thing the finding is about) rather than other findings on the image */
  focus?: boolean;
  /** photo box index, when the box can be set aside */
  index?: number;
}

export interface View {
  s: number;
  x: number;
  y: number;
}

/** GET /api/documents/{id}/cite (cite-v1): one page read again from the PDF's text layer by rules. Boxes are in the frame
 * the page image is shown in; `lines` carry the cited lines' text without reprinted words; on a drawing, `match` is the
 * label that prints the value, `near` the labels around it and `describe` one line for a person. */
export interface CiteT {
  version: string;
  page: number;
  rotation: number;
  reprints_dropped: number;
  lines: { id: string; box: number[] | null; text: string }[];
  boxes: number[][];
  drawing: { kind: string; label: string; title: string | null } | null;
  match: { text: string; label: string; how: string; box: number[] } | null;
  near: { text: string; box: number[] }[];
  describe: string | null;
}

/** The box that holds all the boxes. */
export const union = (bs: number[][]) => [
  Math.min(...bs.map((b) => b[0])),
  Math.min(...bs.map((b) => b[1])),
  Math.max(...bs.map((b) => b[2])),
  Math.max(...bs.map((b) => b[3])),
];

/** A box (fractions) as absolute-position percentages. */
export const pos = (b: number[]) => ({
  left: `${b[0] * 100}%`,
  top: `${b[1] * 100}%`,
  width: `${(b[2] - b[0]) * 100}%`,
  height: `${(b[3] - b[1]) * 100}%`,
});

/** The view that shows a whole image of `nat` pixels in a box of `size`, with a hair of margin. */
export function fitOf(nat: { w: number; h: number }, size: { w: number; h: number }): View {
  if (!nat.w || !size.w) return { s: 1, x: 0, y: 0 };
  const s = Math.min(size.w / nat.w, size.h / nat.h) * 0.98;
  return { s, x: (size.w - nat.w * s) / 2, y: (size.h - nat.h * s) / 2 };
}

/** The view centred on box `b` (fractions), never smaller than the fit and never past 4x. */
export function focusOf(b: number[], nat: { w: number; h: number }, size: { w: number; h: number }): View {
  const bw = Math.max(0.02, b[2] - b[0]) * nat.w;
  const bh = Math.max(0.02, b[3] - b[1]) * nat.h;
  const s = Math.min(Math.max(Math.min((size.w * 0.7) / bw, (size.h * 0.6) / bh), fitOf(nat, size).s), 4);
  return { s, x: size.w / 2 - ((b[0] + b[2]) / 2) * nat.w * s, y: size.h / 2 - ((b[1] + b[3]) / 2) * nat.h * s };
}

/** Zoom by factor `f` keeping the point (cx, cy) of the box where it is. */
export function zoomOf(v: View, f: number, cx: number, cy: number): View {
  const s = Math.min(MAX_S, Math.max(MIN_S, v.s * f));
  const k = s / v.s;
  return { s, x: cx - (cx - v.x) * k, y: cy - (cy - v.y) * k };
}

const QUALITY_NOTE: Record<string, string> = {
  poor: "Image quality is poor, so a reviewer should treat the reading as unverified.",
  blurry: "The image is blurry, so a reviewer should treat the reading as unverified.",
  low: "Image quality is low, so a reviewer should treat the reading as unverified.",
};

/** The limitation lines for a photo's reading: its own, plus a note when the image quality is poor. */
export function limitsOf(limitations: string[] | undefined, quality: string | undefined): string[] {
  return [...(limitations ?? []), ...(quality && QUALITY_NOTE[quality] ? [QUALITY_NOTE[quality]] : [])];
}

/** One tool button of the Lens toolbar (React ToolBtn): <button uiLensTool title="Zoom in (+)" [on]="x">icon</button>. */
@Component({
  selector: "button[uiLensTool]",
  host: {
    type: "button",
    "[attr.title]": "title()",
    "[attr.aria-label]": "title()",
    "(pointerdown)": "$event.stopPropagation()",
    "[class]": "cls()",
  },
  template: `<ng-content />`,
})
export class LensTool {
  readonly title = input.required<string>();
  readonly on = input(false);
  protected readonly cls = computed(() =>
    cx("press grid size-7 place-items-center rounded-md transition-colors hover:bg-[rgb(255_255_255/0.12)] disabled:opacity-30", this.on() && "bg-[rgb(255_255_255/0.14)]"),
  );
}

/** A titled block of the side column (React Panel): <section uiLensPanel title="Caption" note="…">…</section>. */
@Component({
  selector: "section[uiLensPanel]",
  host: { class: "block border-b border-line px-4 py-3", "[attr.title]": "null" },
  template: `
    <h4 class="mb-1.5 text-[12.5px] font-medium text-fg-3">{{ title() }}</h4>
    @if (note()) {<p class="mb-2 text-xs text-fg-3">{{ note() }}</p>}
    <ng-content />
  `,
})
export class LensPanel {
  readonly title = input.required<string>();
  readonly note = input<string>();
}

/** A drawing (a floor-plan sketch) prints labels and measurements, not rows: what the cited spot is, the labels around
 * it, and that the drawing is context. The text the reader grouped into "lines" there is folded away (cite-v1).
 * <ui-on-the-drawing [cite]="c" [cited]="lines" /> (the host takes no room). */
@Component({
  selector: "ui-on-the-drawing",
  imports: [LucideRuler, Pill, Disclosure, Slot],
  host: { class: "contents" },
  template: `
    <section class="border-b border-line px-4 py-3">
      <h4 class="mb-1.5 flex items-center gap-1.5 text-[12.5px] font-medium text-fg-3">
        <svg lucideRuler class="size-3.5" aria-hidden="true"></svg> On the drawing
      </h4>
      <p class="text-sm text-pretty text-fg">{{ cite().describe ?? "A " + (cite().drawing?.label ?? "drawing") + ", p. " + cite().page }}</p>
      @if (cite().near.length > 0) {
        <div class="mt-2 flex flex-wrap items-center gap-1.5">
          <span class="text-xs text-fg-3">Next to</span>
          @for (n of cite().near; track n.text) {
            <span uiPill tone="slate">{{ n.text }}</span>
          }
        </div>
      }
      <div class="mt-2.5 rounded-lg bg-surface-2 px-3 py-2 text-xs text-pretty text-fg-2">
        <span class="font-medium text-fg">Used as context. </span>A drawing prints labels and measurements, not priced lines, so none of its labels is
        counted as a line.
      </div>
    </section>
    @if (cited().length > 0) {
      <div class="border-b border-line px-3 py-0.5">
        <section uiDisclosure plain bodyClass="px-1 pb-2">
          <span slot="title" class="text-[12.5px] font-normal text-fg-3">Text as read</span>
          <span slot="summary" class="font-mono text-[11px]">{{ ids() }}</span>
          <ul class="space-y-1">
            @for (l of cited(); track l.id) {
              <li class="text-[13px] text-pretty text-fg-2">{{ l.text }}</li>
            }
          </ul>
        </section>
      </div>
    }
  `,
})
export class OnTheDrawing {
  readonly cite = input.required<CiteT>();
  readonly cited = input.required<LineT[]>();
  protected readonly ids = computed(() => this.cited().map((l) => l.id).join(", "));
}

/** The side column of the Lens (React Side): the value shown, the photo's caption / observation / marked areas / source,
 * the cited text, the original file and how the item was found. `hidden` (two-way) holds the boxes hidden in this view. */
@Component({
  selector: "ui-lens-side",
  imports: [
    NgTemplateOutlet,
    RouterLink,
    LucideEye,
    LucideEyeOff,
    LucideFileSearch,
    LucideExternalLink,
    IconButton,
    Button,
    Autofocus,
    Disclosure,
    LensPanel,
    OnTheDrawing,
  ],
  host: { class: "block w-full shrink-0 border-t border-line bg-surface lg:w-[340px] lg:overflow-y-auto lg:border-t-0 lg:border-l scroll-thin" },
  template: `
    @if (req().value || req().detail) {
      <section class="space-y-0.5 border-b border-line bg-surface-2 px-4 py-3 text-sm">
        @if (req().value) {
          <div>
            <span class="text-fg-3">Value shown: </span>
            <span class="num font-medium text-fg">{{ req().value }}</span>
          </div>
        }
        @if (req().detail) {<p class="text-fg-2">{{ req().detail }}</p>}
      </section>
    }
    @if (isImage()) {
      <section uiLensPanel title="Caption">
        @if (caption()) {
          <p class="text-sm text-pretty text-fg">{{ caption() }}</p>
        } @else {
          <p class="text-sm text-fg-3">No caption was supplied with this image.</p>
        }
        @if (a()?.caption_note) {<p class="mt-1 text-xs text-fg-3">{{ a()?.caption_note }}</p>}
      </section>
      <section uiLensPanel title="AI observation">
        @if (a(); as an) {
          <p class="text-sm text-pretty text-fg">{{ photo()?.verdict || an.summary || "No observation recorded." }}</p>
          @if (an.summary && photo()?.verdict && an.summary !== photo()?.verdict) {
            <p class="mt-1 text-xs text-pretty text-fg-2">{{ an.summary }}</p>
          }
          @if (photo()?.area || an.area) {<p class="mt-1 text-xs text-fg-3">Area: {{ photo()?.area || an.area }}</p>}
        } @else {
          <p class="text-sm text-fg-3">This image has not been read yet.</p>
        }
        <div class="mt-2 rounded-lg bg-surface-2 px-3 py-2 text-xs text-pretty text-fg-2">
          <span class="font-medium text-fg">Limitation. </span>
          {{ limits().length ? limits().join(" ") : "A visual description only." }} It does not show cause, age, dimensions, coverage or safety.
          @if (limits().length > 0) {<span class="mt-1 block font-medium text-warn">Route to review.</span>}
        </div>
      </section>
      @if (boxes().length > 0) {
        <section uiLensPanel [title]="'Marked areas (' + boxes().length + ')'" note="Pointers to what the observation is about. Hiding one only changes this view.">
          <ul class="space-y-1.5">
            @for (m of boxes(); track m.id) {
              <li class="rounded-lg bg-surface-2 px-2.5 py-1.5">
                <div class="flex items-center gap-2">
                  <span aria-hidden="true" class="size-2.5 shrink-0 rounded-full" [style.background]="m.color"></span>
                  <span [class]="labelCls(m.id)" [attr.title]="m.label">{{ m.label }}</span>
                  <button uiIconButton [title]="hidden().has(m.id) ? 'Show this box' : 'Hide this box'" (click)="toggle(m.id)" class="!size-7">
                    @if (hidden().has(m.id)) {
                      <svg lucideEyeOff class="size-3.5"></svg>
                    } @else {
                      <svg lucideEye class="size-3.5"></svg>
                    }
                  </button>
                  @if (photo()?.output_id) {
                    <button type="button" class="link text-xs" (click)="ask(m.id)">Not damage</button>
                  }
                </div>
                @if (asking() === m.id) {
                  <form class="mt-1.5 flex gap-1.5" (submit)="$event.preventDefault(); setAside(m)">
                    <input
                      class="input !py-1 text-[13px]"
                      uiAutofocus
                      placeholder="Reason (kept in the audit trail)"
                      [value]="reason()"
                      (input)="reason.set($any($event.target).value)"
                    />
                    <button uiButton variant="secondary" size="sm" type="submit" [disabled]="!reason().trim() || dismiss.isPending()">Set aside</button>
                  </form>
                }
              </li>
            }
          </ul>
        </section>
      }
      <section uiLensPanel title="Source">
        <dl class="grid grid-cols-[88px_minmax(0,1fr)] gap-x-2 gap-y-1 text-[13px]">
          <dt class="text-fg-3">File</dt>
          <dd class="truncate text-fg" [attr.title]="filename()">{{ filename() }}</dd>
          <dt class="text-fg-3">Image</dt>
          <dd class="text-fg">{{ imageText() }}</dd>
          <dt class="text-fg-3">Uploaded as</dt>
          <dd class="truncate text-fg">{{ uploadedAs() }}</dd>
          @if (exif()?.captured_at && !edited()) {
            <dt class="text-fg-3">Captured</dt>
            <dd class="text-fg">{{ captured() }}</dd>
          }
        </dl>
        @if (exif()?.captured_at && edited()) {
          <p class="mt-1.5 text-xs text-fg-3">Capture date not shown: the file's metadata raised a review signal.</p>
        }
      </section>
    }
    @if (!isImage() && cite()?.drawing) {
      <ui-on-the-drawing [cite]="cite()!" [cited]="cited()" />
    }
    @if (!isImage() && !cite()?.drawing && cited().length > 0) {
      <section uiLensPanel title="Cited text">
        <ul class="space-y-1">
          @for (l of cited(); track l.id) {
            <li class="flex gap-2 text-sm">
              <span class="w-16 shrink-0 pt-0.5 font-mono text-xs text-fg-3">{{ l.id }}</span>
              <span class="text-fg">{{ l.text }}</span>
              @if (l.conf !== null && l.conf !== undefined) {
                <span class="ml-auto shrink-0 text-xs text-fg-3 tabular" title="How sure the text reader was of this line">read {{ pct(l.conf) }}%</span>
              }
            </li>
          }
        </ul>
      </section>
    }
    <section uiLensPanel title="Original">
      <div class="flex flex-wrap gap-2">
        @if (docId()) {
          <a [href]="'/files/documents/' + docId() + '/original'" target="_blank" rel="noreferrer" [class]="linkCls">
            <svg lucideFileSearch class="size-3.5" aria-hidden="true"></svg> Open original file
          </a>
          <a [routerLink]="['/claims', claimId(), 'documents', docId()]" [queryParams]="{ page: page() }" (click)="close.emit()" [class]="linkCls">
            <svg lucideExternalLink class="size-3.5" aria-hidden="true"></svg> In documents
          </a>
        }
      </div>
    </section>
    @if (req().how) {
      <div class="border-t border-line px-3 py-2">
        <section uiDisclosure plain title="How this was found" bodyClass="px-1 text-sm text-fg-2">
          @if (howText(); as t) { {{ t }} }
          @if (howTpl(); as t) {<ng-container *ngTemplateOutlet="t" />}
        </section>
      </div>
    }
  `,
})
export class LensSide {
  readonly req = input.required<EvidenceReq>();
  readonly docId = input.required<string>();
  readonly page = input.required<number>();
  readonly claimId = input.required<string>();
  readonly filename = input<string>();
  readonly isImage = input.required<boolean>();
  readonly photo = input<PhotoT>();
  readonly markers = input.required<Marker[]>();
  /** the boxes hidden in this view (two-way) */
  readonly hidden = model.required<Set<string>>();
  readonly cited = input.required<LineT[]>();
  readonly cite = input<CiteT>();
  readonly close = output<void>();

  protected readonly dismiss = injectDismissBox(() => this.claimId());
  protected readonly asking = signal<string | null>(null);
  protected readonly reason = signal("");
  protected readonly linkCls = cx(btnClass("secondary", "sm"), "inline-flex items-center gap-1.5");

  protected readonly a = computed(() => this.photo()?.analysis);
  protected readonly caption = computed(() => this.photo()?.source?.caption?.trim());
  protected readonly exif = computed(() => this.photo()?.meta?.exif);
  protected readonly edited = computed(() => this.photo()?.meta?.signals?.some((s) => s.code === "edited" || s.code === "captured_before_loss"));
  protected readonly limits = computed(() => limitsOf(this.a()?.limitations, this.a()?.image_quality));
  protected readonly boxes = computed(() => this.markers().filter((m) => m.index !== undefined));
  protected readonly imageText = computed(() => {
    const s = this.photo()?.source;
    return s ? `${s.k} of ${s.of} on page ${s.page}` : "Single image";
  });
  protected readonly uploadedAs = computed(() => {
    const p = this.photo()?.source?.parent_filename;
    return p ? `Printed in ${p}` : "Uploaded photo";
  });
  protected readonly captured = computed(() => (this.exif()?.captured_at ?? "").replace("T", " ").slice(0, 16));
  protected readonly howText = computed(() => {
    const h = this.req().how;
    return typeof h === "string" ? h : null;
  });
  protected readonly howTpl = computed(() => {
    const h = this.req().how;
    return h && typeof h !== "string" ? h : null;
  });

  protected pct(v: number) {
    return Math.round(v * 100);
  }
  protected labelCls(id: string) {
    return cx("min-w-0 flex-1 truncate text-[13px]", this.hidden().has(id) ? "text-fg-3 line-through" : "text-fg");
  }
  protected toggle(id: string) {
    const n = new Set(this.hidden());
    if (n.has(id)) n.delete(id);
    else n.add(id);
    this.hidden.set(n);
  }
  protected ask(id: string) {
    this.asking.set(this.asking() === id ? null : id);
    this.reason.set("");
  }
  protected setAside(m: Marker) {
    const photo = this.photo();
    if (!photo?.output_id || m.index === undefined || !this.reason().trim()) return;
    this.dismiss.mutate(
      { outputId: photo.output_id, n: m.index, reason: this.reason().trim() },
      {
        onSuccess: () => {
          this.asking.set(null);
          this.reason.set("");
        },
        onError: (e) => toast(errText(e), "error"),
      },
    );
  }
}

interface StripItem {
  key: string;
  thumb: string;
  label: string;
  on: boolean;
  go: () => void;
  cited?: boolean;
}

/** The body of the Lens (React LensBody): header, the page or photo with its tools, the strip and the side column. Its
 * host takes no room (display: contents); the header and the body are children of the Lens's panel. */
@Component({
  selector: "ui-lens-body",
  imports: [
    IconButton,
    LensTool,
    LensSide,
    Loading,
    ErrorBox,
    LucideScanSearch,
    LucideX,
    LucideChevronLeft,
    LucideChevronRight,
    LucideZoomIn,
    LucideZoomOut,
    LucideMaximize2,
    LucideFocus,
    LucideRotateCcw,
    LucideEye,
    LucideEyeOff,
  ],
  host: { class: "contents" },
  template: `
    <header class="flex items-start justify-between gap-3 border-b border-line px-4 py-3 sm:px-5">
      <div class="min-w-0">
        <h3 class="flex items-center gap-2 font-semibold text-fg">
          <svg lucideScanSearch class="size-4 shrink-0 text-accent" aria-hidden="true"></svg>
          <span class="min-w-0 truncate">{{ req().title || "Source" }}</span>
        </h3>
        @if (subtitle()) {<div class="mt-0.5 truncate text-[13px] text-fg-3">{{ subtitle() }}</div>}
      </div>
      <button uiIconButton title="Close (Esc)" (click)="close.emit()"><svg lucideX class="size-4"></svg></button>
    </header>
    <div class="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
      <div class="flex min-h-[56vh] min-w-0 flex-1 flex-col bg-[#0e1117] lg:min-h-0">
        <div class="flex flex-wrap items-center gap-1.5 border-b border-[rgb(255_255_255/0.08)] px-3 py-1.5 text-[#e6e9ef]">
          @if (docIds().length > 1 && !isImage()) {
            <select aria-label="Document" class="input !w-auto !py-1 text-fg" [value]="docId()" (change)="pickDoc($any($event.target).value)">
              @for (id of docIds(); track id) {
                <option [value]="id" [selected]="id === docId()">{{ name(id) }}</option>
              }
            </select>
          }
          @if (!isImage() && total() > 1) {
            <span class="inline-flex items-center gap-0.5">
              <button uiLensTool title="Previous page" (click)="step(-1)" [disabled]="at() <= 0"><svg lucideChevronLeft class="size-4"></svg></button>
              <span class="w-14 text-center text-xs tabular-nums">{{ page() }} / {{ total() }}</span>
              <button uiLensTool title="Next page" (click)="step(1)" [disabled]="at() >= strip().length - 1"><svg lucideChevronRight class="size-4"></svg></button>
            </span>
          }
          @if (isImage() && strip().length > 1) {
            <span class="inline-flex items-center gap-0.5">
              <button uiLensTool title="Previous image" (click)="step(-1)" [disabled]="at() <= 0"><svg lucideChevronLeft class="size-4"></svg></button>
              <span class="w-14 text-center text-xs tabular-nums">{{ at() + 1 }} / {{ strip().length }}</span>
              <button uiLensTool title="Next image" (click)="step(1)" [disabled]="at() >= strip().length - 1"><svg lucideChevronRight class="size-4"></svg></button>
            </span>
          }
          <span class="ml-auto inline-flex items-center gap-0.5">
            <button uiLensTool title="Zoom out (-)" (click)="zoomBtn(1 / 1.3)"><svg lucideZoomOut class="size-4"></svg></button>
            <span class="w-11 text-center text-xs tabular-nums">{{ zoomPct() }}%</span>
            <button uiLensTool title="Zoom in (+)" (click)="zoomBtn(1.3)"><svg lucideZoomIn class="size-4"></svg></button>
            <button uiLensTool title="Fit to screen (0)" (click)="fit()"><svg lucideMaximize2 class="size-4"></svg></button>
            @if (region(); as r) {
              <button uiLensTool title="Zoom to the cited region" (click)="view.set(focusView(r))"><svg lucideFocus class="size-4"></svg></button>
            }
            <button uiLensTool title="Reset view" (click)="fit()"><svg lucideRotateCcw class="size-4"></svg></button>
            @if (markers().length > 0) {
              <button uiLensTool [title]="allOff() ? 'Show boxes' : 'Hide boxes'" (click)="allOff.set(!allOff())" [on]="!allOff()">
                @if (allOff()) {
                  <svg lucideEyeOff class="size-4"></svg>
                } @else {
                  <svg lucideEye class="size-4"></svg>
                }
              </button>
            }
          </span>
        </div>
        <div
          #box
          class="relative min-h-0 flex-1 cursor-grab touch-none overflow-hidden select-none active:cursor-grabbing"
          (pointerdown)="down($event)"
          (pointermove)="move($event)"
          (pointerup)="up()"
          (pointercancel)="up()"
          (dblclick)="fit()"
        >
          @if (!docId()) {
            <div class="p-5 text-sm text-[#aab1be]">No source document recorded for this item.</div>
          } @else if (doc.isPending()) {
            <div class="grid h-full place-items-center"><ui-loading /></div>
          } @else if (doc.error()) {
            <div class="p-5"><ui-error-box [error]="doc.error()" /></div>
          } @else if (!pg()) {
            <div class="p-5 text-sm text-[#aab1be]">This page has not been rendered yet.</div>
          } @else {
            @let g = pg()!;
            <div
              class="absolute top-0 left-0 bg-white shadow-[0_8px_40px_rgb(0_0_0/0.5)]"
              [style.width.px]="nat().w || null"
              [style.height.px]="nat().h || null"
              [style.transform]="transform()"
              style="transform-origin: 0 0"
              [style.opacity]="nat().w ? 1 : 0"
            >
              <img [src]="g.image" [alt]="imgAlt()" draggable="false" class="block size-full max-w-none" (load)="onLoad($event, g.image)" />
              @if (nat().src === g.image) {
                @for (d of drawn(); track d.id; let i = $index) {
                  @if (d.hl) {
                    <div class="hl-box" [style.left]="d.left" [style.top]="d.top" [style.width]="d.width" [style.height]="d.height" [style.--i]="i"></div>
                  } @else {
                    <div
                      [attr.title]="d.label"
                      class="absolute"
                      [style.left]="d.left"
                      [style.top]="d.top"
                      [style.width]="d.width"
                      [style.height]="d.height"
                      [style.outline]="d.outline"
                      [style.outline-offset]="d.outlineOffset"
                      [style.background]="d.bg"
                    >
                      <span
                        class="absolute left-0 whitespace-nowrap text-[#0e1117]"
                        style="bottom: 100%; line-height: 1.35"
                        [style.background]="d.color"
                        [style.font-size]="d.fontSize"
                        [style.padding]="d.padding"
                        [style.border-radius]="d.radius"
                      >
                        {{ d.label }}
                      </span>
                    </div>
                  }
                }
              }
            </div>
          }
        </div>
        @if (strip().length > 1) {
          <div class="flex gap-1.5 overflow-x-auto border-t border-[rgb(255_255_255/0.08)] px-3 py-2 scroll-thin" [attr.aria-label]="isImage() ? 'Images' : 'Pages'">
            @for (x of strip(); track x.key) {
              <button type="button" (click)="x.go()" [attr.title]="x.label" [attr.aria-current]="x.on || null" [class]="thumbCls(x.on)">
                <img [src]="x.thumb" alt="" loading="lazy" class="size-full object-cover" />
                @if (x.cited) {
                  <span aria-hidden="true" class="absolute top-1 right-1 size-2 rounded-full bg-[#eab308] ring-1 ring-black/40"></span>
                }
                @if (!isImage()) {
                  <span class="absolute bottom-0.5 left-1 rounded bg-black/60 px-1 text-[10px] text-white">{{ x.label.replace("Page ", "p.") }}</span>
                }
              </button>
            }
          </div>
        }
      </div>
      <ui-lens-side
        [req]="req()"
        [docId]="docId()"
        [page]="page()"
        [claimId]="claimId()"
        [filename]="doc.data()?.filename"
        [isImage]="isImage()"
        [photo]="photo()"
        [markers]="markers()"
        [(hidden)]="hidden"
        [cited]="cited()"
        [cite]="cite()"
        (close)="close.emit()"
      />
    </div>
  `,
})
export class LensBody {
  readonly req = input.required<EvidenceReq>();
  readonly claimId = input.required<string>();
  readonly close = output<void>();

  private readonly docs = injectDocs(() => this.claimId());
  private readonly photos = injectPhotos(() => this.claimId());

  protected readonly docIds = computed(() => {
    const r = this.req();
    const ids = uniq(r.refs.map((x) => docOf(x, r.documentId)).filter(Boolean));
    return ids.length ? ids : r.documentId ? [r.documentId] : [];
  });
  // React's useState(docIds[0]) and useState(refPages[0]) + its effect on refPages: the first cited document, and its
  // first cited page again whenever the cited pages change. Linked signals read the request lazily: a field initializer
  // runs before Angular sets the inputs, and reading a required input there throws NG0950.
  protected readonly docId = linkedSignal(() => this.docIds()[0] ?? "");
  private readonly refs = computed(() => {
    const r = this.req();
    return r.refs.filter((x) => docOf(x, r.documentId) === this.docId());
  });
  private readonly refPages = computed(() => uniq(this.refs().map((r) => r.page)).sort((a, b) => a - b));
  protected readonly page = linkedSignal(() => this.refPages()[0] ?? 1);

  protected readonly doc = injectQuery(() => {
    const id = this.docId();
    return { queryKey: ["doc", id], queryFn: () => api.get<DocDetail>(`/api/documents/${id}`), enabled: !!id };
  });
  protected readonly isImage = computed(() => this.doc.data()?.kind === "image");
  protected readonly photo = computed<PhotoT | undefined>(() =>
    this.isImage() ? this.photos.data()?.find((x) => x.document_id === this.docId()) : undefined,
  );
  protected readonly pg = computed(() => this.doc.data()?.page_list.find((x) => x.number === (this.isImage() ? 1 : this.page())));
  protected name(id: string) {
    return this.docs.data()?.find((d) => d.id === id)?.filename ?? this.photos.data()?.find((x) => x.document_id === id)?.filename ?? id;
  }

  // ---- a document page read again from its text layer (cite-v1): is it a drawing, where is the value printed, and the
  // cited lines without reprinted words. Rules only, nothing stored changes; images skip it.
  private readonly citeQs = computed(() => {
    const page = this.page();
    const here = this.refs().filter((r) => r.page === page);
    const q = new URLSearchParams({ page: String(page) });
    const value = this.req().value;
    if (value) q.set("value", value);
    const ids = uniq(here.flatMap((r) => r.lines ?? []));
    if (ids.length) q.set("lines", ids.join(","));
    const box = here.find((r) => r.bbox && !(r.lines ?? []).length)?.bbox;
    if (box) q.set("box", box.join(","));
    return q.toString();
  });
  private readonly citeQ = injectQuery(() => {
    const id = this.docId();
    const qs = this.citeQs();
    return {
      queryKey: ["cite", id, qs],
      queryFn: () => api.get<CiteT>(`/api/documents/${id}/cite?${qs}`),
      enabled: !!id && !!this.pg() && !this.isImage(),
      staleTime: 5 * 60_000,
      retry: false,
    };
  });
  protected readonly cite = computed(() => {
    const d = this.citeQ.data();
    return !this.isImage() && d?.page === this.page() ? d : undefined;
  });

  // ---- markers: cited lines (documents) and the photo's boxes (images)
  protected readonly hidden = signal<Set<string>>(new Set());
  protected readonly allOff = signal(false);
  private readonly built = computed(() => {
    const markers: Marker[] = [];
    let cited: LineT[] = [];
    const pg = this.pg();
    if (!pg) return { markers, cited };
    const isImage = this.isImage();
    const cite = this.cite();
    const photo = this.photo();
    const byId = new Map(pg.lines.map((l) => [l.id, l]));
    const pageRefs = this.refs().filter((r) => r.page === (isImage ? 1 : this.page()));
    pageRefs.forEach((r, ri) => {
      const ls = (r.lines ?? []).map((id) => byId.get(id)).filter((l): l is LineT => !!l);
      const own = ls.length ? ls.map((l) => l.bbox) : r.bbox && !(isImage && r.observation !== undefined) ? [r.bbox] : [];
      own.forEach((b, i) => markers.push({ id: `cite-${ri}-${i}`, box: b, label: "Cited source", color: "#eab308", focus: true }));
      cited.push(...ls);
    });
    if (cite?.drawing && cite.match) {
      // on a drawing the value is marked where its label is printed, not over the row the reader grouped it into
      markers.splice(0, markers.length, { id: "cite-label", box: cite.match.box, label: "Cited source", color: "#eab308", focus: true });
    }
    const clean = new Map((cite?.lines ?? []).map((l) => [l.id, l.text]));
    if (clean.size) cited = cited.map((l) => (clean.has(l.id) ? { ...l, text: clean.get(l.id) ?? l.text } : l));
    if (isImage && photo?.analysis) {
      const gone = new Set(photo.dismissed ?? []);
      const focusIdx = new Set(pageRefs.map((r) => r.observation).filter((n): n is number => typeof n === "number"));
      photo.analysis.observations.forEach((o, i) => {
        if (!o.bbox || gone.has(i)) return;
        markers.push({
          id: `obs-${i}`,
          box: o.bbox,
          index: i,
          label: [o.component, o.damage_type].filter(Boolean).join(" · ") || `Area ${i + 1}`,
          color: SEV[o.severity] ?? "#8891a1",
          focus: focusIdx.has(i),
        });
      });
    }
    return { markers, cited };
  });
  protected readonly markers = computed(() => this.built().markers);
  protected readonly cited = computed(() => this.built().cited);
  private readonly visible = computed(() => (this.allOff() ? [] : this.markers().filter((m) => !this.hidden().has(m.id))));
  protected readonly region = computed(() => {
    const f = this.markers().filter((m) => m.focus);
    return f.length ? union(f.map((m) => m.box)) : null;
  });

  // ---- the viewport: wheel zoom, drag pan, fit, reset
  private readonly boxEl = viewChild<ElementRef<HTMLDivElement>>("box");
  protected readonly size = signal({ w: 0, h: 0 });
  protected readonly nat = signal({ w: 0, h: 0, src: "" });
  protected readonly view = signal<View>({ s: 1, x: 0, y: 0 });
  private drag: { id: number; x: number; y: number; vx: number; vy: number } | null = null;
  protected readonly transform = computed(() => {
    const v = this.view();
    return `translate(${v.x}px, ${v.y}px) scale(${v.s})`;
  });
  protected readonly zoomPct = computed(() => Math.round(this.view().s * (this.nat().w ? 100 : 0)));
  protected readonly imgAlt = computed(() => (this.isImage() ? (this.doc.data()?.filename ?? "Photo") : `Page ${this.page()}`));

  /** The boxes as drawn: sized in image pixels, so strokes and labels are scaled by 1 / zoom to stay the same on screen. */
  protected readonly drawn = computed(() => {
    const s = this.view().s;
    const isImage = this.isImage();
    return this.visible().map((m) => ({
      id: m.id,
      label: m.label,
      color: m.color,
      hl: !!m.focus && !isImage,
      ...pos(m.box),
      outline: `${(m.focus ? 3 : 2) / s}px solid ${m.color}`,
      outlineOffset: `${1 / s}px`,
      bg: m.focus ? `${m.color}26` : "transparent",
      fontSize: `${11 / s}px`,
      padding: `0 ${4 / s}px`,
      radius: `${3 / s}px`,
    }));
  });

  protected fitView(): View {
    return fitOf(this.nat(), this.size());
  }
  protected focusView(b: number[]): View {
    return focusOf(b, this.nat(), this.size());
  }
  protected fit() {
    this.view.set(this.fitView());
  }
  private zoomAt(f: number, cx: number, cy: number) {
    this.view.update((v) => zoomOf(v, f, cx, cy));
  }
  protected zoomBtn(f: number) {
    this.zoomAt(f, this.size().w / 2, this.size().h / 2);
  }
  protected onLoad(e: Event, src: string) {
    const im = e.currentTarget as HTMLImageElement;
    this.nat.set({ w: im.naturalWidth, h: im.naturalHeight, src });
  }
  protected down(e: PointerEvent) {
    const v = this.view();
    this.drag = { id: e.pointerId, x: e.clientX, y: e.clientY, vx: v.x, vy: v.y };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  }
  protected move(e: PointerEvent) {
    const d = this.drag;
    if (d && d.id === e.pointerId) this.view.update((v) => ({ ...v, x: d.vx + e.clientX - d.x, y: d.vy + e.clientY - d.y }));
  }
  protected up() {
    this.drag = null;
  }

  // ---- the strip: every photo of the claim (images) or every page (documents)
  protected readonly strip = computed<StripItem[]>(() => {
    const docId = this.docId();
    if (this.isImage()) {
      return (this.photos.data() ?? []).map((x) => ({
        key: x.document_id,
        thumb: x.thumb,
        label: x.filename,
        on: x.document_id === docId,
        go: () => this.pickDoc(x.document_id),
      }));
    }
    const refPages = this.refPages();
    const page = this.page();
    return (this.doc.data()?.page_list ?? []).map((x) => ({
      key: String(x.number),
      thumb: `/files/documents/${docId}/thumb/${x.number}`,
      label: `Page ${x.number}`,
      on: x.number === page,
      go: () => this.page.set(x.number),
      cited: refPages.includes(x.number),
    }));
  });
  protected readonly at = computed(() => this.strip().findIndex((x) => x.on));
  protected step(d: number) {
    const n = this.strip()[this.at() + d];
    if (n) n.go();
  }
  protected pickDoc(id: string) {
    this.docId.set(id);
    this.page.set(1);
  }
  protected thumbCls(on: boolean) {
    return cx(
      "press relative h-14 w-[72px] shrink-0 overflow-hidden rounded-md bg-[#1b212b] focus-visible:outline-2 focus-visible:outline-accent",
      on ? "ring-2 ring-[#7aa7ff]" : "opacity-75 ring-1 ring-[rgb(255_255_255/0.12)] hover:opacity-100",
    );
  }

  protected readonly total = computed(() => this.doc.data()?.pages ?? 1);
  protected readonly subtitle = computed(() => {
    const d = this.doc.data();
    if (!d) return "";
    const photo = this.photo();
    const where = this.isImage()
      ? photo?.source
        ? `image ${photo.source.k} of ${photo.source.of} on page ${photo.source.page}`
        : "photo"
      : `page ${this.page()} of ${this.total()}`;
    return `${d.filename} · ${where}`;
  });

  constructor() {
    // the viewport's size, measured now and whenever it changes
    effect((onCleanup) => {
      const el = this.boxEl()?.nativeElement;
      this.pg()?.image;
      if (!el) return;
      const measure = () => this.size.set({ w: el.clientWidth, h: el.clientHeight });
      const ro = new ResizeObserver(measure);
      ro.observe(el);
      measure();
      onCleanup(() => ro.disconnect());
    });

    // first view of an image: on the cited region when there is one, else the whole image
    let shown = "";
    effect(() => {
      const nat = this.nat();
      const size = this.size();
      const region = this.region();
      const isImage = this.isImage();
      if (!nat.w || !size.w || shown === nat.src) return;
      shown = nat.src;
      untracked(() => this.view.set(region && !isImage ? focusOf(region, nat, size) : fitOf(nat, size)));
    });

    // wheel zoom (a non-passive listener, so the page does not scroll under it)
    effect((onCleanup) => {
      const el = this.boxEl()?.nativeElement;
      this.pg()?.image;
      if (!el) return;
      const wheel = (e: WheelEvent) => {
        e.preventDefault();
        const r = el.getBoundingClientRect();
        this.zoomAt(Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0016)), e.clientX - r.left, e.clientY - r.top);
      };
      el.addEventListener("wheel", wheel, { passive: false });
      onCleanup(() => el.removeEventListener("wheel", wheel));
    });

    // arrows step through pages / photos; + - 0 zoom
    listen("keydown", (e) => {
      const t = e.target as HTMLElement | null;
      if (t && /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) return;
      if (e.key === "ArrowRight") this.step(1);
      else if (e.key === "ArrowLeft") this.step(-1);
      else if (e.key === "+" || e.key === "=") this.zoomBtn(1.3);
      else if (e.key === "-") this.zoomBtn(1 / 1.3);
      else if (e.key === "0") this.fit();
    });
  }
}

/** The slide-over shell (React <Lens>): floats in a CDK overlay layer at React's z-[60]; the host takes no room. It asks
 * for its own removal (`close`) after the exit animation, so the owner destroys it then.
 * <ui-lens [req]="r" [claimId]="id" (close)="evidence.close()" /> */
@Component({
  selector: "ui-lens",
  imports: [LensBody],
  host: { class: "hidden" },
  template: `
    <ng-template #tpl>
      <div class="fixed inset-0 z-[60]">
        <div [attr.data-state]="p.state()" class="ov-backdrop absolute inset-0" (click)="shut()"></div>
        <aside
          role="dialog"
          aria-modal="true"
          aria-label="Lens"
          [attr.data-state]="p.state()"
          class="ov-drawer absolute inset-y-0 right-0 flex w-full max-w-none flex-col overflow-hidden bg-surface shadow-[var(--shadow-pop)] sm:w-[90vw]"
        >
          <ui-lens-body [req]="req()" [claimId]="claimId()" (close)="shut()" />
        </aside>
      </div>
    </ng-template>
  `,
})
export class Lens {
  readonly req = input.required<EvidenceReq>();
  readonly claimId = input.required<string>();
  readonly close = output<void>();

  private readonly open = signal(true);
  protected readonly p = presence(() => this.open(), 240);
  private readonly tpl = viewChild<TemplateRef<unknown>>("tpl");

  constructor() {
    const injector = inject(Injector);
    const vcr = inject(ViewContainerRef);
    const destroy = inject(DestroyRef);
    let ref: OverlayRef | null = null;
    effect(() => {
      const on = this.p.mounted();
      const t = this.tpl();
      untracked(() => {
        if (on && t && !ref) ref = openLayer(injector, vcr, t, 60);
        else if (!on && ref) {
          ref.dispose();
          ref = null;
        }
      });
    });
    destroy.onDestroy(() => ref?.dispose());
    effect(() => {
      if (!this.open() && !this.p.mounted()) untracked(() => this.close.emit());
    });
    // Escape closes, and the page under it does not scroll while it is open
    listen("keydown", (e) => e.key === "Escape" && this.shut());
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    destroy.onDestroy(() => (document.body.style.overflow = prev));
  }

  protected shut() {
    this.open.set(false);
  }
}
