import {
  afterRenderEffect,
  booleanAttribute,
  Component,
  computed,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  input,
  output,
  signal,
  TemplateRef,
  untracked,
  viewChild,
} from "@angular/core";
import { NgTemplateOutlet } from "@angular/common";
import { RouterLink, RouterOutlet } from "@angular/router";
import { injectQuery } from "@tanstack/angular-query";
import {
  LucideBriefcaseBusiness,
  LucideChevronRight,
  LucideClipboardList,
  LucideDynamicIcon,
  LucideEllipsis,
  LucideFilePlus,
  LucideFlaskConical,
  LucideKeyboard,
  LucideLayoutDashboard,
  LucideLogOut,
  LucideMenu,
  LucidePanelLeftClose,
  LucidePanelLeftOpen,
  LucideSearch,
  LucideSettings,
  LucideX,
  type LucideIconInput,
} from "@lucide/angular";
import { Auth, injectUser } from "../core/auth";
import { hotkey, presence } from "../core/motion";
import { listHref } from "../core/navstate";
import { injectPath } from "../core/router";
import { api } from "../lib/api";
import type { DashboardT } from "../lib/types";
import { Avatar } from "../ui/confidence";
import { cx } from "../ui/cx";
import { Menu, type MenuItemT } from "../ui/menu";
import { Slot } from "../ui/slot";
import { Toaster } from "../ui/toaster";
import { ClaimPager } from "./ClaimPager";
import { CommandPalette } from "./CommandPalette";
import { GpuChip } from "./GpuPanel";
import { Logo } from "./Logo";
import { GoHint, injectGlobalKeys, MOD, ShortcutSheet, ShortcutSwitch } from "./Shortcuts";
import { ThemeChoice, ThemeToggle } from "./theme";

/* frontend/src/components/Layout.tsx. The app shell (v2): a light sidebar that folds to a rail, and a slim header with
 * the page's name, search, the local AI's status, the theme switch and the account menu. Claims that need someone show
 * as one number on "Claims". */

type NavItem = { to: string; label: string; icon: LucideIconInput; perm?: string; badge?: boolean; end?: boolean };

const NAV: NavItem[] = [
  { to: "/leadership", label: "Leadership Dashboard", icon: LucideLayoutDashboard, perm: "portfolio.view" },
  { to: "/workbench", label: "Workbench", icon: LucideBriefcaseBusiness, badge: true },
  { to: "/intake", label: "Claim Intake", icon: LucideFilePlus, perm: "claim.create" },
  { to: "/audit", label: "Audit Trail", icon: LucideClipboardList },
  { to: "/admin", label: "Admin", icon: LucideSettings, perm: "admin.manage" },
];

const RAIL_KEY = "pcr-rail";

/** A link target as RouterLink takes it: the path, and the query string as params (listHref() may carry filters). */
export function linkParts(href: string): { path: string; query: Record<string, string> | null } {
  const [path, qs] = href.split("?");
  if (!qs) return { path, query: null };
  const query: Record<string, string> = {};
  new URLSearchParams(qs).forEach((v, k) => (query[k] = v));
  return { path, query };
}

/** React Router's NavLink match: the path, or a path below it (not with `end`), case-insensitive. */
export function navActive(path: string, to: string, end = false): boolean {
  const p = path.toLowerCase();
  const t = linkParts(to).path.toLowerCase();
  return p === t || (!end && p.startsWith(t) && (t.endsWith("/") || p.charAt(t.length) === "/"));
}

