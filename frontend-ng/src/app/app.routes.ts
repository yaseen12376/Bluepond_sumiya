import { inject } from "@angular/core";
import { type CanActivateFn, RedirectCommand, Router, type Routes } from "@angular/router";
import { Layout } from "./components/Layout";
import { Auth, landingPath, signedIn } from "./core/auth";
import { Login } from "./pages/Login";

/* frontend/src/App.tsx. Each screen is its own chunk (loadComponent, as React's lazy()); the shell stays put while one
 * loads. Every page has its file from the start: one not ported yet is a stub that says so, and its port replaces the
 * file under the same class name, so this table does not change while pages are ported. */

/** "/" and "/reports" land on the user's start page (React <Landing> and <ReportsRedirect>, both <Navigate replace>). */
const toLanding: CanActivateFn = () => new RedirectCommand(inject(Router).parseUrl(landingPath(inject(Auth).can)), { replaceUrl: true });

export const routes: Routes = [
  { path: "login", component: Login },
  {
    path: "",
    component: Layout,
    canActivate: [signedIn],
    children: [
      { path: "", pathMatch: "full", canActivate: [toLanding], children: [] },
      { path: "leadership", loadComponent: () => import("./pages/Leadership").then((m) => m.Leadership) },
      { path: "workbench", loadComponent: () => import("./pages/Workbench").then((m) => m.Workbench) },
      { path: "audit", loadComponent: () => import("./pages/AuditTrail").then((m) => m.AuditTrail) },
      { path: "intake", loadComponent: () => import("./pages/Intake").then((m) => m.Intake) },
      // a relative redirectTo keeps the query string (filters, ?tab=), as React's <KeepSearch> and <StageRedirect>
      { path: "claims", pathMatch: "full", redirectTo: "workbench" },
      {
        path: "claims/:id",
        loadComponent: () => import("./pages/claim/ClaimLayout").then((m) => m.ClaimLayout),
        children: [
          { path: "", pathMatch: "full", loadComponent: () => import("./pages/claim/Overview").then((m) => m.Overview) },
          { path: "documents", loadComponent: () => import("./pages/claim/Documents").then((m) => m.Documents) },
          { path: "documents/:docId", loadComponent: () => import("./pages/claim/DocumentView").then((m) => m.DocumentView) },
          { path: "photos", loadComponent: () => import("./pages/claim/Photos").then((m) => m.Photos) },
          { path: "descriptions", loadComponent: () => import("./pages/claim/Descriptions").then((m) => m.Descriptions) },
          { path: "initial-review", loadComponent: () => import("./pages/claim/InitialReview").then((m) => m.InitialReview) },
          // old stage addresses go to the renamed stage pages
          { path: "coverage", pathMatch: "full", redirectTo: "initial-review" },
          { path: "adjuster", loadComponent: () => import("./pages/claim/Adjuster").then((m) => m.Adjuster) },
          { path: "estimate", loadComponent: () => import("./pages/claim/Estimate").then((m) => m.Estimate) },
          { path: "financials", pathMatch: "full", redirectTo: "supporting" },
          { path: "supporting", loadComponent: () => import("./pages/claim/Supporting").then((m) => m.Supporting) },
          { path: "sol", loadComponent: () => import("./pages/claim/Sol").then((m) => m.Sol) },
          { path: "settlement", loadComponent: () => import("./pages/claim/Settlement").then((m) => m.Settlement) },
        ],
      },
      // /reports is gone: its content lives on the Leadership Dashboard
      { path: "reports", canActivate: [toLanding], children: [] },
      { path: "admin", loadComponent: () => import("./pages/Admin").then((m) => m.Admin) },
      {
        path: "**",
        loadComponent: () => import("./pages/Placeholder").then((m) => m.Placeholder),
        data: { title: "Page not found", notFound: true },
      },
    ],
  },
];
