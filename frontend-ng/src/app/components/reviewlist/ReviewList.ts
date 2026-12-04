import { NgComponentOutlet, NgTemplateOutlet } from "@angular/common";
import {
  booleanAttribute,
  Component,
  computed,
  DestroyRef,
  effect,
  ElementRef,
  forwardRef,
  inject,
  InjectionToken,
  input,
  output,
  signal,
  TemplateRef,
  type Type,
  untracked,
  viewChild,
  type Signal,
} from "@angular/core";
import { Router, RouterLink, type UrlTree } from "@angular/router";
import {
  LucideArrowRight,
  LucideCheck,
  LucideChevronDown,
  LucideEllipsis,
  LucideHourglass,
  LucideRotateCcw,
  LucideX,
} from "@lucide/angular";
import { prefersReducedMotion } from "../../core/motion";
import { plainKey } from "../../core/navstate";
import { injectSearch, injectUrl } from "../../core/router";
import { injectDisposition, injectGroupDisposition } from "../../hooks";
import { ago, money, titleCase } from "../../lib/format";
import type { FindingT } from "../../lib/types";
import { btnClass, cx } from "../../ui/cx";
import { UI } from "../../ui/index";
import type { MenuItemT } from "../../ui/menu";
import { SourceButton } from "../Evidence";
import { DispIcon, DISPOSITIONS, DispositionDialog, OriginChip, quoted, type DispStatus } from "../review";
import { TechRef } from "../TechRef";
import { decisionOf, findingRow, type RenderNode, type ReviewGroupVM, type ReviewRowVM, type RowDecision, type RowTone, type WaitingVM } from "./model";

/* frontend/src/components/reviewlist/ReviewList.tsx.
 *
 * Calm review (1 Dec 2026, the user's choices): one column; one line per open item with quiet ✓ ✕ ⋯; a click opens the
 * proof and the labelled decisions under the line, one row at a time; decided items fold into "Decided (n)"; groups
 * that share a reason get "Accept all" and "Reject all". ✓ accepts at once (Undo in the toast); every other decision
 * asks for a reason. Keys, once a row has the focus: J/K step, O opens, A accepts, R rejects, I asks for information,
 * U reopens a decided row. J and K step through claims everywhere else (ClaimPager).
 *
 * How React's props map here:
 * - a page builds `ReviewGroupVM[]` exactly as before (model.ts); where React took a ReactNode or a render function
 *   (`name`, `reason`, `shared`, `panel`, `how`, WaitingVM `text`/`link`) a page gives a RenderNode: text, a TemplateRef
 *   (`<ng-template #tpl>` in the page), `{ template, context }`, or `{ component, inputs }`. `<ui-node [node]="…" />`
 *   draws one. `panel` / `how` are drawn when the row first opens.
 * - the VM's own callbacks (`own.accept`, `own.reject`, `own.reopen`, `more[].onSelect`) stay functions: they are data
 *   in the VM, not component outputs.
 * - ReviewList's `empty` ReactNode is the slot `empty`; its `className` is the input `boxClass`.
 * - React Router's `Link` is `routerLink` with the VM's `to` (a path, with its query or hash if it has one). */

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const isTpl = (n: object): n is TemplateRef<any> => "createEmbeddedView" in n;

/** Draws a RenderNode (model.ts): text, a template (with its context), or a component with its inputs.
 * <ui-node [node]="r.name" />  The host takes no room. */
