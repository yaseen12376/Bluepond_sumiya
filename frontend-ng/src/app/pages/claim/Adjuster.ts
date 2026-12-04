import { Component, computed, inject, signal } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { injectQuery } from "@tanstack/angular-query";
import { LucideFileText } from "@lucide/angular";
import { injectSearch } from "../../core/router";
import { api } from "../../lib/api";
import { andList, money, plural, titleCase } from "../../lib/format";
import type { AdjusterViewT, InventoryItemT } from "../../lib/types";
import { isOpenFinding } from "../../components/review";
import { byPerson, genericRow, ReviewList } from "../../components/reviewlist/ReviewList";
import { quickOn, readingsGroup, stageProgress, type ReviewGroupVM, type ReviewRowVM } from "../../components/reviewlist/model";
import { injectCanStage, isDone, StageBar } from "../../components/StageControls";
import { NeedRow, OutOf, scrollToDetails, StageScreen } from "../../components/StageScreen";
import { injectDecision } from "../../hooks";
import { injectAdjusterReports } from "../../queries/adjuster";
import { btnClass } from "../../ui/cx";
import { UI } from "../../ui/index";
import { injectClaim } from "./claim-context";
import {
  AllFindings,
  Comparison,
  grouped,
  InventoryTable,
  ItemProof,
  itemLabel,
  PhotoStack,
  ReadingsPanel,
  ReportsPanel,
  ReportSummary,
  ReserveCard,
  TABS,
  type TabKey,
} from "./adjuster-parts";

/* frontend/src/pages/claim/Adjuster.tsx.
 *
 * Stage 3, the adjuster report: the report's inventory, its comparison with the FNOL, the reserve check and every finding
 * (PRD v2.1 §9.3). The helper components (ReportSummary, ReportsPanel, InventoryTable …) are in adjuster-parts.ts.
 * Calm review (2 Dec 2026): each inventory item, each finding and each document's readings is one row, decided in place. */

const DECIDED: Record<string, string> = { confirmed: "Confirmed", rejected: "Rejected", needs_evidence: "Needs evidence" };
const SECONDARY_SM = btnClass("secondary", "sm");

type Ask = { it: InventoryItemT; label: string; decision: "rejected" | "needs_evidence" };

