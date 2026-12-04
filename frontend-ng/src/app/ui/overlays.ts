import {
  booleanAttribute,
  Component,
  contentChildren,
  DestroyRef,
  effect,
  inject,
  Injector,
  input,
  output,
  signal,
  TemplateRef,
  untracked,
  viewChild,
  ViewContainerRef,
} from "@angular/core";
import type { OverlayRef } from "@angular/cdk/overlay";
import { LucideX } from "@lucide/angular";
import { Autofocus } from "./autofocus";
import { presence } from "../core/motion";
import { openLayer } from "../core/overlay";
import { Button, IconButton } from "./button";
import { cx, type Variant } from "./cx";
import { Field } from "./field";
import { Slot, slotSet } from "./slot";
import { ErrorBox } from "./states";

let seq = 0;

/** Escape closes the layer (a menu open inside it takes its own Escape: it calls preventDefault and the layer stays),
 * and the page under it does not scroll while it is open (React useEscape + useScrollLock). */
function guard(open: () => boolean, onClose: () => void) {
  effect((onCleanup) => {
    if (!open()) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && !e.defaultPrevented && untracked(onClose);
    window.addEventListener("keydown", h);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    onCleanup(() => {
      window.removeEventListener("keydown", h);
      document.body.style.overflow = prev;
    });
  });
}

/** Attaches `tpl` as a CDK overlay layer while `mounted()` is true. */
function layer(mounted: () => boolean, tpl: () => TemplateRef<unknown> | undefined, z: () => number) {
  const injector = inject(Injector);
  const vcr = inject(ViewContainerRef);
  let ref: OverlayRef | null = null;
  effect(() => {
    const on = mounted();
    const t = tpl();
    untracked(() => {
      if (on && t && !ref) ref = openLayer(injector, vcr, t, z());
      else if (!on && ref) {
        ref.dispose();
        ref = null;
      }
    });
  });
  inject(DestroyRef).onDestroy(() => ref?.dispose());
}

/** A dialog (React <Modal>): <ui-modal [open]="x" (close)="x = false" title="…">body<ng-container slot="footer">…
 * </ng-container></ui-modal>. Slots: icon, title (rich), footer. Floats in a CDK overlay layer at React's z-[70]; the
 * element itself takes no room. */
@Component({
  selector: "ui-modal",
  imports: [IconButton, LucideX],
  host: { class: "hidden" },
  template: `
    <ng-template #tpl>
      <div class="fixed inset-0 z-[70] flex items-center justify-center p-4">
        <div [attr.data-state]="p.state()" class="ov-backdrop absolute inset-0" (click)="close.emit()"></div>
        <div
          role="dialog"
          aria-modal="true"
          [attr.aria-labelledby]="titleId"
          [attr.data-state]="p.state()"
          [class]="cx('ov-modal relative flex max-h-[90dvh] w-full flex-col rounded-xl bg-surface shadow-[var(--shadow-pop)]', width())"
        >
          <header class="flex items-center justify-between gap-3 border-b border-line px-5 py-3.5">
            <h3 [id]="titleId" class="flex items-center gap-2 text-[15px] font-semibold text-fg [&_svg]:text-fg-3">
              <ng-content select="[slot=icon]" />{{ title() }}<ng-content select="[slot=title]" />
            </h3>
            <button uiIconButton title="Close" (click)="close.emit()"><svg lucideX class="size-4"></svg></button>
          </header>
          <div class="min-h-0 flex-1 overflow-y-auto px-5 py-4 scroll-thin"><ng-content /></div>
          @if (s.has("footer")) {
            <footer class="flex justify-end gap-2 rounded-b-xl border-t border-line bg-surface-2 px-5 py-3"><ng-content select="[slot=footer]" /></footer>
          }
        </div>
      </div>
    </ng-template>
  `,
})
export class Modal {
  readonly open = input(false, { transform: booleanAttribute });
  readonly title = input<string>();
  readonly width = input("max-w-lg");
  readonly close = output<void>();
  protected readonly titleId = `m${++seq}-title`;
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly cx = cx;
  protected readonly p = presence(() => this.open(), 160);
  private readonly tpl = viewChild<TemplateRef<unknown>>("tpl");
  constructor() {
    guard(
      () => this.open(),
      () => this.close.emit(),
    );
    layer(this.p.mounted, this.tpl, () => 70);
  }
}

