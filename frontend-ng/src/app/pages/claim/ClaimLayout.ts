import { Component, computed, effect, ElementRef, inject, input, signal, viewChild, afterRenderEffect } from "@angular/core";
import { Router, RouterLink, RouterOutlet } from "@angular/router";
import { injectQuery, QueryClient } from "@tanstack/angular-query";
import {
  LucideArchive,
  LucideArrowLeft,
  LucideArrowRight,
  LucideDownload,
  LucideEllipsis,
  LucideFileSearch,
  LucideListChecks,
  LucideLock,
  LucideRotateCcw,
  LucideSend,
  LucideTrash,
  LucideTriangleExclamationPoint,
} from "@lucide/angular";
import { Auth, injectUser } from "../../core/auth";
import { pushRecent } from "../../core/navstate";
import { injectPath } from "../../core/router";
import { errText, toast } from "../../core/toast";
import { injectDocs, injectRefreshClaim, injectUpload } from "../../hooks";
import { api, ApiError } from "../../lib/api";
import { date, titleCase } from "../../lib/format";
import { stageRoute } from "../../lib/stages";
import type { ClaimDetail } from "../../lib/types";
import { DeleteClaimModal } from "../../components/DeleteClaim";
import { AddFiles, DropOverlay, injectDropAnywhere } from "../../components/Dropzone";
import { Evidence } from "../../components/Evidence";
import { InsightsDrawer, injectInsights, injectInsightSummary } from "../../components/insights";
import { JOB_LABEL, JobsBanner, injectJobs } from "../../components/jobs";
import { Lens } from "../../components/Lens";
import { quickOn } from "../../components/reviewlist/model";
import { StageTracker } from "../../components/StageTracker";
import { Button } from "../../ui/button";
import { btnClass, cx, type VerdictTone } from "../../ui/cx";
import { Menu, type MenuItemT } from "../../ui/menu";
import { Skeleton } from "../../ui/motion";
import { ReasonModal, type ReasonSubmit } from "../../ui/overlays";
import { Verdict } from "../../ui/pill";
import { Slot } from "../../ui/slot";
import { Empty, ErrorBox } from "../../ui/states";
import { Tabs, type TabDef } from "../../ui/tabs";
import { ClaimContext } from "./claim-context";

/* frontend/src/pages/claim/ClaimLayout.tsx. React's outlet context is ClaimContext (claim-context.ts) and its
 * EvidenceProvider is the Evidence service, both provided here for the claim's pages. */

type TabKey = "brief" | "documents" | "photos" | "stage";

const STATUS_TONE: Record<string, VerdictTone> = {
  new: "neutral",
  intake_processing: "accent",
  in_review: "accent",
  pending_information: "warn",
  pending_approval: "accent",
  approved: "ok",
  payment_processing: "accent",
  settled: "ok",
  closed: "neutral",
  on_hold: "warn",
};

/** "Review Estimate Flags" → "Review estimate flags": the workflow's action names, in the app's sentence case. */
const sentence = (s: string) => s.charAt(0) + s.slice(1).toLowerCase();

// the Bottom line is written by a job of its own (services/insights.py); the jobs line names it
JOB_LABEL["bottom_line"] ??= "Writing the Bottom line";

/** Where the claim's next workflow step is done, or null: none while the AI works, or when it is the page you are on. */
function nextStepTo(c: ClaimDetail, path: string): string | null {
  const na = c.next_action;
  if (na.kind === "done" || na.kind === "wait" || !na.stage) return null;
  const to = `/claims/${c.id}/${stageRoute(na.stage)}`;
  return path === to ? null : to;
}

const MENU_TRIGGER =
  "press inline-flex size-9 items-center justify-center rounded-lg bg-surface text-fg-2 shadow-[var(--shadow-btn2)] hover:bg-surface-2 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent";