@Component({
  selector: "ui-node",
  imports: [NgTemplateOutlet, NgComponentOutlet],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @switch (kind()) {
      @case ("text") {
        <ng-container>{{ text() }}</ng-container>
      }
      @case ("tpl") {
        <ng-container *ngTemplateOutlet="tpl(); context: ctx()" />
      }
      @case ("comp") {
        @if (comp(); as c) {
          <ng-container *ngComponentOutlet="c.component; inputs: c.inputs" />
        }
      }
    }
  `,
})
export class RenderNodeView {
  readonly node = input<RenderNode | null | undefined>();
  protected readonly kind = computed<"text" | "tpl" | "comp" | "none">(() => {
    const n = this.node();
    if (n === null || n === undefined) return "none";
    if (typeof n === "string") return "text";
    return isTpl(n) || "template" in n ? "tpl" : "comp";
  });
  protected readonly text = computed(() => {
    const n = this.node();
    return typeof n === "string" ? n : "";
  });
  protected readonly tpl = computed(() => {
    const n = this.node();
    return !n || typeof n === "string" ? null : isTpl(n) ? n : "template" in n ? n.template : null;
  });
  protected readonly ctx = computed(() => {
    const n = this.node();
    return n && typeof n === "object" && !isTpl(n) && "template" in n ? { $implicit: n.context } : {};
  });
  protected readonly comp = computed<{ component: Type<unknown>; inputs?: Record<string, unknown> } | null>(() => {
    const n = this.node();
    return n && typeof n === "object" && !isTpl(n) && "component" in n ? n : null;
  });
}

const DOT: Record<RowTone, string> = { danger: "bg-danger", warn: "bg-warn", accent: "bg-accent", muted: "bg-fg-3" };
const MORE: DispStatus[] = ["waived", "unable_to_verify", "not_applicable"];
const NO_FINDING = { id: "", title: "" };
/** A quiet icon button: 44 px to tap on a phone, 32 px with a pointer. */
const QBTN =
  "press inline-flex size-11 items-center justify-center rounded-lg text-fg-3 hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-40 sm:size-8 [&_svg]:size-4";
const QBTN_OK = cx(QBTN, "hover:bg-ok-soft hover:text-ok");
const QBTN_NO = cx(QBTN, "hover:bg-danger-soft hover:text-danger");
/** The row's line. A narrow list (a phone, or the claim's side drawer: the list's own width decides, a container query):
 *  the name (up to two lines, over the buttons too), the amount and the caret, then the reason (up to two lines) beside
 *  the buttons. Wider: one line. The caret (down, up when open) is the one sign that a row opens in place (NN/g,
 *  accordion icons); a row that goes to another page has none. */
const LINE = cx(
  "grid cursor-pointer items-center gap-x-2 gap-y-0.5 px-4 py-2 transition-colors hover:bg-surface-2 @xl:gap-x-3",
  "grid-cols-[10px_minmax(0,1fr)_auto_auto_16px] [grid-template-areas:'dot_name_name_amt_chev'_'._why_act_act_act']",
  "@xl:grid-cols-[10px_minmax(0,max-content)_minmax(0,1fr)_auto_auto_16px] @xl:[grid-template-areas:'dot_name_why_amt_act_chev']",
);
const GO_BTN = cx(btnClass("ghost", "sm"), "max-sm:h-11");
const TAP = "max-sm:h-11";
const MORE_BTN = btnClass("ghost", "sm", TAP);
/** An id for a row's panel (aria-controls): keys are server ids, made safe for an id attribute. */
const panelId = (key: string) => `rv-panel-${key.replace(/[^\w-]/g, "_")}`;

/** "Accepted by Sam Taylor · 2h ago · “reason” · $120.00 deducted" */
export function decisionText(d: RowDecision): string {
  const head = [d.label + (d.by ? ` by ${d.by}` : ""), d.at ? ago(d.at) : null].filter(Boolean).join(" · ");
  return head + quoted(d.reason) + (d.amount ? ` · ${money(d.amount, true)} deducted` : "");
}

const labelOf = (r: ReviewRowVM) => r.full ?? (typeof r.name === "string" ? r.name : "this item");
/** The decision line a row shows while its decision is saved and the page's data has not caught up yet. */
const justDecided = (status: string, deduct?: boolean): RowDecision =>
  decisionOf({ status, disposition: { by: "you", at: new Date().toISOString(), reason: null, treatment: deduct ? "adjust" : null } }) ?? {
    label: "Decided",
    by: "you",
  };
/** A dialog names the item by its short name; the full title is in the opened row. */
const dialogFinding = (r: ReviewRowVM) => (r.finding ? { ...r.finding, title: typeof r.name === "string" ? r.name : r.finding.title } : NO_FINDING);
const hasAmount = (a?: string | null) => !!a && Number(a) !== 0;

type GroupAsk = { group: ReviewGroupVM; status: "accepted" | "rejected"; ids: string[] };

/** What the list's rows and groups read of it (React passed this as `ctx`). */
interface ReviewCtx {
  canAct: Signal<boolean>;
  quick: Signal<boolean>;
  openKey: Signal<string | null>;
  lit: Signal<string | null>;
  folds: Signal<Record<string, boolean>>;
  toggle: (key: string) => void;
  accept: (r: ReviewRowVM) => void;
  reject: (r: ReviewRowVM) => void;
  ask: (r: ReviewRowVM, status: DispStatus, deduct?: boolean) => void;
  askGroup: (g: ReviewGroupVM, status: "accepted" | "rejected", ids: string[]) => void;
  setFold: (group: string, open: boolean) => void;
}
const REVIEW_CTX = new InjectionToken<ReviewCtx>("ReviewList context");

/** The quiet ✓ ✕ ⋯ of an open row. Host: display: contents (its buttons sit in the row's action cell). */
@Component({
  selector: "ui-rv-quick",
  imports: [UI, LucideCheck, LucideX, LucideEllipsis],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (r().finding || r().own?.accept) {
      <button
        type="button"
        [class]="QBTN_OK"
        [disabled]="disabled() || !!r().own?.busy"
        [attr.title]="accept() + ' (A)'"
        [attr.aria-label]="accept() + ': ' + label()"
        (click)="ctx.accept(r())"
      >
        <svg lucideCheck aria-hidden="true"></svg>
      </button>
    }
    @if (r().finding || r().own?.reject) {
      <button
        type="button"
        [class]="QBTN_NO"
        [disabled]="disabled() || !!r().own?.busy"
        [attr.title]="(r().own?.rejectLabel ?? 'Reject…') + ' (R)'"
        [attr.aria-label]="(r().own?.rejectLabel ?? 'Reject') + ': ' + label()"
        (click)="ctx.reject(r())"
      >
        <svg lucideX aria-hidden="true"></svg>
      </button>
    }
    @if (items().length > 0) {
      <ui-menu [label]="'More decisions: ' + label()" width="w-56" [triggerClass]="QBTN" [items]="items()">
        <svg lucideEllipsis aria-hidden="true"></svg>
      </ui-menu>
    }
  `,
})
export class ReviewQuick {
  readonly r = input.required<ReviewRowVM>();
  readonly disabled = input(false, { transform: booleanAttribute });
  protected readonly ctx = inject(REVIEW_CTX);
  protected readonly QBTN = QBTN;
  protected readonly QBTN_OK = QBTN_OK;
  protected readonly QBTN_NO = QBTN_NO;
  protected readonly label = computed(() => labelOf(this.r()));
  protected readonly accept = computed(() => {
    const r = this.r();
    return r.own ? (r.own.acceptLabel ?? "Accept") : `Accept${this.ctx.quick() ? "" : "…"}`;
  });
  protected readonly items = computed(() => {
    const r = this.r();
    const items: MenuItemT[] = [];
    if (r.finding) {
      if (r.finding.status === "open")
        items.push({ id: "info", label: "Request information…", icon: DISPOSITIONS.under_review.icon, onSelect: () => this.ctx.ask(r, "under_review") });
      if (r.deduct) items.push({ id: "deduct", label: "Accept and deduct…", icon: DISPOSITIONS.accepted.icon, onSelect: () => this.ctx.ask(r, "accepted", true) });
      for (const s of MORE) items.push({ id: s, label: `${DISPOSITIONS[s].label}…`, icon: DISPOSITIONS[s].icon, onSelect: () => this.ctx.ask(r, s) });
    }
    for (const m of r.own?.more ?? []) items.push({ id: m.id, label: m.label, onSelect: m.onSelect });
    return items;
  });
}

