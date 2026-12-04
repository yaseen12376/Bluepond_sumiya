import { afterRenderEffect, booleanAttribute, Component, computed, contentChildren, DestroyRef, ElementRef, inject, input, output, viewChild, type Signal } from "@angular/core";
import { RouterLink } from "@angular/router";
import { LucideArrowUpRight, LucideCamera, LucideFiles, LucideMaximize2 } from "@lucide/angular";
import { injectUrl } from "../core/router";
import { prefersReducedMotion } from "../core/motion";
import { plainKey } from "../core/navstate";
import { money, plural, titleCase } from "../lib/format";
import type { Ref } from "../lib/types";
import type { DiscCardT, DiscPhotoT, DiscSideT, DiscViewT } from "../lib/types/discrepancies";
import { cx } from "../ui/cx";
import { Disclosure } from "../ui/disclosure";
import { Pill } from "../ui/pill";
import { Slot, slotSet } from "../ui/slot";
import { Steps } from "./Compare";
import { injectEvidence, ProofChip } from "./Evidence";
import { EvidenceCrop } from "./EvidenceCrop";
import { FindingActions } from "./review";
import { NeedBlock } from "./StageScreen";

/* frontend/src/components/Discrepancy.tsx.
 *
 * disc-v1 (1 Dec 2026): where the file disagrees with itself, side by side, for a person to decide on Supporting. A
 * photo against the text about it ("the text says replace the whole door, the photo shows a small stain"), or two
 * documents that describe the damage, its cause or the reports differently. Layout A (the user's choice): "The file
 * says" next to "The photo shows"; on a phone they stack with the photo first. The answer and the decision come
 * first; what a photo cannot show is folded. A card raised before disc-v1 shows its own title, detail and source. */

const photoSrc = (documentId: string) => `/files/documents/${documentId}/pages/1`;
/** The photo's damaged share of its item in words. */
export const share = (s: number) => (s < 0.01 ? "under 1%" : `about ${Math.round(s * 100)}%`);

/* Keyboard (QOL, 1 Dec): once a card is selected (clicked, tabbed to, or the next one after a decision), J and K step
 * through the cards and O opens its photo or page. J and K step through claims everywhere else (ClaimPager), so they
 * only change meaning while a card has the focus. */
const CARD = "[data-disc]";
const cardsIn = (list: HTMLElement) => Array.from(list.querySelectorAll<HTMLElement>(`:scope > ${CARD}`));

function focusCard(el: HTMLElement | null | undefined) {
  if (!el) return;
  el.focus({ preventScroll: true });
  el.scrollIntoView({ block: "nearest", behavior: prefersReducedMotion() ? "auto" : "smooth" });
}

/** After a decision the card leaves the list: the next one (or the one before, at the end) takes the focus. */
function advanceFrom(me: HTMLElement | null) {
  const list = me?.parentElement;
  if (!me || !list) return;
  const cards = cardsIn(list);
  const i = cards.indexOf(me);
  focusCard(cards[i + 1] ?? cards[i - 1]);
}

/** The URL's #fragment with its "#", or "" (React `useLocation().hash`). */
function injectHash(): Signal<string> {
  const url = injectUrl();
  return computed(() => {
    const k = url().indexOf("#");
    return k < 0 ? "" : url().slice(k);
  });
}

/** React useCardKeys(listRef): J / K / O while a card has the focus. Call in a field initializer or the constructor. */
function injectCardKeys(list: () => HTMLElement | null | undefined) {
  // on document, so it runs before the claim pager's window listener and can keep J and K for itself
  const fn = (e: KeyboardEvent) => {
    const k = e.key.toLowerCase();
    if ((k !== "j" && k !== "k" && k !== "o") || e.shiftKey || !plainKey(e)) return;
    const ul = list();
    const cur = (document.activeElement as HTMLElement | null)?.closest<HTMLElement>(CARD);
    if (!ul || !cur || cur.parentElement !== ul) return;
    e.preventDefault();
    if (k === "o") {
      // the photo when the card has one, else the first document's page
      (cur.querySelector<HTMLButtonElement>("button[data-proof]") ?? cur.querySelector<HTMLButtonElement>("[data-proof] button"))?.click();
      return;
    }
    const cards = cardsIn(ul);
    focusCard(cards[cards.indexOf(cur) + (k === "j" ? 1 : -1)]);
  };
  document.addEventListener("keydown", fn);
  inject(DestroyRef).onDestroy(() => document.removeEventListener("keydown", fn));
}

