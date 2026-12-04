import { booleanAttribute, Component, computed, input } from "@angular/core";
import { LucideArrowLeftRight, LucideShieldCheck } from "@lucide/angular";
import { injectMounted } from "../core/motion";
import { titleCase } from "../lib/format";
import { CHECK_TEXT, cx } from "./cx";

/** A value's confidence chip (React <Confidence>). `verified`: the calibrated verdict (confidence-v1) when the field has
 * one; it replaces the grounding status for the shield and the colour, since a calibrated p under the threshold can
 * still be high. `values` (2 or more): different values are printed for the field and a person picks one, so no single
 * % stands for it. `stack`: in a stacked FieldTable row the small bar is left out below 768 px. */
@Component({
  selector: "ui-confidence",
  imports: [LucideArrowLeftRight, LucideShieldCheck],
  host: { "[class]": "hostCls()", "[attr.title]": "title()" },
  template: `
    @switch (kind()) {
      @case ("values") {<svg lucideArrowLeftRight class="size-3"></svg>{{ values() }} values}
      @case ("na") {n/a}
      @default {
        <span [class]="barWrap()"><span [class]="'block h-full rounded-full ' + tones()[1]" [style.width.%]="pct()"></span></span>{{ shown() }}%
        @if (shield()) {<svg lucideShieldCheck class="size-3"></svg>}
      }
    }
  `,
})
export class Confidence {
  readonly value = input<number | null | undefined>();
  readonly status = input<string>();
  readonly verified = input<boolean | undefined>(undefined);
  readonly values = input<number>();
  readonly stack = input(false, { transform: booleanAttribute });

  protected readonly kind = computed(() => {
    if ((this.values() ?? 0) > 1) return "values";
    const v = this.value();
    return v === null || v === undefined ? "na" : "pct";
  });
  protected readonly pct = computed(() => Math.round((this.value() ?? 0) * 100));
  private readonly calibrated = computed(() => this.verified() !== undefined);
  protected readonly tones = computed(() => {
    const v = this.value() ?? 0;
    return (this.calibrated() ? this.verified() : v >= 0.9)
      ? ["bg-emerald-50 text-emerald-700 ring-emerald-600/15", "bg-emerald-500"]
      : v >= 0.75
        ? ["bg-amber-50 text-amber-800 ring-amber-600/20", "bg-amber-500"]
        : ["bg-red-50 text-red-700 ring-red-600/15", "bg-red-500"];
  });
  // a calibrated 99.6% under the threshold must not read as "100%"
  protected readonly shown = computed(() => {
    const v = this.value() ?? 0;
    return this.calibrated() && v >= 0.99 && v < 1 ? (Math.floor(v * 1000) / 10).toFixed(1) : String(this.pct());
  });
  protected readonly shield = computed(() => (this.calibrated() ? !!this.verified() : this.status() === "verified"));
  protected readonly barWrap = computed(() => cx("h-1 w-6 overflow-hidden rounded-full bg-surface/80", this.stack() && "max-md:hidden"));
  protected readonly hostCls = computed(() => {
    const k = this.kind();
    if (k === "values")
      return "inline-flex items-center gap-1 rounded-md bg-amber-50 px-1.5 py-0.5 text-xs font-semibold whitespace-nowrap text-amber-800 ring-1 ring-amber-600/20 ring-inset";
    if (k === "na") return "text-xs text-fg-3";
    return cx("inline-flex items-center gap-1.5 rounded-md px-1.5 py-0.5 text-xs font-semibold ring-1 ring-inset tabular", this.tones()[0]);
  });
  protected readonly title = computed(() => {
    const k = this.kind();
    if (k === "values") return `${this.values()} different values are printed for this field. Pick the one that is right.`;
    if (k === "na") return null;
    const shown = this.shown();
    if (this.calibrated())
      return this.verified()
        ? `Verified: calibrated confidence ${shown}%, above the threshold set for 99% precision on held-out answer keys`
        : `Calibrated confidence ${shown}%: below the verified threshold, so a person looks`;
    const s = this.status();
    return s ? `${titleCase(s)}: ${CHECK_TEXT[s] ?? ""}` : `Confidence ${this.pct()}%`;
  });
}

/** A thin progress bar that grows from zero on mount (React <Progress>). */
@Component({
  selector: "ui-progress",
  host: { "[class]": "'block h-1.5 w-full overflow-hidden rounded-full bg-surface-3'" },
  template: `<div [class]="'h-full rounded-full ' + tone()" [style.width.%]="mounted() ? v() : 0" style="transition: width 800ms var(--ease-expressive)"></div>`,
})
export class Progress {
  readonly value = input.required<number>();
  readonly tone = input("bg-accent-solid");
  protected readonly mounted = injectMounted();
  protected readonly v = computed(() => Math.max(0, Math.min(100, this.value())));
}

/** Initials in a circle (React <Avatar>). */
@Component({
  selector: "ui-avatar",
  host: {
    class:
      "inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-accent-soft text-[11px] font-semibold tracking-[0.02em] text-accent ring-1 ring-accent/15 ring-inset",
  },
  template: `{{ initials() }}`,
})
export class Avatar {
  readonly initials = input.required<string>();
}
