import { useState } from "react";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BadgeCheck,
  Banknote,
  Calculator,
  Circle,
  CircleCheck,
  CircleDot,
  CircleX,
  FileArchive,
  FileDown,
  Hourglass,
  LoaderCircle,
  Lock,
  Scale,
  Send,
  ShieldCheck,
  Stamp,
  Undo2,
  Unlock,
  UserRoundCheck,
} from "lucide-react";
import { api, ApiError } from "../../api";
import type { ApprovalT, CalcStepT, ExceptionT, PaymentT, SettlementViewT } from "../../types";
import type { AuthorityLevelT, SettlementExtraT } from "../../types/settlement";
import { date, dateTime, money, plural, todayIso } from "../../format";
import { useRefreshClaim } from "../../hooks";
import { SourceButton } from "../../components/Evidence";
import { NeedRow, StageScreen } from "../../components/StageScreen";
import { FindingHow, ReviewList } from "../../components/reviewlist/ReviewList";
import { findingRow, firstSentence, quickOn, readingsGroup, stageProgress, type ReviewGroupVM, type WaitingVM } from "../../components/reviewlist/model";
import { BridgeProof, BridgeTable, RowChip } from "../../components/finance";
import { stageRoute, stageShort } from "../../stages";
import { vars } from "../../components/motion";
import { Amount, btnClass, Button, Card, cx, Disclosure, ErrorBox, Field, Modal, Pill, Skeleton, toast, type Tone } from "../../components/ui";
import { useClaim } from "./ClaimLayout";
import { SettlementViews } from "../../components/SettlementViews";

/* ---------- shared ---------- */

/** Every action posts to the API and gets the whole settlement state back: the browser never computes money. */
function useAct(claimId: string) {
  const qc = useQueryClient();
  const refresh = useRefreshClaim(claimId);
  return useMutation({
    mutationFn: (a: { path: string; body?: unknown; ok: string }) => api.post<SettlementViewT>(`/api/claims/${claimId}/${a.path}`, a.body ?? {}),
    onSuccess: (data, a) => {
      qc.setQueryData(["claim", claimId, "settlement"], data);
      refresh();
      toast(a.ok);
    },
  });
}

function Problems({ error }: { error: unknown }) {
  if (!error) return null;
  const list = error instanceof ApiError ? error.problems : [];
  if (!list.length) return <ErrorBox error={error} />;
  return (
    <div className="rounded-lg bg-red-50 px-3.5 py-3 text-sm text-red-800 ring-1 ring-red-200">
      <div className="font-medium">{(error as Error).message}</div>
      <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-[13px]">
        {list.map((p) => (
          <li key={p}>{p}</li>
        ))}
      </ul>
    </div>
  );
}

const less = (v: string | null | undefined) => (v === null || v === undefined ? "—" : /^-?0*(\.0*)?$/.test(v) ? money("0", true) : `(${money(v, true)})`);

/* ---------- hero: where the claim stands ---------- */

