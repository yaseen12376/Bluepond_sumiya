import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useLocation, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  BriefcaseBusiness,
  ClipboardList,
  FilePlus,
  FileText,
  History,
  LayoutDashboard,
  Images,
  Keyboard,
  LogOut,
  Moon,
  ScrollText,
  Search,
  Settings,
  Signpost,
  Sun,
  TriangleExclamationPoint as TriangleAlert,
  Upload,
} from "lucide-react";
import { api } from "../api";
import { useAuth, useUser } from "../auth";
import { money } from "../format";
import { stageRoute } from "../stages";
import { useUpload } from "../hooks";
import { listHref, recentIds } from "../navstate";
import { useTheme } from "../theme";
import type { ClaimCard, ClaimDetail, DocT } from "../types";
import { LossType } from "./ClaimTable";
import { MOD } from "./Shortcuts";
import { stageWord } from "./StageTracker";
import { cx, Pill, toast } from "./ui";

/* Ctrl/Cmd+K (v2, 27 Nov 2026): one box to find a claim, jump inside the claim you are on (its stages, documents and
 * photos), go to a page, or act (upload, theme, shortcuts, sign out). Empty, it suggests: the claims you opened last,
 * this claim's main places, the pages, the actions. Typing searches all of it. Opened many times a day, so it shows with
 * a short fade only. */

type Group = "recent" | "claim" | "claims" | "go" | "act";
const GROUPS: Group[] = ["recent", "claim", "claims", "go", "act"];
const GROUP_LABEL: Record<Group, string> = { recent: "Recently viewed", claim: "This claim", claims: "Claims", go: "Go to", act: "Actions" };

type Item = {
  id: string;
  group: Group;
  label: ReactNode;
  sub?: string;
  icon: ReactNode;
  right?: ReactNode;
  keys?: string[];
  /** lower-case words the search matches against */
  text: string;
  /** shown before the search starts */
  suggest?: boolean;
  run: () => void;
};

const claimText = (c: ClaimCard) =>
  [c.id, c.insured_name, c.policy_number, c.property_address, c.loss_type, c.carrier, c.status_label].filter(Boolean).join(" ").toLowerCase();

function ClaimRow({ c }: { c: ClaimCard }) {
  return (
    <span className="flex min-w-0 items-baseline gap-2">
      <span className="mono-id shrink-0 font-medium text-accent">{c.id}</span>
      <span className="truncate font-medium text-fg">{c.insured_name ?? "Insured not recorded"}</span>
    </span>
  );
}