/** The labelled decisions under an open row's proof. */
@Component({
  selector: "ui-rv-decide",
  imports: [UI, DispIcon, LucideCheck, LucideX, LucideChevronDown],
  host: { class: "flex flex-wrap items-center gap-1.5", "[attr.title]": "null" },
  template: `
    @if (r().finding || r().own?.accept) {
      <button uiButton size="sm" variant="secondary" class="max-sm:h-11" [disabled]="busy()" (click)="ctx.accept(r())">
        <svg lucideCheck class="size-3.5 text-ok" aria-hidden="true"></svg> {{ r().own?.acceptLabel ?? (ctx.quick() ? "Accept" : "Accept…") }}
      </button>
    }
    @if (r().deduct && r().finding) {
      <button uiButton size="sm" variant="ghost" class="max-sm:h-11" [disabled]="busy()" (click)="ctx.ask(r(), 'accepted', true)">Accept and deduct…</button>
    }
    @if (r().finding || r().own?.reject) {
      <button uiButton size="sm" variant="ghost" class="max-sm:h-11" [disabled]="busy()" (click)="ctx.reject(r())">
        <svg lucideX class="size-3.5" aria-hidden="true"></svg> {{ r().own?.rejectLabel ?? "Reject…" }}
      </button>
    }
    @for (m of r().own?.more ?? []; track m.id) {
      <button uiButton size="sm" variant="ghost" class="max-sm:h-11" [disabled]="busy()" (click)="m.onSelect()">{{ m.label }}</button>
    }
    @for (s of promoted(); track s) {
      <button uiButton size="sm" variant="ghost" class="max-sm:h-11" [disabled]="busy()" (click)="ctx.ask(r(), s)">
        <ui-disp-icon [status]="s" /> {{ DISPOSITIONS[s].label }}…
      </button>
    }
    @if (r().finding?.status === "open") {
      <button uiButton size="sm" variant="ghost" class="max-sm:h-11" [disabled]="busy()" (click)="ctx.ask(r(), 'under_review')">
        <ui-disp-icon status="under_review" /> Request information…
      </button>
    }
    @if (more().length > 0) {
      <ui-menu label="More ways to close this item" width="w-52" [triggerClass]="MORE_BTN" [items]="more()">
        More <svg lucideChevronDown class="size-3.5" aria-hidden="true"></svg>
      </ui-menu>
    }
  `,
})
export class DecideBar {
  readonly r = input.required<ReviewRowVM>();
  protected readonly ctx = inject(REVIEW_CTX);
  protected readonly DISPOSITIONS = DISPOSITIONS;
  protected readonly MORE_BTN = MORE_BTN;
  protected readonly busy = computed(() => !!this.r().saving || !!this.r().own?.busy);
  protected readonly promoted = computed(() => {
    const r = this.r();
    return r.finding ? MORE.filter((s) => (r.promote as readonly string[] | undefined)?.includes(s)) : [];
  });
  protected readonly more = computed<MenuItemT[]>(() => {
    const r = this.r();
    const promoted = this.promoted();
    return r.finding
      ? MORE.filter((s) => !promoted.includes(s)).map((s) => ({
          id: s,
          label: `${DISPOSITIONS[s].label}…`,
          icon: DISPOSITIONS[s].icon,
          onSelect: () => this.ctx.ask(r, s),
        }))
      : [];
  });
}

