import { Suspense, useEffect, useLayoutEffect, useRef, useState, ViewTransition, type RefObject } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  Bell,
  BriefcaseBusiness,
  ChartColumn,
  Cpu,
  FilePlus as FilePlus2,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  X,
} from "lucide-react";
import { api } from "../api";
import { useAuth, useUser } from "../auth";
import type { DashboardT, HealthT } from "../types";
import { CommandPalette } from "./CommandPalette";
import { Logo } from "./Logo";
import { isTyping, useHotkey, usePresence } from "./motion";
import { Avatar, cx, ErrorBoundary, Loading, Toaster } from "./ui";

export { BRAND, Logo } from "./Logo";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/intake", label: "Claim Intake", icon: FilePlus2, perm: "claim.create" },
  { to: "/claims", label: "Claim Workbench", icon: BriefcaseBusiness, badge: true },
  { to: "/reports", label: "Reports", icon: ChartColumn },
  { to: "/admin", label: "Administration", icon: Settings },
];

/** Measures the active nav link so one indicator can glide between items instead of each item lighting up on its own. */
function useActiveRect(container: RefObject<HTMLElement | null>, dep: string) {
  const [rect, setRect] = useState<{ y: number; h: number } | null>(null);
  const [ready, setReady] = useState(false);
  useLayoutEffect(() => {
    const el = container.current;
    if (!el) return;
    const measure = () => {
      const a = el.querySelector<HTMLElement>('a[aria-current="page"]');
      setRect(a ? { y: a.offsetTop, h: a.offsetHeight } : null);
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [container, dep]);
  useEffect(() => {
    if (!rect || ready) return;
    const r = requestAnimationFrame(() => setReady(true));
    return () => cancelAnimationFrame(r);
  }, [rect, ready]);
  return { rect, ready };
}

function Sidebar({ onNavigate, attention }: { onNavigate?: () => void; attention: number }) {
  const { logout, can } = useAuth();
  const user = useUser();
  const loc = useLocation();
  const nav = useRef<HTMLElement>(null);
  const { rect, ready } = useActiveRect(nav, loc.pathname);
  return (
    <div className="midnight grain hairline-r relative flex h-full flex-col overflow-hidden text-slate-300">
      <div className="relative z-[2] flex h-full flex-col">
        <Link to="/" onClick={onNavigate} className="rounded-lg px-5 pt-5 pb-7 focus-visible:outline-2 focus-visible:outline-brand-400">
          <Logo animate />
        </Link>
        <div className="px-5 pb-2 text-[10px] font-medium tracking-[0.16em] text-slate-500 uppercase">Workspace</div>
        <nav ref={nav} className="relative flex-1 space-y-0.5 px-3" aria-label="Main">
          {rect && (
            <span
              aria-hidden
              className={cx(
                "pointer-events-none absolute inset-x-3 top-0 rounded-[10px] bg-white/[0.075] ring-1 ring-white/[0.07] ring-inset",
                "shadow-[inset_0_1px_0_rgb(255_255_255/0.07),0_10px_24px_-14px_rgb(0_0_0/0.7)]",
                ready && "glide",
              )}
              style={{ transform: `translateY(${rect.y}px)`, height: rect.h }}
            >
              <span className="absolute top-1/2 -left-3 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-brand-400 shadow-[0_0_14px_2px_rgb(110_149_255/0.55)]" />
            </span>
          )}
          {NAV.filter((n) => !n.perm || can(n.perm)).map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.end}
              onClick={onNavigate}
              className={({ isActive }) =>
                cx(
                  "press group relative flex items-center gap-3 rounded-[10px] px-3 py-2.5 text-[13.5px] font-medium focus-visible:outline-2 focus-visible:outline-brand-400",
                  isActive ? "text-white" : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100",
                )
              }
            >
              {({ isActive }) => (
                <>
                  <n.icon
                    className={cx(
                      "size-[18px] transition-[transform,color] duration-200",
                      isActive ? "text-brand-300" : "group-hover:scale-110 group-hover:text-slate-200",
                    )}
                    strokeWidth={isActive ? 2.1 : 1.8}
                  />
                  {n.label}
                  {n.badge && attention > 0 && (
                    <span className="ml-auto rounded-full bg-amber-400/15 px-1.5 text-[11px] leading-[18px] font-semibold text-amber-300 tabular ring-1 ring-amber-300/20 ring-inset">
                      {attention}
                    </span>
                  )}
                </>
              )}
            </NavLink>
          ))}
        </nav>
        <p className="px-5 pb-3 text-[15px] leading-snug text-slate-400">
          <span className="serif-accent text-slate-300">AI proposes,</span> rules validate, <span className="serif-accent text-slate-300">people decide.</span>
        </p>
        <div className="m-3 mt-0 rounded-xl bg-white/[0.05] p-2.5 ring-1 ring-white/[0.07] ring-inset">
          <div className="flex items-center gap-2.5">
            <Avatar initials={user.initials} />
            <div className="min-w-0">
              <div className="truncate text-[13px] font-medium text-white">{user.name}</div>
              <div className="truncate text-[11.5px] text-slate-400">{user.title || user.role_label}</div>
            </div>
            <button
              type="button"
              onClick={() => void logout()}
              title="Sign out"
              aria-label="Sign out"
              className="press ml-auto rounded-md p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"
            >
              <LogOut className="size-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function AiStatus() {
  const h = useQuery({ queryKey: ["health"], queryFn: () => api.get<HealthT>("/api/health"), refetchInterval: 15_000 });
  if (!h.data) return null;
  if (h.data.hosted_demo)
    return (
      <span
        title="This hosted copy shows claims that were already processed. Uploads and AI processing run on the local install, and changes here reset from time to time."
        className="hidden h-8 items-center gap-1.5 rounded-full bg-white px-3 text-xs font-medium text-slate-600 shadow-[0_1px_2px_rgb(10_18_48/0.05)] ring-1 ring-inset ring-slate-200 sm:inline-flex"
      >
        <Cpu className="size-3.5" />
        Hosted demo
      </span>
    );
  const ok = h.data.ollama?.ok;
  const m = h.data.models;
  const running = h.data.jobs?.running ?? 0;
  return (
    <span
      title={
        ok
          ? `Local models on this machine. Extract: ${m.extract} · Classify: ${m.fast} · Photos: ${m.photo}`
          : `Local AI offline: ${h.data.ollama?.error ?? "Ollama not reachable"}`
      }
      className={cx(
        "hidden h-8 items-center gap-1.5 rounded-full px-3 text-xs font-medium ring-1 ring-inset sm:inline-flex",
        !ok
          ? "bg-red-50 text-red-700 ring-red-200"
          : running
            ? "bg-brand-50 text-brand-700 ring-brand-200"
            : "bg-white text-slate-600 ring-slate-200 shadow-[0_1px_2px_rgb(10_18_48/0.05)]",
      )}
    >
      {ok && running ? (
        <span className="live-dot text-brand-500" />
      ) : ok ? (
        <span className="live-dot text-emerald-500" />
      ) : (
        <Cpu className="size-3.5" />
      )}
      {!ok ? "Local AI offline" : running ? `AI working · ${running} job${running === 1 ? "" : "s"}` : "Local AI ready"}
    </span>
  );
}

