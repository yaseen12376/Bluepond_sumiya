import { useState } from "react";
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
import { isTyping, useHotkey, usePresence } from "./motion";
import { Avatar, cx, Toaster } from "./ui";

export const BRAND = "BluePond.ai";

export function Logo({ className, dark }: { className?: string; dark?: boolean }) {
  return (
    <div className={cx("flex items-center gap-2.5", className)}>
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden>
        <defs>
          <linearGradient id="bp-logo" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#4f8df9" />
            <stop offset="1" stopColor="#1d4fd8" />
          </linearGradient>
        </defs>
        <rect width="32" height="32" rx="8" fill="url(#bp-logo)" />
        <path d="M6 18.5c4-6 8 2 12-3s6-3 8-2" stroke="white" strokeWidth="3" fill="none" strokeLinecap="round" />
        <path d="M6 24.5c4-3.6 8 1.1 12-1.8s6-1.8 8-1.2" stroke="white" strokeOpacity=".5" strokeWidth="2" fill="none" strokeLinecap="round" />
      </svg>
      <span className={cx("font-display text-lg font-semibold tracking-tight", dark ? "text-ink" : "text-white")}>{BRAND}</span>
    </div>
  );
}

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/intake", label: "Claim Intake", icon: FilePlus2, perm: "claim.create" },
  { to: "/claims", label: "Claim Workbench", icon: BriefcaseBusiness },
  { to: "/reports", label: "Reports", icon: ChartColumn },
  { to: "/admin", label: "Administration", icon: Settings },
];

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { logout, can } = useAuth();
  const user = useUser();
  return (
    <div className="relative flex h-full flex-col overflow-hidden bg-gradient-to-b from-navy-800 via-navy-900 to-navy-950 text-slate-300">
      <div aria-hidden className="pointer-events-none absolute -top-24 -left-20 size-64 rounded-full bg-brand-500/15 blur-3xl" />
      <Logo className="relative px-5 pt-5 pb-6" />
      <div className="relative px-5 pb-2 text-[10px] font-semibold tracking-[0.14em] text-slate-500 uppercase">Workspace</div>
      <nav className="relative flex-1 space-y-1 px-3">
        {NAV.filter((n) => !n.perm || can(n.perm)).map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.end}
            onClick={onNavigate}
            className={({ isActive }) =>
              cx(
                "press group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium",
                isActive
                  ? "bg-brand-600 text-white shadow-[0_8px_20px_-10px_rgb(37_99_235/0.9),inset_0_1px_0_rgb(255_255_255/0.12)]"
                  : "text-slate-300 hover:bg-white/[0.06] hover:text-white",
              )
            }
          >
            {({ isActive }) => (
              <>
                <n.icon className={cx("size-[18px] transition-transform duration-150", !isActive && "group-hover:scale-110")} />
                {n.label}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <div className="relative px-5 pb-3 text-[11px] leading-relaxed text-slate-400">
        AI proposes · rules validate
        <br />
        people decide
      </div>
      <div className="relative m-3 mt-0 rounded-xl bg-white/[0.06] p-3 ring-1 ring-white/[0.06]">
        <div className="flex items-center gap-3">
          <Avatar initials={user.initials} />
          <div className="min-w-0">
            <div className="truncate text-sm font-medium text-white">{user.name}</div>
            <div className="truncate text-xs text-slate-400">{user.title || user.role_label}</div>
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
  );
}

function AiStatus() {
  const h = useQuery({ queryKey: ["health"], queryFn: () => api.get<HealthT>("/api/health"), refetchInterval: 15_000 });
  if (!h.data) return null;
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
        "hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 sm:inline-flex",
        !ok ? "bg-red-50 text-red-700 ring-red-200" : running ? "bg-brand-50 text-brand-700 ring-brand-200" : "bg-emerald-50 text-emerald-700 ring-emerald-200",
      )}
    >
      {ok && running ? <span className="live-dot text-brand-500" /> : <Cpu className="size-3.5" />}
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
          <Sidebar />
        </div>
      </aside>
      {mobile.mounted && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div data-state={mobile.state} className="ov-backdrop absolute inset-0 bg-slate-950/45" onClick={() => setMenu(false)} />
          <div data-state={mobile.state} className="ov-drawer-left absolute inset-y-0 left-0 w-64">
            <Sidebar onNavigate={() => setMenu(false)} />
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
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur-md sm:px-6">
          <button
            type="button"
            className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
            onClick={() => setMenu(true)}
            aria-label="Open menu"
          >
            <Menu className="size-5" />
          </button>
          <h1 className="truncate font-display text-[17px] font-semibold text-navy-900">{title(loc.pathname)}</h1>
          <div className="ml-auto flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => setPalette(true)}
              className="press hidden h-9 w-60 items-center gap-2 rounded-lg bg-slate-50 px-3 text-sm text-slate-500 ring-1 ring-slate-200 hover:bg-white hover:text-slate-700 md:flex"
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
              title={attention ? `${attention} claim${attention === 1 ? "" : "s"} need attention` : "Claims needing attention"}
            >
              <Bell className="size-5" />
              {attention > 0 && (
                <span className="absolute top-1 right-1 grid min-w-4 place-items-center rounded-full bg-red-500 px-1 text-[10px] leading-4 font-bold text-white ring-2 ring-white">
                  {attention}
                </span>
              )}
            </Link>
            <span title={`${user.name} · ${user.role_label}`}>
              <Avatar initials={user.initials} className="ring-2 ring-brand-100" />
            </span>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1500px] flex-1 px-4 py-5 sm:px-6 sm:py-6">
          <div key={section} className="page-enter">
            <Outlet />
          </div>
        </main>
      </div>
      <CommandPalette open={palette} onClose={() => setPalette(false)} />
      <Toaster />
    </div>
  );
}
