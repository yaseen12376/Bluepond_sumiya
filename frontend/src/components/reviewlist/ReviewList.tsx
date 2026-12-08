import { Component, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";
import { ArrowRight, Check, ChevronDown, Ellipsis, Hourglass, RotateCcw, X } from "lucide-react";
import { ago, money, titleCase } from "../../format";
import { useDisposition, useDocs, useGroupDisposition } from "../../hooks";
import { plainKey } from "../../navstate";
import { prefersReducedMotion, vars } from "../motion";
import type { FindingT, Ref } from "../../types";
import { RefCrop } from "../Compare";
import { SourceButton, useEvidence } from "../Evidence";
import { DISPOSITIONS, DispositionDialog, OriginChip, quoted, type DispStatus } from "../review";
import { TechRef } from "../TechRef";
import { Button, Disclosure, Menu, Modal, ReasonModal, btnClass, cx, type MenuItemT } from "../ui";
import { decisionOf, findingRow, type ReviewGroupVM, type ReviewRowVM, type RowDecision, type RowTone, type WaitingVM } from "./model";

/* Calm review (1 Dec 2026, the user's choices): one column; one line per open item with quiet ✓ ✕ ⋯; a click opens the
 * proof and the labelled decisions under the line, one row at a time; decided items fold into "Decided (n)"; groups
 * that share a reason get "Accept all" and "Reject all". ✓ accepts at once (Undo in the toast); every other decision
 * asks for a reason. Keys, once a row has the focus: J/K step, O opens, A accepts, R rejects, I asks for information,
 * U reopens a decided row. J and K step through claims everywhere else (ClaimPager). */

const DOT: Record<RowTone, string> = { danger: "bg-danger", warn: "bg-warn", accent: "bg-accent", muted: "bg-fg-3" };
const MORE: DispStatus[] = ["waived", "unable_to_verify", "not_applicable"];
const NO_FINDING = { id: "", title: "" };
/** A quiet icon button: 44 px to tap on a phone, 32 px with a pointer. */
const QBTN =
  "press inline-flex size-11 items-center justify-center rounded-lg text-fg-3 hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-40 sm:size-8 [&_svg]:size-4";
/** The row's line. A narrow list (a phone, or the claim's side drawer: the list's own width decides, a container query):
 *  the name (up to two lines, over the buttons too), the amount and the caret, then the reason (up to two lines) beside
 *  the buttons. Wider: one line. The caret (down, up when open) is the one sign that a row opens in place (NN/g,
 *  accordion icons); a row that goes to another page has none. */
const LINE = cx(
  "grid cursor-pointer items-center gap-x-2 gap-y-0.5 px-4 py-2 transition-colors hover:bg-surface-2 @xl:gap-x-3",
  "grid-cols-[10px_minmax(0,1fr)_auto_auto_16px] [grid-template-areas:'dot_name_name_amt_chev'_'._why_act_act_act']",
  "@xl:grid-cols-[10px_minmax(0,max-content)_minmax(0,1fr)_auto_auto_16px] @xl:[grid-template-areas:'dot_name_why_amt_act_chev']",
);
/** An id for a row's panel (aria-controls): keys are server ids, made safe for an id attribute. */
const panelId = (key: string) => `rv-panel-${key.replace(/[^\w-]/g, "_")}`;

/** "Accepted by Sam Taylor · 2h ago · “reason” · $120.00 deducted" */
export function decisionText(d: RowDecision): string {
  const head = [d.label + (d.by ? ` by ${d.by}` : ""), d.at ? ago(d.at) : null].filter(Boolean).join(" · ");
  return head + quoted(d.reason) + (d.amount ? ` · ${money(d.amount, true)} deducted` : "");
}

const labelOf = (r: ReviewRowVM) => r.full ?? (typeof r.name === "string" ? r.name : "this item");
/** The decision line a row shows while its decision is saved and the page's data has not caught up yet. */
const justDecided = (status: string, deduct?: boolean): RowDecision =>
  decisionOf({ status, disposition: { by: "you", at: new Date().toISOString(), reason: null, treatment: deduct ? "adjust" : null } }) ?? {
    label: "Decided",
    by: "you",
  };
/** A dialog names the item by its short name; the full title is in the opened row. */
const dialogFinding = (r: ReviewRowVM) => (r.finding ? { ...r.finding, title: typeof r.name === "string" ? r.name : r.finding.title } : NO_FINDING);

type Ctx = {
  canAct: boolean;
  quick: boolean;
  /** wide screens (5 Dec 2026): the selected row's sources and decisions sit in a panel beside the list, not under it */
  docked: boolean;
  openKey: string | null;
  lit: string | null;
  folds: Record<string, boolean>;
  toggle: (key: string) => void;
  accept: (r: ReviewRowVM) => void;
  reject: (r: ReviewRowVM) => void;
  ask: (r: ReviewRowVM, status: DispStatus, deduct?: boolean) => void;
  askGroup: (g: ReviewGroupVM, status: "accepted" | "rejected", ids: string[]) => void;
  setFold: (group: string, open: boolean) => void;
  /** the claim's photos (document ids): a finding citing one shows its thumbnail on the row (7 Dec 2026) */
  photos: Set<string>;
};

export function ReviewList({
  claimId,
  groups,
  canAct,
  quick,
  waiting,
  empty,
  className,
  guided,
  dock,
}: {
  claimId: string;
  groups: ReviewGroupVM[];
  canAct: boolean;
  /** the server takes an accept with no reason and group decisions (model.quickOn) */
  quick: boolean;
  /** notices that are not decisions: no buttons, outside the count */
  waiting?: WaitingVM[];
  /** shown when there is no row and nothing waiting */
  empty?: ReactNode;
  className?: string;
  /** Guided review (5 Dec 2026, the user's choice for Supporting): each group is a numbered problem in the page's order
   *  (biggest first), one open at a time, with "Next problem". Rows, decisions and keys are the same as the calm list. */
  guided?: boolean;
  /** Claim pages (5 Dec 2026): on a wide screen the selected row's sources, proof and decisions sit in a sticky panel
   *  beside the list (the first open row is selected), instead of opening under the row. Narrower screens are as before. */
  dock?: boolean;
}) {
  const listRef = useRef<HTMLDivElement>(null);
  const docList = useDocs(claimId);
  const photoIds = useMemo(() => new Set((docList.data ?? []).filter((d) => d.doc_type === "photo").map((d) => d.id)), [docList.data]);
  const wide = useMedia("(min-width: 1280px)");
  const docked = !!dock && wide;
  const [params] = useSearchParams();
  const { hash } = useLocation();
  const nav = useNavigate();
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [lit, setLit] = useState<string | null>(null);
  const [settled, setSettled] = useState<Record<string, RowDecision>>({});
  const [folds, setFolds] = useState<Record<string, boolean>>({});
  // guided: the open problem (a group's key); null follows the first one with an open row, CLOSED shows none open
  const [step, setStep] = useState<string | null>(null);
  const [ask, setAsk] = useState<{ row: ReviewRowVM; status: DispStatus; deduct?: boolean } | null>(null);
  const [groupAsk, setGroupAsk] = useState<{ group: ReviewGroupVM; status: "accepted" | "rejected"; ids: string[] } | null>(null);
  const disp = useDisposition(claimId);
  const group = useGroupDisposition(claimId);

  // A decision made here folds its row at once, so the list moves when the person acts, not a moment later under their
  // pointer. The page's data says so after a beat (the claim's count first, the stage's own view after it); until then
  // the row waits in "Decided" with its buttons off.
  const shown = useMemo(
    () =>
      groups
        .filter((g) => g.rows.length)
        .map((g) =>
          g.rows.some((r) => r.open && settled[r.key])
            ? { ...g, rows: g.rows.map((r) => (r.open && settled[r.key] ? { ...r, open: false, decision: settled[r.key], saving: true } : r)) }
            : g,
        ),
    [groups, settled],
  );
  const flat = useMemo(() => shown.flatMap((g) => g.rows.map((r) => ({ r, g }))), [shown]);
  // the open rows in the order they are drawn: where the focus goes after a decision
  const openOrder = useMemo(() => shown.flatMap((g) => g.rows.filter((r) => r.open).map((r) => r.key)), [shown]);

  const focusRow = (key: string | null | undefined) => {
    if (!key) return;
    // docked: the row with the focus is the one the panel shows, so J and K carry the panel with them
    if (docked) setOpenKey(key);
    // guided: the row's problem opens first, so the row is drawn when the focus goes to it
    if (guided) {
      const gk = flat.find((x) => x.r.key === key)?.g.key;
      if (gk) setStep(gk);
    }
    requestAnimationFrame(() => {
      const el = listRef.current?.querySelector<HTMLElement>(`[data-rv-key="${CSS.escape(key)}"]`);
      el?.querySelector<HTMLElement>("[data-rv-main]")?.focus({ preventScroll: true });
      el?.scrollIntoView({ block: "nearest", behavior: prefersReducedMotion() ? "auto" : "smooth" });
    });
  };
  /** The group's heading takes the focus when its last open row is decided, so the focus is never dropped to the page. */
  const focusHead = (groupKey: string | undefined) =>
    requestAnimationFrame(() =>
      listRef.current?.querySelector<HTMLElement>(groupKey ? `[data-rv-head="${CSS.escape(groupKey)}"]` : "[data-rv-head]")?.focus({ preventScroll: true }),
    );
  /** After a decision the row folds into "Decided": the next open row takes the focus (else the one before it, else the
   *  group's heading), and opens if this one was open. */
  const moveOn = (key: string) => {
    const i = openOrder.indexOf(key);
    const next = openOrder[i + 1] ?? openOrder[i - 1] ?? null;
    if (openKey === key) setOpenKey(next);
    if (next) focusRow(next);
    else focusHead(flat.find((x) => x.r.key === key)?.g.key);
  };
  const unsettle = (keys: string[]) =>
    setSettled((s) => (keys.some((k) => k in s) ? Object.fromEntries(Object.entries(s).filter(([k]) => !keys.includes(k))) : s));
  /** Fold rows whose decision is saved (or being saved). Should the page's data never catch up (a failed refresh), after
   *  15 s the row shows what the page last said. */
  const settle = (keys: string[], d: RowDecision) => {
    if (!keys.length) return;
    setSettled((s) => ({ ...s, ...Object.fromEntries(keys.map((k) => [k, d])) }));
    window.setTimeout(() => unsettle(keys), 15000);
  };
  // the page's data caught up (the row is decided there, or gone): its own decision line takes over
  useEffect(() => {
    const keys = Object.keys(settled);
    if (!keys.length) return;
    const stillOpen = new Set(groups.flatMap((g) => g.rows.filter((r) => r.open).map((r) => r.key)));
    const caught = keys.filter((k) => !stillOpen.has(k));
    if (caught.length) unsettle(caught);
  }, [groups, settled]);

  const ctx: Ctx = {
    canAct,
    quick,
    photos: photoIds,
    docked,
    openKey,
    lit,
    folds,
    // docked, a click selects (the panel always shows a row); in place, a second click folds the row again
    toggle: (key) => setOpenKey((o) => (docked ? key : o === key ? null : key)),
    accept: (r) => {
      if (r.own?.accept) {
        // a page's own decision: it folds only when it saves at once (a promise); one that opens a dialog stays put
        const saving = r.own.accept();
        if (!saving) return;
        moveOn(r.key);
        settle([r.key], { label: r.own.acceptedLabel ?? "Confirmed", by: "you", at: new Date().toISOString() });
        saving.catch(() => unsettle([r.key]));
        return;
      }
      if (!r.finding) return;
      if (!quick) return setAsk({ row: r, status: "accepted" });
      moveOn(r.key);
      settle([r.key], justDecided("accepted"));
      // one promise per row: a second accept made before this one returns must not take this row's error path away
      disp.mutateAsync({ id: r.finding.id, status: "accepted", prev: r.finding.status, label: labelOf(r) }).catch(() => unsettle([r.key]));
    },
    reject: (r) => {
      if (r.own?.reject) return r.own.reject();
      if (r.finding) setAsk({ row: r, status: "rejected" });
    },
    ask: (r, status, deduct) => {
      if (status === "open" && r.own?.reopen) return r.own.reopen();
      if (r.finding) setAsk({ row: r, status, deduct });
    },
    askGroup: (g, status, ids) => {
      group.reset(); // an earlier group's error is not this one's
      setGroupAsk({ group: g, status, ids });
    },
    setFold: (g, o) => setFolds((f) => ({ ...f, [g]: o })),
  };

  // keys: on document, so they run before the claim pager's window listener and keep J and K inside the list
  const onKey = useRef<(e: KeyboardEvent) => void>(() => {});
  const gAt = useRef(0);
  onKey.current = (e) => {
    const k = e.key.toLowerCase();
    // "G then I" (Intake) and "G then A" (Admin) go to a page: the letter after a G is never a decision
    if (e.key === "g" && !e.shiftKey && plainKey(e)) {
      gAt.current = Date.now();
      return;
    }
    if (Date.now() - gAt.current < 1500) {
      gAt.current = 0;
      return;
    }
    if (k.length !== 1 || !"jkoariun".includes(k) || e.shiftKey || !plainKey(e)) return;
    const list = listRef.current;
    if (!list) return;
    const active = document.activeElement as HTMLElement | null;
    const visible = () => Array.from(list.querySelectorAll<HTMLElement>("[data-rv-key]")).filter((el) => !el.closest("[inert]"));
    const rowEl = active?.closest<HTMLElement>("[data-rv-key]");
    const inList = !!rowEl && list.contains(rowEl);
    // N: the next open item, from anywhere on the page (the first list on the page answers when none has the focus)
    if (k === "n") {
      const first = document.querySelector("[data-rv-list][data-rv-has-open]");
      if (!inList && first !== list) return;
      const open = visible().filter((el) => el.dataset.rvOpenRow !== undefined);
      const to = inList ? (open.find((el) => rowEl.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) ?? open[0]) : open[0];
      if (!to) return;
      e.preventDefault();
      return focusRow(to.dataset.rvKey);
    }
    if (!inList) {
      // the focus is on a group's heading (its last item was just decided): J and K step on into the rows around it
      if ((k === "j" || k === "k") && active && list.contains(active)) {
        const rows = visible();
        const to =
          k === "j"
            ? rows.find((el) => active.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)
            : rows.reverse().find((el) => active.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_PRECEDING);
        if (to) {
          e.preventDefault();
          focusRow(to.dataset.rvKey);
        }
      }
      return;
    }
    const r = flat.find((x) => x.r.key === rowEl.dataset.rvKey)?.r;
    if (!r) return;
    e.preventDefault();
    if (k === "j" || k === "k") {
      const rows = visible();
      return focusRow(rows[rows.indexOf(rowEl) + (k === "j" ? 1 : -1)]?.dataset.rvKey);
    }
    if (k === "o") return r.go ? nav(r.go.to) : ctx.toggle(r.key);
    if (!canAct || r.saving) return;
    if (r.open && k === "a") return ctx.accept(r);
    if (r.open && k === "r") return ctx.reject(r);
    if (r.open && k === "i" && r.finding?.status === "open") return ctx.ask(r, "under_review");
    if (!r.open && k === "u" && (r.finding || r.own?.reopen)) return ctx.ask(r, "open");
  };
  useEffect(() => {
    const fn = (e: KeyboardEvent) => onKey.current(e);
    document.addEventListener("keydown", fn);
    return () => document.removeEventListener("keydown", fn);
  }, []);

  // a deep link (?item=<key>, or #<anchor> from a Brief card or a shared link) opens its row, scrolled to and outlined
  const item = params.get("item");
  const anchor = hash.length > 1 ? decodeURIComponent(hash.slice(1)) : null;
  const target = flat.find(({ r }) => (item && r.key === item) || (anchor && r.anchor === anchor));
  const targetKey = target?.r.key ?? null;
  const targetGroup = target && !target.r.open ? target.g.key : null;
  const targetProblem = guided ? (target?.g.key ?? null) : null;
  const handled = useRef<string | null>(null);
  useEffect(() => {
    const id = `${targetKey}|${item}|${anchor}`;
    if (!targetKey || handled.current === id) return;
    handled.current = id;
    setOpenKey(targetKey);
    if (targetProblem) setStep(targetProblem);
    if (targetGroup) setFolds((f) => ({ ...f, [targetGroup]: true }));
    setLit(targetKey);
    window.setTimeout(() => {
      const el = listRef.current?.querySelector<HTMLElement>(`[data-rv-key="${CSS.escape(targetKey)}"]`);
      el?.querySelector<HTMLElement>("[data-rv-main]")?.focus({ preventScroll: true });
      el?.scrollIntoView({ block: "center", behavior: prefersReducedMotion() ? "auto" : "smooth" });
    }, 120);
    window.setTimeout(() => setLit((l) => (l === targetKey ? null : l)), 2400);
  }, [targetKey, targetGroup, targetProblem, item, anchor]);

  // docked: the panel shows the selected row, the first open one until the person picks another
  useEffect(() => {
    if (!docked || (openKey && flat.some((x) => x.r.key === openKey))) return;
    setOpenKey(openOrder[0] ?? null);
  }, [docked, openKey, flat, openOrder]);
  const picked = docked ? flat.find((x) => x.r.key === openKey) : undefined;

  if (!flat.length && !waiting?.length) return <>{empty}</>;
  const body = (
    <>
      {guided ? (
        <Problems
          groups={shown}
          step={step}
          ctx={ctx}
          onStep={(g) => {
            setStep(g ? g.key : CLOSED);
            if (!g) return;
            // a problem of one item opens it: its proof is the next thing to read
            const rows = g.rows.filter((r) => r.open);
            if (rows.length === 1 || (docked && rows.length)) setOpenKey(rows[0].key);
          }}
          onNext={(g) => {
            setStep(g.key);
            const rows = g.rows.filter((r) => r.open);
            if (rows.length === 1 || (docked && rows.length)) setOpenKey(rows[0].key);
            requestAnimationFrame(() => {
              const h = listRef.current?.querySelector<HTMLElement>(`[data-rv-head="${CSS.escape(g.key)}"]`);
              h?.focus({ preventScroll: true });
              h?.scrollIntoView({ block: "nearest", behavior: prefersReducedMotion() ? "auto" : "smooth" });
            });
          }}
        />
      ) : (
        shown.map((g, gi) => <ReviewGroup key={g.key} g={g} gi={gi} ctx={ctx} />)
      )}
      {waiting && waiting.length > 0 && <WaitingOn items={waiting} />}
    </>
  );
  return (
    <div
      ref={listRef}
      data-rv-list
      data-rv-docked={docked || undefined}
      data-rv-has-open={openOrder.length > 0 || undefined}
      className={cx(docked ? "grid grid-cols-[minmax(0,1fr)_minmax(400px,44%)] items-start gap-5" : "@container space-y-6", className)}
    >
      {docked ? (
        <>
          <div className="@container min-w-0 space-y-6">{body}</div>
          <DockPanel hit={picked} ctx={ctx} claimId={claimId} />
        </>
      ) : (
        body
      )}
      <DispositionDialog
        claimId={claimId}
        finding={ask ? dialogFinding(ask.row) : NO_FINDING}
        status={ask?.status ?? null}
        deduct={ask?.deduct}
        quick={quick}
        onClose={() => setAsk(null)}
        onDecided={() => {
          if (!ask) return;
          moveOn(ask.row.key);
          // a request for information keeps the item open; every other decision closes it
          if (ask.status !== "under_review" && ask.status !== "open") settle([ask.row.key], justDecided(ask.status, ask.deduct));
        }}
      />
      <GroupDecide
        ask={groupAsk}
        busy={group.isPending}
        error={groupAsk ? group.error : null}
        onClose={() => {
          setGroupAsk(null);
          group.reset();
        }}
        onConfirm={(reason) => {
          if (!groupAsk) return;
          const g = groupAsk.group;
          group.mutate(
            { ids: groupAsk.ids, status: groupAsk.status, reason },
            {
              onSuccess: (d) => {
                setGroupAsk(null);
                const done = new Set(d.done.map((f) => f.id));
                settle(
                  g.rows.filter((r) => r.open && r.finding && done.has(r.finding.id)).map((r) => r.key),
                  justDecided(groupAsk.status),
                );
                const mine = new Set(g.rows.map((r) => r.key));
                if (openKey && mine.has(openKey)) setOpenKey(null);
                const last = Math.max(...openOrder.map((k, i) => (mine.has(k) ? i : -1)));
                const next = openOrder.slice(last + 1).find((k) => !mine.has(k)) ?? openOrder.find((k) => !mine.has(k));
                if (next) focusRow(next);
                else focusHead(g.key);
              },
            },
          );
        }}
      />
    </div>
  );
}

function ReviewGroup({ g, gi, ctx }: { g: ReviewGroupVM; gi: number; ctx: Ctx }) {
  const open = g.rows.filter((r) => r.open);
  const decided = g.rows.filter((r) => !r.open);
  const ids = open.flatMap((r) => (r.finding ? [r.finding.id] : []));
  const bulk = ctx.canAct && ctx.quick && !!g.bulk && ids.length >= 2 && ids.length === open.length;
  return (
    <section aria-label={g.label} className="reveal" style={vars({ "--i": Math.min(gi, 6) })}>
      <header className="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1 px-1">
        <h3
          tabIndex={-1}
          data-rv-head={g.key}
          className="min-w-0 rounded-sm text-[13.5px] font-semibold tracking-[-0.005em] text-fg outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
        >
          {g.label}
        </h3>
        <span className="text-[12.5px] whitespace-nowrap text-fg-3 tabular">
          {open.length ? (g.openLabel ?? `${open.length} open`) : "All decided"}
          {/* a group of one says its amount on the row only */}
          {g.total && Number(g.total) !== 0 && g.rows.length > 1 ? (
            <>
              {" · "}
              <span className="num font-medium text-fg-2">{money(g.total, true)}</span>
              {g.totalNote ? ` ${g.totalNote}` : ""}
            </>
          ) : null}
        </span>
        {bulk && (
          <span className="ml-auto flex items-center gap-1 max-sm:order-last max-sm:-ml-2">
            <Button size="sm" variant="ghost" className="max-sm:h-11" onClick={() => ctx.askGroup(g, "accepted", ids)}>
              <Check className="size-3.5 text-ok" aria-hidden /> Confirm all {ids.length}
            </Button>
            <Button size="sm" variant="ghost" className="max-sm:h-11" onClick={() => ctx.askGroup(g, "rejected", ids)}>
              <X className="size-3.5" aria-hidden /> Resolve all
            </Button>
          </span>
        )}
        {g.shared && <div className="basis-full text-[12.5px] text-pretty text-fg-3">{g.shared}</div>}
      </header>
      {open.length > 0 && (
        <ul className="card divide-y divide-line overflow-hidden">
          {open.map((r, i) => (
            <ReviewRow key={r.key} r={r} i={i} ctx={ctx} />
          ))}
        </ul>
      )}
      {decided.length > 0 && (
        <Disclosure
          plain
          title={`Decided (${decided.length})`}
          open={ctx.folds[g.key]}
          onOpenChange={(o) => ctx.setFold(g.key, o)}
          className={open.length ? "mt-1" : ""}
        >
          <ul className="card divide-y divide-line overflow-hidden">
            {decided.map((r, i) => (
              <ReviewRow key={r.key} r={r} i={i} ctx={ctx} />
            ))}
          </ul>
        </Disclosure>
      )}
    </section>
  );
}

/** guided: no problem open (the person folded the open one) */
const CLOSED = "(none open)";
const BADGE: Record<RowTone, string> = {
  danger: "bg-danger-soft text-danger",
  warn: "bg-warn-soft text-warn",
  accent: "bg-accent-soft text-accent",
  muted: "bg-surface-3 text-fg-2",
};

/** Guided review: every group is a numbered problem, in the page's order (biggest first), one open at a time. A problem
 *  with nothing left open shows a check in place of its number and keeps its place, so the numbers never shift under
 *  the person; "Next problem" goes to the next one still open (round to the first when it was the last). */
function Problems({
  groups,
  step,
  ctx,
  onStep,
  onNext,
}: {
  groups: ReviewGroupVM[];
  step: string | null;
  ctx: Ctx;
  onStep: (g: ReviewGroupVM | null) => void;
  onNext: (g: ReviewGroupVM) => void;
}) {
  const hasOpen = (g: ReviewGroupVM) => g.rows.some((r) => r.open);
  const current = step === CLOSED ? null : step && groups.some((g) => g.key === step) ? step : (groups.find(hasOpen)?.key ?? null);
  return (
    <ol className="space-y-2">
      {groups.map((g, i) => {
        const at = g.key === current;
        const next = groups.slice(i + 1).find(hasOpen) ?? groups.slice(0, i).find(hasOpen);
        const n = next ? groups.indexOf(next) + 1 : 0;
        return (
          <Problem
            key={g.key}
            g={g}
            n={i + 1}
            current={at}
            ctx={ctx}
            next={next ? { n, back: n < i + 1 } : null}
            onToggle={() => onStep(at ? null : g)}
            onNext={() => next && onNext(next)}
          />
        );
      })}
    </ol>
  );
}

function Problem({
  g,
  n,
  current,
  next,
  ctx,
  onToggle,
  onNext,
}: {
  g: ReviewGroupVM;
  n: number;
  current: boolean;
  next: { n: number; back: boolean } | null;
  ctx: Ctx;
  onToggle: () => void;
  onNext: () => void;
}) {
  const open = g.rows.filter((r) => r.open);
  const decided = g.rows.filter((r) => !r.open);
  const ids = open.flatMap((r) => (r.finding ? [r.finding.id] : []));
  const bulk = ctx.canAct && ctx.quick && !!g.bulk && ids.length >= 2 && ids.length === open.length;
  const done = open.length === 0;
  const body = `rv-problem-${g.key.replace(/[^w-]/g, "_")}`;
  const amount = g.total && Number(g.total) !== 0 ? g.total : null;
  return (
    <li
      className={cx("card reveal overflow-hidden transition-shadow duration-200", current && "ring-1 ring-line-2")}
      style={vars({ "--i": Math.min(n - 1, 6) })}
    >
      <h3>
        <button
          type="button"
          data-rv-head={g.key}
          aria-expanded={current}
          aria-controls={body}
          onClick={onToggle}
          className="grid w-full cursor-pointer grid-cols-[28px_minmax(0,1fr)_auto_16px] items-center gap-x-3 px-4 py-3 text-left outline-none transition-colors hover:bg-surface-2 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent"
        >
          <span
            aria-hidden
            className={cx(
              "num grid size-7 place-items-center self-start rounded-full text-[12.5px] font-semibold transition-colors",
              done ? "bg-ok-soft text-ok" : current ? BADGE[g.tone ?? "warn"] : "bg-surface-3 text-fg-2",
            )}
          >
            {done ? <Check className="size-3.5" /> : n}
          </span>
          <span className="min-w-0">
            <span className={cx("block text-[14.5px] leading-5 font-semibold tracking-[-0.005em]", done ? "text-fg-2" : "text-fg")}>
              <span className="sr-only">{done ? "Decided: " : `Problem ${n}: `}</span>
              {g.label}
            </span>
            <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] leading-[18px] text-fg-3">
              <span className="min-w-0">{done ? "All decided" : (g.fact ?? g.openLabel ?? `${open.length} open`)}</span>
              {!done && g.chip}
            </span>
          </span>
          {amount ? (
            <span className={cx("num self-start pt-0.5 text-[14px] font-semibold whitespace-nowrap", done ? "text-fg-3" : "text-fg")}>
              {money(amount, true)}
            </span>
          ) : (
            <span />
          )}
          <ChevronDown aria-hidden className={cx("size-4 self-start mt-1 text-fg-3 transition-transform duration-200", current && "rotate-180")} />
        </button>
      </h3>
      {current && (
        <div id={body} className="anim-fade border-t border-line">
          {(g.lead || g.shared || bulk) && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 pt-3 pb-2 sm:pl-[56px]">
              <div className="min-w-0 flex-1 basis-[280px] text-[13px] text-pretty text-fg-2">
                {g.lead ? <PanelBoundary>{g.lead()}</PanelBoundary> : g.shared}
              </div>
              {bulk && (
                <span className="flex items-center gap-1">
                  <Button size="sm" variant="ghost" className="max-sm:h-11" onClick={() => ctx.askGroup(g, "accepted", ids)}>
                    <Check className="size-3.5 text-ok" aria-hidden /> Confirm all {ids.length}
                  </Button>
                  <Button size="sm" variant="ghost" className="max-sm:h-11" onClick={() => ctx.askGroup(g, "rejected", ids)}>
                    <X className="size-3.5" aria-hidden /> Resolve all
                  </Button>
                </span>
              )}
            </div>
          )}
          {open.length > 0 && (
            <ul className="divide-y divide-line border-t border-line">
              {open.map((r, i) => (
                <ReviewRow key={r.key} r={r} i={i} ctx={ctx} />
              ))}
            </ul>
          )}
          {decided.length > 0 && (
            <Disclosure
              plain
              title={`Decided (${decided.length})`}
              open={ctx.folds[g.key] ?? done}
              onOpenChange={(o) => ctx.setFold(g.key, o)}
              className="border-t border-line px-3 py-1"
            >
              <ul className="divide-y divide-line">
                {decided.map((r, i) => (
                  <ReviewRow key={r.key} r={r} i={i} ctx={ctx} />
                ))}
              </ul>
            </Disclosure>
          )}
          {next && (
            <footer className="flex justify-end border-t border-line px-3 py-2">
              <Button size="sm" variant={done ? "primary" : "ghost"} className="max-sm:h-11" onClick={onNext}>
                {next.back ? `Back to problem ${next.n}` : "Next problem"} <ArrowRight className="size-3.5" aria-hidden />
              </Button>
            </footer>
          )}
        </div>
      )}
    </li>
  );
}