function title(path: string): string {
  if (path === "/") return "Property Claim Review & Settlement";
  if (path.startsWith("/intake")) return "Claim Intake";
  if (path.startsWith("/claims")) return "Claims";
  if (path.startsWith("/reports")) return "Reports";
  if (path.startsWith("/admin")) return "Administration";
  return "";
}

export default function Layout() {
  const [menu, setMenu] = useState(false);
  const [palette, setPalette] = useState(false);
  const loc = useLocation();
  const user = useUser();
  const mobile = usePresence(menu, 240);
  const dash = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<DashboardT>("/api/dashboard"), staleTime: 30_000 });
  const attention = (dash.data?.claims ?? []).filter(
    (c) => !["settled", "closed"].includes(c.status) && (c.open_exceptions > 0 || c.items_to_review > 0),
  ).length;

  useHotkey(
    (e) => (e.key === "k" || e.key === "K") && (e.ctrlKey || e.metaKey),
    (e) => {
      e.preventDefault();
      setPalette((p) => !p);
    },
  );
  useHotkey(
    (e) => e.key === "/" && !isTyping(e) && !e.ctrlKey && !e.metaKey,
    (e) => {
      e.preventDefault();
      setPalette(true);
    },
  );

  // Whole claim workspace shares one key so its own tabs animate inside it.
  const section = loc.pathname.startsWith("/claims/") ? loc.pathname.split("/").slice(0, 3).join("/") : loc.pathname;

  return (
    <div className="flex min-h-full">
      <aside className="hidden w-60 shrink-0 lg:block">
        <div className="fixed inset-y-0 w-60">
          <Sidebar attention={attention} />
        </div>
      </aside>
      {mobile.mounted && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div data-state={mobile.state} className="ov-backdrop absolute inset-0 bg-slate-950/45" onClick={() => setMenu(false)} />
          <div data-state={mobile.state} className="ov-drawer-left absolute inset-y-0 left-0 w-64">
            <Sidebar attention={attention} onNavigate={() => setMenu(false)} />
          </div>
          <button
            type="button"
            className="absolute top-4 left-[17rem] rounded-md bg-white p-1.5 shadow"
            onClick={() => setMenu(false)}
            aria-label="Close menu"
          >
            <X className="size-5" />
          </button>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="glass sticky top-0 z-30 flex h-[60px] items-center gap-3 border-b border-slate-200/70 px-4 sm:px-6">
          <button
            type="button"
            className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
            onClick={() => setMenu(true)}
            aria-label="Open menu"
          >
            <Menu className="size-5" />
          </button>
          <h1 className="truncate font-display text-[16px] font-semibold tracking-[-0.02em] text-ink">{title(loc.pathname)}</h1>
          <div className="ml-auto flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => setPalette(true)}
              className="press hidden h-9 w-64 items-center gap-2 rounded-[10px] bg-slate-100/70 px-3 text-sm text-slate-500 ring-1 ring-slate-200/70 ring-inset transition-[background-color,box-shadow] hover:bg-white hover:text-slate-700 hover:shadow-[0_1px_2px_rgb(10_18_48/0.06)] md:flex"
            >
              <Search className="size-4" />
              <span className="flex-1 text-left">Search claims…</span>
              <span className="kbd">Ctrl K</span>
            </button>
            <button
              type="button"
              onClick={() => setPalette(true)}
              className="rounded-full p-2 text-slate-500 hover:bg-slate-100 md:hidden"
              aria-label="Search claims"
            >
              <Search className="size-5" />
            </button>
            <AiStatus />
            <Link
              to="/claims?attention=1"
              className="press relative rounded-full p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
              title={attention ? `${attention} ${attention === 1 ? "claim needs" : "claims need"} attention` : "Claims needing attention"}
            >
              <Bell className="size-5" />
              {attention > 0 && (
                <span className="anim-pop absolute top-1 right-1 grid min-w-4 place-items-center rounded-full bg-gradient-to-b from-rose-500 to-red-600 px-1 text-[10px] leading-4 font-semibold text-white ring-2 ring-white">
                  {attention}
                </span>
              )}
            </Link>
            <span title={`${user.name} · ${user.role_label}`}>
              <Avatar initials={user.initials} className="ring-2 ring-white shadow-[0_0_0_1px_rgb(10_18_48/0.08)]" />
            </span>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1500px] flex-1 px-4 py-5 sm:px-6 sm:py-6">
          {/* Route changes run inside React transitions (React Router), so <ViewTransition> cross-fades old and new pages. */}
          <ViewTransition key={section} enter="page-in" exit="page-out" default="none">
            <div>
              <ErrorBoundary resetKey={section}>
                <Suspense fallback={<Loading />}>
                  <Outlet />
                </Suspense>
              </ErrorBoundary>
            </div>
          </ViewTransition>
        </main>
      </div>
      <CommandPalette open={palette} onClose={() => setPalette(false)} />
      <Toaster />
    </div>
  );
}
