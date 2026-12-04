import { NgTemplateOutlet } from "@angular/common";
import { Component, computed, effect, input, output, signal, untracked } from "@angular/core";
import { injectMounted, prefersReducedMotion } from "../core/motion";


/* The visual half of frontend/src/components/motion.tsx: CountUp, Skeleton, Ring, Donut and BarList. Real data only,
 * no invented series. */

const played = new Set<string>();
export const fmtInt = (n: number) => Math.round(n).toLocaleString("en-US");
const wantsAnimation = (id: string | undefined, value: number) =>
  !prefersReducedMotion() && Number.isFinite(value) && value !== 0 && !(id && played.has(id));

/**
 * Animates a number from 0 once per page load (per `id`), then shows `final` verbatim.
 * `final` keeps money exact: the animation is decorative and the settled text is the API's Decimal string, formatted.
 */
@Component({
  selector: "ui-count-up",
  host: { class: "inline-grid" },
  template: `<span class="sr-only">{{ end() }}</span><span aria-hidden="true" class="invisible col-start-1 row-start-1">{{ end() }}</span><span aria-hidden="true" class="col-start-1 row-start-1">{{ text() }}</span>`,
})
export class CountUp {
  readonly value = input.required<number>();
  readonly id = input<string>();
  readonly format = input<(n: number) => string>(fmtInt);
  readonly final = input<string>();
  readonly duration = input(900);
  readonly delay = input(0);

  private readonly shown = signal(0);
  private cur = 0;
  protected readonly end = computed(() => this.final() ?? this.format()(this.value()));
  protected readonly text = computed(() => (this.shown() === this.value() ? this.end() : this.format()(this.shown())));

