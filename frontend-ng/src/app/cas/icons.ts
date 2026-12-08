import { Component, computed, input } from "@angular/core";

/* The prototype's icons (its `I` and `navIc` tables, plus the few drawn inline in its markup), as one component so a
 * template can say <cas-i n="warn" />. Each keeps the file's own size, stroke width and colour; `s`, `c` and `rot` stand
 * for the file's string replaces (I.ok.replace(/22/g,'18'), I.warn.replace('#d93045',c), the chevron's rotate). */

type Def = [size: number | null, width: number, stroke: string];
const D: Record<string, Def> = {
  search: [18, 2.2, "currentColor"],
  chev: [16, 2.4, "currentColor"],
  down: [18, 2.4, "currentColor"],
  arrow: [20, 2.2, "currentColor"],
  back: [22, 2.2, "currentColor"],
  retry: [20, 2.2, "currentColor"],
  warn: [22, 2, "#d93045"],
  ok: [22, 2, "#1e9e5a"],
  doc: [15, 1.8, "currentColor"],
  img: [15, 1.8, "currentColor"],
  upload: [18, 2, "currentColor"],
  download: [18, 2, "currentColor"],
  x: [20, 2.2, "currentColor"],
  clip: [22, 1.8, "#4f2bd6"],
  cal: [18, 1.9, "currentColor"],
  sort: [12, 2.4, "#4f2bd6"],
  xcircle: [28, 2, "currentColor"],
  shield: [26, 2, "currentColor"],
  eye: [19, 2, "currentColor"],
  dashboard: [null, 2, "currentColor"],
  workbench: [null, 2, "currentColor"],
  reports: [null, 2, "currentColor"],
  audit: [null, 2, "currentColor"],
};

@Component({
  selector: "cas-i",
  host: { class: "contents" },
  template: `<svg
    [attr.width]="size()"
    [attr.height]="size()"
    viewBox="0 0 24 24"
    fill="none"
    [attr.stroke]="stroke()"
    [attr.stroke-width]="def()[1]"
    [attr.class]="n() === 'down' ? 'chev' : null"
    [style.transform]="rot() !== null ? 'rotate(' + rot() + 'deg)' : null"
    aria-hidden="true"
  >
    @switch (n()) {
      @case ("search") {
        <circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" />
      }
      @case ("chev") {
        <path d="m9 6 6 6-6 6" />
      }
      @case ("down") {
        <path d="m6 9 6 6 6-6" />
      }
      @case ("arrow") {
        <path d="M4 12h15m-6-6 6 6-6 6" />
      }
      @case ("back") {
        <path d="M20 12H5m6-6-6 6 6 6" />
      }
      @case ("retry") {
        <path d="M20 12a8 8 0 1 1-2.3-5.6M20 4v5h-5" />
      }
      @case ("warn") {
        <path d="M12 3 2 20h20z" /><path d="M12 10v4m0 3v.5" />
      }
      @case ("ok") {
        <circle cx="12" cy="12" r="9" /><path d="m8 12 3 3 5-6" />
      }
      @case ("doc") {
        <path d="M6 2h9l5 5v15H6z" /><path d="M14 2v6h6M9 13h7M9 17h7" />
      }
      @case ("img") {
        <rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="9" cy="10" r="2" /><path d="m3 18 6-5 4 3 3-2 5 4" />
      }
      @case ("upload") {
        <path d="M12 16V4m-5 5 5-5 5 5M4 16v4h16v-4" />
      }
      @case ("download") {
        <path d="M12 4v12m-5-5 5 5 5-5M4 16v4h16v-4" />
      }
      @case ("x") {
        <path d="M6 6l12 12M18 6 6 18" />
      }
      @case ("clip") {
        <rect x="5" y="4" width="14" height="18" rx="2" /><path d="M9 2h6v4H9zM8 12l2 2 3-3M8 18h8" />
      }
      @case ("cal") {
        <rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4m8-4v4" />
      }
      @case ("sort") {
        <path d="M7 4v16m-4-4 4 4 4-4M17 20V4m-4 4 4-4 4 4" />
      }
      @case ("xcircle") {
        <circle cx="12" cy="12" r="9" /><path d="m9 9 6 6m0-6-6 6" />
      }
      @case ("shield") {
        <path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z" /><path d="m8.5 12 2.5 2.5 4.5-5" />
      }
      @case ("eye") {
        <path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" />
      }
      @case ("dashboard") {
        <path d="M5 20v-6M10 20V9M15 20v-9M20 20V5" />
      }
      @case ("workbench") {
        <path d="m12 3 9 5-9 5-9-5z" /><path d="m3 13 9 5 9-5" />
      }
      @case ("reports") {
        <path d="M6 2h9l5 5v15H6z" /><path d="M9 12h7M9 16h7" />
      }
      @case ("audit") {
        <circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" />
      }
    }
  </svg>`,
})
export class CasIcon {
  readonly n = input.required<string>();
  /** width and height in px (the file's default for the icon when unset) */
  readonly s = input<number | null>(null);
  /** stroke colour (the file's default for the icon when unset) */
  readonly c = input<string | null>(null);
  /** a rotation in degrees (the expand chevrons) */
  readonly rot = input<number | null>(null);
  protected readonly def = computed<Def>(() => D[this.n()] ?? [18, 2, "currentColor"]);
  protected readonly size = computed(() => this.s() ?? this.def()[0]);
  protected readonly stroke = computed(() => this.c() ?? this.def()[2]);
}
