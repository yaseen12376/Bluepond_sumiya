import { booleanAttribute, Component, computed, input, linkedSignal, output, signal } from "@angular/core";
import { injectQuery } from "@tanstack/angular-query";
import { LucideCircleCheck, LucideFileSearch, LucideScanText, LucideSigma } from "@lucide/angular";
import { api } from "../lib/api";
import { money, plural } from "../lib/format";
import type { CmpLineT, CmpSideT, CmpStepT, DocDetail, FinFlagT, Ref } from "../lib/types";
import { cx } from "../ui/cx";
import { UI } from "../ui/index";
import { injectEvidence } from "./Evidence";
import { EvidenceCrop } from "./EvidenceCrop";
import { FlagChip } from "./finance";
import { FindingActions, isOpenFinding } from "./review";

/* frontend/src/components/Compare.tsx.
 *
 * leak-v1 (30 Nov 2026): a leakage flag side by side, so a reviewer can confirm or deny it in one view. The invoice
 * charge sits on one side and what it is checked against on the other: the estimate line, the earlier invoice's charge,
 * the estimate's O&P, or, for a charge in no line, the estimate lines nearest it. Each side shows the cited part of
 * its page with the line marked. Above them, how the amount is worked out, step by step. An amount its page does not
 * print where the line points is the model's reading: it still counts as potential leakage, and says so here. */

export const qty = (v: string | null | undefined) => (v === null || v === undefined ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }));
const OP: Record<string, { sign: string; word: string }> = {
  "−": { sign: "−", word: "minus" },
  "-": { sign: "−", word: "minus" },
  "×": { sign: "×", word: "times" },
  "=": { sign: "=", word: "equals" },
  vs: { sign: "vs", word: "against" },
};
const union = (bs: number[][]) => [Math.min(...bs.map((b) => b[0])), Math.min(...bs.map((b) => b[1])), Math.max(...bs.map((b) => b[2])), Math.max(...bs.map((b) => b[3]))];
const NOT_PRINTED = "The page does not print this amount where the line points: it is the model's reading.";

/** The word and the sign for a step's operator (unknown ones are shown as they are). */
export const opSign = (op: string) => OP[op]?.sign ?? op;
export const opWord = (op: string) => OP[op]?.word ?? op;

/** Whether a value is printed where its line points: a quiet tick, or the "model reading" mark. Nothing when unchecked.
 * <ui-printed-mark [printed]="x.printed" compact markClass="…" />  Host: display: contents. */