@Component({
  selector: "app-claim-layout",
  imports: [
    RouterLink,
    RouterOutlet,
    AddFiles,
    Button,
    DeleteClaimModal,
    DropOverlay,
    Empty,
    ErrorBox,
    InsightsDrawer,
    JobsBanner,
    Lens,
    Menu,
    ReasonModal,
    Skeleton,
    Slot,
    StageTracker,
    Tabs,
    Verdict,
    LucideArchive,
    LucideArrowLeft,
    LucideArrowRight,
    LucideEllipsis,
    LucideFileSearch,
    LucideLock,
    LucideRotateCcw,
    LucideSend,
    LucideTriangleExclamationPoint,
  ],
  providers: [ClaimContext, Evidence],
  host: { class: "contents" },
  template: `
    @if (claim.isPending()) {
      <div class="space-y-4" aria-busy="true">
        <div uiSkeleton class="h-[118px] rounded-2xl"></div>
        <div uiSkeleton class="h-8 w-72"></div>
        <div class="grid gap-5 *:min-w-0 xl:grid-cols-[minmax(0,1fr)_380px]">
          <div class="space-y-5">
            <div uiSkeleton class="h-28 rounded-2xl"></div>
            <div uiSkeleton class="h-72 rounded-2xl"></div>
          </div>
          <div class="space-y-5">
            <div uiSkeleton class="h-52 rounded-2xl"></div>
            <div uiSkeleton class="h-40 rounded-2xl"></div>
          </div>
        </div>
      </div>
    } @else if (claim.error() || !claim.data()) {
      @if (status() === 410) {
        <!-- a removed claim's address: what removal kept, and Restore for the roles that may -->
        <ui-empty [title]="id() + ' was removed'">
          <svg slot="icon" lucideArchive class="size-6"></svg>
          It is kept with its documents, AI results and audit trail, and its queued steps are on hold. Restore it to work on it again.
          <div slot="action" class="flex flex-wrap justify-center gap-2">
            @if (auth.can("claim.remove")) {
              <button uiButton [loading]="restoring()" (click)="restore()"><svg lucideRotateCcw class="size-4"></svg> Restore claim</button>
            }
            <a routerLink="/workbench" [queryParams]="{ removed: 1 }" [class]="secondaryBtn"><svg lucideArrowLeft class="size-4"></svg> Removed claims</a>
          </div>
        </ui-empty>
      } @else if (status() === 404) {
        <ui-empty [title]="'No claim ' + id()">
          <svg slot="icon" lucideFileSearch class="size-6"></svg>
          Check the claim number, or find it in the claims list.
          <a slot="action" routerLink="/workbench" [class]="secondaryBtn"><svg lucideArrowLeft class="size-4"></svg> All claims</a>
        </ui-empty>
      } @else {
        <ui-error-box [error]="claim.error()" />
      }
    } @else if (claim.data(); as c) {
      <div class="space-y-4">
        <header class="reveal rounded-[14px] bg-surface shadow-[var(--shadow-card)]">
          <!-- Phones: the name with the ⋯ menu at its right, then the next step and Upload on a line of their own (27 Nov:
               the menu used to wrap alone under them). Wider: the name, then next step, Upload and ⋯ in one row.
               The identity is one line where it fits (2 Dec): name, status, id, then the loss and address, which
               truncate first; a long name truncates rather than pushing the menu off a phone. -->
          <div class="flex flex-wrap items-center gap-x-2 gap-y-3 px-5 pt-4 pb-3 sm:px-6">
            <div class="order-1 flex min-w-0 flex-1 flex-wrap items-center gap-x-2.5 gap-y-1 sm:mr-4 sm:min-w-[min(100%,16rem)]">
              <h1 class="max-w-full min-w-0 truncate font-display text-[21px] leading-[1.3] font-semibold tracking-[-0.025em] text-fg sm:text-[23px]">
                {{ c.insured_name ?? "Insured not recorded" }}
              </h1>
              <span uiVerdict [tone]="statusTone(c.status)">{{ c.status_label }}</span>
              @if (c.priority === "high") {<span uiVerdict tone="danger">High priority</span>}
              @if (c.locked) {<span uiVerdict tone="neutral"><svg slot="icon" lucideLock></svg>Locked</span>}
              <!-- phones show the id alone, which sits beside the chips when it fits; wider, the line takes what is left -->
              <p class="flex min-w-0 flex-1 basis-auto items-center gap-2 text-[13px] text-fg-3 md:basis-24" [attr.title]="facts() || null">
                <span class="mono-id shrink-0 text-fg-2">{{ c.id }}</span>
                @if (facts()) {
                  <span class="min-w-0 truncate max-md:hidden"><span aria-hidden="true">· </span>{{ facts() }}</span>
                }
              </p>
            </div>
            @if (canSubmit() || hasNext() || showUpload()) {
              <div [class]="actionsCls()">
                @if (canSubmit()) {
                  <button
                    uiButton
                    [loading]="submitting()"
                    [disabled]="!c.documents"
                    [attr.title]="c.documents ? null : 'Add at least one document first'"
                    (click)="submit()"
                  >
                    <svg lucideSend class="size-4"></svg> Submit for processing
                  </button>
                } @else if (hasNext() && nextTo(); as to) {
                  <!-- on phones it shares a line with Upload: a label too long for the width ends in "…" rather than running out -->
                  <a [routerLink]="to" [title]="c.next_action.detail ?? sentence(c.next_action.label)" [class]="nextCls()">
                    @if (c.next_action.kind === "blocked") {
                      <svg lucideTriangleExclamationPoint class="size-4 shrink-0" aria-hidden="true"></svg>
                    }
                    <span class="truncate">{{ sentence(c.next_action.label) }}</span>
                    <svg lucideArrowRight class="size-4 shrink-0" aria-hidden="true"></svg>
                  </a>
                }
                <!-- the Documents tab has its own Add files beside the list -->
                @if (showUpload()) {
                  <ui-add-files [loading]="up.isPending()" title="Choose files, or drop them anywhere on the claim" (files)="up.mutate($event)">
                    <!-- alone on its line, Upload keeps its word -->
                    <span [class]="canSubmit() || hasNext() ? 'max-sm:sr-only' : ''">Upload</span>
                  </ui-add-files>
                }
              </div>
            }
            <div class="order-2 shrink-0 max-sm:self-start sm:order-3">
              <ui-menu label="Claim actions" [items]="actions()" width="w-64" [triggerClass]="menuTrigger">
                <svg lucideEllipsis class="size-4"></svg>
              </ui-menu>
            </div>
          </div>
          <div class="px-5 pb-3.5 sm:px-6">
            <nav uiStageTracker [claim]="c"></nav>
          </div>
        </header>

        <ui-jobs-banner [claimId]="c.id" />

        <div uiTabs variant="underline" [value]="tab()" (valueChange)="go($event)" [tabs]="tabs()"></div>

        <!-- React keyed this wrapper by the sub-path, so page-enter replays on each tab; the effect below restarts it -->
        <div #page class="page-enter"><router-outlet /></div>
      </div>

      <ui-insights-drawer
        [open]="showInsights()"
        (close)="showInsights.set(false)"
        [claimId]="c.id"
        [cards]="insights.data() ?? []"
        [summary]="summary.data()"
        [locked]="c.locked"
        [quick]="quickOn(c.stages)"
      />
      <ui-drop-overlay [show]="dropping()" [title]="'Drop to add to ' + c.id" hint="Each file is read on this machine." />
      <ui-reason-modal
        [open]="showRemove()"
        [title]="'Remove ' + c.id + '?'"
        confirmLabel="Remove claim"
        confirmVariant="danger"
        [reasonRequired]="false"
        [busy]="removing()"
        [error]="removeError()"
        (close)="showRemove.set(false); removeError.set(null)"
        (confirm)="remove($event)"
      >
        <ng-container slot="description">
          It leaves the claims list, the home page, search and reports, and its queued steps are put on hold. Nothing is deleted: its
          documents, AI results and audit trail stay, and you can restore it from <b>Removed</b> in the claims list.
        </ng-container>
      </ui-reason-modal>
      <ui-delete-claim-modal [claimId]="c.id" [open]="showDelete()" (close)="showDelete.set(false)" (deleted)="toWorkbench()" />
      <!-- React's EvidenceProvider renders the Lens after the page while a citation is open -->
      @if (ev.req(); as r) {
        <ui-lens [req]="r" [claimId]="c.id" (close)="ev.close()" />
      }
    }
  `,
})
export class ClaimLayout {
  /** the route's :id (withComponentInputBinding) */
  readonly id = input.required<string>();
  protected readonly auth = inject(Auth);
  private readonly ctx = inject(ClaimContext);
  private readonly user = injectUser();
  private readonly router = inject(Router);
  protected readonly ev = inject(Evidence);
  private readonly qc = inject(QueryClient);
  private readonly rawPath = injectPath();
  private readonly refresh = injectRefreshClaim(() => this.id());
  protected readonly claim = injectQuery(() => {
    const id = this.id();
    return {
      queryKey: ["claim", id],
      queryFn: () => api.get<ClaimDetail>(`/api/claims/${id}`),
      refetchInterval: 15_000,
      retry: (n: number, e: Error) => !(e instanceof ApiError && e.status < 500) && n < 2,
    };
  });
  private readonly jobs = injectJobs(() => this.id(), true);
  private readonly docs = injectDocs(() => this.id());
  protected readonly up = injectUpload(() => this.id());
  // files are added by the header's Upload (the system file picker) or by dropping them anywhere on a claim's pages;
  // a file identical to one already on the claim is recorded, but not read twice (the toast says so)
  protected readonly dropping = injectDropAnywhere(
    (f) => {
      toast(`Uploading ${f.length} file${f.length === 1 ? "" : "s"}…`, "info");
      this.up.mutate(f);
    },
    () => {
      const c = this.claim.data();
      return !!c && this.auth.can("document.upload") && !c.locked;
    },
  );

