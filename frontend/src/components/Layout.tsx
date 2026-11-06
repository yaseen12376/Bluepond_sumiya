import { useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { Bell, BriefcaseBusiness, ChartColumn, Cpu, FilePlus as FilePlus2, LayoutDashboard, LogOut, Menu, Settings, X } from "lucide-react";
import { api } from "../api";
import { useAuth, useUser } from "../auth";
import { Avatar, cx, Toaster } from "./ui";

export const BRAND = "BluePond.ai";

export function Logo({ className }: { className?: string }) {
  return (
    <div className={cx("flex items-center gap-2.5", className)}>
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="8" fill="#2563eb" />
        <path d="M6 20c4-6 8 2 12-3s6-3 8-2" stroke="white" strokeWidth="3" fill="none" strokeLinecap="round" />
      </svg>
      <span className="text-lg font-semibold tracking-tight text-white">{BRAND}</span>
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
    <div className="flex h-full flex-col bg-gradient-to-b from-navy-900 via-navy-900 to-navy-950 text-slate-300">
      <Logo className="px-5 py-5" />
      <nav className="flex-1 space-y-1 px-3">
        {NAV.filter((n) => !n.perm || can(n.perm)).map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.end}
            onClick={onNavigate}
            className={({ isActive }) =>
              cx(
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition",
                isActive ? "bg-brand-600 text-white shadow-lg shadow-black/20" : "hover:bg-white/5 hover:text-white",
              )
            }
          >
            <n.icon className="size-[18px]" />
            {n.label}
          </NavLink>
        ))}
      </nav>
      <div className="px-4 pb-2 text-[11px] leading-relaxed text-slate-400">AI proposes · rules validate · people decide</div>
      <div className="m-3 mt-1 rounded-xl bg-white/5 p-3">
        <div className="flex items-center gap-3">
          <Avatar initials={user.initials} />
          <div className="min-w-0">
            <div className="truncate text-sm font-medium text-white">{user.name}</div>
            <div className="truncate text-xs text-slate-400">{user.title || user.role_label}</div>
          </div>
          <button type="button" onClick={() => void logout()} title="Sign out" className="ml-auto rounded-md p-1.5 hover:bg-white/10">
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

interface Health {
  ok: boolean;
  ollama: { ok: boolean; models?: string[]; error?: string };
  models: { extract: string; fast: string; photo: string; second: string; second_opinion: boolean };
}

function AiStatus() {
  const h = useQuery({ queryKey: ["health"], queryFn: () => api.get<Health>("/api/health"), refetchInterval: 30_000 });
  if (!h.data) return null;
  const ok = h.data.ollama?.ok;
  const m = h.data.models;
  return (
    <span
      title={ok ? `Local models: extract ${m.extract}, classify ${m.fast}, photos ${m.photo}` : `Local AI offline: ${h.data.ollama?.error ?? ""}`}
      className={cx(
        "hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 sm:inline-flex",
        ok ? "bg-emerald-50 text-emerald-700 ring-emerald-200" : "bg-red-50 text-red-700 ring-red-200",
      )}
    >
      <Cpu className="size-3.5" />
      {ok ? "Local AI ready" : "Local AI offline"}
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
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const user = useUser();
  return (
    <div className="flex h-full">
      <aside className="hidden w-60 shrink-0 lg:block">
        <div className="fixed inset-y-0 w-60">
          <Sidebar />
        </div>
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-64">
            <Sidebar onNavigate={() => setOpen(false)} />
          </div>
          <button type="button" className="absolute left-[17rem] top-4 rounded-md bg-white p-1.5" onClick={() => setOpen(false)} aria-label="Close menu">
            <X className="size-5" />
          </button>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-6">
          <button type="button" className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu className="size-5" />
          </button>
          <h1 className="truncate text-[17px] font-semibold text-navy-900">{title(loc.pathname)}</h1>
          <div className="ml-auto flex items-center gap-3">
            <AiStatus />
            <Link to="/claims?attention=1" className="relative rounded-full p-2 text-slate-500 hover:bg-slate-100" title="Claims needing attention">
              <Bell className="size-5" />
            </Link>
            <Avatar initials={user.initials} className="ring-2 ring-brand-100" />
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1500px] flex-1 px-4 py-5 sm:px-6">
          <Outlet />
        </main>
      </div>
      <Toaster />
    </div>
  );
}
