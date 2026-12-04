import { Component, computed, input, signal } from "@angular/core";
import { cx } from "../ui/cx";

/* frontend/src/components/EvidenceCrop.tsx */

const clamp = (v: number) => Math.max(0, Math.min(1, v));

/** The region of a photo to show around a box: a little room on every side, widened so it is never a sliver. */
export function cropOf(box: number[], ratio: number, pad: number): number[] {
  const [x0, y0, x1, y1] = box;
  const w = Math.max(0.02, x1 - x0);
  const h = Math.max(0.02, y1 - y0);
  let cx0 = x0 - Math.max(0.03, w * pad);
  let cx1 = x1 + Math.max(0.03, w * pad);
  let cy0 = y0 - Math.max(0.03, h * pad);
  let cy1 = y1 + Math.max(0.03, h * pad);
  // keep the crop between 3:4 and 12:5 on screen (ratio: the photo's own width / height)
  const shown = ((cx1 - cx0) * ratio) / (cy1 - cy0);
  if (shown < 0.75) {
    const grow = ((cy1 - cy0) * 0.75) / ratio - (cx1 - cx0);
    cx0 -= grow / 2;
    cx1 += grow / 2;
  } else if (shown > 2.4) {
    const grow = ((cx1 - cx0) * ratio) / 2.4 - (cy1 - cy0);
    cy0 -= grow / 2;
    cy1 += grow / 2;
  }
  // slide back inside the photo before cutting at its edges
  const shift = (a: number, b: number) => (a < 0 ? [0, Math.min(1, b - a)] : b > 1 ? [Math.max(0, a - (b - 1)), 1] : [a, b]);
  [cx0, cx1] = shift(cx0, cx1);
  [cy0, cy1] = shift(cy0, cy1);
  return [clamp(cx0), clamp(cy0), clamp(cx1), clamp(cy1)];
}

const pct = (v: number) => `${v * 100}%`;

/**
 * A photo cropped to the region a finding is about, with its box drawn on it and a small map of where the region sits
 * in the whole photo. `box` is normalized [x0, y0, x1, y1]; without one the whole photo is shown.
 * <ui-evidence-crop [src]="p.image" [box]="o.bbox" [outline]="item.bbox" alt="Roof" label="Roof · hail" boxClass="mt-2" />
 * The host takes no room (display: contents): React's root is a <div> without a box and a <figure> with one, and
 * React's `className` is `boxClass`, on that root.
 */
@Component({
  selector: "ui-evidence-crop",
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @let c = crop();
    @if (!c) {
      <div [class]="rootCls()">
        <img [src]="src()" [alt]="alt()" class="anim-fade block w-full" (load)="onLoad($event)" />
      </div>
    } @else {
      <figure [class]="figCls()">
        <div class="relative w-full overflow-hidden" [style.aspect-ratio]="c.aspect">
          <img
            [src]="src()"
            [alt]="alt()"
            draggable="false"
            (load)="onLoad($event)"
            [class]="imgCls()"
            [style.width]="c.imgW"
            [style.height]="c.imgH"
            [style.left]="c.imgL"
            [style.top]="c.imgT"
          />
          @if (ready() && c.outline; as o) {
            <div class="crop-item pointer-events-none absolute" [style.left]="o.left" [style.top]="o.top" [style.width]="o.width" [style.height]="o.height"></div>
          }
          @if (ready()) {
            <div class="crop-box pointer-events-none absolute" [style.left]="c.boxPos.left" [style.top]="c.boxPos.top" [style.width]="c.boxPos.width" [style.height]="c.boxPos.height"></div>
          }
        </div>
        <!-- where the crop sits in the whole photo -->
        <div class="absolute right-2 bottom-2 w-16 overflow-hidden rounded-md ring-1 ring-white/30 shadow-lg sm:w-20" [style.aspect-ratio]="ratioStr()" aria-hidden="true">
          <img [src]="src()" alt="" class="absolute inset-0 size-full object-cover opacity-80" />
          <div
            class="absolute rounded-[2px] ring-2 ring-white"
            [style.left]="c.mapLeft"
            [style.top]="c.mapTop"
            [style.width]="c.mapW"
            [style.height]="c.mapH"
            style="box-shadow: 0 0 0 999px rgb(11 19 54 / 0.45)"
          ></div>
        </div>
        @if (label()) {
          <figcaption class="absolute bottom-2 left-2 max-w-[70%] truncate rounded-full bg-navy-950/80 px-2.5 py-1 text-[11px] font-medium text-white ring-1 ring-white/10 backdrop-blur">
            {{ label() }}
          </figcaption>
        }
      </figure>
    }
  `,
})
export class EvidenceCrop {
  readonly src = input.required<string>();
  readonly box = input<number[] | null>();
  /** the area to frame around the box (default: the box itself), e.g. a printed row while the box is its value */
  readonly region = input<number[] | null>();
  /** a second box drawn dashed, e.g. the whole item around its damage (disc-v1) */
  readonly outline = input<number[] | null>();
  readonly alt = input.required<string>();
  readonly label = input<string>();
  readonly pad = input(0.35);
  /** React's className: the classes of the real root (the div or the figure). */
  readonly boxClass = input<string>();

  protected readonly ratio = signal(4 / 3);
  protected readonly ready = signal(false);
  protected readonly ratioStr = computed(() => String(this.ratio()));

  protected readonly rootCls = computed(() => cx("overflow-hidden rounded-xl bg-navy-950 ring-1 ring-navy-800", this.boxClass()));
  protected readonly figCls = computed(() => cx("relative overflow-hidden rounded-xl bg-navy-950 ring-1 ring-navy-800", this.boxClass()));
  protected readonly imgCls = computed(() =>
    cx("absolute max-w-none select-none transition-opacity duration-300", this.ready() ? "opacity-100" : "opacity-0"),
  );

  /** Everything the boxed view draws, in CSS units; null when there is no usable box (the whole photo is shown). */
  protected readonly crop = computed(() => {
    const box = this.box();
    if (!box || box.length < 4) return null;
    const region = this.region();
    const ratio = this.ratio();
    const [cx0, cy0, cx1, cy1] = cropOf(region && region.length >= 4 ? region : box, ratio, this.pad());
    const cw = cx1 - cx0;
    const ch = cy1 - cy0;
    const place = (b: number[]) => ({
      left: pct((b[0] - cx0) / cw),
      top: pct((b[1] - cy0) / ch),
      width: pct((b[2] - b[0]) / cw),
      height: pct((b[3] - b[1]) / ch),
    });
    const outline = this.outline();
    return {
      aspect: String((cw * ratio) / ch),
      imgW: pct(1 / cw),
      imgH: pct(1 / ch),
      imgL: pct(-cx0 / cw),
      imgT: pct(-cy0 / ch),
      outline: outline && outline.length >= 4 ? place(outline) : null,
      boxPos: place(box),
      mapLeft: pct(cx0),
      mapTop: pct(cy0),
      mapW: pct(cw),
      mapH: pct(ch),
    };
  });

  protected onLoad(e: Event) {
    const im = e.currentTarget as HTMLImageElement;
    if (im.naturalWidth && im.naturalHeight) this.ratio.set(im.naturalWidth / im.naturalHeight);
    this.ready.set(true);
  }
}
