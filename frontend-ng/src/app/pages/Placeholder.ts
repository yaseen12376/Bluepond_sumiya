import { booleanAttribute, Component, input } from "@angular/core";
import { RouterLink } from "@angular/router";
import { LucideArrowLeft, LucideHouse } from "@lucide/angular";
import { injectPath } from "../core/router";
import { btnClass } from "../ui/cx";
import { PageHeader } from "../ui/surfaces";

/* frontend/src/pages/Placeholder.tsx. The router's catch-all ("**", data { title, notFound }) and planned pages. The
 * host is display: contents because React's root differs by branch (the 404 block or a PageHeader). */

@Component({
  selector: "app-placeholder",
  imports: [RouterLink, PageHeader, LucideHouse, LucideArrowLeft],
  host: { class: "contents" },
  template: `
    @if (notFound()) {
      <div class="grid min-h-[60vh] place-items-center">
        <div class="text-center">
          <div class="relative inline-block">
            <span class="hl-box" style="inset: 18% -6% 8%; --i: 0"></span>
            <span class="relative font-display text-[clamp(6rem,18vw,11rem)] leading-none font-bold tracking-[-0.05em] text-fg">404</span>
          </div>
          <h1 class="mt-4 font-display text-2xl font-semibold text-fg">No evidence at this address</h1>
          <p class="mx-auto mt-2 max-w-sm text-sm text-fg-3">
            Nothing lives at <code class="rounded bg-surface-3 px-1 py-0.5 text-xs text-fg-2">{{ path() }}</code>. The link may be old, or the claim
            number mistyped.
          </p>
          <div class="mt-6 flex justify-center gap-2">
            <a routerLink="/" [class]="home"><svg lucideHouse class="size-4"></svg> Home</a>
            <a routerLink="/workbench" [class]="all"><svg lucideArrowLeft class="size-4"></svg> All claims</a>
          </div>
        </div>
      </div>
    } @else {
      <ui-page-header [title]="title()" sub="Planned after the 10 Nov release." />
    }
  `,
})
export class Placeholder {
  /** from the route's data (withComponentInputBinding) */
  readonly title = input("");
  readonly notFound = input(false, { transform: booleanAttribute });
  protected readonly path = injectPath();
  protected readonly home = btnClass();
  protected readonly all = btnClass("secondary");
}
