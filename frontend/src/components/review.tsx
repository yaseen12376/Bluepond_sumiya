import { useMemo, useState, type ReactNode } from "react";
import {
  Ban,
  Check,
  CircleCheck,
  CircleMinus,
  ChevronDown,
  CircleX,
  FileQuestionMark as FileQuestion,
  Flag,
  Pencil,
  RotateCcw,
  TriangleExclamationPoint as TriangleAlert,
  X,
} from "lucide-react";
import { api } from "../api";
import { useDisposition, useRefreshClaim, useReview, type ReviewAction } from "../hooks";
import type { AltValueT, FieldT, FindingT, RowT, ValidationT } from "../types";
import { ago, fmtValue, isMoneyKey, money, titleCase } from "../format";
import { SourceButton } from "./Evidence";
import { TechRef } from "./TechRef";
import { vars } from "./motion";
import { btnClass, Button, CHECK_TEXT, Confidence, cx, Empty, errText, IconButton, Menu, OK_CHECKS, Pill, ReasonModal, toast } from "./ui";

/* ---------- review status + actions ---------- */

export function ReviewPill({ status, needs, className }: { status: string; needs?: boolean; className?: string }) {
  if (status === "unreviewed")
    return needs ? (
      <Pill tone="amber" dot className={className}>
        Needs review
      </Pill>
    ) : (
      <Pill tone="slate" className={className}>
        Not reviewed
      </Pill>
    );
  return <Pill status={status} className={className} />;
}

/* Below 768 px a stacked FieldTable row draws its review actions as one group of 44 px buttons (WCAG 2.5.5), tinted by
 * what they do, because a phone has no hover to reveal it. The focus outline is drawn inside each button, so the
 * group's rounded clip never hides it. From 768 px up these classes do nothing. */
const STACK_GROUP = "max-md:gap-0 max-md:overflow-hidden max-md:rounded-[10px] max-md:bg-surface max-md:shadow-[var(--shadow-btn2)]";
const STACK_BTN =
  "max-md:size-11 max-md:rounded-none max-md:border-line max-md:not-first:border-l max-md:active:bg-surface-3 max-md:focus-visible:-outline-offset-2";
const STACK_ICON = "max-md:size-[18px]";

export function ReviewActions({
  outputId,
  claimId,
  status,
  label,
  value,
  allowCorrect = true,
  buttons = false,
  stack = false,
  onDone,
}: {
  outputId: string;
  claimId: string;
  status: string;
  label: string;
  value?: string | null;
  allowCorrect?: boolean;
  buttons?: boolean;
  /** In a stacked FieldTable row: below 768 px the icons become one group of 44 px buttons. */
  stack?: boolean;
  onDone?: (a: ReviewAction) => void;
}) {
  const review = useReview(claimId);
  const [mode, setMode] = useState<null | "correct" | "reject">(null);
  const busy = review.isPending;
  const doing = (a: ReviewAction) => busy && review.variables?.action === a;
  const run = (action: ReviewAction, extra?: { value?: string; reason?: string }) =>
    review.mutate(
      { id: outputId, action, ...extra },
      {
        onSuccess: () => {
          setMode(null);
          onDone?.(action);
        },
      },
    );
  return (
    <>
      {buttons ? (
        <div className="flex flex-wrap gap-2">
          {status !== "accepted" && (
            <Button size="sm" variant="success" loading={doing("accept")} onClick={() => run("accept")}>
              <Check className="size-3.5" /> Mark reviewed
            </Button>
          )}
          {allowCorrect && (
            <Button size="sm" variant="secondary" disabled={busy} onClick={() => setMode("correct")}>
              <Pencil className="size-3.5" /> Correct
            </Button>
          )}
          {status !== "rejected" && (
            <Button size="sm" variant="danger" disabled={busy} onClick={() => setMode("reject")}>
              <Ban className="size-3.5" /> Reject
            </Button>
          )}
          {status !== "unreviewed" && (
            <Button size="sm" variant="ghost" loading={doing("reset")} onClick={() => run("reset")}>
              <RotateCcw className="size-3.5" /> Undo review
            </Button>
          )}
        </div>
      ) : (
        <div className={cx("flex items-center justify-end gap-0.5", stack && STACK_GROUP)}>
          {status !== "accepted" && (
            <IconButton
              title="Accept the AI value"
              disabled={busy}
              onClick={() => run("accept")}
              className={cx("hover:bg-emerald-50 hover:text-emerald-700", stack && `${STACK_BTN} max-md:text-ok`)}
            >
              <Check className={cx("size-4", stack && STACK_ICON)} />
            </IconButton>
          )}
          {allowCorrect && (
            <IconButton
              title="Correct the value"
              disabled={busy}
              onClick={() => setMode("correct")}
              className={cx("hover:bg-brand-50 hover:text-brand-700", stack && `${STACK_BTN} max-md:text-fg-2`)}
            >
              <Pencil className={cx("size-3.5", stack && STACK_ICON)} />
            </IconButton>
          )}
          {status !== "rejected" && (
            <IconButton
              title="Reject the value"
              disabled={busy}
              onClick={() => setMode("reject")}
              className={cx("hover:bg-red-50 hover:text-red-600", stack && `${STACK_BTN} max-md:text-danger`)}
            >
              <Ban className={cx("size-3.5", stack && STACK_ICON)} />
            </IconButton>
          )}
          {status !== "unreviewed" && (
            <IconButton title="Undo review" disabled={busy} onClick={() => run("reset")} className={cx(stack && `${STACK_BTN} max-md:text-fg-2`)}>
              <RotateCcw className={cx("size-3.5", stack && STACK_ICON)} />
            </IconButton>
          )}
        </div>
      )}
      <ReasonModal
        open={mode === "correct"}
        title={`Correct: ${label}`}
        valueLabel="Correct value"
        initialValue={value ?? ""}
        confirmLabel="Save correction"
        description="The AI reading stays in the history. Your value is used from now on, and the rules re-run."
        busy={busy}
        error={mode === "correct" ? review.error : null}
        onClose={() => setMode(null)}
        onSubmit={(reason, v) => run("correct", { value: v, reason })}
      />
      <ReasonModal
        open={mode === "reject"}
        title={`Reject: ${label}`}
        confirmLabel="Reject value"
        confirmVariant="danger"
        description="A rejected value is left out of checks until someone enters the correct one."
        busy={busy}
        error={mode === "reject" ? review.error : null}
        onClose={() => setMode(null)}
        onSubmit={(reason) => run("reject", { reason })}
      />
    </>
  );
}

