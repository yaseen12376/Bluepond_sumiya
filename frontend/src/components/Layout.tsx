import { Suspense, useEffect, useLayoutEffect, useRef, useState, ViewTransition, type RefObject } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  BriefcaseBusiness,
  ChartColumn,
  ChevronRight,
  FilePlus as FilePlus2,
  FlaskConical,
  House,
  LogOut,
  Menu as MenuIcon,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  X,
} from "lucide-react";
import { api } from "../api";
import { useAuth, useUser } from "../auth";
import { ThemeChoice, ThemeToggle } from "../theme";
import type { DashboardT } from "../types";
import { CommandPalette } from "./CommandPalette";
import { GpuChip } from "./GpuPanel";
import { Logo } from "./Logo";
import { isTyping, useHotkey, usePresence } from "./motion";
import { Avatar, cx, ErrorBoundary, Loading, Menu, Toaster } from "./ui";

export { BRAND, Logo } from "./Logo";

/* The app shell (v2): a light sidebar that folds to a rail, and a slim header with the page's name, search, the local
 * AI's status, the theme switch and the account menu. Claims that need someone show as one number on "Claims". */

const NAV = [
  { to: "/", label: "Home", icon: House, end: true },
  { to: "/claims", label: "Claims", icon: BriefcaseBusiness, badge: true },
  { to: "/intake", label: "New claim", icon: FilePlus2, perm: "claim.create" },
  { to: "/reports", label: "Reports", icon: ChartColumn },
  { to: "/admin", label: "Admin", icon: Settings, perm: "admin.manage" },
];

const RAIL_KEY = "pcr-rail";
const MAC = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.userAgent);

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

