import { computed, Directive, input, type Signal } from "@angular/core";

/* Named content slots. React passes nodes as props (title={...}, actions={...}); here the caller marks projected
 * content with slot="name" (on an element or an <ng-container>), the component projects it with
 * <ng-content select="[slot=name]"> and asks `s.has(...)` whether a slot was filled, to render its wrapper only then
 * (React's `{actions && <div>…</div>}`). The compiler only accepts a query as a field's own initializer, so a component
 * declares two fields:
 *   private readonly slotEls = contentChildren(Slot);
 *   protected readonly s = slotSet(this.slotEls); */

@Directive({ selector: "[slot]" })
export class Slot {
  readonly slot = input.required<string>();
}

/** Which slots the caller filled: `has("actions")`. */
export function slotSet(list: Signal<readonly Slot[]>): { has: (name: string) => boolean; list: Signal<readonly Slot[]> } {
  const names = computed(() => new Set(list().map((s) => s.slot())));
  return { has: (name: string) => names().has(name), list };
}
