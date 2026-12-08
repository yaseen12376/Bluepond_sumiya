import { Component, computed, inject } from "@angular/core";
import { toSignal } from "@angular/core/rxjs-interop";
import { NavigationEnd, Router, RouterOutlet } from "@angular/router";
import { filter, map } from "rxjs";
import { Auth } from "../core/auth";
import { CasIcon } from "./icons";
import { CasLens, Lens } from "./lens";
import { CasToasts } from "./ui";

/* The prototype's frame: the navy sidebar (brand, the four pages, "Signed in as") and the workspace, with the Lens and
 * the toasts over it. The sidebar's role box shows the signed-in person's role (the file's Leadership / Adjuster) and
 * name; Sign out is the one thing kept beyond the file (the user's choice, 8 Dec 2026). */

const NAV = [
  { k: "leadership", label: "Leadership Dashboard", icon: "dashboard", perm: "portfolio.view" },
  { k: "workbench", label: "Claims Workbench", icon: "workbench", perm: "claim.view" },
  { k: "reports", label: "Reports", icon: "reports", perm: "claim.view" },
  { k: "audit", label: "Audit Trail", icon: "audit", perm: "audit.view" },
] as const;

@Component({
  selector: "cas-shell",
  imports: [RouterOutlet, CasIcon, CasLens, CasToasts],
  template: `
    <div class="app">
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
    this.lens.close();
    void this.router.navigateByUrl(`/${k}`).then(() => scrollTo(0, 0));
  }

  protected async signOut() {
    await this.auth.logout();
    void this.router.navigateByUrl("/login");
  }
}
