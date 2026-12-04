import { NgTemplateOutlet } from "@angular/common";
import {
  Component,
  computed,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  Injector,
  input,
  signal,
  TemplateRef,
  untracked,
  viewChild,
  ViewContainerRef,
} from "@angular/core";
import type { OverlayRef } from "@angular/cdk/overlay";
import { LucideDynamicIcon, type LucideIconInput } from "@lucide/angular";
import { presence } from "../core/motion";
import { openAnchored } from "../core/overlay";
import { cx } from "./cx";

/** React's MenuItemT. `icon` is a lucide icon class (LucideTrash …); `node` is a template rendered as the item. */
export type MenuItemT =
  | { label: string; icon?: LucideIconInput; onSelect: () => void; danger?: boolean; disabled?: boolean; hint?: string; id?: string }
  | { label: string; icon?: LucideIconInput; href: string; download?: boolean; hint?: string; id?: string }
  | { divider: true; id?: string }
  | { node: TemplateRef<unknown>; id?: string };

type ActionItem = Extract<MenuItemT, { onSelect: () => void }>;
type LinkItem = Extract<MenuItemT, { href: string }>;

const TRIGGER =
  "press inline-flex size-8 items-center justify-center rounded-lg text-fg-3 hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent";

let seq = 0;

/** A small dropdown of actions (React <Menu>: claim actions, the account menu). A click outside or Escape closes it; the
 * arrow keys move between its items, and Tab leaves it from its button. It floats in a CDK overlay (z 75), above every
 * card. The trigger's content is the projected content; slot "header" goes above the items.
 * <ui-menu label="Claim actions" [items]="items"><svg lucideEllipsis class="size-4"></svg></ui-menu> */
@Component({
  selector: "ui-menu",
  imports: [LucideDynamicIcon, NgTemplateOutlet],
  // React passed the portal's key presses up to its wrapper; here the list is elsewhere in the DOM, so both listen
  host: { class: "relative block", "(keydown)": "onKey($event)" },
  template: `
    <button
      #btn
      type="button"
      aria-haspopup="menu"
      [attr.aria-expanded]="open()"
      [attr.aria-controls]="open() ? id : null"
      [attr.aria-label]="label()"
      [attr.title]="label()"
      (click)="open.set(!open())"
      [class]="triggerClass() ?? TRIGGER"
    >
      <ng-content />
    </button>
    <ng-template #tpl>
      <div [id]="id" role="menu" [attr.aria-label]="label()" [attr.data-state]="p.state()" [class]="listCls()" (keydown)="onKey($event)">
        <ng-content select="[slot=header]" />
        @for (it of items(); track it.id ?? $index) {
          @if (divider(it)) {
            <div role="separator" class="my-1 h-px bg-line"></div>
          } @else if (node(it); as n) {
            <div class="p-1"><ng-container *ngTemplateOutlet="n" /></div>
          } @else if (link(it); as a) {
            <a
              role="menuitem"
              [href]="a.href"
              [attr.download]="a.download ? '' : null"
              (click)="open.set(false)"
              class="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] font-medium text-fg outline-none hover:bg-surface-3 focus-visible:bg-surface-3"
            >
              @if (a.icon) {<span class="shrink-0 text-fg-3 [&_svg]:size-4"><svg [lucideIcon]="a.icon"></svg></span>}
              <span class="min-w-0 flex-1"
                >{{ a.label }}@if (a.hint) {<span class="block text-[11.5px] font-normal text-fg-3">{{ a.hint }}</span>}</span
              >
            </a>
          } @else if (action(it); as b) {
            <button type="button" role="menuitem" [disabled]="!!b.disabled" (click)="select(b)" [class]="itemCls(b)">
              @if (b.icon) {<span [class]="iconCls(b)"><svg [lucideIcon]="b.icon"></svg></span>}
              <span class="min-w-0 flex-1"
                >{{ b.label }}@if (b.hint) {<span class="block text-[11.5px] font-normal text-fg-3">{{ b.hint }}</span>}</span
              >
            </button>
          }
        }
      </div>
    </ng-template>
  `,
})
export class Menu {
  readonly label = input.required<string>();
  readonly items = input.required<MenuItemT[]>();
  readonly align = input<"start" | "end">("end");
  readonly width = input("w-60");
  readonly triggerClass = input<string>();

