import { Component, computed, inject, signal } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { injectQuery } from "@tanstack/angular-query";
import { LucideCpu, LucideSearch, LucideShieldCheck, LucideTrash, LucideX } from "@lucide/angular";
import { Auth } from "../core/auth";
import { injectSearch } from "../core/router";
import { api } from "../lib/api";
import { ago, dateTime } from "../lib/format";
import type { ClaimCard, DemoUser, RemovedClaimT } from "../lib/types";
import { DeleteClaimModal } from "../components/DeleteClaim";
import { aiStatus, GpuDetails, injectHealth } from "../components/GpuPanel";
import { StandardsPanel } from "../components/StandardsPanel";
import { Button } from "../ui/button";
import { Avatar } from "../ui/confidence";
import { Figure, Figures } from "../ui/figures";
import { Skeleton } from "../ui/motion";
import { Verdict } from "../ui/pill";
import { Slot } from "../ui/slot";
import { Empty, ErrorBox, Notice } from "../ui/states";
import { Card, KV, PageHeader } from "../ui/surfaces";
import { Tabs, type TabDef } from "../ui/tabs";

/* frontend/src/pages/Admin.tsx
 * Admin: who can sign in, this machine's local AI (the GPU guard in full, the models, the rule set) and, for the testing
 * super admin only, permanent deletion. Read-only apart from the GPU guard's Close and the deletion. */

type TabKey = "users" | "system" | "standards" | "danger";

const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");

const range = (n: number) => Array.from({ length: n }, (_, i) => i);

/* ---------- users ---------- */

@Component({
  selector: "app-admin-users",
  imports: [Card, Notice, ErrorBox, Skeleton, Avatar, Verdict],
  host: { class: "block space-y-4" },
  template: `
    @if (sup()) {
      <ui-notice tone="warn">
        <b class="font-semibold">The testing super admin is on.</b> It can do everything, delete claims included, and signs in from anywhere,
        the tunnel too. Before you share the link, set <code class="font-mono text-[12px]">SUPERADMIN=off</code> in
        <code class="font-mono text-[12px]">backend/.env</code> and restart the server.
      </ui-notice>
    }
    <section uiCard title="People who can sign in" subtitle="Read-only in this build: the accounts are seeded from backend/.env. Passwords are never shown." flush>
      @if (users.isPending()) {
        <div class="space-y-2 p-5">
          @for (i of skeletons; track i) {
            <div uiSkeleton class="h-10"></div>
          }
        </div>
      } @else if (users.error()) {
        <div class="p-5"><ui-error-box [error]="users.error()" /></div>
      } @else {
        <div class="overflow-x-auto">
          <table class="tbl [&_td]:align-middle">
            <thead>
              <tr>
                <th>Name</th>
                <th class="max-sm:hidden">Username</th>
                <th>Role</th>
                <th class="max-md:hidden">Title</th>
              </tr>
            </thead>
            <tbody>
              @for (u of list(); track u.username; let i = $index) {
                <tr class="reveal" [style.--i]="i < 8 ? i : 8">
                  <td>
                    <span class="flex items-center gap-2.5">
                      <ui-avatar [initials]="initials(u.name)" class="size-7 shrink-0 text-[11px]" />
                      <span class="min-w-0">
                        <span class="block font-medium text-fg">{{ u.name }}</span>
                        <!-- phones drop the Username column, so it sits under the name -->
                        <span class="block font-mono text-[11.5px] text-fg-3 sm:hidden">{{ u.username }}</span>
                      </span>
                    </span>
                  </td>
                  <td class="font-mono text-[12.5px] text-fg-2 max-sm:hidden">{{ u.username }}</td>
                  <td>
                    <span class="inline-flex flex-wrap items-center gap-2 text-fg-2">
                      {{ u.role_label }}
                      @if (u.role === "super_admin") {<span uiVerdict tone="warn">Testing only</span>}
                    </span>
                  </td>
                  <td class="text-fg-2 max-md:hidden">{{ u.title ?? "—" }}</td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      }
    </section>
  `,
})
export class AdminUsers {
  protected readonly users = injectQuery(() => ({
    queryKey: ["demo-users"],
    queryFn: () => api.get<DemoUser[]>("/api/auth/demo-users"),
    staleTime: 60_000,
  }));
  protected readonly list = computed(() => this.users.data() ?? []);
  protected readonly sup = computed(() => this.list().some((u) => u.role === "super_admin"));
  protected readonly skeletons = range(5);
  protected readonly initials = initials;
}