  protected readonly showInsights = signal(false);
  protected readonly submitting = signal(false);
  protected readonly showRemove = signal(false);
  protected readonly showDelete = signal(false);
  protected toWorkbench() {
    void this.router.navigateByUrl("/workbench");
  }
  protected readonly removing = signal(false);
  protected readonly removeError = signal<unknown>(null);
  protected readonly restoring = signal(false);

  protected readonly sentence = sentence;
  protected readonly secondaryBtn = btnClass("secondary");
  protected readonly menuTrigger = MENU_TRIGGER;
  private readonly page = viewChild<ElementRef<HTMLElement>>("page");

  protected readonly status = computed(() => {
    const e = this.claim.error();
    return e instanceof ApiError ? e.status : null;
  });
  private readonly base = computed(() => `/claims/${this.claim.data()?.id ?? this.id()}`);
  private readonly path = computed(() => decodeURIComponent(this.rawPath()).replace(/\/+$/, ""));
  private readonly rest = computed(() => this.path().slice(this.base().length).replace(/^\/+/, ""));
  protected readonly tab = computed<TabKey>(() => {
    const rest = this.rest();
    return !rest
      ? "brief"
      : rest.startsWith("documents")
        ? "documents"
        : rest.startsWith("photos") || rest.startsWith("descriptions")
          ? "photos"
          : "stage";
  });
  protected readonly tabs = computed<TabDef[]>(() => {
    const c = this.claim.data();
    const docs = this.docs.data();
    return [
      { key: "brief", label: "Brief" },
      { key: "documents", label: "Documents", count: docs?.length ?? c?.documents },
      { key: "photos", label: "Photos", count: (docs ?? []).filter((d) => d.doc_type === "photo").length },
    ];
  });
  protected readonly insights = injectInsights(() => this.id(), () => !!this.claim.data());
  // the drawer's notes come with the Bottom line; the Brief asks for it anyway, so this is usually cached
  protected readonly summary = injectInsightSummary(() => this.id(), () => this.showInsights() && !!this.claim.data());
  private readonly openGroups = computed(() => this.insights.data()?.length ?? 0);
  protected readonly quickOn = quickOn;
  protected readonly canUpload = computed(() => this.auth.can("document.upload") && !this.claim.data()?.locked);
  protected readonly canSubmit = computed(() => this.claim.data()?.status === "new" && this.auth.can("document.upload"));
  protected readonly nextTo = computed(() => {
    const c = this.claim.data();
    return c ? nextStepTo(c, this.path()) : null;
  });
  // one next step (calm review, 2 Dec 2026): on a stage page its sign-off bar is the way on, so the header offers the
  // workflow's next step only on Brief, Documents and Photos
  protected readonly hasNext = computed(() => !this.canSubmit() && this.tab() !== "stage" && !!this.nextTo());
  protected readonly showUpload = computed(() => this.canUpload() && this.tab() !== "documents");
  // the loss and the address ride after the id as one muted line that gives way first (the Brief lists them in full)
  protected readonly facts = computed(() => {
    const c = this.claim.data();
    if (!c) return "";
    const lossKind = c.loss_type ? sentence(titleCase(c.loss_type)) : null;
    return [lossKind, c.loss_date ? `Loss on ${date(c.loss_date)}` : null, c.property_address].filter(Boolean).join(" · ");
  });
  protected readonly actionsCls = computed(() =>
    cx(
      "order-3 flex min-w-0 items-center gap-2 max-sm:basis-full sm:order-2",
      (this.canSubmit() || this.hasNext()) && "max-sm:[&>:first-child]:flex-1",
    ),
  );
  protected readonly nextCls = computed(() => cx(btnClass(this.claim.data()?.next_action.kind === "blocked" ? "danger" : "primary"), "min-w-0"));
  protected readonly actions = computed<MenuItemT[]>(() => {
    const c = this.claim.data();
    if (!c) return [];
    const open = this.openGroups();
    const items: MenuItemT[] = [
      {
        id: "all",
        label: "All open items",
        icon: LucideListChecks,
        hint: open ? `${open} group${open === 1 ? "" : "s"}, ranked` : "Nothing open",
        onSelect: () => this.showInsights.set(true),
      },
    ];
    items.push({
      id: "audit-checklist",
      label: "Download Audit Checklist",
      icon: LucideDownload,
      hint: "Excel workbook of every check on this claim",
      href: `/api/claims/${c.id}/audit-checklist.xlsx`,
      download: true,
    });
    if (this.auth.can("claim.remove") || this.auth.can("claim.purge")) items.push({ divider: true, id: "d1" });
    if (this.auth.can("claim.remove"))
      items.push({ id: "remove", label: "Remove claim", icon: LucideArchive, hint: "Restorable from Removed", onSelect: () => this.showRemove.set(true) });
    if (this.auth.can("claim.purge"))
      items.push({
        id: "delete",
        label: "Delete permanently",
        icon: LucideTrash,
        hint: "Erases its data; cannot be undone",
        danger: true,
        onSelect: () => this.showDelete.set(true),
      });
    return items;
  });

