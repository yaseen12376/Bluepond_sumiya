import { Component, computed, inject, signal } from "@angular/core";
import { toSignal } from "@angular/core/rxjs-interop";
import { NavigationEnd, Router, RouterOutlet } from "@angular/router";
import { filter, map } from "rxjs";
import { Auth } from "../core/auth";
import { CasIcon } from "./icons";
import { CasLens, Lens } from "./lens";
import { CasToasts } from "./ui";

/* The prototype's frame: the navy sidebar (brand, the four pages, "Signed in as") and the workspace, with the Lens and
 * the toasts over it. The sidebar's role box shows the signed-in person's role (the file's Leadership / Adjuster) and
 * name; Sign out is the one thing kept beyond the file (the user's choice, 8 Dec 2026).
 * On a phone (700px and below, user 8 Dec: "make the UI more UX friendly for mobile users") the sidebar gives way to a
 * slim top bar (brand + the account button: role, name, Sign out) and a bottom tab bar with the same pages; styles.css
 * shows one set or the other, so desktop is unchanged. */

const NAV = [
  { k: "leadership", label: "Leadership Dashboard", short: "Dashboard", icon: "dashboard", perm: "portfolio.view" },
  { k: "workbench", label: "Claims Workbench", short: "Workbench", icon: "workbench", perm: "claim.view" },
  { k: "reports", label: "Reports", short: "Reports", icon: "reports", perm: "claim.view" },
  { k: "audit", label: "Audit Trail", short: "Audit Trail", icon: "audit", perm: "audit.view" },
] as const;

@Component({
  selector: "cas-shell",
  imports: [RouterOutlet, CasIcon, CasLens, CasToasts],
  host: { "(document:keydown.escape)": "me.set(false)" },
  template: `
    <div class="app">
      <header class="mtop">
        <span class="mbrand">
          <svg width="22" height="25" viewBox="0 0 30 34" aria-hidden="true">
            <path d="M15 1 28 6v10c0 8-6 14-13 17C8 30 2 24 2 16V6z" fill="#3b82f6" />
            <path d="M15 6 23 9v7c0 5-4 9-8 11-4-2-8-6-8-11V9z" fill="#93c5fd" />
            <path d="m10 16 4 4 6-7" stroke="#1e3a8a" stroke-width="2.4" fill="none" /></svg
          >Claim Audit System
        </span>
        <button class="mme" type="button" aria-label="Account" [attr.aria-expanded]="me()" (click)="me.set(!me())">{{ initials() }}</button>
      </header>
      @if (me()) {
        <div class="msheet-bg" (click)="me.set(false)"></div>
        <div class="msheet" role="dialog" aria-label="Account">
          <small>Signed in as</small>
          <b>{{ user()?.role_label }}</b>
          <div>{{ user()?.name }}{{ user()?.title ? " · " + user()?.title : "" }}</div>
          <button class="btn o" type="button" (click)="signOut()">Sign out</button>
        </div>
      }
      <aside class="side">
        <div class="brand">
          <svg width="30" height="34" viewBox="0 0 30 34" aria-hidden="true">
            <path d="M15 1 28 6v10c0 8-6 14-13 17C8 30 2 24 2 16V6z" fill="#3b82f6" />
            <path d="M15 6 23 9v7c0 5-4 9-8 11-4-2-8-6-8-11V9z" fill="#93c5fd" />
            <path d="m10 16 4 4 6-7" stroke="#1e3a8a" stroke-width="2.4" fill="none" /></svg
          >Claim Audit<br />System
        </div>
        <div id="nav">
          @for (it of items(); track it.k) {
            <button class="nav" type="button" [class.on]="cur() === it.k" (click)="go(it.k)"><cas-i [n]="it.icon" />{{ it.label }}</button>
          }
        </div>
        <div class="role">
          Signed in as<select id="role" aria-label="Role"><option>{{ user()?.role_label }}</option></select>
          <div style="margin-top:6px">{{ user()?.name }}{{ user()?.title ? " · " + user()?.title : "" }}</div>
          <button type="button" (click)="signOut()" style="border:0;background:none;padding:0;margin-top:6px;color:#d9d6ff;font-size:12px;text-decoration:underline">Sign out</button>
        </div>
      </aside>
      <main id="main"><router-outlet /></main>
    </div>
    <nav class="mtabs" aria-label="Pages">
      @for (it of items(); track it.k) {
        <button type="button" [class.on]="cur() === it.k" [attr.aria-current]="cur() === it.k ? 'page' : null" (click)="go(it.k)">
          <cas-i [n]="it.icon" /><span>{{ it.short }}</span>
        </button>
      }
    </nav>
    <cas-lens />
    <cas-toasts />
  `,
})
export class CasShell {
  private readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly lens = inject(Lens);
  protected readonly user = this.auth.user;
  protected readonly items = computed(() => NAV.filter((n) => this.auth.can(n.perm)));
  /** the phone's account sheet */
  protected readonly me = signal(false);
  protected readonly initials = computed(() =>
    (this.user()?.name ?? "")
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((w) => w[0]!.toUpperCase())
      .join(""),
  );
  private readonly url = toSignal(
    this.router.events.pipe(
      filter((e) => e instanceof NavigationEnd),
      map(() => this.router.url),
    ),
    { initialValue: this.router.url },
  );
  /** the file's cur: a claim counts as the Workbench */
  protected readonly cur = computed(() => {
    const seg = this.url().split(/[/?#]/)[1] ?? "";
    return seg === "claims" ? "workbench" : seg;
  });

  protected go(k: string) {
    this.me.set(false);
    this.lens.close();
    void this.router.navigateByUrl(`/${k}`).then(() => scrollTo(0, 0));
  }

  protected async signOut() {
    this.me.set(false);
    await this.auth.logout();
    void this.router.navigateByUrl("/login");
  }
}