/* ---------- system ---------- */

const TONE_TEXT = { off: "text-danger", paused: "text-warn", wait: "text-warn", slow: "text-warn", busy: "text-accent", ready: "text-fg" } as const;
const RULE_TITLE =
  "Money is calculated in exact decimals, never floating point.\n" +
  "Each calculation stores this version, its inputs and every step.\n" +
  "Potential leakage counts only after a reviewer confirms it.";

@Component({
  selector: "app-admin-system",
  imports: [Card, ErrorBox, Skeleton, Slot, Figures, Figure, KV, GpuDetails, LucideCpu],
  host: { class: "contents" },
  template: `
    @if (health.isPending()) {
      <div class="space-y-4" aria-busy="true">
        <div uiSkeleton class="h-[92px] rounded-xl"></div>
        <div class="grid gap-4 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          <div uiSkeleton class="h-72 rounded-xl"></div>
          <div uiSkeleton class="h-72 rounded-xl"></div>
        </div>
      </div>
    } @else if (sys(); as s) {
      <div class="space-y-4">
        <div uiFigures>
          <div uiFigure [i]="0" label="Local AI" [sub]="s.aiSub" [attr.title]="s.aiTitle">
            <span slot="value" [class]="s.tone">{{ s.word }}</span>
          </div>
          <div uiFigure [i]="1" label="GPU memory in use" [sub]="s.h.gpu?.hint ?? 'Models are kept whole on the GPU when they fit'">
            <ng-container slot="value">
              @if (s.card; as card) {
                {{ fmt(card.used_mb) }}<span class="cents"> of {{ fmt(card.total_mb) }} MB</span>
              } @else {
                <span class="text-fg-3">No reading</span>
              }
            </ng-container>
          </div>
          <div
            uiFigure
            [i]="2"
            id="sys-jobs"
            label="AI steps running"
            [value]="s.h.jobs?.running ?? 0"
            [sub]="s.h.jobs?.paused ? 'The job runner is off (RUN_JOBS=off)' : 'One GPU step at a time on this machine'"
          ></div>
          <div uiFigure [i]="3" label="Rule set" value="RS-DEMO-1" sub="Demo methodology, pending carrier approval" [attr.title]="ruleTitle"></div>
        </div>
        <div class="grid gap-4 *:min-w-0 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          <section uiCard title="GPU and memory" subtitle="AI steps wait for free memory rather than spill onto the CPU">
            <svg slot="icon" lucideCpu class="size-4"></svg>
            <ui-gpu-details [health]="s.h" />
          </section>
          <section uiCard title="Models" subtitle="Set in backend/.env; every model runs on this machine">
            <dl class="divide-y divide-line">
              <div uiKv label="Document extraction"><span class="font-mono text-[12.5px] font-medium">{{ s.h.models.extract }}</span></div>
              <div uiKv label="Classification"><span class="font-mono text-[12.5px] font-medium">{{ s.h.models.fast }}</span></div>
              <div uiKv label="Photo analysis"><span class="font-mono text-[12.5px] font-medium">{{ s.h.models.photo }}</span></div>
              <div uiKv label="Second opinion">
                <span class="inline-flex items-center gap-2">
                  <span class="font-mono text-[12.5px] font-medium">{{ s.h.models.second }}</span>
                  <span [class]="s.h.models.second_opinion ? 'text-xs font-normal text-ok' : 'text-xs font-normal text-fg-3'">{{ s.h.models.second_opinion ? "on" : "off" }}</span>
                </span>
              </div>
            </dl>
            @if (s.installed.length > 0) {
              <div class="mt-3 border-t border-line pt-3">
                <div class="mb-1.5 text-xs font-medium text-fg-3">Installed in Ollama</div>
                <div class="flex flex-wrap gap-1.5">
                  @for (m of s.installed; track m) {
                    <span class="chip font-mono">{{ m }}</span>
                  }
                </div>
              </div>
            }
          </section>
        </div>
      </div>
    } @else {
      <ui-error-box [error]="health.error()" />
    }
  `,
})
export class AdminSystem {
  protected readonly health = injectHealth();
  protected readonly ruleTitle = RULE_TITLE;
  protected readonly sys = computed(() => {
    const h = this.health.data();
    if (!h) return null;
    const st = aiStatus(h);
    const installed = h.ollama.models ?? [];
    return {
      h,
      installed,
      card: h.gpu?.card,
      tone: TONE_TEXT[st.tone],
      word: st.label.startsWith("AI ") ? st.label.charAt(3).toUpperCase() + st.label.slice(4) : st.label,
      aiSub: h.ollama.ok ? `${installed.length} model${installed.length === 1 ? "" : "s"} installed in Ollama` : (st.title ?? null),
      aiTitle: st.detail ?? st.title ?? null,
    };
  });
  protected fmt(n: number) {
    return Math.round(n).toLocaleString();
  }
}

