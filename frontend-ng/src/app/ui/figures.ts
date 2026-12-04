import { booleanAttribute, Component, computed, contentChildren, ElementRef, inject, input } from "@angular/core";
import { CountUp } from "./motion";
import { cx, FIGURE_ROW, KPI_TONES, TONES, type KpiTone, type Tone } from "./cx";
import { Slot, slotSet } from "./slot";

/* KPI tiles, stat strips and the ledger-style figure strip of frontend/src/components/ui.tsx. Calm: no tints, no glow. */

/** The brand's pond ripples (v1 decoration, kept for screens not yet rewritten): <svg uiRipples class="…">. */
@Component({
  selector: "svg[uiRipples]",
  host: { "aria-hidden": "true", viewBox: "0 0 120 120", fill: "none", stroke: "currentColor", class: "pointer-events-none absolute" },
  template: `
    <svg:circle cx="120" cy="120" r="34" stroke-width="1.5" />
    <svg:circle cx="120" cy="120" r="58" stroke-width="1.25" />
    <svg:circle cx="120" cy="120" r="84" stroke-width="1" />
  `,
})
export class Ripples {}

/** <button uiKpi (click)="…"> or <div uiKpi> (React <Kpi>): a number (counts up once), its label and what it means.
 * Slots: icon, value (rich), sub (rich). */
@Component({
  selector: "button[uiKpi], div[uiKpi]",
  imports: [CountUp],
  host: { "[attr.type]": "isButton ? 'button' : null", "[style.--i]": "i()", "[style.--kpi]": "kpiColor()", "[class]": "cls()" },
  template: `
    <div class="flex w-full items-center justify-between gap-2">
      <span class="text-[13px] font-medium text-fg-2">{{ label() }}</span>
      @if (s.has("icon")) {<span class="text-fg-3 [&_svg]:size-4"><ng-content select="[slot=icon]" /></span>}
    </div>
    <span class="num mt-2 text-[26px] leading-none font-semibold text-fg">
      @if (isNum()) {<ui-count-up [value]="$any(value())" [id]="id()" [format]="format() ?? fmt" [final]="final()" [delay]="i() * 45" />} @else {<ng-container>{{ value() }}</ng-container><ng-content select="[slot=value]" />}
    </span>
    @if (sub() || s.has("sub")) {<span class="mt-1.5 text-xs text-fg-3">{{ sub() }}<ng-content select="[slot=sub]" /></span>}
  `,
})
export class Kpi {
  readonly label = input.required<string>();
  readonly value = input<number | string | null>();
  readonly tone = input.required<KpiTone>();
  readonly sub = input<string | null>();
  readonly i = input(0);
  readonly id = input<string>();
  readonly format = input<(n: number) => string>();
  readonly final = input<string>();
  readonly active = input(false, { transform: booleanAttribute });
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly isButton = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement.tagName === "BUTTON";
  protected readonly fmt = (n: number) => Math.round(n).toLocaleString("en-US");
  protected readonly isNum = computed(() => typeof this.value() === "number");
  protected readonly kpiColor = computed(() => KPI_TONES[this.tone()]);
  protected readonly cls = computed(() =>
    cx(
      "reveal relative flex min-h-[96px] flex-col items-start rounded-xl bg-surface p-4 text-left shadow-[var(--shadow-card)]",
      this.isButton &&
        "press cursor-pointer transition-[transform,box-shadow] duration-200 hover:-translate-y-px hover:shadow-[var(--shadow-raise)] focus-visible:outline-2 focus-visible:outline-accent",
      this.active() && "shadow-[0_0_0_2px_var(--ac)]",
    ),
  );
}

