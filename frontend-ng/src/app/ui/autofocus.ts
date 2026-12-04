import { afterEveryRender, Directive, ElementRef, inject, input } from "@angular/core";

/** React's `autoFocus`: focus the element each time it lands on the page (the HTML attribute only works on page load).
 * A dialog's body is created with the component that declares it and only joins the document when the dialog opens,
 * so this watches for the element becoming connected instead of focusing once after the first render.
 * <input uiAutofocus> or [uiAutofocus]="cond". */
@Directive({ selector: "[uiAutofocus]" })
export class Autofocus {
  readonly uiAutofocus = input<boolean | "">(true);
  constructor() {
    const el = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
    let was = false;
    afterEveryRender(() => {
      const now = el.isConnected;
      if (now && !was && this.uiAutofocus() !== false) el.focus();
      was = now;
    });
  }
}