/* ---------- danger zone (the testing super admin) ---------- */

type Row = ClaimCard & { removed_at?: string };

@Component({
  selector: "app-admin-danger",
  imports: [RouterLink, Button, Card, Empty, ErrorBox, Notice, Skeleton, Slot, Verdict, DeleteClaimModal, LucideSearch, LucideTrash, LucideX],
  host: { class: "block space-y-4" },
  template: `
    <!-- the dialog's hidden host first: at the end it would give the claims table an extra space-y-4 gap -->
    <ui-delete-claim-modal [claimId]="target() ?? ''" [open]="!!target()" (close)="target.set(null)" />
    <ui-notice tone="danger">
      Deleting erases a claim's documents, page images, AI results, findings, calculations and payments from this machine, and can't be undone.
      The audit trail keeps its history and a record of the deletion; the claim number is never reused. To hide a claim but keep it, use
      <b>Remove claim</b> in its actions menu.
    </ui-notice>
    <section
      uiCard
      title="Delete a claim permanently"
      [subtitle]="loading() ? 'Loading the claims' : rows().length + ' claim' + (rows().length === 1 ? '' : 's') + ', removed ones first'"
      flush
    >
      <div slot="actions" class="relative">
        <svg lucideSearch class="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-fg-3" aria-hidden="true"></svg>
        <input class="input !w-56 !py-1.5 pr-7 pl-8" placeholder="Find a claim" [value]="q()" (input)="q.set($any($event.target).value)" aria-label="Find a claim" />
        @if (q()) {
          <button type="button" aria-label="Clear" (click)="q.set('')" class="absolute top-1/2 right-2 -translate-y-1/2 rounded text-fg-3 hover:text-fg">
            <svg lucideX class="size-3.5"></svg>
          </button>
        }
      </div>
      @if (loading()) {
        <div class="space-y-2 p-5">
          @for (i of skeletons; track i) {
            <div uiSkeleton class="h-10"></div>
          }
        </div>
      } @else if (all.error() || removed.error()) {
        <div class="p-5"><ui-error-box [error]="all.error() ?? removed.error()" /></div>
      } @else if (!shown().length) {
        <ui-empty [title]="rows().length ? 'No claim matches' : 'No claims'">
          @if (rows().length) {Try another claim number or name.}
        </ui-empty>
      } @else {
        <div class="overflow-x-auto">
          <table class="tbl tbl-hover [&_td]:align-middle">
            <thead>
              <tr>
                <th>Claim</th>
                <th class="max-sm:hidden">Status</th>
                <th class="text-right max-sm:hidden">Documents</th>
                <th class="max-sm:hidden">Updated</th>
                <th><span class="sr-only">Delete</span></th>
              </tr>
            </thead>
            <tbody>
              @for (c of shown(); track c.id) {
                <tr>
                  <td>
                    @if (c.removed_at) {
                      <span class="mono-id text-[13px] font-semibold text-fg">{{ c.id }}</span>
                    } @else {
                      <a [routerLink]="['/claims', c.id]" class="link mono-id text-[13px]">{{ c.id }}</a>
                    }
                    <div class="max-w-[18rem] truncate text-xs text-fg-3">{{ c.insured_name ?? "Insured not recorded" }}</div>
                    <!-- phones fold the Status column in here, so the Delete button fits -->
                    <div class="text-xs font-medium text-fg-2 sm:hidden">{{ c.removed_at ? "Removed " + ago(c.removed_at) : c.status_label }}</div>
                  </td>
                  <td class="max-sm:hidden">
                    @if (c.removed_at) {
                      <span uiVerdict tone="neutral" [attr.title]="'Removed ' + dateTime(c.removed_at)">Removed {{ ago(c.removed_at) }}</span>
                    } @else {
                      <span class="text-fg-2">{{ c.status_label }}</span>
                    }
                  </td>
                  <td class="text-right tabular max-sm:hidden">{{ c.documents }}</td>
                  <td class="text-xs whitespace-nowrap text-fg-3 max-sm:hidden" [attr.title]="dateTime(c.updated_at)">{{ ago(c.updated_at) }}</td>
                  <td class="text-right">
                    <button uiButton size="sm" variant="danger" (click)="target.set(c.id)" [attr.aria-label]="'Delete ' + c.id + ' permanently'">
                      <svg lucideTrash class="size-3.5" aria-hidden="true"></svg> Delete<span class="max-sm:hidden"> permanently</span>
                    </button>
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      }
    </section>
  `,
})
export class AdminDanger {
  protected readonly all = injectQuery(() => ({ queryKey: ["claims", "list"], queryFn: () => api.get<ClaimCard[]>("/api/claims") }));
  protected readonly removed = injectQuery(() => ({ queryKey: ["claims", "removed"], queryFn: () => api.get<RemovedClaimT[]>("/api/claims/removed") }));
  protected readonly q = signal("");
  protected readonly target = signal<string | null>(null);
  protected readonly rows = computed<Row[]>(() => [...(this.removed.data() ?? []), ...(this.all.data() ?? [])]);
  protected readonly shown = computed(() => {
    const term = this.q().trim().toLowerCase();
    const rows = this.rows();
    return term ? rows.filter((c) => c.id.toLowerCase().includes(term) || (c.insured_name ?? "").toLowerCase().includes(term)) : rows;
  });
  protected readonly loading = computed(() => this.all.isPending() || this.removed.isPending());
  protected readonly skeletons = range(4);
  protected readonly ago = ago;
  protected readonly dateTime = dateTime;
}

