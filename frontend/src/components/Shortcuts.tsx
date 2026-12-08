import { Fragment, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { Keyboard } from "lucide-react";
import { useAuth } from "../auth";
import { listHref, plainKey, setShortcutsOn, useShortcutsOn } from "../navstate";
import { useHotkey, usePresence } from "./motion";
import { cx, Modal } from "./ui";

/* Keyboard shortcuts (27 Nov 2026): "?" lists them, "/" opens search, G then a letter goes to a page (Linear, GitHub,
 * Gmail), J and K step through claims (ClaimPager). Single keys can be switched off (WCAG 2.1.4); Ctrl/Cmd+K always
 * works. Every shortcut is also a visible button or link: the keys only make it faster. */

export const MAC = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.userAgent);
export const MOD = MAC ? "⌘" : "Ctrl";

export type GoTarget = { key: string; label: string; to: string; claim?: boolean };

/** Where G then a letter goes from here: the app's pages and, on a claim, its Brief, Documents and Photos. */
export function useGoTargets(): GoTarget[] {
  const { can } = useAuth();
  const { pathname } = useLocation();
  const m = pathname.match(/^\/claims\/([^/]+)/);
  const out: GoTarget[] = [
  ];
  if (can("portfolio.view")) out.push({ key: "l", label: "Leadership Dashboard", to: "/leadership" });
  out.push({ key: "w", label: "Claims Workbench", to: listHref() });
  if (can("claim.create")) out.push({ key: "i", label: "Claim Intake", to: "/intake" });
  out.push({ key: "t", label: "Audit Trail", to: "/audit" });
  if (can("admin.manage")) out.push({ key: "a", label: "Admin", to: "/admin" });
  if (m) {
    const base = `/claims/${m[1]}`;
    out.push(
      { key: "b", label: "Brief", to: base, claim: true },
      { key: "d", label: "Documents", to: `${base}/documents`, claim: true },
      { key: "p", label: "Photos", to: `${base}/photos`, claim: true },
    );
  }
  return out;
}

/** "?" and "/" and the G sequences. While a G waits for its letter (1.5 s), `going` is true and a hint shows. */
export function useGlobalKeys({ openSearch, openSheet }: { openSearch: () => void; openSheet: () => void }) {
  const nav = useNavigate();
  const targets = useGoTargets();
  const [going, setGoing] = useState(false);
  const timer = useRef(0);
  const stop = () => {
    window.clearTimeout(timer.current);
    setGoing(false);
  };
  useEffect(() => () => window.clearTimeout(timer.current), []);

  useHotkey(
    (e) => (e.key === "?" || e.key === "/") && plainKey(e),
    (e) => {
      e.preventDefault();
      stop();
      if (e.key === "?") openSheet();
      else openSearch();
    },
  );
  useHotkey(
    (e) => (going ? !e.ctrlKey && !e.metaKey && !e.altKey && e.key !== "Shift" : e.key === "g" && !e.shiftKey && plainKey(e)),
    (e) => {
      if (!going) {
        e.preventDefault();
        setGoing(true);
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => setGoing(false), 1500);
        return;
      }
      const t = targets.find((x) => x.key === e.key.toLowerCase());
      stop();
      if (t) {
        e.preventDefault();
        nav(t.to);
      }
    },
  );
  return { going, targets };
}

/** The small "G then …" card that shows while a G waits for its letter. */
export function GoHint({ show, targets }: { show: boolean; targets: GoTarget[] }) {
  const p = usePresence(show, 120);
  if (!p.mounted) return null;
  return (
    <div
      role="status"
      data-state={p.state}
      className="ov-quick pointer-events-none fixed bottom-[calc(1rem+var(--bottom-nav,0px))] left-1/2 z-[85] w-max max-w-[calc(100vw-2rem)] -translate-x-1/2"
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-xl bg-surface px-3.5 py-2.5 text-[12.5px] text-fg-2 shadow-[var(--shadow-pop)] ring-1 ring-line">
        <span className="flex items-center gap-1.5 text-fg-3">
          <span className="kbd">G</span> then
        </span>
        {targets.map((t) => (
          <span key={t.key} className="inline-flex items-center gap-1.5">
            <span className="kbd">{t.key.toUpperCase()}</span>
            {t.label}
          </span>
        ))}
      </div>
    </div>
  );
}

