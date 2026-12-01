import { useState, type ReactNode } from "react";
import { CircleCheck, CircleDashed, CircleMinus, CircleX, Undo2 } from "lucide-react";
import { useDecision } from "../hooks";
import type { ComparisonT, DecisionT } from "../types";
import { ago } from "../format";
import { cx, ReasonModal, type Tone } from "./ui";

export interface DecisionOption {
  value: string;
  label: string;
  tone: Tone;
  /** Rationale required (always true for coverage decisions). */
  reason: boolean;
}

/* The chosen segment is raised (a surface with a hairline), its colour only in the text and a dot: no filled, glowing pill. */
const RAISED = "bg-surface shadow-[0_0_0_1px_var(--bd2),0_1px_2px_rgb(16_24_40/0.08)]";
const TONE_ON: Partial<Record<Tone, string>> = {
  green: cx(RAISED, "text-ok"),
  red: cx(RAISED, "text-danger"),
  amber: cx(RAISED, "text-warn"),
  slate: cx(RAISED, "text-fg"),
  blue: cx(RAISED, "text-accent"),
};

/**
 * Segmented decision control. The rule proposal is shown elsewhere; this records what the person decides.
 * Decisions are superseded (never edited), and withdrawing one keeps the earlier record in the audit trail.
 */
export function DecisionControl({
  claimId,
  stage,
  subject,
  options,
  current,
  canDecide,
  itemLabel,
  proposal,
  compact,
}: {
  claimId: string;
  stage: "initial_review" | "adjuster";
  subject: string;
  options: DecisionOption[];
  current: DecisionT | null;
  canDecide: boolean;
  itemLabel: string;
  proposal?: string;
  compact?: boolean;
}) {
  const m = useDecision(claimId);
  const [ask, setAsk] = useState<DecisionOption | null>(null);
  const [withdraw, setWithdraw] = useState(false);
  const pick = (o: DecisionOption) => {
    if (!canDecide || m.isPending) return;
    if (current?.decision === o.value) return;
    if (o.reason) setAsk(o);
    else m.mutate({ stage, subject, decision: o.value });
  };
  return (
    <div className={cx("flex flex-col gap-1.5", compact ? "items-start" : "items-end")}>
      <div
        role="radiogroup"
        aria-label={`Decision for ${itemLabel}`}
        className={cx("inline-flex rounded-[10px] bg-surface-3 p-0.5 ring-1 ring-line ring-inset", !canDecide && "opacity-70")}
      >
        {options.map((o) => {
          const on = current?.decision === o.value;
          return (
            <button
              key={o.value}
              type="button"
              role="radio"
              aria-checked={on}
              disabled={!canDecide || m.isPending}
              title={canDecide ? (o.reason ? `${o.label} (asks for a rationale)` : o.label) : "Your role can view but not decide"}
              onClick={() => pick(o)}
              className={cx(
                "press inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium whitespace-nowrap transition-[background-color,color,box-shadow] duration-200",
                on ? (TONE_ON[o.tone] ?? TONE_ON.blue) : "text-fg-2 hover:bg-surface/70 hover:text-fg disabled:hover:bg-transparent",
                !canDecide && "cursor-not-allowed",
              )}
            >
              {on && <span aria-hidden className="size-1.5 rounded-full bg-current" />}
              {o.label}
            </button>
          );
        })}
      </div>
      {current ? (
        <div className="flex max-w-[260px] items-center gap-1.5 text-[11px] text-slate-500">
          <span className="truncate" title={current.rationale ?? undefined}>
            {current.by} · {ago(current.at)}
            {current.rationale ? ` · “${current.rationale}”` : ""}
          </span>
          {canDecide && (
            <button
              type="button"
              onClick={() => setWithdraw(true)}
              className="inline-flex shrink-0 items-center gap-0.5 text-slate-400 hover:text-slate-700"
              title="Withdraw this decision"
            >
              <Undo2 className="size-3" />
            </button>
          )}
        </div>
      ) : (
        canDecide && <div className="text-[11px] text-slate-400">Not decided yet</div>
      )}
      <ReasonModal
        open={!!ask}
        title={ask ? `${ask.label}: ${itemLabel}` : ""}
        description={
          <>
            {proposal && (
              <p className="mb-2 rounded-lg bg-slate-50 px-3 py-2 text-[13px] text-slate-600 ring-1 ring-slate-200/70 ring-inset">
                <span className="font-medium text-slate-800">Rule proposal:</span> {proposal}
              </p>
            )}
            Your rationale is stored with the decision, your name and the time.
          </>
        }
        confirmLabel={ask ? `Record “${ask.label}”` : "Record"}
        busy={m.isPending}
        error={m.error}
        onClose={() => setAsk(null)}
        onSubmit={(reason) =>
          ask && m.mutate({ stage, subject, decision: ask.value, rationale: reason }, { onSuccess: () => setAsk(null) })
        }
      />
      <ReasonModal
        open={withdraw}
        title={`Withdraw decision: ${itemLabel}`}
        description="The item goes back to undecided. The withdrawn decision stays in the audit trail."
        confirmLabel="Withdraw"
        confirmVariant="danger"
        reasonRequired={false}
        busy={m.isPending}
        error={m.error}
        onClose={() => setWithdraw(false)}
        onSubmit={(reason) => m.mutate({ stage, subject, decision: "clear", rationale: reason || undefined }, { onSuccess: () => setWithdraw(false) })}
      />
    </div>
  );
}

