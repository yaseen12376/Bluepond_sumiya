/** Estimate > Rule Checks (the client's "Claim Audit System" prototype, 7 Dec 2026), in this app's look.
 *
 *  The ten estimate rules as categories ("Review Findings"), each opening its flagged line items. A reviewer's work is
 *  kept as corrections on the server (rule_check_edits): Edit and Corrected Amount never overwrite the values as read,
 *  Delete hides an item with a reason (Restore shows it again), and the status is the finding's own decision, so the
 *  Review tab and Rule Checks always agree. Potential = confirmed (nothing is deducted here), Acceptable = resolved, no
 *  issue, Pending = open; Acceptable and Pending need a reviewer note. Every change writes an audit row. */
import { useMemo, useState, type ReactNode } from "react";
import { ArrowLeft, ChevronRight, Eye, MessageSquare, Pencil, Plus, RotateCcw, Search, Trash2, TriangleAlert } from "lucide-react";
import { useEvidence } from "../Evidence";
import { dateTime, money, plural } from "../../format";
import { useRuleCheckAction, useRuleChecks } from "../../queries/estimate";
import { RC_STATUSES, type RcCategory, type RcItem, type RcStatus, type RcValues } from "../../types/estimate";
import { btnClass, cx, ErrorBox, Field, Modal, Pill, Skeleton, toast, type Tone } from "../ui";

const STATUS_TONE: Record<RcCategory["status"], Tone> = { Draft: "slate", Pending: "amber", Reviewed: "green" };
const ITEM_TEXT: Record<RcStatus, string> = { Potential: "text-danger", Acceptable: "text-fg-3", Pending: "text-warn" };
const ITEM_DOT: Record<RcStatus, string> = { Potential: "bg-danger", Acceptable: "bg-fg-3", Pending: "bg-warn" };
const TH = "uppercase tracking-[0.04em] !text-[11px]";
/** the figure columns: tight, so all thirteen fit beside the sidebar */
const NC = "!px-2";
/** the icon columns (Comments, View, Edit, Delete): as narrow as their button */
const IC = "!px-1 text-center";
const amt = (v: string | null | undefined) => (v === null || v === undefined || v === "" ? "—" : money(v, true));
const num = (v: string | null | undefined) => (v === null || v === undefined || v === "" ? 0 : Number(v));

export function RuleChecks({ claimId, canAct, cat, onCat }: { claimId: string; canAct: boolean; cat: string | null; onCat: (code: string | null) => void }) {
  const q = useRuleChecks(claimId);
  if (q.isPending)
    return (
      <div className="space-y-2 p-4">
        {Array.from({ length: 6 }, (_, i) => (
          <Skeleton key={i} className="h-11" />
        ))}
      </div>
    );
  if (q.isError || !q.data) return <ErrorBox error={q.error} />;
  const d = q.data;
  const canEdit = canAct && d.can_edit;
  const open = cat ? d.categories.find((x) => x.code === cat) : undefined;
  return open ? (
    <CategoryView key={open.code} claimId={claimId} c={open} version={d.version} canEdit={canEdit} onBack={() => onCat(null)} />
  ) : (
    <FindingsList cats={d.categories} version={d.version} onOpen={onCat} />
  );
}

/* ---------- Review Findings: one row per rule ---------- */