/** On/off for single-key shortcuts: in the account menu and in the shortcut list. */
export function ShortcutSwitch({ className }: { className?: string }) {
  const on = useShortcutsOn();
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      onClick={() => setShortcutsOn(!on)}
      className={cx(
        "flex w-full items-center gap-3 rounded-lg px-1.5 py-1 text-left focus-visible:outline-2 focus-visible:outline-accent",
        className,
      )}
    >
      <span className="min-w-0 flex-1">
        <span className="block text-[13px] font-medium text-fg">Single-key shortcuts</span>
        <span className="block text-[11.5px] leading-snug text-fg-3">/ ? J K and G then a letter. {MOD} K always works.</span>
      </span>
      <span
        aria-hidden
        className={cx(
          "relative h-5 w-9 shrink-0 rounded-full transition-colors duration-200",
          on ? "bg-accent-solid" : "bg-line-2",
        )}
      >
        <span
          className={cx(
            "absolute top-0.5 left-0.5 size-4 rounded-full bg-[#fff] shadow-[0_1px_2px_rgb(0_0_0/0.25)] transition-transform duration-200 ease-out-soft",
            on && "translate-x-4",
          )}
        />
      </span>
    </button>
  );
}

type Row = { keys: string[][]; text: string; single?: boolean; sep?: string };

/** "?": every shortcut for where you are, grouped; single-key ones dim while they are switched off. */
export function ShortcutSheet({ open, onClose }: { open: boolean; onClose: () => void }) {
  const on = useShortcutsOn();
  const targets = useGoTargets();
  const groups: { title: string; rows: Row[] }[] = [
    {
      title: "Anywhere",
      rows: [
        { keys: [[MOD, "K"]], text: "Search claims, stages, documents and actions" },
        { keys: [["/"]], text: "Search", single: true },
        { keys: [["?"]], text: "This list", single: true },
        ...targets.filter((t) => !t.claim).map((t) => ({ keys: [["G"], [t.key.toUpperCase()]], sep: "then", text: `Go to ${t.label}`, single: true })),
        { keys: [["Esc"]], text: "Close a dialog, menu or search" },
      ],
    },
    {
      title: "On a claim",
      rows: [
        { keys: [["J"]], text: "Next claim in your list", single: true },
        { keys: [["K"]], text: "Previous claim in your list", single: true },
        { keys: [["G"], ["B"]], sep: "then", text: "Brief", single: true },
        { keys: [["G"], ["D"]], sep: "then", text: "Documents", single: true },
        { keys: [["G"], ["P"]], sep: "then", text: "Photos", single: true },
      ],
    },
    {
      title: "Photos and documents",
      rows: [{ keys: [["←"], ["→"]], text: "Previous or next photo, or page" }],
    },
    {
      // calm review (1 Dec 2026): once an item in a stage's review list has the focus (clicked or tabbed to)
      title: "Review lists",
      rows: [
        { keys: [["N"]], text: "Go to the next open item", single: true },
        { keys: [["J"], ["K"]], text: "Next or previous item, once an item is selected", single: true },
        { keys: [["O"]], text: "Open or close the item's proof", single: true },
        { keys: [["A"]], text: "Accept (Undo shows for 10 seconds)", single: true },
        { keys: [["R"]], text: "Reject, with a reason", single: true },
        { keys: [["I"]], text: "Request information", single: true },
        { keys: [["U"]], text: "Reopen a decided item", single: true },
      ],
    },
    {
      // disc-v1 (1 Dec 2026): J and K keep stepping through claims until a card has the focus
      title: "Discrepancies on Supporting",
      rows: [
        { keys: [["J"], ["K"]], text: "Next or previous card, once a card is selected", single: true },
        { keys: [["O"]], text: "Open the selected card's photo or page", single: true },
      ],
    },
  ];
  return (
    <Modal open={open} onClose={onClose} title="Keyboard shortcuts" icon={<Keyboard className="size-4" />} width="max-w-2xl">
      <div className="grid gap-x-8 gap-y-5 sm:grid-cols-2 sm:grid-rows-[auto_auto_1fr]">
        {groups.map((g, gi) => (
          <section key={g.title} className={cx(gi === 0 && "sm:row-span-3")}>
            <h4 className="mb-1.5 text-[12px] font-medium text-fg-3">{g.title}</h4>
            <dl className="divide-y divide-line">
              {g.rows.map((r) => (
                <div key={r.text} className={cx("flex items-center gap-3 py-1.5", r.single && !on && "opacity-45")}>
                  <dt className="min-w-0 flex-1 text-[13px] text-fg-2">{r.text}</dt>
                  <dd className="flex shrink-0 items-center gap-1 text-[11px] text-fg-3">
                    {r.keys.map((combo, i) => (
                      <Fragment key={i}>
                        {i > 0 && r.sep && <span className="px-0.5">{r.sep}</span>}
                        {combo.map((k) => (
                          <kbd key={k} className="kbd min-w-6 py-0.5 text-[11px]">
                            {k}
                          </kbd>
                        ))}
                      </Fragment>
                    ))}
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        ))}
      </div>
      <div className="mt-5 rounded-xl bg-surface-2 p-2 ring-1 ring-line ring-inset">
        <ShortcutSwitch />
      </div>
    </Modal>
  );
}
