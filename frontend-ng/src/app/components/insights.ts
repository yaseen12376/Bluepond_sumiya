import { booleanAttribute, Component, computed, inject, input, output } from "@angular/core";
import { Router, RouterLink, type UrlTree } from "@angular/router";
import { injectQuery } from "@tanstack/angular-query";
import { LucideArrowRight, LucideCircleCheck, LucideListChecks } from "@lucide/angular";
import { Auth } from "../core/auth";
import { api } from "../lib/api";
import { money } from "../lib/format";
import { stageLabel, stagePerm, stageRoute, stageShort } from "../lib/stages";
import type { InsightCardT, InsightSummaryT } from "../lib/types";
import { btnClass, cx } from "../ui/cx";
import { UI } from "../ui/index";
import { SourceButton } from "./Evidence";
import { ReviewList } from "./reviewlist/ReviewList";
import { toneOf, type ReviewGroupVM, type ReviewRowVM } from "./reviewlist/model";

/* frontend/src/components/insights.tsx.
 *
 * The claim's insight cards (services/insights.py): one ranked card per stage and rule family. The Brief shows the top
 * few as "Needs your decision"; the drawer lists them all. */

/** React useInsights(claimId, enabled): `protected readonly cards = injectInsights(() => this.claimId());`
 * `enabled` is a getter too (default: always on). */
export function injectInsights(claimId: () => string, enabled: () => boolean = () => true) {
  return injectQuery(() => {
    const id = claimId();
    return {
      queryKey: ["claim", id, "insights"],
      queryFn: () => api.get<InsightCardT[]>(`/api/claims/${id}/insights`),
      enabled: enabled(),
    };
  });
}

/** Asking for the Bottom line queues the local model once per set of facts; until its answer passes the numbers check,
 * the template stands. React useInsightSummary(claimId, enabled). */
export function injectInsightSummary(claimId: () => string, enabled: () => boolean = () => true) {
  return injectQuery(() => {
    const id = claimId();
    return {
      queryKey: ["claim", id, "insights", "summary"],
      queryFn: () => api.get<InsightSummaryT>(`/api/claims/${id}/insights/summary`),
      enabled: enabled(),
      refetchInterval: (q: { state: { data?: InsightSummaryT } }) => (q.state.data?.bottom_line.pending ? 4000 : false),
    };
  });
}

/** The cards the Brief opens on: the server's top ones (at most five), and never fewer than three while more are open. */
export function topCards(cards: InsightCardT[] | undefined): InsightCardT[] {
  const all = cards ?? [];
  const top = all.filter((c) => c.top).slice(0, 5);
  return top.length >= 3 ? top : all.slice(0, Math.min(3, all.length));
}

/** The answer in two or three sentences: the local model's once it passes the numbers check, a template until then.
 * <ui-bottom-line [summary]="summaryQ.data()" boxClass="…" />  Without a summary a skeleton shows; with no text, nothing.
 * Host: display: contents (the root is the card, the skeleton, or nothing). React's `className` is `boxClass`. */