@Component({
  selector: "ui-printed-mark",
  imports: [LucideScanText, LucideCircleCheck],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (printed() === false) {
      <span [attr.title]="NOT_PRINTED" [class]="falseCls()">
        <svg lucideScanText class="size-3" aria-hidden="true"></svg>
        {{ compact() ? "model reading" : "amount not printed: model reading" }}
      </span>
    } @else if (printed() === true) {
      <span title="Printed on the page where the line points" [class]="trueCls()">
        <svg lucideCircleCheck class="size-3" aria-hidden="true"></svg> printed
      </span>
    }
  `,
})
export class PrintedMark {
  readonly printed = input<boolean | null | undefined>();
  readonly compact = input(false, { transform: booleanAttribute });
  readonly markClass = input<string>();
  protected readonly NOT_PRINTED = NOT_PRINTED;
  protected readonly falseCls = computed(() =>
    cx("inline-flex items-center gap-1 rounded-full bg-warn-soft px-1.5 py-px text-[11px] font-medium whitespace-nowrap text-warn", this.markClass()),
  );
  protected readonly trueCls = computed(() => cx("inline-flex items-center gap-0.5 text-[11px] whitespace-nowrap text-ok", this.markClass()));
}

/** One step's value: a quantity with its unit, or money. */
export function stepValue(s: CmpStepT): string {
  return s.qty ? `${qty(s.value)} ${s.unit ?? ""}`.trim() : money(s.value, true);
}

/** How the amount is worked out: "Billed 4 EA" − "Estimate allows 1 EA" = "3 EA over" × "$66.35" = "$199.05".
 *  Also used by the discrepancy cards on Supporting (components/Discrepancy.tsx).
 * <ol uiSteps [steps]="cmp.steps"></ol> */
@Component({
  selector: "ol[uiSteps]",
  host: { class: "flex flex-wrap items-center gap-x-2 gap-y-2.5", "aria-label": "How the amount is worked out" },
  template: `
    @for (s of steps(); track $index) {
      <li class="flex items-center gap-2">
        @if (s.op) {
          <span aria-hidden="true" class="grid size-6 shrink-0 place-items-center rounded-full bg-surface-3 text-[13px] font-semibold text-fg-2">{{ opSign(s.op) }}</span>
          <span class="sr-only">{{ opWord(s.op) }}</span>
        }
        <div [class]="boxCls(s)">
          <div class="text-[11px] leading-tight text-fg-3">{{ s.label }}</div>
          <div [class]="valCls(s)">{{ stepValue(s) }}</div>
          @if (s.printed === false) {
            <div class="mt-0.5 text-[10.5px] font-medium whitespace-nowrap text-warn" [attr.title]="NOT_PRINTED">not printed: model reading</div>
          }
        </div>
      </li>
    }
  `,
})
export class Steps {
  readonly steps = input.required<CmpStepT[]>();
  protected readonly NOT_PRINTED = NOT_PRINTED;
  protected readonly opSign = opSign;
  protected readonly opWord = opWord;
  protected readonly stepValue = stepValue;
  protected boxCls(s: CmpStepT) {
    return cx(
      "min-w-[92px] rounded-xl px-3 py-2 ring-1",
      s.result
        ? "bg-accent-soft ring-[color-mix(in_oklab,var(--ac)_30%,transparent)]"
        : s.printed === false
          ? "bg-warn-soft/50 ring-[color-mix(in_oklab,var(--am)_35%,transparent)]"
          : "bg-surface ring-line",
    );
  }
  protected valCls(s: CmpStepT) {
    return cx("num mt-0.5 text-[15px] leading-tight font-semibold whitespace-nowrap", s.result ? "text-accent" : "text-fg");
  }
}

/** The cited part of a page, with the cited lines marked (the page as the Lens shows it; boxes in its shown frame).
 * Host: display: contents (nothing, a skeleton or the crop). */
@Component({
  selector: "ui-ref-crop",
  imports: [UI, EvidenceCrop],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (head() && docId()) {
      @if (doc.isPending()) {
        <div uiSkeleton class="aspect-[12/5] w-full rounded-xl"></div>
      } @else if (pg(); as pg) {
        <ui-evidence-crop [src]="pg.image" [box]="box()" [alt]="(label() ?? 'Source') + ', page ' + head()!.page" [label]="'Page ' + head()!.page" [pad]="0.6" />
      }
    }
  `,
})
export class RefCrop {
  readonly refs = input.required<Ref[]>();
  readonly documentId = input.required<string | null>();
  readonly label = input<string>();
  protected readonly head = computed(() => this.refs().find((r) => r.page));
  protected readonly docId = computed(() => this.head()?.document_id || this.documentId() || "");
  protected readonly doc = injectQuery(() => {
    const docId = this.docId();
    return { queryKey: ["doc", docId], queryFn: () => api.get<DocDetail>(`/api/documents/${docId}`), enabled: !!docId, staleTime: 5 * 60_000 };
  });
  protected readonly pg = computed(() => this.doc.data()?.page_list.find((p) => p.number === this.head()?.page));
  protected readonly box = computed(() => {
    const pg = this.pg();
    const head = this.head();
    if (!pg || !head) return null;
    const docId = this.docId();
    const here = this.refs().filter((r) => (r.document_id || this.documentId()) === docId && r.page === head.page);
    const ids = new Set(here.flatMap((r) => r.lines ?? []));
    const bs = pg.lines.filter((l) => ids.has(l.id)).map((l) => l.bbox);
    return bs.length ? union(bs) : (here.find((r) => r.bbox)?.bbox ?? null);
  });
}