/* ---------- comparison outcome ---------- */

const OUTCOME: Record<ComparisonT["outcome"], { icon: typeof CircleCheck; cls: string; tone: Tone }> = {
  match: { icon: CircleCheck, cls: "text-ok", tone: "green" },
  expanded: { icon: CircleMinus, cls: "text-warn", tone: "amber" },
  missing: { icon: CircleMinus, cls: "text-warn", tone: "amber" },
  unclear: { icon: CircleDashed, cls: "text-warn", tone: "amber" },
  contradiction: { icon: CircleX, cls: "text-danger", tone: "red" },
  unavailable: { icon: CircleDashed, cls: "text-fg-3", tone: "slate" },
};

export const outcomeTone = (o: ComparisonT["outcome"]): Tone => OUTCOME[o]?.tone ?? "slate";

/** The outcome as a plain coloured icon (no tinted tile); its label is shown next to it. */
export function OutcomeIcon({ outcome, className }: { outcome: ComparisonT["outcome"]; className?: string }) {
  const o = OUTCOME[outcome] ?? OUTCOME.unavailable;
  return <o.icon aria-hidden className={cx("mt-px size-[18px] shrink-0", o.cls, className)} />;
}

/* ---------- variance band ---------- */

/**
 * Where a variance sits against a +/- band. Purely visual: the percentage text is the API's exact figure,
 * and the marker position is only a picture of it.
 */
export function VarianceGauge({ pct, band, within }: { pct: string | null; band: string; within: boolean }) {
  const p = pct === null ? null : Number(pct);
  const b = Number(band) || 10;
  const span = Math.max(b * 2.5, Math.abs(p ?? 0) * 1.25, 1);
  const pos = (x: number) => `${50 + (Math.max(-span, Math.min(span, x)) / span) * 50}%`;
  return (
    <div className="relative h-7 w-full" aria-hidden>
      <div className="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-slate-100" />
      <div
        className="anim-grow-x absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-emerald-200/80"
        style={{ left: pos(-b), right: `calc(100% - ${pos(b)})`, transformOrigin: "center" }}
      />
      <div className="absolute top-1/2 h-3 w-px -translate-y-1/2 bg-slate-400" style={{ left: "50%" }} />
      {p !== null && (
        <div
          className="anim-pop absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-[3px] ring-white"
          style={{
            left: pos(p),
            background: within ? "#059669" : "#d97706",
            boxShadow: `0 0 0 1px ${within ? "rgb(5 150 105 / 0.35)" : "rgb(217 119 6 / 0.35)"}, 0 4px 10px -2px rgb(10 18 48 / 0.35)`,
            ["--i" as string]: 4,
          }}
        />
      )}
      <span className="absolute -bottom-1 text-[10px] text-slate-400 tabular" style={{ left: pos(-b), transform: "translateX(-50%)" }}>
        −{b}%
      </span>
      <span className="absolute -bottom-1 text-[10px] text-slate-400 tabular" style={{ left: pos(b), transform: "translateX(-50%)" }}>
        +{b}%
      </span>
    </div>
  );
}

/** Icon chip + title used at the top of the Build #2 screens. */
export function StageTitle({ icon, title, sub, right }: { icon: ReactNode; title: ReactNode; sub?: ReactNode; right?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
      <div className="flex min-w-0 items-center gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-surface text-fg-2 shadow-[var(--shadow-card)] [&_svg]:size-5">
          {icon}
        </span>
        <div className="min-w-0">
          <h2 className="font-display text-[22px] leading-tight font-semibold text-ink">{title}</h2>
          {sub && <p className="mt-0.5 text-sm text-pretty text-slate-500">{sub}</p>}
        </div>
      </div>
      {right && <div className="flex flex-wrap items-center gap-2">{right}</div>}
    </div>
  );
}
