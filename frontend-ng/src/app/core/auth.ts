import { computed, inject, Injectable } from "@angular/core";
import { CanActivateFn, RedirectCommand, Router } from "@angular/router";
import { injectQuery, QueryClient } from "@tanstack/angular-query";
import { api, ApiError } from "../lib/api";
import type { User } from "../lib/types";

/* frontend/src/auth.tsx: the signed-in user is the ["me"] query (never stale, no retry). A 401 anywhere fires
 * "auth:expired" (lib/api.ts), which drops the user, so the next navigation goes to the login page. Signing in or out
 * drops every other cached query, since the demo users share one browser. */

async function fetchMe(): Promise<User | null> {
  try {
    return await api.get<User>("/api/auth/me");
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return null;
    throw e;
  }
}

@Injectable({ providedIn: "root" })
export class Auth {
  private readonly qc = inject(QueryClient);
  private readonly me = injectQuery(() => ({ queryKey: ["me"], queryFn: fetchMe, staleTime: Infinity, retry: false }));

  readonly user = computed<User | null>(() => this.me.data() ?? null);
  readonly loading = computed(() => this.me.isPending());

  constructor() {
    window.addEventListener("auth:expired", () => this.qc.setQueryData(["me"], null));
  }

  /** Permission check; reads the user signal, so templates and computeds that call it update on sign-in and out. */
  readonly can = (perm: string): boolean => !!this.user()?.perms.includes(perm);

  private dropOthers() {
    this.qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
  }

  async login(username: string, password: string): Promise<User> {
    const u = await api.post<User>("/api/auth/login", { username, password });
    this.dropOthers();
    this.qc.setQueryData(["me"], u);
    return u;
  }

  async logout(): Promise<void> {
    try {
      await api.post("/api/auth/logout");
    } finally {
      this.dropOthers();
      this.qc.setQueryData(["me"], null);
    }
  }

  /** The user once the ["me"] query has settled (null when signed out). */
  ready(): Promise<User | null> {
    return this.qc.fetchQuery({ queryKey: ["me"], queryFn: fetchMe, staleTime: Infinity, retry: false });
  }
}

/** The signed-in user; only call inside protected routes (React `useUser`). */
export function injectUser() {
  const auth = inject(Auth);
  return computed(() => {
    const u = auth.user();
    if (!u) throw new Error("Not signed in");
    return u;
  });
}

/** Where a signed-in user lands at "/" and after login: the Leadership Dashboard with `portfolio.view`, else the Workbench. */
export const landingPath = (can: (perm: string) => boolean) => (can("portfolio.view") ? "/leadership" : "/workbench");

/** Protected routes: signed out goes to /login?next=<where you were>, keeping the address (React <Protected>, whose
 * <Navigate replace> this matches: the protected address does not stay behind in the history). */
export const signedIn: CanActivateFn = async (_route, state) => {
  const auth = inject(Auth);
  const router = inject(Router);
  const user = auth.user() ?? (await auth.ready());
  return user ? true : new RedirectCommand(router.createUrlTree(["/login"], { queryParams: { next: state.url } }), { replaceUrl: true });
};