function ReviewRow({ r, i, ctx }: { r: ReviewRowVM; i: number; ctx: Ctx }) {
  const open = ctx.openKey === r.key;
  const [seen, setSeen] = useState(open);
  if (open && !seen) setSeen(true);
  const busy = !!r.saving;
  const nav = useNavigate();
  const why = r.open ? r.reason : r.decision ? decisionText(r.decision) : r.reason;
  const nameCls = cx("min-w-0 py-1 text-left text-[14px] leading-5 font-medium outline-none [grid-area:name] @xl:max-w-[46ch]", r.open ? "text-fg" : "text-fg-2");
  // the client's prototype (7 Dec 2026): a finding about a photo shows the photo beside its name
  const photo = (r.refs ?? []).find((x) => ctx.photos.has(x.document_id))?.document_id ?? (r.documentId && ctx.photos.has(r.documentId) ? r.documentId : null);
  const name = photo ? (
    <span className="flex min-w-0 items-center gap-2.5">
      <img src={`/files/documents/${photo}/thumb/1`} alt="" loading="lazy" className="size-8 shrink-0 rounded-md object-cover ring-1 ring-line" />
      <span className="block min-w-0 @max-xl:line-clamp-2 @xl:truncate">{r.name}</span>
    </span>
  ) : (
    <span className="block @max-xl:line-clamp-2 @xl:truncate">{r.name}</span>
  );
  return (
    <li
      data-rv-key={r.key}
      data-rv-open-row={r.open || undefined}
      id={r.anchor}
      data-open={open}
      data-lit={ctx.lit === r.key ? "" : undefined}
      aria-busy={busy || undefined}
      className={cx("rv-row reveal", busy && "opacity-60")}
      style={vars({ "--i": Math.min(i, 8), "--rv-tone": r.open ? TONE_VAR[r.tone] : "var(--t3)" })}
    >
      <div
        className={LINE}
        onClick={(e) => {
          if (r.go) return nav(r.go.to);
          ctx.toggle(r.key);
          // a click anywhere on the line selects the row, so J and K carry on from it
          e.currentTarget.querySelector<HTMLElement>("[data-rv-main]")?.focus({ preventScroll: true });
        }}
      >
        <span
          aria-hidden
          className={cx(
            "size-[7px] rotate-45 justify-self-center rounded-[1.5px] [grid-area:dot] @max-xl:mt-[11px] @max-xl:self-start",
            r.open ? DOT[r.tone] : "bg-line-2",
          )}
        />
        {r.go ? (
          <Link to={r.go.to} data-rv-main title={r.full} onClick={(e) => e.stopPropagation()} className={nameCls}>
            {name}
          </Link>
        ) : (
          <button
            type="button"
            data-rv-main
            aria-expanded={ctx.docked ? undefined : open}
            aria-controls={ctx.docked ? undefined : panelId(r.key)}
            aria-current={ctx.docked && open ? "true" : undefined}
            title={r.full}
            onClick={(e) => {
              e.stopPropagation();
              ctx.toggle(r.key);
            }}
            className={nameCls}
          >
            {name}
          </button>
        )}
        {why ? (
          <span
            className="min-w-0 text-[13px] leading-[18px] text-fg-3 [grid-area:why] @max-xl:line-clamp-2 @xl:truncate"
            title={typeof why === "string" ? why : undefined}
          >
            {why}
          </span>
        ) : null}
        {r.amount && Number(r.amount) !== 0 ? (
          <span
            className={cx(
              "num text-right text-[14px] leading-5 font-semibold whitespace-nowrap [grid-area:amt] @max-xl:self-start @max-xl:pt-1",
              r.open ? "text-fg" : "text-fg-3",
            )}
          >
            {money(r.amount, true)}
          </span>
        ) : null}
        <div className="flex items-center justify-self-end [grid-area:act]" onClick={(e) => e.stopPropagation()}>
          {r.go && (
            <Link to={r.go.to} tabIndex={-1} className={cx(btnClass("ghost", "sm"), "max-sm:h-11")}>
              {r.go.label} <ArrowRight className="size-3.5" aria-hidden />
            </Link>
          )}
          {ctx.canAct && r.open && !r.go && (r.finding || r.own) && <Quick r={r} ctx={ctx} disabled={busy} />}
          {ctx.canAct && !r.open && (r.finding || r.own?.reopen) && (
            <button
              type="button"
              className={QBTN}
              disabled={busy}
              title="Reopen… (U)"
              aria-label={`Reopen: ${labelOf(r)}`}
              onClick={() => ctx.ask(r, "open")}
            >
              <RotateCcw aria-hidden />
            </button>
          )}
        </div>
        {!r.go && !ctx.docked && <ChevronDown aria-hidden className="rv-chev size-4 text-fg-3 [grid-area:chev] @max-xl:mt-[6px] @max-xl:self-start" />}
      </div>
      {!r.go && !ctx.docked && (
        <div id={panelId(r.key)} className="disclosure" data-open={open} inert={!open}>
          <div className="disclosure-inner">{seen && <RowPanel r={r} ctx={ctx} />}</div>
        </div>
      )}
    </li>
  );
}

