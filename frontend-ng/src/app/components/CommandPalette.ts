import {
  booleanAttribute,
  Component,
  computed,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  Injector,
  input,
  output,
  signal,
  TemplateRef,
  untracked,
  viewChild,
  ViewContainerRef,
} from "@angular/core";
import type { OverlayRef } from "@angular/cdk/overlay";
import { Router } from "@angular/router";
import { injectQuery } from "@tanstack/angular-query";
import {
  LucideBriefcaseBusiness,
  LucideClipboardList,
  LucideDynamicIcon,
  LucideFilePlus,
  LucideFileText,
  LucideImages,
  LucideKeyboard,
  LucideLayoutDashboard,
  LucideLogOut,
  LucideMoon,
  LucideRotateCcwClock,
  LucideScrollText,
  LucideSearch,
  LucideSettings,
  LucideSignpost,
  LucideSun,
  LucideTriangleExclamationPoint,
  LucideUpload,
  type LucideIconInput,
} from "@lucide/angular";
import { Auth, injectUser } from "../core/auth";
import { listHref, recentIds } from "../core/navstate";
import { openLayer } from "../core/overlay";
import { injectPath } from "../core/router";
import { Theme } from "../core/theme";
import { toast } from "../core/toast";
import { injectUpload } from "../hooks";
import { api } from "../lib/api";
import { money } from "../lib/format";
import { stageRoute } from "../lib/stages";
import type { ClaimCard, ClaimDetail, DocT } from "../lib/types";
import { Pill } from "../ui/pill";
import { LossType } from "./ClaimTable";
import { MOD } from "./Shortcuts";
import { stageWord } from "./StageTracker";

/* frontend/src/components/CommandPalette.tsx. Ctrl/Cmd+K (v2, 27 Nov 2026): one box to find a claim, jump inside the
 * claim you are on (its stages, documents and photos), go to a page, or act (upload, theme, shortcuts, sign out).
 * Empty, it suggests: the claims you opened last, this claim's main places, the pages, the actions. Typing searches all
 * of it. Opened many times a day, so it shows with a short fade only. */

type Group = "recent" | "claim" | "claims" | "go" | "act";
const GROUPS: Group[] = ["recent", "claim", "claims", "go", "act"];
const GROUP_LABEL: Record<Group, string> = { recent: "Recently viewed", claim: "This claim", claims: "Claims", go: "Go to", act: "Actions" };

type Item = {
  id: string;
  group: Group;
  /** plain label, or a claim shown as its number and insured (React ClaimRow) */
  label: string;
  claim?: ClaimCard;
  sub?: string;
  /** a lucide icon, or `loss` for the claim's loss-type tile */
  icon?: LucideIconInput;
  loss?: string | null;
  pill?: { status: string; label: string };
  word?: { text: string; warn: boolean };
  keys?: string[];
  /** lower-case words the search matches against */
  text: string;
  /** shown before the search starts */
  suggest?: boolean;
  run: () => void;
};

const claimText = (c: ClaimCard) =>
  [c.id, c.insured_name, c.policy_number, c.property_address, c.loss_type, c.carrier, c.status_label].filter(Boolean).join(" ").toLowerCase();

let seq = 0;