export function CommandPalette({ open, onClose, onShortcuts }: { open: boolean; onClose: () => void; onShortcuts: () => void }) {
  const nav = useNavigate();
  const { pathname } = useLocation();
  const { can, logout } = useAuth();
  const user = useUser();
  const { mode, toggle } = useTheme();
  const uid = useId();
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const file = useRef<HTMLInputElement>(null);
  const uploadFor = useRef("");

  const m = pathname.match(/^\/claims\/([^/]+)/);
  const claimId = m ? decodeURIComponent(m[1]) : "";
  const up = useUpload(claimId);
  const claims = useQuery({ queryKey: ["claims", "list"], queryFn: () => api.get<ClaimCard[]>("/api/claims"), enabled: open, staleTime: 30_000 });
  const claim = useQuery({
    queryKey: ["claim", claimId],
    queryFn: () => api.get<ClaimDetail>(`/api/claims/${claimId}`),
    enabled: open && !!claimId,
    staleTime: 15_000,
  });
  const docs = useQuery({
    queryKey: ["claim", claimId, "docs"],
    queryFn: () => api.get<DocT[]>(`/api/claims/${claimId}/documents`),
    enabled: open && !!claimId,
    staleTime: 15_000,
  });
  const recent = useMemo(() => (open ? recentIds(user.id) : []), [open, user.id]);

  useEffect(() => {
    if (!open) return;
    setQ("");
    setActive(0);
    const r = requestAnimationFrame(() => input.current?.focus());
    return () => cancelAnimationFrame(r);
  }, [open]);

  const items = useMemo<Item[]>(() => {
    if (!open) return [];
    const go = (to: string) => () => {
      onClose();
      nav(to);
    };
    const out: Item[] = [];
    const byId = new Map((claims.data ?? []).map((c) => [c.id, c]));

    // recently viewed: suggestions only (a search finds the same claims under Claims)
    const seen = recent.filter((id) => id !== claimId && byId.has(id)).slice(0, 4);
    for (const id of seen) {
      const c = byId.get(id) as ClaimCard;
      out.push({
        id: `r-${id}`,
        group: "recent",
        label: <ClaimRow c={c} />,
        sub: [c.loss_type && c.loss_type[0].toUpperCase() + c.loss_type.slice(1), money(c.reported_amount)].filter(Boolean).join(" · "),
        icon: <LossType value={c.loss_type} compact />,
        right: <Pill status={c.status}>{c.status_label}</Pill>,
        text: "",
        suggest: true,
        run: go(`/claims/${id}`),
      });
    }

    // this claim: its tabs, its stages, its documents, and Upload
    const cd = claim.data;
    if (cd) {
      const base = `/claims/${cd.id}`;
      const files = docs.data ?? [];
      const photos = files.filter((d) => d.doc_type === "photo").length;
      out.push(
        { id: "c-brief", group: "claim", label: "Brief", sub: "The bottom line and what needs a decision", icon: <ScrollText />, keys: ["G", "B"], text: "brief summary bottom line overview decision", suggest: true, run: go(base) },
        { id: "c-docs", group: "claim", label: "Documents", sub: `${files.length || cd.documents} files`, icon: <FileText />, keys: ["G", "D"], text: "documents files", suggest: true, run: go(`${base}/documents`) },
        { id: "c-photos", group: "claim", label: "Photos", sub: `${photos} photos`, icon: <Images />, keys: ["G", "P"], text: "photos pictures damage images", suggest: true, run: go(`${base}/photos`) },
      );
      const next = cd.next_action.stage;
      for (const s of cd.stages) {
        const word = stageWord(s);
        out.push({
          id: `c-stage-${s.key}`,
          group: "claim",
          label: s.label,
          sub: s.open_items > 0 && !["completed", "waived"].includes(s.status) ? `${s.open_items} open` : undefined,
          icon: <Signpost />,
          right: <span className={cx("text-[12px]", s.status === "needs_review" || s.status === "blocked" ? "text-warn" : "text-fg-3")}>{word}</span>,
          text: `${s.label} stage ${word}`.toLowerCase(),
          suggest: s.key === next,
          run: go(`${base}/${stageRoute(s.key)}`),
        });
      }
      if (can("document.upload") && !cd.locked)
        out.push({
          id: "c-upload",
          group: "claim",
          label: "Upload documents",
          sub: `Add files to ${cd.id}; each is read on this machine`,
          icon: <Upload />,
          text: "upload add files documents photos",
          suggest: true,
          run: () => {
            uploadFor.current = cd.id;
            file.current?.click(); // inside the key or click that chose it, so the browser opens its file picker
            onClose();
          },
        });
      for (const d of files) {
        if (d.doc_type === "photo" || d.is_segment) continue;
        out.push({
          id: `c-doc-${d.id}`,
          group: "claim",
          label: d.filename,
          sub: [d.doc_type_label, d.pages > 0 ? `${d.pages} page${d.pages === 1 ? "" : "s"}` : null].filter(Boolean).join(" · "),
          icon: <FileText />,
          text: `${d.filename} ${d.doc_type_label} document`.toLowerCase(),
          run: go(`${base}/documents/${d.id}`),
        });
      }
    }

    // claims: found by number, insured, policy, address, loss type, carrier or status
    const list = claims.data ?? [];
    const firstFew = seen.length
      ? []
      : [...list]
          .filter((c) => c.id !== claimId)
          .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
          .slice(0, 5)
          .map((c) => c.id);
    for (const c of list)
      out.push({
        id: `k-${c.id}`,
        group: "claims",
        label: <ClaimRow c={c} />,
        sub: [c.policy_number, c.loss_type, money(c.reported_amount)].filter(Boolean).join(" · "),
        icon: <LossType value={c.loss_type} compact />,
        right: <Pill status={c.status}>{c.status_label}</Pill>,
        text: claimText(c),
        suggest: firstFew.includes(c.id),
        run: go(`/claims/${c.id}`),
      });

    // pages
    if (can("portfolio.view"))
      out.push({ id: "g-lead", group: "go", label: "Leadership Dashboard", icon: <LayoutDashboard />, keys: ["G", "L"], text: "leadership dashboard portfolio reports analytics exceptions productivity", suggest: true, run: go("/leadership") });
    out.push(
      { id: "g-claims", group: "go", label: "Claims Workbench", icon: <BriefcaseBusiness />, keys: ["G", "W"], text: "workbench claims list", suggest: true, run: go(listHref()) },
      { id: "g-needs", group: "go", label: "Claims that need someone", icon: <TriangleAlert />, text: "claims need needs you attention exceptions review", suggest: true, run: go("/workbench?attention=1") },
    );
    if (can("claim.create"))
      out.push({ id: "g-new", group: "go", label: "Claim Intake", icon: <FilePlus />, keys: ["G", "I"], text: "new claim create intake", suggest: true, run: go("/intake") });
    out.push({ id: "g-audit", group: "go", label: "Audit Trail", icon: <ClipboardList />, keys: ["G", "T"], text: "audit trail log history events", suggest: true, run: go("/audit") });
    if (can("admin.manage"))
      out.push({ id: "g-admin", group: "go", label: "Admin", icon: <Settings />, keys: ["G", "A"], text: "admin users system settings", suggest: true, run: go("/admin") });

    // actions
    const dark = mode === "dark";
    out.push(
      {
        id: "a-theme",
        group: "act",
        label: dark ? "Switch to the light theme" : "Switch to Midnight, the dark theme",
        icon: dark ? <Sun /> : <Moon />,
        text: "theme dark light midnight appearance colour color",
        suggest: true,
        run: () => {
          onClose();
          toggle();
        },
      },
      {
        id: "a-keys",
        group: "act",
        label: "Keyboard shortcuts",
        icon: <Keyboard />,
        keys: ["?"],
        text: "keyboard shortcuts keys help",
        suggest: true,
        run: () => {
          onClose();
          onShortcuts();
        },
      },
      {
        id: "a-out",
        group: "act",
        label: "Sign out",
        icon: <LogOut />,
        text: "sign out log out logout leave",
        suggest: true,
        run: () => {
          onClose();
          void logout();
        },
      },
    );

    const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return out.filter((it) => it.suggest);
    const hits = out.filter((it) => it.group !== "recent" && words.every((w) => it.text.includes(w)));
    // a claim number typed in full or in part comes first among the claims
    const exact = words.join("");
    const claimHits = hits
      .filter((it) => it.group === "claims")
      .sort((a, b) => Number(b.id.slice(2).toLowerCase().includes(exact)) - Number(a.id.slice(2).toLowerCase().includes(exact)))
      .slice(0, 8);
    const docHits = hits.filter((it) => it.id.startsWith("c-doc-")).slice(0, 6);
    return hits.filter((it) => (it.group === "claims" ? claimHits.includes(it) : it.id.startsWith("c-doc-") ? docHits.includes(it) : true));
  }, [open, q, claims.data, claim.data, docs.data, recent, claimId, can, mode, toggle, logout, nav, onClose, onShortcuts]);

  // grouped in a fixed order; the keyboard moves through them as one list
  const ordered = useMemo(() => GROUPS.flatMap((g) => items.filter((it) => it.group === g)), [items]);

  useEffect(() => setActive(0), [q]);
  useEffect(() => {
    document.getElementById(`${uid}-${active}`)?.scrollIntoView({ block: "nearest" });
  }, [active, uid]);

  const onKey = (e: ReactKeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => (ordered.length ? (a + 1) % ordered.length : 0));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => (ordered.length ? (a - 1 + ordered.length) % ordered.length : 0));
    } else if (e.key === "Home" && !q) {
      e.preventDefault();
      setActive(0);
    } else if (e.key === "End" && !q) {
      e.preventDefault();
      setActive(Math.max(0, ordered.length - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      ordered[active]?.run();
    } else if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    } else if (e.key === "Tab") {
      e.preventDefault(); // the box is the only stop; the arrows move through the results
    }
  };

  const loading = claims.isPending || (!!claimId && claim.isPending);
  let i = -1;
  return (
    <>
      <input
        ref={file}
        type="file"
        multiple
        hidden
        tabIndex={-1}
        aria-hidden
        onChange={(e) => {
          const f = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (!f.length) return;
          if (uploadFor.current !== claimId) {
            toast("Upload stopped: you left the claim before choosing the files.", "info");
            return;
          }
          toast(`Uploading ${f.length} file${f.length === 1 ? "" : "s"} to ${claimId}…`, "info");
          up.mutate(f);
        }}
      />
      {open &&
        createPortal(
          <div className="fixed inset-0 z-[80] flex items-start justify-center p-3 pt-[8dvh] sm:p-4 sm:pt-[12dvh]">
            <div data-state="open" className="ov-quick ov-backdrop absolute inset-0" onClick={onClose} />
            <div
              role="dialog"
              aria-modal="true"
              aria-label="Search and go to"
              data-state="open"
              className="ov-quick relative flex max-h-[76dvh] w-full max-w-[600px] flex-col overflow-hidden rounded-2xl bg-surface shadow-[var(--shadow-pop)] ring-1 ring-line"
            >
              <div className="flex items-center gap-3 border-b border-line px-4">
                <Search className="size-4 shrink-0 text-fg-3" aria-hidden />
                <input
                  ref={input}
                  aria-label="Search claims, stages, documents and actions"
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  onKeyDown={onKey}
                  role="combobox"
                  aria-expanded
                  aria-autocomplete="list"
                  aria-controls={`${uid}-list`}
                  aria-activedescendant={ordered.length ? `${uid}-${active}` : undefined}
                  placeholder={claimId ? `Search claims, or ${claimId}'s stages and documents` : "Search claims, pages and actions"}
                  className="h-12 min-w-0 flex-1 bg-transparent text-[14px] text-fg outline-none placeholder:text-fg-3"
                />
                <kbd className="kbd max-sm:hidden">Esc</kbd>
              </div>
              <div id={`${uid}-list`} role="listbox" aria-label="Results" className="min-h-0 flex-1 overflow-y-auto p-2 scroll-thin">
                {ordered.length === 0 && (
                  <p className="px-3 py-10 text-center text-[13px] text-fg-3">
                    {loading ? "Loading…" : <>Nothing matches “{q}”. Try a claim number, an insured’s name or a stage.</>}
                  </p>
                )}
                {GROUPS.map((g) => {
                  const rows = ordered.filter((it) => it.group === g);
                  if (!rows.length) return null;
                  return (
                    <div key={g} role="group" aria-labelledby={`${uid}-g-${g}`} className="pb-1">
                      <div id={`${uid}-g-${g}`} className="flex items-center gap-1.5 px-3 pt-2 pb-1 text-[11.5px] font-medium text-fg-3">
                        {g === "recent" && <History className="size-3" aria-hidden />}
                        {g === "claim" && claim.data ? `This claim · ${claim.data.id}` : GROUP_LABEL[g]}
                      </div>
                      {rows.map((it) => {
                        i += 1;
                        const n = i;
                        const on = n === active;
                        return (
                          <div
                            key={it.id}
                            id={`${uid}-${n}`}
                            role="option"
                            aria-selected={on}
                            onMouseMove={() => active !== n && setActive(n)}
                            onClick={() => it.run()}
                            className={cx(
                              "flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-[13.5px]",
                              on ? "bg-surface-3 text-fg" : "text-fg-2",
                            )}
                          >
                            <span className={cx("grid w-6 shrink-0 place-items-center [&>svg]:size-4", on ? "text-fg-2" : "text-fg-3")}>{it.icon}</span>
                            <span className="min-w-0 flex-1">
                              <span className="block truncate font-medium text-fg">{it.label}</span>
                              {it.sub && <span className="block truncate text-[12px] text-fg-3">{it.sub}</span>}
                            </span>
                            {it.right && <span className="shrink-0">{it.right}</span>}
                            {it.keys && (
                              <span className="flex shrink-0 items-center gap-1 max-sm:hidden" aria-hidden>
                                {it.keys.map((k) => (
                                  <kbd key={k} className="kbd">
                                    {k}
                                  </kbd>
                                ))}
                              </span>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  );
                })}
              </div>
              <div className="flex items-center gap-3 border-t border-line bg-surface-2 px-4 py-2 text-[11.5px] text-fg-3 max-sm:hidden">
                <span className="flex items-center gap-1">
                  <kbd className="kbd">↑</kbd>
                  <kbd className="kbd">↓</kbd> move
                </span>
                <span className="flex items-center gap-1">
                  <kbd className="kbd">Enter</kbd> open
                </span>
                <span className="ml-auto flex items-center gap-1">
                  <kbd className="kbd">?</kbd> all shortcuts · <kbd className="kbd">{MOD} K</kbd> anywhere
                </span>
              </div>
            </div>
          </div>,
          document.body,
        )}
    </>
  );
}