const TONE_VAR: Record<RowTone, string> = { danger: "var(--rd)", warn: "var(--am)", accent: "var(--ac)", muted: "var(--t3)" };

/** Whether a media query matches, kept up to date. */
function useMedia(query: string): boolean {
  const [on, setOn] = useState(() => typeof window !== "undefined" && !!window.matchMedia?.(query).matches);
  useEffect(() => {
    const mq = window.matchMedia?.(query);
    if (!mq) return;
    const fn = () => setOn(mq.matches);
    fn();
    mq.addEventListener("change", fn);
    return () => mq.removeEventListener("change", fn);
  }, [query]);
  return on;
}

/** Docked (wide screens, 5 Dec 2026): the selected row in a sticky panel beside the list. Its source pages first (two
 *  documents side by side where the panel is wide enough), then the page's own proof, "How this was found", and the
 *  labelled decisions pinned at the foot, so the person reads the evidence and decides without leaving the list. */
function DockPanel({ hit, ctx, claimId }: { hit?: { r: ReviewRowVM; g: ReviewGroupVM }; ctx: Ctx; claimId: string }) {
  if (!hit)
    return (
      <aside className="card sticky top-[72px] px-6 py-8 text-center text-[13px] text-pretty text-fg-3">
        Nothing is left to decide here. Pick any row to see where it was read.
      </aside>
    );
  const { r, g } = hit;
  const why = r.open ? r.reason : r.decision ? decisionText(r.decision) : r.reason;
  const amount = r.amount && Number(r.amount) !== 0 ? r.amount : null;
  return (
    <aside
      key={r.key}
      aria-label={`Sources and decision: ${labelOf(r)}`}
      className="card anim-fade sticky top-[72px] flex max-h-[calc(100dvh-172px)] flex-col overflow-hidden"
    >
      <header className="border-b border-line px-5 pt-4 pb-3.5">
        <p className="truncate text-[11.5px] leading-4 text-fg-3">{g.label}</p>
        <div className="mt-1 flex items-start gap-4">
          <h3 className="min-w-0 flex-1 text-[15px] leading-snug font-semibold tracking-[-0.01em] text-pretty text-fg">{r.full ?? r.name}</h3>
          {amount && <span className={cx("num shrink-0 text-[15px] leading-snug font-semibold", r.open ? "text-fg" : "text-fg-3")}>{money(amount, true)}</span>}
        </div>
        {why && <p className="mt-1 text-[13px] leading-[18px] text-pretty text-fg-2">{why}</p>}
      </header>
      <div className="@container min-h-0 flex-1 space-y-4 overflow-y-auto px-5 py-4">
        {r.refs && r.refs.length > 0 && <SourcePages refs={r.refs} documentId={r.documentId ?? null} title={labelOf(r)} claimId={claimId} />}
        {r.panel && <PanelBoundary>{r.panel()}</PanelBoundary>}
        {r.how && (
          <Disclosure plain title="How this was found" className="-ml-1">
            <PanelBoundary>
              <div className="space-y-2 text-[12.5px] text-pretty text-fg-2">{r.how()}</div>
            </PanelBoundary>
          </Disclosure>
        )}
      </div>
      {ctx.canAct && r.open && (r.finding || r.own) && (
        <footer className="border-t border-line bg-surface px-5 py-3">
          <DecideBar r={r} ctx={ctx} />
        </footer>
      )}
    </aside>
  );
}

