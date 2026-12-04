import type { ViewTransitionInfo } from "@angular/router";

/* Route changes cross-fade like React's <ViewTransition key={section} enter="page-in" exit="page-out" default="none">
 * (frontend/src/components/Layout.tsx): only when the section changes. A claim's own tabs share one section, so moving
 * between them does not animate the page. The keyframes are index.css's (::view-transition-old(.page-out) and
 * ::view-transition-new(.page-in)); the shell's page wrapper (`#page`) carries the names. The old page is captured as
 * "page-old" with the exit class and the new one as "page-new" with the enter class, so the two are not paired into a
 * morph (React gives the exiting and entering instances different names too). */

const section = (url: string) => {
  const path = url.split(/[?#]/)[0];
  return path.startsWith("/claims/") ? path.split("/").slice(0, 3).join("/") : path;
};

function name(el: HTMLElement | null, n: string, cls: string) {
  if (!el) return;
  el.style.setProperty("view-transition-name", n);
  el.style.setProperty("view-transition-class", cls);
}

export function pageTransition({ transition, from, to }: ViewTransitionInfo) {
  if (section(`/${pathOf(from)}`) === section(`/${pathOf(to)}`)) {
    transition.skipTransition();
    return;
  }
  const page = () => document.getElementById("page");
  name(page(), "page-old", "page-out");
  transition.updateCallbackDone.then(() => name(page(), "page-new", "page-in")).catch(() => {});
  const clear = () => {
    const el = page();
    el?.style.removeProperty("view-transition-name");
    el?.style.removeProperty("view-transition-class");
  };
  transition.finished.then(clear, clear);
}

/** The full path of a router state: from its root down the primary children (ViewTransitionInfo gives the root). */
function pathOf(snap: ViewTransitionInfo["from"]): string {
  const parts: string[] = [];
  for (let s: ViewTransitionInfo["from"] | null = snap.root; s; s = s.firstChild) parts.push(...s.url.map((u) => u.path));
  return parts.filter(Boolean).join("/");
}
