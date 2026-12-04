import { Component, computed, input, signal } from "@angular/core";
import { LucideBookOpen } from "@lucide/angular";
import { injectTechRef } from "../queries/standards";
import { cx } from "../ui/cx";

/* frontend/src/components/TechRef.tsx */

/** "Technical reference" chip (PRD v2.1 §18.7): a short label for a check's standard, with the topic citation and the
 * limits on demand. It never shows standards text; a check with no mapping renders nothing, so the host takes no room
 * (display: contents) and React's `className` is the input `boxClass`, aimed at the real root.
 * <ui-tech-ref [checkId]="f.code" boxClass="…" /> */
@Component({
  selector: "ui-tech-ref",
  imports: [LucideBookOpen],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (q.data(); as r) {
      <span [class]="cls()">
        <button
          type="button"
          (click)="open.set(!open())"
          [attr.aria-expanded]="open()"
          class="inline-flex h-[22px] items-center gap-1.5 rounded-md px-2 text-[11.5px] font-medium text-slate-600 ring-1 ring-inset ring-slate-200 hover:bg-slate-50"
        >
          <svg lucideBookOpen class="size-3"></svg>
          Technical reference · {{ r.standard_id }}
        </button>
        @if (open()) {
          <span class="block max-w-md rounded-lg bg-slate-50 p-3 text-[12.5px] leading-relaxed text-slate-600 ring-1 ring-slate-200">
            <b class="font-semibold text-slate-800">{{ r.standard }}</b
            >{{ r.edition ? " · " + r.edition : "" }}<br />
            {{ r.section_ref }}<br />
            <span class="text-slate-500">Intent: </span>{{ r.intent }}
            @if (r.limitations) {
              <br />
              <span class="text-slate-500">Limits: </span>{{ r.limitations }}
            }
          </span>
        }
      </span>
    }
  `,
})
export class TechRef {
  readonly checkId = input<string | null | undefined>();
  readonly boxClass = input<string>();
  protected readonly open = signal(false);
  protected readonly q = injectTechRef(() => this.checkId());
  protected readonly cls = computed(() => cx("inline-flex flex-col items-start gap-1.5", this.boxClass()));
}