/** A side drawer (React <Drawer>). Slots: title (rich), subtitle (rich), footer. `z` is React's layer class. */
@Component({
  selector: "ui-drawer",
  imports: [IconButton, LucideX],
  host: { class: "hidden" },
  template: `
    <ng-template #tpl>
      <div [class]="cx('fixed inset-0', z())">
        <div [attr.data-state]="p.state()" class="ov-backdrop absolute inset-0" (click)="close.emit()"></div>
        <aside
          role="dialog"
          aria-modal="true"
          [attr.data-state]="p.state()"
          [class]="cx('ov-drawer absolute inset-y-0 right-0 flex w-full flex-col bg-surface shadow-[var(--shadow-pop)]', width())"
        >
          <header class="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
            <div class="min-w-0">
              <h3 class="font-semibold text-fg">{{ title() }}<ng-content select="[slot=title]" /></h3>
              @if (subtitle() || s.has("subtitle")) {
                <div class="mt-0.5 truncate text-sm text-fg-3">{{ subtitle() }}<ng-content select="[slot=subtitle]" /></div>
              }
            </div>
            <button uiIconButton title="Close" (click)="close.emit()"><svg lucideX class="size-4"></svg></button>
          </header>
          <div class="min-h-0 flex-1 overflow-y-auto scroll-thin"><ng-content /></div>
          @if (s.has("footer")) {
            <footer class="border-t border-line bg-surface-2 px-5 py-3"><ng-content select="[slot=footer]" /></footer>
          }
        </aside>
      </div>
    </ng-template>
  `,
})
export class Drawer {
  readonly open = input(false, { transform: booleanAttribute });
  readonly title = input<string>();
  readonly subtitle = input<string | null>();
  readonly width = input("max-w-xl");
  readonly z = input("z-50");
  readonly close = output<void>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly cx = cx;
  protected readonly p = presence(() => this.open(), 240);
  private readonly tpl = viewChild<TemplateRef<unknown>>("tpl");
  constructor() {
    guard(
      () => this.open(),
      () => this.close.emit(),
    );
    const zOf = (c: string) => Number(/z-\[?(\d+)/.exec(c)?.[1] ?? 50);
    layer(this.p.mounted, this.tpl, () => zOf(this.z()));
  }
}

export type ReasonSubmit = { reason: string; value: string; checked: boolean };

/** Asks for a reason (and optionally a value) before an audited action (React <ReasonModal>). `suggestions`: quick
 * reasons a click puts in the reason box, still editable (disc-v1). `checkbox`: an optional tick-box under the reason.
 * Slot description for a rich description. */
@Component({
  selector: "ui-reason-modal",
  imports: [Modal, Button, Field, ErrorBox, Autofocus, Slot],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="open()" (close)="close.emit()" [title]="title()">
      <form class="space-y-3" (submit)="$event.preventDefault(); submit()">
        @if (description() || s.has("description")) {
          <div class="text-sm text-fg-2">{{ description() }}<ng-content select="[slot=description]" /></div>
        }
        @if (valueLabel()) {
          <ui-field [label]="valueLabel()!" required>
            <input class="input" [value]="value()" (input)="value.set($any($event.target).value)" uiAutofocus />
          </ui-field>
        }
        @if (suggestions()?.length) {
          <div role="group" aria-label="Quick reasons" class="flex flex-wrap gap-1.5">
            @for (sg of suggestions(); track sg) {
              <button type="button" [attr.aria-pressed]="reason() === sg" (click)="reason.set(sg)" [class]="chip(reason() === sg)">{{ sg }}</button>
            }
          </div>
        }
        <ui-field label="Reason" [required]="reasonRequired()" hint="Stored in the audit trail with your name and the time.">
          <textarea
            class="input min-h-[84px]"
            [value]="reason()"
            (input)="reason.set($any($event.target).value)"
            [uiAutofocus]="!valueLabel()"
            placeholder="Why is this change being made?"
          ></textarea>
        </ui-field>
        @if (checkbox(); as cb) {
          <label class="flex items-start gap-2 text-sm text-fg">
            <input type="checkbox" class="mt-0.5 size-4 accent-[var(--ac)]" [checked]="checked()" (change)="checked.set($any($event.target).checked)" />
            <span>
              {{ cb.label }}
              @if (cb.hint) {<span class="block text-xs text-fg-3">{{ cb.hint }}</span>}
            </span>
          </label>
        }
        @if (error()) {<ui-error-box [error]="error()" />}
      </form>
      <ng-container slot="footer">
        <button uiButton variant="secondary" (click)="close.emit()">Cancel</button>
        <button uiButton [variant]="confirmVariant()" [disabled]="!ok()" [loading]="busy()" (click)="submit()">{{ confirmLabel() }}</button>
      </ng-container>
    </ui-modal>
  `,
})
export class ReasonModal {
  readonly open = input(false, { transform: booleanAttribute });
  readonly title = input.required<string>();
  readonly description = input<string | null>();
  readonly suggestions = input<string[]>();
  readonly checkbox = input<{ label: string; hint?: string; defaultChecked?: boolean }>();
  readonly valueLabel = input<string>();
  readonly initialValue = input("");
  readonly confirmLabel = input("Save");
  readonly confirmVariant = input<Variant>("primary");
  readonly reasonRequired = input(true);
  readonly busy = input(false);
  readonly error = input<unknown>();
  readonly close = output<void>();
  readonly confirm = output<ReasonSubmit>();

  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly reason = signal("");
  protected readonly value = signal("");
  protected readonly checked = signal(false);

  constructor() {
    effect(() => {
      if (!this.open()) return;
      const init = this.initialValue();
      untracked(() => {
        this.reason.set("");
        this.value.set(init);
        this.checked.set(!!this.checkbox()?.defaultChecked);
      });
    });
  }

  protected ok() {
    return (!this.reasonRequired() || this.reason().trim().length >= 3) && (!this.valueLabel() || this.value().trim().length > 0);
  }

  protected submit() {
    if (this.ok() && !this.busy()) this.confirm.emit({ reason: this.reason().trim(), value: this.value().trim(), checked: this.checked() });
  }

  protected chip(on: boolean) {
    return cx(
      "press rounded-full px-2.5 py-1 text-[12.5px] ring-1 transition-colors focus-visible:outline-2 focus-visible:outline-accent max-md:py-2",
      on ? "bg-accent-soft text-accent ring-[color-mix(in_oklab,var(--ac)_35%,transparent)]" : "bg-surface text-fg-2 ring-line hover:bg-surface-2",
    );
  }
}