/** <div uiCmpCell label="Qty" value="3 EA" [printed]="p" strong></div>  (a dl child: the host is React's div) */
@Component({
  selector: "div[uiCmpCell]",
  imports: [PrintedMark],
  host: { class: "block min-w-0" },
  template: `
    <dt class="text-[11px] text-fg-3">{{ label() }}</dt>
    <dd [class]="cls()">{{ value() }}</dd>
    <dd class="min-h-4"><ui-printed-mark [printed]="printed()" compact /></dd>
  `,
})
export class CmpCell {
  readonly label = input.required<string>();
  readonly value = input.required<string>();
  readonly printed = input<boolean | null | undefined>();
  readonly strong = input(false, { transform: booleanAttribute });
  protected readonly cls = computed(() => cx("num text-[14px] whitespace-nowrap", this.strong() ? "font-semibold text-fg" : "text-fg"));
}

/** One line of a side: its page crop, its name and its qty, unit price and total. <ui-line-card [l]="line" /> */
@Component({
  selector: "ui-line-card",
  imports: [RefCrop, CmpCell],
  host: { class: "block space-y-2.5", "[attr.title]": "null" },
  template: `
    <ui-ref-crop [refs]="l().refs" [documentId]="l().document_id" [label]="l().name" />
    <div>
      <div class="text-[13.5px] leading-snug font-medium text-pretty text-fg">{{ l().name }}</div>
      @if (l().room) {
        <div class="text-[12px] text-fg-3">{{ l().room }}</div>
      }
    </div>
    <dl class="grid grid-cols-3 gap-2">
      <div uiCmpCell label="Qty" [value]="qtyText()" [printed]="l().printed.qty"></div>
      <div uiCmpCell label="Unit price" [value]="money(l().unit_price, true)" [printed]="l().printed.unit_price"></div>
      <div uiCmpCell label="Total" [value]="money(l().total, true)" [printed]="l().printed.total" strong></div>
    </dl>
  `,
})
export class LineCard {
  readonly l = input.required<CmpLineT>();
  protected readonly money = money;
  protected readonly qtyText = computed(() => {
    const l = this.l();
    return l.qty === null ? "—" : `${qty(l.qty)} ${l.unit ?? ""}`.trim();
  });
}

/** The estimate lines nearest a charge that matches none: pick one to see it on its page. */
@Component({
  selector: "ui-closest",
  imports: [LineCard],
  host: { "[class]": "cls()", "[attr.title]": "null" },
  template: `
    @if (!lines().length) {
      <p class="text-[13px] text-fg-2">No line of {{ label() }} shares a word with this charge.</p>
    } @else {
      <div class="text-[12px] font-medium text-fg-2">Nearest lines in {{ label() }}, by words in common</div>
      <ul class="space-y-1.5">
        @for (l of lines(); track l.output_id; let i = $index) {
          <li>
            <button type="button" [attr.aria-pressed]="i === pick()" (click)="pick.set(i)" [class]="btnCls(i)">
              <span class="min-w-0 flex-1 truncate">{{ l.name }}</span>
              <span class="num shrink-0 text-[11.5px] text-fg-3">{{ pct(l) }}% words</span>
              <span class="num shrink-0 text-[12.5px]">{{ money(l.total, true) }}</span>
            </button>
          </li>
        }
      </ul>
      <ui-line-card [l]="cur()" />
    }
  `,
})
export class Closest {
  readonly lines = input.required<CmpLineT[]>();
  readonly label = input.required<string>();
  protected readonly pick = signal(0);
  protected readonly money = money;
  protected readonly cls = computed(() => (this.lines().length ? "block space-y-3" : "block"));
  protected readonly cur = computed(() => this.lines()[Math.min(this.pick(), this.lines().length - 1)]);
  protected pct(l: CmpLineT) {
    return Math.round((l.score ?? 0) * 100);
  }
  protected btnCls(i: number) {
    return cx(
      "press flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] ring-1 transition-colors",
      i === this.pick() ? "bg-surface text-fg ring-[color-mix(in_oklab,var(--ac)_40%,transparent)]" : "text-fg-2 ring-line hover:bg-surface",
    );
  }
}