/** React useDeepLink(ready): a link to #d-<finding id> (a Brief card, a shared link) opens that card: scrolled to and
 * selected. */
function injectDeepLink(ready: () => boolean) {
  const hash = injectHash();
  afterRenderEffect((onCleanup) => {
    const h = hash();
    if (!ready() || !h.startsWith("#d-")) return;
    const el = document.getElementById(h.slice(1));
    if (!el) return;
    el.focus({ preventScroll: true });
    el.scrollIntoView({ block: "center", behavior: prefersReducedMotion() ? "auto" : "smooth" });
    el.setAttribute("data-lit", "");
    const t = window.setTimeout(() => el.removeAttribute("data-lit"), 2400);
    onCleanup(() => window.clearTimeout(t));
  });
}

/** The photo's measures in words: "Minor damage · about 4% of the door · whole door in frame". */
export function photoFacts(p: DiscPhotoT): string[] {
  const item = p.item ?? "item";
  return [
    p.severity ? `${titleCase(p.severity)} damage` : null,
    p.share !== null && p.share !== undefined ? `${share(p.share)} of the ${item}` : null,
    p.whole === true ? `whole ${item} in frame` : p.whole === false ? `only part of the ${item} in frame` : null,
  ].filter((x): x is string => !!x);
}

/** <ui-kind-chip [kind]="c.kind" />  Host: display: contents (the root is one of two chips). */
@Component({
  selector: "ui-kind-chip",
  imports: [LucideCamera, LucideFiles],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (kind() === "photo_text") {
      <span class="inline-flex h-[22px] items-center gap-1 rounded-md bg-warn-soft px-1.5 text-[11.5px] font-medium text-warn">
        <svg lucideCamera class="size-3.5" aria-hidden="true"></svg> Photo vs text
      </span>
    } @else {
      <span class="inline-flex h-[22px] items-center gap-1 rounded-md bg-accent-soft px-1.5 text-[11.5px] font-medium text-accent">
        <svg lucideFiles class="size-3.5" aria-hidden="true"></svg> Documents disagree
      </span>
    }
  `,
})
export class KindChip {
  readonly kind = input.required<DiscCardT["kind"]>();
}

/** <header uiSideHead eyebrow="The file says" [label]="l" tone="file"><span slot="proof">…</span></header> */
@Component({
  selector: "header[uiSideHead]",
  host: { class: "flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1" },
  template: `
    <span [class]="eyebrowCls()">{{ eyebrow() }}</span>
    @if (label()) {
      <span class="min-w-0 truncate text-[12.5px] text-fg-3">{{ label() }}</span>
    }
    @if (s.has("proof")) {
      <span class="ml-auto"><ng-content select="[slot=proof]" /></span>
    }
  `,
})
export class SideHead {
  readonly eyebrow = input.required<string>();
  readonly label = input<string | null>();
  readonly tone = input.required<"file" | "photo">();
  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  protected readonly eyebrowCls = computed(() =>
    cx("rounded-md px-1.5 py-0.5 text-[10.5px] font-semibold tracking-[0.06em] uppercase", this.tone() === "photo" ? "bg-warn-soft text-warn" : "bg-surface-3 text-fg-2"),
  );
}

/** What a document says: its words (clipped), its values, a note, and its page one click away.
 * <section uiTextSide [s]="side" eyebrow="The file says"></section> */
@Component({
  selector: "section[uiTextSide]",
  imports: [SideHead, ProofChip, Slot],
  host: {
    class: "flex min-w-0 flex-col gap-2.5 rounded-2xl bg-surface-2 p-3.5 ring-1 ring-line sm:p-4",
    "[attr.aria-label]": "aria()",
  },
  template: `
    <header uiSideHead [eyebrow]="eyebrow()" [label]="label()" tone="file">
      <span slot="proof" data-proof>
        <ui-proof-chip [refs]="s().refs" [documentId]="s().document_id" [title]="s().label" [detail]="s().quote" btnClass="max-md:hit-44" />
      </span>
    </header>
    @if (s().quote) {
      <blockquote class="border-l-2 border-line-2 pl-3 text-[14px] leading-snug text-pretty text-fg">“{{ s().quote }}”</blockquote>
    }
    @if (s().values.length > 0) {
      <dl class="divide-y divide-line rounded-xl bg-surface ring-1 ring-line">
        @for (x of s().values; track x.label) {
          <div class="flex items-center gap-3 px-3 py-2">
            <dt class="w-28 shrink-0 text-[12px] text-fg-3">{{ x.label }}</dt>
            <dd [class]="valCls(x.money)">{{ x.value ? (x.money ? money(x.value, true) : x.value) : "—" }}</dd>
          </div>
        }
      </dl>
    }
    @if (s().note) {
      <p class="text-[13px] text-pretty text-fg-2">{{ s().note }}</p>
    }
    @if (!s().quote && !s().values.length && !s().note) {
      <p class="text-[13px] text-fg-3">Open the page to read it.</p>
    }
  `,
})
export class TextSide {
  readonly s = input.required<DiscSideT>();
  readonly eyebrow = input.required<string>();
  protected readonly money = money;
  protected readonly label = computed(() => {
    const s = this.s();
    return s.label && s.label !== s.role ? s.label : null;
  });
  protected readonly aria = computed(() => `${this.eyebrow()}${this.label() ? `, ${this.label()}` : ""}`);
  protected valCls(isMoney: boolean | undefined) {
    return cx("min-w-0 flex-1 truncate text-[13.5px] text-fg", isMoney && "num font-medium");
  }
}

/** What the photo shows: the photo with the damage boxed and the whole item outlined, then the reading in words.
 * On a phone the photo comes first (the user's choice, 1 Dec). <section uiPhotoSide [s]="side" [p]="photo" eyebrow="…"></section> */
@Component({
  selector: "section[uiPhotoSide]",
  imports: [SideHead, EvidenceCrop, LucideMaximize2],
  host: {
    class: "flex min-w-0 flex-col gap-2.5 rounded-2xl bg-surface-2 p-3.5 ring-1 ring-line max-md:order-first sm:p-4",
    "[attr.aria-label]": "aria()",
  },
  template: `
    <header uiSideHead [eyebrow]="eyebrow()" [label]="s().label" tone="photo"></header>
    <button
      type="button"
      data-proof
      (click)="open()"
      class="group/ph press relative block w-full rounded-xl text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      [attr.aria-label]="'Open ' + s().label + ' full size'"
    >
      <ui-evidence-crop [src]="src()" [box]="p().box" [region]="p().item_box" [outline]="p().item_box" [alt]="s().quote ?? s().label" [pad]="p().item_box ? 0.12 : 0.6" />
      <span
        class="pointer-events-none absolute top-2 right-2 grid size-8 place-items-center rounded-full bg-navy-950/70 text-white opacity-0 ring-1 ring-white/15 transition-opacity group-hover/ph:opacity-100 group-focus-visible/ph:opacity-100 max-md:opacity-100"
      >
        <svg lucideMaximize2 class="size-4" aria-hidden="true"></svg>
      </span>
    </button>
    @if (s().quote) {
      <p class="text-[13.5px] leading-snug text-pretty text-fg">{{ s().quote }}</p>
    }
    @if (facts().length > 0) {
      <p class="text-[12.5px] text-fg-3">{{ facts().join(" · ") }}</p>
    }
    @if (s().note) {
      <p class="text-[13px] text-pretty text-fg-2">{{ s().note }}</p>
    }
  `,
})
export class PhotoSide {
  readonly s = input.required<DiscSideT>();
  readonly p = input.required<DiscPhotoT>();
  readonly eyebrow = input.required<string>();
  private readonly show = injectEvidence();
  protected readonly src = computed(() => photoSrc(this.p().document_id));
  protected readonly facts = computed(() => photoFacts(this.p()));
  protected readonly aria = computed(() => `${this.eyebrow()}, ${this.s().label}`);
  protected open() {
    const s = this.s();
    const p = this.p();
    this.show({ refs: s.refs.length ? s.refs : [{ document_id: p.document_id, page: 1 } as Ref], documentId: p.document_id, title: s.label, detail: s.quote });
  }
}

/** One side of a two-sided card: a photo with its boxes, or what a document says. Also used by Estimate > Rooms.
 * <ui-disc-side [s]="cmp.left" [kind]="c.kind" [item]="item" />  Host: display: contents (the root is a photo or a text side). */
@Component({
  selector: "ui-disc-side",
  imports: [PhotoSide, TextSide],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (s().photo; as ph) {
      <section uiPhotoSide [s]="s()" [p]="photo()!" eyebrow="The photo shows"></section>
    } @else {
      <section uiTextSide [s]="s()" [eyebrow]="kind() === 'photo_text' ? 'The file says' : s().role + ' says'"></section>
    }
  `,
})
export class Side {
  readonly s = input.required<DiscSideT>();
  readonly kind = input.required<DiscCardT["kind"]>();
  readonly item = input<DiscPhotoT | null>();
  /** the whole-item reading of the same photo (a merged card) lends its item outline and share */
  protected readonly photo = computed<DiscPhotoT | null>(() => {
    const ph = this.s().photo;
    const item = this.item();
    if (!ph) return null;
    return item && !ph.item_box ? { ...ph, item_box: item.item_box, share: item.share, whole: item.whole, item: item.item } : ph;
  });
}

