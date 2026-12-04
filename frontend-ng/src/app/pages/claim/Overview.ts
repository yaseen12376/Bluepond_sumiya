import { Component, computed, input, signal } from "@angular/core";
import { RouterLink } from "@angular/router";
import { injectQuery } from "@tanstack/angular-query";
import {
  LucideArrowRight,
  LucideCircleCheck,
  LucideClipboardList,
  LucideCpu,
  LucideFileText,
  LucideListChecks,
  LucideMail,
  LucideMilestone,
  LucidePhone,
  LucideRotateCcwClock,
  LucideUser,
} from "@lucide/angular";
import { ProofChip } from "../../components/Evidence";
import { injectInsights, injectInsightSummary, InsightList, BottomLine, topCards } from "../../components/insights";
import { quickOn } from "../../components/reviewlist/model";
import { JobsList } from "../../components/jobs";
import { LossType } from "../../components/ClaimTable";
import { isWaiting } from "../../components/StageTracker";
import { countedBoxes, SEV_COLOR, shownGroup, worstSeverity } from "../../components/PhotoViewer";
import { injectDocs, injectPhotos } from "../../hooks";
import { api } from "../../lib/api";
import { DOC_TYPES, OUTPUT_LABEL } from "../../lib/docTypes";
import { ACTION_VERB, ago, date, dateTime, money, titleCase } from "../../lib/format";
import { stageLabel, stageRoute } from "../../lib/stages";
import type { AuditT, BriefFigureT, BriefT, ClaimDetail, DocT, PhotoT } from "../../lib/types";
import { cx } from "../../ui/cx";
import { UI } from "../../ui/index";
import { injectClaim, injectShowAllInsights } from "./claim-context";

/* frontend/src/pages/claim/Overview.tsx
 *
 * The Brief: what the claim page opens on. Answer first, proof on demand: the Bottom line, the few items that need a
 * decision (each with its proof), four key figures, the damage photos, and everything else folded away. */

const TYPE_LABEL: Record<string, string> = Object.fromEntries(DOC_TYPES);
const SEV_RANK: Record<string, number> = { severe: 3, moderate: 2, minor: 1 };
export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
/** Whole dollars when the cents are zero; the proof panel shows the exact amount. */
export const amount = (a: string) => money(a, !a.endsWith(".00"));

/** A photo that shows damage, as the Photos tab groups it: the AI's group, then what a reviewer decided. */
const isDamage = (p: PhotoT) => shownGroup(p) === "damage";
const photoRank = (p: PhotoT) => (SEV_RANK[worstSeverity(p) ?? ""] ?? 0) * 100 + countedBoxes(p).length;

/** AI results waiting for a person, by stage and kind. Host: display: contents. */
@Component({
  selector: "ui-review-queue",
  imports: [RouterLink, LucideCircleCheck],
  host: { class: "contents" },
  template: `
    @if (!rows().length) {
      <p class="flex items-center gap-2 text-[13px] text-fg-3">
        <svg lucideCircleCheck class="size-4 text-ok" aria-hidden="true"></svg> {{ q.isPending() ? "Checking…" : "None. Every AI result has been reviewed." }}
      </p>
    } @else {
      <ul class="-mx-2 space-y-0.5">
        @for (r of rows(); track r.stage + ":" + r.type) {
          <li>
            <a [routerLink]="link(r)" class="flex items-center gap-3 rounded-md px-2 py-1.5 text-[13px] hover:bg-surface-3">
              <span class="min-w-0 flex-1">
                <span class="text-fg">{{ label(r.type) }}</span>
                <span class="text-fg-3"> · {{ stageLabel(r.stage) }}</span>
              </span>
              <span class="font-medium text-warn tabular">{{ r.count }}</span>
            </a>
          </li>
        }
      </ul>
    }
  `,
})
export class ReviewQueue {
  readonly claimId = input.required<string>();
  protected readonly stageLabel = stageLabel;
  protected readonly q = injectQuery(() => {
    const id = this.claimId();
    return {
      queryKey: ["claim", id, "review-queue"],
      queryFn: () => api.get<{ stage: string; type: string; count: number }[]>(`/api/claims/${id}/review-queue`),
    };
  });
  protected readonly rows = computed(() => (this.q.data() ?? []).filter((r) => r.count > 0));
  protected link(r: { stage: string; type: string }) {
    return `/claims/${this.claimId()}/${r.stage === "adjuster" && r.type === "image_observation" ? "photos" : stageRoute(r.stage)}`;
  }
  protected label(type: string) {
    return titleCase(OUTPUT_LABEL[type] ?? type);
  }
}