function useFlash(): [string | null, (id: string) => void] {
  const [flash, setFlash] = useState<string | null>(null);
  return [
    flash,
    (id: string) => {
      setFlash(null);
      requestAnimationFrame(() => setFlash(id));
    },
  ];
}

/* ---------- extracted fields ---------- */

const pagesOf = (a: AltValueT) => [...new Set((a.refs ?? []).map((r) => r.page))].sort((x, y) => x - y);
const where = (pages: number[]) => (pages.length ? `p. ${pages.join(", ")}` : "another page");

/** Values a person can pick instead of the AI's: the other values printed for a field whose label does not settle
 * which one is its, and what the field's own label prints when that differs. Each comes with its proof and, for a
 * reviewer, "Use this" (stored as a correction with its reason and an audit row; the AI value stays in the history).
 * Keeping the value shown above is "Mark reviewed". */
function OtherValues({
  field,
  label,
  alts,
  labelled,
  claimId,
  canReview,
  onDone,
}: {
  field: FieldT;
  label: string;
  alts: AltValueT[];
  labelled?: AltValueT | null;
  claimId: string;
  canReview: boolean;
  onDone: () => void;
}) {
  const review = useReview(claimId);
  const all = [...new Set(alts.flatMap(pagesOf))].sort((x, y) => x - y);
  const pick = (a: AltValueT, i: number, what: string, reason: string) => {
    const v = fmtValue(a.value, field.kind, field.key) || a.value || "";
    const refs = (a.refs ?? []).map((r) => ({ ...r, document_id: field.document_id ?? "" }));
    const busy = review.isPending && review.variables?.value === a.value;
    // On phones the value takes the line and its two buttons (36 px drawn, 44 px to tap) sit at its end, or wrap
    // under it together when the value is long; from 768 px up the wrapper is `display: contents`, as before.
    return (
      <li key={`${a.value}-${i}`} className="flex flex-wrap items-center gap-x-2 gap-y-1 max-md:gap-y-2">
        <span className="text-fg max-md:min-w-0 max-md:flex-auto max-md:break-words">{v}</span>
        <span className="contents max-md:ml-auto max-md:flex max-md:items-center max-md:gap-2">
          <SourceButton
            refs={refs}
            documentId={field.document_id}
            title={`${label}: ${what}`}
            value={v}
            className="max-md:hit-44 max-md:h-9 max-md:px-2.5 max-md:text-[13px]"
          />
          {canReview && (
            <Button
              size="sm"
              variant="secondary"
              className="h-6 px-2 max-md:hit-44 max-md:h-9 max-md:px-3 max-md:text-[13px]"
              loading={busy}
              disabled={review.isPending}
              onClick={() => review.mutate({ id: field.output_id, action: "correct", value: a.value ?? "", reason }, { onSuccess: onDone })}
            >
              Use this
            </Button>
          )}
        </span>
      </li>
    );
  };
  return (
    <div className="mt-1.5 space-y-1.5 rounded-md bg-warn-soft/50 px-2 py-1.5 text-xs ring-1 ring-amber-600/15 ring-inset max-md:mt-2 max-md:space-y-2.5 max-md:rounded-lg max-md:px-3 max-md:py-2.5 max-md:text-[13px]">
      {alts.length > 0 && (
        <div>
          <div className="font-medium text-amber-800">Also printed on {where(all)}:</div>
          <ul className="mt-1 space-y-1 max-md:mt-2 max-md:space-y-2">
            {alts.map((a, i) => pick(a, i, "the other printed value", `Chose the value printed on ${where(pagesOf(a))}`))}
          </ul>
        </div>
      )}
      {labelled && (
        <div>
          <div className="font-medium text-amber-800">Its label on {where(pagesOf(labelled))} prints:</div>
          <ul className="mt-1 space-y-1 max-md:mt-2 max-md:space-y-2">
            {[pick(labelled, 0, "the value printed after its label", `Chose the value printed after the field's label on ${where(pagesOf(labelled))}`)]}
          </ul>
        </div>
      )}
    </div>
  );
}

