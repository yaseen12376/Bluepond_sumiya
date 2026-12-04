import { booleanAttribute, Component, computed, contentChildren, input } from "@angular/core";
import { LucideCircleCheck, LucideCircleExclamationPoint, LucideInfo, LucideLoaderCircle } from "@lucide/angular";
import { errText } from "../core/toast";
import { cx } from "./cx";
import { Slot, slotSet } from "./slot";

/** <ui-loading /> or <ui-loading full label="Signing in" /> (React <Loading>). */
@Component({
  selector: "ui-loading",
  imports: [LucideLoaderCircle],
  host: { "[class]": "cls()" },
  template: `<svg lucideLoaderCircle class="size-4 animate-spin text-accent"></svg> {{ label() }}…`,
})
export class Loading {
  readonly full = input(false, { transform: booleanAttribute });
  readonly label = input("Loading");
  protected readonly cls = computed(() => cx("flex items-center justify-center gap-2 text-sm text-fg-3", this.full() ? "h-screen" : "py-16"));
}

/** An error, in words (React <ErrorBox>). */
@Component({
  selector: "ui-error-box",
  imports: [LucideCircleExclamationPoint],
  host: { class: "flex items-start gap-2 rounded-lg bg-danger-soft px-3 py-2.5 text-sm text-danger ring-1 ring-danger/20" },
  template: `<svg lucideCircleExclamationPoint class="mt-0.5 size-4 shrink-0"></svg><span>{{ text() }}</span>`,
})
export class ErrorBox {
  readonly error = input<unknown>();
  protected readonly text = computed(() => errText(this.error()));
}

/** An empty state (React <Empty>). Slots: icon, action; the projected content is the explanation (shown when there is
 * some, as React's `children &&`). */
@Component({
  selector: "ui-empty",
  host: { class: "anim-fade flex flex-col items-center justify-center gap-2 px-4 py-10 text-center", "[attr.title]": "null" },
  template: `
    @if (s.has("icon")) {
      <div class="relative mb-1 grid size-11 place-items-center rounded-xl bg-surface-3 text-fg-3 ring-1 ring-line ring-inset [&_svg]:size-5">
        <ng-content select="[slot=icon]" />
      </div>
    }
    <div class="font-display text-[15px] font-semibold text-fg">{{ title() }}</div>
    <div class="max-w-md text-sm text-pretty text-fg-2 empty:hidden"><ng-content /></div>
    @if (s.has("action")) {<div class="mt-2"><ng-content select="[slot=action]" /></div>}
  `,
})
export class Empty {
  readonly title = input.required<string>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
}

/** A one-line notice in a tone (React <Notice>). */
@Component({
  selector: "ui-notice",
  imports: [LucideCircleExclamationPoint, LucideCircleCheck, LucideInfo],
  host: { "[class]": "cls()" },
  template: `
    @switch (icon()) {
      @case ("alert") {<svg lucideCircleExclamationPoint [class]="iconCls()"></svg>}
      @case ("ok") {<svg lucideCircleCheck [class]="iconCls()"></svg>}
      @default {<svg lucideInfo [class]="iconCls()"></svg>}
    }
    <div class="min-w-0"><ng-content /></div>
  `,
})
export class Notice {
  readonly tone = input<"info" | "warn" | "ok" | "danger">("info");
  private readonly styles = computed(
    () =>
      ({
        info: ["bg-accent-soft ring-accent/15", "text-accent"],
        warn: ["bg-warn-soft ring-warn/20", "text-warn"],
        ok: ["bg-ok-soft ring-ok/20", "text-ok"],
        danger: ["bg-danger-soft ring-danger/20", "text-danger"],
      })[this.tone()],
  );
  protected readonly icon = computed(() => (this.tone() === "warn" || this.tone() === "danger" ? "alert" : this.tone() === "ok" ? "ok" : "info"));
  protected readonly cls = computed(() => cx("flex items-start gap-2 rounded-lg px-3 py-2.5 text-sm text-fg ring-1 ring-inset", this.styles()[0]));
  protected readonly iconCls = computed(() => cx("mt-0.5 size-4 shrink-0", this.styles()[1]));
}