function FindingsList({ cats, version, onOpen }: { cats: RcCategory[]; version: string | null; onOpen: (code: string) => void }) {
  const [q, setQ] = useState("");
  const rows = cats
    .filter((c) => c.name.toLowerCase().includes(q.trim().toLowerCase()))
    .sort((a, b) => num(b.leakage) - num(a.leakage) || a.code.localeCompare(b.code));
  return (
    <div className="space-y-3 p-4 sm:p-5">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-[18px] leading-tight font-semibold tracking-[-0.015em] text-fg">Review Findings</h2>
        <span className="ml-auto text-[13px] text-fg-3">
          {cats.length} Categories{version ? ` · estimate ${version}` : ""}
        </span>
      </div>
      <SearchBox value={q} onChange={setQ} placeholder="Search findings…" />
      <div className="overflow-x-auto rounded-xl ring-1 ring-line">
        <table className="tbl tbl-hover">
          <thead>
            <tr>
              <th className={TH}>Item Description</th>
              <th className={cx(TH, "w-[120px]")}>No. of Items</th>
              <th className={cx(TH, "w-[190px]")}>Leakage Identified ↓</th>
              <th className={cx(TH, "w-[150px]")}>Action</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.code} className="cursor-pointer" onClick={() => onOpen(c.code)}>
                <td className="align-middle">
                  <button type="button" className="text-left font-semibold text-fg hover:text-accent focus-visible:outline-2 focus-visible:outline-accent" onClick={() => onOpen(c.code)}>
                    {c.name}
                  </button>
                  {c.hidden > 0 && <span className="ml-2 text-[11.5px] text-fg-3">· {c.hidden} deleted</span>}
                </td>
                <td className="align-middle">
                  <span className="num inline-grid min-w-7 place-items-center rounded-full bg-surface-3 px-2 py-0.5 text-[12px] font-semibold text-fg-2">{c.count}</span>
                </td>
                <td className="num align-middle font-medium text-fg">{money(c.leakage, true)}</td>
                <td className="align-middle">
                  <span className="flex w-[7.5rem] items-center justify-between gap-2">
                    <Pill tone={STATUS_TONE[c.status]} dot>
                      {c.status}
                    </Pill>
                    <ChevronRight className="size-4 text-accent" aria-hidden />
                  </span>
                </td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={4} className="py-8 text-center text-fg-3">
                  No categories match your search.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-fg-3">
        Potential is a reviewer's confirmation, not a saving: nothing is deducted here. The estimate's values as read stay in the history; corrections are kept beside them.
      </p>
    </div>
  );
}

/* ---------- one category: its flagged line items ---------- */

type Ask =
  | { kind: "status"; ids: string[]; status: RcStatus }
  | { kind: "hide"; ids: string[]; all?: boolean }
  | { kind: "comments"; item: RcItem }
  | { kind: "form"; item: RcItem | null };