/* ---------- page ---------- */

@Component({
  selector: "app-admin",
  imports: [PageHeader, Tabs, Empty, Slot, AdminUsers, AdminSystem, AdminDanger, StandardsPanel, LucideShieldCheck],
  host: { class: "contents" },
  template: `
    @if (!auth.can("admin.manage")) {
      <div class="card">
        <ui-empty title="Administrators only">
          <svg slot="icon" lucideShieldCheck class="size-6"></svg>
          Admin shows who can sign in and this machine's local AI. Ask an administrator if you need something changed.
        </ui-empty>
      </div>
    } @else {
      <div class="space-y-5">
        <ui-page-header title="Admin" sub="Who can sign in, this machine's local AI, and the rule set." />
        <div uiTabs [tabs]="tabs()" [value]="tab()" (valueChange)="setTab($any($event))" variant="underline"></div>
        @for (t of [tab()]; track t) {
          <div class="anim-fade">
            @switch (t) {
              @case ("users") {<app-admin-users />}
              @case ("system") {<app-admin-system />}
              @case ("standards") {<app-standards-panel />}
              @case ("danger") {
                @if (purge()) {<app-admin-danger />}
              }
            }
          </div>
        }
      </div>
    }
  `,
})
export class Admin {
  protected readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly search = injectSearch();
  protected readonly purge = computed(() => this.auth.can("claim.purge"));
  protected readonly tabs = computed<TabDef<TabKey>[]>(() => [
    { key: "users", label: "Users" },
    { key: "system", label: "System" },
    { key: "standards", label: "Standards" },
    ...(this.purge() ? [{ key: "danger" as const, label: "Danger zone", title: "Permanent deletion, for the testing super admin" }] : []),
  ]);
  protected readonly tab = computed<TabKey>(() => {
    const raw = new URLSearchParams(this.search()).get("tab");
    return this.tabs().find((t) => t.key === raw)?.key ?? "users";
  });

  protected setTab(k: TabKey) {
    void this.router.navigate([], { queryParams: { tab: k }, queryParamsHandling: "merge", replaceUrl: true });
  }
}