@Component({
  selector: "ui-command-palette",
  imports: [LucideDynamicIcon, LucideSearch, LucideRotateCcwClock, LossType, Pill],
  host: { class: "contents" },
  template: `
    <input #file type="file" multiple hidden tabindex="-1" aria-hidden="true" (change)="onFiles($event)" />
    <ng-template #tpl>
      <div class="fixed inset-0 z-[80] flex items-start justify-center p-3 pt-[8dvh] sm:p-4 sm:pt-[12dvh]">
        <div data-state="open" class="ov-quick ov-backdrop absolute inset-0" (click)="close.emit()"></div>
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Search and go to"
          data-state="open"
          class="ov-quick relative flex max-h-[76dvh] w-full max-w-[600px] flex-col overflow-hidden rounded-2xl bg-surface shadow-[var(--shadow-pop)] ring-1 ring-line"
        >
          <div class="flex items-center gap-3 border-b border-line px-4">
            <svg lucideSearch class="size-4 shrink-0 text-fg-3" aria-hidden="true"></svg>
            <input
              #box
              aria-label="Search claims, stages, documents and actions"
              [value]="q()"
              (input)="setQ($any($event.target).value)"
              (keydown)="onKey($event)"
              role="combobox"
              aria-expanded="true"
              aria-autocomplete="list"
              [attr.aria-controls]="uid + '-list'"
              [attr.aria-activedescendant]="ordered().length ? uid + '-' + active() : null"
              [placeholder]="claimId() ? 'Search claims, or ' + claimId() + '’s stages and documents' : 'Search claims, pages and actions'"
              class="h-12 min-w-0 flex-1 bg-transparent text-[14px] text-fg outline-none placeholder:text-fg-3"
            />
            <kbd class="kbd max-sm:hidden">Esc</kbd>
          </div>
          <div [id]="uid + '-list'" role="listbox" aria-label="Results" class="min-h-0 flex-1 overflow-y-auto p-2 scroll-thin">
            @if (ordered().length === 0) {
              <p class="px-3 py-10 text-center text-[13px] text-fg-3">
                {{ loading() ? "Loading…" : "Nothing matches “" + q() + "”. Try a claim number, an insured’s name or a stage." }}
              </p>
            }
            @for (g of groupsShown(); track g.g) {
              <div role="group" [attr.aria-labelledby]="uid + '-g-' + g.g" class="pb-1">
                <div [id]="uid + '-g-' + g.g" class="flex items-center gap-1.5 px-3 pt-2 pb-1 text-[11.5px] font-medium text-fg-3">
                  @if (g.g === "recent") {<svg lucideRotateCcwClock class="size-3" aria-hidden="true"></svg>}
                  {{ g.label }}
                </div>
                @for (it of g.rows; track it.item.id) {
                  <div
                    [id]="uid + '-' + it.n"
                    role="option"
                    [attr.aria-selected]="it.n === active()"
                    (mousemove)="active() !== it.n && active.set(it.n)"
                    (click)="it.item.run()"
                    [class]="it.n === active() ? 'flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] bg-surface-3 text-fg' : 'flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] text-fg-2'"
                  >
                    <span [class]="it.n === active() ? 'grid w-6 shrink-0 place-items-center [&>svg]:size-4 text-fg-2' : 'grid w-6 shrink-0 place-items-center [&>svg]:size-4 text-fg-3'">
                      @if (it.item.loss !== undefined) {
                        <ui-loss-type [value]="it.item.loss" compact />
                      } @else if (it.item.icon) {
                        <svg [lucideIcon]="it.item.icon"></svg>
                      }
                    </span>
                    <span class="min-w-0 flex-1">
                      <span class="block truncate font-medium text-fg">
                        @if (it.item.claim; as c) {
                          <span class="flex min-w-0 items-baseline gap-2">
                            <span class="mono-id shrink-0 font-medium text-accent">{{ c.id }}</span>
                            <span class="truncate font-medium text-fg">{{ c.insured_name ?? "Insured not recorded" }}</span>
                          </span>
                        } @else {
                          {{ it.item.label }}
                        }
                      </span>
                      @if (it.item.sub) {<span class="block truncate text-[12px] text-fg-3">{{ it.item.sub }}</span>}
                    </span>
                    @if (it.item.pill; as p) {
                      <span class="shrink-0"><span uiPill [status]="p.status">{{ p.label }}</span></span>
                    } @else if (it.item.word; as w) {
                      <span class="shrink-0"><span [class]="w.warn ? 'text-[12px] text-warn' : 'text-[12px] text-fg-3'">{{ w.text }}</span></span>
                    }
                    @if (it.item.keys) {
                      <span class="flex shrink-0 items-center gap-1 max-sm:hidden" aria-hidden="true">
                        @for (k of it.item.keys; track k) {<kbd class="kbd">{{ k }}</kbd>}
                      </span>
                    }
                  </div>
                }
              </div>
            }
          </div>
          <div class="flex items-center gap-3 border-t border-line bg-surface-2 px-4 py-2 text-[11.5px] text-fg-3 max-sm:hidden">
            <span class="flex items-center gap-1"><kbd class="kbd">↑</kbd><kbd class="kbd">↓</kbd> move</span>
            <span class="flex items-center gap-1"><kbd class="kbd">Enter</kbd> open</span>
            <span class="ml-auto flex items-center gap-1"
              ><kbd class="kbd">?</kbd> all shortcuts · <kbd class="kbd">{{ MOD }} K</kbd> anywhere</span
            >
          </div>
        </div>
      </div>
    </ng-template>
  `,
})
export class CommandPalette {
  readonly open = input(false, { transform: booleanAttribute });
  readonly close = output<void>();
  readonly shortcuts = output<void>();

