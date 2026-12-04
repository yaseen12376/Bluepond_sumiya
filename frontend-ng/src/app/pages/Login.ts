import { Component, computed, effect, ElementRef, inject, signal, untracked, viewChild } from "@angular/core";
import { ActivatedRoute, Router } from "@angular/router";
import { injectQuery } from "@tanstack/angular-query";
import { LucideArrowRight, LucideEye, LucideEyeOff, LucideShieldCheck, LucideShieldUser } from "@lucide/angular";
import { Logo } from "../components/Logo";
import { ThemeToggle } from "../components/theme";
import { Auth } from "../core/auth";
import { api } from "../lib/api";
import type { DemoUser } from "../lib/types";
import { Button } from "../ui/button";
import { cx } from "../ui/cx";
import { Field } from "../ui/field";
import { Skeleton } from "../ui/motion";
import { ErrorBox } from "../ui/states";
import { Tooltip } from "../ui/tooltip";

/* frontend/src/pages/Login.tsx. Sign-in (v2): one card. The demo people are a row of avatars; a click fills the
 * username only (the password is always typed). The testing super admin, when the server has it on, gets its own row
 * with what it can do. */

function safeNext(n: string | null): string {
  return n && n.startsWith("/") && !n.startsWith("//") && !n.startsWith("/\\") && !n.startsWith("/login") ? n : "/";
}

