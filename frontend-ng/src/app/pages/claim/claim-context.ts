import { computed, inject, Injectable, signal, type Signal } from "@angular/core";
import type { ClaimDetail } from "../../lib/types";

/* React ClaimLayout's outlet context ({ claim, showAllInsights }, frontend/src/pages/claim/ClaimLayout.tsx). ClaimLayout
 * provides one per claim (`providers: [ClaimContext, Evidence]`) and sets `current` once the claim has loaded; its child
 * routes render only after that, so for them the claim is always there. */
@Injectable()
export class ClaimContext {
  readonly current = signal<ClaimDetail | null>(null);
  /** Opens the drawer with every open item (the Brief shows the top few). ClaimLayout sets it. */
  showAllInsights: () => void = () => {};
}

/** React useClaim(): the claim ClaimLayout loaded, as a signal. Call it in a field initializer of a page under it. */
export function injectClaim(): Signal<ClaimDetail> {
  const ctx = inject(ClaimContext);
  return computed(() => {
    const c = ctx.current();
    if (!c) throw new Error("injectClaim() is only for pages under ClaimLayout, which render once the claim has loaded");
    return c;
  });
}

/** React useShowAllInsights(). */
export function injectShowAllInsights(): () => void {
  const ctx = inject(ClaimContext);
  return () => ctx.showAllInsights();
}
