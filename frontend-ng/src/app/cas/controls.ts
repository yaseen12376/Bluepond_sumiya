import { Component, computed, DestroyRef, ElementRef, inject, input, output, signal } from "@angular/core";
import { CasIcon } from "./icons";

/* The app's own dropdown and date picker (8 Dec 2026, user: "the date and category boxes doesn't fit the application
 * style"). The browser draws a <select>'s list and an <input type=date>'s calendar itself (on Windows, the system's
 * blue list and grey calendar), so both are drawn here in the app's popover look instead: same labels, same choices,
 * same Apply flow as the file. Keyboard: arrows move, Enter or Space picks, Escape closes. */

export interface CasOption {
  value: string;
  label: string;
}

/** A popup of height `h` under `r` would leave the window, and fits above it: the browser's own lists flip the same way. */
function roomAbove(r: DOMRect, h: number): boolean {
  return r.bottom + 8 + h > innerHeight && r.top - 8 - h >= 0;
}

/** A click that started inside `el`: read from the event's path, which keeps nodes a re-render removed meanwhile. */
function within(e: Event, el: HTMLElement): boolean {
  return e.composedPath().includes(el);
}

@Component({
  selector: "cas-select",
  imports: [CasIcon],
  host: { "[class]": "variant() + (tone() ? ' ' + tone() : '')", "(document:click)": "outside($event)" },
  template: `
    <button
      class="cs-btn"
      type="button"
      [id]="btnId() || null"
      aria-haspopup="listbox"
      [attr.aria-expanded]="open()"
      [attr.aria-label]="ariaLabel() || null"
      (click)="toggle()"
      (keydown)="key($event)"
    >
      <span>{{ current() }}</span><cas-i n="down" [s]="16" [rot]="open() ? 180 : 0" />
    </button>
    @if (open()) {
      <div
        class="cs-pop"
        [class.up]="up() || flip()"
        [class.inline]="inline()"
        [class.fixed]="!!pos()"
        [style.top.px]="pos()?.top"
        [style.left.px]="pos()?.left"
        [style.min-width.px]="pos()?.width"
        role="listbox"
      >
        @for (o of options(); track o.value; let i = $index) {
          <button
            class="cs-opt"
            type="button"
            role="option"
            [class.on]="o.value === value()"
            [class.act]="i === active()"
            [attr.aria-selected]="o.value === value()"
            (mouseenter)="active.set(i)"
            (click)="pick(o)"
          >
            {{ o.label }}
            @if (o.value === value()) {
              <cas-i n="ok" [s]="16" c="var(--pur)" />
            }
          </button>
        }
      </div>
    }
  `,
})
export class CasSelect {
  readonly options = input.required<CasOption[]>();
  readonly value = input<string>("");
  /** "bare": inside the file's .fbox; "box": the file's .sel; "field": a form field (.pf / .fm); "pill": a line
   *  item's status (the file's coloured .lit pill, its colour from `tone`) */
  readonly variant = input<"bare" | "box" | "field" | "pill">("bare");
  /** an extra class on the host, e.g. the pill's status for its colour */
  readonly tone = input("");
  /** the list is placed against the window (inside a box that scrolls and would clip it); it closes on any scroll */
  readonly fixed = input(false);
  /** open upward (at the foot of a card that clips what overflows it) */
  readonly up = input(false);
  /** the list opens in the flow (in a modal, which scrolls what overflows it) */
  readonly inline = input(false);
  readonly ariaLabel = input("");
  readonly btnId = input("");
  readonly changed = output<string>();

  private readonly el = inject(ElementRef<HTMLElement>);
  protected readonly open = signal(false);
  protected readonly active = signal(0);
  /** opens upward: no room below it in the window, and room above */
  protected readonly flip = signal(false);
  /** where a `fixed` list sits on screen */
  protected readonly pos = signal<{ top: number; left: number; width: number } | null>(null);
  private readonly onScroll = (e: Event) => {
    // a scroll inside the list itself keeps it open
    if (!within(e, this.el.nativeElement)) this.close();
  };
  constructor() {
    inject(DestroyRef).onDestroy(() => this.unlisten());
  }
  protected readonly current = computed(() => this.options().find((o) => o.value === this.value())?.label ?? this.options()[0]?.label ?? "");

