import { booleanAttribute, Component, contentChildren, input } from "@angular/core";
import { cx } from "./cx";
import { Slot, slotSet } from "./slot";

/** <section uiCard title="…" subtitle="…" [flush]="true" bodyClass="…"> (React <Card>). Slots: icon, title (rich),
 * subtitle (rich), actions. The header shows when there is a title or actions. */
@Component({
  selector: "section[uiCard]",
  host: { class: "card", "[attr.title]": "null" },
  template: `
    @if (title() || s.has("title") || s.has("actions")) {
      <header class="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b border-line px-5 py-3.5">
        <div class="min-w-0">
          <h2 class="flex items-center gap-2 text-[14.5px] font-semibold tracking-[-0.01em] text-fg [&_svg]:text-fg-3">
            <ng-content select="[slot=icon]" />{{ title() }}<ng-content select="[slot=title]" />
          </h2>
          @if (subtitle() || s.has("subtitle")) {
            <p class="mt-0.5 text-xs text-fg-3">{{ subtitle() }}<ng-content select="[slot=subtitle]" /></p>
          }
        </div>
        @if (s.has("actions")) {
          <div class="flex flex-wrap items-center gap-2"><ng-content select="[slot=actions]" /></div>
        }
      </header>
    }
    <div [class]="cx(flush() ? '' : 'p-5', bodyClass())"><ng-content /></div>
  `,
})
export class Card {
  readonly title = input<string | null>();
  readonly subtitle = input<string | null>();
  readonly flush = input(false, { transform: booleanAttribute });
  readonly bodyClass = input<string>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly cx = cx;
}

/** The sticky bar for a page's primary actions (React <ActionBar>): sticky, not fixed (the page transition uses
 * transform). `hint` (or slot hint) says where things stand; the projected buttons go on the right.
 * - From md up it floats over the page as a translucent card.
 * - Phones (below md) dock it edge to edge on the bottom bar, solid; the hint takes a line of its own and the buttons
 *   share the next one. Layout's `main` drops its bottom padding while one is docked. */
@Component({
  selector: "ui-action-bar",
  host: {
    "data-action-bar": "",
    class:
      "anim-fade sticky z-20 flex flex-wrap items-center gap-x-3 gap-y-2.5 " +
      "md:bottom-3 md:rounded-xl md:bg-[color-mix(in_oklab,var(--sf)_92%,transparent)] md:px-4 md:py-3 md:shadow-[var(--shadow-raise)] md:backdrop-blur-[12px] md:backdrop-saturate-[1.3] " +
      "max-md:bottom-[var(--dock)] max-md:-mx-4 max-md:border-t max-md:border-line max-md:bg-surface max-md:px-4 max-md:py-3 sm:max-md:-mx-6 sm:max-md:px-6",
  },
  template: `
    @if (hint() || s.has("hint")) {
      <div class="flex min-w-0 flex-1 items-center gap-2 text-sm text-fg-2 max-md:basis-full">{{ hint() }}<ng-content select="[slot=hint]" /></div>
    }
    <div class="flex min-w-0 flex-wrap items-center justify-end gap-2 empty:hidden max-md:basis-full max-md:*:flex-auto md:ml-auto"><ng-content /></div>
  `,
})
export class ActionBar {
  readonly hint = input<string | null>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
}

/** <dl><div uiKv label="Policy">P-123</div></dl> (React <KV>). Slot label for a rich label. */
@Component({
  selector: "div[uiKv]",
  host: { class: "flex items-start justify-between gap-4 py-2 text-sm" },
  template: `
    <dt class="shrink-0 text-fg-3" [attr.title]="hint() ?? null">{{ label() }}<ng-content select="[slot=label]" /></dt>
    <dd class="min-w-0 text-right font-medium text-fg"><ng-content /></dd>
  `,
})
export class KV {
  readonly label = input<string>();
  readonly hint = input<string>();
}

/** A page's title row (React <PageHeader>). Slots: eyebrow, title, sub, actions. */
@Component({
  selector: "ui-page-header",
  host: { class: "flex flex-wrap items-end justify-between gap-x-4 gap-y-3", "[attr.title]": "null" },
  template: `
    <div class="min-w-0">
      @if (eyebrow() || s.has("eyebrow")) {
        <div class="mb-1 text-xs font-medium text-fg-3">{{ eyebrow() }}<ng-content select="[slot=eyebrow]" /></div>
      }
      <h1 class="font-display text-[24px] leading-[1.15] font-semibold text-fg">{{ title() }}<ng-content select="[slot=title]" /></h1>
      @if (sub() || s.has("sub")) {
        <p class="mt-1 text-sm text-fg-2">{{ sub() }}<ng-content select="[slot=sub]" /></p>
      }
    </div>
    @if (s.has("actions")) {
      <div class="flex flex-wrap items-center gap-2"><ng-content select="[slot=actions]" /></div>
    }
  `,
})
export class PageHeader {
  readonly title = input<string>();
  readonly sub = input<string | null>();
  readonly eyebrow = input<string | null>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
}

/** Heading for a section inside the claim workspace (React <SectionHeader>). Slots: title, sub, actions. */
@Component({
  selector: "ui-section-header",
  host: { class: "flex flex-wrap items-end justify-between gap-x-4 gap-y-2", "[attr.title]": "null" },
  template: `
    <div class="min-w-0">
      <h2 class="font-display text-[19px] leading-tight font-semibold text-fg">{{ title() }}<ng-content select="[slot=title]" /></h2>
      @if (sub() || s.has("sub")) {
        <p class="mt-0.5 text-sm text-fg-2">{{ sub() }}<ng-content select="[slot=sub]" /></p>
      }
    </div>
    @if (s.has("actions")) {
      <div class="flex flex-wrap items-center gap-2"><ng-content select="[slot=actions]" /></div>
    }
  `,
})
export class SectionHeader {
  readonly title = input<string>();
  readonly sub = input<string | null>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
}
