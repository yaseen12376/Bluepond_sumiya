import { useState } from "react";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  BadgeCheck,
  Banknote,
  Calculator,
  Circle,
  CircleCheck,
  CircleDot,
  CircleX,
  ClipboardCheck,
  FileArchive,
  FileDown,
  Gavel,
  Hourglass,
  Landmark,
  ListChecks,
  Lock,
  Scale,
  Send,
  ShieldCheck,
  Stamp,
  Undo2,
  Unlock,
  UserRoundCheck,
  TriangleExclamationPoint as TriangleAlert,
} from "lucide-react";
import { api, ApiError } from "../../api";
import type { ApprovalT, CalcStepT, ExceptionT, PaymentT, SettlementViewT } from "../../types";
import { date, dateTime, money, todayIso } from "../../format";
import { useRefreshClaim } from "../../hooks";
import { SourceButton } from "../../components/Evidence";
import { StageTitle } from "../../components/decisions";
import { vars } from "../../components/motion";
import { btnClass, Button, Card, cx, ErrorBox, Field, Modal, Pill, Skeleton, toast, type Tone } from "../../components/ui";
import { useClaim } from "./ClaimLayout";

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
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;

/* ---------- hero: where the claim stands ---------- */

function Hero({ v }: { v: SettlementViewT }) {
  const calc = v.calculation;
  const result = calc && !calc.stale ? calc.result : v.live.result;
  const confirmed = v.payments.find((p) => p.status === "confirmed");
  const processing = v.payments.find((p) => p.status === "requested" || p.status === "sent");
  const steps = [
    { key: "calc", label: "Calculated", done: !!calc, icon: Calculator },
    { key: "submitted", label: "Submitted", done: !!calc && calc.status !== "draft", icon: Send },
    { key: "approved", label: "Approved", done: calc?.status === "approved", icon: Stamp },
    { key: "paid", label: processing && !confirmed ? "Payment processing" : "Payment confirmed", done: !!confirmed, busy: !!processing && !confirmed, icon: Banknote },
    { key: "closed", label: "Closed", done: v.locked, icon: Lock },
  ];
  const at = steps.findIndex((s) => !s.done);
  return (
    <section className="card relative overflow-hidden">
      <div className="pointer-events-none absolute -top-24 -right-24 size-72 rounded-full bg-[radial-gradient(closest-side,rgb(51_92_229/0.10),transparent)]" />
      <div className="relative grid gap-6 px-6 py-5 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.4fr)] lg:items-center">
        <div>
          <div className="eyebrow">{calc ? (calc.status === "approved" ? "Approved net settlement" : "Recommended net settlement") : "Net settlement (live preview)"}</div>
          <div className="mt-1.5 flex flex-wrap items-baseline gap-3">
            <span className="num text-[38px] leading-none font-semibold tracking-tight text-ink">{result ? money(result.net, true) : "—"}</span>
            {calc && (
              <Pill status={calc.stale ? "warning" : calc.status} dot>
                {calc.stale ? "Inputs changed" : calc.status_label}
              </Pill>
            )}
          </div>
          {result && (
            <p className="mt-2 text-[13px] text-slate-600">
              RCV {money(result.gross, true)} · ACV {money(result.acv, true)} · deductible {money(result.deductible, true)}
            </p>
          )}
          <p className="mt-1 text-xs text-slate-500">
            {result?.method ?? "Demo methodology, pending carrier approval"} · {v.ruleset}
          </p>
        </div>
        <ol className="flex items-start">
          {steps.map((s, i) => {
            const Icon = s.icon;
            const current = i === at;
            return (
              <li key={s.key} className="reveal relative flex flex-1 flex-col items-center text-center" style={vars({ "--i": i })}>
                {i > 0 && (
                  <span
                    className={cx("absolute top-[17px] right-1/2 h-0.5 w-full -translate-y-1/2", steps[i - 1].done ? "bg-emerald-400" : "bg-slate-200")}
                    aria-hidden
                  />
                )}
                <span
                  className={cx(
                    "relative z-10 grid size-[34px] place-items-center rounded-full ring-4 ring-white transition-colors",
                    s.done
                      ? "bg-emerald-500 text-white shadow-[0_6px_14px_-6px_rgb(16_185_129/0.7)]"
                      : s.busy
                        ? "bg-indigo-500 text-white"
                        : current
                          ? "bg-brand-600 text-white shadow-[0_6px_14px_-6px_rgb(51_92_229/0.7)]"
                          : "bg-slate-100 text-slate-400",
                  )}
                >
                  {s.done ? <CircleCheck className="size-[18px]" /> : <Icon className="size-4" />}
                  {(current || s.busy) && !s.done && <span className="absolute inset-0 animate-ping rounded-full bg-current opacity-20" />}
                </span>
                <span className={cx("mt-2 px-1 text-[12px] leading-tight", s.done ? "font-medium text-ink" : current || s.busy ? "font-medium text-brand-700" : "text-slate-400")}>
                  {s.label}
                </span>
              </li>
            );
          })}
        </ol>
      </div>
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
        "reveal grid grid-cols-[28px_minmax(0,1fr)_auto_44px] items-start gap-x-3 px-5 py-3",
        sub && "bg-slate-50/70",
        net && "mx-3 my-2 rounded-xl bg-[linear-gradient(90deg,#fef3c7,#fef9e7)] px-4 py-3.5 ring-1 ring-amber-200/80",
      )}
      style={vars({ "--i": i })}
    >
      <span
        className={cx(
          "num mt-px grid size-6 place-items-center rounded-full text-[11px] font-semibold",
          net ? "bg-amber-500 text-white" : sub ? "bg-slate-700 text-white" : info ? "bg-slate-100 text-slate-400" : "bg-slate-100 text-slate-600",
        )}
      >
        {s.n}
      </span>
      <div className="min-w-0">
        <div className={cx("text-[13.5px]", net || sub ? "font-semibold text-ink" : info ? "text-slate-500" : "text-slate-700")}>{s.label}</div>
        <div className="mt-0.5 text-xs text-pretty text-slate-500">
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
        <div className={cx("num whitespace-nowrap", net ? "text-lg font-semibold text-ink" : sub || s.op === "=" ? "font-semibold text-ink" : info ? "text-slate-400" : "text-slate-600")}>
          {info ? "—" : s.op === "-" ? less(s.amount) : money(s.amount, true)}
        </div>
        {s.op === "-" && s.running && <div className="num mt-0.5 text-[11px] text-slate-400">= {money(s.running, true)}</div>}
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
  const mine = !!pending && v.can.approve && pending.candidates.some((x) => x.id === v.me.id);
  const needsCalc = !calc || calc.stale || calc.status === "rejected" || calc.status === "returned";
  const inputIssues = v.live.issues.filter((i) => i.kind === "input");
  const active = v.payments.some((p) => ["requested", "sent", "confirmed"].includes(p.status));
  return (
    <Card
      title="Settlement recommendation"
      subtitle={
        calc ? (
          <>
            <span className="mono-id">{calc.id}</span> · {calc.status_label} · by {calc.created_by ?? "—"} {date(calc.created_at)}
          </>
        ) : (
          "Live preview from the current inputs. Calculate to store it with its inputs and steps."
        )
      }
      icon={<Calculator className="size-4 text-slate-400" />}
      className="h-full"
      flush
    >
      {calc?.stale && (
        <div className="mx-5 mt-4 flex items-start gap-2.5 rounded-xl bg-amber-50 px-4 py-3 text-[13px] text-amber-900 ring-1 ring-amber-200">
          <TriangleAlert className="mt-0.5 size-4 shrink-0 text-amber-500" />
          <span>
            The inputs changed after this calculation (live net {money(v.live.result?.net, true)}). It cannot be approved or paid: recalculate
            {calc.status === "submitted" || calc.status === "approved" ? " and submit again; approvals start over" : ""}.
          </span>
        </div>
      )}
      {inputIssues.length > 0 && !calc && (
        <div className="mx-5 mt-4 rounded-xl bg-amber-50 px-4 py-3 text-[13px] text-amber-900 ring-1 ring-amber-200">
          {inputIssues.map((i) => (
            <div key={i.code}>{i.text}</div>
          ))}
        </div>
      )}
      <ol className="py-2">
        {steps.map((s, i) => (
          <StepRow key={s.key} s={s} claimId={claimId} i={i} />
        ))}
      </ol>
      <div className="space-y-3 border-t border-slate-100 px-5 py-4">
        {v.live.not_deducted.count > 0 && (
          <p className="flex items-start gap-2 text-xs text-slate-500">
            <Scale className="mt-px size-3.5 shrink-0" />
            <span>
              {plural(v.live.not_deducted.count, "open flag")} ({money(v.live.not_deducted.amount, true)}) not deducted: potential variances count only once a reviewer
              confirms them.
            </span>
          </p>
        )}
        <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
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
              <span className="text-xs text-slate-500">
                <Hourglass className="mr-1 inline size-3.5" />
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
  approved: { icon: CircleCheck, cls: "bg-emerald-500 text-white shadow-[0_6px_14px_-6px_rgb(16_185_129/0.7)]" },
  pending: { icon: CircleDot, cls: "bg-brand-600 text-white shadow-[0_6px_14px_-6px_rgb(51_92_229/0.7)]" },
  not_started: { icon: Circle, cls: "bg-slate-100 text-slate-400" },
  rejected: { icon: CircleX, cls: "bg-red-500 text-white" },
  info_requested: { icon: Undo2, cls: "bg-orange-500 text-white" },
};

