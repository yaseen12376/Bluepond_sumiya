import { Component, DestroyRef, inject } from "@angular/core";
import { Admin } from "../pages/Admin";

/* /admin, reachable by typing the address only (the user's choice, 8 Dec 2026: nothing in the file links to it). The
 * Admin page keeps its old look, so its Tailwind sheet (the lazy "legacy" bundle, angular.json) is attached while it is
 * open and removed when it closes: the file's screens never see Tailwind's base styles. */

@Component({
  selector: "cas-admin-frame",
  imports: [Admin],
  template: `<div class="min-h-screen bg-canvas text-fg"><div class="mx-auto max-w-[1200px] space-y-5 p-6"><app-admin /></div></div>`,
})
export class CasAdminFrame {
  constructor() {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = "legacy.css";
    document.head.append(link);
    inject(DestroyRef).onDestroy(() => link.remove());
  }
}