/** The pages a row was read from, cropped to the cited lines: one document, or two side by side where they disagree. A
 *  third or later document is one link to the full viewer, which also opens from each page. */
function SourcePages({ refs, documentId, title, claimId }: { refs: Ref[]; documentId: string | null; title: string; claimId: string }) {
  const show = useEvidence();
  const docs = useDocs(claimId);
  const byDoc = new Map<string, Ref[]>();
  for (const x of refs) {
    const id = x.document_id || documentId;
    if (id && x.page) byDoc.set(id, [...(byDoc.get(id) ?? []), x]);
  }
  const ids = [...byDoc.keys()];
  if (!ids.length) return null;
  const two = ids.slice(0, 2);
  const name = (id: string) => docs.data?.find((d) => d.id === id)?.filename ?? "Document";
  return (
    <section aria-label="Source documents" className="space-y-2">
      <h4 className="text-[12px] font-medium text-fg-3">{two.length > 1 ? "Two sources" : "Source"}</h4>
      <div className={cx("grid gap-3", two.length > 1 && "@lg:grid-cols-2")}>
        {two.map((id) => {
          const rs = byDoc.get(id) ?? [];
          const pages = [...new Set(rs.map((x) => x.page))].sort((a, b) => a - b);
          return (
            <figure key={id} className="min-w-0 space-y-1.5">
              <figcaption className="flex items-center gap-2 text-[12px]">
                <span className="min-w-0 truncate font-medium text-fg-2" title={name(id)}>
                  {name(id)}
                </span>
                <span className="num shrink-0 text-fg-3">p.{pages.slice(0, 3).join(", ")}</span>
                <button
                  type="button"
                  onClick={() => show({ refs: rs, documentId: id, title })}
                  className="ml-auto shrink-0 rounded-md px-1.5 py-0.5 font-medium text-accent hover:bg-accent-soft focus-visible:outline-2 focus-visible:outline-accent"
                >
                  Open page
                </button>
              </figcaption>
              <RefCrop refs={rs} documentId={id} label={name(id)} />
            </figure>
          );
        })}
      </div>
      {ids.length > 2 && (
        <button type="button" onClick={() => show({ refs, documentId, title })} className="text-[12px] font-medium text-accent hover:underline">
          And {ids.length - 2} more document{ids.length > 3 ? "s" : ""}
        </button>
      )}
    </section>
  );
}