const photoOf = (c: DiscCardT) => c.compare?.right?.photo ?? c.compare?.left?.photo ?? null;

/** A card raised before disc-v1: its title, detail and source. <ui-disc-fallback [c]="c" /> */
@Component({
  selector: "ui-disc-fallback",
  imports: [ProofChip],
  host: { class: "mt-2 flex flex-wrap items-start gap-x-3 gap-y-1.5", "[attr.title]": "null" },
  template: `
    @if (c().finding.detail) {
      <p class="min-w-0 flex-1 basis-[280px] text-[13px] leading-snug text-pretty text-fg-2">{{ c().finding.detail }}</p>
    }
    <ui-proof-chip [refs]="c().finding.refs" [title]="c().finding.title" [detail]="c().finding.detail" btnClass="max-md:hit-44" />
  `,
})
export class Fallback {
  readonly c = input.required<DiscCardT>();
}

/** Another reading on the same card (the same photo, or the same topic between documents), decided on its own.
 * <ui-disc-also [a]="a" [claimId]="id" (decided)="next()" /> */
@Component({
  selector: "ui-disc-also",
  imports: [Pill, ProofChip, FindingActions],
  host: { class: "mt-3 block rounded-xl bg-surface-2 px-3.5 py-3 ring-1 ring-line", "[attr.title]": "null" },
  template: `
    <div class="flex items-center gap-2">
      <span class="text-[11px] font-medium tracking-[0.06em] text-fg-3 uppercase">{{ photo() ? "Also about this photo" : "Also on this topic" }}</span>
      <!-- decided while the card's other reading is still open: it stays here, with its decision and Reopen -->
      @if (!a().open) {
        <span uiPill [status]="a().finding.status"></span>
      }
      @if (!photo() && refs().length > 0) {
        <span class="ml-auto">
          <ui-proof-chip [refs]="refs()" [title]="a().topic" [detail]="a().answer" btnClass="max-md:hit-44" />
        </span>
      }
    </div>
    <!-- the same topic by construction when it is a difference between documents: said once, on the card -->
    @if (photo()) {
      <div class="mt-1 text-[13.5px] font-medium text-fg">{{ a().topic }}</div>
    }
    <p [class]="ansCls()">
      {{ a().answer }}
      @if (facts().length > 0) {
        <span class="text-fg-3"> · {{ facts().join(" · ") }}</span>
      }
    </p>
    @if (!a().open && a().finding.disposition; as d) {
      <p class="mt-0.5 text-[12.5px] text-pretty text-fg-3">{{ d.by }}{{ d.reason ? ": " + d.reason : "" }}</p>
    }
    @if (a().can_act) {
      <ui-finding-actions [f]="a().finding" [claimId]="claimId()" (decided)="decided.emit()" />
    }
  `,
})
export class Also {
  readonly a = input.required<DiscCardT>();
  readonly claimId = input.required<string>();
  readonly decided = output<void>();
  protected readonly photo = computed(() => this.a().kind === "photo_text");
  protected readonly facts = computed(() => {
    const p = photoOf(this.a());
    return p ? photoFacts(p) : [];
  });
  protected readonly refs = computed(() => {
    const a = this.a();
    return a.compare ? [...a.compare.left.refs, ...a.compare.right.refs] : a.finding.refs;
  });
  protected readonly ansCls = computed(() => cx("text-[13px] text-fg-2", !this.photo() && "mt-1"));
}