@Component({
  selector: "ui-sidebar",
  imports: [RouterLink, Logo, LucideDynamicIcon, LucidePanelLeftOpen, LucidePanelLeftClose],
  host: { "[class]": "hostCls()" },
  template: `
    <a
      routerLink="/"
      (click)="navigate.emit()"
      aria-label="BluePond.ai home"
      class="flex h-14 shrink-0 items-center px-[19px] focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent"
    >
      <ui-logo tone="auto" animate [size]="26" />
    </a>
    <nav #nav class="relative flex-1 space-y-0.5 px-3 pt-3" aria-label="Main">
      @if (rect(); as r) {
        <span
          aria-hidden="true"
          [class]="ready() ? 'pointer-events-none absolute inset-x-3 top-0 rounded-lg bg-[var(--side-on)] shadow-[var(--shadow-btn2)] glide' : 'pointer-events-none absolute inset-x-3 top-0 rounded-lg bg-[var(--side-on)] shadow-[var(--shadow-btn2)]'"
          [style.transform]="'translateY(' + r.y + 'px)'"
          [style.height.px]="r.h"
        ></span>
      }
      @for (n of items(); track n.to) {
        <a
          [routerLink]="n.link.path"
          [queryParams]="n.link.query"
          (click)="navigate.emit()"
          [attr.aria-current]="n.active ? 'page' : null"
          [attr.title]="rail() ? (n.badge && attention() ? n.label + ': ' + needs() : n.label) : null"
          [class]="linkCls(n.active)"
        >
          <span class="relative shrink-0">
            <svg
              [lucideIcon]="n.icon"
              [class]="n.active ? 'size-[18px] transition-colors text-accent' : 'size-[18px] transition-colors text-fg-3 group-hover:text-fg-2'"
              [strokeWidth]="n.active ? 2.1 : 1.8"
              aria-hidden="true"
            ></svg>
            @if (n.badge && attention() > 0) {
              <span
                aria-hidden="true"
                [class]="
                  rail()
                    ? 'absolute -top-0.5 -right-0.5 size-2 rounded-full bg-warn ring-2 ring-surface transition-opacity duration-200'
                    : 'absolute -top-0.5 -right-0.5 size-2 rounded-full bg-warn ring-2 ring-surface transition-opacity duration-200 opacity-0'
                "
              ></span>
            }
          </span>
          <span [class]="rail() ? 'transition-opacity duration-200 opacity-0' : 'transition-opacity duration-200'">{{ n.label }}</span>
          @if (n.badge && attention() > 0) {
            <span
              [attr.title]="needs()"
              [class]="
                rail()
                  ? 'ml-auto rounded-md bg-warn-soft px-1.5 text-[11px] leading-[18px] font-semibold text-warn tabular transition-opacity duration-200 opacity-0'
                  : 'ml-auto rounded-md bg-warn-soft px-1.5 text-[11px] leading-[18px] font-semibold text-warn tabular transition-opacity duration-200'
              "
              >{{ attention() }}<span class="sr-only"> {{ attention() === 1 ? "claim needs" : "claims need" }} someone</span></span
            >
          }
        </a>
      }
    </nav>
    @if (toggleable()) {
      <div class="border-t border-line p-3">
        <button
          type="button"
          (click)="toggleRail.emit()"
          [attr.aria-label]="rail() ? 'Expand the sidebar' : 'Collapse the sidebar'"
          [attr.title]="rail() ? 'Expand the sidebar' : 'Collapse the sidebar'"
          class="press flex h-8 w-full items-center gap-3 rounded-lg px-[11px] text-[12.5px] whitespace-nowrap text-fg-3 hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent"
        >
          @if (rail()) {
            <svg lucidePanelLeftOpen class="size-[18px] shrink-0" aria-hidden="true"></svg>
          } @else {
            <svg lucidePanelLeftClose class="size-[18px] shrink-0" aria-hidden="true"></svg>
          }
          <span [class]="rail() ? 'transition-opacity duration-200 opacity-0' : 'transition-opacity duration-200'">Collapse</span>
        </button>
      </div>
    }
  `,
})
export class Sidebar {
  readonly rail = input(false, { transform: booleanAttribute });
  readonly attention = input(0);
  /** React passes onToggleRail only to the desktop sidebar: the Collapse button shows only then */
  readonly toggleable = input(false, { transform: booleanAttribute });
  readonly navigate = output<void>();
  readonly toggleRail = output<void>();

  private readonly auth = inject(Auth);
  private readonly path = injectPath();
  private readonly nav = viewChild.required<ElementRef<HTMLElement>>("nav");
  protected readonly rect = signal<{ y: number; h: number } | null>(null);
  protected readonly ready = signal(false);
  protected readonly hostCls = computed(() =>
    cx("flex h-full flex-col overflow-hidden border-r border-line bg-[var(--side)]", this.rail() && "[&_.logo-word]:opacity-0"),
  );
  protected readonly needs = computed(() => `${this.attention()} ${this.attention() === 1 ? "claim needs" : "claims need"} someone`);
  protected readonly items = computed(() =>
    NAV.filter((n) => !n.perm || this.auth.can(n.perm)).map((n) => {
      const to = n.to === "/workbench" ? listHref() : n.to;
      return { ...n, link: linkParts(to), active: navActive(this.path(), to, n.end) };
    }),
  );