  constructor() {
    effect(() => this.ctx.current.set(this.claim.data() ?? null));
    this.ctx.showAllInsights = () => this.showInsights.set(true);
    effect(() => {
      const id = this.claim.data()?.id;
      if (id) pushRecent(this.user().id, id); // for "Recently viewed" in search and on Home
    });
    // React keyed the page wrapper by the sub-path: a new tab or stage replays page-enter
    let shown: string | null = null;
    afterRenderEffect(() => {
      const el = this.page()?.nativeElement;
      const key = this.rest() || "brief";
      if (!el || key === shown) return;
      if (shown !== null) {
        el.classList.remove("page-enter");
        void el.offsetWidth;
        el.classList.add("page-enter");
      }
      shown = key;
    });
  }

  protected statusTone(s: string): VerdictTone {
    return STATUS_TONE[s] ?? "neutral";
  }

  protected go(k: string) {
    const base = this.base();
    void this.router.navigateByUrl(k === "brief" ? base : `${base}/${k}`);
  }

  protected async submit() {
    const c = this.claim.data();
    if (!c) return;
    this.submitting.set(true);
    try {
      await api.post(`/api/claims/${c.id}/submit`);
      this.refresh();
      toast(`${c.id} submitted for intake processing`);
    } catch (e) {
      toast(errText(e), "error");
    } finally {
      this.submitting.set(false);
    }
  }

  protected async remove({ reason }: ReasonSubmit) {
    const c = this.claim.data();
    if (!c) return;
    this.removing.set(true);
    this.removeError.set(null);
    try {
      await api.post(`/api/claims/${c.id}/remove`, { reason });
      this.showRemove.set(false);
      toast(`${c.id} removed. Restore it from Removed in the claims list.`);
      this.qc.removeQueries({ queryKey: ["claim", c.id] });
      void this.qc.invalidateQueries({ queryKey: ["claims"] });
      void this.qc.invalidateQueries({ queryKey: ["dashboard"] });
      void this.router.navigateByUrl("/workbench");
    } catch (e) {
      this.removeError.set(e);
    } finally {
      this.removing.set(false);
    }
  }

  protected async restore() {
    const id = this.id();
    this.restoring.set(true);
    try {
      await api.post(`/api/claims/${id}/restore`);
      toast(`${id} restored`);
      void this.qc.invalidateQueries({ queryKey: ["claims"] });
      void this.qc.invalidateQueries({ queryKey: ["dashboard"] });
      await this.qc.invalidateQueries({ queryKey: ["claim", id] });
    } catch (e) {
      toast(errText(e), "error");
    } finally {
      this.restoring.set(false);
    }
  }
}