/** One side of the comparison. <section uiSidePanel [side]="cmp.left" tone="left" [closest]="cmp.closest"></section> */
@Component({
  selector: "section[uiSidePanel]",
  imports: [LineCard, RefCrop, PrintedMark, Closest, LucideFileSearch],
  host: { class: "flex min-w-0 flex-col gap-3.5 rounded-2xl bg-surface-2 p-3.5 ring-1 ring-line sm:p-4", "[attr.aria-label]": "aria()" },
  template: `
    <header class="flex flex-wrap items-center gap-2">
      <span [class]="roleCls()">{{ side().role }}</span>
      <span class="min-w-0 truncate text-[13.5px] font-medium text-fg">{{ side().label }}</span>
      @if (refs().length > 0) {
        <button
          type="button"
          (click)="show({ refs: refs(), documentId: side().document_id, title: side().label })"
          class="press ml-auto inline-flex items-center gap-1 rounded-md bg-surface px-2 py-1 text-[12px] font-medium text-accent shadow-[0_0_0_1px_var(--bd2)] hover:bg-accent-soft"
        >
          <svg lucideFileSearch class="size-3.5" aria-hidden="true"></svg> Open page
        </button>
      }
    </header>
    @for (l of lines(); track l.output_id) {
      <ui-line-card [l]="l" />
    }
    @if (side().lines.length > 3 && !all()) {
      <button type="button" class="link self-start text-[12.5px]" (click)="all.set(true)">Show the other {{ plural(side().lines.length - 3, "line") }}</button>
    }
    @if (!side().lines.length && side().values.length > 0) {
      <ui-ref-crop [refs]="side().refs" [documentId]="side().document_id" [label]="side().label" />
    }
    @if (side().values.length > 0) {
      <dl class="divide-y divide-line rounded-xl bg-surface ring-1 ring-line">
        @for (x of side().values; track x.label) {
          <div class="flex items-center gap-3 px-3 py-2">
            <dt class="w-28 shrink-0 text-[12px] text-fg-3">{{ x.label }}</dt>
            <dd [class]="valCls(x.money)">{{ x.value ? (x.money ? money(x.value, true) : x.value) : "—" }}</dd>
            <dd><ui-printed-mark [printed]="x.printed" compact /></dd>
          </div>
        }
      </dl>
    }
    @if (side().note) {
      <p class="text-[13px] text-pretty text-fg-2">{{ side().note }}</p>
    }
    @if (closest()) {
      <ui-closest [lines]="closest()!" [label]="side().label" />
    }
  `,
})
export class SidePanel {
  readonly side = input.required<CmpSideT>();
  readonly tone = input.required<"left" | "right">();
  readonly closest = input<CmpLineT[]>();
  protected readonly show = injectEvidence();
  protected readonly all = signal(false);
  protected readonly money = money;
  protected readonly plural = plural;
  protected readonly lines = computed(() => (this.all() ? this.side().lines : this.side().lines.slice(0, 3)));
  protected readonly refs = computed(() => (this.side().refs.length ? this.side().refs : this.side().lines.flatMap((l) => l.refs)));
  protected readonly aria = computed(() => `${this.side().role}: ${this.side().label}`);
  protected readonly roleCls = computed(() =>
    cx("rounded-md px-1.5 py-0.5 text-[10.5px] font-semibold tracking-[0.06em] uppercase", this.tone() === "left" ? "bg-warn-soft text-warn" : "bg-accent-soft text-accent"),
  );
  protected valCls(isMoney: boolean | undefined) {
    return cx("min-w-0 flex-1 truncate text-[13.5px] text-fg", isMoney && "num font-medium");
  }
}