  protected readonly TRIGGER = TRIGGER;
  protected readonly id = `menu${++seq}`;
  readonly open = signal(false);
  protected readonly p = presence(() => this.open(), 140);
  protected readonly listCls = computed(() => cx("ov-popover z-[75] rounded-xl bg-surface p-1 shadow-[var(--shadow-pop)]", this.width()));
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private readonly btn = viewChild.required<ElementRef<HTMLButtonElement>>("btn");
  private readonly tpl = viewChild.required<TemplateRef<unknown>>("tpl");
  private ref: OverlayRef | null = null;

  protected readonly divider = (it: MenuItemT) => "divider" in it;
  protected readonly node = (it: MenuItemT) => ("node" in it ? it.node : null);
  protected readonly link = (it: MenuItemT) => ("href" in it ? it : null);
  protected readonly action = (it: MenuItemT) => ("onSelect" in it ? it : null);

  constructor() {
    const injector = inject(Injector);
    const vcr = inject(ViewContainerRef);
    effect(() => {
      const on = this.p.mounted();
      untracked(() => {
        if (on && !this.ref) {
          this.ref = openAnchored(injector, vcr, this.tpl(), this.btn().nativeElement, { align: this.align(), z: 75 });
        } else if (!on && this.ref) {
          this.ref.dispose();
          this.ref = null;
        }
      });
    });
    effect((onCleanup) => {
      if (!this.open()) return;
      const down = (e: PointerEvent) => {
        const t = e.target as Node;
        if (!this.host.contains(t) && !this.ref?.overlayElement.contains(t)) this.open.set(false);
      };
      window.addEventListener("pointerdown", down);
      const r = requestAnimationFrame(() => focusMenuItem(this.list(), 0));
      onCleanup(() => {
        window.removeEventListener("pointerdown", down);
        cancelAnimationFrame(r);
      });
    });
    inject(DestroyRef).onDestroy(() => this.ref?.dispose());
  }

  private list() {
    return this.ref?.overlayElement.querySelector<HTMLElement>("[role=menu]") ?? null;
  }

  protected onKey(e: KeyboardEvent) {
    if (!this.open()) return;
    if (e.key === "Escape") {
      e.preventDefault();
      this.open.set(false);
      this.btn().nativeElement.focus();
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      focusMenuItem(this.list(), e.key === "ArrowDown" ? 1 : -1);
    } else if (e.key === "Tab") {
      // the menu sits at the end of <body>: hand focus back to the button first, so Tab moves on from there
      this.open.set(false);
      this.btn().nativeElement.focus();
    }
  }

  protected select(it: ActionItem) {
    this.open.set(false);
    it.onSelect();
  }

  protected itemCls(it: ActionItem) {
    return cx(
      "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] font-medium outline-none disabled:opacity-45",
      it.danger ? "text-danger hover:bg-danger-soft focus-visible:bg-danger-soft" : "text-fg hover:bg-surface-3 focus-visible:bg-surface-3",
    );
  }

  protected iconCls(it: ActionItem | LinkItem) {
    return cx("shrink-0 [&_svg]:size-4", !("danger" in it && it.danger) && "text-fg-3");
  }
}

function focusMenuItem(list: HTMLElement | null, dir: 1 | -1 | 0) {
  const els = [...(list?.querySelectorAll<HTMLElement>("[role=menuitem]:not(:disabled)") ?? [])];
  if (!els.length) return;
  const i = els.indexOf(document.activeElement as HTMLElement);
  els[dir === 0 || i < 0 ? 0 : (i + dir + els.length) % els.length]?.focus();
}
