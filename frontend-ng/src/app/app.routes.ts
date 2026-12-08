import { inject } from "@angular/core";
import { type CanActivateFn, RedirectCommand, Router, type Routes } from "@angular/router";
import { Auth, landingPath, signedIn } from "./core/auth";
import { CasLogin } from "./cas/login";
import { CasShell } from "./cas/shell";

/* The client's "Claim Audit System" prototype (8 Dec 2026): its four pages and the claim workspace, nothing else. The
 * sign-in page and /admin (typed, never linked) are kept; every other old address lands on the start page. Each page is
 * its own chunk. */

/** "/" lands on the user's start page: the Leadership Dashboard with `portfolio.view`, else the Workbench. */
const toLanding: CanActivateFn = () => new RedirectCommand(inject(Router).parseUrl(landingPath(inject(Auth).can)), { replaceUrl: true });

export const routes: Routes = [
  { path: "login", component: CasLogin },
  {
    path: "admin",
    canActivate: [signedIn],
    loadComponent: () => import("./cas/admin-frame").then((m) => m.CasAdminFrame),
  },
  {
    path: "",
    component: CasShell,
    canActivate: [signedIn],
    children: [
      { path: "", pathMatch: "full", canActivate: [toLanding], children: [] },
      { path: "leadership", loadComponent: () => import("./cas/dashboard").then((m) => m.CasDashboard) },
      { path: "workbench", loadComponent: () => import("./cas/workbench").then((m) => m.CasWorkbench) },
      { path: "reports", loadComponent: () => import("./cas/reports").then((m) => m.CasReports) },
      { path: "audit", loadComponent: () => import("./cas/audit").then((m) => m.CasAudit) },
      { path: "claims/:id", loadComponent: () => import("./cas/claim/claim").then((m) => m.CasClaim) },
      { path: "claims/:id/:step", loadComponent: () => import("./cas/claim/claim").then((m) => m.CasClaim) },
      { path: "**", canActivate: [toLanding], children: [] },
    ],
  },
];
