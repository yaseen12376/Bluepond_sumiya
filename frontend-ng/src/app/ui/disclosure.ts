import { NgTemplateOutlet } from "@angular/common";
import { booleanAttribute, Component, computed, contentChild, contentChildren, Directive, effect, inject, input, output, signal, TemplateRef } from "@angular/core";
import { LucideChevronRight } from "@lucide/angular";
import { cx } from "./cx";
import { Slot, slotSet } from "./slot";

let seq = 0;

/** Marks a Disclosure body that is built on first open only: <ng-template uiLazy>…</ng-template>. */
@Directive({ selector: "ng-template[uiLazy]" })
export class Lazy {
  readonly tpl = inject(TemplateRef);
}

/** A folded section (React <Disclosure>): one line (title, then a short summary); the body opens in place (grid rows, no
 * measuring). The body is put on the page on first open and then kept, like React's. Slots: icon, title (rich), summary
 * (rich), right. Plain projected content is created with the page (Angular builds projected content up front) and only
 * attached on first open; give a heavy body as <ng-template uiLazy> so it costs nothing until someone asks for it.
 * `open` + (openChange) make it controlled. */
@Component({
  selector: "section[uiDisclosure]",
  imports: [LucideChevronRight, NgTemplateOutlet],
  host: { "[class]": "plain() ? '' : 'rounded-xl bg-surface shadow-[var(--shadow-card)]'", "[attr.title]": "null" },
  template: `
    <button type="button" [attr.aria-expanded]="isOpen()" [attr.aria-controls]="id" (click)="toggle()" [class]="btnCls()">
      <svg lucideChevronRight class="chev size-4 shrink-0 text-fg-3" aria-hidden="true"></svg>
      @if (s.has("icon")) {<span class="shrink-0 text-fg-3 [&_svg]:size-4"><ng-content select="[slot=icon]" /></span>}
      <span class="shrink-0 text-[13.5px] font-medium text-fg">{{ title() }}<ng-content select="[slot=title]" /></span>
      @if (summary() || s.has("summary")) {
        <span class="min-w-0 truncate text-[13px] text-fg-3">{{ summary() }}<ng-content select="[slot=summary]" /></span>
      }
      @if (s.has("right")) {<span class="ml-auto shrink-0"><ng-content select="[slot=right]" /></span>}
    </button>
    <div [id]="id" class="disclosure" [attr.data-open]="isOpen()" [attr.inert]="isOpen() ? null : ''">
      <div class="disclosure-inner">
        <div [class]="bodyCls()">
          @if (seen()) {
            @if (lazy(); as l) {<ng-container *ngTemplateOutlet="l.tpl" />}
            <ng-content />
          }
        </div>
      </div>
    </div>
  `,
})
export class Disclosure {
  readonly title = input<string>();
  readonly summary = input<string | null>();
  readonly defaultOpen = input(false, { transform: booleanAttribute });
  readonly open = input<boolean | undefined>(undefined);
  readonly plain = input(false, { transform: booleanAttribute });
  readonly bodyClass = input<string>();
  readonly openChange = output<boolean>();

  protected readonly id = `d${++seq}`;
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly lazy = contentChild(Lazy, { descendants: false });
  private readonly own = signal<boolean | null>(null);
  private readonly seenOnce = signal(false);
  protected readonly isOpen = computed(() => this.open() ?? this.own() ?? this.defaultOpen());
  protected readonly seen = computed(() => this.seenOnce() || this.isOpen());
  protected readonly btnCls = computed(() =>
    cx(
      "flex w-full items-center gap-2.5 text-left transition-colors focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent",
      this.plain() ? "rounded-lg px-1 py-2 hover:text-fg" : cx("px-4 py-3 hover:bg-surface-2", this.isOpen() ? "rounded-t-xl" : "rounded-xl"),
    ),
  );
  protected readonly bodyCls = computed(() => cx(this.plain() ? "pt-1 pb-2" : "border-t border-line px-4 py-4", this.bodyClass()));

  constructor() {
    // React keeps a body once it has been seen, however it was opened (a click here or the parent's `open`)
    effect(() => this.isOpen() && this.seenOnce.set(true));
  }

  protected toggle() {
    const next = !this.isOpen();
    if (next) this.seenOnce.set(true);
    this.own.set(next);
    this.openChange.emit(next);
  }
}
