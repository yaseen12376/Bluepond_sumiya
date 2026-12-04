import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CircleCheck, ListChecks } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { InsightCardT, InsightSummaryT } from "../types";
import { money } from "../format";
import { stageLabel, stagePerm, stageRoute, stageShort } from "../stages";
import { SourceButton } from "./Evidence";
import { ReviewList } from "./reviewlist/ReviewList";
import { toneOf, type ReviewGroupVM, type ReviewRowVM } from "./reviewlist/model";
import { btnClass, cx, Drawer, Empty, Skeleton } from "./ui";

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

/** Where a card is acted on: a photo in the viewer, a discrepancy on Supporting beside its sources (#d-<id>), any other
 *  item on its stage, opened and outlined there (?item=<finding id>: every stage list keys a finding's row by its id; a
 *  card of several items opens its first, the most important). */
function cardLink(card: InsightCardT, claimId: string): { to: string; label: string } {
  if (card.page === "photos") return { to: `/claims/${claimId}/photos${card.refs[0] ? `?photo=${card.refs[0].document_id}` : ""}`, label: "Open photo" };
  if (card.disc_id) return { to: `/claims/${claimId}/supporting#d-${card.disc_id}`, label: "Compare side by side" };
  const first = card.finding_ids[0];
  return { to: `/claims/${claimId}/${stageRoute(card.stage)}${first ? `?item=${encodeURIComponent(first)}` : ""}`, label: `Open in ${stageShort(card.stage)}` };
}

/** A card's proof: what was found, in full, its sources, and where to act. A card decided here needs no next step: its
 *  decisions follow. */
function CardProof({ card, claimId, decidable, onNavigate }: { card: InsightCardT; claimId: string; decidable: boolean; onNavigate?: () => void }) {
  const link = cardLink(card, claimId);
  return (
    <div className="space-y-2">
      <p className="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{card.evidence}</p>
      {card.amount && card.amount_label && (
        <p className="text-[12.5px] text-fg-3">
          <span className="num font-medium text-fg-2">{money(card.amount, true)}</span> {card.amount_label}
          {card.count > 1 ? `, across ${card.count} items` : ""}
        </p>
      )}
      {!decidable && (
        <p className="flex max-w-[80ch] items-start gap-1.5 text-[13px] text-pretty text-fg-2">
          <ArrowRight className="mt-[3px] size-3.5 shrink-0 text-accent" aria-hidden />
          <span>{card.next_step}</span>
        </p>
      )}
      <div className="flex flex-wrap items-center gap-x-2 gap-y-2 text-xs">
        {card.refs.length > 0 && <SourceButton refs={card.refs} title={card.headline} />}
        <Link to={link.to} onClick={onNavigate} className={cx(btnClass("ghost", "sm"), "max-sm:h-11")}>
          {link.label} <ArrowRight className="size-3.5" aria-hidden />
        </Link>
      </div>
    </div>
  );
}

function CardHow({ card }: { card: InsightCardT }) {
  const ai = /ai|model|vision/i.test(card.origin);
  return (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-[12.5px]">
      <dt className="text-fg-3">Found by</dt>
      <dd className="text-fg">{ai ? "The local AI, with its sources checked by rules" : "A rule check on the extracted values"}</dd>
      <dt className="text-fg-3">Items</dt>
      <dd className="text-fg tabular">{card.count}</dd>
      <dt className="text-fg-3">Check</dt>
      <dd className="font-mono text-[11.5px] text-fg-2">{card.code}</dd>
    </dl>
  );
}

/** The open cards as calm review rows (calm review, 2 Dec 2026), one group per stage in the order of its most important
 *  card. A one-item card is decided right here by a person who may decide its stage: ✓ accepts at once (Undo in the
 *  toast), everything else asks for a reason. Every other card opens its proof and a link to its stage, where its
 *  items are decided one by one. */
export function InsightList({
  claimId,
  cards,
  locked,
  quick,
  onNavigate,
  className,
}: {
  claimId: string;
  cards: InsightCardT[];
  locked?: boolean;
  /** the server takes an accept with no reason (model.quickOn) */
  quick: boolean;
  /** a link was followed (the drawer closes) */
  onNavigate?: () => void;
  className?: string;
}) {
  const { can } = useAuth();
  const groups: ReviewGroupVM[] = [];
  for (const card of cards) {
    let g = groups.find((x) => x.key === card.stage);
    if (!g) groups.push((g = { key: card.stage, label: stageLabel(card.stage), openLabel: "", rows: [] }));
    const decidable = !locked && card.kind === "finding" && card.finding_ids.length === 1 && can(stagePerm(card.stage));
    const waiting = card.status === "under_review";
    const row: ReviewRowVM = {
      key: card.id,
      tone: card.severity === "info" ? "accent" : toneOf(card.severity),
      name: card.headline,
      full: card.headline,
      // what it waits for wins over the evidence, as on the stage pages: it is why nobody can decide it yet
      reason: waiting ? "Waiting for information" : card.evidence,
      amount: card.amount,
      open: true,
      finding: decidable
        ? { id: card.finding_ids[0], title: card.headline, status: card.status ?? "open", amount: card.amount, code: card.code }
        : undefined,
      panel: () => <CardProof card={card} claimId={claimId} decidable={decidable} onNavigate={onNavigate} />,
      how: () => <CardHow card={card} />,
    };
    g.rows.push(row);
  }
  return <ReviewList claimId={claimId} groups={groups} canAct={!locked} quick={quick} className={className} />;
}

/** Every open item, ranked; the Brief shows the top few. */
export function InsightsDrawer({
  open,
  onClose,
  claimId,
  cards,
  summary,
  locked,
  quick,
}: {
  open: boolean;
  onClose: () => void;
  claimId: string;
  cards: InsightCardT[];
  summary?: InsightSummaryT;
  locked?: boolean;
  quick: boolean;
}) {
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
          {/* no item count here: "Open items" is the tracker's total (findings, readings and inventory items), and these
              groups hold the findings and photo notes only */}
          {cards.length ? `${cards.length} group${cards.length === 1 ? "" : "s"}, ranked by severity and money at stake` : "Nothing open right now"}
        </span>
      }
    >
      {!cards.length ? (
        <Empty icon={<CircleCheck />} title="Nothing open">
          No open findings or notable photo observations on this claim right now.
        </Empty>
      ) : (
        <InsightList claimId={claimId} cards={cards} locked={locked} quick={quick} onNavigate={onClose} className="px-4 py-4" />
      )}
      <div className="space-y-1.5 border-t border-line px-5 py-4 text-[12px] leading-relaxed text-fg-3">
        <p>These are prompts for review. Rules check, people decide: nothing here changes the claim on its own.</p>
        {summary?.notes.map((n) => <p key={n}>{n}</p>)}
      </div>
    </Drawer>
  );
}