function Sidebar({
  rail = false,
  attention,
  onNavigate,
  onToggleRail,
}: {
  rail?: boolean;
  attention: number;
  onNavigate?: () => void;
  onToggleRail?: () => void;
}) {
  const { can } = useAuth();
  const loc = useLocation();
  const nav = useRef<HTMLElement>(null);
  const { rect, ready } = useActiveRect(nav, loc.pathname);
  const needs = `${attention} ${attention === 1 ? "claim needs" : "claims need"} someone`;
  return (
    <div className={cx("flex h-full flex-col overflow-hidden border-r border-line bg-[var(--side)]", rail && "[&_.logo-word]:opacity-0")}>
      <Link
        to="/"
        onClick={onNavigate}
        aria-label="BluePond.ai home"
        className="flex h-14 shrink-0 items-center px-[19px] focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent"
      >
        <Logo tone="auto" animate size={26} />
      </Link>
      <nav ref={nav} className="relative flex-1 space-y-0.5 px-3 pt-3" aria-label="Main">
        {rect && (
          <span
            aria-hidden
            className={cx("pointer-events-none absolute inset-x-3 top-0 rounded-lg bg-[var(--side-on)] shadow-[var(--shadow-btn2)]", ready && "glide")}
            style={{ transform: `translateY(${rect.y}px)`, height: rect.h }}
          />
        )}
        {NAV.filter((n) => !n.perm || can(n.perm)).map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.end}
            onClick={onNavigate}
            title={rail ? (n.badge && attention ? `${n.label}: ${needs}` : n.label) : undefined}
            className={({ isActive }) =>
              cx(
                "press group relative flex h-9 items-center gap-3 rounded-lg px-[11px] text-[13.5px] font-medium whitespace-nowrap",
                "focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent",
                isActive ? "text-fg" : "text-fg-2 hover:bg-surface-3/70 hover:text-fg",
              )
            }
          >
            {({ isActive }) => (
              <>
                <span className="relative shrink-0">
                  <n.icon
                    className={cx("size-[18px] transition-colors", isActive ? "text-accent" : "text-fg-3 group-hover:text-fg-2")}
                    strokeWidth={isActive ? 2.1 : 1.8}
                    aria-hidden
                  />
                  {n.badge && attention > 0 && (
                    <span
                      aria-hidden
                      className={cx(
                        "absolute -top-0.5 -right-0.5 size-2 rounded-full bg-warn ring-2 ring-surface transition-opacity duration-200",
                        !rail && "opacity-0",
                      )}
                    />
                  )}
                </span>
                <span className={cx("transition-opacity duration-200", rail && "opacity-0")}>{n.label}</span>
                {n.badge && attention > 0 && (
                  <span
                    title={needs}
                    className={cx(
                      "ml-auto rounded-md bg-warn-soft px-1.5 text-[11px] leading-[18px] font-semibold text-warn tabular transition-opacity duration-200",
                      rail && "opacity-0",
                    )}
                  >
                    {attention}
                    <span className="sr-only"> {attention === 1 ? "claim needs" : "claims need"} someone</span>
                  </span>
                )}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      {onToggleRail && (
        <div className="border-t border-line p-3">
          <button
            type="button"
            onClick={onToggleRail}
            aria-label={rail ? "Expand the sidebar" : "Collapse the sidebar"}
            title={rail ? "Expand the sidebar" : "Collapse the sidebar"}
            className="press flex h-8 w-full items-center gap-3 rounded-lg px-[11px] text-[12.5px] whitespace-nowrap text-fg-3 hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent"
          >
            {rail ? <PanelLeftOpen className="size-[18px] shrink-0" aria-hidden /> : <PanelLeftClose className="size-[18px] shrink-0" aria-hidden />}
            <span className={cx("transition-opacity duration-200", rail && "opacity-0")}>Collapse</span>
          </button>
        </div>
      )}
    </div>
  );
}

function title(path: string): string {
  if (path === "/") return "Home";
  if (path.startsWith("/intake")) return "New claim";
  if (path.startsWith("/claims")) return "Claims";
  if (path.startsWith("/reports")) return "Reports";
  if (path.startsWith("/admin")) return "Admin";
  return "";
}

/** The page's name; inside a claim, "Claims › CLM-…" with a way back to the list. */
function Crumbs({ path }: { path: string }) {
  const m = path.match(/^\/claims\/([^/]+)/);
  if (!m) return <h1 className="truncate text-[14.5px] font-semibold tracking-[-0.01em] text-fg">{title(path)}</h1>;
  return (
    <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-[14px]">
      <Link to="/claims" className="shrink-0 rounded text-fg-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent">
        Claims
      </Link>
      <ChevronRight className="size-3.5 shrink-0 text-fg-3" aria-hidden />
      <span className="mono-id truncate font-medium text-fg" aria-current="page">
        {decodeURIComponent(m[1])}
      </span>
    </nav>
  );
}

function AccountMenu() {
  const { logout } = useAuth();
  const user = useUser();
  const sup = user.role === "super_admin";
  return (
    <Menu
      label={`${user.name}: account and theme`}
      width="w-64"
      triggerClassName="press rounded-full focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      trigger={<Avatar initials={user.initials} />}
      header={
        <div className="px-2.5 pt-2 pb-2.5">
          <div className="truncate text-[13px] font-semibold text-fg">{user.name}</div>
          <div className="truncate text-[12px] text-fg-3">{user.title || user.role_label}</div>
          {sup && (
            <p className="mt-2 rounded-lg bg-warn-soft px-2 py-1.5 text-[11.5px] leading-snug text-warn">
              Testing account: settlement controls are skipped for it, and each skip is written to the audit trail.
            </p>
          )}
        </div>
      }
      items={[
        { divider: true },
        {
          node: (
            <div>
              <div className="mb-1.5 px-1.5 text-[11px] font-medium text-fg-3">Theme</div>
              <ThemeChoice />
            </div>
          ),
        },
        { divider: true },
        { label: "Sign out", icon: <LogOut />, onSelect: () => void logout() },
      ]}
    />
  );
}

export default function Layout() {
  const [menu, setMenu] = useState(false);
  const [palette, setPalette] = useState(false);
  const [rail, setRail] = useState(() => {
    try {
      return localStorage.getItem(RAIL_KEY) === "1";
    } catch {
      return false;
    }
  });
  const loc = useLocation();
  const user = useUser();
  const mobile = usePresence(menu, 240);
  const dash = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<DashboardT>("/api/dashboard"), staleTime: 30_000 });
  const attention = (dash.data?.claims ?? []).filter(
    (c) => !["settled", "closed"].includes(c.status) && (c.open_exceptions > 0 || c.items_to_review > 0),
  ).length;
  const toggleRail = () =>
    setRail((r) => {
      try {
        localStorage.setItem(RAIL_KEY, r ? "0" : "1");
      } catch {
        /* the choice lasts until the page closes */
      }
      return !r;
    });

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
  useEffect(() => setMenu(false), [loc.pathname]);

  // Whole claim workspace shares one key so its own tabs animate inside it.
  const section = loc.pathname.startsWith("/claims/") ? loc.pathname.split("/").slice(0, 3).join("/") : loc.pathname;
  const width = rail ? "w-16" : "w-60";

  return (
    <div className="flex min-h-full">
      <aside className={cx("hidden shrink-0 transition-[width] duration-300 ease-out-soft lg:block", width)}>
        <div className={cx("fixed inset-y-0 z-20 transition-[width] duration-300 ease-out-soft", width)}>
          <Sidebar rail={rail} attention={attention} onToggleRail={toggleRail} />
        </div>
      </aside>
      {mobile.mounted && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div data-state={mobile.state} className="ov-backdrop absolute inset-0" onClick={() => setMenu(false)} />
          <div data-state={mobile.state} className="ov-drawer-left absolute inset-y-0 left-0 w-64 shadow-[var(--shadow-pop)]">
            <Sidebar attention={attention} onNavigate={() => setMenu(false)} />
            <button
              type="button"
              className="press absolute top-3 right-3 rounded-lg p-1.5 text-fg-3 hover:bg-surface-3 hover:text-fg"
              onClick={() => setMenu(false)}
              aria-label="Close menu"
            >
              <X className="size-5" />
            </button>
          </div>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="glass sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-line px-4 sm:px-6 lg:px-8">
          <button
            type="button"
            className="press -ml-1.5 rounded-lg p-1.5 text-fg-2 hover:bg-surface-3 hover:text-fg lg:hidden"
            onClick={() => setMenu(true)}
            aria-label="Open menu"
          >
            <MenuIcon className="size-5" />
          </button>
          <Crumbs path={loc.pathname} />
          <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
            <button
              type="button"
              onClick={() => setPalette(true)}
              className="press hidden h-8 w-56 items-center gap-2 rounded-lg bg-surface px-2.5 text-[13px] text-fg-3 shadow-[var(--shadow-btn2)] transition-colors hover:text-fg-2 md:flex lg:w-64"
            >
              <Search className="size-4" aria-hidden />
              <span className="flex-1 text-left">Search claims</span>
              <span className="kbd">{MAC ? "⌘ K" : "Ctrl K"}</span>
            </button>
            <button
              type="button"
              onClick={() => setPalette(true)}
              className="press rounded-lg p-1.5 text-fg-3 hover:bg-surface-3 hover:text-fg md:hidden"
              aria-label="Search claims"
            >
              <Search className="size-[18px]" />
            </button>
            <GpuChip />
            {user.role === "super_admin" && (
              <span
                title="Signed in as the testing super admin: settlement controls are skipped, and each skip is written to the audit trail"
                className="hidden h-8 items-center gap-1.5 rounded-lg bg-warn-soft px-2.5 text-[12.5px] font-medium text-warn ring-1 ring-warn/20 ring-inset md:inline-flex"
              >
                <FlaskConical className="size-3.5" aria-hidden />
                Testing
              </span>
            )}
            <ThemeToggle />
            <AccountMenu />
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-5 sm:px-6 sm:py-6 lg:px-8">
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