/** <p uiDiscLocked [c]="c" [locked]="l"></p> */
@Component({
  selector: "p[uiDiscLocked]",
  host: { class: "mt-2.5 text-[12.5px] text-fg-3" },
  template: `{{ locked() ? "The claim is closed and locked." : "Your role cannot decide this here. It is decided in " + c().stage_label + "." }}`,
})
export class Locked {
  readonly c = input.required<DiscCardT>();
  readonly locked = input.required<boolean>();
}

/** One discrepancy card. <li uiDiscCard [c]="c" [claimId]="id" [locked]="v.locked" [i]="i"></li> */
@Component({
  selector: "li[uiDiscCard]",
  imports: [RouterLink, KindChip, Pill, Side, Fallback, Steps, Also, Locked, FindingActions, Disclosure, LucideArrowUpRight],
  host: {
    class: "disc-card reveal scroll-mt-24 px-5 py-4 outline-none sm:px-6",
    "[id]": "'d-' + c().id",
    tabindex: "-1",
    "[attr.data-disc]": "c().id",
    "[attr.aria-label]": "aria()",
    "[style.--i]": "ix()",
  },
  template: `
    <div class="flex flex-wrap items-center gap-x-2 gap-y-1.5">
      <ui-kind-chip [kind]="c().kind" />
      <a
        [routerLink]="['/claims', claimId(), c().stage_route]"
        class="press inline-flex h-[22px] items-center gap-0.5 rounded-md px-1.5 text-[11.5px] font-medium text-fg-3 ring-1 ring-line hover:bg-surface-2 hover:text-fg max-md:hit-44"
      >
        {{ c().stage_label }} <svg lucideArrowUpRight class="size-3" aria-hidden="true"></svg>
      </a>
      @if (c().finding.amount) {
        <span class="num text-[12.5px] font-medium text-fg-2">{{ money(c().finding.amount, true) }}</span>
      }
      @if (!c().open) {
        <span uiPill [status]="c().finding.status"></span>
      }
    </div>
    <h4 class="mt-2 text-[14.5px] leading-snug font-semibold text-pretty text-fg">{{ c().topic }}</h4>
    @if (c().answer !== c().topic) {
      <p class="mt-0.5 text-[13.5px] leading-snug text-pretty text-fg-2">{{ c().answer }}</p>
    }
    @if (c().compare; as cmp) {
      <div class="mt-3 grid items-start gap-3 md:grid-cols-2">
        <ui-disc-side [s]="cmp.left" [kind]="c().kind" [item]="item()" />
        <ui-disc-side [s]="cmp.right" [kind]="c().kind" [item]="item()" />
      </div>
      @if (cmp.steps.length > 0) {
        <div class="mt-3"><ol uiSteps [steps]="cmp.steps"></ol></div>
      }
    } @else {
      <ui-disc-fallback [c]="c()" />
    }
    @if (c().cant_show) {
      <section uiDisclosure plain title="What a photo can't show" class="mt-1.5" bodyClass="pt-0 pb-1">
        <p class="pl-7 text-[13px] text-pretty text-fg-2">{{ c().cant_show }}</p>
      </section>
    }
    <!-- each decision sits under its own reading: the card's first, then each merged reading in its box -->
    @if (c().can_act) {
      <ui-finding-actions [f]="c().finding" [claimId]="claimId()" (decided)="onDecided()" />
    } @else if (c().open) {
      <p uiDiscLocked [c]="c()" [locked]="locked()"></p>
    }
    @for (a of c().also; track a.id) {
      <ui-disc-also [a]="a" [claimId]="claimId()" (decided)="onDecided()" />
    }
  `,
})
export class DiscrepancyCard {
  readonly c = input.required<DiscCardT>();
  readonly claimId = input.required<string>();
  readonly locked = input.required<boolean>();
  readonly i = input(0);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  protected readonly money = money;
  protected readonly ix = computed(() => Math.min(this.i(), 10));
  protected readonly aria = computed(() => `${this.c().kind === "photo_text" ? "Photo vs text" : "Documents disagree"}: ${this.c().topic}`);
  protected readonly item = computed(() => this.c().also.map(photoOf).find((p) => p?.item_box) ?? null);
  /** decide and move on: the card's last open decision moves the focus to the next card */
  protected onDecided() {
    const openLeft = [this.c(), ...this.c().also].filter((x) => x.open).length;
    if (openLeft <= 1) advanceFrom(this.host.nativeElement);
  }
}