@Component({
  selector: "ui-brief-checks",
  imports: [RouterLink, ReviewQueue, LucideCircleCheck],
  host: { class: "grid gap-5 md:grid-cols-2" },
  template: `
    <div>
      <h3 class="mb-1.5 text-[12px] font-medium text-fg-3">Open exceptions, by stage</h3>
      @if (open().length) {
        <ul class="-mx-2 space-y-0.5">
          @for (o of open(); track o[0]) {
            <li>
              <a [routerLink]="'/claims/' + c().id + '/' + stageRoute(o[0])" class="flex items-center justify-between gap-3 rounded-md px-2 py-1.5 text-[13px] hover:bg-surface-3">
                <span class="text-fg">{{ stageLabel(o[0]) }}</span>
                <span class="font-medium text-fg-2 tabular">{{ o[1] }}</span>
              </a>
            </li>
          }
        </ul>
      } @else {
        <p class="flex items-center gap-2 text-[13px] text-fg-3">
          <svg lucideCircleCheck class="size-4 text-ok" aria-hidden="true"></svg> None open.
        </p>
      }
      @if (brief(); as b) {
        @if (b.findings.closed > 0) {
          <p class="mt-2 text-[12px] text-fg-3">{{ plural(b.findings.closed, "exception") }} closed by a reviewer or resolved.</p>
        }
      }
    </div>
    <div>
      <h3 class="mb-1.5 text-[12px] font-medium text-fg-3">AI results waiting for a person</h3>
      <ui-review-queue [claimId]="c().id" />
      @if (brief(); as b) {
        @if (b.ai.reviewed > 0) {<p class="mt-2 text-[12px] text-fg-3">{{ plural(b.ai.reviewed, "AI result") }} reviewed so far.</p>}
      }
    </div>
  `,
})
export class Checks {
  readonly c = input.required<ClaimDetail>();
  readonly brief = input<BriefT>();
  protected readonly plural = plural;
  protected readonly stageLabel = stageLabel;
  protected readonly stageRoute = stageRoute;
  protected readonly open = computed(() =>
    Object.entries(this.brief()?.findings.open_by_stage ?? {}).sort(
      (a, b) => (this.c().stages.find((s) => s.key === a[0])?.seq ?? 0) - (this.c().stages.find((s) => s.key === b[0])?.seq ?? 0),
    ),
  );
}

@Component({
  selector: "ui-brief-documents",
  imports: [UI, RouterLink, LucideArrowRight],
  host: { class: "contents" },
  template: `
    @if (!brief()) {
      <div uiSkeleton class="h-24"></div>
    } @else if (!brief()!.documents.total) {
      <p class="text-[13px] text-fg-3">No documents yet.</p>
    } @else {
      <ul class="grid gap-x-8 sm:grid-cols-2">
        @for (t of brief()!.documents.by_type; track t.type) {
          <li class="flex items-baseline justify-between gap-3 border-b border-line py-1.5 text-[13px]">
            <span class="text-fg-2">{{ t.label }}</span>
            <span class="font-medium text-fg tabular">{{ t.count }}</span>
          </li>
        }
      </ul>
      <a [routerLink]="['/claims', c().id, 'documents']" class="link mt-3 inline-flex items-center gap-1 text-[13px]">
        Open documents <svg lucideArrowRight class="size-3.5" aria-hidden="true"></svg>
      </a>
    }
  `,
})
export class BriefDocuments {
  readonly c = input.required<ClaimDetail>();
  readonly brief = input<BriefT>();
}

