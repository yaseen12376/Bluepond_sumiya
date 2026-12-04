import { Component, inject } from "@angular/core";
import { toSignal } from "@angular/core/rxjs-interop";
import { NavigationEnd, NavigationError, Router, RouterOutlet } from "@angular/router";
import { filter, map, take } from "rxjs";
import { Loading } from "./ui/states";

/* frontend/src/App.tsx's frame. Until the first navigation lands (the signed-in check, a lazy page), a full-page
 * "Loading", as React's <Protected> showed while the user loaded. */
@Component({
  selector: "app-root",
  imports: [RouterOutlet, Loading],
  template: `@if (!settled()) {<ui-loading full />}<router-outlet />`,
})
export class App {
  protected readonly settled = toSignal(
    inject(Router).events.pipe(
      filter((e) => e instanceof NavigationEnd || e instanceof NavigationError),
      map(() => true),
      take(1),
    ),
    { initialValue: false },
  );
}