/** A decided card, one line: what it was, the decision and its reason, and Reopen.
 * <li uiDecidedRow [c]="c" [claimId]="id"></li> */
@Component({
  selector: "li[uiDecidedRow]",
  imports: [KindChip, Pill, FindingActions],
  host: { class: "scroll-mt-24 px-5 py-3 outline-none sm:px-6", "[id]": "'d-' + c().id", tabindex: "-1" },
  template: `
    <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
      <ui-kind-chip [kind]="c().kind" />
      <span class="min-w-0 flex-1 basis-[220px] text-[13.5px] font-medium text-pretty text-fg">{{ c().topic }}</span>
      <span uiPill [status]="c().finding.status"></span>
    </div>
    @if (c().finding.disposition; as d) {
      <p class="mt-1 text-[12.5px] text-pretty text-fg-3">{{ d.by }}{{ d.reason ? ": " + d.reason : "" }}</p>
    }
    @if (c().can_act) {
      <ui-finding-actions [f]="c().finding" [claimId]="claimId()" />
    }
    <!-- the card's other readings, each with its own decision and Reopen -->
    @for (a of c().also; track a.id) {
      <div class="mt-2 border-l-2 border-line pl-3">
        <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span class="min-w-0 flex-1 basis-[200px] text-[13px] text-pretty text-fg-2">{{ a.kind === "photo_text" ? a.topic : a.answer }}</span>
          <span uiPill [status]="a.finding.status"></span>
        </div>
        @if (a.finding.disposition; as d) {
          <p class="mt-0.5 text-[12.5px] text-pretty text-fg-3">{{ d.by }}{{ d.reason ? ": " + d.reason : "" }}</p>
        }
        @if (a.can_act) {
          <ui-finding-actions [f]="a.finding" [claimId]="claimId()" />
        }
      </div>
    }
  `,
})
export class DecidedRow {
  readonly c = input.required<DiscCardT>();
  readonly claimId = input.required<string>();
}