@Component({
  selector: "ui-brief-stages",
  imports: [UI, RouterLink],
  host: { class: "-mx-1 block overflow-x-auto" },
  template: `
    <table class="tbl tbl-hover">
      <thead>
        <tr>
          <th>Stage</th>
          <th>Status</th>
          <th class="text-right">Open</th>
          <th>Started</th>
          <th>Signed off</th>
        </tr>
      </thead>
      <tbody>
        @for (s of c().stages; track s.key) {
          <tr>
            <td>
              <a [routerLink]="'/claims/' + c().id + '/' + stageRoute(s.key)" class="font-medium text-fg hover:text-accent hover:underline">{{ s.seq }}. {{ stageLabel(s.key) }}</a>
              @if (s.note) {
                <div class="max-w-[340px] truncate text-xs text-fg-3" [attr.title]="s.note">{{ s.note }}</div>
              }
            </td>
            <td>
              @if (isWaiting(s)) {
                <span uiPill tone="slate" dot>Waiting</span>
              } @else {
                <span uiPill [status]="s.status" dot></span>
              }
            </td>
            <td class="text-right tabular">
              @if (s.open_items) {
                <span [class]="cx('font-medium', s.blocker ? 'text-danger' : 'text-warn')">{{ s.open_items }}</span>
              } @else {
                <span class="text-fg-3">0</span>
              }
            </td>
            <td class="text-xs whitespace-nowrap text-fg-3">{{ s.started_at ? dateTime(s.started_at) : "—" }}</td>
            <td class="text-xs whitespace-nowrap text-fg-3">
              {{ s.completed_at ? dateTime(s.completed_at) + (s.completed_by ? " · " + s.completed_by : "") : "—" }}
            </td>
          </tr>
        }
      </tbody>
    </table>
  `,
})
export class BriefStages {
  readonly c = input.required<ClaimDetail>();
  protected readonly cx = cx;
  protected readonly isWaiting = isWaiting;
  protected readonly stageLabel = stageLabel;
  protected readonly stageRoute = stageRoute;
  protected readonly dateTime = dateTime;
}

@Component({
  selector: "ui-brief-details",
  imports: [LossType, LucideUser, LucidePhone, LucideMail],
  host: { class: "block space-y-4" },
  template: `
    <dl class="grid gap-x-8 sm:grid-cols-2">
      @for (r of rows(); track r.k) {
        <div class="flex items-start justify-between gap-4 border-b border-line py-2 text-[13px]">
          <dt class="shrink-0 text-fg-3">{{ r.k }}</dt>
          <dd class="min-w-0 text-right font-medium text-fg">
            @if (r.k === "Loss type") {<ui-loss-type [value]="c().loss_type" />} @else { {{ r.v }} }
          </dd>
        </div>
      }
    </dl>
    @if (c().description) {
      <blockquote class="rounded-lg bg-surface-2 px-4 py-3 text-[13px] leading-relaxed text-fg-2 ring-1 ring-line ring-inset">{{ c().description }}</blockquote>
    }
    <div>
      <h3 class="mb-1.5 text-[12px] font-medium text-fg-3">Contact</h3>
      @if (contact(); as ct) {
        <ul class="flex flex-wrap gap-x-6 gap-y-1.5 text-[13px]">
          @if (ct.name) {
            <li class="flex items-center gap-2 text-fg"><svg lucideUser class="size-4 text-fg-3" aria-hidden="true"></svg> {{ ct.name }}</li>
          }
          @if (ct.phone) {
            <li class="flex items-center gap-2">
              <svg lucidePhone class="size-4 text-fg-3" aria-hidden="true"></svg>
              <a class="link" [href]="'tel:' + ct.phone">{{ ct.phone }}</a>
            </li>
          }
          @if (ct.email) {
            <li class="flex min-w-0 items-center gap-2">
              <svg lucideMail class="size-4 shrink-0 text-fg-3" aria-hidden="true"></svg>
              <a class="link truncate" [href]="'mailto:' + ct.email">{{ ct.email }}</a>
            </li>
          }
        </ul>
      } @else {
        <p class="text-[13px] text-fg-3">No contact recorded. The FNOL extraction fills this in when it finds one.</p>
      }
    </div>
  `,
})
export class BriefDetails {
  readonly c = input.required<ClaimDetail>();
  protected readonly contact = computed(() => {
    const c = this.c().contact;
    return c && (c.name || c.phone || c.email) ? c : null;
  });
  protected readonly rows = computed(() => {
    const c = this.c();
    return [
      { k: "Policy number", v: c.policy_number ?? "—" },
      { k: "Carrier", v: c.carrier ?? "—" },
      { k: "Property type", v: c.property_type ?? "—" },
      { k: "Loss type", v: "" },
      { k: "Cause of loss", v: c.cause_of_loss ?? "—" },
      { k: "Date of loss", v: date(c.loss_date) },
      { k: "Reported", v: date(c.reported_date) },
      { k: "Property", v: c.property_address ?? "—" },
    ];
  });
}

