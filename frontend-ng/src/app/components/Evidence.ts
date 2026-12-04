import { Component, computed, inject, Injectable, input, signal, type TemplateRef } from "@angular/core";
import { LucideFileSearch } from "@lucide/angular";
import type { Ref } from "../lib/types";
import { cx } from "../ui/cx";

/* frontend/src/components/Evidence.tsx. React's EvidenceProvider (a context holding the open request) is the `Evidence`
 * service here: ClaimLayout provides one per claim (`providers: [Evidence]`) and renders <ui-lens> for its `req()`, so
 * the Lens import stays out of this file (Lens imports EvidenceReq from here). */

export interface EvidenceReq {
  refs: Ref[];
  documentId?: string | null;
  title?: string;
  /** The value or amount the item states, shown over the page. */
  value?: string | null;
  /** One line on what the item says (an insight's evidence line). */
  detail?: string | null;
  /** Where the item came from (the rule and its version, or the model and the checks it passed): "How this was found".
   * React took any node; here a string or a template (rendered with ngTemplateOutlet). */
  how?: string | TemplateRef<unknown> | null;
}

/** The open proof request of one claim (React EvidenceProvider's state). */
@Injectable()
export class Evidence {
  readonly req = signal<EvidenceReq | null>(null);
  readonly show = (r: EvidenceReq): void => this.req.set(r);
  readonly close = (): void => this.req.set(null);
}

/** React useEvidence(): the function every eye / proof button calls; the request opens the Lens (PRD v2.1 §10.4). Outside
 * a claim (no provider) it does nothing, as React's default context did. Call it in a field initializer. */
export function injectEvidence(): (r: EvidenceReq) => void {
  const ev = inject(Evidence, { optional: true });
  return ev ? ev.show : () => {};
}

const uniq = <T>(xs: T[]) => Array.from(new Set(xs));
const docOf = (r: Ref, fallback?: string | null) => r.document_id || fallback || "";

/** A spreadsheet citation by its cells ("SOV!A5:K5"), or null. A long sheet name is left to the drawer ("A5:K5"). */
export function cellLabel(refs: Ref[] | null | undefined): string | null {
  const cells = uniq((refs ?? []).map((r) => r.cell ?? ""));
  if (cells.length !== 1 || !cells[0]) return null;
  return cells[0].length > 16 ? cells[0].slice(cells[0].lastIndexOf("!") + 1) : cells[0];
}

/** A box (x0, y0, x1, y1 as fractions) as absolute-position styles: bind with [style]="boxStyle(b)". */
export function boxStyle(b: number[], pad = 0): Record<string, string> {
  return {
    left: `${(b[0] - pad) * 100}%`,
    top: `${(b[1] - pad) * 100}%`,
    width: `${(b[2] - b[0] + 2 * pad) * 100}%`,
    height: `${(b[3] - b[1] + 2 * pad) * 100}%`,
  };
}

/** The detailed source link (pages listed): for tables of fields and rows. Statements on the Brief and the stage
 * summaries use ProofChip. <ui-source-button [refs]="f.source_refs" [documentId]="d.id" title="…" [value]="v" />
 * The host takes no room (display: contents); React's className is `btnClass`, on the button. */
@Component({
  selector: "ui-source-button",
  imports: [LucideFileSearch],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!refs()?.length) {
      <span class="text-xs text-fg-3">No source</span>
    } @else {
      <button type="button" (click)="open()" title="Show where this came from" [class]="cls()">
        <svg lucideFileSearch class="size-3.5"></svg>{{ text() }}
      </button>
    }
  `,
})
export class SourceButton {
  readonly refs = input<Ref[] | null | undefined>();
  readonly documentId = input<string | null>();
  readonly title = input<string>();
  readonly value = input<string | null>();
  readonly label = input<string>();
  readonly btnClass = input<string>();
  private readonly show = injectEvidence();
  protected readonly text = computed(() => {
    const refs = this.refs() ?? [];
    const pages = uniq(refs.map((r) => r.page)).sort((a, b) => a - b);
    return this.label() ?? cellLabel(refs) ?? `p.${pages.slice(0, 3).join(",")}${pages.length > 3 ? "…" : ""}`;
  });
  protected readonly cls = computed(() =>
    cx(
      "inline-flex items-center gap-1 whitespace-nowrap rounded-md bg-accent-soft px-1.5 py-0.5 text-xs font-medium text-accent transition-[filter] hover:brightness-95",
      "focus-visible:outline-2 focus-visible:outline-accent",
      this.btnClass(),
    ),
  );
  protected open() {
    this.show({ refs: this.refs() ?? [], documentId: this.documentId(), title: this.title(), value: this.value() });
  }
}

/** One proof per statement: where its first source is ("p.3", "SOV!A5"), and "+N" for the other places it was read.
 * A click opens the proof panel. Renders nothing for an item without a source (its note says where the value came
 * from), unless `empty` is given (a string, or projected content marked slot="empty").
 * <ui-proof-chip [refs]="x.source_refs" title="…" [value]="x.amount" /> */
@Component({
  selector: "ui-proof-chip",
  imports: [LucideFileSearch],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!refs()?.length) {
      {{ empty() }}<ng-content select="[slot=empty]" />
    } @else {
      <button type="button" (click)="open()" [title]="hover()" [class]="cls()">
        <svg lucideFileSearch class="size-3.5 text-fg-3 transition-colors group-hover/proof:text-accent" aria-hidden="true"></svg>
        <span class="sr-only">Source, </span>
        <span class="font-mono text-[11px] tracking-[-0.01em] text-accent">{{ text() }}</span>
        @if (more() > 0) {
          <span class="text-fg-3">+{{ more() }}<span class="sr-only"> more</span></span>
        }
      </button>
    }
  `,
})
export class ProofChip {
  readonly refs = input<Ref[] | null | undefined>();
  readonly documentId = input<string | null>();
  readonly title = input<string>();
  readonly value = input<string | null>();
  readonly detail = input<string | null>();
  readonly how = input<string | TemplateRef<unknown> | null>();
  readonly label = input<string>();
  readonly empty = input<string | null>(null);
  readonly btnClass = input<string>();
  private readonly show = injectEvidence();
  private readonly places = computed(() => uniq((this.refs() ?? []).map((r) => `${docOf(r, this.documentId())}:${r.page}`)));
  protected readonly more = computed(() => this.places().length - 1);
  protected readonly text = computed(() => {
    const head = (this.refs() ?? [])[0];
    if (!head) return "";
    return this.label() ?? (head.cell ? (cellLabel([head]) ?? head.cell) : `p.${head.page}`);
  });
  protected readonly hover = computed(() => (this.more() ? `Show the source (${this.places().length} places)` : "Show the source"));
  protected readonly cls = computed(() =>
    cx(
      // a reference tag, like a page cite in the margin: neutral at rest, the source's page in the accent
      "group/proof press inline-flex h-[22px] shrink-0 items-center gap-1 rounded-[6px] bg-surface px-1.5 text-[11.5px] font-medium whitespace-nowrap text-fg-2",
      "shadow-[0_0_0_1px_var(--bd2),0_1px_1px_rgb(16_24_40/0.04)] transition-[box-shadow,color,background-color] duration-150 hover:bg-accent-soft hover:text-accent hover:shadow-[0_0_0_1px_color-mix(in_oklab,var(--ac)_35%,transparent)]",
      "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent",
      this.btnClass(),
    ),
  );
  protected open() {
    this.show({
      refs: this.refs() ?? [],
      documentId: this.documentId(),
      title: this.title(),
      value: this.value(),
      detail: this.detail(),
      how: this.how(),
    });
  }
}