function Quick({ r, ctx, disabled }: { r: ReviewRowVM; ctx: Ctx; disabled: boolean }) {
  const label = labelOf(r);
  const items: MenuItemT[] = [];
  if (r.finding) {
    if (r.finding.status === "open")
      items.push({ id: "info", label: "Request information…", icon: DISPOSITIONS.under_review.icon, onSelect: () => ctx.ask(r, "under_review") });
    if (r.deduct) items.push({ id: "deduct", label: "Confirm and deduct…", icon: <Check className="size-3.5 text-ok" />, onSelect: () => ctx.ask(r, "accepted", true) });
    for (const s of MORE) items.push({ id: s, label: `${DISPOSITIONS[s].label}…`, icon: DISPOSITIONS[s].icon, onSelect: () => ctx.ask(r, s) });
  }
  for (const m of r.own?.more ?? []) items.push({ id: m.id, label: m.label, onSelect: m.onSelect });
  const accept = r.own ? r.own.acceptLabel ?? "Confirm discrepancy" : `Confirm discrepancy${ctx.quick ? "" : "…"}`;
  return (
    <>
      {(r.finding || r.own?.accept) && (
        <button
          type="button"
          className={cx(QBTN, "hover:bg-ok-soft hover:text-ok")}
          disabled={disabled || r.own?.busy}
          title={`${accept} (A)`}
          aria-label={`${accept}: ${label}`}
          onClick={() => ctx.accept(r)}
        >
          <Check aria-hidden />
        </button>
      )}
      {(r.finding || r.own?.reject) && (
        <button
          type="button"
          className={cx(QBTN, "hover:bg-danger-soft hover:text-danger")}
          disabled={disabled || r.own?.busy}
          title={`${r.own?.rejectLabel ?? "Resolve — no issue…"} (R)`}
          aria-label={`${r.own?.rejectLabel ?? "Resolve — no issue"}: ${label}`}
          onClick={() => ctx.reject(r)}
        >
          <X aria-hidden />
        </button>
      )}
      {items.length > 0 && <Menu label={`More decisions: ${label}`} width="w-56" triggerClassName={QBTN} trigger={<Ellipsis aria-hidden />} items={items} />}
    </>
  );
}