/** <ui-decided-fold [cards]="v.decided" [claimId]="id" plain />  Renders nothing without cards. Host: display: contents. */
@Component({
  selector: "ui-decided-fold",
  imports: [Disclosure, DecidedRow],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (cards().length) {
      <section
        uiDisclosure
        [plain]="plain()"
        [title]="'Decided (' + cards().length + ')'"
        summary="Reopen one to decide it again"
        [class]="plain() ? 'px-4 sm:px-5' : ''"
        [bodyClass]="plain() ? 'pt-0 pb-1' : 'p-0'"
      >
        <ul class="divide-y divide-line">
          @for (c of cards(); track c.id) {
            <li uiDecidedRow [c]="c" [claimId]="claimId()"></li>
          }
        </ul>
      </section>
    }
  `,
})
export class DecidedFold {
  readonly cards = input.required<DiscCardT[]>();
  readonly claimId = input.required<string>();
  readonly plain = input(false, { transform: booleanAttribute });
}

/** The differences that stay on their own pages (the user's choice, 1 Dec): one line, a link each.
 * <ui-elsewhere [v]="v" [claimId]="id" boxClass="px-5 pt-1.5 sm:px-6" />  (React `className` is `boxClass`; renders
 * nothing without differences. Host: display: contents.) */
@Component({
  selector: "ui-elsewhere",
  imports: [RouterLink, LucideArrowUpRight],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (v().elsewhere.length) {
      <p [class]="cls()">
        <span>Other differences are decided on their own pages:</span>
        @for (e of v().elsewhere; track e.label) {
          <a [routerLink]="['/claims', claimId(), e.stage_route]" class="link inline-flex items-center gap-0.5">
            {{ e.label }} ({{ e.count }}) <svg lucideArrowUpRight class="size-3" aria-hidden="true"></svg>
          </a>
        }
      </p>
    }
  `,
})
export class Elsewhere {
  readonly v = input.required<DiscViewT>();
  readonly claimId = input.required<string>();
  readonly boxClass = input<string>();
  protected readonly cls = computed(() => cx("flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12.5px] text-fg-3", this.boxClass()));
}