  constructor() {
    // Measures the active nav link so one indicator can glide between items instead of each item lighting up on its own.
    let ro: ResizeObserver | null = null;
    afterRenderEffect(() => {
      this.path();
      const el = this.nav().nativeElement;
      const measure = () => {
        const a = el.querySelector<HTMLElement>('a[aria-current="page"]');
        const next = a ? { y: a.offsetTop, h: a.offsetHeight } : null;
        const cur = untracked(this.rect);
        if (cur?.y !== next?.y || cur?.h !== next?.h) this.rect.set(next);
      };
      measure();
      if (!ro) {
        ro = new ResizeObserver(measure);
        ro.observe(el);
      }
    });
    let raf = 0;
    effect(() => {
      if (!this.rect() || untracked(this.ready)) return;
      raf = requestAnimationFrame(() => this.ready.set(true));
    });
    inject(DestroyRef).onDestroy(() => {
      ro?.disconnect();
      cancelAnimationFrame(raf);
    });
  }

  protected linkCls(active: boolean) {
    return cx(
      "press group relative flex h-9 items-center gap-3 rounded-lg px-[11px] text-[13.5px] font-medium whitespace-nowrap",
      "focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent",
      active ? "text-fg" : "text-fg-2 hover:bg-surface-3/70 hover:text-fg",
    );
  }
}

function title(path: string): string {
  if (path.startsWith("/leadership")) return "Leadership Dashboard";
  if (path.startsWith("/intake")) return "Claim Intake";
  if (path.startsWith("/workbench")) return "Workbench";
  if (path.startsWith("/audit")) return "Audit Trail";
  if (path.startsWith("/admin")) return "Admin";
  return "";
}

/** The page's name; inside a claim, "Claims › CLM-…" with a way back to the list as you left it (its filters). */
@Component({
  selector: "ui-crumbs",
  imports: [RouterLink, LucideChevronRight],
  host: { class: "contents" },
  template: `
    @if (claim(); as id) {
      <nav aria-label="Breadcrumb" class="flex min-w-0 items-center gap-1.5 text-[14px]">
        <a
          [routerLink]="back().path"
          [queryParams]="back().query"
          [attr.title]="backHref() === '/workbench' ? 'Workbench' : 'Back to the claims list, with your filters'"
          class="shrink-0 rounded text-fg-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent"
          >Workbench</a
        >
        <svg lucideChevronRight class="size-3.5 shrink-0 text-fg-3" aria-hidden="true"></svg>
        <!-- never squeezed out: on a tablet the header's other items gave it no room at all (27 Nov) -->
        <span class="mono-id shrink-0 font-medium text-fg" aria-current="page">{{ id }}</span>
      </nav>
    } @else {
      <h1 class="truncate text-[14.5px] font-semibold tracking-[-0.01em] text-fg">{{ title() }}</h1>
    }
  `,
})
export class Crumbs {
  readonly path = input.required<string>();
  protected readonly claim = computed(() => {
    const m = this.path().match(/^\/claims\/([^/]+)/);
    return m ? decodeURIComponent(m[1]) : null;
  });
  protected readonly title = computed(() => title(this.path()));
  protected readonly backHref = computed(() => listHref());
  protected readonly back = computed(() => linkParts(this.backHref()));
}

@Component({
  selector: "ui-account-menu",
  imports: [Menu, Slot, Avatar, ThemeChoice, ShortcutSwitch],
  host: { class: "contents" },
  template: `
    <ui-menu
      [label]="user().name + ': account and theme'"
      width="w-64"
      triggerClass="press rounded-full focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      [items]="items()"
    >
      <ui-avatar [initials]="user().initials" />
      <div slot="header" class="px-2.5 pt-2 pb-2.5">
        <div class="truncate text-[13px] font-semibold text-fg">{{ user().name }}</div>
        <div class="truncate text-[12px] text-fg-3">{{ user().title || user().role_label }}</div>
        @if (user().role === "super_admin") {
          <p class="mt-2 rounded-lg bg-warn-soft px-2 py-1.5 text-[11.5px] leading-snug text-warn">
            Testing account: settlement controls are skipped for it, and each skip is written to the audit trail.
          </p>
        }
      </div>
    </ui-menu>
    <ng-template #themeNode>
      <div>
        <div class="mb-1.5 px-1.5 text-[11px] font-medium text-fg-3">Theme</div>
        <ui-theme-choice />
      </div>
    </ng-template>
    <ng-template #switchNode><button uiShortcutSwitch></button></ng-template>
  `,
})
export class AccountMenu {
  readonly shortcuts = output<void>();
  private readonly auth = inject(Auth);
  protected readonly user = injectUser();
  private readonly themeNode = viewChild<TemplateRef<unknown>>("themeNode");
  private readonly switchNode = viewChild<TemplateRef<unknown>>("switchNode");
  protected readonly items = computed<MenuItemT[]>(() => {
    const theme = this.themeNode();
    const sw = this.switchNode();
    return [
      { divider: true },
      ...(theme ? [{ node: theme }] : []),
      { divider: true },
      { label: "Keyboard shortcuts", icon: LucideKeyboard, hint: "Or press ? anywhere", onSelect: () => this.shortcuts.emit() },
      ...(sw ? [{ node: sw }] : []),
      { divider: true },
      { label: "Sign out", icon: LucideLogOut, onSelect: () => void this.auth.logout() },
    ];
  });
}