/** One row: the line (dot, name, reason, amount, quiet buttons, caret) and, opened in place, its proof and decisions. */
@Component({
  selector: "li[uiReviewRow]",
  imports: [RouterLink, RenderNodeView, ReviewQuick, DecideBar, UI, LucideArrowRight, LucideChevronDown, LucideRotateCcw],
  host: {
    "[class]": "cls()",
    "[attr.data-rv-key]": "r().key",
    "[attr.data-rv-open-row]": "r().open ? 'true' : null",
    "[attr.id]": "r().anchor ?? null",
    "[attr.data-open]": "open()",
    "[attr.data-lit]": "ctx.lit() === r().key ? '' : null",
    "[attr.aria-busy]": "busy() ? 'true' : null",
    "[style.--i]": "min(i(), 8)",
  },
  template: `
    <div [class]="LINE" (click)="onLine($event)">
      <span aria-hidden="true" [class]="dotCls()"></span>
      @if (r().go; as go) {
        <a [routerLink]="tree(go.to)" data-rv-main [attr.title]="r().full ?? null" (click)="$event.stopPropagation()" [class]="nameCls()">
          <span class="block @max-xl:line-clamp-2 @xl:truncate"><ui-node [node]="r().name" /></span>
        </a>
      } @else {
        <button
          type="button"
          data-rv-main
          [attr.aria-expanded]="open()"
          [attr.aria-controls]="panelId()"
          [attr.title]="r().full ?? null"
          (click)="$event.stopPropagation(); ctx.toggle(r().key)"
          [class]="nameCls()"
        >
          <span class="block @max-xl:line-clamp-2 @xl:truncate"><ui-node [node]="r().name" /></span>
        </button>
      }
      @if (why(); as w) {
        <span class="min-w-0 text-[13px] leading-[18px] text-fg-3 [grid-area:why] @max-xl:line-clamp-2 @xl:truncate" [attr.title]="whyTitle()">
          <ui-node [node]="w" />
        </span>
      }
      @if (showAmount()) {
        <span [class]="amtCls()">{{ money(r().amount, true) }}</span>
      }
      <div class="flex items-center justify-self-end [grid-area:act]" (click)="$event.stopPropagation()">
        @if (r().go; as go) {
          <a [routerLink]="tree(go.to)" tabindex="-1" [class]="GO_BTN">{{ go.label }} <svg lucideArrowRight class="size-3.5" aria-hidden="true"></svg></a>
        }
        @if (ctx.canAct() && r().open && !r().go && (r().finding || r().own)) {
          <ui-rv-quick [r]="r()" [disabled]="busy()" />
        }
        @if (ctx.canAct() && !r().open && (r().finding || r().own?.reopen)) {
          <button
            type="button"
            [class]="QBTN"
            [disabled]="busy()"
            title="Reopen… (U)"
            [attr.aria-label]="'Reopen: ' + label()"
            (click)="ctx.ask(r(), 'open')"
          >
            <svg lucideRotateCcw aria-hidden="true"></svg>
          </button>
        }
      </div>
      @if (!r().go) {
        <svg lucideChevronDown aria-hidden="true" class="rv-chev size-4 text-fg-3 [grid-area:chev] @max-xl:mt-[6px] @max-xl:self-start"></svg>
      }
    </div>
    @if (!r().go) {
      <div [id]="panelId()" class="disclosure" [attr.data-open]="open()" [attr.inert]="open() ? null : ''">
        <div class="disclosure-inner">
          @if (seen()) {
            <div class="space-y-3 pt-0.5 pr-4 pb-4 pl-[38px] sm:pr-5">
              @if (r().panel; as p) {
                <ui-node [node]="p" />
              }
              @if (ctx.canAct() && r().open && (r().finding || r().own)) {
                <ui-rv-decide [r]="r()" />
              }
              @if (r().how; as h) {
                <section uiDisclosure plain title="How this was found" class="-ml-1">
                  <div class="space-y-2 text-[12.5px] text-pretty text-fg-2"><ui-node [node]="h" /></div>
                </section>
              }
            </div>
          }
        </div>
      </div>
    }
  `,
})
export class ReviewRow {
  readonly r = input.required<ReviewRowVM>();
  readonly i = input.required<number>();
  protected readonly ctx = inject(REVIEW_CTX);
  private readonly router = inject(Router);
  private readonly trees = new Map<string, UrlTree>();
  protected readonly LINE = LINE;
  protected readonly QBTN = QBTN;
  protected readonly GO_BTN = GO_BTN;
  protected readonly money = money;
  protected readonly min = Math.min;
  protected readonly open = computed(() => this.ctx.openKey() === this.r().key);
  private readonly seenOnce = signal(false);
  protected readonly seen = computed(() => this.seenOnce() || this.open());
  protected readonly busy = computed(() => !!this.r().saving);
  protected readonly panelId = computed(() => panelId(this.r().key));
  protected readonly label = computed(() => labelOf(this.r()));
  protected readonly cls = computed(() => cx("rv-row reveal", this.busy() && "opacity-60"));
  protected readonly dotCls = computed(() =>
    cx(
      "size-[7px] rotate-45 justify-self-center rounded-[1.5px] [grid-area:dot] @max-xl:mt-[11px] @max-xl:self-start",
      this.r().open ? DOT[this.r().tone] : "bg-line-2",
    ),
  );
  protected readonly nameCls = computed(() =>
    cx("min-w-0 py-1 text-left text-[14px] leading-5 font-medium outline-none [grid-area:name] @xl:max-w-[46ch]", this.r().open ? "text-fg" : "text-fg-2"),
  );
  protected readonly why = computed<RenderNode | undefined>(() => {
    const r = this.r();
    return r.open ? r.reason : r.decision ? decisionText(r.decision) : r.reason;
  });
  protected readonly whyTitle = computed(() => {
    const w = this.why();
    return typeof w === "string" ? w : null;
  });
  protected readonly showAmount = computed(() => hasAmount(this.r().amount));
  protected readonly amtCls = computed(() =>
    cx(
      "num text-right text-[14px] leading-5 font-semibold whitespace-nowrap [grid-area:amt] @max-xl:self-start @max-xl:pt-1",
      this.r().open ? "text-fg" : "text-fg-3",
    ),
  );

  constructor() {
    effect(() => this.open() && this.seenOnce.set(true));
  }

  protected tree(to: string): UrlTree {
    let t = this.trees.get(to);
    if (!t) this.trees.set(to, (t = this.router.parseUrl(to)));
    return t;
  }

  protected onLine(e: MouseEvent) {
    const r = this.r();
    if (r.go) {
      void this.router.navigateByUrl(r.go.to);
      return;
    }
    this.ctx.toggle(r.key);
    // a click anywhere on the line selects the row, so J and K carry on from it
    (e.currentTarget as HTMLElement).querySelector<HTMLElement>("[data-rv-main]")?.focus({ preventScroll: true });
  }
}

/** One group of the list: heading, count, group decisions, its open rows and a "Decided (n)" fold. */
@Component({
  selector: "section[uiReviewGroup]",
  imports: [UI, ReviewRow, RenderNodeView, LucideCheck, LucideX],
  host: { class: "reveal", "[attr.aria-label]": "g().label", "[style.--i]": "min(gi(), 6)" },
  template: `
    <header class="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1 px-1">
      <h3
        tabindex="-1"
        [attr.data-rv-head]="g().key"
        class="min-w-0 rounded-sm text-[13.5px] font-semibold tracking-[-0.005em] text-fg outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      >
        {{ g().label }}
      </h3>
      <span class="text-[12.5px] whitespace-nowrap text-fg-3 tabular">
        {{ open().length ? (g().openLabel ?? open().length + " open") : "All decided" }}
        <!-- a group of one says its amount on the row only -->
        @if (hasTotal()) {
          {{ " · " }}<span class="num font-medium text-fg-2">{{ money(g().total, true) }}</span
          >{{ g().totalNote ? " " + g().totalNote : "" }}
        }
      </span>
      @if (bulk()) {
        <span class="ml-auto flex items-center gap-1 max-sm:order-last max-sm:-ml-2">
          <button uiButton size="sm" variant="ghost" class="max-sm:h-11" (click)="ctx.askGroup(g(), 'accepted', ids())">
            <svg lucideCheck class="size-3.5 text-ok" aria-hidden="true"></svg> Accept all {{ ids().length }}
          </button>
          <button uiButton size="sm" variant="ghost" class="max-sm:h-11" (click)="ctx.askGroup(g(), 'rejected', ids())">
            <svg lucideX class="size-3.5" aria-hidden="true"></svg> Reject all
          </button>
        </span>
      }
      @if (g().shared; as sh) {
        <div class="basis-full text-[12.5px] text-pretty text-fg-3"><ui-node [node]="sh" /></div>
      }
    </header>
    @if (open().length > 0) {
      <ul class="card divide-y divide-line overflow-hidden">
        @for (r of open(); track r.key; let i = $index) {
          <li uiReviewRow [r]="r" [i]="i"></li>
        }
      </ul>
    }
    @if (decided().length > 0) {
      <section
        uiDisclosure
        plain
        [title]="'Decided (' + decided().length + ')'"
        [open]="ctx.folds()[g().key]"
        (openChange)="ctx.setFold(g().key, $event)"
        [class]="open().length ? 'mt-1' : ''"
      >
        <ng-template uiLazy>
          <ul class="card divide-y divide-line overflow-hidden">
            @for (r of decided(); track r.key; let i = $index) {
              <li uiReviewRow [r]="r" [i]="i"></li>
            }
          </ul>
        </ng-template>
      </section>
    }
  `,
})
export class ReviewGroup {
  readonly g = input.required<ReviewGroupVM>();
  readonly gi = input.required<number>();
  protected readonly ctx = inject(REVIEW_CTX);
  protected readonly money = money;
  protected readonly min = Math.min;
  protected readonly open = computed(() => this.g().rows.filter((r) => r.open));
  protected readonly decided = computed(() => this.g().rows.filter((r) => !r.open));
  protected readonly ids = computed(() => this.open().flatMap((r) => (r.finding ? [r.finding.id] : [])));
  protected readonly bulk = computed(
    () => this.ctx.canAct() && this.ctx.quick() && !!this.g().bulk && this.ids().length >= 2 && this.ids().length === this.open().length,
  );
  protected readonly hasTotal = computed(() => {
    const g = this.g();
    return !!g.total && Number(g.total) !== 0 && g.rows.length > 1;
  });
}