@Component({
  selector: "app-adjuster",
  imports: [
    UI,
    RouterLink,
    LucideFileText,
    StageScreen,
    StageBar,
    ReviewList,
    NeedRow,
    OutOf,
    ReportsPanel,
    ReportSummary,
    PhotoStack,
    Comparison,
    InventoryTable,
    ReserveCard,
    AllFindings,
  ],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (q.isPending()) {
      <div class="space-y-5">
        <div class="space-y-2">
          <div uiSkeleton class="h-6 w-52"></div>
          <div uiSkeleton class="h-4 w-[30rem] max-w-full"></div>
        </div>
        <div uiSkeleton class="h-56"></div>
        <div uiSkeleton class="h-[92px]"></div>
      </div>
    } @else if (m(); as m) {
      <ui-stage-screen
        title="Adjuster report"
        [status]="m.v.stage.status"
        [lead]="m.lead"
        [needsCount]="m.needsCount"
        [progress]="m.report ? m.progress : null"
        [allClear]="m.done ? null : 'Nothing here needs you. All ' + plural(m.v.inventory.length, 'item') + ' decided.'"
        [detailsSummary]="m.report ? 'The report, the FNOL comparison, the whole inventory, the reserve check and every finding' : undefined"
        [detailsOpen]="detailsOpen()"
        (detailsOpenChange)="detailsOpen.set(!!$event)"
      >
        @if (m.v.report; as rep) {
          <a slot="aside" [routerLink]="['/claims', m.claim.id, 'documents', rep.id]" [class]="SECONDARY_SM">
            <svg lucideFileText class="size-3.5" aria-hidden="true"></svg> Report
          </a>
        }
        @if (!m.report) {
          <ng-container slot="needs">
            <ul>
              <li
                uiNeedRow
                tone="accent"
                title="No adjuster report yet"
                detail="Upload the adjuster's or engineer's report in Documents. When it is read, its inventory and the FNOL comparison appear here."
              >
                <a slot="actions" [routerLink]="['/claims', m.claim.id, 'documents']" [class]="SECONDARY_SM">
                  <svg lucideFileText class="size-3.5" aria-hidden="true"></svg> Open documents
                </a>
              </li>
            </ul>
          </ng-container>
        }
        @if (m.report) {
          <ng-container slot="list">
            <ui-review-list [claimId]="m.claim.id" [groups]="m.groups" [canAct]="m.canAct" [quick]="m.quick" />
          </ng-container>
        }
        @if (m.report) {
          <ng-container slot="figures">
            <button uiFigure [i]="0" label="Items confirmed" [sub]="m.f.itemsSub" title="Show the whole inventory" (click)="openTab('inventory')">
              <ng-container slot="value"><ui-out-of [n]="m.confirmed" [of]="m.v.inventory.length" /></ng-container>
            </button>
            <button uiFigure [i]="1" label="FNOL vs report" [sub]="m.f.fnolSub" title="Show each report against the FNOL" (click)="openTab('reports')">
              <ng-container slot="value"><ui-out-of [n]="m.matches" [of]="m.v.comparison.length" /></ng-container>
            </button>
            <button uiFigure [i]="2" label="Recommended reserve" [sub]="m.f.reserveSub" title="Show the reserve check" (click)="openTab('reserve')">
              <ng-container slot="value">
                @if (m.v.reserve.amount) {
                  <span uiAmount [value]="money(m.v.reserve.amount, true)"></span>
                } @else {
                  <span class="text-fg-3">Not read</span>
                }
              </ng-container>
            </button>
            <button uiFigure [i]="3" label="Photos" [value]="m.v.photos.length" [sub]="m.f.photosSub" title="Open the photos" (click)="openPhotos()"></button>
          </ng-container>
        }
        @if (m.report) {
          <ng-container slot="details">
            <div uiTabs [value]="tab()" (valueChange)="setTab($any($event))" [tabs]="m.tabs"></div>
            @for (k of [tab()]; track k) {
              <div class="anim-fade">
                @switch (tab()) {
                  @case ("reports") {
                    <ui-reports-panel [claimId]="m.claim.id" />
                  }
                  @case ("report") {
                    <div class="grid gap-4 lg:grid-cols-12 *:min-w-0">
                      <div class="lg:col-span-5">
                        <ui-report-summary [v]="m.v" [claimId]="m.claim.id" />
                      </div>
                      <div class="lg:col-span-3">
                        <ui-photo-stack [v]="m.v" [claimId]="m.claim.id" />
                      </div>
                      <div class="lg:col-span-4">
                        <ui-comparison [v]="m.v" />
                      </div>
                    </div>
                  }
                  @case ("inventory") {
                    <section uiCard title="Damage inventory" subtitle="Items from the adjuster's report. Confirm each one, or ask for evidence." flush>
                      @if (!m.v.inventory.length) {
                        <ui-empty title="No damage items read yet">The inventory appears once the adjuster's report is read.</ui-empty>
                      } @else {
                        <ui-inventory-table [items]="m.v.inventory" [claimId]="m.claim.id" [canAct]="m.canAct" />
                      }
                    </section>
                  }
                  @case ("reserve") {
                    <div class="max-w-2xl">
                      <ui-reserve-card [r]="m.v.reserve" />
                    </div>
                  }
                  @case ("findings") {
                    <ui-all-findings [findings]="m.v.findings" [claimId]="m.claim.id" [canAct]="m.canAct" />
                  }
                }
              </div>
            }
          </ng-container>
        }
        <ng-container slot="bar">
          <ui-stage-bar
            [claimId]="m.claim.id"
            stage="adjuster"
            [status]="m.v.stage.status"
            [completedAt]="m.v.stage.completed_at"
            [note]="m.v.stage.note"
            [locked]="m.claim.locked"
            [progress]="m.progress"
          >
            @if (!(m.progress && m.progress.total > 0)) {
              <span slot="hint" [class]="m.hint.cls">{{ m.hint.text }}</span>
            }
          </ui-stage-bar>
        </ng-container>
      </ui-stage-screen>
      <ui-reason-modal
        [open]="!!ask()"
        [title]="ask()?.decision === 'rejected' ? 'Reject this item' : 'Needs evidence'"
        [description]="askText()"
        [confirmLabel]="ask()?.decision === 'rejected' ? 'Reject' : 'Ask for evidence'"
        [confirmVariant]="ask()?.decision === 'rejected' ? 'danger' : 'primary'"
        [busy]="decide.isPending()"
        [error]="decide.error()"
        (close)="ask.set(null)"
        (confirm)="submit($event.reason)"
      />
    } @else {
      <ui-error-box [error]="q.error()" />
    }
  `,
})
export class Adjuster {
  private readonly router = inject(Router);
  private readonly search = injectSearch();
  protected readonly claim = injectClaim();
  private readonly canStage = injectCanStage(() => "adjuster");
  protected readonly SECONDARY_SM = SECONDARY_SM;
  protected readonly money = money;
  protected readonly plural = plural;

  protected readonly tab = computed<TabKey>(() => {
    const t = new URLSearchParams(this.search()).get("tab") as TabKey;
    return TABS.includes(t) ? t : "reports";
  });
  protected readonly detailsOpen = signal(new URLSearchParams(this.search()).has("tab"));
  protected readonly ask = signal<Ask | null>(null);

  protected readonly q = injectQuery(() => {
    const id = this.claim().id;
    return { queryKey: ["claim", id, "adjuster"], queryFn: () => api.get<AdjusterViewT>(`/api/claims/${id}/adjuster`) };
  });
  private readonly reportsQ = injectAdjusterReports(() => this.claim().id);
  protected readonly decide = injectDecision(() => this.claim().id);

  protected setTab(t: TabKey) {
    void this.router.navigate([], { queryParams: t === "reports" ? {} : { tab: t }, replaceUrl: true });
  }
  protected openTab(t: TabKey) {
    this.setTab(t);
    this.detailsOpen.set(true);
    scrollToDetails();
  }
  protected openPhotos() {
    void this.router.navigateByUrl(`/claims/${this.claim().id}/photos`);
  }
  protected readonly askText = computed(() => {
    const a = this.ask();
    if (!a) return null;
    return a.decision === "rejected"
      ? `${a.label} will be recorded as rejected, with your reason, in the audit trail.`
      : `${a.label} stays on record as waiting for evidence. Say what is needed.`;
  });
  protected submit(reason: string) {
    const a = this.ask();
    if (!a) return;
    this.decide.mutate({ stage: "adjuster", subject: a.it.subject, decision: a.decision, rationale: reason }, { onSuccess: () => this.ask.set(null) });
  }

  /** Everything the page works out from the view (React computes these in the render body). Null while there is no view. */
  protected readonly m = computed(() => {
    const v = this.q.data();
    if (this.q.error() || !v) return null;
    const c = this.claim();
    const decide = this.decide;
    const canAct = this.canStage() && v.can_review && !c.locked;
    const undecided = v.inventory.filter((i) => !i.decision);
    const confirmed = v.inventory.filter((i) => i.decision?.decision === "confirmed").length;
    const openFindings = v.findings.filter((f) => isOpenFinding(f.status));
    const toCheck = v.fields.filter((f) => f.needs_review && f.review_status === "unreviewed");
    const matches = v.comparison.filter((x) => x.outcome === "match").length;
    const differ = v.comparison.filter((x) => x.outcome !== "match" && x.outcome !== "unavailable").length;
    const outside = v.reserve.comparisons.filter((x) => !x.within);
    const cited = new Set(v.inventory.flatMap((i) => i.photo_ids));
    const missingPhotos = new Set(v.inventory.flatMap((i) => i.photo_ids.filter((p) => !i.photo_ids_in_file.includes(p)))).size;
    const done = isDone(v.stage.status);

    // calm review (2 Dec 2026): each inventory item, each finding and each document's readings is one row, decided in
    // place; the server's count for the stage (the tracker and the sign-off bar read it too) is these rows. An item is
    // decided once someone confirms it, rejects it or asks for evidence (the user's choice: needs evidence is decided).
    const st = c.stages.find((s) => s.key === "adjuster");
    const invRows: ReviewRowVM[] = [...v.inventory]
      // pre-existing damage first: the ones a person must look at
      .sort((a, b) => Number(b.pre_existing) - Number(a.pre_existing))
      .map((it) => {
        const val = it.values;
        const label = itemLabel(it);
        return {
          key: it.subject,
          tone: it.pre_existing ? "warn" : "muted",
          name: label,
          full: label,
          reason: [val["location"], val["damage_type"], it.pre_existing && "Pre-existing noted"].filter(Boolean).join(" · ") || undefined,
          open: !it.decision,
          decision: it.decision
            ? { label: DECIDED[it.decision.decision] ?? titleCase(it.decision.decision), by: it.decision.by, at: it.decision.at, reason: it.decision.rationale }
            : undefined,
          own: {
            accept: () => decide.mutateAsync({ stage: "adjuster", subject: it.subject, decision: "confirmed", label }),
            acceptLabel: "Confirm",
            acceptedLabel: "Confirmed",
            reject: () => this.ask.set({ it, label, decision: "rejected" }),
            rejectLabel: "Reject…",
            more: [{ id: "evidence", label: "Needs evidence…", onSelect: () => this.ask.set({ it, label, decision: "needs_evidence" }) }],
            reopen: () => decide.mutate({ stage: "adjuster", subject: it.subject, decision: "clear" }),
            busy: decide.isPending() && decide.variables()?.subject === it.subject,
          },
          panel: { component: ItemProof, inputs: { it, claimId: c.id } },
        };
      });
    const findingGroups: ReviewGroupVM[] = grouped(v.findings.filter((f) => isOpenFinding(f.status) || byPerson(f))).map((g) => {
      // one family of photo signals (every row the same check) can be decided at once; the rest differ row by row
      const fam = new Set(g.items.map((f) => (f.code ?? "").split(".").slice(0, 2).join(".")));
      return { key: `fg-${g.key}`, label: g.label, shared: g.note, rows: g.items.map((f) => genericRow(f)), bulk: (g.key === "authenticity" || g.key === "photos") && fam.size === 1 };
    });
    const reads = readingsGroup(c.id, st, (docId) => {
      // the report's fields can be checked here; a document with line or photo readings is checked in the document
      const kinds = Object.keys(st?.readings?.find((r) => r.document_id === docId)?.kinds ?? {});
      return docId === v.report?.id && toCheck.length && kinds.every((k) => k === "extraction")
        ? { component: ReadingsPanel, inputs: { fields: toCheck, claimId: c.id, canReview: canAct, docId } }
        : undefined;
    });
    const groups: ReviewGroupVM[] = [
      { key: "inventory", label: "Damage items to confirm", shared: "Each item from the adjuster's report. Confirm it, reject it, or ask for evidence.", rows: invRows },
      ...findingGroups,
      ...(reads ? [reads] : []),
    ].filter((g) => g.rows.length);
    const progress = stageProgress(c.stages, "adjuster");
    const openRows = groups.reduce((n, g) => n + g.rows.filter((r) => r.open).length, 0);
    const readN = (st?.readings ?? []).reduce((n, r) => n + r.n, 0);
    const findN = Math.max(0, (progress ? progress.open : openRows) - readN - undecided.length);

    const open = [
      undecided.length > 0 && `${plural(undecided.length, "item")} to decide`,
      findN > 0 && `${plural(findN, "finding")} to decide`,
      readN > 0 && `${plural(readN, "reading")} to check`,
    ].filter(Boolean) as string[];
    const lead = !v.report
      ? "No adjuster report on this claim yet. When one is uploaded and read, its summary, inventory and the FNOL comparison appear here."
      : [
          `${plural(v.inventory.length, "damage item")} read from the report${differ ? `, and it differs from the FNOL on ${plural(differ, "point")}` : v.comparison.length ? ", in line with the FNOL" : ""}.`,
          open.length ? `${andList(open)}.` : done ? "Every item is decided." : "Every item is decided. Ready to sign off.",
        ].join(" ");

    const f = {
      itemsSub: undecided.length ? `${undecided.length} to decide` : v.inventory.length ? "All decided" : "No items read",
      fnolSub: differ ? `${plural(differ, "point differs", "points differ")}` : v.comparison.length ? "They agree" : "Nothing to compare yet",
      reserveSub: !v.reserve.comparisons.length
        ? "Nothing to compare with yet"
        : outside.length
          ? `Outside the ±${v.reserve.band_pct}% band vs ${outside[0].label}`
          : `Within ±${v.reserve.band_pct}% of ${andList(v.reserve.comparisons.map((x) => x.label))}`,
      photosSub: missingPhotos ? `${plural(missingPhotos, "cited photo")} not in the file` : cited.size ? "Every cited photo is in the file" : "None cited by the report",
    };
    const hint = {
      cls: undecided.length || openFindings.length ? "text-warn" : "text-fg-2",
      text:
        undecided.length || openFindings.length
          ? [undecided.length && `${plural(undecided.length, "item")} to decide`, openFindings.length && `${plural(openFindings.length, "finding")} open`].filter(Boolean).join(" · ")
          : "All items decided. Decisions save as you go.",
    };
    const tabs = [
      { key: "reports", label: "Reports", count: this.reportsQ.data()?.reports.length || undefined },
      { key: "report", label: "Report fields" },
      { key: "inventory", label: "Inventory", count: v.inventory.length || undefined },
      { key: "reserve", label: "Reserve" },
      { key: "findings", label: "Findings", count: v.findings.length || undefined },
    ];
    return {
      v,
      claim: c,
      report: !!v.report,
      canAct,
      confirmed,
      matches,
      groups,
      progress,
      // with no report, the workflow card is the one thing to do (it is not a decision, so the server does not count it)
      needsCount: !v.report ? 1 : openRows,
      lead,
      f,
      hint,
      tabs,
      done,
      quick: quickOn(c.stages),
    };
  });
}
