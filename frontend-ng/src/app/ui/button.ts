import { booleanAttribute, Component, computed, input } from "@angular/core";
import { LucideLoaderCircle } from "@lucide/angular";
import { btnClass, ICON_BTN, type Size, type Variant } from "./cx";

/** <button uiButton variant="secondary" size="sm" [loading]="busy">Save</button> (React <Button>). The caller's own
 * class list is merged with the button's. For a link that looks like a button use `btnClass()` on the <a>. */
@Component({
  selector: "button[uiButton]",
  imports: [LucideLoaderCircle],
  host: { "[attr.type]": "type()", "[disabled]": "disabled() || loading()", "[class]": "cls()" },
  template: `@if (loading()) {<svg lucideLoaderCircle class="size-4 animate-spin"></svg>}<ng-content />`,
})
export class Button {
  readonly variant = input<Variant>("primary");
  readonly size = input<Size>("md");
  readonly loading = input(false, { transform: booleanAttribute });
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly type = input<"button" | "submit" | "reset">("button");
  protected readonly cls = computed(() => btnClass(this.variant(), this.size()));
}

/** <button uiIconButton title="Close"><svg lucideX class="size-4"></svg></button> (React <IconButton>). */
@Component({
  selector: "button[uiIconButton]",
  host: { "[attr.type]": "type()", "[attr.title]": "title()", "[attr.aria-label]": "title()", class: ICON_BTN },
  template: `<ng-content />`,
})
export class IconButton {
  readonly title = input.required<string>();
  readonly type = input<"button" | "submit">("button");
}