@Component({
  selector: "ui-brief-activity",
  imports: [LucideCpu, LucideUser],
  host: { class: "contents" },
  template: `
    @if (!items().length) {
      <p class="text-[13px] text-fg-3">No activity yet.</p>
    } @else {
      <ol class="relative space-y-3.5">
        <span aria-hidden="true" class="absolute top-2 bottom-2 left-[13px] w-px bg-line"></span>
        @for (a of list(); track a.id) {
          <li class="relative flex gap-3">
            <span [class]="dotCls(a)">
              @if (!a.actor) {<svg lucideCpu class="size-3.5" aria-hidden="true"></svg>} @else {<svg lucideUser class="size-3.5" aria-hidden="true"></svg>}
            </span>
            <div class="min-w-0 flex-1 text-[13px]">
              <p class="text-fg-2">
                <b class="font-medium text-fg">{{ a.actor ?? "Local AI" }}</b>
                @if (a.role) {<span class="text-xs text-fg-3"> · {{ titleCase(a.role) }}</span>}
                {{ verb(a) }}
                @if (a.entity === "stage" && a.entity_id) {
                  <b class="font-medium text-fg">{{ stageLabel(a.entity_id) }}</b>
                } @else if (a.entity === "document" && a.entity_id) {
                  <b class="font-medium text-fg">{{ docName(a) }}</b>{{ change(a) }}
                }
              </p>
              @if (a.reason) {<p class="mt-0.5 border-l-2 border-line pl-2 text-xs text-fg-3 italic">“{{ a.reason }}”</p>}
              <time class="mt-0.5 block text-xs text-fg-3" [attr.title]="dateTime(a.at)">{{ ago(a.at) }}</time>
            </div>
          </li>
        }
      </ol>
      @if (items().length > 8) {
        <button type="button" (click)="all.set(!all())" class="link mt-3 text-[13px]">{{ all() ? "Show recent only" : "Show all " + items().length + " events" }}</button>
      }
    }
  `,
})
export class Activity {
  readonly items = input.required<AuditT[]>();
  readonly claimId = input.required<string>();
  private readonly docs = injectDocs(() => this.claimId());
  protected readonly all = signal(false);
  protected readonly titleCase = titleCase;
  protected readonly stageLabel = stageLabel;
  protected readonly dateTime = dateTime;
  protected readonly ago = ago;
  protected readonly list = computed(() =>
    [...this.items()].sort((a, b) => b.id - a.id).slice(0, this.all() ? undefined : 8),
  );
  protected dotCls(a: AuditT) {
    const override = a.action === "stage.override_completed" || a.after?.override === "super_admin";
    return cx(
      "relative mt-0.5 grid size-7 shrink-0 place-items-center rounded-full ring-4 ring-surface",
      override ? "bg-warn-soft text-warn" : !a.actor ? "bg-accent-soft text-accent" : "bg-surface-3 text-fg-2",
    );
  }
  protected verb(a: AuditT) {
    return ACTION_VERB[a.action] ?? titleCase(a.action.replace(".", " "));
  }
  protected docName(a: AuditT) {
    return (a.after?.filename as string | undefined) ?? this.docs.data()?.find((d: DocT) => d.id === a.entity_id)?.filename ?? a.entity_id;
  }
  protected change(a: AuditT) {
    return a.action === "document.type_corrected"
      ? ` (${TYPE_LABEL[String(a.before?.doc_type ?? "")] ?? "unclassified"} → ${TYPE_LABEL[String(a.after?.doc_type ?? "")] ?? a.after?.doc_type})`
      : "";
  }
}

