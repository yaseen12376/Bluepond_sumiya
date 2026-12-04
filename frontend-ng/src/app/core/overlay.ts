import { Injector, TemplateRef, ViewContainerRef } from "@angular/core";
import {
  createFlexibleConnectedPositionStrategy,
  createGlobalPositionStrategy,
  createNoopScrollStrategy,
  createOverlayRef,
  createRepositionScrollStrategy,
  type ConnectedPosition,
  type OverlayRef,
} from "@angular/cdk/overlay";
import { TemplatePortal } from "@angular/cdk/portal";

/* Floating layers on the Angular CDK Overlay. They replace React's portals on <body> and its `useAnchored` placement
 * (frontend/src/components/ui.tsx). Every layer lives in the CDK overlay container, outside any card's stacking context
 * or overflow (27 Nov: `reveal` and `page-enter` keep each card in a stacking context of its own, so an in-place menu was
 * drawn under the next card).
 *
 * Stacking: each layer's host element gets React's z-index inline (modal 70, menu 75, toasts 90, tooltip 95 ...), so the
 * layers stack among themselves as they did on <body>; the container sits above the page. */

/** A full-screen layer whose template positions itself (`fixed inset-0 …`): modals, drawers, toasts, the palette. */
export function openLayer(injector: Injector, vcr: ViewContainerRef, tpl: TemplateRef<unknown>, z: number): OverlayRef {
  const ref = createOverlayRef(injector, {
    positionStrategy: createGlobalPositionStrategy(injector),
    scrollStrategy: createNoopScrollStrategy(),
    usePopover: false,
    disposeOnNavigation: false,
  });
  ref.hostElement.style.zIndex = String(z);
  ref.attach(new TemplatePortal(tpl, vcr));
  return ref;
}

export type Anchor = { align?: "start" | "end" | "center"; side?: "top" | "bottom"; gap?: number };

/** Positions beside an anchor, like `useAnchored`: below when it fits, else above (tooltips: the reverse), aligned to the
 * anchor's end, start or centre, and kept 8px inside the viewport and clear of the phone bottom bar. */
export function anchoredPositions({ align = "end", side = "bottom", gap = 6 }: Anchor): ConnectedPosition[] {
  const x = align === "end" ? "end" : align === "start" ? "start" : "center";
  const below: ConnectedPosition = { originX: x, originY: "bottom", overlayX: x, overlayY: "top", offsetY: gap };
  const above: ConnectedPosition = { originX: x, originY: "top", overlayX: x, overlayY: "bottom", offsetY: -gap };
  return side === "top" ? [above, below] : [below, above];
}

function bottomBarHeight(): number {
  const bar = document.querySelector<HTMLElement>('nav[aria-label="Bottom bar"]');
  if (!bar || getComputedStyle(bar).display === "none") return 0;
  return Math.max(0, window.innerHeight - bar.getBoundingClientRect().top);
}

export function openAnchored(
  injector: Injector,
  vcr: ViewContainerRef,
  tpl: TemplateRef<unknown>,
  anchor: HTMLElement,
  opts: Anchor & { z: number; passThrough?: boolean },
): OverlayRef {
  const pos = createFlexibleConnectedPositionStrategy(injector, anchor)
    .withPositions(anchoredPositions(opts))
    .withViewportMargin({ top: 8, start: 8, end: 8, bottom: 8 + bottomBarHeight() })
    .withPush(true)
    .withFlexibleDimensions(false)
    .withTransformOriginOn(".ov-popover, .ov-tip");
  const ref = createOverlayRef(injector, {
    positionStrategy: pos,
    scrollStrategy: createRepositionScrollStrategy(injector),
    usePopover: false,
    disposeOnNavigation: false,
  });
  ref.hostElement.style.zIndex = String(opts.z);
  if (opts.passThrough) ref.overlayElement.style.pointerEvents = "none";
  ref.attach(new TemplatePortal(tpl, vcr));
  return ref;
}