  protected readonly MOD = MOD;
  protected readonly uid = `cp${++seq}`;
  protected readonly q = signal("");
  protected readonly active = signal(0);

  private readonly router = inject(Router);
  private readonly auth = inject(Auth);
  private readonly user = injectUser();
  private readonly theme = inject(Theme);
  private readonly path = injectPath();
  protected readonly claimId = computed(() => {
    const m = this.path().match(/^\/claims\/([^/]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  });
  private readonly up = injectUpload(() => this.claimId());
  private readonly claims = injectQuery(() => ({
    queryKey: ["claims", "list"],
    queryFn: () => api.get<ClaimCard[]>("/api/claims"),
    enabled: this.open(),
    staleTime: 30_000,
  }));
  private readonly claim = injectQuery(() => {
    const id = this.claimId();
    return { queryKey: ["claim", id], queryFn: () => api.get<ClaimDetail>(`/api/claims/${id}`), enabled: this.open() && !!id, staleTime: 15_000 };
  });
  private readonly docs = injectQuery(() => {
    const id = this.claimId();
    return { queryKey: ["claim", id, "docs"], queryFn: () => api.get<DocT[]>(`/api/claims/${id}/documents`), enabled: this.open() && !!id, staleTime: 15_000 };
  });
  private readonly recent = computed(() => (this.open() ? recentIds(this.user().id) : []));
  private uploadFor = "";

  private readonly file = viewChild.required<ElementRef<HTMLInputElement>>("file");
  private readonly tpl = viewChild.required<TemplateRef<unknown>>("tpl");
  private ref: OverlayRef | null = null;

  private readonly items = computed<Item[]>(() => {
    if (!this.open()) return [];
    const go = (to: string) => () => {
      this.close.emit();
      void this.router.navigateByUrl(to);
    };
    const claimId = this.claimId();
    const out: Item[] = [];
    const list = this.claims.data() ?? [];
    const byId = new Map(list.map((c) => [c.id, c]));

    // recently viewed: suggestions only (a search finds the same claims under Claims)
    const seen = this.recent()
      .filter((id) => id !== claimId && byId.has(id))
      .slice(0, 4);
    for (const id of seen) {
      const c = byId.get(id) as ClaimCard;
      out.push({
        id: `r-${id}`,
        group: "recent",
        label: c.id,
        claim: c,
        sub: [c.loss_type && c.loss_type[0].toUpperCase() + c.loss_type.slice(1), money(c.reported_amount)].filter(Boolean).join(" · "),
        loss: c.loss_type,
        pill: { status: c.status, label: c.status_label },
        text: "",
        suggest: true,
        run: go(`/claims/${id}`),
      });
    }

    // this claim: its tabs, its stages, its documents, and Upload
    const cd = this.claim.data();
    if (cd && claimId) {
      const base = `/claims/${cd.id}`;
      const files = this.docs.data() ?? [];
      const photos = files.filter((d) => d.doc_type === "photo").length;
      out.push(
        {
          id: "c-brief",
          group: "claim",
          label: "Brief",
          sub: "The bottom line and what needs a decision",
          icon: LucideScrollText,
          keys: ["G", "B"],
          text: "brief summary bottom line overview decision",
          suggest: true,
          run: go(base),
        },
        {
          id: "c-docs",
          group: "claim",
          label: "Documents",
          sub: `${files.length || cd.documents} files`,
          icon: LucideFileText,
          keys: ["G", "D"],
          text: "documents files",
          suggest: true,
          run: go(`${base}/documents`),
        },
        {
          id: "c-photos",
          group: "claim",
          label: "Photos",
          sub: `${photos} photos`,
          icon: LucideImages,
          keys: ["G", "P"],
          text: "photos pictures damage images",
          suggest: true,
          run: go(`${base}/photos`),
        },
      );
      const next = cd.next_action.stage;
      for (const s of cd.stages) {
        const word = stageWord(s);
        out.push({
          id: `c-stage-${s.key}`,
          group: "claim",
          label: s.label,
          sub: s.open_items > 0 && !["completed", "waived"].includes(s.status) ? `${s.open_items} open` : undefined,
          icon: LucideSignpost,
          word: { text: word, warn: s.status === "needs_review" || s.status === "blocked" },
          text: `${s.label} stage ${word}`.toLowerCase(),
          suggest: s.key === next,
          run: go(`${base}/${stageRoute(s.key)}`),
        });
      }
      if (this.auth.can("document.upload") && !cd.locked)
        out.push({
          id: "c-upload",
          group: "claim",
          label: "Upload documents",
          sub: `Add files to ${cd.id}; each is read on this machine`,
          icon: LucideUpload,
          text: "upload add files documents photos",
          suggest: true,
          run: () => {
            this.uploadFor = cd.id;
            this.file().nativeElement.click(); // inside the key or click that chose it, so the browser opens its file picker
            this.close.emit();
          },
        });
      for (const d of files) {
        if (d.doc_type === "photo" || d.is_segment) continue;
        out.push({
          id: `c-doc-${d.id}`,
          group: "claim",
          label: d.filename,
          sub: [d.doc_type_label, d.pages > 0 ? `${d.pages} page${d.pages === 1 ? "" : "s"}` : null].filter(Boolean).join(" · "),
          icon: LucideFileText,
          text: `${d.filename} ${d.doc_type_label} document`.toLowerCase(),
          run: go(`${base}/documents/${d.id}`),
        });
      }
    }

    // claims: found by number, insured, policy, address, loss type, carrier or status
    const firstFew = seen.length
      ? []
      : [...list]
          .filter((c) => c.id !== claimId)
          .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
          .slice(0, 5)
          .map((c) => c.id);
    for (const c of list)
      out.push({
        id: `k-${c.id}`,
        group: "claims",
        label: c.id,
        claim: c,
        sub: [c.policy_number, c.loss_type, money(c.reported_amount)].filter(Boolean).join(" · "),
        loss: c.loss_type,
        pill: { status: c.status, label: c.status_label },
        text: claimText(c),
        suggest: firstFew.includes(c.id),
        run: go(`/claims/${c.id}`),
      });

    // pages
    const can = this.auth.can;
    if (can("portfolio.view"))
      out.push({
        id: "g-lead",
        group: "go",
        label: "Leadership Dashboard",
        icon: LucideLayoutDashboard,
        keys: ["G", "L"],
        text: "leadership dashboard portfolio reports analytics exceptions productivity",
        suggest: true,
        run: go("/leadership"),
      });
    out.push(
      {
        id: "g-claims",
        group: "go",
        label: "Workbench",
        icon: LucideBriefcaseBusiness,
        keys: ["G", "W"],
        text: "workbench claims list",
        suggest: true,
        run: go(listHref()),
      },
      {
        id: "g-needs",
        group: "go",
        label: "Claims that need someone",
        icon: LucideTriangleExclamationPoint,
        text: "claims need needs you attention exceptions review",
        suggest: true,
        run: go("/workbench?attention=1"),
      },
    );
    if (can("claim.create"))
      out.push({ id: "g-new", group: "go", label: "Claim Intake", icon: LucideFilePlus, keys: ["G", "I"], text: "new claim create intake", suggest: true, run: go("/intake") });
    out.push({
      id: "g-audit",
      group: "go",
      label: "Audit Trail",
      icon: LucideClipboardList,
      keys: ["G", "T"],
      text: "audit trail log history events",
      suggest: true,
      run: go("/audit"),
    });
    if (can("admin.manage"))
      out.push({ id: "g-admin", group: "go", label: "Admin", icon: LucideSettings, keys: ["G", "A"], text: "admin users system settings", suggest: true, run: go("/admin") });

    // actions
    const dark = this.theme.mode() === "dark";
    out.push(
      {
        id: "a-theme",
        group: "act",
        label: dark ? "Switch to the light theme" : "Switch to Midnight, the dark theme",
        icon: dark ? LucideSun : LucideMoon,
        text: "theme dark light midnight appearance colour color",
        suggest: true,
        run: () => {
          this.close.emit();
          this.theme.toggle();
        },
      },
      {
        id: "a-keys",
        group: "act",
        label: "Keyboard shortcuts",
        icon: LucideKeyboard,
        keys: ["?"],
        text: "keyboard shortcuts keys help",
        suggest: true,
        run: () => {
          this.close.emit();
          this.shortcuts.emit();
        },
      },
      {
        id: "a-out",
        group: "act",
        label: "Sign out",
        icon: LucideLogOut,
        text: "sign out log out logout leave",
        suggest: true,
        run: () => {
          this.close.emit();
          void this.auth.logout();
        },
      },
    );

    const words = this.q().trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return out.filter((it) => it.suggest);
    const hits = out.filter((it) => it.group !== "recent" && words.every((w) => it.text.includes(w)));
    // a claim number typed in full or in part comes first among the claims
    const exact = words.join("");
    const claimHits = hits
      .filter((it) => it.group === "claims")
      .sort((a, b) => Number(b.id.slice(2).toLowerCase().includes(exact)) - Number(a.id.slice(2).toLowerCase().includes(exact)))
      .slice(0, 8);
    const docHits = hits.filter((it) => it.id.startsWith("c-doc-")).slice(0, 6);
    return hits.filter((it) => (it.group === "claims" ? claimHits.includes(it) : it.id.startsWith("c-doc-") ? docHits.includes(it) : true));
  });

  // grouped in a fixed order; the keyboard moves through them as one list
  protected readonly ordered = computed(() => GROUPS.flatMap((g) => this.items().filter((it) => it.group === g)));
  protected readonly groupsShown = computed(() => {
    let n = -1;
    const cd = this.claim.data();
    return GROUPS.map((g) => ({
      g,
      label: g === "claim" && cd && this.claimId() ? `This claim · ${cd.id}` : GROUP_LABEL[g],
      rows: this.ordered()
        .filter((it) => it.group === g)
        .map((item) => ({ item, n: ++n })),
    })).filter((x) => x.rows.length);
  });
  protected readonly loading = computed(() => this.claims.isPending() || (!!this.claimId() && this.claim.isPending()));

  constructor() {
    const injector = inject(Injector);
    const vcr = inject(ViewContainerRef);
    effect(() => {
      const on = this.open();
      untracked(() => {
        if (on && !this.ref) {
          this.q.set("");
          this.active.set(0);
          this.ref = openLayer(injector, vcr, this.tpl(), 80);
          const r = requestAnimationFrame(() => this.ref?.overlayElement.querySelector<HTMLInputElement>("input[role=combobox]")?.focus());
          this.ref.detachments().subscribe(() => cancelAnimationFrame(r));
        } else if (!on && this.ref) {
          this.ref.dispose();
          this.ref = null;
        }
      });
    });
    effect(() => {
      const a = this.active();
      untracked(() => document.getElementById(`${this.uid}-${a}`)?.scrollIntoView({ block: "nearest" }));
    });
    inject(DestroyRef).onDestroy(() => this.ref?.dispose());
  }

  protected setQ(v: string) {
    this.q.set(v);
    this.active.set(0);
  }

  protected onKey(e: KeyboardEvent) {
    const n = this.ordered().length;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      this.active.update((a) => (n ? (a + 1) % n : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      this.active.update((a) => (n ? (a - 1 + n) % n : 0));
    } else if (e.key === "Home" && !this.q()) {
      e.preventDefault();
      this.active.set(0);
    } else if (e.key === "End" && !this.q()) {
      e.preventDefault();
      this.active.set(Math.max(0, n - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      this.ordered()[this.active()]?.run();
    } else if (e.key === "Escape") {
      e.preventDefault();
      this.close.emit();
    } else if (e.key === "Tab") {
      e.preventDefault(); // the box is the only stop; the arrows move through the results
    }
  }

  protected onFiles(e: Event) {
    const el = e.target as HTMLInputElement;
    const f = Array.from(el.files ?? []);
    el.value = "";
    if (!f.length) return;
    const claimId = this.claimId();
    if (this.uploadFor !== claimId) {
      toast("Upload stopped: you left the claim before choosing the files.", "info");
      return;
    }
    toast(`Uploading ${f.length} file${f.length === 1 ? "" : "s"} to ${claimId}…`, "info");
    this.up.mutate(f);
  }
}