function Approvals({ v }: { v: SettlementViewT }) {
  const calc = v.calculation;
  const chain = calc && calc.approvals.length ? calc.approvals : null;
  return (
    <Card title="Approval workflow" subtitle={`Authority routing under ${v.ruleset}`} icon={<Gavel className="size-4 text-slate-400" />} className="h-full">
      {chain ? (
        <ol className="relative space-y-5">
          {chain.map((a, i) => {
            const I = APPROVAL_ICON[a.status];
            return (
              <li key={a.level} className="reveal relative flex gap-3.5" style={vars({ "--i": i })}>
                {i < chain.length - 1 && (
                  <span className={cx("absolute top-9 bottom-[-18px] left-[15px] w-0.5", a.status === "approved" ? "bg-emerald-300" : "bg-slate-200")} aria-hidden />
                )}
                <span className={cx("relative z-10 grid size-8 shrink-0 place-items-center rounded-full", I.cls)}>
                  <I.icon className="size-4" />
                  {a.status === "pending" && <span className="absolute inset-0 animate-ping rounded-full bg-brand-500 opacity-25" />}
                </span>
                <div className="min-w-0 flex-1 pt-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-ink">{a.label}</span>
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
                  {a.comment && <p className="mt-1.5 rounded-lg bg-slate-50 px-3 py-2 text-[13px] text-pretty text-slate-700 ring-1 ring-slate-200/70">“{a.comment}”</p>}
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
                <span className="num grid size-7 shrink-0 place-items-center rounded-full bg-slate-100 text-xs font-semibold text-slate-500">{n}</span>
                <div>
                  <div className="font-medium text-ink">{t}</div>
                  <div className="text-xs text-pretty text-slate-500">{d}</div>
                </div>
              </li>
            ))}
          </ol>
          <div className="rounded-xl bg-slate-50 px-4 py-3 ring-1 ring-slate-200/70">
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
      <p className="mt-4 flex items-start gap-1.5 border-t border-slate-100 pt-3 text-[11.5px] text-slate-500">
        <UserRoundCheck className="mt-px size-3.5 shrink-0" />
        Segregation of duties: the recommender cannot approve, and nobody approves two levels. Any change to the inputs voids the approvals.
      </p>
    </Card>
  );
}

/* ---------- closure ---------- */

function Closure({ v, claimId, onClose, onReopen }: { v: SettlementViewT; claimId: string; onClose: () => void; onReopen: () => void }) {
  const act = useAct(claimId);
  const cl = v.closure;
  const rep = cl.report;
  const manager = v.me.role === "claims_manager";
  const closable = cl.checklist.every((x) => x.ok || (x.key === "payment" && manager));
  return (
    <Card
      title="Claim closure"
      subtitle={v.locked ? `Closed ${dateTime(cl.closed_at)} and locked` : "All checks pass before the claim can be closed"}
      icon={<ClipboardCheck className="size-4 text-slate-400" />}
      className="h-full"
    >
      <ul className="space-y-3">
        {cl.checklist.map((x, i) => (
          <li key={x.key} className="reveal flex items-start gap-3" style={vars({ "--i": i })}>
            {x.ok ? (
              <span className="grid size-6 shrink-0 place-items-center rounded-full bg-emerald-500 text-white shadow-[0_4px_10px_-4px_rgb(16_185_129/0.7)]">
                <CircleCheck className="size-4" />
              </span>
            ) : (
              <span className="grid size-6 shrink-0 place-items-center rounded-full bg-slate-100 text-slate-400 ring-1 ring-slate-200">
                <Circle className="size-3.5" />
              </span>
            )}
            <div className="min-w-0">
              <div className={cx("text-[13.5px]", x.ok ? "font-medium text-ink" : "text-slate-700")}>{x.label}</div>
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

      <div className="mt-5 space-y-2.5 border-t border-slate-100 pt-4">
        {rep && (
          <a href={`/api/claims/${claimId}/report`} className={cx(btnClass("secondary", "sm"), "w-full justify-between")} download>
            <span className="flex items-center gap-2">
              <FileDown className="size-4" /> Final report (PDF)
            </span>
            <span className={cx("text-[11px]", rep.current ? "text-emerald-700" : "text-amber-700")}>{rep.current ? "current" : "out of date"}</span>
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
              <Lock className="size-4" /> Close claim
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
const PAY_TONE: Record<string, Tone> = { requested: "blue", sent: "indigo", confirmed: "green", failed: "red", cancelled: "slate" };
const APPROVAL_TONE: Record<string, Tone> = { not_started: "slate", pending: "amber", approved: "green", rejected: "red", info_requested: "orange" };

function PaymentCard({ v, claimId, onRequest, onStatus }: { v: SettlementViewT; claimId: string; onRequest: () => void; onStatus: (p: PaymentT, s: PayStatus) => void }) {
  const calc = v.calculation;
  const active = v.payments.find((p) => ["requested", "sent", "confirmed"].includes(p.status));
  const canRequest = !v.locked && v.can.request_payment && calc?.status === "approved" && !calc.stale && !active;
  const evidence = v.payment_evidence.filter((p) => p.status === "unverified");
  return (
    <Card
      title="Payment"
      subtitle="Payment processing is not settled: the claim settles only when finance confirms the payment."
      icon={<Banknote className="size-4 text-slate-400" />}
      actions={
        canRequest ? (
          <Button size="sm" variant="primary" onClick={onRequest} disabled={evidence.length > 0} title={evidence.length ? "Verify the payment records on file first" : undefined}>
            <Send className="size-4" /> Request payment
          </Button>
        ) : undefined
      }
    >
      {evidence.length > 0 && calc?.status === "approved" && (
        <p className="mb-3 rounded-lg bg-amber-50 px-3 py-2 text-[13px] text-amber-900 ring-1 ring-amber-200">
          Verify the payment record on file first.{" "}
          <Link to={`/claims/${claimId}/financials?tab=payments`} className="link">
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
              <li key={p.id} className={cx("reveal rounded-xl px-4 py-3.5 ring-1", failed ? "bg-slate-50/70 ring-slate-200/70" : "bg-white ring-slate-200/80")} style={vars({ "--i": i })}>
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
                  <div className="mt-3 flex items-center">
                    {PAY_STEPS.map((s, k) => (
                      <div key={s} className="flex flex-1 items-center last:flex-none">
                        <span
                          className={cx(
                            "flex items-center gap-1.5 text-[11.5px] leading-tight sm:whitespace-nowrap",
                            k <= at ? "font-medium text-ink" : "text-slate-400",
                          )}
                        >
                          <span className={cx("size-2 rounded-full", k < at || p.status === "confirmed" ? "bg-emerald-500" : k === at ? "bg-indigo-500" : "bg-slate-200")} />
                          {s === "requested" ? "Requested" : s === "sent" ? "Sent to platform" : "Confirmed paid"}
                        </span>
                        {k < PAY_STEPS.length - 1 && <span className={cx("mx-2 h-px flex-1", k < at ? "bg-emerald-300" : "bg-slate-200")} />}
                      </div>
                    ))}
                  </div>
                )}
                {p.status === "confirmed" && (
                  <p className="mt-2 text-xs text-emerald-800">
                    Paid {date(p.paid_on)} · confirmed by {p.confirmed_by ?? "—"} {dateTime(p.confirmed_at)}
                    {p.note ? ` · “${p.note}”` : ""}
                  </p>
                )}
                {failed && p.note && <p className="mt-2 text-xs text-slate-500">“{p.note}”</p>}
                {!v.locked && v.can.record_payment && (p.status === "requested" || p.status === "sent") && (
                  <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3">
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
        <div className="flex items-center gap-3 rounded-xl bg-slate-50 px-4 py-4 text-[13px] text-slate-600 ring-1 ring-slate-200/70">
          <Banknote className="size-5 shrink-0 text-slate-400" />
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
  blocks: { title: "Blocks submission", note: "High or blocker: decide it in its stage", tone: "text-red-700", dot: "bg-red-500" },
  acknowledge: { title: "Acknowledge at submission", note: "Medium: stays on record, not deducted", tone: "text-amber-800", dot: "bg-amber-500" },
  waivable: { title: "Waivable", note: "Low or information only", tone: "text-slate-600", dot: "bg-slate-400" },
};

function Exceptions({ v, claimId }: { v: SettlementViewT; claimId: string }) {
  const [all, setAll] = useState<string | null>(null);
  const ex = v.live.exceptions;
  const groups = (["blocks", "acknowledge", "waivable"] as const).map((k) => ({ k, items: ex.filter((e) => e.treatment === k) })).filter((g) => g.items.length);
  return (
    <Card
      title="Open exceptions"
      subtitle={ex.length ? `${plural(ex.length, "open item")} across the stages` : "Nothing open"}
      icon={<ListChecks className="size-4 text-slate-400" />}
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
                    <span className={cx("size-2 rounded-full", t.dot)} /> {t.title}
                    <span className="num text-xs font-normal text-slate-400">{g.items.length}</span>
                  </h4>
                  <span className="text-[11px] text-slate-400">{t.note}</span>
                </div>
                <ul className="mt-1.5 divide-y divide-slate-100 rounded-xl ring-1 ring-slate-200/80">
                  {shown.map((e) => (
                    <li key={e.finding_id} className="flex items-center gap-3 px-3.5 py-2">
                      <span className="min-w-0 flex-1 truncate text-[13px] text-slate-700" title={e.title}>
                        {e.title}
                      </span>
                      {e.amount && <span className="num text-xs text-slate-500">{money(e.amount, true)}</span>}
                      <Link to={`/claims/${claimId}/${e.stage.replace("_", "-")}`} className="shrink-0 text-[11.5px] text-brand-700 hover:underline">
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
          <CircleCheck className="size-5 text-emerald-600" /> No open exceptions.
        </div>
      )}
    </Card>
  );
}

/* ---------- readiness + history ---------- */

function Readiness({ v, claimId }: { v: SettlementViewT; claimId: string }) {
  const issues = v.live.issues;
  if (!issues.length || v.locked || (v.calculation && v.calculation.status !== "draft")) return null;
  return (
    <section className="card border-l-4 border-l-amber-400 px-5 py-4">
      <h3 className="flex items-center gap-2 text-[14px] font-semibold text-ink">
        <TriangleAlert className="size-4 text-amber-500" /> Before the recommendation can be submitted
      </h3>
      <ul className="mt-2 grid gap-x-6 gap-y-1.5 text-[13px] sm:grid-cols-2">
        {issues.map((i) => (
          <li key={i.code} className="flex items-start gap-2 text-slate-700">
            <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-amber-500" />
            <span>
              {i.text}
              {i.link && (
                <>
                  {" "}
                  <Link to={`/claims/${claimId}/${i.link}`} className="link inline-flex items-center gap-0.5">
                    Open <ArrowRight className="size-3" />
                  </Link>
                </>
              )}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function History({ v }: { v: SettlementViewT }) {
  if (!v.history.length) return null;
  return (
    <Card title="Earlier recommendations" subtitle="Kept for the audit trail; superseded calculations are never edited" icon={<Landmark className="size-4 text-slate-400" />}>
      <ul className="divide-y divide-slate-100">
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
  const manager = v.me.role === "claims_manager";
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
  const v = q.data;

  if (q.isPending)
    return (
      <div className="space-y-5">
        <Skeleton className="h-12 w-[420px]" />
        <Skeleton className="h-[132px]" />
        <div className="grid gap-4 lg:grid-cols-12">
          <Skeleton className="h-[520px] lg:col-span-5" />
          <Skeleton className="h-[520px] lg:col-span-4" />
          <Skeleton className="h-[520px] lg:col-span-3" />
        </div>
      </div>
    );
  if (q.error || !v) return <ErrorBox error={q.error} />;

  return (
    <div className="space-y-5">
      <StageTitle
        icon={<Landmark />}
        title="Settlement, approval & closure"
        sub="The recommendation is derived step by step from cited inputs. People approve it under the authority rules, finance confirms the payment, and the claim closes with a complete pack."
        right={
          <>
            <span className="chip mono-id" title="Rule set behind the calculation and the routing">
              {v.ruleset}
            </span>
            <Pill status={v.stage.status} dot />
          </>
        }
      />

      <Hero v={v} />
      <Readiness v={v} claimId={c.id} />

      <div className="grid items-stretch gap-4 lg:grid-cols-12">
        <div className="min-w-0 lg:col-span-7">
          <Recommendation v={v} claimId={c.id} onSubmit={() => setSubmit(true)} onDecide={setDecide} />
        </div>
        <div className="min-w-0 lg:col-span-5">
          <Approvals v={v} />
        </div>
      </div>

      <div className="grid items-stretch gap-4 lg:grid-cols-12">
        <div className="min-w-0 lg:col-span-7">
          <PaymentCard v={v} claimId={c.id} onRequest={() => setPay(true)} onStatus={(p, s) => setPayStatus({ p, s })} />
        </div>
        <div className="min-w-0 lg:col-span-5">
          <Closure v={v} claimId={c.id} onClose={() => setClosing(true)} onReopen={() => setReopening(true)} />
        </div>
      </div>

      <Exceptions v={v} claimId={c.id} />

      <History v={v} />

      {v.locked && (
        <p className="flex items-center justify-center gap-2 text-xs text-slate-500">
          <Lock className="size-3.5" /> This claim is closed and locked. Every value above is read-only.
        </p>
      )}

      <SubmitModal v={v} claimId={c.id} open={submit} onClose={() => setSubmit(false)} />
      <DecideModal v={v} claimId={c.id} d={decide} onClose={() => setDecide(null)} />
      <RequestPaymentModal v={v} claimId={c.id} open={pay} onClose={() => setPay(false)} payee={c.insured_name} />
      <PayStatusModal claimId={c.id} target={payStatus} onClose={() => setPayStatus(null)} />
      <CloseModal v={v} claimId={c.id} open={closing} onClose={() => setClosing(false)} />
      <ReopenModal claimId={c.id} open={reopening} onClose={() => setReopening(false)} />
    </div>
  );
}