/** Confirm a group decision: the count and the server's total; one reason for a reject. `confirm` carries the reason
 * ("" for an accept). Host takes no room (its dialogs float in overlays). */
@Component({
  selector: "ui-group-decide",
  imports: [UI, NgTemplateOutlet],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="ask()?.status === 'accepted'" (close)="close.emit()" [title]="'Accept all ' + n() + ': ' + label()">
      <div class="space-y-2 text-sm text-pretty text-fg-2">
        @if (rows().length > 0) {
          <div class="rounded-lg px-3 py-2 text-[13px] ring-1 ring-line ring-inset">
            <ul class="space-y-1 text-fg">
              @for (r of rows().slice(0, 3); track r.key) {
                <ng-container *ngTemplateOutlet="line; context: { $implicit: r }" />
              }
            </ul>
            @if (rows().length > 3) {
              <section uiDisclosure plain [title]="'and ' + (rows().length - 3) + ' more'" class="-ml-1 pt-1">
                <ul class="max-h-48 space-y-1 overflow-y-auto pr-1 text-fg">
                  @for (r of rows().slice(3); track r.key) {
                    <ng-container *ngTemplateOutlet="line; context: { $implicit: r }" />
                  }
                </ul>
              </section>
            }
          </div>
        }
        <p>
          Each of the {{ n() }} items is accepted and gets its own row in the audit trail, with your name. Undo stays on screen after, and each
          item can be reopened from Decided.
        </p>
        @if (hasTotal()) {
          <p>
            In this group: <span class="num font-semibold text-fg">{{ money(ask()?.group.total, true) }}</span
            >{{ ask()?.group.totalNote ? " " + ask()?.group?.totalNote : "" }}.
          </p>
        }
        @if (anyDeduct()) {
          <p>Nothing is deducted from the settlement. To deduct an amount, open the item and choose Accept and deduct.</p>
        }
        @if (error()) {
          <p class="text-danger">{{ errMsg() }}</p>
        }
      </div>
      <ng-container slot="footer">
        <button uiButton variant="secondary" (click)="close.emit()">Cancel</button>
        <button uiButton [loading]="busy()" (click)="confirm.emit('')">Accept {{ n() }}</button>
      </ng-container>
    </ui-modal>
    <ui-reason-modal
      [open]="ask()?.status === 'rejected'"
      [title]="'Reject all ' + n() + ': ' + label()"
      [description]="'One reason for all ' + n() + '. Each item is recorded in the audit trail with it.'"
      [confirmLabel]="'Reject ' + n()"
      [busy]="busy()"
      [error]="ask()?.status === 'rejected' ? error() : null"
      (close)="close.emit()"
      (confirm)="confirm.emit($event.reason)"
    />
    <ng-template #line let-r>
      <li class="flex min-w-0 items-baseline gap-3">
        <span class="min-w-0 flex-1 truncate" [attr.title]="labelOf(r)">{{ nameOf(r) }}</span>
        @if (hasAmount(r.amount)) {
          <span class="num shrink-0 text-fg-3">{{ money(r.amount, true) }}</span>
        }
      </li>
    </ng-template>
  `,
})
export class GroupDecide {
  readonly ask = input.required<GroupAsk | null>();
  readonly busy = input.required<boolean>();
  readonly error = input<unknown>();
  readonly close = output<void>();
  readonly confirm = output<string>();
  protected readonly money = money;
  protected readonly labelOf = labelOf;
  protected readonly hasAmount = hasAmount;
  protected readonly n = computed(() => this.ask()?.ids.length ?? 0);
  protected readonly label = computed(() => this.ask()?.group.label ?? "");
  // what the decision covers, by name (NN/g: a confirm names its scope, not only a count)
  protected readonly rows = computed(() => {
    const a = this.ask();
    return a ? a.group.rows.filter((r) => r.open && r.finding && a.ids.includes(r.finding.id)) : [];
  });
  protected readonly hasTotal = computed(() => {
    const t = this.ask()?.group.total;
    return !!t && Number(t) !== 0;
  });
  protected readonly anyDeduct = computed(() => this.rows().some((r) => r.deduct));
  protected readonly errMsg = computed(() => {
    const e = this.error();
    return e instanceof Error ? e.message : String(e);
  });
  protected nameOf(r: ReviewRowVM) {
    return typeof r.name === "string" ? r.name : labelOf(r);
  }
}

/** Notices that are not decisions. */
@Component({
  selector: "section[uiWaitingOn]",
  imports: [RenderNodeView, LucideHourglass],
  host: { class: "block rounded-xl px-4 py-3 ring-1 ring-line ring-inset", "aria-label": "Waiting on" },
  template: `
    <h3 class="text-[11.5px] font-semibold tracking-[0.06em] text-fg-3 uppercase">Waiting on</h3>
    <ul class="mt-1.5 space-y-1.5">
      @for (w of items(); track w.key) {
        <li class="flex items-start gap-2 text-[13px] text-fg-2">
          <svg lucideHourglass class="mt-[3px] size-3.5 shrink-0 text-fg-3" aria-hidden="true"></svg>
          <span class="min-w-0 flex-1 text-pretty"><ui-node [node]="w.text" /></span>
          @if (w.link) {
            <ui-node [node]="w.link" />
          }
        </li>
      }
    </ul>
  `,
})
export class WaitingOn {
  readonly items = input.required<WaitingVM[]>();
}

/* ---------- any finding as a row ---------- */

/** The proof of a plain finding: its detail and its sources. <ui-finding-proof [f]="f" /> */
@Component({
  selector: "ui-finding-proof",
  imports: [SourceButton],
  host: { class: "block space-y-2", "[attr.title]": "null" },
  template: `
    @if (f().detail) {
      <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{{ f().detail }}</p>
    }
    @if (f().refs.length > 0) {
      <div class="flex flex-wrap items-center gap-2 text-xs"><ui-source-button [refs]="f().refs" [title]="f().title" /></div>
    }
  `,
})
export class FindingProof {
  readonly f = input.required<FindingT>();
}

/** "How this was found": who raised it (a rule or a model) and its rule set, its kind and check id, and for a standards
 *  check its citation and limits. One level down, never on the face of the row. <ui-finding-how [f]="f" /> */
@Component({
  selector: "ui-finding-how",
  imports: [OriginChip, TechRef],
  host: { class: "flex flex-wrap items-center gap-2 text-xs text-fg-3", "[attr.title]": "null" },
  template: `
    <span uiOriginChip [origin]="f().origin" [version]="f().rule_version"></span>
    @if (f().category) {
      <span class="chip">{{ titleCase(f().category) }}</span>
    }
    @if (f().code) {
      <span class="mono-id">{{ f().code }}</span>
    }
    @if (f().code?.startsWith("STD.")) {
      <ui-tech-ref [checkId]="f().code" />
    }
  `,
})
export class FindingHow {
  readonly f = input.required<Pick<FindingT, "origin" | "rule_version" | "category" | "code">>();
  protected readonly titleCase = titleCase;
}

/** A row for a plain finding, with its proof and its "How this was found". */
export const genericRow = (f: FindingT, o: Partial<ReviewRowVM> = {}): ReviewRowVM =>
  findingRow(f, { panel: { component: FindingProof, inputs: { f } }, how: { component: FindingHow, inputs: { f } }, ...o });

/** Decided by a person (the rules close a finding as "system" when its condition goes away: not a decision). */
export const byPerson = (f: Pick<FindingT, "disposition">) => !!f.disposition?.by && f.disposition.by !== "system";

/** The calm review list of one stage: groups of one-line rows (model.ts view models) with proof, decisions, group
 * decisions and the keyboard.
 * <ui-review-list [claimId]="id" [groups]="groups()" [canAct]="can()" [quick]="quick()" [waiting]="notices()" boxClass="…">
 *   <p slot="empty">Nothing here.</p>
 * </ui-review-list>
 * `quick`: the server takes an accept with no reason and group decisions (model.quickOn). `waiting`: notices that are not
 * decisions (no buttons, outside the count). Slot `empty` is shown when there is no row and nothing waiting. Host:
 * display: contents (the root is the list's box, or the empty slot). */
@Component({
  selector: "ui-review-list",
  imports: [ReviewGroup, WaitingOn, DispositionDialog, GroupDecide],
  host: { class: "contents", "[attr.title]": "null" },
  providers: [{ provide: REVIEW_CTX, useExisting: forwardRef(() => ReviewList) }],
  template: `
    @if (!flat().length && !waiting()?.length) {
      <ng-content select="[slot=empty]" />
    } @else {
      <div #list data-rv-list [attr.data-rv-has-open]="openOrder().length > 0 ? 'true' : null" [class]="boxCls()">
        <!-- the dialogs first: their hidden hosts at the end would make the last group "not last" in space-y-6 and give
             it a 24 px bottom margin (React's dialogs are portals and take no place in the list) -->
        <ui-disposition-dialog
          [claimId]="claimId()"
          [finding]="askFinding()"
          [status]="askS()?.status ?? null"
          [deduct]="!!askS()?.deduct"
          [quick]="quick()"
          (close)="askS.set(null)"
          (decided)="decidedHere()"
        />
        <ui-group-decide
          [ask]="groupAsk()"
          [busy]="group.isPending()"
          [error]="groupAsk() ? group.error() : null"
          (close)="closeGroup()"
          (confirm)="confirmGroup($event)"
        />
        @for (g of shown(); track g.key; let gi = $index) {
          <section uiReviewGroup [g]="g" [gi]="gi"></section>
        }
        @if (waiting(); as w) {
          @if (w.length > 0) {
            <section uiWaitingOn [items]="w"></section>
          }
        }
      </div>
    }
  `,
})
export class ReviewList implements ReviewCtx {
  readonly claimId = input.required<string>();
  readonly groups = input.required<ReviewGroupVM[]>();
  readonly canAct = input.required<boolean>();
  readonly quick = input.required<boolean>();
  readonly waiting = input<WaitingVM[]>();
  readonly boxClass = input<string>();

  private readonly listRef = viewChild<ElementRef<HTMLElement>>("list");
  private readonly router = inject(Router);
  private readonly search = injectSearch();
  private readonly url = injectUrl();
  readonly openKey = signal<string | null>(null);
  readonly lit = signal<string | null>(null);
  private readonly settled = signal<Record<string, RowDecision>>({});
  readonly folds = signal<Record<string, boolean>>({});
  protected readonly askS = signal<{ row: ReviewRowVM; status: DispStatus; deduct?: boolean } | null>(null);
  /** the ask a dialog was last opened with: its `decided` fires after `close` has already cleared `askS` */
  private lastAsk: { row: ReviewRowVM; status: DispStatus; deduct?: boolean } | null = null;
  protected readonly groupAsk = signal<GroupAsk | null>(null);
  protected readonly disp = injectDisposition(() => this.claimId());
  protected readonly group = injectGroupDisposition(() => this.claimId());

  protected readonly boxCls = computed(() => cx("@container space-y-6", this.boxClass()));
  protected readonly askFinding = computed(() => {
    const a = this.askS();
    return a ? dialogFinding(a.row) : NO_FINDING;
  });

  // A decision made here folds its row at once, so the list moves when the person acts, not a moment later under their
  // pointer. The page's data says so after a beat (the claim's count first, the stage's own view after it); until then
  // the row waits in "Decided" with its buttons off.
  protected readonly shown = computed(() => {
    const settled = this.settled();
    return this.groups()
      .filter((g) => g.rows.length)
      .map((g) =>
        g.rows.some((r) => r.open && settled[r.key])
          ? { ...g, rows: g.rows.map((r) => (r.open && settled[r.key] ? { ...r, open: false, decision: settled[r.key], saving: true } : r)) }
          : g,
      );
  });
  protected readonly flat = computed(() => this.shown().flatMap((g) => g.rows.map((r) => ({ r, g }))));
  // the open rows in the order they are drawn: where the focus goes after a decision
  protected readonly openOrder = computed(() => this.shown().flatMap((g) => g.rows.filter((r) => r.open).map((r) => r.key)));

  private readonly handled = { id: null as string | null };
  private gAt = 0;

  constructor() {
    // keys: on document, so they run before the claim pager's window listener and keep J and K inside the list
    const fn = (e: KeyboardEvent) => this.onKey(e);
    document.addEventListener("keydown", fn);
    inject(DestroyRef).onDestroy(() => document.removeEventListener("keydown", fn));

    // the page's data caught up (the row is decided there, or gone): its own decision line takes over
    effect(() => {
      const groups = this.groups();
      const settled = this.settled();
      const keys = Object.keys(settled);
      if (!keys.length) return;
      const stillOpen = new Set(groups.flatMap((g) => g.rows.filter((r) => r.open).map((r) => r.key)));
      const caught = keys.filter((k) => !stillOpen.has(k));
      if (caught.length) untracked(() => this.unsettle(caught));
    });

    // a deep link (?item=<key>, or #<anchor> from a Brief card or a shared link) opens its row, scrolled to and outlined
    const item = computed(() => new URLSearchParams(this.search()).get("item"));
    const anchor = computed(() => {
      const u = this.url();
      const i = u.indexOf("#");
      const h = i < 0 ? "" : u.slice(i);
      return h.length > 1 ? decodeURIComponent(h.slice(1)) : null;
    });
    const target = computed(() => this.flat().find(({ r }) => (item() && r.key === item()) || (anchor() && r.anchor === anchor())));
    const targetKey = computed(() => target()?.r.key ?? null);
    const targetGroup = computed(() => {
      const t = target();
      return t && !t.r.open ? t.g.key : null;
    });
    effect(() => {
      const key = targetKey();
      const grp = targetGroup();
      const id = `${key}|${item()}|${anchor()}`;
      untracked(() => {
        if (!key || this.handled.id === id) return;
        this.handled.id = id;
        this.openKey.set(key);
        if (grp) this.folds.update((f) => ({ ...f, [grp]: true }));
        this.lit.set(key);
        window.setTimeout(() => {
          const el = this.listRef()?.nativeElement.querySelector<HTMLElement>(`[data-rv-key="${CSS.escape(key)}"]`);
          el?.querySelector<HTMLElement>("[data-rv-main]")?.focus({ preventScroll: true });
          el?.scrollIntoView({ block: "center", behavior: prefersReducedMotion() ? "auto" : "smooth" });
        }, 120);
        window.setTimeout(() => this.lit.update((l) => (l === key ? null : l)), 2400);
      });
    });
  }

  private focusRow(key: string | null | undefined) {
    if (!key) return;
    requestAnimationFrame(() => {
      const el = this.listRef()?.nativeElement.querySelector<HTMLElement>(`[data-rv-key="${CSS.escape(key)}"]`);
      el?.querySelector<HTMLElement>("[data-rv-main]")?.focus({ preventScroll: true });
      el?.scrollIntoView({ block: "nearest", behavior: prefersReducedMotion() ? "auto" : "smooth" });
    });
  }
  /** The group's heading takes the focus when its last open row is decided, so the focus is never dropped to the page. */
  private focusHead(groupKey: string | undefined) {
    requestAnimationFrame(() =>
      this.listRef()?.nativeElement.querySelector<HTMLElement>(groupKey ? `[data-rv-head="${CSS.escape(groupKey)}"]` : "[data-rv-head]")?.focus({ preventScroll: true }),
    );
  }
  /** After a decision the row folds into "Decided": the next open row takes the focus (else the one before it, else the
   *  group's heading), and opens if this one was open. */
  private moveOn(key: string) {
    const order = this.openOrder();
    const i = order.indexOf(key);
    const next = order[i + 1] ?? order[i - 1] ?? null;
    if (this.openKey() === key) this.openKey.set(next);
    if (next) this.focusRow(next);
    else this.focusHead(this.flat().find((x) => x.r.key === key)?.g.key);
  }
  private unsettle(keys: string[]) {
    this.settled.update((s) => (keys.some((k) => k in s) ? Object.fromEntries(Object.entries(s).filter(([k]) => !keys.includes(k))) : s));
  }
  /** Fold rows whose decision is saved (or being saved). Should the page's data never catch up (a failed refresh), after
   *  15 s the row shows what the page last said. */
  private settle(keys: string[], d: RowDecision) {
    if (!keys.length) return;
    this.settled.update((s) => ({ ...s, ...Object.fromEntries(keys.map((k) => [k, d])) }));
    window.setTimeout(() => this.unsettle(keys), 15000);
  }

  // ---- ReviewCtx
  readonly toggle = (key: string) => this.openKey.update((o) => (o === key ? null : key));
  readonly accept = (r: ReviewRowVM) => {
    if (r.own?.accept) {
      // a page's own decision: it folds only when it saves at once (a promise); one that opens a dialog stays put
      const saving = r.own.accept();
      if (!saving) return;
      this.moveOn(r.key);
      this.settle([r.key], { label: r.own.acceptedLabel ?? "Accepted", by: "you", at: new Date().toISOString() });
      saving.catch(() => this.unsettle([r.key]));
      return;
    }
    if (!r.finding) return;
    if (!this.quick()) return this.setAsk({ row: r, status: "accepted" });
    this.moveOn(r.key);
    this.settle([r.key], justDecided("accepted"));
    // one promise per row: a second accept made before this one returns must not take this row's error path away
    this.disp.mutateAsync({ id: r.finding.id, status: "accepted", prev: r.finding.status, label: labelOf(r) }).catch(() => this.unsettle([r.key]));
  };
  readonly reject = (r: ReviewRowVM) => {
    if (r.own?.reject) return r.own.reject();
    if (r.finding) this.setAsk({ row: r, status: "rejected" });
  };
  readonly ask = (r: ReviewRowVM, status: DispStatus, deduct?: boolean) => {
    if (status === "open" && r.own?.reopen) return r.own.reopen();
    if (r.finding) this.setAsk({ row: r, status, deduct });
  };
  readonly askGroup = (g: ReviewGroupVM, status: "accepted" | "rejected", ids: string[]) => {
    this.group.reset(); // an earlier group's error is not this one's
    this.groupAsk.set({ group: g, status, ids });
  };
  readonly setFold = (g: string, o: boolean) => this.folds.update((f) => ({ ...f, [g]: o }));

  private setAsk(a: { row: ReviewRowVM; status: DispStatus; deduct?: boolean }) {
    this.lastAsk = a;
    this.askS.set(a);
  }

  protected decidedHere() {
    const ask = this.lastAsk;
    if (!ask) return;
    this.moveOn(ask.row.key);
    // a request for information keeps the item open; every other decision closes it
    if (ask.status !== "under_review" && ask.status !== "open") this.settle([ask.row.key], justDecided(ask.status, ask.deduct));
  }

  protected closeGroup() {
    this.groupAsk.set(null);
    this.group.reset();
  }

  protected confirmGroup(reason: string) {
    const ga = this.groupAsk();
    if (!ga) return;
    const g = ga.group;
    this.group.mutate(
      { ids: ga.ids, status: ga.status, reason },
      {
        onSuccess: (d) => {
          this.groupAsk.set(null);
          const done = new Set(d.done.map((f) => f.id));
          this.settle(
            g.rows.filter((r) => r.open && r.finding && done.has(r.finding.id)).map((r) => r.key),
            justDecided(ga.status),
          );
          const mine = new Set(g.rows.map((r) => r.key));
          const openKey = this.openKey();
          if (openKey && mine.has(openKey)) this.openKey.set(null);
          const order = this.openOrder();
          const last = Math.max(...order.map((k, i) => (mine.has(k) ? i : -1)));
          const next = order.slice(last + 1).find((k) => !mine.has(k)) ?? order.find((k) => !mine.has(k));
          if (next) this.focusRow(next);
          else this.focusHead(g.key);
        },
      },
    );
  }

  private onKey(e: KeyboardEvent) {
    const k = e.key.toLowerCase();
    // "G then I" (Intake) and "G then A" (Admin) go to a page: the letter after a G is never a decision
    if (e.key === "g" && !e.shiftKey && plainKey(e)) {
      this.gAt = Date.now();
      return;
    }
    if (Date.now() - this.gAt < 1500) {
      this.gAt = 0;
      return;
    }
    if (k.length !== 1 || !"jkoariun".includes(k) || e.shiftKey || !plainKey(e)) return;
    const list = this.listRef()?.nativeElement;
    if (!list) return;
    const active = document.activeElement as HTMLElement | null;
    const visible = () => Array.from(list.querySelectorAll<HTMLElement>("[data-rv-key]")).filter((el) => !el.closest("[inert]"));
    const rowEl = active?.closest<HTMLElement>("[data-rv-key]") ?? null;
    const inList = !!rowEl && list.contains(rowEl);
    // N: the next open item, from anywhere on the page (the first list on the page answers when none has the focus)
    if (k === "n") {
      const first = document.querySelector("[data-rv-list][data-rv-has-open]");
      if (!inList && first !== list) return;
      const open = visible().filter((el) => el.dataset["rvOpenRow"] !== undefined);
      const to = inList ? (open.find((el) => rowEl.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) ?? open[0]) : open[0];
      if (!to) return;
      e.preventDefault();
      return this.focusRow(to.dataset["rvKey"]);
    }
    if (!inList) {
      // the focus is on a group's heading (its last item was just decided): J and K step on into the rows around it
      if ((k === "j" || k === "k") && active && list.contains(active)) {
        const rows = visible();
        const to =
          k === "j"
            ? rows.find((el) => active.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)
            : rows.reverse().find((el) => active.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_PRECEDING);
        if (to) {
          e.preventDefault();
          this.focusRow(to.dataset["rvKey"]);
        }
      }
      return;
    }
    const r = this.flat().find((x) => x.r.key === rowEl.dataset["rvKey"])?.r;
    if (!r) return;
    e.preventDefault();
    if (k === "j" || k === "k") {
      const rows = visible();
      return this.focusRow(rows[rows.indexOf(rowEl) + (k === "j" ? 1 : -1)]?.dataset["rvKey"]);
    }
    if (k === "o") return r.go ? void this.router.navigateByUrl(r.go.to) : this.toggle(r.key);
    if (!this.canAct() || r.saving) return;
    if (r.open && k === "a") return this.accept(r);
    if (r.open && k === "r") return this.reject(r);
    if (r.open && k === "i" && r.finding?.status === "open") return this.ask(r, "under_review");
    if (!r.open && k === "u" && (r.finding || r.own?.reopen)) return this.ask(r, "open");
  }
}

