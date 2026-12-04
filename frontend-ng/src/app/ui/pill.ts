import { booleanAttribute, Component, computed, contentChildren, input } from "@angular/core";
import { titleCase } from "../lib/format";
import { cx, LIVE, STATUS_LABEL, STATUS_TONE, TONES, VERDICT, type Tone, type VerdictTone } from "./cx";
import { Slot, slotSet } from "./slot";

/** <span uiPill status="open"></span>, <span uiPill [status]="c.status">{{ c.status_label }}</span> or with
 * [label]="c.status_label" (React <Pill>: children ?? STATUS_LABEL ?? titleCase). Projected content wins over the
 * status's own label, as React's children did: the label hides when the content wrapper is not :empty, so no flag is
 * needed (`custom` still hides the label outright). A live status (processing, queued …) shows the pulsing dot.
 * Both wrappers are `display: contents`, so what they hold sits in the pill's flex row as React's children did: an icon
 * and its words, or a count span and its label, get the 6 px gap between them (a wrapper box gave a 3 px space), and
 * copied text keeps a table row on one line (a wrapper box is block-level for innerText). */
@Component({
  selector: "span[uiPill]",
  host: { "[class]": "cls()" },
  template: `
    @if (live()) {<span class="live-dot"></span>} @else if (dot()) {<span class="size-1.5 rounded-full bg-current"></span>}
    <span class="pill-own contents empty:hidden"><ng-content /></span>@if (!custom()) {<span class="contents [.pill-own:not(:empty)+&]:hidden">{{ text() }}</span>}
  `,
})
export class Pill {
  readonly status = input<string | null>();
  readonly tone = input<Tone>();
  readonly label = input<string | null>();
  readonly dot = input(false, { transform: booleanAttribute });
  readonly custom = input(false, { transform: booleanAttribute });
  protected readonly live = computed(() => LIVE.has(this.status() ?? ""));
  protected readonly text = computed(() => this.label() ?? STATUS_LABEL[this.status() ?? ""] ?? titleCase(this.status()));
  protected readonly cls = computed(() =>
    cx(
      "inline-flex h-[22px] items-center gap-1.5 whitespace-nowrap rounded-md px-2 text-[11.5px] font-medium ring-1 ring-inset",
      TONES[this.tone() ?? STATUS_TONE[this.status() ?? ""] ?? "slate"],
    ),
  );
}

/** The short answer for an item, in its tone: "Damage", "Needs a look", "Context", "Passed" (React <Verdict>). Slot icon
 * replaces the dot. */
@Component({
  selector: "span[uiVerdict]",
  host: { "[class]": "cls()" },
  template: `
    @if (s.has("icon")) {<span class="[&_svg]:size-3.5"><ng-content select="[slot=icon]" /></span>} @else {<span aria-hidden="true" class="size-1.5 rounded-full bg-current"></span>}
    <ng-content />
  `,
})
export class Verdict {
  readonly tone = input.required<VerdictTone>();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly cls = computed(() =>
    cx("inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-[12px] leading-5 font-medium whitespace-nowrap", VERDICT[this.tone()]),
  );
}