function RowPanel({ r, ctx }: { r: ReviewRowVM; ctx: Ctx }) {
  return (
    <div className="space-y-3 pt-0.5 pr-4 pb-4 pl-[38px] sm:pr-5">
      {r.panel && <PanelBoundary>{r.panel()}</PanelBoundary>}
      {ctx.canAct && r.open && (r.finding || r.own) && <DecideBar r={r} ctx={ctx} />}
      {r.how && (
        <Disclosure plain title="How this was found" className="-ml-1">
          <PanelBoundary>
            <div className="space-y-2 text-[12.5px] text-pretty text-fg-2">{r.how()}</div>
          </PanelBoundary>
        </Disclosure>
      )}
    </div>
  );
}

/** The labelled decisions under an open row's proof. */
function DecideBar({ r, ctx }: { r: ReviewRowVM; ctx: Ctx }) {
  const busy = !!r.saving || !!r.own?.busy;
  const tap = "max-sm:h-11";
  const promoted = r.finding ? MORE.filter((s) => (r.promote as readonly string[] | undefined)?.includes(s)) : [];
  const more: MenuItemT[] = r.finding
    ? MORE.filter((s) => !promoted.includes(s)).map((s) => ({ id: s, label: `${DISPOSITIONS[s].label}…`, icon: DISPOSITIONS[s].icon, onSelect: () => ctx.ask(r, s) }))
    : [];
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {(r.finding || r.own?.accept) && (
        <Button size="sm" variant="secondary" className={tap} disabled={busy} onClick={() => ctx.accept(r)}>
          <Check className="size-3.5 text-ok" aria-hidden /> {r.own?.acceptLabel ?? (ctx.quick ? "Confirm discrepancy" : "Confirm discrepancy…")}
        </Button>
      )}
      {r.deduct && r.finding && (
        <Button size="sm" variant="ghost" className={tap} disabled={busy} onClick={() => ctx.ask(r, "accepted", true)}>
          Confirm and deduct…
        </Button>
      )}
      {(r.finding || r.own?.reject) && (
        <Button size="sm" variant="ghost" className={tap} disabled={busy} onClick={() => ctx.reject(r)}>
          <X className="size-3.5" aria-hidden /> {r.own?.rejectLabel ?? "Resolve — no issue…"}
        </Button>
      )}
      {r.own?.more?.map((m) => (
        <Button key={m.id} size="sm" variant="ghost" className={tap} disabled={busy} onClick={m.onSelect}>
          {m.label}
        </Button>
      ))}
      {promoted.map((s) => (
        <Button key={s} size="sm" variant="ghost" className={tap} disabled={busy} onClick={() => ctx.ask(r, s)}>
          {DISPOSITIONS[s].icon} {DISPOSITIONS[s].label}…
        </Button>
      ))}
      {r.finding?.status === "open" && (
        <Button size="sm" variant="ghost" className={tap} disabled={busy} onClick={() => ctx.ask(r, "under_review")}>
          {DISPOSITIONS.under_review.icon} Request information…
        </Button>
      )}
      {more.length > 0 && (
        <Menu
          label="More ways to close this item"
          width="w-52"
          triggerClassName={btnClass("ghost", "sm", tap)}
          trigger={
            <>
              More <ChevronDown className="size-3.5" aria-hidden />
            </>
          }
          items={more}
        />
      )}
    </div>
  );
}

