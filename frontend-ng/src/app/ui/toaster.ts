import { afterNextRender, Component, DestroyRef, inject, Injector, signal, TemplateRef, viewChild, ViewContainerRef } from "@angular/core";
import type { OverlayRef } from "@angular/cdk/overlay";
import { LucideCircleCheck, LucideCircleExclamationPoint, LucideInfo, LucideX } from "@lucide/angular";
import { openLayer } from "../core/overlay";
import { setToastSink, type ToastAction, type ToastInput, type ToastKind } from "../core/toast";
import { cx } from "./cx";

type ToastT = { id: number; kind: ToastKind; text: string; ms: number; leaving?: boolean; action?: ToastAction };

/** The toasts (React <Toaster>), mounted once by the shell. Each toast's countdown stops while the pointer rests on it or
 * it holds the keyboard focus, and picks up where it left off after (WCAG 2.2.1, timing adjustable): an Undo is not lost
 * while someone reaches for it (calm review, 1 Dec). What a screen reader hears: one region that is always on the page,
 * filled a beat after each toast (a region added together with its text is often not read, MDN). Errors go to an
 * assertive one. The visible toasts carry no role. */
@Component({
  selector: "ui-toaster",
  imports: [LucideCircleCheck, LucideCircleExclamationPoint, LucideInfo, LucideX],
  host: { class: "hidden" },
  template: `
    <ng-template #tpl>
      <div class="pointer-events-none fixed right-4 bottom-[calc(1rem+var(--bottom-nav,0px))] z-[90] flex w-[min(380px,calc(100vw-2rem))] flex-col gap-2">
        <div role="status" aria-live="polite" aria-atomic="true" class="sr-only">{{ said().polite }}</div>
        <div role="alert" aria-live="assertive" aria-atomic="true" class="sr-only">{{ said().assertive }}</div>
        @for (t of items(); track t.id) {
          <div
            [attr.data-state]="t.leaving ? 'closed' : 'open'"
            [attr.data-paused]="paused().has(t.id) || null"
            (mouseenter)="pause(t.id)"
            (mouseleave)="!$any($event.currentTarget).contains(doc.activeElement) && resume(t.id)"
            (focusin)="pause(t.id)"
            (focusout)="onBlur($event, t.id)"
            class="toast pointer-events-auto relative overflow-hidden rounded-xl bg-surface text-sm text-fg shadow-[var(--shadow-pop)]"
          >
            <div class="flex items-start gap-2.5 px-4 py-3">
              <span [class]="iconWrap(t.kind)">
                @switch (t.kind) {
                  @case ("error") {<svg lucideCircleExclamationPoint class="size-3.5"></svg>}
                  @case ("info") {<svg lucideInfo class="size-3.5"></svg>}
                  @default {<svg lucideCircleCheck class="size-3.5"></svg>}
                }
              </span>
              <span class="min-w-0 flex-1">{{ t.text }}</span>
              @if (t.action) {
                <button
                  type="button"
                  (click)="t.action.onClick(); close(t.id)"
                  class="press -my-1 shrink-0 rounded-md px-2 py-1 text-[13px] font-semibold text-accent hover:bg-accent-soft focus-visible:outline-2 focus-visible:outline-accent max-md:py-2"
                >{{ t.action.label }}</button>
              }
              <button type="button" (click)="close(t.id)" class="-mr-1 rounded p-0.5 text-fg-3 hover:text-fg" aria-label="Dismiss"><svg lucideX class="size-3.5"></svg></button>
            </div>
            <span [class]="timer(t.kind)" [style.animation-duration.ms]="t.ms"></span>
          </div>
        }
      </div>
    </ng-template>
  `,
})
export class Toaster {
  protected readonly doc = document;
  protected readonly items = signal<ToastT[]>([]);
  protected readonly paused = signal<ReadonlySet<number>>(new Set());
  protected readonly said = signal<{ polite: string; assertive: string }>({ polite: "", assertive: "" });
  private readonly timers = new Map<number, { left: number; at: number; handle: number }>();
  private readonly tpl = viewChild.required<TemplateRef<unknown>>("tpl");

  constructor() {
    const injector = inject(Injector);
    const vcr = inject(ViewContainerRef);
    const off = setToastSink((t) => this.push(t));
    let ref: OverlayRef | null = null;
    afterNextRender(() => (ref = openLayer(injector, vcr, this.tpl(), 90)));
    inject(DestroyRef).onDestroy(() => {
      off();
      ref?.dispose();
    });
  }

  private push(t: ToastInput) {
    const id = Date.now() + Math.random();
    const ms = t.ms ?? (t.kind === "error" ? 7000 : 4200);
    this.items.update((x) => [...x.slice(-3), { ...t, id, ms }]);
    this.run(id, ms);
    const which = t.kind === "error" ? "assertive" : "polite";
    this.said.update((s) => ({ ...s, [which]: "" }));
    // "… audit trail. Undo is available": one full stop, whether or not the message ends with one
    const said = t.action ? `${t.text.replace(/[.!?]\s*$/, "")}. ${t.action.label} is available` : t.text;
    window.setTimeout(() => this.said.update((s) => ({ ...s, [which]: said })), 60);
  }

  private run(id: number, ms: number) {
    this.timers.set(id, { left: ms, at: Date.now(), handle: window.setTimeout(() => this.close(id), ms) });
  }

  protected close(id: number) {
    const t = this.timers.get(id);
    if (t) window.clearTimeout(t.handle);
    this.timers.delete(id);
    this.items.update((x) => x.map((i) => (i.id === id ? { ...i, leaving: true } : i)));
    window.setTimeout(() => this.items.update((x) => x.filter((i) => i.id !== id)), 160);
  }

  protected pause(id: number) {
    const t = this.timers.get(id);
    if (!t || this.paused().has(id)) return;
    window.clearTimeout(t.handle);
    t.left = Math.max(1000, t.left - (Date.now() - t.at));
    this.paused.update((p) => new Set(p).add(id));
  }

  protected resume(id: number) {
    const t = this.timers.get(id);
    if (!t || !this.paused().has(id)) return;
    this.run(id, t.left);
    this.paused.update((p) => new Set([...p].filter((x) => x !== id)));
  }

  protected onBlur(e: FocusEvent, id: number) {
    const el = e.currentTarget as HTMLElement;
    if (!el.contains(e.relatedTarget as Node | null) && !el.matches(":hover")) this.resume(id);
  }

  protected iconWrap(kind: ToastKind) {
    return cx(
      "mt-0.5 grid size-5 shrink-0 place-items-center rounded-full",
      kind === "error" ? "bg-danger-soft text-danger" : kind === "info" ? "bg-accent-soft text-accent" : "bg-ok-soft text-ok",
    );
  }

  protected timer(kind: ToastKind) {
    return cx("toast-timer absolute inset-x-0 bottom-0 h-0.5", kind === "error" ? "bg-danger" : kind === "info" ? "bg-accent" : "bg-ok");
  }
}