@Component({
  selector: "ui-bottom-line",
  imports: [UI],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!summary()) {
      <div uiSkeleton [class]="skelCls()"></div>
    } @else if (summary()!.bottom_line.text) {
      @let b = summary()!.bottom_line;
      <section aria-labelledby="bottom-line" [class]="cardCls()">
        <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          <h2 id="bottom-line" class="text-[12.5px] font-semibold text-fg-2">Bottom line</h2>
          <span class="flex items-center gap-1.5 text-[11.5px] text-fg-3" [attr.title]="b.model ? 'Model: ' + b.model : null">
            @if (b.pending) {
              <span class="live-dot text-fg-3" aria-hidden="true"></span>
            }
            {{ by() }}
          </span>
        </div>
        <!-- a new answer (another set of facts, or the model's after the template) fades in again: the paragraph is rebuilt -->
        @for (k of [b.facts_hash + b.source]; track k) {
          <p class="anim-fade mt-2 max-w-[70ch] text-[16px] leading-[1.55] tracking-[-0.006em] text-pretty text-fg" aria-live="polite">{{ b.text }}</p>
        }
      </section>
    }
  `,
})
export class BottomLine {
  readonly summary = input<InsightSummaryT>();
  readonly boxClass = input<string>();
  protected readonly skelCls = computed(() => cx("h-[104px] rounded-xl", this.boxClass()));
  protected readonly cardCls = computed(() => cx("card reveal px-5 pt-4 pb-[18px] sm:px-6", this.boxClass()));
  protected readonly by = computed(() => {
    const b = this.summary()?.bottom_line;
    if (!b) return "";
    return b.source === "ai"
      ? "Written by the local AI from the open items, checked against the numbers"
      : b.pending
        ? b.job === "running"
          ? "The local AI is writing a fuller one"
          : "Queued for the local AI"
        : "Summed up from the open items";
  });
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

const LINK_BTN = cx(btnClass("ghost", "sm"), "max-sm:h-11");

/** A card's proof: what was found, in full, its sources, and where to act. A card decided here needs no next step: its
 *  decisions follow. `onNavigate` is a function input (the row draws this component by its class, so an output cannot
 *  be wired): it runs when the link is followed. <ui-card-proof [card]="c" [claimId]="id" [decidable]="d" [onNavigate]="close" /> */
@Component({
  selector: "ui-card-proof",
  imports: [RouterLink, SourceButton, LucideArrowRight],
  host: { class: "block space-y-2", "[attr.title]": "null" },
  template: `
    <p class="max-w-[80ch] text-[13.5px] text-pretty text-fg-2">{{ card().evidence }}</p>
    @if (card().amount && card().amount_label) {
      <p class="text-[12.5px] text-fg-3">
        <span class="num font-medium text-fg-2">{{ money(card().amount, true) }}</span> {{ card().amount_label
        }}{{ card().count > 1 ? ", across " + card().count + " items" : "" }}
      </p>
    }
    @if (!decidable()) {
      <p class="flex max-w-[80ch] items-start gap-1.5 text-[13px] text-pretty text-fg-2">
        <svg lucideArrowRight class="mt-[3px] size-3.5 shrink-0 text-accent" aria-hidden="true"></svg>
        <span>{{ card().next_step }}</span>
      </p>
    }
    <div class="flex flex-wrap items-center gap-x-2 gap-y-2 text-xs">
      @if (card().refs.length > 0) {
        <ui-source-button [refs]="card().refs" [title]="card().headline" />
      }
      <a [routerLink]="tree()" (click)="onNavigate()?.()" [class]="LINK_BTN">{{ link().label }} <svg lucideArrowRight class="size-3.5" aria-hidden="true"></svg></a>
    </div>
  `,
})
export class CardProof {
  readonly card = input.required<InsightCardT>();
  readonly claimId = input.required<string>();
  readonly decidable = input(false, { transform: booleanAttribute });
  readonly onNavigate = input<(() => void) | undefined>();
  private readonly router = inject(Router);
  protected readonly LINK_BTN = LINK_BTN;
  protected readonly money = money;
  protected readonly link = computed(() => cardLink(this.card(), this.claimId()));
  protected readonly tree = computed<UrlTree>(() => this.router.parseUrl(this.link().to));
}

/** "How this was found" for a card. <dl uiCardHow [card]="c"></dl> */
@Component({
  selector: "dl[uiCardHow]",
  host: { class: "grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-[12.5px]" },
  template: `
    <dt class="text-fg-3">Found by</dt>
    <dd class="text-fg">{{ ai() ? "The local AI, with its sources checked by rules" : "A rule check on the extracted values" }}</dd>
    <dt class="text-fg-3">Items</dt>
    <dd class="text-fg tabular">{{ card().count }}</dd>
    <dt class="text-fg-3">Check</dt>
    <dd class="font-mono text-[11.5px] text-fg-2">{{ card().code }}</dd>
  `,
})
export class CardHow {
  readonly card = input.required<InsightCardT>();
  protected readonly ai = computed(() => /ai|model|vision/i.test(this.card().origin));
}

/** The open cards as calm review rows (calm review, 2 Dec 2026), one group per stage in the order of its most important
 *  card. A one-item card is decided right here by a person who may decide its stage: ✓ accepts at once (Undo in the
 *  toast), everything else asks for a reason. Every other card opens its proof and a link to its stage, where its
 *  items are decided one by one.
 * <ui-insight-list [claimId]="id" [cards]="cards" [locked]="locked" [quick]="quick" boxClass="px-4 py-4" (navigate)="close()" />
 * `quick`: the server takes an accept with no reason (model.quickOn). `navigate` (React onNavigate): a link was followed
 * (the drawer closes). Host: display: contents. */
@Component({
  selector: "ui-insight-list",
  imports: [ReviewList],
  host: { class: "contents", "[attr.title]": "null" },
  template: `<ui-review-list [claimId]="claimId()" [groups]="groups()" [canAct]="!locked()" [quick]="quick()" [boxClass]="boxClass()" />`,
})
export class InsightList {
  readonly claimId = input.required<string>();
  readonly cards = input.required<InsightCardT[]>();
  readonly locked = input(false, { transform: booleanAttribute });
  readonly quick = input.required<boolean>();
  readonly boxClass = input<string>();
  readonly navigate = output<void>();

  private readonly auth = inject(Auth);
  protected readonly groups = computed(() => {
    const claimId = this.claimId();
    const locked = this.locked();
    const onNavigate = () => this.navigate.emit();
    const groups: ReviewGroupVM[] = [];
    for (const card of this.cards()) {
      let g = groups.find((x) => x.key === card.stage);
      if (!g) groups.push((g = { key: card.stage, label: stageLabel(card.stage), openLabel: "", rows: [] }));
      const decidable = !locked && card.kind === "finding" && card.finding_ids.length === 1 && this.auth.can(stagePerm(card.stage));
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
        panel: { component: CardProof, inputs: { card, claimId, decidable, onNavigate } },
        how: { component: CardHow, inputs: { card } },
      };
      g.rows.push(row);
    }
    return groups;
  });
}

/** Every open item, ranked; the Brief shows the top few.
 * <ui-insights-drawer [open]="open()" (close)="open.set(false)" [claimId]="id" [cards]="cards" [summary]="summary" [locked]="locked" [quick]="quick" />
 * The host takes no room (the drawer floats in an overlay). */
@Component({
  selector: "ui-insights-drawer",
  imports: [UI, InsightList, LucideCircleCheck, LucideListChecks],
  host: { class: "hidden" },
  template: `
    <ui-drawer [open]="open()" (close)="close.emit()" width="max-w-lg">
      <span slot="title" class="flex items-center gap-2"><svg lucideListChecks class="size-4 text-fg-3" aria-hidden="true"></svg> All open items</span>
      <span slot="subtitle" class="whitespace-normal">
        <!-- no item count here: "Open items" is the tracker's total (findings, readings and inventory items), and these
             groups hold the findings and photo notes only -->
        {{ cards().length ? cards().length + " group" + (cards().length === 1 ? "" : "s") + ", ranked by severity and money at stake" : "Nothing open right now" }}
      </span>
      @if (!cards().length) {
        <ui-empty title="Nothing open">
          <svg lucideCircleCheck slot="icon"></svg>
          No open findings or notable photo observations on this claim right now.
        </ui-empty>
      } @else {
        <ui-insight-list [claimId]="claimId()" [cards]="cards()" [locked]="locked()" [quick]="quick()" boxClass="px-4 py-4" (navigate)="close.emit()" />
      }
      <div class="space-y-1.5 border-t border-line px-5 py-4 text-[12px] leading-relaxed text-fg-3">
        <p>These are prompts for review. Rules check, people decide: nothing here changes the claim on its own.</p>
        @for (n of summary()?.notes ?? []; track n) {
          <p>{{ n }}</p>
        }
      </div>
    </ui-drawer>
  `,
})
export class InsightsDrawer {
  readonly open = input(false, { transform: booleanAttribute });
  readonly claimId = input.required<string>();
  readonly cards = input.required<InsightCardT[]>();
  readonly summary = input<InsightSummaryT>();
  readonly locked = input(false, { transform: booleanAttribute });
  readonly quick = input.required<boolean>();
  readonly close = output<void>();
}
