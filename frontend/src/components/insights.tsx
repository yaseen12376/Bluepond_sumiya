import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ChevronDown, CircleCheck, CircleMinus, CircleX, FileQuestion, Flag, ListChecks } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import { useDisposition } from "../hooks";
import type { InsightCardT, InsightSummaryT } from "../types";
import { money, STAGE_ROUTES } from "../format";
import { STAGE_LABEL } from "./ClaimTable";
import { ProofChip } from "./Evidence";
import { STAGE_SHORT } from "./StageTracker";
import { STAGE_PERM } from "./StageControls";
import { vars } from "./motion";
import { Amount, btnClass, cx, Drawer, Empty, Menu, ReasonModal, Skeleton } from "./ui";

/* The claim's insight cards (services/insights.py): one ranked card per stage and rule family. The Brief shows the top
 * few as "Needs your decision"; the drawer lists them all. */

export function useInsights(claimId: string, enabled = true) {
  return useQuery({
    queryKey: ["claim", claimId, "insights"],
    queryFn: () => api.get<InsightCardT[]>(`/api/claims/${claimId}/insights`),
    enabled,
  });
}

/** Asking for the Bottom line queues the local model once per set of facts; until its answer passes the numbers check,
 * the template stands. */
export function useInsightSummary(claimId: string, enabled = true) {
  return useQuery({
    queryKey: ["claim", claimId, "insights", "summary"],
    queryFn: () => api.get<InsightSummaryT>(`/api/claims/${claimId}/insights/summary`),
    enabled,
    refetchInterval: (q) => (q.state.data?.bottom_line.pending ? 4000 : false),
  });
}

/** The cards the Brief opens on: the server's top ones (at most five), and never fewer than three while more are open. */
export function topCards(cards: InsightCardT[] | undefined): InsightCardT[] {
  const all = cards ?? [];
  const top = all.filter((c) => c.top).slice(0, 5);
  return top.length >= 3 ? top : all.slice(0, Math.min(3, all.length));
}

const SEV: Record<string, { bar: string; text: string; word?: string }> = { /* bar: the small severity mark's colour */
  blocker: { bar: "bg-danger", text: "text-danger", word: "Blocker" },
  high: { bar: "bg-danger", text: "text-danger", word: "High" },
  medium: { bar: "bg-warn", text: "text-warn" },
  low: { bar: "bg-line-2", text: "text-fg-3" },
  info: { bar: "bg-accent", text: "text-accent" },
};

/** The answer in two or three sentences: the local model's once it passes the numbers check, a template until then. */
export function BottomLine({ summary, className }: { summary?: InsightSummaryT; className?: string }) {
  if (!summary) return <Skeleton className={cx("h-[104px] rounded-xl", className)} />;
  const b = summary.bottom_line;
  if (!b.text) return null;
  const by =
    b.source === "ai"
      ? "Written by the local AI from the open items, checked against the numbers"
      : b.pending
        ? b.job === "running"
          ? "The local AI is writing a fuller one"
          : "Queued for the local AI"
        : "Summed up from the open items";
  return (
    <section aria-labelledby="bottom-line" className={cx("card reveal px-5 pt-4 pb-[18px] sm:px-6", className)}>
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h2 id="bottom-line" className="text-[12.5px] font-semibold text-fg-2">
          Bottom line
        </h2>
        <span className="flex items-center gap-1.5 text-[11.5px] text-fg-3" title={b.model ? `Model: ${b.model}` : undefined}>
          {b.pending && <span className="live-dot text-fg-3" aria-hidden />}
          {by}
        </span>
      </div>
      <p
        key={b.facts_hash + b.source}
        className="anim-fade mt-2 max-w-[70ch] text-[16px] leading-[1.55] tracking-[-0.006em] text-pretty text-fg"
        aria-live="polite"
      >
        {b.text}
      </p>
    </section>
  );
}