export function FieldTable({
  fields,
  claimId,
  canReview,
  showDoc,
  empty = "No fields extracted yet",
}: {
  fields: FieldT[];
  claimId: string;
  canReview: boolean;
  showDoc?: boolean;
  empty?: string;
}) {
  const [flash, setFlash] = useFlash();
  if (!fields.length) return <Empty title={empty}>Fields appear here once the local model has read the document.</Empty>;
  // Below 768 px each row stacks (`.tbl-stack`, index.css): label and status, the value with its reasons, then
  // confidence, source and the review actions on one line. The `max-md:` classes place the cells there; the same cells
  // serve both layouts, so nothing remounts when a phone turns (a half-typed correction stays open).
  return (
    <div className="overflow-x-auto">
      <table className="tbl tbl-hover tbl-stack">
        <thead>
          <tr>
            <th className="w-[26%]">Field</th>
            <th>Value</th>
            <th>Confidence</th>
            <th>Source</th>
            <th className="text-right">Review</th>
          </tr>
        </thead>
        <tbody>
          {fields.map((f) => {
            const label = f.label || titleCase(f.name || f.key);
            const attention = f.needs_review && f.review_status === "unreviewed";
            const shown = fmtValue(f.value, f.kind, f.key);
            const last = f.history.length ? f.history[f.history.length - 1] : null;
            const st = f.check?.status;
            // two different printed values and no label to settle them: show both, a person picks one
            const alts = (f.check?.alternatives ?? []).filter((a) => a && a.value);
            const conflict = (f.calibrated?.conflict ?? st === "conflict") && alts.length > 0 && f.review_status === "unreviewed";
            // the field's own label prints something else: offered next to the AI's value, never applied by itself
            const lv = f.calibrated?.label_value;
            const labelled: AltValueT | null =
              lv?.value && !f.calibrated?.verified && f.review_status === "unreviewed" && lv.value !== f.value && !alts.some((a) => a.value === lv.value)
                ? { value: lv.value, lines: lv.lines ?? null, refs: lv.page != null ? [{ page: lv.page, bbox: lv.bbox ?? null, lines: lv.lines ?? [] }] : [] }
                : null;
            const why = (f.calibrated?.failed ?? []).filter(
              (w) => !(conflict && w.startsWith("Also printed on")) && !(labelled && w.startsWith("The value printed after its label")),
            );
            // form-v1: the model's answer is printed in another field's box (the insured's mailing address given as the
            // loss location), so it was not taken: say why, and where it is printed, instead of "Not present in the document"
            const notTaken = !shown && (f.check?.note ?? "").startsWith("Not taken") ? (f.check?.note ?? null) : null;
            const notTakenRefs = notTaken ? (f.check?.rejected ?? []).flatMap((r) => r.refs ?? []) : [];
            // the answer that was turned down, so the viewer marks its own box (e.g. the mailing address), not the line
            const notTakenValue = notTaken ? (f.check?.rejected?.[0]?.value ?? null) : null;
            return (
              <tr key={`${f.output_id}:${f.key}`} className={cx(attention && "bg-warn-soft/40", flash === f.output_id && "anim-flash")}>
                <td className="max-md:basis-full">
                  <div className="flex items-center gap-2 font-medium text-fg">
                    {/* on phones the "Needs review" pill shares this line, so the dot would say it twice (also to a screen reader) */}
                    {attention && <span role="img" aria-label="Needs review" className="size-1.5 shrink-0 rounded-full bg-warn max-md:hidden" />}
                    <span className="max-md:min-w-0 max-md:flex-1">{label}</span>
                    <ReviewPill status={f.review_status} needs={f.needs_review} className="shrink-0 md:hidden" />
                  </div>
                  {f.hint && <div className="text-xs text-slate-500 max-md:mt-0.5">{f.hint}</div>}
                  {showDoc && f.document_name && <div className="truncate text-xs text-slate-400">{f.document_name}</div>}
                </td>
                {/* wrap-anywhere, not break-words: reasons and the closer look quote printed values verbatim, and only
                    `anywhere` lets a long e-mail or URL in their flex lines shrink below its own width */}
                <td className="min-w-[220px] max-md:mt-2 max-md:min-w-0 max-md:basis-full max-md:wrap-anywhere">
                  {shown ? (
                    <div className={cx("text-slate-900 max-md:text-[15px]", f.review_status === "rejected" && "text-slate-400 line-through")}>{shown}</div>
                  ) : (
                    <div className="text-sm text-slate-400 italic">Not found</div>
                  )}
                  {f.review_status === "corrected" && (
                    <div className="mt-0.5 text-xs text-slate-500">
                      AI read <span className="line-through">{fmtValue(f.machine_value, f.kind, f.key) || "nothing"}</span>
                      {last && (
                        <>
                          {" "}
                          · {last.by}: “{last.reason}”
                        </>
                      )}
                    </div>
                  )}
                  {f.raw_value && f.review_status !== "corrected" && !notTaken && (
                    <div className="mt-0.5 text-xs text-slate-500" title="The model's own text; the value above is cleaned from the cited line">
                      Model wrote <span className="font-mono text-[11px] text-slate-600">{f.raw_value}</span>
                    </div>
                  )}
                  {(conflict || labelled) && (
                    <OtherValues
                      field={f}
                      label={label}
                      alts={conflict ? alts : []}
                      labelled={labelled}
                      claimId={claimId}
                      canReview={canReview}
                      onDone={() => setFlash(f.output_id)}
                    />
                  )}
                  {notTaken ? (
                    <div className="mt-0.5 flex flex-wrap items-start gap-x-1.5 gap-y-1 text-xs text-amber-700">
                      <TriangleAlert className="mt-px size-3 shrink-0" />
                      <span className="min-w-0 flex-1">{notTaken}</span>
                      {notTakenRefs.length > 0 && (
                        <SourceButton refs={notTakenRefs} documentId={f.document_id} title={`${label}: where the answer not taken is printed`} value={notTakenValue} />
                      )}
                    </div>
                  ) : f.calibrated && !f.calibrated.verified && why.length > 0 && f.review_status === "unreviewed" ? (
                    <ul className="mt-0.5 space-y-0.5 text-xs text-amber-700 max-md:mt-2 max-md:space-y-1" aria-label="Why this needs a look">
                      {why.map((w) => (
                        <li key={w} className="flex items-start gap-1">
                          <TriangleAlert className="mt-px size-3 shrink-0" />
                          <span>{w}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    st &&
                    !OK_CHECKS.has(st) &&
                    !conflict &&
                    !f.calibrated?.verified &&
                    !(f.calibrated && !f.calibrated.conflict && st === "conflict") && (
                      <div className="mt-0.5 flex items-center gap-1 text-xs text-amber-700">
                        <TriangleAlert className="size-3 shrink-0" />
                        {CHECK_TEXT[st] ?? titleCase(st)}
                      </div>
                    )
                  )}
                  {f.reread && (f.reread.status === "agree" || f.reread.status === "disagree" || f.reread.status === "partial") && (
                    <div
                      title={`The cited region read again at 300 DPI by ${f.reread.model}; the value above stays as extracted`}
                      className={cx(
                        "mt-1 mr-3 inline-flex items-center gap-1 text-[11.5px]",
                        f.reread.status === "agree" ? "text-ok" : f.reread.status === "partial" ? "text-fg-3" : "font-medium text-warn",
                      )}
                    >
                      {f.reread.status === "agree" ? (
                        <>
                          <Check className="size-3" /> Closer look agrees
                        </>
                      ) : (
                        <>Closer look read: {f.reread.raw || f.reread.value}</>
                      )}
                    </div>
                  )}
                  {f.second_opinion && (
                    <div
                      title={`Second opinion from ${f.second_opinion.model}`}
                      className={cx(
                        "mt-1 inline-flex items-center gap-1 text-[11.5px]",
                        f.second_opinion.agree ? "text-ok" : "font-medium text-warn",
                      )}
                    >
                      {f.second_opinion.agree ? (
                        <>
                          <Check className="size-3" /> Second model agrees
                        </>
                      ) : (
                        <>Second model read: {fmtValue(f.second_opinion.value, f.kind, f.key) || "nothing"}</>
                      )}
                    </div>
                  )}
                </td>
                <td className="max-md:mt-3.5">
                  {/* on phones there is no column header to say what the chip is */}
                  <span className="sr-only md:hidden">Confidence: </span>
                  <Confidence
                    value={f.confidence}
                    status={st}
                    verified={f.calibrated ? f.calibrated.verified : undefined}
                    values={conflict ? alts.length + 1 : undefined}
                    stack
                  />
                </td>
                <td className="max-md:mt-3.5">
                  <SourceButton
                    refs={f.refs}
                    documentId={f.document_id}
                    title={label}
                    value={shown || null}
                    className="max-md:hit-44 max-md:h-9 max-md:px-2 max-md:text-[13px]"
                  />
                </td>
                <td className="text-right whitespace-nowrap max-md:mt-3.5 max-md:ml-auto">
                  <div className="flex items-center justify-end gap-2">
                    <ReviewPill status={f.review_status} needs={f.needs_review} className="max-md:hidden" />
                    {canReview && (
                      <ReviewActions
                        outputId={f.output_id}
                        claimId={claimId}
                        status={f.review_status}
                        label={label}
                        value={f.value}
                        stack
                        onDone={() => setFlash(f.output_id)}
                      />
                    )}
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/* ---------- table rows (line items, invoice lines) ---------- */

const NUMERIC = /qty|quantity|hours|units?$|count|rate|pct|percent/i;

export function RowsTable({
  rows,
  claimId,
  canReview,
  title,
  total,
}: {
  rows: RowT[];
  claimId: string;
  canReview: boolean;
  title?: string;
  /** All rows the document has, when the list shown is capped (a statement of values can list hundreds). */
  total?: number;
}) {
  const refresh = useRefreshClaim(claimId);
  const [sel, setSel] = useState<Set<string>>(() => new Set());
  const [bulk, setBulk] = useState(false);
  const [flash, setFlash] = useFlash();
  const cols = useMemo(() => {
    const seen: string[] = [];
    rows.forEach((r) => Object.keys(r.cells).forEach((k) => !seen.includes(k) && seen.push(k)));
    return seen;
  }, [rows]);
  if (!rows.length) return null;
  const isNum = (k: string) => isMoneyKey(k) || NUMERIC.test(k);
  const allSel = rows.every((r) => sel.has(r.output_id));
  const toggle = (id: string) =>
    setSel((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  const acceptSelected = async () => {
    setBulk(true);
    let done = 0;
    try {
      for (const id of sel) {
        await api.post(`/api/outputs/${id}/review`, { action: "accept" });
        done++;
      }
      toast(`${done} row${done === 1 ? "" : "s"} marked as reviewed`);
      setSel(new Set());
    } catch (e) {
      toast(`${done} saved, then: ${errText(e)}`, "error");
    } finally {
      setBulk(false);
      refresh();
    }
  };
  const needs = rows.filter((r) => r.needs_review && r.review_status === "unreviewed").length;
  return (
    <div>
      <div className="flex min-h-10 flex-wrap items-center gap-2 border-b border-slate-100 px-5 py-2 text-xs text-slate-500">
        <span className="font-medium text-slate-700">{title ?? "Line items"}</span>
        <span>
          {total && total > rows.length ? `First ${rows.length} of ${total} rows` : `${rows.length} row${rows.length === 1 ? "" : "s"}`}
        </span>
        {needs > 0 && <Pill tone="amber">{needs} need review</Pill>}
        {sel.size > 0 && (
          <div className="anim-pop ml-auto flex items-center gap-2">
            <span className="font-medium text-brand-700">{sel.size} selected</span>
            <Button size="sm" variant="success" loading={bulk} onClick={() => void acceptSelected()}>
              <Check className="size-3.5" /> Accept selected
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setSel(new Set())}>
              Clear
            </Button>
          </div>
        )}
      </div>
      <div className="overflow-x-auto">
        <table className="tbl tbl-hover">
          <thead>
            <tr>
              {canReview && (
                <th className="w-8">
                  <input
                    type="checkbox"
                    aria-label="Select all rows"
                    className="size-4 rounded border-slate-300 accent-brand-600"
                    checked={allSel}
                    onChange={() => setSel(allSel ? new Set() : new Set(rows.map((r) => r.output_id)))}
                  />
                </th>
              )}
              <th className="w-8">#</th>
              {cols.map((k) => (
                <th key={k} className={cx(isNum(k) && "text-right")}>
                  {titleCase(k)}
                </th>
              ))}
              <th className="text-center" title={rows.find((r) => r.arith?.rule)?.arith.rule ?? "Quantity × unit price check"}>
                Math
              </th>
              <th>Confidence</th>
              <th>Source</th>
              <th className="text-right">Review</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const attention = r.needs_review && r.review_status === "unreviewed";
              return (
                <tr
                  key={r.output_id}
                  className={cx(
                    attention && "bg-warn-soft/40",
                    sel.has(r.output_id) && "bg-accent-soft/70",
                    flash === r.output_id && "anim-flash",
                  )}
                >
                  {canReview && (
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`Select row ${r.row}`}
                        className="size-4 rounded border-slate-300 accent-brand-600"
                        checked={sel.has(r.output_id)}
                        onChange={() => toggle(r.output_id)}
                      />
                    </td>
                  )}
                  <td className="text-xs whitespace-nowrap text-fg-3 tabular" title={r.sheet_row ? `Row ${r.sheet_row} of the sheet` : undefined}>
                    <span className="inline-flex items-center gap-1.5">
                      {attention && <span role="img" aria-label="Needs review" className="size-1.5 shrink-0 rounded-full bg-warn" />}
                      {r.sheet_row ? `R${r.sheet_row}` : r.row}
                    </span>
                  </td>
                  {cols.map((k) => {
                    const chk = r.cell_checks?.[k];
                    const warn = !!chk && !OK_CHECKS.has(chk);
                    const v = fmtValue(r.cells[k], null, k);
                    return (
                      <td
                        key={k}
                        title={warn ? CHECK_TEXT[chk] ?? titleCase(chk) : undefined}
                        className={cx(isNum(k) && "text-right whitespace-nowrap tabular", warn && "text-amber-800")}
                      >
                        <span className={cx(warn && "underline decoration-amber-400 decoration-dotted underline-offset-4")}>
                          {v || <span className="text-slate-300">—</span>}
                        </span>
                      </td>
                    );
                  })}
                  <td className="text-center">
                    {r.arith?.ok === true ? (
                      <span title={r.arith.calc} className="text-emerald-600">
                        <Check className="inline size-4" />
                      </span>
                    ) : r.arith?.ok === false ? (
                      <span title={r.arith.calc} className="font-semibold text-red-600">
                        ≠
                      </span>
                    ) : null}
                  </td>
                  <td>
                    <Confidence value={r.confidence} />
                  </td>
                  <td>
                    <SourceButton refs={r.refs} documentId={r.document_id} title={`${title ?? "Row"} ${r.row}`} />
                  </td>
                  <td className="text-right whitespace-nowrap">
                    <div className="flex items-center justify-end gap-2">
                      <ReviewPill status={r.review_status} needs={r.needs_review} />
                      {canReview && (
                        <ReviewActions
                          outputId={r.output_id}
                          claimId={claimId}
                          status={r.review_status}
                          label={`row ${r.row}`}
                          allowCorrect={false}
                          onDone={() => setFlash(r.output_id)}
                        />
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/* ---------- findings ---------- */

export function OriginChip({ origin, version }: { origin: string; version?: string | null }) {
  const ai = /ai|model|vision/i.test(origin);
  return (
    <span className="chip" title={ai ? "Proposed by a local model. A person decides." : version ? `Rule set ${version}` : "Found by a rule"}>
      {ai ? "AI" : "Rule"}
      {version && !ai ? ` · ${version}` : ""}
    </span>
  );
}

/** The statuses a person can give a finding (PRD v2.1 lifecycle). */
export type DispStatus = "accepted" | "rejected" | "under_review" | "waived" | "unable_to_verify" | "not_applicable" | "open";
export const DISPOSITIONS: Record<DispStatus, { label: string; icon: ReactNode; text: (amount: boolean) => string; confirm: string }> = {
  accepted: {
    label: "Confirm discrepancy",
    confirm: "Confirm discrepancy",
    icon: <Check className="size-3.5 text-ok" />,
    text: (amount) =>
      amount
        ? "Confirms the discrepancy. Nothing is deducted unless you also apply it as a settlement adjustment."
        : "Confirms that the discrepancy is real.",
  },
  rejected: { label: "Resolve — no issue", confirm: "Resolve — no issue", icon: <CircleX className="size-3.5" />, text: () => "Records that this is not an issue." },
  under_review: {
    label: "Request information",
    confirm: "Request information",
    icon: <FileQuestion className="size-3.5" />,
    text: () => "Keeps the finding open and records what information is needed, for example a vendor quote or a measurement.",
  },
  waived: {
    label: "Waive",
    confirm: "Waive",
    icon: <CircleMinus className="size-3.5" />,
    text: () => "Accepts the finding without action, for example because it is within tolerance.",
  },
  unable_to_verify: {
    label: "Unable to verify",
    confirm: "Record as unable to verify",
    icon: <Ban className="size-3.5" />,
    text: () => "Records that the documents on file cannot confirm or refute this finding.",
  },
  not_applicable: {
    label: "Not applicable",
    confirm: "Mark not applicable",
    icon: <CircleMinus className="size-3.5" />,
    text: () => "Records that this finding does not apply to this claim.",
  },
  open: { label: "Reopen", confirm: "Reopen", icon: <RotateCcw className="size-3.5" />, text: () => "Moves the finding back to open." },
};
/** Findings still waiting on a person: open or under review (the old "evidence requested" counts as under review). */
export const isOpenFinding = (status: string) => status === "open" || status === "under_review" || status === "evidence_requested";

/** A decision's reason after `sep`, in quotes, or nothing: an accept in one click has no reason (calm review, 1 Dec 2026). */
export const quoted = (reason: string | null | undefined, sep = " · ") => (reason?.trim() ? `${sep}“${reason.trim()}”` : "");

const LEAKAGE = new Set(["quantity", "price", "duplicate", "scope", "out_of_scope", "leakage"]);
/** A room flag (rooms-v1, 2 Dec 2026: ROOM.scope, .count, .overlap, .paint; 5 Dec: .photo, photo check A). Its amount is what is at stake, never a
 *  saving: it is deducted only as an amount the reviewer types (the user's choice), never prefilled. */
export const isRoomFlag = (code?: string | null) => !!code?.startsWith("ROOM.");
/** The settlement deducts accepted estimate findings only (services/settlement.py adjustments: EST.*, not the totals
 *  reconciliation, and ROOM.* with a typed amount). An invoice finding has no deduction of its own: accepting it is what
 *  confirms its leakage. */
export const settlesFromEstimate = (code?: string | null) =>
  (!!code?.startsWith("EST.") && !code.startsWith("EST.reconcile")) || isRoomFlag(code);

/* Quick reasons (disc-v1, 1 Dec 2026): a click puts one in the reason box, still editable, for the findings people
 * decide most: a photo against the text, documents that differ, and lines that may repeat. A reviewer's words only:
 * never the photo reader's conclusion about cause, coverage or fraud. */
// by code, or by the rule family a Brief card carries ("ADJ.contradiction"); mirrors services/disc.py
const PHOTO_TEXT = /^(PHO\.(count(\.|$)|scope\.(carpet|paint|dishwasher$)|roof_condition)|EVD\.(scope_photo|text_photo)|ROOM\.photo$)/;
const TEXT_TEXT = /^(ADJ\.((contradiction|rpt|progress)(\.|$)|scope_expanded|scope_missing|expert_fee_vs_invoice)|EVD\.cross_doc|EST\.X03)/;
const DUPLICATE = /^(EST|FIN)\.duplicate(\.|$)/;
const REASONS: Record<"photo" | "text" | "duplicate", Partial<Record<DispStatus, string[]>>> = {
  photo: {
    accepted: ["The photo shows less damage than the text says", "The scope is larger than the damage shown"],
    rejected: ["Damage can be hidden from the camera", "Another photo shows the rest of the item", "Agreed with the contractor"],
    under_review: ["Ask for photos of the whole item", "Ask the adjuster to confirm the scope"],
  },
  text: {
    accepted: ["The documents disagree; the later one stands", "Confirmed with the adjuster"],
    rejected: ["Both say the same in different words", "The later document corrects the earlier one"],
    under_review: ["Ask the adjuster which is right", "Ask for the document that settles it"],
  },
  duplicate: {
    accepted: ["The same work is billed twice"],
    rejected: ["Different work on the same item", "Different items", "Different rooms or areas"],
    under_review: ["Ask the contractor what each line covers"],
  },
};

export function reasonChips(f: { code?: string | null; category?: string | null }, status: DispStatus | null): string[] {
  if (!status) return [];
  const code = f.code ?? "";
  const fam = f.category === "duplicate" || DUPLICATE.test(code) ? "duplicate" : PHOTO_TEXT.test(code) ? "photo" : TEXT_TEXT.test(code) ? "text" : null;
  return fam ? (REASONS[fam][status] ?? []) : [];
}

/** The reason dialog for one disposition. Accepting a finding with an amount (or a leakage category) offers "Apply as settlement adjustment".
 *  `onDecided`: called after a decision is saved (not after a reopen), e.g. to move on to the next card.
 *  `deduct` (calm review, 1 Dec 2026): "Accept and deduct", its own deliberate choice: the amount, prefilled and editable,
 *  becomes a settlement adjustment. `quick`: the server takes an accept with no reason, so the reason box is optional. */
export function DispositionDialog({
  claimId,
  finding,
  status,
  onClose,
  onDecided,
  deduct,
  quick,
}: {
  claimId: string;
  finding: { id: string; title: string; amount?: string | null; category?: string | null; code?: string | null; status?: string | null };
  status: DispStatus | null;
  onClose: () => void;
  onDecided?: () => void;
  deduct?: boolean;
  quick?: boolean;
}) {
  const disp = useDisposition(claimId);
  const d = status ? DISPOSITIONS[status] : null;
  const accepting = status === "accepted";
  // a room flag's amount is at stake, not a saving: accepting it deducts nothing, and deducting takes only an amount the
  // reviewer types, with how they worked it out (rooms-v1, the user's choice of 2 Dec 2026; api/claims.py checks it too)
  const room = isRoomFlag(finding.code);
  const deducting = accepting && !!deduct && (!!finding.amount || room);
  const withAmount = accepting && (room ? deducting : !!finding.amount);
  const adjustable = accepting && !deducting && !room && settlesFromEstimate(finding.code) && (!!finding.amount || LEAKAGE.has(finding.category ?? ""));
  return (
    <ReasonModal
      open={!!status}
      title={deducting ? `Confirm and deduct: ${finding.title}` : `${d?.label ?? ""}: ${finding.title}`}
      description={
        deducting
          ? room
            ? `${finding.amount ? `${money(finding.amount, true)} is what the flagged lines put at stake, not a saving: the lighter work still costs something. ` : ""}Type the amount to deduct and say how you worked it out. It becomes a settlement adjustment; reopen the item to take it back.`
            : "The amount becomes a settlement adjustment: it is deducted from this claim's settlement. Reopen the item to take it back. A reason is needed only if you change the amount."
          : room && accepting
            ? "Confirms the room flag. Nothing is deducted: its amount is what is at stake, not a saving. To deduct, use Confirm and deduct on the Rooms tab and type the amount."
            : d?.text(!!finding.amount)
      }
      valueLabel={withAmount ? (deducting ? "Amount to deduct" : "Amount") : undefined}
      initialValue={room ? "" : (finding.amount ?? "")}
      checkbox={adjustable ? { label: "Apply as settlement adjustment", hint: "Without this, accepting records the finding but deducts nothing." } : undefined}
      suggestions={deducting ? [] : reasonChips(finding, status)}
      confirmLabel={deducting ? "Confirm and deduct" : d?.confirm}
      confirmVariant="primary"
      reasonRequired={(room && deducting) || !(quick && accepting)}
      busy={disp.isPending}
      error={status ? disp.error : null}
      onClose={onClose}
      onSubmit={(reason, value, adjust) =>
        status &&
        disp.mutate(
          {
            id: finding.id,
            status,
            reason,
            amount: withAmount ? value : undefined,
            treatment: deducting || (adjustable && adjust) ? "adjust" : undefined,
            prev: finding.status ?? undefined,
          },
          {
            onSuccess: () => {
              onClose();
              if (status !== "open") onDecided?.();
            },
          },
        )
      }
    />
  );
}

export function FindingActions({ f, claimId, onDecided }: { f: FindingT; claimId: string; onDecided?: () => void }) {
  const [mode, setMode] = useState<DispStatus | null>(null);
  const more: DispStatus[] = ["waived", "unable_to_verify", "not_applicable"];
  return (
    <>
      <div className="mt-2.5 flex flex-wrap gap-1.5">
        {isOpenFinding(f.status) ? (
          <>
            <Button size="sm" variant="secondary" onClick={() => setMode("accepted")}>
              {DISPOSITIONS.accepted.icon} Accept
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setMode("rejected")}>
              {DISPOSITIONS.rejected.icon} Reject
            </Button>
            {f.status === "open" && (
              <Button size="sm" variant="ghost" onClick={() => setMode("under_review")}>
                {DISPOSITIONS.under_review.icon} Request information
              </Button>
            )}
            <Menu
              label="More ways to close this finding"
              width="w-48"
              triggerClassName={btnClass("ghost", "sm")}
              trigger={
                <>
                  More <ChevronDown className="size-3.5" aria-hidden />
                </>
              }
              items={more.map((m) => ({ id: m, label: DISPOSITIONS[m].label, icon: DISPOSITIONS[m].icon, onSelect: () => setMode(m) }))}
            />
          </>
        ) : (
          <Button size="sm" variant="ghost" onClick={() => setMode("open")}>
            {DISPOSITIONS.open.icon} Reopen
          </Button>
        )}
      </div>
      <DispositionDialog claimId={claimId} finding={f} status={mode} onClose={() => setMode(null)} onDecided={onDecided} />
    </>
  );
}

const SEV_MARK: Record<string, string> = {
  blocker: "bg-danger",
  high: "bg-danger",
  medium: "bg-warn",
  low: "bg-fg-3",
  info: "bg-fg-3",
};
const STATUS_ORDER: Record<string, number> = {
  open: 0, under_review: 1, evidence_requested: 1, accepted: 2, confirmed: 2, waived: 3, unable_to_verify: 3, not_applicable: 4, rejected: 4, dismissed: 4, resolved: 5,
};
const SEV_ORDER: Record<string, number> = { blocker: 0, high: 1, medium: 2, low: 3, info: 4 };

export function FindingList({
  findings,
  claimId,
  canAct,
  empty,
  inset,
  limit,
}: {
  findings: FindingT[];
  claimId: string;
  canAct: boolean;
  empty?: ReactNode;
  /** Rows carry their own side padding (inside a card's divided list, such as Needs you). */
  inset?: boolean;
  /** Show this many rows, then one "Show N more" row for the rest (long groups in Needs you). */
  limit?: number;
}) {
  const [all, setAll] = useState(false);
  if (!findings.length)
    return empty ? (
      <>{empty}</>
    ) : (
      <Empty icon={<CircleCheck className="size-6" />} title="Nothing flagged">
        The rules and AI checks found nothing here that needs a decision.
      </Empty>
    );
  const sorted = [...findings].sort(
    (a, b) => (STATUS_ORDER[a.status] ?? 9) - (STATUS_ORDER[b.status] ?? 9) || (SEV_ORDER[a.severity] ?? 9) - (SEV_ORDER[b.severity] ?? 9),
  );
  const cut = limit && !all && sorted.length > limit + 1 ? limit : sorted.length;
  return (
    <ul className="divide-y divide-line">
      {sorted.slice(0, cut).map((f, i) => {
        const closed = !isOpenFinding(f.status);
        return (
          <li key={f.id} className={cx("reveal py-3.5", inset ? "px-5 sm:px-6" : "first:pt-0 last:pb-0")} style={vars({ "--i": Math.min(i, 8) })}>
            <div className="flex gap-4">
              <span
                aria-hidden
                className={cx("mt-[7px] size-[7px] shrink-0 rotate-45 rounded-[1.5px]", closed ? "bg-line-2" : (SEV_MARK[f.severity] ?? "bg-fg-3"))}
              />
              <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                    <span className={cx("font-medium", closed ? "text-fg-2" : "text-fg")}>{f.title}</span>
                    <span className={cx("text-[12px]", f.severity === "blocker" && !closed ? "font-medium text-danger" : "text-fg-3")}>
                      {titleCase(f.severity)}
                    </span>
                  </div>
                  {f.detail && <p className="mt-1 max-w-[80ch] text-sm text-pretty text-fg-2">{f.detail}</p>}
                </div>
                <div className="flex shrink-0 items-center gap-2.5">
                  {f.amount && (
                    <span className={cx("num text-base font-semibold", closed ? "text-fg-3" : "text-fg")}>{money(f.amount, true)}</span>
                  )}
                  {/* inside Needs you every row is open: the pill only shows a different status */}
                  {!(inset && f.status === "open") && <Pill status={f.status} />}
                </div>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-fg-3">
                <OriginChip origin={f.origin} version={f.rule_version} />
                {f.category && <span className="chip">{titleCase(f.category)}</span>}
                <SourceButton refs={f.refs} title={f.title} />
                {/* PRD v2.1 §18: a standards evidence check shows its citation and limits */}
                {f.code?.startsWith("STD.") && <TechRef checkId={f.code} />}
                {LEAKAGE.has(f.category ?? "") && isOpenFinding(f.status) && (
                  <span className="text-warn">Potential leakage. Not savings until a reviewer confirms it.</span>
                )}
                {f.disposition && (
                  <span>
                    {titleCase(f.status)} by {f.disposition.by} · {ago(f.disposition.at)}
                    {quoted(f.disposition.reason)}
                    {f.disposition.amount ? ` · ${money(f.disposition.amount, true)}` : ""}
                  </span>
                )}
              </div>
              {canAct && <FindingActions f={f} claimId={claimId} />}
              </div>
            </div>
          </li>
        );
      })}
      {cut < sorted.length && (
        <li className={cx("py-2.5", inset ? "px-5 sm:px-6" : "pb-0")}>
          <button type="button" className="link ml-[23px] text-[13px] font-medium" onClick={() => setAll(true)}>
            Show {sorted.length - cut} more
          </button>
        </li>
      )}
    </ul>
  );
}

/* ---------- validations ---------- */

const OUTCOME = {
  pass: { icon: CircleCheck, cls: "text-ok", label: "Pass" },
  warning: { icon: TriangleAlert, cls: "text-warn", label: "Warning" },
  fail: { icon: CircleX, cls: "text-danger", label: "Fail" },
  not_applicable: { icon: CircleMinus, cls: "text-fg-3", label: "Not applicable" },
} as const;

const COMPARE_LABEL: Record<string, string> = { fnol: "FNOL", policy: "Policy", claim: "Claim record", claim_id: "Claim", reasons: "Why" };

function show(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (Array.isArray(v)) return v.map(show).join(", ");
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

export function CompareTable({ rows }: { rows: Record<string, unknown>[] }) {
  const keys = Array.from(new Set(rows.flatMap((r) => Object.keys(r)))).filter((k) => k !== "match" && k !== "label");
  const hasLabel = rows.some((r) => "label" in r);
  const hasMatch = rows.some((r) => "match" in r);
  return (
    <div className="mt-2 overflow-x-auto rounded-lg shadow-[0_0_0_1px_var(--bd)]">
      <table className="tbl text-xs">
        <thead>
          <tr>
            {hasLabel && <th />}
            {keys.map((k) => (
              <th key={k}>{COMPARE_LABEL[k] ?? titleCase(k)}</th>
            ))}
            {hasMatch && <th className="text-center">Match</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {hasLabel && <td className="font-medium text-slate-700">{show(r.label)}</td>}
              {keys.map((k) => (
                <td key={k} className="text-slate-700">
                  {show(r[k])}
                </td>
              ))}
              {hasMatch && (
                <td className="text-center">
                  {r.match ? <Check className="inline size-4 text-emerald-600" /> : <X className="inline size-4 text-red-500" />}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ValidationList({ validations, claimId, canAct }: { validations: ValidationT[]; claimId: string; canAct: boolean }) {
  if (!validations.length) return <Empty title="No validations yet">Checks run once the FNOL has been read.</Empty>;
  return (
    <ul className="divide-y divide-line">
      {validations.map((v, i) => {
        const o = OUTCOME[v.outcome] ?? OUTCOME.not_applicable;
        const Icon = o.icon;
        return (
          <li key={v.code} className="reveal flex gap-3 py-3.5 first:pt-0 last:pb-0" style={vars({ "--i": Math.min(i, 10) })}>
            <Icon className={cx("mt-px size-[18px] shrink-0", o.cls)} role="img" aria-label={o.label} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-fg">{v.title}</span>
                {v.blocking && v.outcome !== "pass" && v.outcome !== "not_applicable" && <Pill tone="red">Blocks sign-off</Pill>}
              </div>
              {v.detail && <p className="mt-0.5 max-w-[80ch] text-sm text-pretty text-fg-2">{v.detail}</p>}
              {(v.compare ?? []).length > 0 && <CompareTable rows={v.compare} />}
              <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-fg-3">
                {(v.refs ?? []).length > 0 && <SourceButton refs={v.refs} title={v.title} />}
                {v.finding && (
                  <span className="inline-flex items-center gap-1.5">
                    Finding <Pill status={v.finding.status} />
                    {v.finding.disposition && <span>by {v.finding.disposition.by}</span>}
                  </span>
                )}
              </div>
              {v.finding && canAct && <FindingActions f={v.finding} claimId={claimId} />}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