/** The side-by-side drawer of one leakage flag, with the decision under it.
 * <ui-compare-drawer [f]="open()" [claimId]="id" [canAct]="a" (close)="open.set(null)" />  (React `f` null = closed;
 * the flag is kept while the drawer slides out.) The host takes no room (the drawer floats in an overlay). */
@Component({
  selector: "ui-compare-drawer",
  imports: [UI, FlagChip, PrintedMark, Steps, SidePanel, FindingActions, LucideSigma],
  host: { class: "hidden" },
  template: `
    <ui-drawer [open]="!!f()" (close)="close.emit()" width="max-w-6xl">
      @if (x(); as x) {
        <span slot="title" class="flex flex-wrap items-center gap-2">
          @if (x.category === "total") {
            <span class="chip gap-1.5"><svg lucideSigma class="size-3" aria-hidden="true"></svg> Total mismatch</span>
          } @else {
            <ui-flag-chip [category]="$any(x.category)" />
          }
          <span class="text-pretty">{{ x.title }}</span>
        </span>
      }
      @if (x(); as x) {
        <span slot="subtitle" class="flex flex-wrap items-center gap-x-2 gap-y-1">
          @if (x.invoice) {
            <span class="mono-id">{{ x.invoice }}</span>
          }
          @if (x.category !== "total") {
            <span>· Potential leakage <span class="num font-medium text-fg">{{ money(x.amount, true) }}</span></span>
          }
          @if (x.amount_printed === false) {
            <ui-printed-mark [printed]="false" />
          }
        </span>
      }
      @if (x(); as x) {
        <div slot="footer" class="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
          <div class="min-w-0 text-[12.5px] text-pretty text-fg-3">{{ footText() }}</div>
          @if (x.finding && canAct()) {
            <div class="-mt-2.5"><ui-finding-actions [f]="x.finding" [claimId]="claimId()" /></div>
          } @else if (x.finding && !isOpen(x.finding.status)) {
            <span uiPill [status]="x.finding.status"></span>
          }
        </div>
      }
      @if (x(); as x) {
        @if (x.compare; as cmp) {
          <div class="space-y-5 p-4 sm:p-5">
            <section>
              <h4 class="eyebrow mb-2">How the amount is worked out</h4>
              <ol uiSteps [steps]="cmp.steps"></ol>
              @if (cmp.same) {
                <p class="mt-2.5 text-[13px] text-fg-2">Both carry {{ cmp.same }}.</p>
              }
            </section>
            <div class="grid items-start gap-4 md:grid-cols-2">
              <section uiSidePanel [side]="cmp.left" tone="left"></section>
              @if (cmp.right) {
                <section uiSidePanel [side]="cmp.right" tone="right" [closest]="cmp.closest"></section>
              }
            </div>
          </div>
        } @else {
          <p class="p-5 text-[13px] text-fg-2">{{ x.detail }}</p>
        }
      }
    </ui-drawer>
  `,
})
export class CompareDrawer {
  readonly f = input.required<FinFlagT | null>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  readonly close = output<void>();
  protected readonly money = money;
  protected readonly isOpen = isOpenFinding;
  /** keep the flag while the drawer slides out */
  private readonly last = linkedSignal<FinFlagT | null, FinFlagT | null>({ source: this.f, computation: (n, prev) => n ?? prev?.value ?? null });
  protected readonly x = computed(() => this.f() ?? this.last());
  protected readonly footText = computed(() => {
    const x = this.x();
    const group = x?.group && x.group.lines > 1 ? x.group : null;
    return group
      ? `One decision covers the ${group.lines} charges on ${x?.invoice ?? "this invoice"} that match no estimate line (${money(group.amount, true)}).`
      : "Potential leakage is not savings until a reviewer confirms it.";
  });
}