type DispMode = "confirmed" | "evidence_requested" | "dismissed" | "waived";
const DECIDE: { mode: DispMode; label: string; icon: ReactNode; text: (amount: boolean) => string }[] = [
  {
    mode: "confirmed",
    label: "Confirm issue",
    icon: <Flag className="text-danger" />,
    text: (amount) =>
      amount
        ? "Confirms the issue. The amount you enter becomes a confirmed adjustment; until then it is only potential."
        : "Confirms that the issue is real.",
  },
  {
    mode: "evidence_requested",
    label: "Request evidence",
    icon: <FileQuestion />,
    text: () => "Keeps the issue open and records what evidence is needed, for example a vendor quote or a measurement.",
  },
  { mode: "dismissed", label: "Dismiss", icon: <CircleX />, text: () => "Records that this is not an issue." },
  {
    mode: "waived",
    label: "Waive",
    icon: <CircleMinus />,
    text: () => "Accepts the issue without action, for example because it is within tolerance.",
  },
];

/** Decide a one-item card in place: each choice asks for a reason and goes to the audit trail. */
function DecideMenu({ card, claimId }: { card: InsightCardT; claimId: string }) {
  const disp = useDisposition(claimId);
  const [mode, setMode] = useState<DispMode | null>(null);
  const d = DECIDE.find((x) => x.mode === mode);
  const withAmount = mode === "confirmed" && !!card.amount;
  return (
    <>
      <Menu
        label="Decide"
        width="w-52"
        triggerClassName={btnClass("secondary", "sm")}
        trigger={
          <>
            Decide <ChevronDown className="size-3.5" aria-hidden />
          </>
        }
        items={DECIDE.map((x) => ({ id: x.mode, label: x.label, icon: x.icon, onSelect: () => setMode(x.mode) }))}
      />
      <ReasonModal
        open={!!mode}
        title={`${d?.label ?? ""}: ${card.headline}`}
        description={d?.text(!!card.amount)}
        valueLabel={withAmount ? "Confirmed amount" : undefined}
        initialValue={card.amount ?? ""}
        confirmLabel={d?.label}
        confirmVariant={mode === "confirmed" ? "danger" : "primary"}
        busy={disp.isPending}
        error={mode ? disp.error : null}
        onClose={() => setMode(null)}
        onSubmit={(reason, value) =>
          mode &&
          disp.mutate(
            { id: card.finding_ids[0], status: mode, reason, amount: withAmount ? value : undefined },
            { onSuccess: () => setMode(null) },
          )
        }
      />
    </>
  );
}