/** Confirm a group decision: the count and the server's total; one reason for a reject. */
function GroupDecide({
  ask,
  busy,
  error,
  onClose,
  onConfirm,
}: {
  ask: { group: ReviewGroupVM; status: "accepted" | "rejected"; ids: string[] } | null;
  busy: boolean;
  error: unknown;
  onClose: () => void;
  onConfirm: (reason: string) => void;
}) {
  const n = ask?.ids.length ?? 0;
  const label = ask?.group.label ?? "";
  // what the decision covers, by name (NN/g: a confirm names its scope, not only a count)
  const rows = ask ? ask.group.rows.filter((r) => r.open && r.finding && ask.ids.includes(r.finding.id)) : [];
  const line = (r: ReviewRowVM) => (
    <li key={r.key} className="flex min-w-0 items-baseline gap-3">
      <span className="min-w-0 flex-1 truncate" title={labelOf(r)}>
        {typeof r.name === "string" ? r.name : labelOf(r)}
      </span>
      {r.amount && Number(r.amount) !== 0 ? <span className="num shrink-0 text-fg-3">{money(r.amount, true)}</span> : null}
    </li>
  );
  const scope = rows.length > 0 && (
    <div className="rounded-lg px-3 py-2 text-[13px] ring-1 ring-line ring-inset">
      <ul className="space-y-1 text-fg">{rows.slice(0, 3).map(line)}</ul>
      {rows.length > 3 && (
        <Disclosure plain title={`and ${rows.length - 3} more`} className="-ml-1 pt-1">
          <ul className="max-h-48 space-y-1 overflow-y-auto pr-1 text-fg">{rows.slice(3).map(line)}</ul>
        </Disclosure>
      )}
    </div>
  );
  return (
    <>
      <Modal
        open={ask?.status === "accepted"}
        onClose={onClose}
        title={`Confirm all ${n}: ${label}`}
        footer={
          <>
            <Button variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button loading={busy} onClick={() => onConfirm("")}>
              Accept {n}
            </Button>
          </>
        }
      >
        <div className="space-y-2 text-sm text-pretty text-fg-2">
          {scope}
          <p>
            Each of the {n} items is accepted and gets its own row in the audit trail, with your name. Undo stays on screen after, and each
            item can be reopened from Decided.
          </p>
          {ask?.group.total && Number(ask.group.total) !== 0 && (
            <p>
              In this group: <span className="num font-semibold text-fg">{money(ask.group.total, true)}</span>
              {ask.group.totalNote ? ` ${ask.group.totalNote}` : ""}.
            </p>
          )}
          {rows.some((r) => r.deduct) && <p>Nothing is deducted from the settlement. To deduct an amount, open the item and choose Confirm and deduct.</p>}
          {error ? <p className="text-danger">{error instanceof Error ? error.message : String(error)}</p> : null}
        </div>
      </Modal>
      <ReasonModal
        open={ask?.status === "rejected"}
        title={`Resolve all ${n}: ${label}`}
        description={`One reason for all ${n}. Each item is recorded in the audit trail with it.`}
        confirmLabel={`Resolve ${n}`}
        busy={busy}
        error={ask?.status === "rejected" ? error : null}
        onClose={onClose}
        onSubmit={(reason) => onConfirm(reason)}
      />
    </>
  );
}

