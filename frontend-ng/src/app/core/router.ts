import { computed, inject, type Signal } from "@angular/core";
import { toSignal } from "@angular/core/rxjs-interop";
import { NavigationEnd, Router, type UrlTree } from "@angular/router";
import { filter, map } from "rxjs";

/* React Router's useLocation as signals. */

/** The current URL (path, query and hash), updated after each navigation. */
export function injectUrl(): Signal<string> {
  const router = inject(Router);
  return toSignal(
    router.events.pipe(
      filter((e) => e instanceof NavigationEnd),
      map(() => router.url),
    ),
    { initialValue: router.url },
  );
}

/** The current path (React `useLocation().pathname`), decoded the way the browser shows it. */
export function injectPath(): Signal<string> {
  const url = injectUrl();
  return computed(() => url().split(/[?#]/)[0]);
}

/** React Router's `<Link to="/x?y=1">` takes a URL with a query string; Angular's `routerLink` given a string would
 * encode the "?" into the path. This returns a cached `(to) => UrlTree` for `[routerLink]="link(to)"`: the same tree
 * object for the same string, so the link isn't rebuilt on every change detection. */
export function injectLinkTree(): (to: string) => UrlTree {
  const router = inject(Router);
  const cache = new Map<string, UrlTree>();
  return (to: string) => {
    let t = cache.get(to);
    if (!t) cache.set(to, (t = router.parseUrl(to)));
    return t;
  };
}

/** The current query string with its "?" (React `useLocation().search`), or "". */
export function injectSearch(): Signal<string> {
  const url = injectUrl();
  return computed(() => {
    const q = url().split("#")[0].indexOf("?");
    return q < 0 ? "" : url().split("#")[0].slice(q);
  });
}
