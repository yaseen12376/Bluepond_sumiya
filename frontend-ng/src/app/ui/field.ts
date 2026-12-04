import { afterNextRender, booleanAttribute, Component, ElementRef, inject, input, signal } from "@angular/core";

let seq = 0;

/** A labelled form control (React <Field>).
 * - <ui-field label="Reason" required [error]="…" hint="…"><input class="input" …></ui-field>: the single native
 *   control gets an explicit label (for/id) and its hint or error as its description (aria-describedby), so screen
 *   readers and the accessibility tree name it.
 * - <label uiField label="…">…</label>: anything else keeps the wrapping <label> (React's non-direct case). */
@Component({
  selector: "ui-field, label[uiField]",
  host: { class: "block" },
  template: `
    @if (wrap) {
      <span class="label">{{ label() }} @if (required()) {<span aria-hidden="true" class="text-danger">*</span>}</span>
    } @else {
      <label [attr.for]="id()" class="label">{{ label() }} @if (required()) {<span aria-hidden="true" class="text-danger">*</span>}</label>
    }
    <ng-content />
    @if (error()) {
      <span [attr.id]="msgId()" class="mt-1 block text-xs text-danger">{{ error() }}</span>
    } @else if (hint()) {
      <span [attr.id]="msgId()" class="mt-1 block text-xs text-fg-3">{{ hint() }}</span>
    }
  `,
})
export class Field {
  readonly label = input.required<string>();
  readonly required = input(false, { transform: booleanAttribute });
  readonly error = input<string | null>();
  readonly hint = input<string | null>();

  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  protected readonly wrap = this.host.tagName === "LABEL";
  protected readonly id = signal(`f${++seq}`);
  protected readonly msgId = () => (this.error() || this.hint() ? `${this.id()}-msg` : null);

  constructor() {
    if (this.wrap) return;
    afterNextRender(() => {
      const control = this.host.querySelector<HTMLElement>(":scope > input, :scope > select, :scope > textarea");
      if (!control) return;
      if (control.id) this.id.set(control.id);
      else control.id = this.id();
      const sync = () => {
        const m = this.msgId();
        if (m) control.setAttribute("aria-describedby", m);
        else control.removeAttribute("aria-describedby");
        if (this.required()) control.setAttribute("aria-required", "true");
        else control.removeAttribute("aria-required");
      };
      sync();
      new MutationObserver(sync).observe(this.host, { childList: true, subtree: true });
    });
  }
}