/**
 * Phones: the main places in a bar at the bottom, within thumb reach (NN/g: navigation hidden behind a menu gets used
 * less). Leadership (if allowed), Workbench (back to the list as you left it), Search, one more page and More, which
 * opens the full menu.
 */
@Component({
  selector: "nav[uiBottomBar]",
  imports: [NgTemplateOutlet, RouterLink, LucideDynamicIcon, LucideSearch, LucideEllipsis],
  host: { "aria-label": "Bottom bar", "[class]": "hostCls()" },
  template: `
    <div class="mx-auto grid h-[3.75rem] max-w-md grid-cols-5">
      @if (slots()[0]; as s) {
        <ng-container *ngTemplateOutlet="link; context: { $implicit: s }" />
      }
      <ng-container *ngTemplateOutlet="link; context: { $implicit: workbench() }" />
      <button type="button" (click)="search.emit()" [class]="cell + ' text-fg-3'">
        <span [class]="pill(false)"><svg lucideSearch class="size-[19px]" [strokeWidth]="1.8" aria-hidden="true"></svg></span>
        Search
      </button>
      @if (slots()[1]; as s) {
        <ng-container *ngTemplateOutlet="link; context: { $implicit: s }" />
      } @else {
        <span aria-hidden="true"></span>
      }
      <button type="button" (click)="more.emit()" aria-label="More: every page and the full menu" [class]="cell + ' text-fg-3'">
        <span [class]="pill(false)"><svg lucideEllipsis class="size-[19px]" [strokeWidth]="1.8" aria-hidden="true"></svg></span>
        More
      </button>
    </div>
    <ng-template #link let-s>
      <a [routerLink]="s.link.path" [queryParams]="s.link.query" [attr.aria-current]="s.active ? 'page' : null" [class]="cell + (s.active ? ' text-fg' : ' text-fg-3')">
        <span [class]="pill(s.active)">
          <svg [lucideIcon]="s.icon" class="size-[19px]" [strokeWidth]="s.active ? 2.1 : 1.8" aria-hidden="true"></svg>
          @if (s.badge > 0) {
            <span
              class="absolute -top-1 right-0.5 min-w-4 rounded-full bg-warn px-1 text-center text-[10px] leading-4 font-semibold text-canvas tabular ring-2 ring-surface"
              >{{ s.badge }}<span class="sr-only"> {{ s.badge === 1 ? "claim needs" : "claims need" }} someone</span></span
            >
          }
        </span>
        {{ s.label }}
      </a>
    </ng-template>
  `,
})
export class BottomBar {
  readonly attention = input(0);
  readonly search = output<void>();
  readonly more = output<void>();

  private readonly auth = inject(Auth);
  private readonly path = injectPath();
  private readonly typing = signal(false);
  protected readonly cell =
    "press relative flex min-w-0 flex-col items-center justify-center gap-0.5 text-[10.5px] font-medium focus-visible:outline-2 focus-visible:-outline-offset-4 focus-visible:outline-accent";
  protected readonly hostCls = computed(() =>
    cx(
      // nearly opaque: page text must not show through the labels where the blur is not drawn
      "fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-xl backdrop-saturate-150 transition-transform duration-200 ease-out-soft md:hidden",
      this.typing() && "translate-y-full",
    ),
  );
  private slot(to: string, label: string, icon: LucideIconInput, badge = 0) {
    return { link: linkParts(to), label, icon, badge, active: navActive(this.path(), to) };
  }
  // 5 slots: Workbench, Search, then up to two of Leadership / Claim Intake / Audit Trail, and More
  protected readonly slots = computed(() => {
    const extra: ReturnType<BottomBar["slot"]>[] = [];
    if (this.auth.can("portfolio.view")) extra.push(this.slot("/leadership", "Leadership", LucideLayoutDashboard));
    if (this.auth.can("claim.create")) extra.push(this.slot("/intake", "Intake", LucideFilePlus));
    extra.push(this.slot("/audit", "Audit", LucideClipboardList));
    return extra.slice(0, 2);
  });
  protected readonly workbench = computed(() => this.slot(listHref(), "Workbench", LucideBriefcaseBusiness, this.attention()));