const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => w[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

@Component({
  selector: "app-login",
  imports: [Logo, ThemeToggle, Button, Field, Skeleton, ErrorBox, Tooltip, LucideArrowRight, LucideEye, LucideEyeOff, LucideShieldCheck, LucideShieldUser],
  host: { class: "relative flex min-h-full flex-col items-center justify-center bg-canvas px-4 py-10" },
  template: `
    @if (!auth.user()) {
      <div class="absolute top-4 right-4"><button uiThemeToggle></button></div>
      <div class="w-full max-w-[400px]">
        <div class="mb-7 flex justify-center"><ui-logo tone="auto" animate live [size]="32" /></div>
        <div class="reveal rounded-2xl bg-surface p-6 shadow-[var(--shadow-raise)] sm:p-8">
          <h1 class="font-display text-[22px] leading-tight font-semibold text-fg">Sign in</h1>
          <p class="mt-1 text-[13.5px] text-fg-2">Property claim review and settlement</p>

          <div class="mt-6">
            <div class="mb-2.5 flex items-baseline justify-between gap-3">
              <span class="text-[12.5px] font-medium text-fg-2">Demo accounts</span>
              <span class="truncate text-[12px] text-fg-3" aria-live="polite">{{
                picked() ? picked()!.name + " · " + picked()!.role_label : "Pick one to fill the username"
              }}</span>
            </div>
            @if (demo.isPending()) {
              <div class="flex gap-2">
                @for (i of six; track i) {<div uiSkeleton class="size-9 rounded-full"></div>}
              </div>
            } @else if (people().length) {
              <div class="flex flex-wrap gap-1.5">
                @for (u of people(); track u.username; let i = $index) {
                  <span uiTooltip [tip]="u.name + ' · ' + u.role_label">
                    <button
                      type="button"
                      (click)="pick(u)"
                      [attr.aria-label]="'Use ' + u.name + ', ' + u.role_label"
                      [attr.aria-pressed]="username().trim() === u.username"
                      [style.--i]="i + 1"
                      [class]="personCls(username().trim() === u.username)"
                    >
                      {{ initials(u.name) }}
                    </button>
                  </span>
                }
              </div>
            } @else {
              <p class="text-[13px] text-fg-3">No demo accounts found. Run the seed script first.</p>
            }
            @if (sup(); as s) {
              <button
                type="button"
                (click)="pick(s)"
                [attr.aria-pressed]="username().trim() === s.username"
                [style.--i]="people().length + 1"
                [class]="supCls(username().trim() === s.username)"
              >
                <span class="grid size-8 shrink-0 place-items-center rounded-lg bg-warn-soft text-warn"
                  ><svg lucideShieldUser class="size-4" aria-hidden="true"></svg
                ></span>
                <span class="min-w-0 flex-1">
                  <span class="flex items-center gap-2 text-[13px] font-medium text-fg">
                    Super admin
                    <span class="rounded bg-warn-soft px-1.5 text-[10.5px] leading-4 font-semibold tracking-wide text-warn uppercase">Testing</span>
                  </span>
                  <span class="block truncate text-[12px] text-fg-3">Can do everything, even delete claims</span>
                </span>
              </button>
            }
          </div>

          <form (submit)="$event.preventDefault(); submit()" class="mt-6 space-y-4">
            <ui-field label="Username">
              <input
                class="input"
                autocomplete="username"
                [value]="username()"
                (input)="username.set($any($event.target).value)"
                placeholder="e.g. examiner"
              />
            </ui-field>
            <ui-field label="Password">
              <div class="relative">
                <input
                  #pw
                  aria-label="Password"
                  class="input pr-10"
                  [type]="show() ? 'text' : 'password'"
                  autocomplete="current-password"
                  [value]="password()"
                  (input)="password.set($any($event.target).value)"
                />
                <button
                  type="button"
                  (click)="show.set(!show())"
                  [attr.aria-label]="show() ? 'Hide password' : 'Show password'"
                  class="absolute inset-y-0 right-0 grid w-10 place-items-center text-fg-3 hover:text-fg"
                >
                  @if (show()) {
                    <svg lucideEyeOff class="size-4"></svg>
                  } @else {
                    <svg lucideEye class="size-4"></svg>
                  }
                </button>
              </div>
            </ui-field>
            @if (err()) {<ui-error-box [error]="err()" />}
            <button uiButton type="submit" size="lg" class="w-full" [loading]="busy()" [disabled]="!username().trim() || !password()">
              Sign in <svg lucideArrowRight class="size-4"></svg>
            </button>
          </form>
        </div>
        <p class="mt-5 flex items-center justify-center gap-1.5 text-center text-[12px] text-fg-3">
          <svg lucideShieldCheck class="size-3.5 shrink-0 text-ok" aria-hidden="true"></svg> Models run on this machine. Claim files never leave it.
        </p>
      </div>
    }
  `,
})
export class Login {
  protected readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly next = safeNext(inject(ActivatedRoute).snapshot.queryParamMap.get("next"));
  protected readonly initials = initials;
  protected readonly six = [0, 1, 2, 3, 4, 5];
  protected readonly username = signal("");
  protected readonly password = signal("");
  protected readonly show = signal(false);
  protected readonly busy = signal(false);
  protected readonly err = signal<unknown>(null);
  private readonly pw = viewChild<ElementRef<HTMLInputElement>>("pw");
  protected readonly demo = injectQuery(() => ({
    queryKey: ["demo-users"],
    queryFn: () => api.get<DemoUser[]>("/api/auth/demo-users"),
    staleTime: Infinity,
    retry: false,
  }));
  protected readonly people = computed(() => (this.demo.data() ?? []).filter((u) => u.role !== "super_admin"));
  protected readonly sup = computed(() => (this.demo.data() ?? []).find((u) => u.role === "super_admin"));
  protected readonly picked = computed(() => this.demo.data()?.find((u) => u.username === this.username().trim()));

  constructor() {
    // signed in already (or in another tab): go where the sign-in was asked from (React <Navigate to={next} replace>)
    effect(() => {
      if (this.auth.user()) untracked(() => void this.router.navigateByUrl(this.next, { replaceUrl: true }));
    });
  }

  protected pick(u: DemoUser) {
    this.username.set(u.username);
    this.err.set(null);
    this.pw()?.nativeElement.focus();
  }

  protected async submit() {
    if (!this.username().trim() || !this.password()) return;
    this.busy.set(true);
    this.err.set(null);
    try {
      await this.auth.login(this.username().trim(), this.password());
      void this.router.navigateByUrl(this.next, { replaceUrl: true });
    } catch (e2) {
      this.err.set(e2);
      this.busy.set(false);
    }
  }

  protected personCls(on: boolean) {
    return cx(
      "reveal press grid size-9 place-items-center rounded-full text-[11.5px] font-semibold transition-[box-shadow,background-color,color] duration-200",
      "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
      on ? "bg-accent-solid text-on-accent shadow-[0_0_0_3px_var(--acs)]" : "bg-surface-3 text-fg-2 ring-1 ring-line ring-inset hover:bg-accent-soft hover:text-accent",
    );
  }

  protected supCls(on: boolean) {
    return cx(
      "reveal press mt-3 flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left ring-1 ring-inset transition-colors",
      "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
      on ? "bg-warn-soft ring-warn/40" : "ring-line hover:bg-surface-2",
    );
  }
}