  constructor() {
    let first = true;
    effect((onCleanup) => {
      const value = this.value();
      const duration = this.duration();
      const delay = this.delay();
      const id = this.id();
      if (first) {
        first = false;
        this.cur = wantsAnimation(id, value) ? 0 : value;
        this.shown.set(this.cur);
      }
      const start = this.cur;
      if (start === value || !Number.isFinite(value) || prefersReducedMotion()) {
        this.cur = value;
        this.shown.set(value);
        return;
      }
      if (id) played.add(id);
      let raf = 0;
      const t0 = performance.now() + delay;
      const tick = (t: number) => {
        const p = Math.min(1, Math.max(0, (t - t0) / duration));
        const eased = p >= 1 ? 1 : 1 - Math.pow(2, -10 * p);
        const v = p >= 1 ? value : start + (value - start) * eased;
        this.cur = v;
        untracked(() => this.shown.set(v));
        if (p < 1) raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
      onCleanup(() => cancelAnimationFrame(raf));
    });
  }
}

/** A loading placeholder (React <Skeleton>): <div uiSkeleton class="h-4 w-40"></div>. */
@Component({ selector: "div[uiSkeleton], span[uiSkeleton]", host: { "aria-hidden": "true", class: "skeleton" }, template: `` })
export class Skeleton {}

/** A progress ring with content in the middle (React <Ring>). */
@Component({
  selector: "ui-ring",
  host: { class: "relative block shrink-0", "[style.width.px]": "size()", "[style.height.px]": "size()" },
  template: `
    <svg [attr.width]="size()" [attr.height]="size()" class="-rotate-90" aria-hidden="true">
      <circle [attr.cx]="size() / 2" [attr.cy]="size() / 2" [attr.r]="r()" fill="none" [attr.stroke-width]="stroke()" [style.stroke]="track()" />
      <circle
        [attr.cx]="size() / 2"
        [attr.cy]="size() / 2"
        [attr.r]="r()"
        fill="none"
        [attr.stroke-width]="stroke()"
        stroke-linecap="round"
        [attr.stroke-dasharray]="c()"
        [attr.stroke-dashoffset]="mounted() ? c() * (1 - v()) : c()"
        [attr.opacity]="v() === 0 ? 0 : 1"
        [style.stroke]="color()"
        style="transition: stroke-dashoffset 900ms var(--ease-expressive)"
      />
    </svg>
    <div class="absolute inset-0 grid place-items-center text-center"><ng-content /></div>
  `,
})
export class Ring {
  readonly value = input.required<number>();
  readonly size = input(72);
  readonly stroke = input(8);
  readonly color = input("var(--ac)");
  readonly track = input("var(--sf3)");
  protected readonly mounted = injectMounted();
  protected readonly r = computed(() => (this.size() - this.stroke()) / 2);
  protected readonly c = computed(() => 2 * Math.PI * this.r());
  protected readonly v = computed(() => Math.max(0, Math.min(1, Number.isFinite(this.value()) ? this.value() : 0)));
}

export interface Seg {
  key: string;
  label: string;
  value: number;
  color: string;
}

/** A donut of segments; hovering one highlights it (React <Donut>). */
@Component({
  selector: "ui-donut",
  host: { class: "relative block shrink-0", "[style.width.px]": "size()", "[style.height.px]": "size()" },
  template: `
    <svg [attr.width]="size()" [attr.height]="size()" class="-rotate-90" role="img" [attr.aria-label]="aria()">
      <circle [attr.cx]="size() / 2" [attr.cy]="size() / 2" [attr.r]="r()" fill="none" [attr.stroke-width]="stroke()" style="stroke: var(--sf3)" />
      @for (s of arcs(); track s.key) {
        <circle
          [attr.cx]="size() / 2"
          [attr.cy]="size() / 2"
          [attr.r]="r()"
          fill="none"
          [attr.stroke-width]="active() === s.key ? stroke() + 6 : stroke()"
          [attr.stroke-dasharray]="(mounted() ? s.dash : 0) + ' ' + c()"
          [attr.stroke-dashoffset]="s.off"
          [attr.opacity]="active() && active() !== s.key ? 0.35 : 1"
          (mouseenter)="activeChange.emit(s.key)"
          (mouseleave)="activeChange.emit(null)"
          class="cursor-pointer"
          [style.stroke]="s.color"
          [style.transition]="'stroke-dasharray 900ms var(--ease-expressive) ' + s.i * 90 + 'ms, stroke-width 150ms var(--ease-snap), opacity 150ms'"
        />
      }
    </svg>
    <div class="pointer-events-none absolute inset-0 grid place-items-center text-center"><ng-content /></div>
  `,
})
export class Donut {
  readonly segs = input.required<Seg[]>();
  readonly size = input(168);
  readonly stroke = input(20);
  readonly active = input<string | null>();
  readonly activeChange = output<string | null>();
  protected readonly mounted = injectMounted();
  protected readonly r = computed(() => (this.size() - this.stroke() - 6) / 2);
  protected readonly c = computed(() => 2 * Math.PI * this.r());
  protected readonly aria = computed(() => this.segs().map((s) => `${s.label}: ${s.value}`).join(", "));
  protected readonly arcs = computed(() => {
    const segs = this.segs();
    const c = this.c();
    const total = segs.reduce((a, s) => a + s.value, 0);
    const gap = segs.filter((s) => s.value > 0).length > 1 ? 3 : 0;
    let acc = 0;
    const out: { key: string; color: string; dash: number; off: number; i: number }[] = [];
    segs.forEach((s, i) => {
      const len = total ? (s.value / total) * c : 0;
      const dash = Math.max(0, len - gap);
      const off = -acc;
      acc += len;
      if (s.value) out.push({ key: s.key, color: s.color, dash, off, i });
    });
    return out;
  });
}

export type BarItem = { key: string; label: string; value: number; color?: string; sub?: string; onClick?: () => void };

/** Horizontal bars with labels; widths grow from zero on mount (React <BarList>). */
@Component({
  selector: "ul[uiBarList]",
  host: { class: "space-y-2.5" },
  template: `
    @for (it of items(); track it.key; let i = $index) {
      <li>
        @if (it.onClick) {
          <button type="button" (click)="it.onClick()" class="group block w-full text-left cursor-pointer">
            <ng-container *ngTemplateOutlet="row; context: { $implicit: it, i: i }" />
          </button>
        } @else {
          <div class="group block w-full text-left"><ng-container *ngTemplateOutlet="row; context: { $implicit: it, i: i }" /></div>
        }
      </li>
    }
    <ng-template #row let-it let-i="i">
      <div class="flex items-baseline justify-between gap-3 text-sm">
        <span class="truncate text-fg-2 group-hover:text-fg">{{ it.label }}</span>
        <span class="shrink-0 font-semibold text-fg tabular">{{ format()(it.value) }}</span>
      </div>
      <div class="mt-1 h-2 overflow-hidden rounded-full bg-surface-3">
        <div
          class="h-full rounded-full"
          [style.width]="mounted() ? (it.value / max()) * 100 + '%' : '0%'"
          [style.background]="it.color ?? 'var(--ac)'"
          [style.transition]="'width 800ms var(--ease-expressive) ' + i * 70 + 'ms'"
        ></div>
      </div>
      @if (it.sub) {<div class="mt-0.5 text-xs text-fg-3">{{ it.sub }}</div>}
    </ng-template>
  `,
  imports: [NgTemplateOutlet],
})
export class BarList {
  readonly items = input.required<BarItem[]>();
  readonly format = input<(n: number) => string>(fmtInt);
  protected readonly mounted = injectMounted();
  protected readonly max = computed(() => Math.max(1, ...this.items().map((i) => i.value)));
}