  constructor() {
    // True while a text field has focus on a touch screen: the on-screen keyboard is up, so the bottom bar steps aside.
    const coarse = window.matchMedia("(pointer: coarse)");
    const isText = (el: Element | null) =>
      el instanceof HTMLTextAreaElement ||
      (el instanceof HTMLInputElement && !["checkbox", "radio", "button", "submit", "file", "range", "color", "hidden"].includes(el.type)) ||
      (el instanceof HTMLElement && el.isContentEditable);
    let t = 0;
    const check = () => {
      window.clearTimeout(t);
      // focus moving between two fields fires focusout before focusin: decide once it has landed
      t = window.setTimeout(() => this.typing.set(coarse.matches && isText(document.activeElement)), 0);
    };
    document.addEventListener("focusin", check);
    document.addEventListener("focusout", check);
    // while this bar steps aside, a docked action bar drops to the very bottom with it (index.css, --dock)
    effect(() => document.documentElement.toggleAttribute("data-typing", this.typing()));
    inject(DestroyRef).onDestroy(() => {
      window.clearTimeout(t);
      document.removeEventListener("focusin", check);
      document.removeEventListener("focusout", check);
      document.documentElement.removeAttribute("data-typing");
    });
  }

  protected pill(on: boolean) {
    return cx("relative grid h-7 w-12 place-items-center rounded-full transition-[background-color,color] duration-200", on ? "bg-accent-soft text-accent" : "text-fg-3");
  }
}

