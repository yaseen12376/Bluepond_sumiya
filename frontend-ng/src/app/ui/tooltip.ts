import {
  afterNextRender,
  Component,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  Injector,
  input,
  signal,
  TemplateRef,
  untracked,
  viewChild,
  ViewContainerRef,
} from "@angular/core";
import type { OverlayRef } from "@angular/cdk/overlay";
import { presence } from "../core/motion";
import { openAnchored } from "../core/overlay";

let seq = 0;

/** A short hint on hover (after a beat) or focus (React <Tooltip>); anything longer or clickable belongs in a popover.
 * <span uiTooltip tip="…"><button …></button></span>. The bubble floats in a CDK overlay, so a table's scroll box
 * cannot cut it off; screen readers get the text from a hidden copy beside the trigger (the first child element is
 * described by it). */
@Component({
  selector: "span[uiTooltip]",
  host: {
    class: "inline-flex",
    "(pointerenter)": "enter($event)",
    "(pointerleave)": "leave()",
    "(focusin)": "show.set(true)",
    "(focusout)": "show.set(false)",
    "(keydown.escape)": "show.set(false)",
  },
  template: `
    <ng-content />
    <span [id]="id" hidden>{{ tip() }}</span>
    <ng-template #bubble>
      <span
        role="tooltip"
        aria-hidden="true"
        [attr.data-state]="p.state()"
        class="ov-tip pointer-events-none z-[95] w-max max-w-64 rounded-md bg-fg px-2 py-1 text-[11.5px] leading-snug font-medium text-canvas shadow-[var(--shadow-pop)]"
        >{{ tip() }}</span
      >
    </ng-template>
  `,
})
export class Tooltip {
  readonly tip = input.required<string>();
  readonly side = input<"top" | "bottom">("top");

  protected readonly id = `t${++seq}`;
  protected readonly show = signal(false);
  protected readonly p = presence(() => this.show(), 100);
  private timer = 0;
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private readonly bubble = viewChild.required<TemplateRef<unknown>>("bubble");

  constructor() {
    const injector = inject(Injector);
    const vcr = inject(ViewContainerRef);
    let ref: OverlayRef | null = null;
    afterNextRender(() => this.host.firstElementChild?.setAttribute("aria-describedby", this.id));
    effect(() => {
      const on = this.p.mounted();
      untracked(() => {
        if (on && !ref) ref = openAnchored(injector, vcr, this.bubble(), this.host, { align: "center", side: this.side(), z: 95, passThrough: true });
        else if (!on && ref) {
          ref.dispose();
          ref = null;
        }
      });
    });
    inject(DestroyRef).onDestroy(() => {
      window.clearTimeout(this.timer);
      ref?.dispose();
    });
  }

  protected enter(e: PointerEvent) {
    if (e.pointerType !== "mouse") return;
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => this.show.set(true), 300);
  }

  protected leave() {
    window.clearTimeout(this.timer);
    this.show.set(false);
  }
}
