import { booleanAttribute, Component, computed, input, numberAttribute } from "@angular/core";
import { cx } from "../ui/cx";

/* frontend/src/components/Logo.tsx */

export const BRAND = "BluePond.ai";

let seq = 0;

/**
 * Pond monogram: a geometric "b" whose bowl holds the pond like a level gauge.
 * Built on a 64-unit grid: stem and bowl share one 7-unit stroke; the stem's centre line meets the bowl's left edge.
 * `animate` draws the stem, then the bowl, then lets the water rise. `live` keeps the water surface drifting.
 * <svg uiPondMark [size]="32" tone="auto"></svg>
 */
@Component({
  selector: "svg[uiPondMark]",
  host: { viewBox: "0 0 64 64", "aria-hidden": "true", "[attr.width]": "size()", "[attr.height]": "size()", "[class]": "cls()" },
  template: `
    <svg:defs>
      <svg:clipPath [attr.id]="clip"><svg:circle cx="32" cy="40" r="11.2" /></svg:clipPath>
    </svg:defs>
    <svg:g [attr.clip-path]="'url(#' + clip + ')'">
      <svg:g class="pond-water">
        <svg:path class="pond-wave" d="M7 41q3.5-4 7 0t7 0t7 0t7 0t7 0t7 0t7 0t7 0V60H7Z" [attr.fill]="water()" />
      </svg:g>
    </svg:g>
    <svg:path class="pond-stem" d="M17.5 9V40" [attr.stroke]="ink()" stroke-width="7" stroke-linecap="round" fill="none" pathLength="1" />
    <svg:circle
      class="pond-bowl"
      cx="32"
      cy="40"
      r="14.5"
      [attr.stroke]="ink()"
      stroke-width="7"
      fill="none"
      pathLength="1"
      transform="rotate(180 32 40)"
    />
  `,
})
export class PondMark {
  readonly size = input(32, { transform: numberAttribute });
  /** light: white ink for dark backgrounds; dark: ink for light ones; auto: follows the theme */
  readonly tone = input<"light" | "dark" | "auto">("light");
  readonly animate = input(false, { transform: booleanAttribute });
  readonly live = input(false, { transform: booleanAttribute });

  protected readonly clip = `pond-${++seq}`;
  protected readonly ink = computed(() => (this.tone() === "light" ? "#ffffff" : "var(--tx)"));
  protected readonly water = computed(() =>
    this.tone() === "light" ? "var(--color-brand-400)" : this.tone() === "auto" ? "var(--ac)" : "var(--color-brand-600)",
  );
  protected readonly cls = computed(() => cx("shrink-0 overflow-visible", this.animate() && "pond-animate", this.live() && "pond-live"));
}

/** Mark + wordmark (React <Logo>). `tone` as for PondMark (`dark` = the "dark" tone); `mark` drops the wordmark. */
@Component({
  selector: "ui-logo",
  imports: [PondMark],
  host: { class: "logo-hover flex items-center gap-2.5", "aria-label": "BluePond.ai", role: "img" },
  template: `
    <svg uiPondMark [size]="size()" [tone]="t()" [animate]="animate()" [live]="live()"></svg>
    @if (!mark()) {
      <span aria-hidden="true" [class]="wordCls()">BluePond<span [class]="t() === 'light' ? 'text-brand-300' : 'text-accent'">.ai</span></span>
    }
  `,
})
export class Logo {
  readonly dark = input(false, { transform: booleanAttribute });
  readonly tone = input<"light" | "dark" | "auto">();
  readonly animate = input(false, { transform: booleanAttribute });
  readonly live = input(false, { transform: booleanAttribute });
  readonly mark = input(false, { transform: booleanAttribute });
  readonly size = input(30, { transform: numberAttribute });

  protected readonly t = computed(() => this.tone() ?? (this.dark() ? "dark" : "light"));
  protected readonly wordCls = computed(() =>
    cx(
      "logo-word font-display text-[19px] leading-none font-semibold tracking-[-0.04em] whitespace-nowrap transition-opacity duration-200",
      this.t() === "light" ? "text-white" : "text-fg",
      this.animate() && "anim-fade",
    ),
  );
}