/** The Brief (the claim page's first tab). */
@Component({
  selector: "app-overview",
  imports: [
    UI,
    RouterLink,
    BottomLine,
    InsightList,
    ProofChip,
    JobsList,
    Checks,
    BriefDocuments,
    BriefStages,
    BriefDetails,
    Activity,
    LucideArrowRight,
    LucideCircleCheck,
    LucideClipboardList,
    LucideCpu,
    LucideFileText,
    LucideListChecks,
    LucideMilestone,
    LucideRotateCcwClock,
  ],
  host: { class: "block space-y-5" },
  template: `
    @if (brief.isError()) {
      <ui-error-box [error]="brief.error()" />
    } @else if (figures(); as fs) {
      <div uiFigures>
        @for (f of fs; track f.key; let i = $index) {
          <div uiFigure [i]="i + 1" [id]="f.key === 'open' ? c().id + '-brief-open' : undefined" [label]="f.label" [attr.title]="f.note || null" [value]="f.key === 'open' ? (f.value ?? 0) : null">
            <!-- one level of blocks, one element per branch: Angular projects a block into a slot only then -->
            @if (f.key !== "open" && f.amount) {
              <span slot="value" uiAmount [value]="money(f.amount, true)"></span>
            } @else if (f.key !== "open") {
              <span slot="value" class="text-fg-3">—</span>
            }
            @if (f.key === "settlement" && f.amount) {
              <a slot="action" [routerLink]="['/claims', c().id, 'settlement']" class="link shrink-0 text-[11.5px]">Open</a>
            } @else {
              <ui-proof-chip slot="action" [refs]="f.refs" [title]="f.label" [value]="f.amount ? money(f.amount, true) : null" [detail]="f.note" />
            }
            <span slot="sub" [class]="cx('line-clamp-2', f.key === 'open' && f.blocking ? 'text-danger' : undefined)">{{ subOf(f) }}</span>
          </div>
        }
      </div>
    } @else {
      <div uiSkeleton class="h-[106px] rounded-xl"></div>
    }
    <div class="grid gap-5 *:min-w-0 xl:grid-cols-[minmax(0,1fr)_360px]">
      <div class="space-y-5">
        @if (!summary.isError()) {<ui-bottom-line [summary]="summary.data()" />}
        @if (insights.isError()) {
          <ui-error-box [error]="insights.error()" />
        } @else if (insights.data(); as cards) {
          @let shown = top(cards);
          <section aria-labelledby="needs" class="space-y-3">
            <header class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 px-1 pt-1">
              <div class="flex min-w-0 flex-wrap items-baseline gap-x-2.5 gap-y-1">
                <h2 id="needs" class="text-[15px] font-semibold tracking-[-0.01em] text-fg">Needs your decision</h2>
                @if (cards.length > 0) {
                  <span class="text-[13px] text-fg-3">
                    {{ shown.length < cards.length ? "The " + shown.length + " most important of " + cards.length + " open groups" : plural(cards.length, "open group") + ", most important first" }}
                  </span>
                }
              </div>
              @if (cards.length > shown.length) {
                <button type="button" (click)="showAll()" class="link text-[13px]">See all {{ cards.length }}</button>
              }
            </header>
            @if (shown.length) {
              <ui-insight-list [claimId]="c().id" [cards]="shown" [locked]="c().locked" [quick]="quick()" />
            } @else {
              <p class="reveal flex items-center gap-2 rounded-xl bg-surface px-4 py-3 text-[13.5px] text-fg-2 shadow-[var(--shadow-card)]">
                <svg lucideCircleCheck class="size-4 shrink-0 text-ok" aria-hidden="true"></svg> No open findings or photo observations need a decision.
              </p>
            }
          </section>
        } @else {
          <div uiSkeleton class="h-80 rounded-xl"></div>
        }
      </div>
      <aside class="space-y-5" aria-label="Potential leakage and damage photos">
        @if (leakRows().length) {
          <div class="card reveal px-4 py-3.5" style="--i: 5">
            <div class="text-[12.5px] font-medium text-fg-2">Potential leakage</div>
            <dl class="mt-2 space-y-1 text-[13px]">
              @for (r of leakRows(); track r.label) {
                <div class="flex items-baseline justify-between gap-3">
                  <dt class="text-fg-2">{{ r.label }}</dt>
                  <dd class="text-right tabular">
                    @if (+r.review > 0) {
                      <span class="text-fg"><span class="num font-semibold">{{ amount(r.review) }}</span>&ngsp;<span class="text-fg-3">under review</span></span>
                    }
                    @if (+r.review > 0 && +r.confirmed > 0) {<span class="text-fg-3"> · </span>}
                    @if (+r.confirmed > 0) {
                      <span class="text-fg"><span class="num font-semibold">{{ amount(r.confirmed) }}</span>&ngsp;<span class="text-fg-3">confirmed</span></span>
                    }
                  </dd>
                </div>
              }
            </dl>
            <p class="mt-2 text-[11.5px] leading-snug text-fg-3">Not a saving until a reviewer confirms it. Invoices and the estimate are kept apart, never added up.</p>
          </div>
        }
        @if (!photos.data()) {
          <div uiSkeleton class="h-52 rounded-xl"></div>
        } @else {
          <section aria-labelledby="damage" class="card reveal" style="--i: 6">
            <header class="flex items-baseline justify-between gap-3 px-4 pt-3.5 pb-3">
              <h2 id="damage" class="text-[14px] font-semibold text-fg">Damage photos</h2>
              @if (photos.data()!.length > 0) {
                <a [routerLink]="['/claims', c().id, 'photos']" class="link inline-flex items-center gap-1 text-[12.5px]">
                  All {{ photos.data()!.length }} <svg lucideArrowRight class="size-3.5" aria-hidden="true"></svg>
                </a>
              }
            </header>
            @if (!photos.data()!.length) {
              <p class="px-4 pb-4 text-[13px] text-fg-3">No photos on this claim yet.</p>
            } @else if (!damage().length) {
              <p class="px-4 pb-4 text-[13px] text-fg-3">No damage seen in the {{ plural(photos.data()!.length, "photo") }}. They are kept as context.</p>
            } @else {
              <ul class="grid grid-cols-3 gap-1.5 px-4 md:grid-cols-6 xl:grid-cols-3">
                @for (p of damage().slice(0, 6); track p.document_id; let i = $index) {
                  <li class="reveal" [style.--i]="i + 7">
                    <a
                      [routerLink]="['/claims', c().id, 'photos']"
                      [queryParams]="{ photo: p.document_id }"
                      [attr.title]="label(p)"
                      class="group relative block aspect-square overflow-hidden rounded-[10px] bg-surface-3 shadow-[inset_0_0_0_1px_rgb(16_24_40/0.08)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                    >
                      <img
                        [src]="p.thumb"
                        [alt]="label(p)"
                        loading="lazy"
                        class="size-full object-cover transition-transform duration-500 ease-out-soft group-hover:scale-[1.06]"
                      />
                      @if (sev(p); as sv) {
                        <span aria-hidden="true" class="absolute top-1.5 left-1.5 size-2.5 rounded-full ring-2 ring-white/85" [style.background]="SEV_COLOR[sv]"></span>
                      }
                    </a>
                  </li>
                }
              </ul>
              <p class="px-4 pt-2.5 pb-3.5 text-[12px] text-fg-3">{{ damage().length }} of {{ plural(photos.data()!.length, "photo") }} show damage, worst first</p>
            }
          </section>
        }
      </aside>
    </div>
    <section aria-labelledby="else" class="card reveal" style="--i: 8">
      <h2 id="else" class="px-5 pt-4 pb-1 text-[15px] font-semibold text-fg sm:px-6">Everything else</h2>
      <div class="divide-y divide-line px-4 pb-2 sm:px-5">
        <section uiDisclosure plain title="Checks and exceptions" [summary]="checksText()">
          <svg slot="icon" lucideListChecks></svg>
          <ng-template uiLazy><ui-brief-checks [c]="c()" [brief]="brief.data()" /></ng-template>
        </section>
        <section uiDisclosure plain title="Documents" [summary]="docsText()">
          <svg slot="icon" lucideFileText></svg>
          <ng-template uiLazy><ui-brief-documents [c]="c()" [brief]="brief.data()" /></ng-template>
        </section>
        <section uiDisclosure plain title="Stages" [summary]="signed() + ' of ' + c().stages.length + ' signed off'">
          <svg slot="icon" lucideMilestone></svg>
          <ng-template uiLazy><ui-brief-stages [c]="c()" /></ng-template>
        </section>
        <section uiDisclosure plain title="Claim details" [summary]="detailsText()">
          <svg slot="icon" lucideClipboardList></svg>
          <ng-template uiLazy><ui-brief-details [c]="c()" /></ng-template>
        </section>
        <section uiDisclosure plain title="Activity" [summary]="activityText()">
          <svg slot="icon" lucideRotateCcwClock></svg>
          <ng-template uiLazy><ui-brief-activity [items]="c().activity" [claimId]="c().id" /></ng-template>
        </section>
        <section uiDisclosure plain title="Local AI processing" summary="The steps the local models ran on this claim">
          <svg slot="icon" lucideCpu></svg>
          <ng-template uiLazy><ui-jobs-list [claimId]="c().id" [limit]="8" /></ng-template>
        </section>
      </div>
    </section>
  `,
})
export class Overview {
  protected readonly c = injectClaim();
  protected readonly showAll = injectShowAllInsights();
  protected readonly brief = injectQuery(() => {
    const id = this.c().id;
    return { queryKey: ["claim", id, "brief"], queryFn: () => api.get<BriefT>(`/api/claims/${id}/brief`) };
  });
  protected readonly insights = injectInsights(() => this.c().id);
  protected readonly summary = injectInsightSummary(() => this.c().id);
  protected readonly photos = injectPhotos(() => this.c().id);