/** The signed-in shell (React default export Layout): routed at "" with every protected page as its child. */
@Component({
  selector: "app-layout",
  imports: [
    RouterOutlet,
    Sidebar,
    Crumbs,
    ClaimPager,
    GpuChip,
    ThemeToggle,
    AccountMenu,
    BottomBar,
    CommandPalette,
    ShortcutSheet,
    GoHint,
    Toaster,
    LucideMenu,
    LucideSearch,
    LucideFlaskConical,
    LucideX,
  ],
  host: { class: "flex min-h-full" },
  template: `
    <aside [class]="'hidden shrink-0 transition-[width] duration-300 ease-out-soft lg:block ' + width()">
      <div [class]="'fixed inset-y-0 z-20 transition-[width] duration-300 ease-out-soft ' + width()">
        <ui-sidebar [rail]="rail()" [attention]="attention()" toggleable (toggleRail)="toggleRail()" />
      </div>
    </aside>
    @if (mobile.mounted()) {
      <div class="fixed inset-0 z-40 lg:hidden">
        <div [attr.data-state]="mobile.state()" class="ov-backdrop absolute inset-0" (click)="menu.set(false)"></div>
        <div [attr.data-state]="mobile.state()" class="ov-drawer-left absolute inset-y-0 left-0 w-64 shadow-[var(--shadow-pop)]">
          <ui-sidebar [attention]="attention()" (navigate)="menu.set(false)" />
          <button
            type="button"
            class="press absolute top-3 right-3 rounded-lg p-1.5 text-fg-3 hover:bg-surface-3 hover:text-fg"
            (click)="menu.set(false)"
            aria-label="Close menu"
          >
            <svg lucideX class="size-5"></svg>
          </button>
        </div>
      </div>
    }
    <div class="flex min-w-0 flex-1 flex-col">
      <header class="glass sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-line px-4 sm:px-6 lg:px-8">
        <!-- tablets; phones open the menu from the bottom bar's More -->
        <button
          type="button"
          class="press -ml-1.5 rounded-lg p-1.5 text-fg-2 hover:bg-surface-3 hover:text-fg max-md:hidden lg:hidden"
          (click)="menu.set(true)"
          aria-label="Open menu"
        >
          <svg lucideMenu class="size-5"></svg>
        </button>
        <!-- keeps its width (page names and claim numbers are short); the search box on the right gives way -->
        <div class="flex shrink-0 items-center gap-2">
          <ui-crumbs [path]="path()" />
          @if (claimId(); as id) {<ui-claim-pager [claimId]="id" />}
        </div>
        <!-- a tight header gives way here first: the search box narrows (its words end in "…"), and below lg the AI
             chip and below xl the Testing chip keep only their icons -->
        <div class="ml-auto flex min-w-0 items-center gap-1.5 sm:gap-2">
          <button
            type="button"
            (click)="palette.set(true)"
            class="press hidden h-8 w-56 min-w-[7.5rem] shrink items-center gap-2 rounded-lg bg-surface px-2.5 text-[13px] text-fg-3 shadow-[var(--shadow-btn2)] transition-colors hover:text-fg-2 md:flex lg:w-64"
          >
            <svg lucideSearch class="size-4 shrink-0" aria-hidden="true"></svg>
            <span class="min-w-0 flex-1 truncate text-left">Search or jump to…</span>
            <span class="kbd shrink-0">{{ MOD }} K</span>
          </button>
          <ui-gpu-chip />
          @if (user().role === "super_admin") {
            <span
              title="Signed in as the testing super admin: settlement controls are skipped, and each skip is written to the audit trail"
              class="hidden h-8 shrink-0 items-center gap-1.5 rounded-lg bg-warn-soft px-2 text-[12.5px] font-medium text-warn ring-1 ring-warn/20 ring-inset md:inline-flex xl:px-2.5"
            >
              <svg lucideFlaskConical class="size-3.5" aria-hidden="true"></svg>
              <span class="max-xl:sr-only">Testing</span>
            </span>
          }
          <button uiThemeToggle></button>
          <ui-account-menu (shortcuts)="sheet.set(true)" />
        </div>
      </header>
      <!-- below md, a docked action bar (ui ActionBar) ends the page right on the bottom bar -->
      <main
        class="mx-auto w-full max-w-[1440px] flex-1 px-4 pt-5 pb-[calc(1.25rem+var(--bottom-nav))] sm:px-6 sm:pt-6 sm:pb-[calc(1.5rem+var(--bottom-nav))] lg:px-8 max-md:has-[[data-action-bar]]:pb-[var(--bottom-nav)]"
      >
        <!-- Route changes cross-fade the page wrapper when the section changes (core/transitions.ts names #page). -->
        <div id="page"><router-outlet /></div>
      </main>
    </div>
    <nav uiBottomBar [attention]="attention()" (search)="palette.set(true)" (more)="menu.set(true)"></nav>
    <ui-command-palette [open]="palette()" (close)="palette.set(false)" (shortcuts)="sheet.set(true)" />
    <ui-shortcut-sheet [open]="sheet()" (close)="sheet.set(false)" />
    <ui-go-hint [show]="keys.going()" [targets]="keys.targets()" />
    <ui-toaster />
  `,
})
export class Layout {
  protected readonly MOD = MOD;
  protected readonly menu = signal(false);
  protected readonly palette = signal(false);
  protected readonly sheet = signal(false);
  protected readonly rail = signal(readRail());
  protected readonly path = injectPath();
  protected readonly user = injectUser();
  protected readonly mobile = presence(() => this.menu(), 240);
  private readonly dash = injectQuery(() => ({ queryKey: ["dashboard"], queryFn: () => api.get<DashboardT>("/api/dashboard"), staleTime: 30_000 }));
  protected readonly attention = computed(
    () =>
      (this.dash.data()?.claims ?? []).filter((c) => !["settled", "closed"].includes(c.status) && (c.open_exceptions > 0 || c.items_to_review > 0))
        .length,
  );
  protected readonly width = computed(() => (this.rail() ? "w-16" : "w-60"));
  protected readonly claimId = computed(() => {
    const m = this.path().match(/^\/claims\/([^/]+)/);
    return m ? decodeURIComponent(m[1]) : null;
  });
  protected readonly keys = injectGlobalKeys({ openSearch: () => this.palette.set(true), openSheet: () => this.sheet.set(true) });

  constructor() {
    hotkey(
      (e) => (e.key === "k" || e.key === "K") && (e.ctrlKey || e.metaKey),
      (e) => {
        e.preventDefault();
        this.palette.update((p) => !p);
      },
    );
    effect(() => {
      this.path();
      untracked(() => this.menu.set(false));
    });
  }

  protected toggleRail() {
    this.rail.update((r) => {
      try {
        localStorage.setItem(RAIL_KEY, r ? "0" : "1");
      } catch {
        /* the choice lasts until the page closes */
      }
      return !r;
    });
  }
}

function readRail(): boolean {
  try {
    return localStorage.getItem(RAIL_KEY) === "1";
  } catch {
    return false;
  }
}