function WaitingOn({ items }: { items: WaitingVM[] }) {
  return (
    <section aria-label="Waiting on" className="rounded-xl px-4 py-3 ring-1 ring-line ring-inset">
      <h3 className="text-[11.5px] font-semibold tracking-[0.06em] text-fg-3 uppercase">Waiting on</h3>
      <ul className="mt-1.5 space-y-1.5">
        {items.map((w) => (
          <li key={w.key} className="flex items-start gap-2 text-[13px] text-fg-2">
            <Hourglass className="mt-[3px] size-3.5 shrink-0 text-fg-3" aria-hidden />
            <span className="min-w-0 flex-1 text-pretty">{w.text}</span>
            {w.link}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** A proof that fails to draw stays inside its row: the decisions still work. */
class PanelBoundary extends Component<{ children: ReactNode }, { error: unknown }> {
  state: { error: unknown } = { error: null };
  static getDerivedStateFromError(error: unknown) {
    return { error };
  }
  render() {
    if (!this.state.error) return this.props.children;
    return <p className="text-[12.5px] text-danger">This proof could not be shown. Nothing was changed, and the decisions still work.</p>;
  }
}

/* ---------- any finding as a row ---------- */

/** The proof of a plain finding: its detail and its sources. */
export function FindingProof({ f }: { f: FindingT }) {
  return (
    <div className="space-y-2">
      {f.detail && <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{f.detail}</p>}
      {f.refs.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <SourceButton refs={f.refs} title={f.title} />
        </div>
      )}
    </div>
  );
}

/** "How this was found": who raised it (a rule or a model) and its rule set, its kind and check id, and for a standards
 *  check its citation and limits. One level down, never on the face of the row. */
export function FindingHow({ f }: { f: Pick<FindingT, "origin" | "rule_version" | "category" | "code"> }) {
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-fg-3">
      <OriginChip origin={f.origin} version={f.rule_version} />
      {f.category && <span className="chip">{titleCase(f.category)}</span>}
      {f.code && <span className="mono-id">{f.code}</span>}
      {f.code?.startsWith("STD.") && <TechRef checkId={f.code} />}
    </div>
  );
}

/** A row for a plain finding, with its proof and its "How this was found". */
export const genericRow = (f: FindingT, o: Partial<ReviewRowVM> = {}): ReviewRowVM =>
  findingRow(f, { panel: () => <FindingProof f={f} />, how: () => <FindingHow f={f} />, ...o });

/** Decided by a person (the rules close a finding as "system" when its condition goes away: not a decision). */
export const byPerson = (f: Pick<FindingT, "disposition">) => !!f.disposition?.by && f.disposition.by !== "system";
