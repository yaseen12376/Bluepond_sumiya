import { Component, computed, effect, inject, input, untracked } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { LucideRotateCcw } from "@lucide/angular";
import { Auth } from "../core/auth";
import { injectLinkTree, injectSearch } from "../core/router";
import { dateTime, money } from "../lib/format";
import { injectLeadership, injectLeadershipReports } from "../queries/leadership";
import { ByAdjuster, CycleTime, ReviewMix, Trend } from "../components/leadership/Breakdowns";
import { ByCategory, LeakageHero } from "../components/leadership/Leakage";
import { Amount, Figure, Figures } from "../ui/figures";
import { Skeleton } from "../ui/motion";
import { Slot } from "../ui/slot";
import { ErrorBox } from "../ui/states";
import { Card, PageHeader } from "../ui/surfaces";
import { Tabs, type TabDef } from "../ui/tabs";
import { AiTab, ProductivityTab, SettlementTab } from "./Reports";

/* frontend/src/pages/Leadership.tsx
 * Leadership Dashboard (PRD v2.1 §3.3, §4). Only users with `portfolio.view`; everyone else goes to the Workbench.
 * Exception-led: what needs attention first, then leakage identified vs addressed. Every figure opens a filtered Workbench.
 * The settlement register, AI quality and productivity views of the old Reports page are tabs here. */

const TABS = ["overview", "settlement", "ai", "productivity"] as const;
type TabKey = (typeof TABS)[number];

/** React's local `Stat`: a label, a number and a line under it. <ui-lead-stat label="…" [value]="n" sub="…" /> */
@Component({
  selector: "ui-lead-stat",
  host: { class: "block" },
  template: `
    <dt class="text-[12.5px] font-medium text-fg-2">{{ label() }}</dt>
    <dd class="num mt-1.5 text-[26px] leading-none font-semibold text-fg">{{ value() ?? "—" }}</dd>
    <dd class="mt-1 text-[11.5px] text-fg-3">{{ sub() }}</dd>
  `,
})
export class LeadStat {
  readonly label = input.required<string>();
  readonly value = input.required<number | null>();
  readonly sub = input.required<string>();
}

