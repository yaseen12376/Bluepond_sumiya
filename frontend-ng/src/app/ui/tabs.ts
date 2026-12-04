import { afterRenderEffect, Component, computed, DestroyRef, ElementRef, inject, input, output, signal } from "@angular/core";
import { LucideDynamicIcon, type LucideIconInput } from "@lucide/angular";
import { cx } from "./cx";

export interface TabDef<T extends string = string> {
  key: T;
  label: string;
  /** an icon before the label (React passed rich labels) */
  icon?: LucideIconInput;
  count?: number;
  disabled?: boolean;
  title?: string;
  tone?: "amber" | "red";
}

/** Tabs with a sliding indicator and arrow-key navigation (React <Tabs>): <div uiTabs [tabs]="…" [value]="v"
 * (valueChange)="set($event)" variant="underline">. */
@Component({
  selector: "div[uiTabs]",
  imports: [LucideDynamicIcon],
  host: { role: "tablist", "[class]": "cls()", "(keydown)": "onKey($event)" },
  template: `
    @if (ind(); as ind) {
      <span
        aria-hidden="true"
        [class]="indCls()"
        [style.transform]="'translateX(' + ind.x + 'px)'"
        [style.width.px]="ind.w"
      ></span>
    }
    @for (t of tabs(); track t.key) {
      <button
        [attr.data-tab]="t.key"
        type="button"
        role="tab"
        [attr.aria-selected]="value() === t.key"
        [tabIndex]="value() === t.key ? 0 : -1"
        [disabled]="!!t.disabled"
        [attr.title]="t.title ?? null"
        (click)="valueChange.emit(t.key)"
        [class]="tabCls(value() === t.key, !!t.disabled)"
      >
        @if (t.icon) {<svg [lucideIcon]="t.icon" class="size-3.5"></svg>}{{ t.label }}
        @if (t.count !== undefined && t.count > 0) {
          <span [class]="countCls(t, value() === t.key)">{{ t.count }}</span>
        }
      </button>
    }
  `,
})
export class Tabs {
  readonly tabs = input.required<TabDef[]>();
  readonly value = input.required<string>();
  readonly variant = input<"segment" | "underline">("segment");
  readonly valueChange = output<string>();

  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  protected readonly ind = signal<{ x: number; w: number } | null>(null);
  private readonly ready = signal(false);
  private readonly seg = computed(() => this.variant() === "segment");
  private readonly sig = computed(() => this.tabs().map((t) => `${t.key}:${t.count ?? ""}`).join("|"));

  protected readonly cls = computed(() =>
    cx(
      "relative flex overflow-x-auto overflow-y-hidden scroll-thin",
      this.seg() ? "w-fit max-w-full gap-0.5 rounded-lg bg-surface-3 p-[3px] ring-1 ring-line ring-inset" : "gap-6 border-b border-line",
    ),
  );
  protected readonly indCls = computed(() =>
    cx(
      "absolute left-0",
      this.seg() ? "inset-y-[3px] rounded-md bg-surface shadow-[0_0_0_1px_var(--bd),0_1px_2px_rgb(14_20_32/0.08)]" : "bottom-0 h-0.5 rounded-full bg-accent",
      this.ready() && "transition-[transform,width] duration-[380ms] ease-spring",
    ),
  );

  constructor() {
    const ro = new ResizeObserver(() => this.measure());
    ro.observe(this.el.nativeElement);
    inject(DestroyRef).onDestroy(() => ro.disconnect());
    afterRenderEffect(() => {
      this.value();
      this.sig();
      this.measure();
    });
    afterRenderEffect(() => {
      if (!this.ind() || this.ready()) return;
      const r = requestAnimationFrame(() => this.ready.set(true));
      return () => cancelAnimationFrame(r);
    });
  }

  private measure() {
    const el = this.el.nativeElement;
    const a = el.querySelector<HTMLElement>(`[data-tab="${this.value()}"]`);
    const next = a ? { x: a.offsetLeft, w: a.offsetWidth } : null;
    const cur = this.ind();
    if (cur?.x !== next?.x || cur?.w !== next?.w) this.ind.set(next);
    // a strip wider than its box (four claim tabs on a phone): bring the active tab into view, in the strip only
    if (a && el.scrollWidth > el.clientWidth) {
      const left = a.offsetLeft;
      const right = left + a.offsetWidth;
      if (left < el.scrollLeft || right > el.scrollLeft + el.clientWidth) el.scrollLeft = Math.max(0, left - 16);
    }
  }

  protected onKey(e: KeyboardEvent) {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const keys = this.tabs()
      .filter((t) => !t.disabled)
      .map((t) => t.key);
    const i = keys.indexOf(this.value());
    const next = keys[(i + (e.key === "ArrowRight" ? 1 : -1) + keys.length) % keys.length];
    this.valueChange.emit(next);
    this.el.nativeElement.querySelector<HTMLElement>(`[data-tab="${next}"]`)?.focus();
  }

  protected tabCls(on: boolean, disabled: boolean) {
    return cx(
      "relative z-10 flex items-center gap-1.5 text-[13px] font-medium whitespace-nowrap transition-colors focus-visible:outline-2 focus-visible:outline-accent",
      this.seg() ? "rounded-md px-3 py-1" : "pt-1 pb-3",
      on ? "text-fg" : "text-fg-3 hover:text-fg",
      disabled && "cursor-not-allowed opacity-50",
    );
  }

  protected countCls(t: TabDef, on: boolean) {
    return cx(
      "rounded-full px-1.5 text-[11px] leading-[18px] font-semibold tabular",
      t.tone === "red" ? "bg-danger-soft text-danger" : t.tone === "amber" ? "bg-warn-soft text-warn" : on ? "bg-accent-soft text-accent" : "bg-surface-3 text-fg-3",
    );
  }
}