/** One open item: what is wrong, how much, what to do next, its proof, and where to act. */
export function InsightRow({
  card,
  i,
  claimId,
  locked,
  onNavigate,
}: {
  card: InsightCardT;
  i: number;
  claimId: string;
  locked?: boolean;
  onNavigate?: () => void;
}) {
  const { can } = useAuth();
  const sev = SEV[card.severity] ?? SEV.low;
  const photo = card.page === "photos";
  const to = photo
    ? `/claims/${claimId}/photos${card.refs[0] ? `?photo=${card.refs[0].document_id}` : ""}`
    : `/claims/${claimId}/${STAGE_ROUTES[card.stage] ?? ""}`;
  const decidable = !locked && card.kind === "finding" && card.finding_ids.length === 1 && can(STAGE_PERM[card.stage] ?? "admin.manage");
  const ai = /ai|model|vision/i.test(card.origin);
  const how = (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-[12.5px]">
      <dt className="text-fg-3">Found by</dt>
      <dd className="text-fg">{ai ? "The local AI, with its sources checked by rules" : "A rule check on the extracted values"}</dd>
      <dt className="text-fg-3">Stage</dt>
      <dd className="text-fg">{STAGE_LABEL[card.stage] ?? card.stage}</dd>
      <dt className="text-fg-3">Items</dt>
      <dd className="text-fg tabular">{card.count}</dd>
      <dt className="text-fg-3">Check</dt>
      <dd className="font-mono text-[11.5px] text-fg-2">{card.code}</dd>
      {card.note && (
        <>
          <dt className="text-fg-3">Note</dt>
          <dd className="text-fg-2">{card.note}</dd>
        </>
      )}
    </dl>
  );
  return (
    <li className="reveal relative px-5 py-4 transition-colors duration-150 hover:bg-surface-2/70 sm:px-6" style={vars({ "--i": i })}>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="flex items-center gap-1.5 text-[11.5px] font-medium text-fg-3">
            <span aria-hidden className={cx("size-[7px] shrink-0 rotate-45 rounded-[1.5px]", sev.bar)} />
            {sev.word && <span className={sev.text}>{sev.word} · </span>}
            {STAGE_SHORT[card.stage] ?? STAGE_LABEL[card.stage] ?? card.stage}
            {card.count > 1 && <span className="tabular"> · {card.count} items</span>}
          </p>
          {/* the statement, then its one proof chip in the same line */}
          <div className="mt-0.5 text-[14px] leading-snug font-medium text-pretty text-fg">
            <h3 className="inline">{card.headline}</h3>{" "}
            <ProofChip
              refs={card.refs}
              title={card.headline}
              value={card.amount ? money(card.amount, true) : null}
              detail={card.evidence}
              how={how}
              className="ml-1 align-middle"
            />
          </div>
        </div>
        {card.amount && (
          <div className="shrink-0 text-right">
            <Amount value={money(card.amount, true)} className="num block text-[15px] font-semibold text-fg" />
            {card.amount_label && <div className="text-[11.5px] text-fg-3">{card.amount_label}</div>}
          </div>
        )}
      </div>
      {!card.refs.length && card.evidence && <p className="mt-1 text-[12.5px] leading-relaxed text-fg-3">{card.evidence}</p>}
      <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-2">
        <p className="flex min-w-0 flex-1 basis-64 items-start gap-1.5 text-[13px] leading-relaxed text-fg-2">
          <ArrowRight className="mt-[3px] size-3.5 shrink-0 text-accent" aria-hidden />
          <span>{card.next_step}</span>
        </p>
        <span className="ml-auto flex shrink-0 items-center gap-1.5">
          {decidable && <DecideMenu card={card} claimId={claimId} />}
          <Link to={to} onClick={onNavigate} className={btnClass("ghost", "sm")}>
            {photo ? "Open photo" : "Open stage"} <ArrowRight className="size-3.5" aria-hidden />
          </Link>
        </span>
      </div>
    </li>
  );
}

/** Every open item, ranked; the Brief shows the top few. */
export function InsightsDrawer({
  open,
  onClose,
  claimId,
  cards,
  summary,
  locked,
}: {
  open: boolean;
  onClose: () => void;
  claimId: string;
  cards: InsightCardT[];
  summary?: InsightSummaryT;
  locked?: boolean;
}) {
  const raw = summary?.raw ?? 0;
  return (
    <Drawer
      open={open}
      onClose={onClose}
      width="max-w-lg"
      title={
        <span className="flex items-center gap-2">
          <ListChecks className="size-4 text-fg-3" aria-hidden /> All open items
        </span>
      }
      subtitle={
        <span className="whitespace-normal">
          {cards.length
            ? `${cards.length} group${cards.length === 1 ? "" : "s"}${raw > cards.length ? ` from ${raw} open items` : ""}, ranked by severity and money at stake`
            : "Nothing open right now"}
        </span>
      }
    >
      {!cards.length ? (
        <Empty icon={<CircleCheck />} title="Nothing open">
          No open findings or notable photo observations on this claim right now.
        </Empty>
      ) : (
        <ol className="divide-y divide-line" aria-label="Open items, most important first">
          {cards.map((c, i) => (
            <InsightRow key={c.id} card={c} i={Math.min(i, 8)} claimId={claimId} locked={locked} onNavigate={onClose} />
          ))}
        </ol>
      )}
      <div className="space-y-1.5 border-t border-line px-5 py-4 text-[12px] leading-relaxed text-fg-3">
        <p>These are prompts for review. Rules check, people decide: nothing here changes the claim on its own.</p>
        {summary?.notes.map((n) => <p key={n}>{n}</p>)}
      </div>
    </Drawer>
  );
}
