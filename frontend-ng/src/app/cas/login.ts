import { Component, effect, inject, signal, untracked } from "@angular/core";
import { ActivatedRoute, Router } from "@angular/router";
import { Auth } from "../core/auth";
import { errText } from "./ui";

/* Sign-in (kept beyond the file: the app needs it). Drawn with the file's own parts only: its sidebar colours and brand,
 * a card, its .inp fields and its primary button. The password is typed by the person; nothing is prefilled. */

/** Only a same-site path is followed after sign-in. */
const safeNext = (v: string | null) => (v && v.startsWith("/") && !v.startsWith("//") && !v.startsWith("/login") ? v : "/");

@Component({
  selector: "cas-login",
  template: `
    <div style="min-height:100vh;display:grid;place-items:center;padding:20px;background:linear-gradient(180deg,var(--side),#251a86 70%,#3a2bb0)">
      <form class="card" style="width:min(400px,100%);padding:26px 30px;box-shadow:0 30px 80px rgba(20,18,58,.3)" (submit)="$event.preventDefault(); submit(u.value, p.value)">
        <div class="brand" style="color:var(--ink);border-bottom:1px solid var(--line);padding:0 0 16px;margin-bottom:18px">
          <svg width="30" height="34" viewBox="0 0 30 34" aria-hidden="true">
            <path d="M15 1 28 6v10c0 8-6 14-13 17C8 30 2 24 2 16V6z" fill="#3b82f6" />
            <path d="M15 6 23 9v7c0 5-4 9-8 11-4-2-8-6-8-11V9z" fill="#93c5fd" />
            <path d="m10 16 4 4 6-7" stroke="#1e3a8a" stroke-width="2.4" fill="none" /></svg
          >Claim Audit<br />System
        </div>
        <label style="font-weight:600" for="lu">Username</label>
        <input #u id="lu" class="inp" autocomplete="username" style="margin:6px 0 14px" />
        <label style="font-weight:600" for="lp">Password</label>
        <input #p id="lp" class="inp" type="password" autocomplete="current-password" style="margin-top:6px" />
        <div id="merr" style="color:var(--red);font-size:13px;min-height:18px;margin:8px 0 6px">{{ err() }}</div>
        <button class="btn" type="submit" style="width:100%;justify-content:center" [disabled]="busy()">Sign in</button>
      </form>
    </div>
  `,
})
export class CasLogin {
  private readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly next = safeNext(inject(ActivatedRoute).snapshot.queryParamMap.get("next"));
  protected readonly busy = signal(false);
  protected readonly err = signal("");

  constructor() {
    effect(() => {
      if (this.auth.user()) untracked(() => void this.router.navigateByUrl(this.next, { replaceUrl: true }));
    });
  }

  protected async submit(username: string, password: string) {
    if (!username.trim() || !password) {
      this.err.set("Enter your username and password.");
      return;
    }
    this.busy.set(true);
    this.err.set("");
    try {
      await this.auth.login(username.trim(), password);
      void this.router.navigateByUrl(this.next, { replaceUrl: true });
    } catch (e) {
      this.err.set(errText(e));
      this.busy.set(false);
    }
  }
}