function CategoryView({ claimId, c, version, canEdit, onBack }: { claimId: string; c: RcCategory; version: string | null; canEdit: boolean; onBack: () => void }) {
  const act = useRuleCheckAction(claimId);
  const show = useEvidence();
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [bulk, setBulk] = useState<RcStatus | "">("");
  const [ask, setAsk] = useState<Ask | null>(null);
  const [showHidden, setShowHidden] = useState(false);
  const shown = c.items.filter((i) => !i.hidden);
  const hidden = c.items.filter((i) => i.hidden);
  const term = q.trim().toLowerCase();
  const items = shown.filter((i) => `${i.section ?? ""} ${i.description ?? ""}`.toLowerCase().includes(term));
  const selN = shown.filter((i) => sel.has(i.id)).length;
  const allSel = shown.length > 0 && selN === shown.length;

  const setStatus = (ids: string[], status: RcStatus, reason = "") =>
    act.mutate(
      { kind: "status", ids, status, reason },
      {
        onSuccess: () => {
          toast(ids.length === 1 ? `Line item set to ${status}` : `${ids.length} line items set to ${status}`);
          setSel(new Set());
          setAsk(null);
        },
      },
    );
  const pickStatus = (ids: string[], status: RcStatus) => (status === "Potential" ? setStatus(ids, status) : setAsk({ kind: "status", ids, status }));
  const view = (i: RcItem) =>
    show({
      refs: i.refs,
      title: i.description ?? c.name,
      value: i.total ? money(i.total, true) : null,
      detail: [i.section, i.note].filter(Boolean).join(" · ") || null,
    });

  return (
    <div className="space-y-4 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button type="button" onClick={onBack} className="inline-flex items-center gap-1.5 text-[13px] font-medium text-fg-3 hover:text-fg">
          <ArrowLeft className="size-4" aria-hidden /> Back to Review Findings
        </button>
        <span className="inline-flex items-center gap-1.5 rounded-lg bg-accent-soft px-3 py-1 text-[13px] text-accent">
          Leakage Identified <b className="num font-semibold">{money(c.leakage, true)}</b>
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-[21px] leading-tight font-semibold tracking-[-0.015em] text-fg">{c.name}</h2>
        {canEdit && (
          <div className="ml-auto flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-[13px] text-fg-2">
              <input
                type="checkbox"
                className="size-4 accent-[var(--ac)]"
                checked={allSel}
                disabled={shown.length === 0}
                onChange={(e) => setSel(e.target.checked ? new Set(shown.map((i) => i.id)) : new Set())}
              />
              Select All
            </label>
            <label className="flex items-center gap-2 rounded-lg px-2.5 py-1 text-[13px] ring-1 ring-line">
              <span className="text-[11.5px] text-fg-3">Status</span>
              <select value={bulk} onChange={(e) => setBulk(e.target.value as RcStatus | "")} className="bg-transparent text-fg outline-none" aria-label="Status for the selected line items">
                <option value="">Select status</option>
                {RC_STATUSES.map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className={btnClass("primary", "sm")}
              disabled={selN === 0 || act.isPending}
              onClick={() => pickStatus(shown.filter((i) => sel.has(i.id)).map((i) => i.id), bulk || "Acceptable")}
              title={bulk ? `Set the selected line items to ${bulk}` : "Sets the selected line items to Acceptable unless you pick a status"}
            >
              Approve All{selN ? ` (${selN})` : ""}
            </button>
            <button
              type="button"
              className="inline-flex items-center gap-1.5 text-[13px] font-medium text-danger hover:underline disabled:opacity-50 disabled:hover:no-underline"
              disabled={shown.length === 0}
              onClick={() => setAsk({ kind: "hide", ids: shown.map((i) => i.id), all: true })}
            >
              <Trash2 className="size-4" aria-hidden /> Delete All
            </button>
          </div>
        )}
      </div>

      {c.alert && (
        <div className="flex items-start gap-2 rounded-xl bg-danger-soft/60 px-4 py-3 text-[13.5px] text-danger shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--rd)_18%,transparent)]">
          <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden /> {c.alert}
        </div>
      )}

      <section className="space-y-3 rounded-xl p-3.5 ring-1 ring-line sm:p-4">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-semibold text-fg-2">Flagged Line Items ({shown.length})</span>
          {canEdit && (
            <button type="button" className={btnClass("secondary", "sm")} onClick={() => setAsk({ kind: "form", item: null })}>
              <Plus className="size-3.5" aria-hidden /> Add Line Item
            </button>
          )}
          <span className="ml-auto flex flex-wrap gap-3.5 text-[12.5px] text-fg-3">
            {RC_STATUSES.map((s) => (
              <span key={s} className="inline-flex items-center gap-1.5">
                <span className={cx("size-2 rounded-full", ITEM_DOT[s])} aria-hidden />
                {s}: <span className="num">{c.counts[s]}</span>
              </span>
            ))}
          </span>
        </div>
        <SearchBox value={q} onChange={setQ} placeholder="Search line items…" />
        <div className="overflow-x-auto rounded-lg ring-1 ring-line">
          <table className="tbl">
            <thead>
              <tr>
                {canEdit && (
                  <th className="w-8">
                    <span className="sr-only">Select</span>
                  </th>
                )}
                <th className={TH}>Description</th>
                <th className={cx(TH, NC, "w-[6.5rem] text-right !whitespace-normal")}>Leakage Identified</th>
                <th className={cx(TH, NC, "text-right")}>RCV</th>
                <th className={cx(TH, NC, "text-right")}>ACV</th>
                <th className={cx(TH, NC, "text-right")}>Total</th>
                <th className={cx(TH, NC)}>Page</th>
                <th className={TH}>Status</th>
                <th className={cx(TH, NC, "w-[6.5rem] text-right !whitespace-normal")}>Corrected Amount</th>
                <th className={cx(TH, IC)}>Comments</th>
                <th className={cx(TH, IC)}>View</th>
                {canEdit && <th className={cx(TH, IC)}>Edit</th>}
                {canEdit && <th className={cx(TH, IC, "!pr-4")}>Delete</th>}
              </tr>
            </thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.id} className={cx(i.status === "Potential" && "bg-danger-soft/35", i.status === "Acceptable" && "bg-surface-2/60 text-fg-3")}>
                  {canEdit && (
                    <td className="!pt-3">
                      <input
                        type="checkbox"
                        className="size-4 accent-[var(--ac)]"
                        aria-label="Select line item"
                        checked={sel.has(i.id)}
                        onChange={(e) =>
                          setSel((s) => {
                            const n = new Set(s);
                            if (e.target.checked) n.add(i.id);
                            else n.delete(i.id);
                            return n;
                          })
                        }
                      />
                    </td>
                  )}
                  <td className="max-w-[18rem] min-w-[12rem]">
                    <ItemName i={i} />
                  </td>
                  <td className={cx(NC, "num text-right font-medium whitespace-nowrap text-fg")}>{amt(i.leakage)}</td>
                  <td className={cx(NC, "num text-right whitespace-nowrap")}>{amt(i.rcv)}</td>
                  <td className={cx(NC, "num text-right whitespace-nowrap")}>{amt(i.acv)}</td>
                  <td className={cx(NC, "num text-right whitespace-nowrap")}>{amt(i.total)}</td>
                  <td className={cx(NC, "num")}>{i.page ?? "—"}</td>
                  <td>
                    {canEdit ? (
                      <select
                        aria-label="Status"
                        value={i.status}
                        disabled={act.isPending}
                        onChange={(e) => pickStatus([i.id], e.target.value as RcStatus)}
                        className={cx("rounded-md bg-transparent py-0.5 pr-1 text-[13px] font-semibold outline-none ring-1 ring-line hover:ring-line-2", ITEM_TEXT[i.status])}
                      >
                        {RC_STATUSES.map((s) => (
                          <option key={s}>{s}</option>
                        ))}
                      </select>
                    ) : (
                      <span className={cx("text-[13px] font-semibold", ITEM_TEXT[i.status])}>{i.status}</span>
                    )}
                  </td>
                  <td className={cx(NC, "num text-right whitespace-nowrap")}>{amt(i.corrected_amount)}</td>
                  <td className={IC}>
                    <IconCell title="Comments" onClick={() => setAsk({ kind: "comments", item: i })}>
                      <MessageSquare className="size-4" aria-hidden />
                      {i.comments.length > 0 && (
                        <span className="num absolute -top-1.5 -right-2 rounded-full bg-accent-soft px-1.5 text-[10px] font-semibold text-accent">{i.comments.length}</span>
                      )}
                    </IconCell>
                  </td>
                  <td className={IC}>
                    <IconCell title={i.refs.length ? "View source document" : "No source for this line item"} disabled={!i.refs.length} onClick={() => view(i)} className="text-accent">
                      <Eye className="size-4" aria-hidden />
                    </IconCell>
                  </td>
                  {canEdit && (
                    <td className={IC}>
                      <IconCell title="Edit" onClick={() => setAsk({ kind: "form", item: i })}>
                        <Pencil className="size-4" aria-hidden />
                      </IconCell>
                    </td>
                  )}
                  {canEdit && (
                    <td className={cx(IC, "!pr-4")}>
                      <IconCell title="Delete" onClick={() => setAsk({ kind: "hide", ids: [i.id] })} className="text-danger">
                        <Trash2 className="size-4" aria-hidden />
                      </IconCell>
                    </td>
                  )}
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td colSpan={canEdit ? 13 : 10} className="py-8 text-center text-fg-3">
                    {shown.length
                      ? "No line items match your search."
                      : `Nothing flagged under this rule${version ? ` on estimate ${version}` : ""}.${canEdit ? " Use Add Line Item to flag one by hand." : ""}`}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {hidden.length > 0 && (
          <div className="space-y-2">
            <button type="button" className="text-[12.5px] font-medium text-fg-3 hover:text-fg" onClick={() => setShowHidden((x) => !x)} aria-expanded={showHidden}>
              {showHidden ? "Hide" : "Show"} deleted line items ({hidden.length})
            </button>
            {showHidden && (
              <ul className="divide-y divide-line rounded-lg ring-1 ring-line">
                {hidden.map((i) => (
                  <li key={i.id} className="flex flex-wrap items-center gap-3 px-3.5 py-2.5 text-[13px]">
                    <span className="min-w-0 flex-1 text-fg-3 line-through">{i.description ?? "Line item"}</span>
                    <span className="text-[12px] text-fg-3">Deleted: {i.hidden_reason}</span>
                    {canEdit && (
                      <button
                        type="button"
                        className={btnClass("ghost", "sm")}
                        disabled={act.isPending}
                        onClick={() => act.mutate({ kind: "hide", ids: [i.id], reason: "", hidden: false }, { onSuccess: () => toast("Line item restored") })}
                      >
                        <RotateCcw className="size-3.5" aria-hidden /> Restore
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>

      {ask?.kind === "status" && (
        <ReasonDialog
          title={`Set ${plural(ask.ids.length, "line item")} to ${ask.status}`}
          body={
            ask.status === "Acceptable"
              ? "Acceptable resolves the flag as no issue. Say why, for the audit trail."
              : "Pending puts the flag back to open. Say why, for the audit trail."
          }
          confirm={`Set to ${ask.status}`}
          busy={act.isPending}
          onClose={() => setAsk(null)}
          onConfirm={(reason) => setStatus(ask.ids, ask.status, reason)}
        />
      )}
      {ask?.kind === "hide" && (
        <ReasonDialog
          title={ask.all ? "Delete all line items?" : "Delete line item?"}
          body={`${ask.all ? `All ${plural(ask.ids.length, "line item")} in ${c.name} are` : "The line item is"} hidden from Rule Checks, never removed: you can restore ${ask.all ? "them" : "it"}. A line item still Pending is resolved as no issue with the same note.`}
          confirm={ask.all ? "Delete All" : "Delete"}
          danger
          busy={act.isPending}
          onClose={() => setAsk(null)}
          onConfirm={(reason) =>
            act.mutate(
              { kind: "hide", ids: ask.ids, reason, hidden: true },
              {
                onSuccess: () => {
                  toast(ask.ids.length === 1 ? "Line item deleted" : `${ask.ids.length} line items deleted`);
                  setSel(new Set());
                  setAsk(null);
                },
              },
            )
          }
        />
      )}
      {ask?.kind === "comments" && <CommentsDialog claimId={claimId} item={c.items.find((x) => x.id === ask.item.id) ?? ask.item} canEdit={canEdit} onClose={() => setAsk(null)} />}
      {ask?.kind === "form" && <ItemForm claimId={claimId} c={c} item={ask.item} onClose={() => setAsk(null)} />}
    </div>
  );
}

function ItemName({ i }: { i: RcItem }) {
  const changed = Object.entries(i.corrected);
  return (
    <div className="space-y-0.5">
      {i.section && <div className="font-semibold text-fg">{i.section}</div>}
      <div className={cx("text-[12.5px] text-pretty", i.section ? "text-fg-2" : "font-medium text-fg")}>{i.description ?? "—"}</div>
      {(i.kind === "person" || changed.length > 0) && (
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
          {i.kind === "person" && <Pill tone="blue">Added by hand</Pill>}
          {changed.length > 0 && (
            <span title={`As read: ${changed.map(([k, v]) => `${k} ${v.machine ?? "blank"}`).join("; ")}`}>
              <Pill tone="amber">Corrected</Pill>
            </span>
          )}
        </div>
      )}
    </div>
  );
}

function IconCell({ title, onClick, disabled, className, children }: { title: string; onClick: () => void; disabled?: boolean; className?: string; children: ReactNode }) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      disabled={disabled}
      onClick={onClick}
      className={cx(
        "relative mx-auto grid size-8 place-items-center rounded-lg text-fg-2 hover:bg-surface-3 focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-40 disabled:hover:bg-transparent",
        className,
      )}
    >
      {children}
    </button>
  );
}

function SearchBox({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return (
    <label className="relative block">
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-3" aria-hidden />
      <input type="search" className="input pl-9" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label={placeholder.replace("…", "")} />
    </label>
  );
}

/* ---------- dialogs ---------- */

function ReasonDialog({
  title,
  body,
  confirm,
  danger,
  busy,
  onClose,
  onConfirm,
}: {
  title: string;
  body: string;
  confirm: string;
  danger?: boolean;
  busy: boolean;
  onClose: () => void;
  onConfirm: (reason: string) => void;
}) {
  const [reason, setReason] = useState("");
  const ok = reason.trim().length >= 3;
  return (
    <Modal
      open
      onClose={onClose}
      title={title}
      footer={
        <>
          <button type="button" className={btnClass("secondary")} onClick={onClose}>
            Cancel
          </button>
          <button type="button" className={btnClass(danger ? "danger" : "primary")} disabled={!ok || busy} onClick={() => onConfirm(reason.trim())}>
            {confirm}
          </button>
        </>
      }
    >
      <div className="space-y-3">
        <p className="text-[13.5px] text-pretty text-fg-2">{body}</p>
        <Field label="Reviewer note" required hint="At least 3 characters. Kept in the audit trail.">
          <textarea className="input min-h-[84px]" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reviewer note (required)" autoFocus />
        </Field>
      </div>
    </Modal>
  );
}

function CommentsDialog({ claimId, item, canEdit, onClose }: { claimId: string; item: RcItem; canEdit: boolean; onClose: () => void }) {
  const act = useRuleCheckAction(claimId);
  const [text, setText] = useState("");
  return (
    <Modal
      open
      onClose={onClose}
      title="Comments"
      footer={
        <>
          <button type="button" className={btnClass("secondary")} onClick={onClose}>
            {canEdit ? "Cancel" : "Close"}
          </button>
          {canEdit && (
            <button
              type="button"
              className={btnClass("primary")}
              disabled={!text.trim() || act.isPending}
              onClick={() => act.mutate({ kind: "comment", id: item.id, text: text.trim() }, { onSuccess: () => (setText(""), toast(`Comment added on ${item.description ?? "the line item"}`)) })}
            >
              Add Comment
            </button>
          )}
        </>
      }
    >
      <div className="space-y-3">
        <p className="text-[13px] text-fg-3">{item.description}</p>
        <div className="max-h-56 space-y-1.5 overflow-y-auto scroll-thin">
          {item.comments.length ? (
            item.comments.map((m, n) => (
              <div key={n} className="rounded-lg px-3 py-2 ring-1 ring-line">
                <div className="text-[11.5px] text-fg-3">
                  {m.by} · {dateTime(m.at)} UTC
                </div>
                <div className="text-[13.5px] text-pretty whitespace-pre-wrap text-fg">{m.text}</div>
              </div>
            ))
          ) : (
            <p className="text-[13px] text-fg-3">No comments yet.</p>
          )}
        </div>
        {canEdit && (
          <Field label="Add comment">
            <textarea className="input min-h-[72px]" value={text} onChange={(e) => setText(e.target.value)} />
          </Field>
        )}
      </div>
    </Modal>
  );
}

const MONEY_FIELDS = ["rcv", "acv", "total", "leak", "corrected_amount"] as const;
const isAmount = (v: string) => v.trim() === "" || /^\$?\s*\d{1,3}(,?\d{3})*(\.\d{1,2})?$|^\$?\s*\d+(\.\d{1,2})?$/.test(v.trim());

function ItemForm({ claimId, c, item, onClose }: { claimId: string; c: RcCategory; item: RcItem | null; onClose: () => void }) {
  const act = useRuleCheckAction(claimId);
  const start = useMemo<RcValues>(
    () => ({
      section: item?.section ?? "",
      description: item?.description ?? "",
      page: item?.page != null ? String(item.page) : "",
      rcv: item?.rcv ?? "",
      acv: item?.acv ?? "",
      total: item?.total ?? "",
      leak: item?.leak ?? "",
      corrected_amount: item?.corrected_amount ?? "",
    }),
    [item],
  );
  const [v, setV] = useState<RcValues>(start);
  const bad = MONEY_FIELDS.filter((k) => !isAmount(v[k]));
  const badPage = v.page.trim() !== "" && !/^\d{1,4}$/.test(v.page.trim());
  const ok = v.description.trim().length > 0 && bad.length === 0 && !badPage;
  const set = (k: keyof RcValues) => (e: { target: { value: string } }) => setV((x) => ({ ...x, [k]: e.target.value }));
  const err = (k: (typeof MONEY_FIELDS)[number]) => (bad.includes(k) ? "An amount, like 1,250.00" : null);

  const save = () => {
    if (!item) {
      const body = {
        rule: c.code,
        description: v.description.trim(),
        section: v.section.trim() || null,
        page: v.page.trim() ? Number(v.page) : null,
        rcv: v.rcv.trim() || null,
        acv: v.acv.trim() || null,
        total: v.total.trim() || null,
        leak: v.leak.trim() || null,
        corrected_amount: v.corrected_amount.trim() || null,
      };
      act.mutate({ kind: "add", body }, { onSuccess: () => (toast(`Line item added to ${c.name}`), onClose()) });
      return;
    }
    const values: Record<string, string | null> = {};
    for (const k of ["section", "description", "page", "rcv", "acv", "total", "leak"] as const)
      if (v[k].trim() !== start[k].trim()) values[k] = v[k].trim() || null;
    const body: Record<string, unknown> = {};
    if (Object.keys(values).length) body.values = values;
    if (v.corrected_amount.trim() !== start.corrected_amount.trim()) body.corrected_amount = v.corrected_amount.trim() || null;
    if (!Object.keys(body).length) return onClose();
    act.mutate({ kind: "edit", id: item.id, body }, { onSuccess: () => (toast("Line item saved. The values as read stay in the history."), onClose()) });
  };

  return (
    <Modal
      open
      onClose={onClose}
      width="max-w-2xl"
      title={
        <span>
          {item ? "Edit Line Item" : "Add Line Item"} <span className="ml-1 text-[13px] font-normal text-fg-3">{c.name}</span>
        </span>
      }
      footer={
        <>
          <button type="button" className={btnClass("secondary")} onClick={onClose}>
            Cancel
          </button>
          <button type="button" className={btnClass("primary")} disabled={!ok || act.isPending} onClick={save}>
            {item ? "Save Changes" : "Add Line Item"}
          </button>
        </>
      }
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Section">
          <input className="input" value={v.section} onChange={set("section")} placeholder="e.g. Roofing" />
        </Field>
        <Field label="Estimate Page" error={badPage ? "A page number" : null}>
          <input className="input" inputMode="numeric" value={v.page} onChange={set("page")} />
        </Field>
        <Field label="Description" required className="sm:col-span-2">
          <input className="input" value={v.description} onChange={set("description")} />
        </Field>
        <Field label="RCV" error={err("rcv")}>
          <input className="input num" inputMode="decimal" value={v.rcv} onChange={set("rcv")} />
        </Field>
        <Field label="ACV" error={err("acv")}>
          <input className="input num" inputMode="decimal" value={v.acv} onChange={set("acv")} />
        </Field>
        <Field label="Total" error={err("total")}>
          <input className="input num" inputMode="decimal" value={v.total} onChange={set("total")} placeholder="Defaults to RCV" />
        </Field>
        <Field label="Leakage Identified" error={err("leak")}>
          <input className="input num" inputMode="decimal" value={v.leak} onChange={set("leak")} />
        </Field>
        <Field label="Corrected Amount" error={err("corrected_amount")} hint="Leakage becomes Total − Corrected Amount" className="sm:col-span-2">
          <input className="input num" inputMode="decimal" value={v.corrected_amount} onChange={set("corrected_amount")} />
        </Field>
      </div>
      {item?.kind === "machine" && (
        <p className="mt-3 text-xs text-fg-3">The values as read from the estimate stay in the history; your changes are kept beside them and are in the audit trail.</p>
      )}
    </Modal>
  );
}