/** The answer line: "1 photo differs from the file · 2 differences between documents · 0 of 3 decided" (cards for the
 * first two, decisions for the last: a card that merges two readings carries two decisions). */
export function discAnswer(v: DiscViewT): string {
  const n = v.counts;
  const done = n.decided_findings ?? n.decided;
  return [
    n.photo_text > 0 && (n.photo_text === 1 ? "1 photo differs from the file" : `${n.photo_text} photos differ from the file`),
    n.text_text > 0 && plural(n.text_text, "difference") + " between documents",
    `${done} of ${n.open_findings + done} decided`,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** "Discrepancies to decide", the first block of Needs you on Supporting.
 * <ui-discrepancy-block [v]="disc" [claimId]="id" [i]="0" />  Host: display: contents (the root is the need block). */
@Component({
  selector: "ui-discrepancy-block",
  imports: [NeedBlock, DiscrepancyCard, DecidedFold, Elsewhere],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <ui-need-block title="Discrepancies to decide" [count]="v().counts.open_findings" [i]="i()">
      <p class="-mt-1 px-5 pb-1 text-[13px] text-fg-2 sm:px-6 sm:pl-[47px]">{{ answer() }}</p>
      <ul #list aria-label="Discrepancies to decide" class="divide-y divide-line">
        @for (c of v().open; track c.id; let j = $index) {
          <li uiDiscCard [c]="c" [claimId]="claimId()" [locked]="v().locked" [i]="i() + j"></li>
        }
      </ul>
      @if (v().decided.length > 0 || v().elsewhere.length > 0) {
        <div class="border-t border-line pb-2">
          <ui-decided-fold [cards]="v().decided" [claimId]="claimId()" plain />
          <ui-elsewhere [v]="v()" [claimId]="claimId()" boxClass="px-5 pt-1.5 sm:px-6" />
        </div>
      }
    </ui-need-block>
  `,
})
export class DiscrepancyBlock {
  readonly v = input.required<DiscViewT>();
  readonly claimId = input.required<string>();
  readonly i = input(0);
  private readonly list = viewChild<ElementRef<HTMLUListElement>>("list");
  protected readonly answer = computed(() => discAnswer(this.v()));
  constructor() {
    injectCardKeys(() => this.list()?.nativeElement);
    injectDeepLink(() => true);
  }
}