@Component({
  selector: "app-leadership",
  imports: [
    RouterLink,
    PageHeader,
    Slot,
    Figures,
    Figure,
    Amount,
    Tabs,
    Card,
    Skeleton,
    ErrorBox,
    LeakageHero,
    ByCategory,
    ReviewMix,
    Trend,
    ByAdjuster,
    CycleTime,
    LeadStat,
    SettlementTab,
    AiTab,
    ProductivityTab,
    LucideRotateCcw,
  ],
  host: { class: "contents" },
  template: `
    @if (auth.can("portfolio.view")) {
      @if (q.isPending()) {
        <div class="space-y-5">
          <ui-page-header title="Leadership Dashboard" sub="Loading the portfolio" />
          <div uiSkeleton class="h-[92px] rounded-xl"></div>
          <div uiSkeleton class="h-64 rounded-[14px]"></div>
        </div>
      } @else if (q.data(); as d) {
        @let k = d.kpis;
        <div class="space-y-5">
          <ui-page-header title="Leadership Dashboard">
            <ng-container slot="sub">Portfolio view · {{ d.currencies.join(", ") }} · as of {{ dateTime(d.as_of) }} UTC · Business Income is not included</ng-container>
          </ui-page-header>
          <div uiFigures>
            <button
              uiFigure
              [i]="0"
              label="Open claims"
              [value]="k.claims.open"
              [sub]="k.claims.closed + ' closed · ' + money(k.open_exposure.amount) + ' reported'"
              (click)="go(k.claims.drill)"
              title="Open all open claims in the Workbench"
            ></button>
            <button
              uiFigure
              [i]="1"
              label="Needs review"
              [value]="k.needs_review.value"
              [sub]="k.needs_review.overdue ? k.needs_review.overdue + ' past the ' + d.cycle.review_sla_days + '-day turnaround' : 'None overdue'"
              (click)="go(k.needs_review.drill)"
            ></button>
            <button
              uiFigure
              [i]="2"
              label="Ineligible / Hold"
              [value]="k.ineligible_hold.value"
              sub="Rule candidates and authorised holds"
              (click)="go(k.ineligible_hold.drill)"
            ></button>
            <button
              uiFigure
              [i]="3"
              label="Processing issues"
              [value]="k.processing_issues.value"
              sub="Technical failures, not coverage decisions"
              (click)="go(k.processing_issues.drill)"
            ></button>
          </div>
          <div uiTabs [tabs]="tabs()" [value]="tab()" (valueChange)="setTab($any($event))" variant="underline"></div>
          @for (t of [tab()]; track t) {
            <div class="anim-fade space-y-5">
              @if (t === "overview") {
                <ui-leakage-hero [d]="d" />
                <div class="grid gap-5 lg:grid-cols-2">
                  <ui-by-category [rows]="d.by_category" />
                  <div class="space-y-5">
                    <ui-review-mix [rows]="d.review_mix" />
                    <ui-trend [rows]="d.trend" />
                  </div>
                </div>
                <ui-by-adjuster [rows]="d.by_adjuster" />
                <div class="grid gap-5 lg:grid-cols-2">
                  <ui-cycle-time [c]="d.cycle" />
                  <section uiCard title="Cycle and rework" subtitle="How long claims take, and how often work is reopened">
                    <dl class="grid grid-cols-2 gap-4">
                      <ui-lead-stat label="Median days to close" [value]="d.cycle.median_days_to_close" [sub]="d.cycle.closed_claims + ' closed claims'" />
                      <ui-lead-stat label="Median age of open claims" [value]="d.cycle.median_open_age_days" sub="days" />
                    </dl>
                    <a
                      [routerLink]="link(d.reopen.drill)"
                      class="mt-4 flex items-center justify-between gap-3 rounded-lg bg-surface-2 px-3 py-2.5 text-[13px] hover:bg-surface-3"
                    >
                      <span class="inline-flex items-center gap-2 text-fg-2">
                        <svg lucideRotateCcw class="size-4 text-fg-3" aria-hidden="true"></svg> Reopened claims
                      </span>
                      <!-- the count and its rate touch, as in React's JSX (a line break there would be a space here) -->
                      <span class="num font-semibold text-fg">
                        {{ d.reopen.claims }}@if (d.reopen.rate != null) {<span class="ml-1.5 text-[11.5px] font-normal text-fg-3">{{ (d.reopen.rate * 100).toFixed(0) }}% of claims</span>}
                      </span>
                    </a>
                  </section>
                </div>
              } @else if (rep.data(); as r) {
                @if (t === "settlement") {
                  <div uiFigures [cols]="3">
                    <div uiFigure label="Recommended"><span slot="value" uiAmount [value]="money(r.settlement.totals.recommended, true)"></span></div>
                    <div uiFigure label="Approved"><span slot="value" uiAmount [value]="money(r.settlement.totals.approved, true)"></span></div>
                    <div uiFigure label="Paid, confirmed"><span slot="value" uiAmount [value]="money(r.settlement.totals.paid, true)"></span></div>
                  </div>
                  <ui-settlement-tab [d]="r" />
                }
                @if (t === "ai") {
                  <ui-ai-tab [d]="r" />
                }
                @if (t === "productivity") {
                  <ui-productivity-tab [d]="r" />
                }
              } @else if (rep.isPending()) {
                <div uiSkeleton class="h-64 rounded-[14px]"></div>
              } @else {
                <ui-error-box [error]="rep.error()" />
              }
            </div>
          }
        </div>
      } @else {
        <ui-error-box [error]="q.error()" />
      }
    }
  `,
})
export class Leadership {
  protected readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly search = injectSearch();
  protected readonly link = injectLinkTree();
  protected readonly money = money;
  protected readonly dateTime = dateTime;
  protected readonly tab = computed<TabKey>(() => {
    const raw = new URLSearchParams(this.search()).get("tab");
    return TABS.find((k) => k === raw) ?? "overview";
  });
  protected readonly q = injectLeadership();
  protected readonly rep = injectLeadershipReports(() => this.tab() !== "overview");
  protected readonly tabs = computed<TabDef<TabKey>[]>(() => {
    const r = this.rep.data();
    return [
      { key: "overview", label: "Overview" },
      { key: "settlement", label: "Settlements", count: r?.settlement.rows.length },
      { key: "ai", label: "AI quality", count: r?.ai.waiting, tone: r?.ai.waiting ? "amber" : undefined },
      { key: "productivity", label: "Productivity" },
    ];
  });

  constructor() {
    // React: <Navigate to="/workbench" replace />
    effect(() => {
      if (!this.auth.can("portfolio.view")) untracked(() => void this.router.navigateByUrl("/workbench", { replaceUrl: true }));
    });
  }

  protected setTab(k: TabKey) {
    void this.router.navigate([], { queryParams: { tab: k === "overview" ? null : k }, queryParamsHandling: "merge", replaceUrl: true });
  }

  protected go(url: string) {
    void this.router.navigateByUrl(url);
  }
}