function Hero({ v }: { v: SettlementViewT }) {
  const calc = v.calculation;
  const result = calc && !calc.stale ? calc.result : v.live.result;
  const confirmed = v.payments.find((p) => p.status === "confirmed");
  const processing = v.payments.find((p) => p.status === "requested" || p.status === "sent");
  const steps = [
    { key: "calc", label: "Calculated", done: !!calc },
    { key: "submitted", label: "Submitted", done: !!calc && calc.status !== "draft" },
    { key: "approved", label: "Approved", done: calc?.status === "approved" },
    { key: "paid", label: processing && !confirmed ? "Payment processing" : "Paid", done: !!confirmed, busy: !!processing && !confirmed },
    { key: "closed", label: "Closed", done: v.locked },
  ];
  const at = steps.findIndex((x) => !x.done);
  return (
    <section className="card reveal overflow-hidden">
      <div className="grid gap-6 px-6 py-5 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.4fr)] lg:items-center">
        <div>
          <div className="text-[12.5px] font-medium text-fg-2">
            {calc ? (calc.status === "approved" ? "Approved net settlement" : "Recommended net settlement") : "Net settlement, live preview"}
          </div>
          <div className="mt-1.5 flex flex-wrap items-baseline gap-3">
            <span className="num text-[36px] leading-none font-semibold tracking-[-0.02em] text-fg">{result ? <Amount value={money(result.net, true)} /> : "—"}</span>
            {/* the steps on the right already show draft, submitted and approved; the pill only adds what they cannot */}
            {calc && (calc.stale || !["draft", "submitted", "approved"].includes(calc.status)) && (
              <Pill status={calc.stale ? "warning" : calc.status} dot>
                {calc.stale ? "Inputs changed" : calc.status_label}
              </Pill>
            )}
          </div>
          {result && (
            <p className="mt-2 text-[13px] text-fg-2">
              RCV {money(result.gross, true)} · ACV {money(result.acv, true)} · deductible {money(result.deductible, true)}
            </p>
          )}
        </div>
        <ol className="flex items-start" aria-label="Where the settlement stands">
          {steps.map((x, i) => {
            const current = i === at;
            return (
              <li key={x.key} className="reveal relative flex flex-1 flex-col items-center text-center" style={vars({ "--i": i })}>
                {i > 0 && <span aria-hidden className={cx("absolute top-[9px] right-1/2 h-px w-full", steps[i - 1].done ? "bg-ok/60" : "bg-line-2")} />}
                <span aria-hidden className="relative z-10 grid size-[18px] place-items-center rounded-full bg-surface">
                  {x.done ? (
                    <CircleCheck className="size-[18px] text-ok" />
                  ) : x.busy ? (
                    <LoaderCircle className="size-4 animate-spin text-accent" />
                  ) : current ? (
                    <CircleDot className="size-[18px] text-accent" />
                  ) : (
                    <Circle className="size-[18px] text-line-2" />
                  )}
                </span>
                <span className={cx("mt-2 px-1 text-[12px] leading-tight", x.done ? "text-fg" : current || x.busy ? "font-medium text-accent" : "text-fg-3")}>
                  {x.label}
                  <span className="sr-only">{x.done ? " (done)" : current ? " (next)" : ""}</span>
                </span>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}

/** The prototype's settlement figures (7 Dec 2026), each the server's own value: the latest Statement of Loss, the
 *  recommendation's inputs and result, and the settlement letter. A figure the claim does not have yet shows "—". */
function Tiles({ v }: { v: SettlementViewT & SettlementExtraT }) {
  const r = v.calculation && !v.calculation.stale ? v.calculation.result : v.live.result;
  const sol = v.sol?.latest;
  const lt = v.letter;
  const diff = lt?.difference_vs_sol ?? null;
  const off = !!diff && Number(diff) !== 0;
  const tiles: { label: string; value: string | null | undefined; sub?: string; tone?: string; hi?: boolean }[] = [
    { label: `Latest SOL Amount${sol ? ` (${sol.label})` : ""}`, value: sol?.net, sub: sol ? date(sol.date) : "No Statement of Loss yet" },
    { label: "Approved Estimate (RCV)", value: r?.gross, sub: v.calculation?.status === "approved" ? "Approved" : "Not approved yet" },
    { label: "Applicable Deductible", value: r?.deductible, sub: "Applied once" },
    { label: "Recoverable Depreciation", value: r?.recoverable_depreciation_held, sub: "Held back" },
    { label: "Prior Payments", value: r?.prior_payments, sub: "Verified only" },
    { label: "Settlement Letter Amount", value: lt?.net, sub: lt ? (lt.number ?? lt.filename) : "No letter yet", tone: off ? "text-danger" : undefined },
    { label: "Net Settlement (recommended)", value: r?.net, sub: v.calculation ? v.calculation.status_label : "Live preview", hi: true },
    { label: `Difference${lt?.sol_label ? ` (letter vs SOL ${lt.sol_label})` : ""}`, value: diff, sub: off ? "Letter minus the SOL net" : diff ? "They agree" : "—", tone: off ? "text-danger" : diff ? "text-ok" : undefined },
  ];
  return (
    <section aria-label="Settlement figures" className="card reveal grid grid-cols-2 gap-px overflow-hidden bg-line sm:grid-cols-4">
      {tiles.map((t) => (
        <div key={t.label} className={cx("bg-surface px-4 py-3", t.hi && "bg-accent-soft/60")}>
          <div className="text-[11.5px] text-fg-3">{t.label}</div>
          <div className={cx("num mt-1 text-[17px] font-semibold text-fg", t.tone)}>{t.value ? money(t.value, true) : "—"}</div>
          {t.sub && <div className="mt-0.5 truncate text-[11.5px] text-fg-3">{t.sub}</div>}
        </div>
      ))}
    </section>
  );
}

/* ---------- derivation ---------- */

function StepRow({ s, claimId, i }: { s: CalcStepT; claimId: string; i: number }) {
  const net = s.op === "total";
  const sub = s.op === "subtotal";
  const info = s.op === "info";
  return (
    <li
      className={cx(
        "reveal grid grid-cols-[22px_minmax(0,1fr)_auto_44px] items-start gap-x-3 px-5 py-3",
        sub && "bg-surface-2/70",
        net && "border-t border-line-2 bg-surface-2 py-3.5",
      )}
      style={vars({ "--i": i })}
    >
      <span className={cx("num pt-px text-[12px]", net || sub ? "font-semibold text-fg" : "text-fg-3")}>{s.n}</span>
      <div className="min-w-0">
        <div className={cx("text-[13.5px]", net || sub ? "font-semibold text-fg" : info ? "text-fg-3" : "text-fg-2")}>{s.label}</div>
        <div className="mt-0.5 text-xs text-pretty text-fg-3">
          {s.basis}
          {s.link && (
            <>
              {" · "}
              <Link to={`/claims/${claimId}/${s.link}`} className="link">
                source stage
              </Link>
            </>
          )}
        </div>
      </div>
      <div className="text-right">
        <div className={cx("num whitespace-nowrap", net ? "text-lg font-semibold text-fg" : sub || s.op === "=" ? "font-semibold text-fg" : info ? "text-fg-3" : "text-fg-2")}>
          {info ? "—" : s.op === "-" ? less(s.amount) : money(s.amount, true)}
        </div>
        {s.op === "-" && s.running && <div className="num mt-0.5 text-[11px] text-fg-3">= {money(s.running, true)}</div>}
      </div>
      <span className="text-right">{s.refs.length > 0 && <SourceButton refs={s.refs} title={s.label} value={info ? null : money(s.amount, true)} />}</span>
    </li>
  );
}

function Recommendation({ v, claimId, onSubmit, onDecide }: { v: SettlementViewT; claimId: string; onSubmit: () => void; onDecide: (a: Decision) => void }) {
  const act = useAct(claimId);
  const calc = v.calculation;
  const steps = calc ? calc.steps : v.live.steps;
  const pending = calc?.approvals.find((a) => a.status === "pending");
  const mine = !!pending && v.can.approve && (v.can.override || pending.candidates.some((x) => x.id === v.me.id));
  const needsCalc = !calc || calc.stale || calc.status === "rejected" || calc.status === "returned";
  const active = v.payments.some((p) => ["requested", "sent", "confirmed"].includes(p.status));
  return (
    <Card
      title="Calculation Bridge"
      subtitle={
        calc ? (
          <>
            Deterministic · <span className="mono-id">{calc.id}</span> · {calc.status_label} · by {calc.created_by ?? "—"} {date(calc.created_at)}
          </>
        ) : (
          "Deterministic · live preview from the current inputs. Calculate to store it with its inputs and steps."
        )
      }
      className="h-full"
      flush
    >
      <ol className="py-2">
        {steps.map((s, i) => (
          <StepRow key={s.key} s={s} claimId={claimId} i={i} />
        ))}
      </ol>
      <div className="space-y-3 border-t border-line px-5 py-4">
        {v.live.not_deducted.count > 0 && (
          <p className="flex items-start gap-2 text-xs text-fg-3">
            <Scale className="mt-px size-3.5 shrink-0" />
            <span>
              {plural(v.live.not_deducted.count, "open flag")} ({money(v.live.not_deducted.amount, true)}) not deducted: potential variances count only once a reviewer
              confirms them.
            </span>
          </p>
        )}
        <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-fg-3">
          <span>How this was found: {(calc?.result ?? v.live.result)?.method ?? "demo methodology, pending carrier approval"}</span>
          <span className="chip mono-id">{(calc?.inputs ?? v.live.inputs).ruleset}</span>
          <span className="chip">{(calc?.inputs ?? v.live.inputs).rounding ?? "Half up to 0.01"}</span>
          <span className="chip mono-id" title="Fingerprint of the material inputs. Any change makes the stored calculation stale.">
            # {(calc?.fingerprint ?? v.live.inputs.fingerprint).slice(0, 10)}
          </span>
        </div>
        {!v.locked && (
          <div className="flex flex-wrap items-center gap-2 pt-1">
            {v.can.recommend && needsCalc && !active && (
              <Button
                variant="primary"
                loading={act.isPending}
                disabled={!v.live.result}
                onClick={() => act.mutate({ path: "settlement/calculate", ok: "Recommendation calculated and stored" })}
              >
                <Calculator className="size-4" /> {calc ? "Recalculate" : "Calculate recommendation"}
              </Button>
            )}
            {v.can.recommend && calc?.status === "draft" && !calc.stale && (
              <Button variant="primary" onClick={onSubmit}>
                <Send className="size-4" /> Submit for approval
              </Button>
            )}
            {mine && pending && !calc?.stale && (
              <>
                <Button variant="success" onClick={() => onDecide({ level: pending.level, label: pending.label, action: "approve" })}>
                  <BadgeCheck className="size-4" /> Approve
                </Button>
                <Button variant="danger" onClick={() => onDecide({ level: pending.level, label: pending.label, action: "reject" })}>
                  <CircleX className="size-4" /> Reject
                </Button>
                <Button variant="secondary" onClick={() => onDecide({ level: pending.level, label: pending.label, action: "request_info" })}>
                  Request information
                </Button>
              </>
            )}
            {pending && !mine && (
              <span className="text-xs text-fg-3">
                <Hourglass className="mr-1 inline size-3.5" aria-hidden />
                Waiting for {pending.label.toLowerCase()}
                {pending.candidates.length ? ` by ${pending.candidates.map((x) => x.name).join(" or ")}` : ""}
              </span>
            )}
          </div>
        )}
        {act.error != null && <Problems error={act.error} />}
      </div>
    </Card>
  );
}

/* ---------- approvals ---------- */

type Decision = { level: number; label: string; action: "approve" | "reject" | "request_info" };

const APPROVAL_ICON: Record<ApprovalT["status"], { icon: typeof Circle; cls: string }> = {
  approved: { icon: CircleCheck, cls: "text-ok" },
  pending: { icon: CircleDot, cls: "text-accent" },
  not_started: { icon: Circle, cls: "text-line-2" },
  rejected: { icon: CircleX, cls: "text-danger" },
  info_requested: { icon: Undo2, cls: "text-warn" },
};

function Approvals({ v }: { v: SettlementViewT }) {
  const calc = v.calculation;
  const chain = calc && calc.approvals.length ? calc.approvals : null;
  return (
    <Card title="Approvals" subtitle={`Authority routing under ${v.ruleset}`} className="flex-1">
      {chain ? (
        <ol className="relative space-y-5">
          {chain.map((a, i) => {
            const I = APPROVAL_ICON[a.status];
            return (
              <li key={a.level} className="reveal relative flex gap-3.5" style={vars({ "--i": i })}>
                {i < chain.length - 1 && (
                  <span className={cx("absolute top-6 bottom-[-18px] left-[9px] w-px", a.status === "approved" ? "bg-ok/60" : "bg-line-2")} aria-hidden />
                )}
                <span className="relative z-10 mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-surface">
                  <I.icon role="img" aria-label={a.status_label} className={cx("size-5", I.cls)} />
                </span>
                <div className="min-w-0 flex-1 pt-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-fg">{a.label}</span>
                    <Pill tone={APPROVAL_TONE[a.status] ?? "slate"}>{a.status_label}</Pill>
                  </div>
                  {a.by ? (
                    <p className="mt-0.5 text-[13px] text-slate-600">
                      {a.by}
                      {a.title ? `, ${a.title}` : ""} · {dateTime(a.decided_at)}
                    </p>
                  ) : a.status === "pending" ? (
                    <p className="mt-0.5 text-[13px] text-slate-600">
                      Waiting for {a.candidates.length ? a.candidates.map((x) => `${x.name}${x.authority_limit ? ` (limit ${money(x.authority_limit)})` : ""}`).join(" or ") : "an approver with enough authority"}
                    </p>
                  ) : (
                    <p className="mt-0.5 text-[13px] text-slate-400">Not started</p>
                  )}
                  {a.comment && <p className="mt-1.5 rounded-lg bg-surface-2 px-3 py-2 text-[13px] text-pretty text-fg-2 shadow-[0_0_0_1px_var(--bd)]">“{a.comment}”</p>}
                  {(a.authority_rule || a.required_authority) && (
                    <p className="mt-1.5 flex items-start gap-1.5 text-[11.5px] text-pretty text-slate-500">
                      <ShieldCheck className="mt-px size-3.5 shrink-0" />
                      {a.authority_rule ?? `Needs authority of at least ${money(a.required_authority, true)}`}
                    </p>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      ) : (
        <div className="space-y-4">
          <ol className="space-y-3 text-[13px]">
            {[
              ["1", "Examiner recommendation", "The examiner who submits it. They cannot approve it."],
              ["2", "Claims manager approval", "A different person reviews the derivation and the exceptions."],
              ["3", "Final approval", `Added when the net is above ${money(v.manager_band)}: an approver whose authority covers the amount.`],
            ].map(([n, t, d], i) => (
              <li key={n} className="reveal flex gap-3" style={vars({ "--i": i })}>
                <span className="num w-4 shrink-0 pt-px text-[12px] text-fg-3">{n}</span>
                <div>
                  <div className="font-medium text-ink">{t}</div>
                  <div className="text-xs text-pretty text-slate-500">{d}</div>
                </div>
              </li>
            ))}
          </ol>
          <div className="rounded-xl bg-surface-2 px-4 py-3 shadow-[0_0_0_1px_var(--bd)]">
            <div className="eyebrow">Approvers on file</div>
            <ul className="mt-1.5 space-y-1 text-[13px]">
              {v.approvers.map((a) => (
                <li key={a.id} className="flex items-center justify-between gap-3">
                  <span className="text-slate-700">
                    {a.name} <span className="text-slate-400">· {a.title}</span>
                  </span>
                  <span className="num text-xs text-slate-500">limit {money(a.authority_limit)}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
      {(v as SettlementViewT & SettlementExtraT).authority?.length > 0 && (
        <AuthorityChain levels={(v as SettlementViewT & SettlementExtraT).authority} meId={v.me.id} />
      )}
      <p className="mt-4 flex items-start gap-1.5 border-t border-line pt-3 text-[11.5px] text-fg-3">
        <UserRoundCheck className="mt-px size-3.5 shrink-0" />
        Segregation of duties: the recommender cannot approve, and nobody approves two levels. Any change to the inputs voids the approvals.
      </p>
    </Card>
  );
}

/** Who can sign each level for this net, and why someone cannot (PRD v2.1 §14.2, the configured authority matrix). */
function AuthorityChain({ levels, meId }: { levels: AuthorityLevelT[]; meId: string }) {
  return (
    <Disclosure plain title="Who can sign each level" summary="The rule for each level and who it leaves, with the reason for anyone who cannot" className="mt-4 border-t border-line pt-3">
      <ol className="space-y-4 pt-2">
        {levels.map((l) => (
          <li key={l.level}>
            <div className="flex flex-wrap items-baseline gap-x-2">
              <span className="num text-[12px] text-fg-3">{l.level}</span>
              <span className="text-[13.5px] font-medium text-fg">{l.label}</span>
              {l.required_authority && <span className="text-[12px] text-fg-3">authority of at least {money(l.required_authority, true)}</span>}
            </div>
            <p className="mt-0.5 text-[12.5px] text-pretty text-fg-2">{l.rule}</p>
            {l.people.length > 0 && (
              <ul className="mt-1.5 space-y-1">
                {l.people.map((p) => (
                  <li key={p.id} className="flex flex-wrap items-center justify-between gap-x-3 text-[12.5px]">
                    <span className={cx(p.can_sign ? "text-fg" : "text-fg-3")}>
                      {p.name}
                      {p.id === meId ? " (you)" : ""} <span className="text-fg-3">· {p.title ?? p.role} · limit {money(p.authority_limit)}</span>
                    </span>
                    {p.can_sign ? (
                      <span className="inline-flex items-center gap-1 text-ok">
                        <CircleCheck className="size-3.5" aria-hidden /> Can sign
                      </span>
                    ) : (
                      <span className="text-fg-3">{p.why_not}</span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ol>
    </Disclosure>
  );
}

/** Offer, payment requested and payment confirmed are separate states, with the settlement letter shown for human review (PRD v2.1 §14.1). */
/** The letter, the payment request and the confirmed payment: three separate states (the top of Approval & Payment Status). */
function States({ v }: { v: SettlementViewT & SettlementExtraT }) {
  return (
    <ol className="mb-4 grid gap-2.5 sm:grid-cols-3">
      {v.states.map((st, i) => (
        <li key={st.key} className="reveal rounded-xl bg-surface-2 px-3.5 py-3" style={vars({ "--i": i })}>
          <div className="flex items-center gap-2 text-[13px] font-medium text-fg">
            {st.state === "done" ? (
              <CircleCheck className="size-4 text-ok" aria-hidden />
            ) : st.state === "waiting" ? (
              <Hourglass className="size-4 text-warn" aria-hidden />
            ) : (
              <Circle className="size-4 text-line-2" aria-hidden />
            )}
            {st.label}
          </div>
          <p className="mt-1 text-[12.5px] text-pretty text-fg-2">{st.detail}</p>
        </li>
      ))}
    </ol>
  );
}

/** Every line of the settlement letter against the latest Statement of Loss and the app (the flagged ones are decided in
 *  Settlement Review; the whole table is folded under All details). */
function LetterLines({ v, claimId, canAct }: { v: SettlementViewT & SettlementExtraT; claimId: string; canAct: boolean }) {
  const lt = v.letter;
  if (!lt) return null;
  return (
    <Card title="Settlement letter against the Statement of Loss" subtitle={`${lt.number ?? lt.filename} against SOL ${lt.sol_label ?? ""} and the app's own figures`} flush>
      <BridgeTable rows={lt.rows.filter((r) => r.key !== "release")} claimId={claimId} canAct={canAct} passedLabel="letter lines agree" />
    </Card>
  );
}

function Offer({ v }: { v: SettlementViewT & SettlementExtraT }) {
  const lt = v.letter;
  return (
    <Card title="Settlement Letter Intake" subtitle="The letter against the latest Statement of Loss and the app's own figures" className="h-full">
      {lt ? (
        <div className="space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
            <div className="text-[13.5px] font-medium text-fg">
              Settlement letter {lt.number ?? lt.filename}
              <span className="ml-2 text-[12px] font-normal text-fg-3">{date(lt.date)}</span>
            </div>
            <SourceButton refs={lt.refs} documentId={lt.document_id} title="Settlement letter" value={lt.net} />
          </div>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2.5 text-[13px]">
            <div>
              <dt className="text-[11.5px] text-fg-3">Gross</dt>
              <dd className="num mt-0.5 font-medium text-fg">{money(lt.gross, true)}</dd>
            </div>
            <div>
              <dt className="text-[11.5px] text-fg-3">Net</dt>
              <dd className="num mt-0.5 font-medium text-fg">{money(lt.net, true)}</dd>
            </div>
            <div>
              <dt className="text-[11.5px] text-fg-3">Difference from the SOL {lt.sol_label ?? ""} net</dt>
              <dd className={cx("num mt-0.5 font-medium", lt.difference_vs_sol && lt.difference_vs_sol !== "0.00" ? "text-warn" : "text-fg")}>
                {money(lt.difference_vs_sol, true)}
              </dd>
            </div>
            <div>
              <dt className="text-[11.5px] text-fg-3">Payee</dt>
              <dd className="mt-0.5 text-fg">{lt.payee ?? "—"}</dd>
            </div>
          </dl>
          {lt.release_terms && (
            <div className="rounded-xl bg-surface-2 px-4 py-3">
              <div className="eyebrow flex items-center gap-2">
                Release and acceptance terms <RowChip status="info" />
              </div>
              <p className="mt-1.5 text-[13px] text-pretty text-fg-2">“{lt.release_terms}”</p>
              <p className="mt-1 text-[11.5px] text-fg-3">Shown for a person to read. The app does not interpret the terms or their enforceability.</p>
            </div>
          )}
        </div>
      ) : (
        <p className="text-[13px] text-fg-3">
          No settlement letter on file. When one is uploaded, its amounts are compared with the latest Statement of Loss.
        </p>
      )}
    </Card>
  );
}

/* ---------- closure ---------- */

function Closure({ v, claimId, onClose, onReopen }: { v: SettlementViewT; claimId: string; onClose: () => void; onReopen: () => void }) {
  const act = useAct(claimId);
  const cl = v.closure;
  const rep = cl.report;
  const manager = v.can.close_without_payment;
  const closable = cl.checklist.every((x) => x.ok || (x.key === "payment" && manager));
  return (
    <Card
      title="Closure Controls"
      subtitle={v.locked ? `Closed ${dateTime(cl.closed_at)} and locked` : "All checks pass before the claim can be closed. Closing makes the Claim Audit Pack."}
      className="h-full"
    >
      <ul className="space-y-3">
        {cl.checklist.map((x, i) => (
          <li key={x.key} className="reveal flex items-start gap-3" style={vars({ "--i": i })}>
            {x.ok ? (
              <CircleCheck role="img" aria-label="Passes" className="mt-px size-[18px] shrink-0 text-ok" />
            ) : (
              <Circle role="img" aria-label="Not yet" className="mt-px size-[18px] shrink-0 text-line-2" />
            )}
            <div className="min-w-0">
              <div className={cx("text-[13.5px]", x.ok ? "font-medium text-fg" : "text-fg-2")}>{x.label}</div>
              <div className="text-xs text-pretty text-slate-500">
                {/* The server's detail carries UTC (it also goes into the PDF and the pack); show local time like the rest of the screen. */}
                {x.key === "report" && rep
                  ? `Generated ${dateTime(rep.at)}${rep.by ? ` by ${rep.by}` : ""}${rep.current ? "" : ": out of date, generate it again"}`
                  : x.detail}
                {!x.ok && x.alternative ? `, ${x.alternative}` : ""}
              </div>
            </div>
          </li>
        ))}
      </ul>

      {(cl as SettlementViewT["closure"] & SettlementExtraT["closure"]).pack_contents && (
        <Disclosure plain title="Closed-claim pack" summary="What the final pack holds" className="mt-4 border-t border-line pt-3">
          <ul className="space-y-1.5 pt-2 text-[12.5px]">
            {(cl as SettlementViewT["closure"] & SettlementExtraT["closure"]).pack_contents.map((x) => (
              <li key={x.key} className="flex justify-between gap-3">
                <span className="text-fg-2">{x.label}</span>
                <span className="text-right text-fg-3">{x.detail}</span>
              </li>
            ))}
          </ul>
        </Disclosure>
      )}

      <div className="mt-5 space-y-2.5 border-t border-line pt-4">
        {rep && (
          <a href={`/api/claims/${claimId}/report`} className={cx(btnClass("secondary", "sm"), "w-full justify-between")} download>
            <span className="flex items-center gap-2">
              <FileDown className="size-4" /> Final report (PDF)
            </span>
            <span className={cx("text-[11px]", rep.current ? "text-ok" : "text-warn")}>{rep.current ? "current" : "out of date"}</span>
          </a>
        )}
        {cl.pack && (
          <a href={`/api/claims/${claimId}/pack`} className={cx(btnClass("secondary", "sm"), "w-full justify-between")} download>
            <span className="flex items-center gap-2">
              <FileArchive className="size-4" /> Claim pack (ZIP)
            </span>
            <span className="mono-id text-[11px] text-slate-400" title={cl.pack.sha256 ?? undefined}>
              {cl.pack.sha256?.slice(0, 10)}
            </span>
          </a>
        )}
        {!v.locked && v.can.close && (
          <>
            <Button
              variant="secondary"
              size="sm"
              className="w-full"
              loading={act.isPending}
              onClick={() => act.mutate({ path: "report", ok: "Final report generated and recorded in the audit trail" })}
            >
              <FileDown className="size-4" /> {rep ? "Generate the report again" : "Generate final report"}
            </Button>
            <Button
              variant="dark"
              className="w-full"
              onClick={onClose}
              disabled={!closable}
              title={closable ? undefined : "Every closure check must pass first"}
            >
              <Lock className="size-4" /> Close Claim
            </Button>
          </>
        )}
        {v.locked && v.can.reopen && (
          <Button variant="secondary" className="w-full" onClick={onReopen}>
            <Unlock className="size-4" /> Reopen claim
          </Button>
        )}
        {act.error != null && <Problems error={act.error} />}
        {cl.reopened && !v.locked && (
          <p className="text-[11.5px] text-slate-500">
            Reopened {dateTime(cl.reopened.at)} by {cl.reopened.by}.
          </p>
        )}
      </div>
    </Card>
  );
}

/* ---------- payment ---------- */

const PAY_STEPS = ["requested", "sent", "confirmed"] as const;
// Payment states get their own colours: "confirmed" means paid here, not a confirmed finding (red elsewhere)
const PAY_TONE: Record<string, Tone> = { requested: "blue", sent: "sky", confirmed: "green", failed: "red", cancelled: "slate" };
const APPROVAL_TONE: Record<string, Tone> = { not_started: "slate", pending: "amber", approved: "green", rejected: "red", info_requested: "orange" };

function PaymentCard({ v, claimId, onRequest, onStatus }: { v: SettlementViewT & SettlementExtraT; claimId: string; onRequest: () => void; onStatus: (p: PaymentT, s: PayStatus) => void }) {
  const calc = v.calculation;
  const active = v.payments.find((p) => ["requested", "sent", "confirmed"].includes(p.status));
  const canRequest = !v.locked && v.can.request_payment && calc?.status === "approved" && !calc.stale && !active;
  const evidence = v.payment_evidence.filter((p) => p.status === "unverified");
  return (
    <Card
      title="Approval & Payment Status"
      subtitle="Payment processing is not settled: the claim settles only when finance confirms the payment."
      actions={
        canRequest ? (
          <Button size="sm" variant="primary" onClick={onRequest} disabled={evidence.length > 0} title={evidence.length ? "Verify the payment records on file first" : undefined}>
            <Send className="size-4" /> Request payment
          </Button>
        ) : undefined
      }
    >
      {v.states?.length > 0 && <States v={v} />}
      {evidence.length > 0 && calc?.status === "approved" && (
        <p className="mb-3 rounded-lg bg-warn-soft px-3 py-2 text-[13px] text-fg ring-1 ring-warn/20 ring-inset">
          Verify the payment record on file first.{" "}
          <Link to={`/claims/${claimId}/supporting?tab=payments`} className="link">
            Open payments
          </Link>
        </p>
      )}
      {v.payments.length ? (
        <ul className="space-y-4">
          {[...v.payments].reverse().map((p, i) => {
            const at = PAY_STEPS.indexOf(p.status as (typeof PAY_STEPS)[number]);
            const failed = p.status === "failed" || p.status === "cancelled";
            return (
              <li key={p.id} className={cx("@container reveal rounded-xl px-4 py-3.5", failed ? "bg-surface-2 shadow-[0_0_0_1px_var(--bd)]" : "bg-surface shadow-[0_0_0_1px_var(--bd)]")} style={vars({ "--i": i })}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="mono-id text-[13px] font-semibold text-ink">{p.payment_ref}</span>
                  <Pill tone={PAY_TONE[p.status] ?? "slate"} dot>
                    {p.status_label}
                  </Pill>
                  <span className="ml-auto num text-lg font-semibold text-ink">{money(p.amount, true)}</span>
                </div>
                <p className="mt-0.5 text-xs text-slate-500">
                  To {p.payee ?? "—"} · requested by {p.requested_by ?? "—"} {dateTime(p.requested_at)}
                  {p.external_ref ? ` · platform ref ${p.external_ref}` : ""}
                </p>
                {!failed && (
                  // a row of steps; a short list in a narrow card (the side column at 1024 px ran "Confirmed paid" out
                  // of the card, 27 Nov). In the row a label wraps only when it must.
                  <div className="mt-3 flex flex-col items-start gap-1 @[20rem]:flex-row @[20rem]:items-center @[20rem]:gap-0">
                    {PAY_STEPS.map((s, k) => (
                      <div key={s} className="flex items-center @[20rem]:flex-1 @[20rem]:last:flex-none">
                        <span className={cx("flex items-center gap-1.5 text-[11.5px] leading-tight", k <= at ? "font-medium text-ink" : "text-slate-400")}>
                          <span className={cx("size-2 shrink-0 rounded-full", k < at || p.status === "confirmed" ? "bg-ok" : k === at ? "bg-accent" : "bg-line-2")} />
                          {s === "requested" ? "Requested" : s === "sent" ? "Sent to platform" : "Confirmed paid"}
                        </span>
                        {k < PAY_STEPS.length - 1 && <span className={cx("mx-2 hidden h-px flex-1 @[20rem]:block", k < at ? "bg-ok/60" : "bg-line-2")} />}
                      </div>
                    ))}
                  </div>
                )}
                {p.status === "confirmed" && (
                  <p className="mt-2 text-xs text-ok">
                    Paid {date(p.paid_on)} · confirmed by {p.confirmed_by ?? "—"} {dateTime(p.confirmed_at)}
                    {p.note ? ` · “${p.note}”` : ""}
                  </p>
                )}
                {failed && p.note && <p className="mt-2 text-xs text-slate-500">“{p.note}”</p>}
                {!v.locked && v.can.record_payment && (p.status === "requested" || p.status === "sent") && (
                  <div className="mt-3 flex flex-wrap gap-2 border-t border-line pt-3">
                    {p.status === "requested" && (
                      <Button size="sm" variant="secondary" onClick={() => onStatus(p, "sent")}>
                        <Send className="size-3.5" /> Mark sent
                      </Button>
                    )}
                    <Button size="sm" variant="success" onClick={() => onStatus(p, "confirmed")}>
                      <BadgeCheck className="size-3.5" /> Confirm paid
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => onStatus(p, "failed")}>
                      Mark failed
                    </Button>
                    {p.status === "requested" && (
                      <Button size="sm" variant="ghost" onClick={() => onStatus(p, "cancelled")}>
                        Cancel
                      </Button>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <div className="flex items-center gap-3 rounded-xl bg-surface-2 px-4 py-4 text-[13px] text-fg-2 shadow-[0_0_0_1px_var(--bd)]">
          <Banknote className="size-5 shrink-0 text-fg-3" aria-hidden />
          {calc?.status === "approved" ? "Approved. Request the payment to send it to finance." : "A payment can be requested after final approval."}
        </div>
      )}
      {v.prior_payments.length > 0 && (
        <p className="mt-3 text-xs text-slate-500">
          Prior payments deducted: {v.prior_payments.map((p) => `${p.payment_ref} ${money(p.amount, true)}`).join(", ")}
        </p>
      )}
    </Card>
  );
}

/* ---------- exceptions ---------- */

const TREAT: Record<ExceptionT["treatment"], { title: string; note: string; tone: string; dot: string }> = {
  blocks: { title: "Blocks submission", note: "High or blocker: decide it in its stage", tone: "text-danger", dot: "bg-danger" },
  acknowledge: { title: "Acknowledge at submission", note: "Medium: stays on record, not deducted", tone: "text-warn", dot: "bg-warn" },
  waivable: { title: "Waivable", note: "Low or information only", tone: "text-fg-2", dot: "bg-fg-3" },
};

function Exceptions({ v, claimId }: { v: SettlementViewT; claimId: string }) {
  const [all, setAll] = useState<string | null>(null);
  const ex = v.live.exceptions;
  const groups = (["blocks", "acknowledge", "waivable"] as const).map((k) => ({ k, items: ex.filter((e) => e.treatment === k) })).filter((g) => g.items.length);
  return (
    <Card
      title="Open exceptions across the stages"
      subtitle={ex.length ? `${plural(ex.length, "open item")} across the stages` : "Nothing open"}
    >
      {groups.length ? (
        <div className="grid items-start gap-5 md:grid-cols-3">
          {groups.map((g) => {
            const t = TREAT[g.k];
            const shown = all === g.k ? g.items : g.items.slice(0, 4);
            return (
              <section key={g.k} className="min-w-0">
                <div className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5">
                  <h4 className={cx("flex items-center gap-2 text-[13px] font-semibold", t.tone)}>
                    <span aria-hidden className={cx("size-[7px] rotate-45 rounded-[1.5px]", t.dot)} /> {t.title}
                    <span className="num text-xs font-normal text-slate-400">{g.items.length}</span>
                  </h4>
                  <span className="text-[11px] text-slate-400">{t.note}</span>
                </div>
                <ul className="mt-1.5 divide-y divide-line rounded-xl shadow-[0_0_0_1px_var(--bd)]">
                  {shown.map((e) => (
                    <li key={e.finding_id} className="flex items-center gap-3 px-3.5 py-2">
                      <span className="min-w-0 flex-1 truncate text-[13px] text-slate-700" title={e.title}>
                        {e.title}
                      </span>
                      {e.amount && <span className="num text-xs text-slate-500">{money(e.amount, true)}</span>}
                      <Link to={`/claims/${claimId}/${e.stage.replace("_", "-")}`} className="link shrink-0 text-[11.5px]">
                        {e.stage_label}
                      </Link>
                    </li>
                  ))}
                </ul>
                {g.items.length > 4 && (
                  <button type="button" className="link mt-1.5 text-xs" onClick={() => setAll(all === g.k ? null : g.k)}>
                    {all === g.k ? "Show fewer" : `Show all ${g.items.length}`}
                  </button>
                )}
              </section>
            );
          })}
        </div>
      ) : (
        <div className="flex items-center gap-3 py-2 text-sm text-slate-600">
          <CircleCheck className="size-5 text-ok" aria-hidden /> No open exceptions.
        </div>
      )}
    </Card>
  );
}

/* ---------- readiness + history ---------- */

function History({ v }: { v: SettlementViewT }) {
  if (!v.history.length) return null;
  return (
    <Card title="Earlier recommendations" subtitle="Kept for the audit trail; superseded calculations are never edited">
      <ul className="divide-y divide-line">
        {v.history.map((h) => (
          <li key={h.id} className="flex flex-wrap items-start gap-x-4 gap-y-1 py-2.5 text-[13px]">
            <span className="mono-id text-slate-600">{h.id}</span>
            <Pill status={h.status}>{h.status_label}</Pill>
            <span className="num font-medium text-ink">{money(h.net, true)}</span>
            <span className="text-xs text-slate-500">
              by {h.created_by ?? "—"} {dateTime(h.created_at)}
            </span>
            {h.approvals.some((a) => a.by) && (
              <span className="w-full text-xs text-slate-500">
                {h.approvals
                  .filter((a) => a.by)
                  .map((a) => `${a.label}: ${a.status_label.toLowerCase()} by ${a.by}${a.comment ? ` (“${a.comment}”)` : ""}`)
                  .join(" · ")}
              </span>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

/* ---------- modals ---------- */

function SubmitModal({ v, claimId, open, onClose }: { v: SettlementViewT; claimId: string; open: boolean; onClose: () => void }) {
  const act = useAct(claimId);
  const [comment, setComment] = useState("");
  const [ack, setAck] = useState(false);
  const acks = v.live.exceptions.filter((e) => e.treatment === "acknowledge");
  const blocking = v.live.issues;
  const ok = comment.trim().length >= 10 && (!acks.length || ack) && !blocking.length;
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Submit the recommendation for approval"
      icon={<Send className="size-5" />}
      width="max-w-xl"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            disabled={!ok}
            loading={act.isPending}
            onClick={() =>
              act.mutate(
                { path: "settlement/submit", body: { comment: comment.trim(), acknowledge: ack }, ok: "Submitted: the claims manager is notified" },
                { onSuccess: onClose },
              )
            }
          >
            Submit {money(v.calculation?.result.net, true)}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {blocking.length > 0 && (
          <div className="rounded-xl bg-red-50 px-4 py-3 text-[13px] text-red-800 ring-1 ring-red-200">
            <div className="font-medium">Resolve these first</div>
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              {blocking.map((i) => (
                <li key={i.code}>{i.text}</li>
              ))}
            </ul>
          </div>
        )}
        <p className="text-[13px] text-slate-600">
          You recommend {money(v.calculation?.result.net, true)} as level 1. A claims manager reviews it next
          {v.calculation && v.calculation.approvals.length === 0 ? "; above " + money(v.manager_band) + " a final approver signs off too" : ""}. You cannot
          approve your own recommendation.
        </p>
        {acks.length > 0 && (
          <label className="flex items-start gap-3 rounded-xl bg-amber-50/70 px-4 py-3 text-[13px] text-amber-950 ring-1 ring-amber-200">
            <input type="checkbox" className="mt-0.5 size-4 accent-amber-600" checked={ack} onChange={(e) => setAck(e.target.checked)} />
            <span>
              I acknowledge {plural(acks.length, "open medium-severity exception")}. They stay on record and are not deducted.
              <span className="mt-1 block text-xs text-amber-800/80">
                {acks
                  .slice(0, 3)
                  .map((e) => e.title)
                  .join(" · ")}
                {acks.length > 3 ? ` · and ${acks.length - 3} more` : ""}
              </span>
            </span>
          </label>
        )}
        <Field label="Recommendation note" required hint="At least 10 characters. Stored with level 1 in the audit trail.">
          <textarea
            className="input min-h-[96px] py-2"
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="e.g. ACV settlement per RS-DEMO-1; confirmed estimate variances deducted; depreciation held until repairs complete"
          />
        </Field>
        {act.error != null && <Problems error={act.error} />}
      </div>
    </Modal>
  );
}

function DecideModal({ v, claimId, d, onClose }: { v: SettlementViewT; claimId: string; d: Decision | null; onClose: () => void }) {
  const act = useAct(claimId);
  const [comment, setComment] = useState("");
  const [seen, setSeen] = useState<Decision | null>(null);
  if (d !== seen) {
    setSeen(d);
    setComment("");
    act.reset();
  }
  const need = d?.action === "approve" ? 0 : 5;
  const net = v.calculation?.result.net;
  const chain = v.calculation?.approvals ?? [];
  const final = chain.length ? chain[chain.length - 1] : null;
  const reviewOnly = d?.action === "approve" && final != null && d.level < final.level;
  const label = d?.action === "approve" ? `Approve ${money(net, true)}` : d?.action === "reject" ? "Reject recommendation" : "Return for information";
  return (
    <Modal
      open={!!d}
      onClose={onClose}
      title={d ? `${d.label}: ${d.action === "approve" ? "approve" : d.action === "reject" ? "reject" : "request information"}` : ""}
      icon={d?.action === "approve" ? <Stamp className="size-5" /> : d?.action === "reject" ? <CircleX className="size-5" /> : <Undo2 className="size-5" />}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant={d?.action === "approve" ? "success" : d?.action === "reject" ? "danger" : "primary"}
            disabled={comment.trim().length < need}
            loading={act.isPending}
            onClick={() =>
              d &&
              act.mutate(
                {
                  path: `settlement/approvals/${d.level}`,
                  body: { action: d.action, comment: comment.trim() || null },
                  ok: d.action === "approve" ? (reviewOnly ? "Approved. Sent on for final approval" : "Approved and recorded with your authority") : d.action === "reject" ? "Recommendation rejected" : "Returned to the examiner",
                },
                { onSuccess: onClose },
              )
            }
          >
            {label}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="rounded-xl bg-slate-50 px-4 py-3 text-[13px] text-slate-700 ring-1 ring-slate-200/80">
          Net settlement <b className="num text-ink">{money(net, true)}</b> on calculation <span className="mono-id">{v.calculation?.id}</span>.{" "}
          {v.me.authority_limit && <>Your authority limit is {money(v.me.authority_limit, true)}.</>}
          {reviewOnly && final && (
            <p className="mt-1.5 text-slate-500">
              This level reviews the recommendation. It then goes to {final.label}
              {final.required_authority ? <>, which needs authority of at least {money(final.required_authority, true)}</> : null}.
            </p>
          )}
        </div>
        <Field label={d?.action === "approve" ? "Comment (optional)" : "Reason"} required={need > 0} hint={need ? "At least 5 characters. Stored in the audit trail." : "Stored in the audit trail."}>
          <textarea className="input min-h-[88px] py-2" value={comment} onChange={(e) => setComment(e.target.value)} />
        </Field>
        {act.error != null && <Problems error={act.error} />}
      </div>
    </Modal>
  );
}

function RequestPaymentModal({ v, claimId, open, onClose, payee }: { v: SettlementViewT; claimId: string; open: boolean; onClose: () => void; payee: string | null }) {
  const act = useAct(claimId);
  const [note, setNote] = useState("");
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Request the settlement payment"
      icon={<Send className="size-5" />}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            loading={act.isPending}
            onClick={() => act.mutate({ path: "payments/request", body: { note: note.trim() || null }, ok: "Payment requested: finance can now process it" }, { onSuccess: onClose })}
          >
            Request {money(v.calculation?.result.net, true)}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="rounded-xl bg-slate-50 px-4 py-3 text-[13px] text-slate-700 ring-1 ring-slate-200/80">
          <b className="num text-ink">{money(v.calculation?.result.net, true)}</b> to {payee ?? "the insured"}, from approved calculation{" "}
          <span className="mono-id">{v.calculation?.id}</span>. The claim shows Payment processing until finance confirms it.
        </div>
        <Field label="Note to finance (optional)">
          <textarea className="input min-h-[72px] py-2" value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        {act.error != null && <Problems error={act.error} />}
      </div>
    </Modal>
  );
}

type PayStatus = "sent" | "confirmed" | "failed" | "cancelled";

function PayStatusModal({ claimId, target, onClose }: { claimId: string; target: { p: PaymentT; s: PayStatus } | null; onClose: () => void }) {
  const act = useAct(claimId);
  const [ref, setRef] = useState("");
  const [paidOn, setPaidOn] = useState("");
  const [note, setNote] = useState("");
  const [seen, setSeen] = useState<typeof target>(null);
  if (target !== seen) {
    setSeen(target);
    setRef(target?.p.external_ref ?? "");
    setPaidOn("");
    setNote("");
    act.reset();
  }
  const s = target?.s;
  const needRef = (s === "sent" || s === "confirmed") && !target?.p.external_ref;
  const needNote = s === "confirmed" || s === "failed" || s === "cancelled";
  const ok = (!needRef || ref.trim().length > 0) && (s !== "confirmed" || !!paidOn) && (!needNote || note.trim().length >= 5);
  const TITLE: Record<PayStatus, string> = { sent: "Mark as sent to the payment platform", confirmed: "Confirm the payment was made", failed: "Mark the payment as failed", cancelled: "Cancel the payment request" };
  return (
    <Modal
      open={!!target}
      onClose={onClose}
      title={s ? TITLE[s] : ""}
      icon={<Banknote className="size-5" />}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant={s === "confirmed" ? "success" : s === "failed" || s === "cancelled" ? "danger" : "primary"}
            disabled={!ok}
            loading={act.isPending}
            onClick={() =>
              target &&
              act.mutate(
                {
                  path: `payments/${target.p.id}/status`,
                  body: { status: target.s, external_ref: ref.trim() || null, paid_on: paidOn || null, note: note.trim() || null },
                  ok: target.s === "confirmed" ? "Payment confirmed: the claim is settled" : `Payment marked ${target.s}`,
                },
                { onSuccess: onClose },
              )
            }
          >
            {s === "confirmed" ? "Confirm payment" : s === "sent" ? "Mark sent" : s === "failed" ? "Mark failed" : "Cancel request"}
          </Button>
        </>
      }
    >
      {target && (
        <div className="space-y-4">
          <div className="rounded-xl bg-slate-50 px-4 py-3 text-[13px] text-slate-700 ring-1 ring-slate-200/80">
            <span className="mono-id">{target.p.payment_ref}</span> · <b className="num text-ink">{money(target.p.amount, true)}</b> to {target.p.payee ?? "—"}
          </div>
          {(s === "sent" || s === "confirmed") && (
            <Field label="Payment platform reference" required={needRef} hint="The reference the payment system or bank gave this payment">
              <input className="input mono-id" value={ref} onChange={(e) => setRef(e.target.value)} placeholder="e.g. PAY-89321" />
            </Field>
          )}
          {s === "confirmed" && (
            <Field label="Paid on" required>
              <input className="input" type="date" value={paidOn} max={todayIso()} onChange={(e) => setPaidOn(e.target.value)} />
            </Field>
          )}
          <Field
            label={s === "confirmed" ? "Confirmation evidence" : s === "sent" ? "Note (optional)" : "Reason"}
            required={needNote}
            hint={needNote ? "At least 5 characters. Stored in the audit trail." : undefined}
          >
            <textarea
              className="input min-h-[80px] py-2"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder={s === "confirmed" ? "e.g. Bank confirmation received, remittance advice on file" : undefined}
            />
          </Field>
          {act.error != null && <Problems error={act.error} />}
        </div>
      )}
    </Modal>
  );
}

function CloseModal({ v, claimId, open, onClose }: { v: SettlementViewT; claimId: string; open: boolean; onClose: () => void }) {
  const act = useAct(claimId);
  const [ack, setAck] = useState(false);
  const [reason, setReason] = useState("");
  const [npr, setNpr] = useState("");
  const cl = v.closure;
  const failing = cl.checklist.filter((x) => !x.ok);
  const payMissing = failing.some((x) => x.key === "payment");
  const manager = v.can.close_without_payment;
  const otherFailing = failing.filter((x) => x.key !== "payment");
  const ok = !otherFailing.length && (!payMissing || (manager && npr.trim().length >= 10)) && (!cl.non_blocking.length || ack);
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Close and lock the claim"
      icon={<Lock className="size-5" />}
      width="max-w-xl"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="dark"
            disabled={!ok}
            loading={act.isPending}
            onClick={() =>
              act.mutate(
                { path: "close", body: { acknowledge: ack, reason: reason.trim() || null, non_payment_reason: npr.trim() || null }, ok: "Claim closed. The claim pack is ready to download." },
                { onSuccess: onClose },
              )
            }
          >
            <Lock className="size-4" /> Close claim
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <p className="text-[13px] text-slate-600">
          Closing builds the claim pack (report, decisions, calculations, payments, audit trail and documents with their checksums) and locks the claim. A claims
          manager can reopen it with a reason.
        </p>
        {otherFailing.length > 0 && (
          <div className="rounded-xl bg-red-50 px-4 py-3 text-[13px] text-red-800 ring-1 ring-red-200">
            <div className="font-medium">Not ready</div>
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              {otherFailing.map((x) => (
                <li key={x.key}>
                  {x.label}: {x.detail}
                </li>
              ))}
            </ul>
          </div>
        )}
        {payMissing &&
          (manager ? (
            <Field label="Close without a payment" required hint="Claims manager only. At least 10 characters, for example a denial or withdrawal.">
              <textarea className="input min-h-[72px] py-2" value={npr} onChange={(e) => setNpr(e.target.value)} />
            </Field>
          ) : (
            <p className="rounded-xl bg-amber-50 px-4 py-3 text-[13px] text-amber-900 ring-1 ring-amber-200">
              The payment is not confirmed yet. Only a claims manager can close a claim without a payment.
            </p>
          ))}
        {cl.non_blocking.length > 0 && (
          <label className="flex items-start gap-3 rounded-xl bg-amber-50/70 px-4 py-3 text-[13px] text-amber-950 ring-1 ring-amber-200">
            <input type="checkbox" className="mt-0.5 size-4 accent-amber-600" checked={ack} onChange={(e) => setAck(e.target.checked)} />
            <span>
              I acknowledge {plural(cl.non_blocking.length, "open non-blocking exception")}. They are listed in the claim pack.
            </span>
          </label>
        )}
        <Field label="Closing note (optional)">
          <textarea className="input min-h-[64px] py-2" value={reason} onChange={(e) => setReason(e.target.value)} />
        </Field>
        {act.error != null && <Problems error={act.error} />}
      </div>
    </Modal>
  );
}

function ReopenModal({ claimId, open, onClose }: { claimId: string; open: boolean; onClose: () => void }) {
  const act = useAct(claimId);
  const [reason, setReason] = useState("");
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Reopen the claim"
      icon={<Unlock className="size-5" />}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            disabled={reason.trim().length < 10}
            loading={act.isPending}
            onClick={() => act.mutate({ path: "reopen", body: { reason: reason.trim() }, ok: "Claim reopened: closure checks run again" }, { onSuccess: onClose })}
          >
            Reopen
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <p className="text-[13px] text-slate-600">The claim unlocks and returns to the closure checks. The closed claim pack stays in the record.</p>
        <Field label="Reason" required hint="At least 10 characters. Stored in the audit trail.">
          <textarea className="input min-h-[80px] py-2" value={reason} onChange={(e) => setReason(e.target.value)} />
        </Field>
        {act.error != null && <Problems error={act.error} />}
      </div>
    </Modal>
  );
}

/* ---------- the next action ---------- */

type Next = "calculate" | "submit" | "decide" | "request" | "record" | "report" | "close";

const pendingOf = (v: SettlementViewT) => v.calculation?.approvals.find((a) => a.status === "pending");
const isMine = (v: SettlementViewT) => {
  const p = pendingOf(v);
  return !!p && v.can.approve && (v.can.override || p.candidates.some((x) => x.id === v.me.id));
};

/** What this person can move forward now, if anything (the same conditions as the buttons in the cards). */
function nextStep(v: SettlementViewT): Next | null {
  if (v.locked) return null;
  const calc = v.calculation;
  const needsCalc = !calc || calc.stale || calc.status === "rejected" || calc.status === "returned";
  const active = v.payments.some((p) => ["requested", "sent", "confirmed"].includes(p.status));
  const moving = v.payments.some((p) => p.status === "requested" || p.status === "sent");
  const manager = v.can.close_without_payment;
  const passes = (skip: string[]) => v.closure.checklist.every((x) => x.ok || skip.includes(x.key) || (x.key === "payment" && manager));
  if (v.can.recommend && needsCalc && !active) return "calculate";
  if (v.can.recommend && calc?.status === "draft" && !calc.stale) return "submit";
  if (isMine(v) && !calc?.stale) return "decide";
  if (v.can.request_payment && calc?.status === "approved" && !calc.stale && !active) return "request";
  if (v.can.record_payment && moving) return "record";
  if (v.can.close && passes([])) return "close";
  if (v.can.close && passes(["report"])) return "report";
  return null;
}

function NextStep({
  v,
  claimId,
  kind,
  i,
  onSubmit,
  onDecide,
  onRequest,
  onStatus,
  onClose,
  payee,
}: {
  v: SettlementViewT;
  claimId: string;
  kind: Next;
  i: number;
  onSubmit: () => void;
  onDecide: (d: Decision) => void;
  onRequest: () => void;
  onStatus: (p: PaymentT, s: PayStatus) => void;
  onClose: () => void;
  payee: string | null;
}) {
  const act = useAct(claimId);
  const calc = v.calculation;
  const net = (calc && !calc.stale ? calc.result : v.live.result)?.net;
  const pending = pendingOf(v);
  const moving = v.payments.find((p) => p.status === "requested" || p.status === "sent");
  const evidence = v.payment_evidence.filter((p) => p.status === "unverified");
  const acks = v.live.exceptions.filter((e) => e.treatment === "acknowledge").length;
  const problems = act.error != null ? <Problems error={act.error} /> : null;
  if (kind === "calculate")
    return (
      <NeedRow
        tone="accent"
        i={i}
        title={calc ? "Recalculate the recommendation" : "Calculate the recommendation"}
        detail={
          calc?.stale
            ? `The inputs changed after it was calculated (live net ${money(v.live.result?.net, true)}). It cannot be approved or paid until it is recalculated${calc.status === "submitted" || calc.status === "approved" ? " and submitted again; approvals start over" : ""}.`
            : calc
              ? `It was ${calc.status_label.toLowerCase()}. A new calculation is stored with its inputs and steps, then submitted again.`
              : "It is stored with its inputs and every step, so it can be submitted for approval."
        }
        actions={
          <Button size="sm" variant="primary" loading={act.isPending} disabled={!v.live.result} onClick={() => act.mutate({ path: "settlement/calculate", ok: "Recommendation calculated and stored" })}>
            <Calculator className="size-3.5" /> {calc ? "Recalculate" : "Calculate"}
          </Button>
        }
      >
        {problems}
      </NeedRow>
    );
  if (kind === "submit")
    return (
      <NeedRow
        tone="accent"
        i={i}
        title="Submit the recommendation for approval"
        detail={`${money(net, true)} net.${acks ? ` ${plural(acks, "exception")} to acknowledge when you submit.` : ""} You cannot approve your own recommendation.`}
        actions={
          <Button size="sm" variant="primary" onClick={onSubmit}>
            <Send className="size-3.5" /> Submit for approval
          </Button>
        }
      />
    );
  if (kind === "decide" && pending && calc)
    return (
      <NeedRow
        tone="accent"
        i={i}
        title={`Your decision: ${pending.label.toLowerCase()}`}
        detail={`${money(net, true)} net, recommended by ${calc.created_by ?? "—"} ${date(calc.created_at)}. The steps are under All details.`}
        actions={
          <>
            <Button size="sm" variant="success" onClick={() => onDecide({ level: pending.level, label: pending.label, action: "approve" })}>
              <BadgeCheck className="size-3.5" /> Approve
            </Button>
            <Button size="sm" variant="danger" onClick={() => onDecide({ level: pending.level, label: pending.label, action: "reject" })}>
              <CircleX className="size-3.5" /> Reject
            </Button>
            <Button size="sm" variant="secondary" onClick={() => onDecide({ level: pending.level, label: pending.label, action: "request_info" })}>
              Request information
            </Button>
          </>
        }
      />
    );
  if (kind === "request")
    return (
      <NeedRow
        tone="accent"
        i={i}
        title="Request the payment"
        detail={`${money(net, true)} to ${payee ?? "the insured"}. The claim settles only when finance confirms the payment.`}
        meta={
          evidence.length > 0 && (
            <span className="text-warn">
              Verify the payment record on file first.{" "}
              <Link to={`/claims/${claimId}/supporting?tab=payments`} className="link">
                Open payments
              </Link>
            </span>
          )
        }
        actions={
          <Button size="sm" variant="primary" onClick={onRequest} disabled={evidence.length > 0}>
            <Send className="size-3.5" /> Request payment
          </Button>
        }
      />
    );
  if (kind === "record" && moving)
    return (
      <NeedRow
        tone="accent"
        i={i}
        title={
          <>
            Record the payment <span className="mono-id">{moving.payment_ref}</span>
          </>
        }
        detail={`${money(moving.amount, true)} to ${moving.payee ?? "—"} · ${moving.status_label.toLowerCase()}, requested by ${moving.requested_by ?? "—"} ${dateTime(moving.requested_at)}.`}
        actions={
          <>
            {moving.status === "requested" && (
              <Button size="sm" variant="secondary" onClick={() => onStatus(moving, "sent")}>
                <Send className="size-3.5" /> Mark sent
              </Button>
            )}
            <Button size="sm" variant="success" onClick={() => onStatus(moving, "confirmed")}>
              <BadgeCheck className="size-3.5" /> Confirm paid
            </Button>
            <Button size="sm" variant="ghost" onClick={() => onStatus(moving, "failed")}>
              Mark failed
            </Button>
            {moving.status === "requested" && (
              <Button size="sm" variant="ghost" onClick={() => onStatus(moving, "cancelled")}>
                Cancel
              </Button>
            )}
          </>
        }
      />
    );
  if (kind === "report")
    return (
      <NeedRow
        tone="accent"
        i={i}
        title="Generate the final report"
        detail="The last closure check. The report is recorded in the audit trail, then the claim can be closed."
        actions={
          <Button size="sm" variant="secondary" loading={act.isPending} onClick={() => act.mutate({ path: "report", ok: "Final report generated and recorded in the audit trail" })}>
            <FileDown className="size-3.5" /> Generate report
          </Button>
        }
      >
        {problems}
      </NeedRow>
    );
  if (kind === "close")
    return (
      <NeedRow
        tone="accent"
        i={i}
        title="Close the claim"
        detail="Every closure check passes. Closing locks the claim: every value becomes read-only, and only a manager can reopen it."
        actions={
          <Button size="sm" variant="dark" onClick={onClose}>
            <Lock className="size-3.5" /> Close claim
          </Button>
        }
      />
    );
  return null;
}

/* ---------- page ---------- */

export default function Settlement() {
  const c = useClaim();
  const q = useQuery({
    queryKey: ["claim", c.id, "settlement"],
    queryFn: () => api.get<SettlementViewT>(`/api/claims/${c.id}/settlement`),
  });
  const [submit, setSubmit] = useState(false);
  const [decide, setDecide] = useState<Decision | null>(null);
  const [pay, setPay] = useState(false);
  const [payStatus, setPayStatus] = useState<{ p: PaymentT; s: PayStatus } | null>(null);
  const [closing, setClosing] = useState(false);
  const [reopening, setReopening] = useState(false);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const v = q.data as (SettlementViewT & SettlementExtraT) | undefined;

  if (q.isPending)
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Skeleton className="h-6 w-44" />
          <Skeleton className="h-4 w-[30rem] max-w-full" />
        </div>
        <Skeleton className="h-[132px]" />
        <Skeleton className="h-44" />
      </div>
    );
  if (q.error || !v) return <ErrorBox error={q.error} />;

  const calc = v.calculation;
  const net = (calc && !calc.stale ? calc.result : v.live.result)?.net;
  const pending = pendingOf(v);
  const confirmed = v.payments.find((p) => p.status === "confirmed");
  const processing = v.payments.find((p) => p.status === "requested" || p.status === "sent");
  const blocking = v.live.exceptions.filter((e) => e.treatment === "blocks");
  // the readiness list, without its own "N exceptions block" line: those are listed one by one below it
  const issues = !v.locked && calc?.status !== "approved" ? v.live.issues.filter((x) => x.code !== "exceptions") : [];
  const next = nextStep(v);
  const waitingOn = pending && !isMine(v) ? `${pending.label.toLowerCase()}${pending.candidates.length ? ` by ${pending.candidates.map((x) => x.name).join(" or ")}` : ""}` : null;

  const lead = v.locked
    ? `Closed ${dateTime(v.closure.closed_at)} and locked. Every value is read-only.`
    : !calc
      ? v.live.result
        ? `Live preview: ${money(net)} net. Calculate the recommendation to store it with its inputs and steps.`
        : "The settlement cannot be worked out yet. What is missing is listed below."
      : calc.stale
        ? `The inputs changed after the ${money(calc.result.net)} recommendation. It has to be recalculated before it can be approved or paid.`
        : calc.status === "draft"
          ? `Recommended net settlement ${money(net)}. Next, submit it for approval.`
          : calc.status === "submitted"
            ? `Recommended net settlement ${money(net)}, waiting for ${pending ? pending.label.toLowerCase() : "approval"}.`
            : calc.status === "approved"
              ? confirmed
                ? `Approved and paid ${date(confirmed.paid_on)}. The claim closes once the closure checks pass.`
                : processing
                  ? `Approved. The payment of ${money(processing.amount)} is being processed.`
                  : `Approved: ${money(net)} net. Next, request the payment.`
              : `The recommendation was ${calc.status_label.toLowerCase()}. Recalculate and submit it again.`;

  // calm review (2 Dec 2026): the letter's lines that differ are this stage's decisions, in the list; what the settlement
  // still waits for (readiness, another stage's blocking exception, decided in that stage) sits outside the count; the
  // workflow's next step (submit, approve, pay, close) stays the card above the list
  const st = c.stages.find((x) => x.key === "settlement");
  const letterRows = !v.locked && v.letter ? v.letter.rows.filter((r) => (r.status === "flag" || r.status === "review") && r.key !== "release") : [];
  const blocks = new Set(blocking.map((e) => e.finding_id));
  const letter: ReviewGroupVM = {
    key: "letter",
    label: "Settlement letter",
    shared: "Each figure of the settlement letter against the app's own: the recommendation, the Statement of Loss and the payments.",
    rows: letterRows.flatMap((r) => {
      const f = r.finding;
      if (!f) return [];
      return [
        findingRow(f, {
          tone: r.status === "flag" ? "danger" : "warn",
          name: r.label,
          full: `Settlement letter, ${r.label}: ${r.reason}`,
          // first, so it survives the one-line cut: the readiness list's "N exceptions block approval" line is not shown
          reason: blocks.has(f.id) ? `Blocks approval. ${firstSentence(r.reason)}` : firstSentence(r.reason),
          deduct: false, // a letter figure is not leakage
          panel: () => <BridgeProof r={r} claimId={c.id} doc="Settlement letter" />,
          how: () => <FindingHow f={f} />,
        }),
      ];
    }),
  };
  const reads = v.locked ? null : readingsGroup(c.id, st);
  const groups = [letter, ...(reads ? [reads] : [])].filter((g) => g.rows.length);
  const go = (to: string, label: string) => (
    <Link to={to} className="link shrink-0 text-[12.5px]">
      {label}
    </Link>
  );
  const here = new Set(letter.rows.map((r) => r.key)); // a blocker that is a row on this page is decided in the list, not waited for
  const waiting: WaitingVM[] = [
    ...issues.map((x) => ({ key: x.code, text: x.text, link: x.link ? go(`/claims/${c.id}/${x.link}`, "Open") : undefined })),
    ...(v.locked
      ? []
      : blocking.filter((e) => !here.has(e.finding_id)).map((e) => ({
          key: e.finding_id,
          text: (
            <>
              {e.title}
              {e.amount ? (
                <>
                  {" "}
                  · <span className="num">{money(e.amount, true)}</span>
                </>
              ) : null}
              . Blocks approval until it is decided in {e.stage_label}.
            </>
          ),
          link: go(`/claims/${c.id}/${stageRoute(e.stage)}?item=${encodeURIComponent(e.finding_id)}`, stageShort(e.stage)),
        }))),
    ...letterRows.filter((r) => !r.finding).map((r) => ({ key: `letter-${r.key}`, text: `Settlement letter, ${r.label}: waiting for the rules to record this line.` })),
  ];
  const progress = stageProgress(c.stages, "settlement");
  const openRows = groups.reduce((n, g) => n + g.rows.filter((r) => r.open).length, 0);
  const needs = next && (
    <ul>
      <NextStep
        v={v}
        claimId={c.id}
        kind={next}
        i={0}
        payee={c.insured_name}
        onSubmit={() => setSubmit(true)}
        onDecide={setDecide}
        onRequest={() => setPay(true)}
        onStatus={(p, s) => setPayStatus({ p, s })}
        onClose={() => setClosing(true)}
      />
    </ul>
  );
  // the heading stays while the workflow step waits, even with every letter line decided
  const needsCount = openRows + (next ? 1 : 0);

  return (
    <>
      <StageScreen
        checks={{ claimId: c.id, stage: c.stages.find((s) => s.key === "settlement") }}
        title="Settlement & Closure"
        reviewTitle="Settlement Review"
        views={<SettlementViews c={c} here="settlement" />}
        status={v.stage.status}
        lead={lead}
        before={
          <>
            <Hero v={v} />
            <Tiles v={v} />
            <div className="grid items-stretch gap-4 lg:grid-cols-12">
              <div className="min-w-0 lg:col-span-7">
                <Recommendation v={v} claimId={c.id} onSubmit={() => setSubmit(true)} onDecide={setDecide} />
              </div>
              <div className="min-w-0 lg:col-span-5">
                <Offer v={v} />
              </div>
            </div>
          </>
        }
        needs={needs}
        needsCount={needsCount}
        progress={progress}
        list={<ReviewList dock claimId={c.id} groups={groups} canAct={!v.locked && v.can.recommend} quick={quickOn(c.stages)} waiting={waiting} />}
        allClear={
          v.locked
            ? null
            : waitingOn
              ? `Nothing here needs you. Waiting for ${waitingOn}.`
              : "Nothing here needs you right now."
        }
        after={
          <div className="space-y-4">
            <div className="grid items-stretch gap-4 lg:grid-cols-12">
              <div className="flex min-w-0 flex-col gap-4 lg:col-span-7">
                <PaymentCard v={v} claimId={c.id} onRequest={() => setPay(true)} onStatus={(p, s) => setPayStatus({ p, s })} />
                <Approvals v={v} />
              </div>
              <div className="min-w-0 lg:col-span-5">
                <Closure v={v} claimId={c.id} onClose={() => setClosing(true)} onReopen={() => setReopening(true)} />
              </div>
            </div>
          </div>
        }
        detailsSummary="Every line of the settlement letter, every open exception across the stages and earlier recommendations"
        detailsOpen={detailsOpen}
        onDetailsOpen={setDetailsOpen}
        details={
          <>
            <LetterLines v={v} claimId={c.id} canAct={!v.locked && v.can.recommend} />
            <Exceptions v={v} claimId={c.id} />
            <History v={v} />
          </>
        }
        bar={
          v.locked && v.can.reopen ? (
            <p className="flex items-center justify-center gap-2 text-xs text-fg-3">
              <Lock className="size-3.5" aria-hidden /> Need to change something?
              <button type="button" className="link" onClick={() => setReopening(true)}>
                Reopen the claim
              </button>
            </p>
          ) : undefined
        }
      />

      <SubmitModal v={v} claimId={c.id} open={submit} onClose={() => setSubmit(false)} />
      <DecideModal v={v} claimId={c.id} d={decide} onClose={() => setDecide(null)} />
      <RequestPaymentModal v={v} claimId={c.id} open={pay} onClose={() => setPay(false)} payee={c.insured_name} />
      <PayStatusModal claimId={c.id} target={payStatus} onClose={() => setPayStatus(null)} />
      <CloseModal v={v} claimId={c.id} open={closing} onClose={() => setClosing(false)} />
      <ReopenModal claimId={c.id} open={reopening} onClose={() => setReopening(false)} />
    </>
  );
}
