import { useEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, BriefcaseBusiness, FilePlus, LayoutDashboard, Search, TriangleExclamationPoint as TriangleAlert } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import { money } from "../format";
import type { ClaimCard } from "../types";
import { cx, Pill } from "./ui";

type Item =
  | { id: string; kind: "claim"; claim: ClaimCard; to: string }
  | { id: string; kind: "page"; label: string; to: string; icon: typeof Search };

/** Ctrl/Cmd+K quick search. Opened by keyboard many times a day, so it appears with a short fade only. */
export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const nav = useNavigate();
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const claims = useQuery({
    queryKey: ["claims", "palette"],
    queryFn: () => api.get<ClaimCard[]>("/api/claims"),
    enabled: open,
    staleTime: 30_000,
  });

  useEffect(() => {
    if (!open) return;
    setQ("");
    setActive(0);
    const r = requestAnimationFrame(() => input.current?.focus());
    return () => cancelAnimationFrame(r);
  }, [open]);

  const items = useMemo<Item[]>(() => {
    const term = q.trim().toLowerCase();
    const pages: Item[] = [
      { id: "p-dash", kind: "page" as const, label: "Dashboard", to: "/", icon: LayoutDashboard },
      ...(can("claim.create") ? [{ id: "p-new", kind: "page" as const, label: "Create a new claim", to: "/intake", icon: FilePlus }] : []),
      { id: "p-list", kind: "page" as const, label: "Claim Workbench", to: "/claims", icon: BriefcaseBusiness },
      { id: "p-att", kind: "page" as const, label: "Claims needing attention", to: "/claims?attention=1", icon: TriangleAlert },
    ].filter((p) => !term || (p.kind === "page" && p.label.toLowerCase().includes(term)));
    const found: Item[] = (claims.data ?? [])
      .filter(
        (c) =>
          !term ||
          [c.id, c.insured_name, c.policy_number, c.property_address, c.loss_type].some((v) => v?.toLowerCase().includes(term)),
      )
      .slice(0, 8)
      .map((c) => ({ id: c.id, kind: "claim" as const, claim: c, to: `/claims/${c.id}` }));
    return [...found, ...pages];
  }, [q, claims.data, can]);

  useEffect(() => setActive(0), [q]);
  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  }, [active]);

  if (!open) return null;
  const go = (it: Item) => {
    onClose();
    nav(it.to);
  };
  const onKey = (e: ReactKeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => Math.min(items.length - 1, a + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(0, a - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const it = items[active];
      if (it) go(it);
    } else if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    }
  };

  let lastKind = "";
  return createPortal(
    <div className="fixed inset-0 z-[80] flex items-start justify-center p-4 pt-[12vh]">
      <div data-state="open" className="ov-quick absolute inset-0 bg-slate-950/40 backdrop-blur-[2px]" onClick={onClose} />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Search claims"
        data-state="open"
        className="ov-quick relative w-full max-w-xl overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-slate-900/10"
      >
        <div className="flex items-center gap-3 border-b border-slate-100 px-4">
          <Search className="size-4 shrink-0 text-slate-400" />
          <input
            ref={input}
            aria-label="Search claims and pages"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={onKey}
            role="combobox"
            aria-expanded
            aria-controls="palette-list"
            placeholder="Claim number, insured, policy or address"
            className="h-12 min-w-0 flex-1 bg-transparent text-sm text-slate-900 outline-none placeholder:text-slate-400"
          />
          <span className="kbd">Esc</span>
        </div>
        <ul ref={list} id="palette-list" role="listbox" className="max-h-[52vh] overflow-y-auto p-2 scroll-thin">
          {items.length === 0 && <li className="px-3 py-8 text-center text-sm text-slate-500">No claims match “{q}”.</li>}
          {items.map((it, i) => {
            const header = it.kind !== lastKind ? (it.kind === "claim" ? "Claims" : "Go to") : null;
            lastKind = it.kind;
            return (
              <li key={it.id} role="option" aria-selected={i === active}>
                {header && <div className="px-3 pt-2 pb-1 text-[11px] font-semibold tracking-wide text-slate-400 uppercase">{header}</div>}
                <button
                  type="button"
                  onMouseMove={() => setActive(i)}
                  onClick={() => go(it)}
                  className={cx(
                    "flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm",
                    i === active ? "bg-brand-50 text-brand-900" : "text-slate-700",
                  )}
                >
                  {it.kind === "claim" ? (
                    <>
                      <span className="w-24 shrink-0 font-display font-semibold text-brand-700">{it.claim.id}</span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium">{it.claim.insured_name ?? "Unnamed insured"}</span>
                        <span className="block truncate text-xs text-slate-500">
                          {[it.claim.policy_number, it.claim.loss_type, money(it.claim.reported_amount)].filter(Boolean).join(" · ")}
                        </span>
                      </span>
                      <Pill status={it.claim.status}>{it.claim.status_label}</Pill>
                    </>
                  ) : (
                    <>
                      <it.icon className="size-4 text-slate-400" />
                      <span className="flex-1">{it.label}</span>
                    </>
                  )}
                  {i === active && <ArrowRight className="size-4 shrink-0 text-brand-500" />}
                </button>
              </li>
            );
          })}
        </ul>
        <div className="flex items-center gap-3 border-t border-slate-100 bg-slate-50/80 px-4 py-2 text-[11px] text-slate-500">
          <span>
            <span className="kbd">↑</span> <span className="kbd">↓</span> move
          </span>
          <span>
            <span className="kbd">Enter</span> open
          </span>
          <span className="ml-auto">{claims.isFetching ? "Searching…" : `${claims.data?.length ?? 0} claims on this server`}</span>
        </div>
      </div>
    </div>,
    document.body,
  );
}
