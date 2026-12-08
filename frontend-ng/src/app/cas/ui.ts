import { Component, DestroyRef, inject, Injectable, input, output, signal } from "@angular/core";
import { CasIcon } from "./icons";

/* The prototype's toast, its Escape key (a modal first, then the Lens) and its modal frame. */

@Injectable({ providedIn: "root" })
export class Toasts {
  readonly list = signal<{ id: number; text: string }[]>([]);
  private n = 0;
  /** The file's toast(m): one line at the bottom centre for 2.6 s. */
  show(text: string) {
    const id = ++this.n;
    this.list.update((l) => [...l, { id, text }]);
    setTimeout(() => this.list.update((l) => l.filter((t) => t.id !== id)), 2600);
  }
}

@Component({
  selector: "cas-toasts",
  host: { class: "contents" },
  template: `@for (t of toasts.list(); track t.id) {
    <div class="toast" role="status">{{ t.text }}</div>
  }`,
})
export class CasToasts {
  protected readonly toasts = inject(Toasts);
}

/** Escape closes the newest modal, else the Lens (the file's keydown handler). */
@Injectable({ providedIn: "root" })
export class Esc {
  private readonly stack: (() => void)[] = [];
  fallback: (() => void) | null = null;
  constructor() {
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      const top = this.stack.at(-1);
      if (top) top();
      else this.fallback?.();
    });
  }
  push(fn: () => void): () => void {
    this.stack.push(fn);
    return () => {
      const i = this.stack.lastIndexOf(fn);
      if (i >= 0) this.stack.splice(i, 1);
    };
  }
}

/** The file's modal: the dimmed backdrop (a click on it closes), the white box, its h2 with the close button. `purple`
 *  and width 600 are the file's dlg(); without them it is the upload modal (740). */
@Component({
  selector: "cas-modal",
  imports: [CasIcon],
  host: { class: "contents" },
  template: `<div class="modal-bg" (click)="close.emit()">
    <div class="modal" role="dialog" [attr.aria-label]="label() || title()" [style.width]="width() ? 'min(' + width() + 'px,100%)' : null" (click)="$event.stopPropagation()">
      <h2 [style.margin-bottom]="purple() ? (sub() ? '4px' : '16px') : null" [style.color]="purple() ? 'var(--pur)' : null">
        {{ title() }}<button class="ic bare" type="button" (click)="close.emit()" aria-label="Close"><cas-i n="x" /></button>
      </h2>
      @if (sub()) {
        <div class="demo" style="font-size:13px;margin-bottom:16px">{{ sub() }}</div>
      }
      <ng-content />
    </div>
  </div>`,
})
export class CasModal {
  readonly title = input.required<string>();
  readonly sub = input<string>("");
  readonly label = input<string>("");
  readonly purple = input(false);
  readonly width = input<number | null>(null);
  readonly close = output<void>();
  constructor() {
    const off = inject(Esc).push(() => this.close.emit());
    inject(DestroyRef).onDestroy(off);
  }
}

/** A message from a failed call, in plain words. */
export const errText = (e: unknown): string => (e instanceof Error ? e.message : "Something went wrong");