/** Compact stat for summary strips (React <Stat>). Slots: icon, value (rich), hint (rich). */
@Component({
  selector: "ui-stat",
  host: { class: "flex items-center gap-3 rounded-xl bg-surface px-4 py-3 shadow-[var(--shadow-card)]" },
  template: `
    @if (s.has("icon")) {<span [class]="iconCls()"><ng-content select="[slot=icon]" /></span>}
    <div class="min-w-0">
      <div class="num text-lg leading-tight font-semibold text-fg">{{ value() }}<ng-content select="[slot=value]" /></div>
      <div class="truncate text-xs text-fg-3">{{ label() }}</div>
      @if (hint() || s.has("hint")) {<div class="truncate text-[11px] text-fg-3">{{ hint() }}<ng-content select="[slot=hint]" /></div>}
    </div>
  `,
})
export class Stat {
  readonly label = input<string>();
  readonly value = input<string | number | null>();
  readonly tone = input<Tone>("slate");
  readonly hint = input<string | null>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly iconCls = computed(() => cx("grid size-8 shrink-0 place-items-center rounded-lg ring-1 ring-inset [&_svg]:size-4", TONES[this.tone()]));
}

/** An exact money string from the API ("$185,000.00") with its cents set smaller and quieter. Display only: never
 * parsed (React <Amount>): <span uiAmount [value]="s"></span>. */
@Component({
  selector: "span[uiAmount]",
  template: `@if (parts(); as p) {<ng-container>{{ p[0] }}</ng-container><span class="cents">{{ p[1] }}</span><ng-container>{{ p[2] }}</ng-container>} @else {<ng-container>{{ value() }}</ng-container>}`,
})
export class Amount {
  readonly value = input.required<string>();
  protected readonly parts = computed(() => {
    const m = /^(.*?)(\.\d{2})(\s*\S*)$/.exec(this.value());
    return m ? [m[1], m[2], m[3]] : null;
  });
}

/** Key figures as one statement strip (React <Figures>): hairline-divided cells in a single card, answering to its own
 * width (a container query), not the window's. Children are <div uiFigure> or <button uiFigure> cells. */
@Component({
  selector: "div[uiFigures]",
  host: { class: "@container" },
  template: `<div [class]="inner()"><ng-content /></div>`,
})
export class Figures {
  readonly cols = input<3 | 4 | 5>(4);
  protected readonly inner = computed(() => cx("card grid grid-cols-2 overflow-hidden [&>*]:border-line", FIGURE_ROW[this.cols()]));
}

/** One cell of a <div uiFigures> strip (React <Figure>). A number counts up once; a string shows as is. Slots: label,
 * value (rich, e.g. <span uiAmount>), action, extra, sub. */
@Component({
  selector: "div[uiFigure], button[uiFigure]",
  imports: [CountUp],
  host: { "[attr.type]": "isButton ? 'button' : null", "[style.--i]": "i()", "[class]": "cls" },
  template: `
    <div class="flex min-h-5 items-center justify-between gap-2">
      <span class="truncate text-[12.5px] font-medium text-fg-2">{{ label() }}<ng-content select="[slot=label]" /></span>
      <ng-content select="[slot=action]" />
    </div>
    <!-- 26px where the cell has room, down to 18px in a narrow one (15% of the cell's width), so money fits whole -->
    <div class="num mt-2 truncate text-[clamp(18px,15cqi,26px)] leading-none font-semibold text-fg">
      @if (isNum()) {<ui-count-up [value]="$any(value())" [id]="id()" [delay]="i() * 45" />} @else {<ng-container>{{ value() }}</ng-container><ng-content select="[slot=value]" />}
    </div>
    <ng-content select="[slot=extra]" />
    @if (sub() || s.has("sub")) {<div class="mt-1.5 text-[11.5px] leading-snug text-fg-3">{{ sub() }}<ng-content select="[slot=sub]" /></div>}
  `,
})
export class Figure {
  readonly label = input<string>();
  readonly value = input<number | string | null>();
  readonly sub = input<string | null>();
  readonly i = input(0);
  readonly id = input<string>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly isButton = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement.tagName === "BUTTON";
  protected readonly isNum = computed(() => typeof this.value() === "number");
  protected readonly cls = cx(
    "@container reveal min-w-0 px-4 py-3.5 text-left sm:px-5 sm:py-4",
    this.isButton && "group transition-colors duration-150 hover:bg-surface-2 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent",
  );
}