  protected toggle() {
    if (this.open()) return this.close();
    this.active.set(Math.max(0, this.options().findIndex((o) => o.value === this.value())));
    const r = (this.el.nativeElement as HTMLElement).querySelector(".cs-btn")!.getBoundingClientRect();
    const h = Math.min(320, this.options().length * 37 + 14);
    this.flip.set(!this.inline() && !this.fixed() && roomAbove(r, h));
    if (this.fixed()) {
      const below = r.bottom + 6 + h <= innerHeight;
      // kept on screen: a pill near the right edge (a phone, a scrolled line-item table) opens its list leftwards
      const left = Math.max(8, Math.min(r.left, innerWidth - Math.max(r.width, 140) - 8));
      this.pos.set({ top: below ? r.bottom + 6 : Math.max(8, r.top - 6 - h), left, width: r.width });
      addEventListener("scroll", this.onScroll, true);
      addEventListener("resize", this.onScroll);
    }
    this.open.set(true);
  }
  private close() {
    this.open.set(false);
    this.pos.set(null);
    this.unlisten();
  }
  private unlisten() {
    removeEventListener("scroll", this.onScroll, true);
    removeEventListener("resize", this.onScroll);
  }
  protected pick(o: CasOption) {
    this.close();
    if (o.value !== this.value()) this.changed.emit(o.value);
  }
  protected key(e: KeyboardEvent) {
    const n = this.options().length;
    if (e.key === "Escape" && this.open()) {
      e.stopPropagation();
      this.close();
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!this.open()) return this.toggle();
      this.active.update((i) => (i + (e.key === "ArrowDown" ? 1 : n - 1)) % n);
    } else if ((e.key === "Enter" || e.key === " ") && this.open()) {
      e.preventDefault();
      const o = this.options()[this.active()];
      if (o) this.pick(o);
    } else if (e.key === "Tab") {
      this.close();
    }
  }
  protected outside(e: Event) {
    if (this.open() && !within(e, this.el.nativeElement)) this.close();
  }
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const pad = (n: number) => String(n).padStart(2, "0");
const iso = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

@Component({
  selector: "cas-date",
  imports: [CasIcon],
  host: { class: "field", "(document:click)": "outside($event)" },
  template: `
    <button class="cs-btn" type="button" [id]="btnId() || null" [attr.aria-expanded]="open()" aria-haspopup="dialog" (click)="toggle()" (keydown.escape)="esc($event)">
      <span>{{ shown() }}</span><cas-i n="cal" [s]="16" />
    </button>
    @if (open()) {
      <div class="cs-pop cs-cal" [class.right]="align() === 'right'" [class.up]="flip()" role="dialog" aria-label="Choose a date" (keydown.escape)="esc($event)">
        <div class="cs-cal-h">
          <button type="button" aria-label="Previous month" (click)="move(-1)"><cas-i n="chev" [rot]="180" /></button>
          <span>{{ title() }}</span>
          <button type="button" aria-label="Next month" (click)="move(1)"><cas-i n="chev" /></button>
        </div>
        <div class="cs-cal-g">
          @for (w of week; track w) {
            <small>{{ w }}</small>
          }
          @for (d of days(); track d.iso) {
            <button
              type="button"
              [class.out]="!d.inMonth"
              [class.today]="d.iso === today"
              [class.on]="d.iso === value()"
              [disabled]="d.off"
              [attr.aria-label]="d.label"
              [attr.aria-pressed]="d.iso === value()"
              (click)="pick(d.iso)"
            >
              {{ d.n }}
            </button>
          }
        </div>
      </div>
    }
  `,
})
export class CasDate {
  /** YYYY-MM-DD */
  readonly value = input<string>("");
  readonly min = input<string>("");
  readonly max = input<string>("");
  /** which edge of the field the calendar lines up with */
  readonly align = input<"left" | "right">("left");
  readonly btnId = input("");
  readonly changed = output<string>();

  private readonly el = inject(ElementRef<HTMLElement>);
  protected readonly open = signal(false);
  /** opens upward: no room below it in the window, and room above */
  protected readonly flip = signal(false);
  /** the month on show: its first day */
  protected readonly view = signal(new Date());
  protected readonly week = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"];
  protected readonly today = iso(new Date());

  /** the file's dd/mm/yyyy */
  protected readonly shown = computed(() => {
    const v = this.value();
    return /^\d{4}-\d{2}-\d{2}$/.test(v) ? v.split("-").reverse().join("/") : "dd/mm/yyyy";
  });
  protected readonly title = computed(() => `${MONTHS[this.view().getMonth()]} ${this.view().getFullYear()}`);
  protected readonly days = computed(() => {
    const first = this.view();
    const start = new Date(first.getFullYear(), first.getMonth(), 1 - ((first.getDay() + 6) % 7));
    const lo = this.min();
    const hi = this.max();
    return Array.from({ length: 42 }, (_, i) => {
      const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
      const s = iso(d);
      return {
        iso: s,
        n: d.getDate(),
        inMonth: d.getMonth() === first.getMonth(),
        off: (!!lo && s < lo) || (!!hi && s > hi),
        label: `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`,
      };
    });
  });

  protected toggle() {
    if (this.open()) return this.open.set(false);
    const v = this.value();
    const d = /^\d{4}-\d{2}-\d{2}$/.test(v) ? new Date(`${v}T00:00:00`) : new Date();
    this.view.set(new Date(d.getFullYear(), d.getMonth(), 1));
    this.flip.set(roomAbove((this.el.nativeElement as HTMLElement).querySelector(".cs-btn")!.getBoundingClientRect(), 300));
    this.open.set(true);
  }
  protected move(n: number) {
    const v = this.view();
    this.view.set(new Date(v.getFullYear(), v.getMonth() + n, 1));
  }
  protected pick(s: string) {
    this.open.set(false);
    if (s !== this.value()) this.changed.emit(s);
  }
  protected esc(e: Event) {
    if (!this.open()) return;
    e.stopPropagation();
    this.open.set(false);
  }
  protected outside(e: Event) {
    if (this.open() && !within(e, this.el.nativeElement)) this.open.set(false);
  }
}