  protected readonly money = money;
  protected readonly amount = amount;
  protected readonly plural = plural;
  protected readonly cx = cx;
  protected readonly top = topCards;
  protected readonly SEV_COLOR = SEV_COLOR;
  protected readonly quick = computed(() => quickOn(this.c().stages));
  protected readonly figures = computed(() => this.brief.data()?.figures);
  private readonly openFigure = computed(() => this.figures()?.find((f) => f.key === "open"));

  protected subOf(f: BriefFigureT) {
    return f.key === "open" ? (f.value ? (f.blocking ? `${f.blocking} blocking` : "None blocking") : "Nothing open") : f.note;
  }

  /** Potential leakage is not a saving until a reviewer confirms it (PRD §7). Invoices and the estimate are shown apart:
   * the two can describe the same overcharge, so they are never added up. */
  protected readonly leakRows = computed(() => {
    const f = this.openFigure();
    if (!f) return [];
    return [
      { label: "Invoices", review: f.leakage_under_review ?? "0.00", confirmed: f.leakage_confirmed ?? "0.00" },
      { label: "Estimate", review: f.variance_under_review ?? "0.00", confirmed: f.variance_confirmed ?? "0.00" },
    ].filter((r) => Number(r.review) || Number(r.confirmed));
  });

  protected readonly damage = computed(() => (this.photos.data() ?? []).filter(isDamage).sort((a, b) => photoRank(b) - photoRank(a)));
  protected label(p: PhotoT) {
    return p.analysis?.area || p.analysis?.subject || p.filename;
  }
  protected sev(p: PhotoT) {
    return worstSeverity(p);
  }

  protected readonly signed = computed(() => this.c().stages.filter((s) => s.status === "completed" || s.status === "waived").length);
  protected readonly checksText = computed(() => {
    const f = this.brief.data()?.findings;
    const b = this.brief.data();
    return f && b
      ? [`${f.open} open`, f.blocking ? `${f.blocking} blocking` : null, `${f.closed} closed`, b.ai.waiting ? `${b.ai.waiting} AI results waiting` : null].filter(Boolean).join(" · ")
      : "Loading…";
  });
  protected readonly docsText = computed(() => {
    const b = this.brief.data();
    return b ? `${plural(b.documents.total, "document")}${b.documents.photos ? `, ${plural(b.documents.photos, "photo")}` : ""}` : "Loading…";
  });
  protected readonly detailsText = computed(() => {
    const c = this.c();
    return [c.policy_number && `Policy ${c.policy_number}`, c.carrier].filter(Boolean).join(" · ") || "Policy, property and contact";
  });
  protected readonly activityText = computed(() => {
    const c = this.c();
    const last = c.activity.reduce<AuditT | null>((m, a) => (!m || a.id > m.id ? a : m), null);
    return last ? `${plural(c.activity.length, "event")} · last ${ago(last.at)}` : "No activity yet";
  });
}
