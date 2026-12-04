/* frontend/src/pages/claim/Settlement.tsx
 * Settlement & Closure (PRD v2.1 §13, §14): the recommendation and how it is worked out, approvals, the settlement letter,
 * payment, closure and the open exceptions. Every action posts to the API and gets the whole settlement state back: the
 * browser never computes money; amounts are exact strings, only formatted here. */
import { Component, computed, effect, inject, input, output, signal, untracked } from "@angular/core";
import { RouterLink } from "@angular/router";
import { injectMutation, injectQuery, QueryClient } from "@tanstack/angular-query";
import {
  LucideBadgeCheck,
  LucideBanknote,
  LucideCalculator,
  LucideCircle,
  LucideCircleCheck,
  LucideCircleDot,
  LucideCircleX,
  LucideDynamicIcon,
  LucideFileArchive,
  LucideFileDown,
  LucideHourglass,
  LucideLoaderCircle,
  LucideLock,
  LucideLockOpen,
  LucideScale,
  LucideSend,
  LucideShieldCheck,
  LucideStamp,
  LucideUndo2,
  LucideUserRoundCheck,
  type LucideIconInput,
} from "@lucide/angular";
import { injectLinkTree } from "../../core/router";
import { toast } from "../../core/toast";
import { api, ApiError } from "../../lib/api";
import { date, dateTime, money, plural, todayIso } from "../../lib/format";
import { stageRoute, stageShort } from "../../lib/stages";
import type { ApprovalT, CalcStepT, ChecklistItemT, ExceptionT, PaymentT, SettlementViewT } from "../../lib/types";
import type { AuthorityLevelT, SettlementExtraT } from "../../lib/types/settlement";
import { injectRefreshClaim } from "../../hooks";
import { SourceButton } from "../../components/Evidence";
import { BridgeProof, BridgeTable, RowChip } from "../../components/finance";
import { StageScreen, NeedRow } from "../../components/StageScreen";
import { FindingHow, ReviewList } from "../../components/reviewlist/ReviewList";
import { findingRow, firstSentence, quickOn, readingsGroup, stageProgress, type RenderNode, type ReviewGroupVM, type WaitingVM } from "../../components/reviewlist/model";
import { btnClass, cx, type Tone, type Variant } from "../../ui/cx";
import { Amount } from "../../ui/figures";
import { Button } from "../../ui/button";
import { Disclosure } from "../../ui/disclosure";
import { Field } from "../../ui/field";
import { UI } from "../../ui/index";
import { Modal } from "../../ui/overlays";
import { Pill } from "../../ui/pill";
import { Slot } from "../../ui/slot";
import { ErrorBox } from "../../ui/states";
import { Card } from "../../ui/surfaces";
import { injectClaim } from "./claim-context";

/* ---------- shared ---------- */

/** The settlement view with the PRD v2.1 §14 additions (React casts to this where it needs them). */
export type V = SettlementViewT & SettlementExtraT;
export type Decision = { level: number; label: string; action: "approve" | "reject" | "request_info" };
export type PayStatus = "sent" | "confirmed" | "failed" | "cancelled";
type ActVars = { path: string; body?: unknown; ok: string };

/** Every action posts to the API and gets the whole settlement state back: the browser never computes money. */
function injectAct(claimId: () => string) {
  const qc = inject(QueryClient);
  const refresh = injectRefreshClaim(claimId);
  return injectMutation(() => ({
    mutationFn: (a: ActVars) => api.post<SettlementViewT>(`/api/claims/${claimId()}/${a.path}`, a.body ?? {}),
    onSuccess: (data: SettlementViewT, a: ActVars) => {
      qc.setQueryData(["claim", claimId(), "settlement"], data);
      refresh();
      toast(a.ok);
    },
  }));
}

/** An action's error: the server's list of problems, or the plain error box. <ui-problems [error]="act.error()" />
 * Host: a block (React's root div carries the parent's space-y margin). */
@Component({
  selector: "ui-problems",
  imports: [ErrorBox],
  host: { class: "block" },
  template: `
    @if (list().length) {
      <div class="rounded-lg bg-red-50 px-3.5 py-3 text-sm text-red-800 ring-1 ring-red-200">
        <div class="font-medium">{{ message() }}</div>
        <ul class="mt-1.5 list-disc space-y-0.5 pl-5 text-[13px]">
          @for (p of list(); track p) {
            <li>{{ p }}</li>
          }
        </ul>
      </div>
    } @else {
      <ui-error-box [error]="error()" />
    }
  `,
})
export class Problems {
  readonly error = input<unknown>();
  protected readonly list = computed(() => {
    const e = this.error();
    return e instanceof ApiError ? e.problems : [];
  });
  protected readonly message = computed(() => (this.error() as Error).message);
}

export const less = (v: string | null | undefined) => (v === null || v === undefined ? "—" : /^-?0*(\.0*)?$/.test(v) ? money("0", true) : `(${money(v, true)})`);

/** React's useAct also reads these. */
export const pendingOf = (v: V) => v.calculation?.approvals.find((a) => a.status === "pending");
export const isMine = (v: V) => {
  const p = pendingOf(v);
  return !!p && v.can.approve && (v.can.override || p.candidates.some((x) => x.id === v.me.id));
};

export type Next = "calculate" | "submit" | "decide" | "request" | "record" | "report" | "close";

/** What this person can move forward now, if anything (the same conditions as the buttons in the cards). */
export function nextStep(v: V): Next | null {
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

/* ---------- hero: where the claim stands ---------- */

/** <section uiSettleHero [v]="v"></section> */
@Component({
  selector: "section[uiSettleHero]",
  imports: [Amount, Pill, LucideCircleCheck, LucideLoaderCircle, LucideCircleDot, LucideCircle],
  host: { class: "card reveal overflow-hidden" },
  template: `
    <div class="grid gap-6 px-6 py-5 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.4fr)] lg:items-center">
      <div>
        <div class="text-[12.5px] font-medium text-fg-2">{{ headline() }}</div>
        <div class="mt-1.5 flex flex-wrap items-baseline gap-3">
          <span class="num text-[36px] leading-none font-semibold tracking-[-0.02em] text-fg">
            @if (result(); as r) {
              <span uiAmount [value]="money(r.net, true)"></span>
            } @else {
              —
            }
          </span>
          <!-- the steps on the right already show draft, submitted and approved; the pill only adds what they cannot -->
          @if (v().calculation; as calc) {
            @if (calc.stale || !["draft", "submitted", "approved"].includes(calc.status)) {
              <span uiPill [status]="calc.stale ? 'warning' : calc.status" dot>{{ calc.stale ? "Inputs changed" : calc.status_label }}</span>
            }
          }
        </div>
        @if (result(); as r) {
          <p class="mt-2 text-[13px] text-fg-2">RCV {{ money(r.gross, true) }} · ACV {{ money(r.acv, true) }} · deductible {{ money(r.deductible, true) }}</p>
        }
      </div>
      <ol class="flex items-start" aria-label="Where the settlement stands">
        @for (x of steps(); track x.key; let i = $index) {
          <li class="reveal relative flex flex-1 flex-col items-center text-center" [style.--i]="i">
            @if (i > 0) {
              <span aria-hidden="true" [class]="x.line"></span>
            }
            <span aria-hidden="true" class="relative z-10 grid size-[18px] place-items-center rounded-full bg-surface">
              @if (x.done) {
                <svg lucideCircleCheck class="size-[18px] text-ok"></svg>
              } @else if (x.busy) {
                <svg lucideLoaderCircle class="size-4 animate-spin text-accent"></svg>
              } @else if (x.current) {
                <svg lucideCircleDot class="size-[18px] text-accent"></svg>
              } @else {
                <svg lucideCircle class="size-[18px] text-line-2"></svg>
              }
            </span>
            <span [class]="x.cls"
              >{{ x.label }}<span class="sr-only">{{ x.sr }}</span></span
            >
          </li>
        }
      </ol>
    </div>
  `,
})
export class SettleHero {
  readonly v = input.required<V>();
  protected readonly money = money;
  protected readonly result = computed(() => {
    const calc = this.v().calculation;
    return calc && !calc.stale ? calc.result : this.v().live.result;
  });
  protected readonly headline = computed(() => {
    const calc = this.v().calculation;
    return calc ? (calc.status === "approved" ? "Approved net settlement" : "Recommended net settlement") : "Net settlement, live preview";
  });
  protected readonly steps = computed(() => {
    const v = this.v();
    const calc = v.calculation;
    const confirmed = v.payments.find((p) => p.status === "confirmed");
    const processing = v.payments.find((p) => p.status === "requested" || p.status === "sent");
    const raw = [
      { key: "calc", label: "Calculated", done: !!calc, busy: false },
      { key: "submitted", label: "Submitted", done: !!calc && calc.status !== "draft", busy: false },
      { key: "approved", label: "Approved", done: calc?.status === "approved", busy: false },
      { key: "paid", label: processing && !confirmed ? "Payment processing" : "Paid", done: !!confirmed, busy: !!processing && !confirmed },
      { key: "closed", label: "Closed", done: v.locked, busy: false },
    ];
    const at = raw.findIndex((x) => !x.done);
    return raw.map((x, i) => {
      const current = i === at;
      return {
        ...x,
        current,
        line: cx("absolute top-[9px] right-1/2 h-px w-full", i > 0 && raw[i - 1].done ? "bg-ok/60" : "bg-line-2"),
        cls: cx("mt-2 px-1 text-[12px] leading-tight", x.done ? "text-fg" : current || x.busy ? "font-medium text-accent" : "text-fg-3"),
        sr: x.done ? " (done)" : current ? " (next)" : "",
      };
    });
  });
}

/* ---------- derivation ---------- */

/** <li uiStepRow [s]="s" [claimId]="id" [i]="i"></li> */
@Component({
  selector: "li[uiStepRow]",
  imports: [RouterLink, SourceButton],
  host: { "[class]": "cls()", "[style.--i]": "i()" },
  template: `
    <span [class]="numCls()">{{ s().n }}</span>
    <div class="min-w-0">
      <div [class]="labelCls()">{{ s().label }}</div>
      <div class="mt-0.5 text-xs text-pretty text-fg-3">
        {{ s().basis }}
        @if (s().link) {
          {{ " · " }}<a [routerLink]="link('/claims/' + claimId() + '/' + s().link)" class="link">source stage</a>
        }
      </div>
    </div>
    <div class="text-right">
      <div [class]="amtCls()">{{ info() ? "—" : s().op === "-" ? less(s().amount) : money(s().amount, true) }}</div>
      @if (s().op === "-" && s().running) {
        <div class="num mt-0.5 text-[11px] text-fg-3">= {{ money(s().running, true) }}</div>
      }
    </div>
    <span class="text-right">
      @if (s().refs.length > 0) {
        <ui-source-button [refs]="s().refs" [title]="s().label" [value]="info() ? null : money(s().amount, true)" />
      }
    </span>
  `,
})
export class StepRow {
  readonly s = input.required<CalcStepT>();
  readonly claimId = input.required<string>();
  readonly i = input.required<number>();
  protected readonly link = injectLinkTree();
  protected readonly money = money;
  protected readonly less = less;
  protected readonly net = computed(() => this.s().op === "total");
  protected readonly sub = computed(() => this.s().op === "subtotal");
  protected readonly info = computed(() => this.s().op === "info");
  protected readonly cls = computed(() =>
    cx(
      "reveal grid grid-cols-[22px_minmax(0,1fr)_auto_44px] items-start gap-x-3 px-5 py-3",
      this.sub() && "bg-surface-2/70",
      this.net() && "border-t border-line-2 bg-surface-2 py-3.5",
    ),
  );
  protected readonly numCls = computed(() => cx("num pt-px text-[12px]", this.net() || this.sub() ? "font-semibold text-fg" : "text-fg-3"));
  protected readonly labelCls = computed(() =>
    cx("text-[13.5px]", this.net() || this.sub() ? "font-semibold text-fg" : this.info() ? "text-fg-3" : "text-fg-2"),
  );
  protected readonly amtCls = computed(() =>
    cx(
      "num whitespace-nowrap",
      this.net() ? "text-lg font-semibold text-fg" : this.sub() || this.s().op === "=" ? "font-semibold text-fg" : this.info() ? "text-fg-3" : "text-fg-2",
    ),
  );
}

/** <ui-recommendation [v]="v" [claimId]="id" (submit)="…" (decide)="…" />  Host: display: contents (the root is the card). */
@Component({
  selector: "ui-recommendation",
  imports: [Card, Button, Slot, Problems, StepRow, LucideScale, LucideCalculator, LucideSend, LucideBadgeCheck, LucideCircleX, LucideHourglass],
  host: { class: "contents" },
  template: `
    <section uiCard title="How the amount is worked out" [subtitle]="calc() ? null : 'Live preview from the current inputs. Calculate to store it with its inputs and steps.'" class="h-full" flush>
      @if (calc(); as c) {
        <ng-container slot="subtitle"
          ><span class="mono-id">{{ c.id }}</span> · {{ c.status_label }} · by {{ c.created_by ?? "—" }} {{ date(c.created_at) }}</ng-container
        >
      }
      <ol class="py-2">
        @for (s of steps(); track s.key; let i = $index) {
          <li uiStepRow [s]="s" [claimId]="claimId()" [i]="i"></li>
        }
      </ol>
      <div class="space-y-3 border-t border-line px-5 py-4">
        @if (v().live.not_deducted.count > 0) {
          <p class="flex items-start gap-2 text-xs text-fg-3">
            <svg lucideScale class="mt-px size-3.5 shrink-0"></svg>
            <span>
              {{ plural(v().live.not_deducted.count, "open flag") }} ({{ money(v().live.not_deducted.amount, true) }}) not deducted: potential variances count only once a reviewer
              confirms them.
            </span>
          </p>
        }
        <div class="flex flex-wrap items-center gap-1.5 text-[11px] text-fg-3">
          <span>How this was found: {{ res()?.method ?? "demo methodology, pending carrier approval" }}</span>
          <span class="chip mono-id">{{ inputs().ruleset }}</span>
          <span class="chip">{{ inputs().rounding ?? "Half up to 0.01" }}</span>
          <span class="chip mono-id" title="Fingerprint of the material inputs. Any change makes the stored calculation stale.">
            # {{ (calc()?.fingerprint ?? v().live.inputs.fingerprint).slice(0, 10) }}
          </span>
        </div>
        @if (!v().locked) {
          <div class="flex flex-wrap items-center gap-2 pt-1">
            @if (v().can.recommend && needsCalc() && !active()) {
              <button
                uiButton
                variant="primary"
                [loading]="act.isPending()"
                [disabled]="!v().live.result"
                (click)="act.mutate({ path: 'settlement/calculate', ok: 'Recommendation calculated and stored' })"
              >
                <svg lucideCalculator class="size-4"></svg> {{ calc() ? "Recalculate" : "Calculate recommendation" }}
              </button>
            }
            @if (v().can.recommend && calc()?.status === "draft" && !calc()?.stale) {
              <button uiButton variant="primary" (click)="submit.emit()"><svg lucideSend class="size-4"></svg> Submit for approval</button>
            }
            @if (mine() && pending(); as p) {
              @if (!calc()?.stale) {
                <button uiButton variant="success" (click)="decide.emit({ level: p.level, label: p.label, action: 'approve' })">
                  <svg lucideBadgeCheck class="size-4"></svg> Approve
                </button>
                <button uiButton variant="danger" (click)="decide.emit({ level: p.level, label: p.label, action: 'reject' })">
                  <svg lucideCircleX class="size-4"></svg> Reject
                </button>
                <button uiButton variant="secondary" (click)="decide.emit({ level: p.level, label: p.label, action: 'request_info' })">Request information</button>
              }
            }
            @if (pending(); as p) {
              @if (!mine()) {
                <span class="text-xs text-fg-3">
                  <svg lucideHourglass class="mr-1 inline size-3.5" aria-hidden="true"></svg>Waiting for {{ p.label.toLowerCase() }}{{ p.candidates.length ? " by " + names(p) : "" }}
                </span>
              }
            }
          </div>
        }
        @if (act.error() != null) {
          <ui-problems [error]="act.error()" />
        }
      </div>
    </section>
  `,
})
export class Recommendation {
  readonly v = input.required<V>();
  readonly claimId = input.required<string>();
  readonly submit = output<void>();
  readonly decide = output<Decision>();
  protected readonly act = injectAct(() => this.claimId());
  protected readonly money = money;
  protected readonly date = date;
  protected readonly plural = plural;
  protected readonly calc = computed(() => this.v().calculation);
  protected readonly steps = computed(() => this.calc()?.steps ?? this.v().live.steps);
  protected readonly res = computed(() => this.calc()?.result ?? this.v().live.result);
  protected readonly inputs = computed(() => this.calc()?.inputs ?? this.v().live.inputs);
  protected readonly pending = computed(() => pendingOf(this.v()));
  protected readonly mine = computed(() => {
    const v = this.v();
    const p = this.pending();
    return !!p && v.can.approve && (v.can.override || p.candidates.some((x) => x.id === v.me.id));
  });
  protected readonly needsCalc = computed(() => {
    const c = this.calc();
    return !c || c.stale || c.status === "rejected" || c.status === "returned";
  });
  protected readonly active = computed(() => this.v().payments.some((p) => ["requested", "sent", "confirmed"].includes(p.status)));
  protected names(p: ApprovalT) {
    return p.candidates.map((x) => x.name).join(" or ");
  }
}

/* ---------- approvals ---------- */

const APPROVAL_ICON: Record<ApprovalT["status"], { icon: LucideIconInput; cls: string }> = {
  approved: { icon: LucideCircleCheck, cls: "text-ok" },
  pending: { icon: LucideCircleDot, cls: "text-accent" },
  not_started: { icon: LucideCircle, cls: "text-line-2" },
  rejected: { icon: LucideCircleX, cls: "text-danger" },
  info_requested: { icon: LucideUndo2, cls: "text-warn" },
};

// Payment states get their own colours: "confirmed" means paid here, not a confirmed finding (red elsewhere)
const PAY_TONE: Record<string, Tone> = { requested: "blue", sent: "sky", confirmed: "green", failed: "red", cancelled: "slate" };
const APPROVAL_TONE: Record<string, Tone> = { not_started: "slate", pending: "amber", approved: "green", rejected: "red", info_requested: "orange" };

/** Who can sign each level for this net, and why someone cannot (PRD v2.1 §14.2, the configured authority matrix).
 * <ui-authority-chain [levels]="l" meId="…" />  Host: display: contents (the root is the disclosure). */
@Component({
  selector: "ui-authority-chain",
  imports: [Disclosure, LucideCircleCheck],
  host: { class: "contents" },
  template: `
    <section uiDisclosure plain title="Who can sign each level" summary="The rule for each level and who it leaves, with the reason for anyone who cannot" class="mt-4 border-t border-line pt-3">
      <ol class="space-y-4 pt-2">
        @for (l of levels(); track l.level) {
          <li>
            <div class="flex flex-wrap items-baseline gap-x-2">
              <span class="num text-[12px] text-fg-3">{{ l.level }}</span>
              <span class="text-[13.5px] font-medium text-fg">{{ l.label }}</span>
              @if (l.required_authority) {
                <span class="text-[12px] text-fg-3">authority of at least {{ money(l.required_authority, true) }}</span>
              }
            </div>
            <p class="mt-0.5 text-[12.5px] text-pretty text-fg-2">{{ l.rule }}</p>
            @if (l.people.length > 0) {
              <ul class="mt-1.5 space-y-1">
                @for (p of l.people; track p.id) {
                  <li class="flex flex-wrap items-center justify-between gap-x-3 text-[12.5px]">
                    <span [class]="p.can_sign ? 'text-fg' : 'text-fg-3'"
                      >{{ p.name }}{{ p.id === meId() ? " (you)" : "" }} <span class="text-fg-3">· {{ p.title ?? p.role }} · limit {{ money(p.authority_limit) }}</span></span
                    >
                    @if (p.can_sign) {
                      <span class="inline-flex items-center gap-1 text-ok"><svg lucideCircleCheck class="size-3.5" aria-hidden="true"></svg> Can sign</span>
                    } @else {
                      <span class="text-fg-3">{{ p.why_not }}</span>
                    }
                  </li>
                }
              </ul>
            }
          </li>
        }
      </ol>
    </section>
  `,
})
export class AuthorityChain {
  readonly levels = input.required<AuthorityLevelT[]>();
  readonly meId = input.required<string>();
  protected readonly money = money;
}

/** <ui-approvals [v]="v" />  Host: a block (a card in a stack with its own spacing). */
@Component({
  selector: "ui-approvals",
  imports: [Card, Pill, AuthorityChain, LucideDynamicIcon, LucideShieldCheck, LucideUserRoundCheck],
  host: { class: "block" },
  template: `
    <section uiCard title="Approvals" [subtitle]="'Authority routing under ' + v().ruleset" class="h-full">
      @if (chain(); as chain) {
        <ol class="relative space-y-5">
          @for (a of chain; track a.level; let i = $index; let last = $last) {
            <li class="reveal relative flex gap-3.5" [style.--i]="i">
              @if (!last) {
                <span [class]="lineCls(a.status)" aria-hidden="true"></span>
              }
              <span class="relative z-10 mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-surface">
                <svg [lucideIcon]="icons[a.status].icon" role="img" [attr.aria-label]="a.status_label" [class]="'size-5 ' + icons[a.status].cls"></svg>
              </span>
              <div class="min-w-0 flex-1 pt-0.5">
                <div class="flex flex-wrap items-center gap-2">
                  <span class="font-medium text-fg">{{ a.label }}</span>
                  <span uiPill [tone]="tone(a.status)">{{ a.status_label }}</span>
                </div>
                @if (a.by) {
                  <p class="mt-0.5 text-[13px] text-slate-600">{{ a.by }}{{ a.title ? ", " + a.title : "" }} · {{ dateTime(a.decided_at) }}</p>
                } @else if (a.status === "pending") {
                  <p class="mt-0.5 text-[13px] text-slate-600">Waiting for {{ waitingFor(a) }}</p>
                } @else {
                  <p class="mt-0.5 text-[13px] text-slate-400">Not started</p>
                }
                @if (a.comment) {
                  <p class="mt-1.5 rounded-lg bg-surface-2 px-3 py-2 text-[13px] text-pretty text-fg-2 shadow-[0_0_0_1px_var(--bd)]">“{{ a.comment }}”</p>
                }
                @if (a.authority_rule || a.required_authority) {
                  <p class="mt-1.5 flex items-start gap-1.5 text-[11.5px] text-pretty text-slate-500">
                    <svg lucideShieldCheck class="mt-px size-3.5 shrink-0"></svg>
                    {{ a.authority_rule ?? "Needs authority of at least " + money(a.required_authority, true) }}
                  </p>
                }
              </div>
            </li>
          }
        </ol>
      } @else {
        <div class="space-y-4">
          <ol class="space-y-3 text-[13px]">
            @for (r of defaults(); track r[0]; let i = $index) {
              <li class="reveal flex gap-3" [style.--i]="i">
                <span class="num w-4 shrink-0 pt-px text-[12px] text-fg-3">{{ r[0] }}</span>
                <div>
                  <div class="font-medium text-ink">{{ r[1] }}</div>
                  <div class="text-xs text-pretty text-slate-500">{{ r[2] }}</div>
                </div>
              </li>
            }
          </ol>
          <div class="rounded-xl bg-surface-2 px-4 py-3 shadow-[0_0_0_1px_var(--bd)]">
            <div class="eyebrow">Approvers on file</div>
            <ul class="mt-1.5 space-y-1 text-[13px]">
              @for (a of v().approvers; track a.id) {
                <li class="flex items-center justify-between gap-3">
                  <span class="text-slate-700">{{ a.name }} <span class="text-slate-400">· {{ a.title }}</span></span>
                  <span class="num text-xs text-slate-500">limit {{ money(a.authority_limit) }}</span>
                </li>
              }
            </ul>
          </div>
        </div>
      }
      @if (levels().length > 0) {
        <ui-authority-chain [levels]="levels()" [meId]="v().me.id" />
      }
      <p class="mt-4 flex items-start gap-1.5 border-t border-line pt-3 text-[11.5px] text-fg-3">
        <svg lucideUserRoundCheck class="mt-px size-3.5 shrink-0"></svg>
        Segregation of duties: the recommender cannot approve, and nobody approves two levels. Any change to the inputs voids the approvals.
      </p>
    </section>
  `,
})
export class Approvals {
  readonly v = input.required<V>();
  protected readonly icons = APPROVAL_ICON;
  protected readonly money = money;
  protected readonly dateTime = dateTime;
  protected readonly chain = computed(() => {
    const c = this.v().calculation;
    return c && c.approvals.length ? c.approvals : null;
  });
  protected readonly levels = computed(() => this.v().authority ?? []);
  protected readonly defaults = computed<[string, string, string][]>(() => [
    ["1", "Examiner recommendation", "The examiner who submits it. They cannot approve it."],
    ["2", "Claims manager approval", "A different person reviews the derivation and the exceptions."],
    ["3", "Final approval", `Added when the net is above ${money(this.v().manager_band)}: an approver whose authority covers the amount.`],
  ]);
  protected lineCls(status: string) {
    return cx("absolute top-6 bottom-[-18px] left-[9px] w-px", status === "approved" ? "bg-ok/60" : "bg-line-2");
  }
  protected tone(status: string): Tone {
    return APPROVAL_TONE[status] ?? "slate";
  }
  protected waitingFor(a: ApprovalT) {
    return a.candidates.length
      ? a.candidates.map((x) => `${x.name}${x.authority_limit ? ` (limit ${money(x.authority_limit)})` : ""}`).join(" or ")
      : "an approver with enough authority";
  }
}

/** Offer, payment requested and payment confirmed are separate states, with the settlement letter shown for human review (PRD v2.1 §14.1).
 * <ui-offer [v]="v" [claimId]="id" [canAct]="a" />  Host: a block (a card in a stack with its own spacing). */
@Component({
  selector: "ui-offer",
  imports: [Card, SourceButton, BridgeTable, RowChip, LucideCircleCheck, LucideHourglass, LucideCircle],
  host: { class: "block" },
  template: `
    <section uiCard title="Offer and payment" subtitle="The letter, the payment request and the confirmed payment are three separate states">
      <ol class="grid gap-3 sm:grid-cols-3">
        @for (st of v().states; track st.key; let i = $index) {
          <li class="reveal rounded-xl bg-surface-2 px-3.5 py-3" [style.--i]="i">
            <div class="flex items-center gap-2 text-[13px] font-medium text-fg">
              @if (st.state === "done") {
                <svg lucideCircleCheck class="size-4 text-ok" aria-hidden="true"></svg>
              } @else if (st.state === "waiting") {
                <svg lucideHourglass class="size-4 text-warn" aria-hidden="true"></svg>
              } @else {
                <svg lucideCircle class="size-4 text-line-2" aria-hidden="true"></svg>
              }
              {{ st.label }}
            </div>
            <p class="mt-1 text-[12.5px] text-pretty text-fg-2">{{ st.detail }}</p>
          </li>
        }
      </ol>
      @if (v().letter; as lt) {
        <div class="mt-4 space-y-3 border-t border-line pt-4">
          <div class="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
            <!-- the number and its date touch, as in React's JSX (a line break there would be a space here) -->
            <div class="text-[13.5px] font-medium text-fg">
              Settlement letter {{ lt.number ?? lt.filename }}<span class="ml-2 text-[12px] font-normal text-fg-3">{{ date(lt.date) }}</span>
            </div>
            <ui-source-button [refs]="lt.refs" [documentId]="lt.document_id" title="Settlement letter" [value]="lt.net" />
          </div>
          <dl class="grid grid-cols-2 gap-x-6 gap-y-2 text-[13px] sm:grid-cols-4">
            <div>
              <dt class="text-[11.5px] text-fg-3">Gross</dt>
              <dd class="num mt-0.5 font-medium text-fg">{{ money(lt.gross, true) }}</dd>
            </div>
            <div>
              <dt class="text-[11.5px] text-fg-3">Net</dt>
              <dd class="num mt-0.5 font-medium text-fg">{{ money(lt.net, true) }}</dd>
            </div>
            <div>
              <dt class="text-[11.5px] text-fg-3">Difference from the SOL {{ lt.sol_label ?? "" }} net</dt>
              <dd [class]="'num mt-0.5 font-medium ' + (lt.difference_vs_sol && lt.difference_vs_sol !== '0.00' ? 'text-warn' : 'text-fg')">
                {{ money(lt.difference_vs_sol, true) }}
              </dd>
            </div>
            <div>
              <dt class="text-[11.5px] text-fg-3">Payee</dt>
              <dd class="mt-0.5 text-fg">{{ lt.payee ?? "—" }}</dd>
            </div>
          </dl>
          <ui-bridge-table [rows]="rows()" [claimId]="claimId()" [canAct]="canAct()" passedLabel="letter lines agree" />
          @if (lt.release_terms) {
            <div class="rounded-xl bg-surface-2 px-4 py-3">
              <div class="eyebrow flex items-center gap-2">Release and acceptance terms <span uiRowChip status="info"></span></div>
              <p class="mt-1.5 text-[13px] text-pretty text-fg-2">“{{ lt.release_terms }}”</p>
              <p class="mt-1 text-[11.5px] text-fg-3">Shown for a person to read. The app does not interpret the terms or their enforceability.</p>
            </div>
          }
        </div>
      } @else {
        <p class="mt-4 border-t border-line pt-3 text-[13px] text-fg-3">No settlement letter on file. When one is uploaded, its amounts are compared with the latest Statement of Loss.</p>
      }
    </section>
  `,
})
export class Offer {
  readonly v = input.required<V>();
  readonly claimId = input.required<string>();
  readonly canAct = input.required<boolean>();
  protected readonly money = money;
  protected readonly date = date;
  protected readonly rows = computed(() => (this.v().letter?.rows ?? []).filter((r) => r.key !== "release"));
}

/* ---------- closure ---------- */

/** <ui-closure [v]="v" [claimId]="id" (closeClaim)="…" (reopen)="…" />  Host: display: contents (the root is the card). */
@Component({
  selector: "ui-closure",
  imports: [Card, Button, Disclosure, Problems, LucideCircleCheck, LucideCircle, LucideFileDown, LucideFileArchive, LucideLock, LucideLockOpen],
  host: { class: "contents" },
  template: `
    <section uiCard title="Closure" [subtitle]="v().locked ? 'Closed ' + dateTime(cl().closed_at) + ' and locked' : 'All checks pass before the claim can be closed'" class="h-full">
      <ul class="space-y-3">
        @for (x of cl().checklist; track x.key; let i = $index) {
          <li class="reveal flex items-start gap-3" [style.--i]="i">
            @if (x.ok) {
              <svg lucideCircleCheck role="img" aria-label="Passes" class="mt-px size-[18px] shrink-0 text-ok"></svg>
            } @else {
              <svg lucideCircle role="img" aria-label="Not yet" class="mt-px size-[18px] shrink-0 text-line-2"></svg>
            }
            <div class="min-w-0">
              <div [class]="x.ok ? 'text-[13.5px] font-medium text-fg' : 'text-[13.5px] text-fg-2'">{{ x.label }}</div>
              <!-- The server's detail carries UTC (it also goes into the PDF and the pack); show local time like the rest of the screen. -->
              <div class="text-xs text-pretty text-slate-500">{{ detail(x) }}{{ !x.ok && x.alternative ? ", " + x.alternative : "" }}</div>
            </div>
          </li>
        }
      </ul>

      @if (cl().pack_contents) {
        <section uiDisclosure plain title="Closed-claim pack" summary="What the final pack holds" class="mt-4 border-t border-line pt-3">
          <ul class="space-y-1.5 pt-2 text-[12.5px]">
            @for (x of cl().pack_contents; track x.key) {
              <li class="flex justify-between gap-3">
                <span class="text-fg-2">{{ x.label }}</span>
                <span class="text-right text-fg-3">{{ x.detail }}</span>
              </li>
            }
          </ul>
        </section>
      }

      <div class="mt-5 space-y-2.5 border-t border-line pt-4">
        @if (cl().report; as rep) {
          <a [href]="'/api/claims/' + claimId() + '/report'" [class]="dlCls" download>
            <span class="flex items-center gap-2"><svg lucideFileDown class="size-4"></svg> Final report (PDF)</span>
            <span [class]="'text-[11px] ' + (rep.current ? 'text-ok' : 'text-warn')">{{ rep.current ? "current" : "out of date" }}</span>
          </a>
        }
        @if (cl().pack; as pack) {
          <a [href]="'/api/claims/' + claimId() + '/pack'" [class]="dlCls" download>
            <span class="flex items-center gap-2"><svg lucideFileArchive class="size-4"></svg> Claim pack (ZIP)</span>
            <span class="mono-id text-[11px] text-slate-400" [attr.title]="pack.sha256">{{ pack.sha256?.slice(0, 10) }}</span>
          </a>
        }
        @if (!v().locked && v().can.close) {
          <button
            uiButton
            variant="secondary"
            size="sm"
            class="w-full"
            [loading]="act.isPending()"
            (click)="act.mutate({ path: 'report', ok: 'Final report generated and recorded in the audit trail' })"
          >
            <svg lucideFileDown class="size-4"></svg> {{ cl().report ? "Generate the report again" : "Generate final report" }}
          </button>
          <button uiButton variant="dark" class="w-full" (click)="closeClaim.emit()" [disabled]="!closable()" [attr.title]="closable() ? null : 'Every closure check must pass first'">
            <svg lucideLock class="size-4"></svg> Close claim
          </button>
        }
        @if (v().locked && v().can.reopen) {
          <button uiButton variant="secondary" class="w-full" (click)="reopen.emit()"><svg lucideLockOpen class="size-4"></svg> Reopen claim</button>
        }
        @if (act.error() != null) {
          <ui-problems [error]="act.error()" />
        }
        @if (cl().reopened; as r) {
          @if (!v().locked) {
            <p class="text-[11.5px] text-slate-500">Reopened {{ dateTime(r.at) }} by {{ r.by }}.</p>
          }
        }
      </div>
    </section>
  `,
})
export class Closure {
  readonly v = input.required<V>();
  readonly claimId = input.required<string>();
  readonly closeClaim = output<void>();
  readonly reopen = output<void>();
  protected readonly act = injectAct(() => this.claimId());
  protected readonly dateTime = dateTime;
  protected readonly dlCls = cx(btnClass("secondary", "sm"), "w-full justify-between");
  protected readonly cl = computed(() => this.v().closure);
  protected readonly closable = computed(() => {
    const manager = this.v().can.close_without_payment;
    return this.cl().checklist.every((x) => x.ok || (x.key === "payment" && manager));
  });
  protected detail(x: ChecklistItemT) {
    const rep = this.cl().report;
    return x.key === "report" && rep
      ? `Generated ${dateTime(rep.at)}${rep.by ? ` by ${rep.by}` : ""}${rep.current ? "" : ": out of date, generate it again"}`
      : x.detail;
  }
}

/* ---------- payment ---------- */

const PAY_STEPS = ["requested", "sent", "confirmed"] as const;

/** <ui-payment-card [v]="v" (request)="…" (status)="…" />  Host: display: contents (the root is the card). */
@Component({
  selector: "ui-payment-card",
  imports: [Card, Button, Slot, Pill, RouterLink, LucideSend, LucideBadgeCheck, LucideBanknote],
  host: { class: "contents" },
  template: `
    <section uiCard title="Payment" subtitle="Payment processing is not settled: the claim settles only when finance confirms the payment.">
      @if (canRequest()) {
        <button
          slot="actions"
          uiButton
          size="sm"
          variant="primary"
          (click)="request.emit()"
          [disabled]="evidence().length > 0"
          [attr.title]="evidence().length ? 'Verify the payment records on file first' : null"
        >
          <svg lucideSend class="size-4"></svg> Request payment
        </button>
      }
      @if (evidence().length > 0 && v().calculation?.status === "approved") {
        <p class="mb-3 rounded-lg bg-warn-soft px-3 py-2 text-[13px] text-fg ring-1 ring-warn/20 ring-inset">
          Verify the payment record on file first. <a [routerLink]="link('/claims/' + v().claim_id + '/supporting?tab=payments')" class="link">Open payments</a>
        </p>
      }
      @if (v().payments.length) {
        <ul class="space-y-4">
          @for (r of rows(); track r.p.id; let i = $index) {
            <li [class]="r.cls" [style.--i]="i">
              <div class="flex flex-wrap items-center gap-2">
                <span class="mono-id text-[13px] font-semibold text-ink">{{ r.p.payment_ref }}</span>
                <span uiPill [tone]="tone(r.p.status)" dot>{{ r.p.status_label }}</span>
                <span class="ml-auto num text-lg font-semibold text-ink">{{ money(r.p.amount, true) }}</span>
              </div>
              <p class="mt-0.5 text-xs text-slate-500">
                To {{ r.p.payee ?? "—" }} · requested by {{ r.p.requested_by ?? "—" }} {{ dateTime(r.p.requested_at) }}{{ r.p.external_ref ? " · platform ref " + r.p.external_ref : "" }}
              </p>
              @if (!r.failed) {
                <!-- a row of steps; a short list in a narrow card (the side column at 1024 px ran "Confirmed paid" out
                     of the card, 27 Nov). In the row a label wraps only when it must. -->
                <div class="mt-3 flex flex-col items-start gap-1 @[20rem]:flex-row @[20rem]:items-center @[20rem]:gap-0">
                  @for (s of steps; track s; let k = $index) {
                    <div class="flex items-center @[20rem]:flex-1 @[20rem]:last:flex-none">
                      <span [class]="stepCls(k, r.at)">
                        <span [class]="dotCls(k, r.at, r.p.status)"></span>
                        {{ s === "requested" ? "Requested" : s === "sent" ? "Sent to platform" : "Confirmed paid" }}
                      </span>
                      @if (k < steps.length - 1) {
                        <span [class]="'mx-2 hidden h-px flex-1 @[20rem]:block ' + (k < r.at ? 'bg-ok/60' : 'bg-line-2')"></span>
                      }
                    </div>
                  }
                </div>
              }
              @if (r.p.status === "confirmed") {
                <p class="mt-2 text-xs text-ok">
                  Paid {{ date(r.p.paid_on) }} · confirmed by {{ r.p.confirmed_by ?? "—" }} {{ dateTime(r.p.confirmed_at) }}{{ r.p.note ? " · “" + r.p.note + "”" : "" }}
                </p>
              }
              @if (r.failed && r.p.note) {
                <p class="mt-2 text-xs text-slate-500">“{{ r.p.note }}”</p>
              }
              @if (!v().locked && v().can.record_payment && (r.p.status === "requested" || r.p.status === "sent")) {
                <div class="mt-3 flex flex-wrap gap-2 border-t border-line pt-3">
                  @if (r.p.status === "requested") {
                    <button uiButton size="sm" variant="secondary" (click)="status.emit({ p: r.p, s: 'sent' })"><svg lucideSend class="size-3.5"></svg> Mark sent</button>
                  }
                  <button uiButton size="sm" variant="success" (click)="status.emit({ p: r.p, s: 'confirmed' })"><svg lucideBadgeCheck class="size-3.5"></svg> Confirm paid</button>
                  <button uiButton size="sm" variant="ghost" (click)="status.emit({ p: r.p, s: 'failed' })">Mark failed</button>
                  @if (r.p.status === "requested") {
                    <button uiButton size="sm" variant="ghost" (click)="status.emit({ p: r.p, s: 'cancelled' })">Cancel</button>
                  }
                </div>
              }
            </li>
          }
        </ul>
      } @else {
        <div class="flex items-center gap-3 rounded-xl bg-surface-2 px-4 py-4 text-[13px] text-fg-2 shadow-[0_0_0_1px_var(--bd)]">
          <svg lucideBanknote class="size-5 shrink-0 text-fg-3" aria-hidden="true"></svg>
          {{ v().calculation?.status === "approved" ? "Approved. Request the payment to send it to finance." : "A payment can be requested after final approval." }}
        </div>
      }
      @if (v().prior_payments.length > 0) {
        <p class="mt-3 text-xs text-slate-500">Prior payments deducted: {{ priorText() }}</p>
      }
    </section>
  `,
})
export class PaymentCard {
  readonly v = input.required<V>();
  readonly request = output<void>();
  readonly status = output<{ p: PaymentT; s: PayStatus }>();
  protected readonly link = injectLinkTree();
  protected readonly money = money;
  protected readonly date = date;
  protected readonly dateTime = dateTime;
  protected readonly steps = PAY_STEPS;
  protected readonly evidence = computed(() => this.v().payment_evidence.filter((p) => p.status === "unverified"));
  protected readonly canRequest = computed(() => {
    const v = this.v();
    const calc = v.calculation;
    const active = v.payments.find((p) => ["requested", "sent", "confirmed"].includes(p.status));
    return !v.locked && v.can.request_payment && calc?.status === "approved" && !calc.stale && !active;
  });
  protected readonly rows = computed(() =>
    [...this.v().payments].reverse().map((p) => {
      const failed = p.status === "failed" || p.status === "cancelled";
      return {
        p,
        failed,
        at: PAY_STEPS.indexOf(p.status as (typeof PAY_STEPS)[number]),
        cls: cx("@container reveal rounded-xl px-4 py-3.5", failed ? "bg-surface-2 shadow-[0_0_0_1px_var(--bd)]" : "bg-surface shadow-[0_0_0_1px_var(--bd)]"),
      };
    }),
  );
  protected readonly priorText = computed(() => this.v().prior_payments.map((p) => `${p.payment_ref} ${money(p.amount, true)}`).join(", "));
  protected tone(s: string): Tone {
    return PAY_TONE[s] ?? "slate";
  }
  protected stepCls(k: number, at: number) {
    return cx("flex items-center gap-1.5 text-[11.5px] leading-tight", k <= at ? "font-medium text-ink" : "text-slate-400");
  }
  protected dotCls(k: number, at: number, status: string) {
    return cx("size-2 shrink-0 rounded-full", k < at || status === "confirmed" ? "bg-ok" : k === at ? "bg-accent" : "bg-line-2");
  }
}

/* ---------- exceptions ---------- */

const TREAT: Record<ExceptionT["treatment"], { title: string; note: string; tone: string; dot: string }> = {
  blocks: { title: "Blocks submission", note: "High or blocker: decide it in its stage", tone: "text-danger", dot: "bg-danger" },
  acknowledge: { title: "Acknowledge at submission", note: "Medium: stays on record, not deducted", tone: "text-warn", dot: "bg-warn" },
  waivable: { title: "Waivable", note: "Low or information only", tone: "text-fg-2", dot: "bg-fg-3" },
};

/** <ui-exceptions [v]="v" [claimId]="id" />  Host: a block (a card in a stack with its own spacing). */
@Component({
  selector: "ui-exceptions",
  imports: [Card, RouterLink, LucideCircleCheck],
  host: { class: "block" },
  template: `
    <section uiCard title="Open exceptions across the stages" [subtitle]="ex().length ? plural(ex().length, 'open item') + ' across the stages' : 'Nothing open'">
      @if (groups().length) {
        <div class="grid items-start gap-5 md:grid-cols-3">
          @for (g of groups(); track g.k) {
            <section class="min-w-0">
              <div class="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5">
                <h4 [class]="'flex items-center gap-2 text-[13px] font-semibold ' + g.t.tone">
                  <span aria-hidden="true" [class]="'size-[7px] rotate-45 rounded-[1.5px] ' + g.t.dot"></span> {{ g.t.title }}
                  <span class="num text-xs font-normal text-slate-400">{{ g.items.length }}</span>
                </h4>
                <span class="text-[11px] text-slate-400">{{ g.t.note }}</span>
              </div>
              <ul class="mt-1.5 divide-y divide-line rounded-xl shadow-[0_0_0_1px_var(--bd)]">
                @for (e of g.shown; track e.finding_id) {
                  <li class="flex items-center gap-3 px-3.5 py-2">
                    <span class="min-w-0 flex-1 truncate text-[13px] text-slate-700" [attr.title]="e.title">{{ e.title }}</span>
                    @if (e.amount) {
                      <span class="num text-xs text-slate-500">{{ money(e.amount, true) }}</span>
                    }
                    <a [routerLink]="['/claims', claimId(), e.stage.replace('_', '-')]" class="link shrink-0 text-[11.5px]">{{ e.stage_label }}</a>
                  </li>
                }
              </ul>
              @if (g.items.length > 4) {
                <button type="button" class="link mt-1.5 text-xs" (click)="all.set(all() === g.k ? null : g.k)">
                  {{ all() === g.k ? "Show fewer" : "Show all " + g.items.length }}
                </button>
              }
            </section>
          }
        </div>
      } @else {
        <div class="flex items-center gap-3 py-2 text-sm text-slate-600"><svg lucideCircleCheck class="size-5 text-ok" aria-hidden="true"></svg> No open exceptions.</div>
      }
    </section>
  `,
})
export class Exceptions {
  readonly v = input.required<V>();
  readonly claimId = input.required<string>();
  protected readonly all = signal<string | null>(null);
  protected readonly money = money;
  protected readonly plural = plural;
  protected readonly ex = computed(() => this.v().live.exceptions);
  protected readonly groups = computed(() =>
    (["blocks", "acknowledge", "waivable"] as const)
      .map((k) => {
        const items = this.ex().filter((e) => e.treatment === k);
        return { k, t: TREAT[k], items, shown: this.all() === k ? items : items.slice(0, 4) };
      })
      .filter((g) => g.items.length),
  );
}

/* ---------- readiness + history ---------- */

/** <ui-history [v]="v" />  Host: a block that is hidden when there is nothing to show. */
@Component({
  selector: "ui-history",
  imports: [Card, Pill],
  host: { class: "block empty:hidden" },
  template: `
    @if (v().history.length) {
      <section uiCard title="Earlier recommendations" subtitle="Kept for the audit trail; superseded calculations are never edited">
        <ul class="divide-y divide-line">
          @for (h of v().history; track h.id) {
            <li class="flex flex-wrap items-start gap-x-4 gap-y-1 py-2.5 text-[13px]">
              <span class="mono-id text-slate-600">{{ h.id }}</span>
              <span uiPill [status]="h.status">{{ h.status_label }}</span>
              <span class="num font-medium text-ink">{{ money(h.net, true) }}</span>
              <span class="text-xs text-slate-500">by {{ h.created_by ?? "—" }} {{ dateTime(h.created_at) }}</span>
              @if (decided(h).length) {
                <span class="w-full text-xs text-slate-500">{{ decided(h).join(" · ") }}</span>
              }
            </li>
          }
        </ul>
      </section>
    }
  `,
})
export class History {
  readonly v = input.required<V>();
  protected readonly money = money;
  protected readonly dateTime = dateTime;
  protected decided(h: V["history"][number]): string[] {
    return h.approvals.filter((a) => a.by).map((a) => `${a.label}: ${a.status_label.toLowerCase()} by ${a.by}${a.comment ? ` (“${a.comment}”)` : ""}`);
  }
}

/* ---------- modals ---------- */

/** <ui-submit-modal [v]="v" [claimId]="id" [open]="o" (close)="…" />  The dialog floats in an overlay. */
@Component({
  selector: "ui-submit-modal",
  imports: [Modal, Slot, Button, Field, Problems, LucideSend],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="open()" (close)="close.emit()" title="Submit the recommendation for approval" width="max-w-xl">
      <svg slot="icon" lucideSend class="size-5"></svg>
      <ng-container slot="footer">
        <button uiButton variant="ghost" (click)="close.emit()">Cancel</button>
        <button uiButton variant="primary" [disabled]="!ok()" [loading]="act.isPending()" (click)="submit()">Submit {{ money(v().calculation?.result?.net, true) }}</button>
      </ng-container>
      <div class="space-y-4">
        @if (blocking().length > 0) {
          <div class="rounded-xl bg-red-50 px-4 py-3 text-[13px] text-red-800 ring-1 ring-red-200">
            <div class="font-medium">Resolve these first</div>
            <ul class="mt-1 list-disc space-y-0.5 pl-5">
              @for (i of blocking(); track i.code) {
                <li>{{ i.text }}</li>
              }
            </ul>
          </div>
        }
        <p class="text-[13px] text-slate-600">
          You recommend {{ money(v().calculation?.result?.net, true) }} as level 1. A claims manager reviews it next{{ above() }}. You cannot approve your own recommendation.
        </p>
        @if (acks().length > 0) {
          <label class="flex items-start gap-3 rounded-xl bg-amber-50/70 px-4 py-3 text-[13px] text-amber-950 ring-1 ring-amber-200">
            <input type="checkbox" class="mt-0.5 size-4 accent-amber-600" [checked]="ack()" (change)="ack.set($any($event.target).checked)" />
            <span>
              I acknowledge {{ plural(acks().length, "open medium-severity exception") }}. They stay on record and are not deducted.
              <span class="mt-1 block text-xs text-amber-800/80">{{ ackTitles() }}{{ acks().length > 3 ? " · and " + (acks().length - 3) + " more" : "" }}</span>
            </span>
          </label>
        }
        <ui-field label="Recommendation note" required hint="At least 10 characters. Stored with level 1 in the audit trail.">
          <textarea
            class="input min-h-[96px] py-2"
            [value]="comment()"
            (input)="comment.set($any($event.target).value)"
            placeholder="e.g. ACV settlement per RS-DEMO-1; confirmed estimate variances deducted; depreciation held until repairs complete"
          ></textarea>
        </ui-field>
        @if (act.error() != null) {
          <ui-problems [error]="act.error()" />
        }
      </div>
    </ui-modal>
  `,
})
export class SubmitModal {
  readonly v = input.required<V>();
  readonly claimId = input.required<string>();
  readonly open = input.required<boolean>();
  readonly close = output<void>();
  protected readonly act = injectAct(() => this.claimId());
  protected readonly comment = signal("");
  protected readonly ack = signal(false);
  protected readonly money = money;
  protected readonly plural = plural;
  protected readonly acks = computed(() => this.v().live.exceptions.filter((e) => e.treatment === "acknowledge"));
  protected readonly blocking = computed(() => this.v().live.issues);
  protected readonly ok = computed(() => this.comment().trim().length >= 10 && (!this.acks().length || this.ack()) && !this.blocking().length);
  protected readonly ackTitles = computed(() =>
    this.acks()
      .slice(0, 3)
      .map((e) => e.title)
      .join(" · "),
  );
  protected readonly above = computed(() => {
    const v = this.v();
    return v.calculation && v.calculation.approvals.length === 0 ? "; above " + money(v.manager_band) + " a final approver signs off too" : "";
  });
  protected submit() {
    this.act.mutate(
      { path: "settlement/submit", body: { comment: this.comment().trim(), acknowledge: this.ack() }, ok: "Submitted: the claims manager is notified" },
      { onSuccess: () => this.close.emit() },
    );
  }
}

/** <ui-decide-modal [v]="v" [claimId]="id" [d]="decision" (close)="…" />  The dialog floats in an overlay. */
@Component({
  selector: "ui-decide-modal",
  imports: [Modal, Slot, Button, Field, Problems, LucideStamp, LucideCircleX, LucideUndo2],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="!!d()" (close)="close.emit()" [title]="title()">
      @if (d()?.action === "approve") {
        <svg slot="icon" lucideStamp class="size-5"></svg>
      } @else if (d()?.action === "reject") {
        <svg slot="icon" lucideCircleX class="size-5"></svg>
      } @else {
        <svg slot="icon" lucideUndo2 class="size-5"></svg>
      }
      <ng-container slot="footer">
        <button uiButton variant="ghost" (click)="close.emit()">Cancel</button>
        <button uiButton [variant]="variant()" [disabled]="comment().trim().length < need()" [loading]="act.isPending()" (click)="decide()">{{ label() }}</button>
      </ng-container>
      <div class="space-y-4">
        <div class="rounded-xl bg-slate-50 px-4 py-3 text-[13px] text-slate-700 ring-1 ring-slate-200/80">
          Net settlement <b class="num text-ink">{{ money(net(), true) }}</b> on calculation <span class="mono-id">{{ v().calculation?.id }}</span
          >.
          @if (v().me.authority_limit) {
            <ng-container>Your authority limit is {{ money(v().me.authority_limit, true) }}.</ng-container>
          }
          @if (reviewOnly() && final(); as f) {
            <p class="mt-1.5 text-slate-500">
              This level reviews the recommendation. It then goes to {{ f.label }}@if (f.required_authority) {<ng-container>, which needs authority of at least {{ money(f.required_authority, true) }}</ng-container>}.
            </p>
          }
        </div>
        <ui-field [label]="d()?.action === 'approve' ? 'Comment (optional)' : 'Reason'" [required]="need() > 0" [hint]="need() ? 'At least 5 characters. Stored in the audit trail.' : 'Stored in the audit trail.'">
          <textarea class="input min-h-[88px] py-2" [value]="comment()" (input)="comment.set($any($event.target).value)"></textarea>
        </ui-field>
        @if (act.error() != null) {
          <ui-problems [error]="act.error()" />
        }
      </div>
    </ui-modal>
  `,
})
export class DecideModal {
  readonly v = input.required<V>();
  readonly claimId = input.required<string>();
  readonly d = input.required<Decision | null>();
  readonly close = output<void>();
  protected readonly act = injectAct(() => this.claimId());
  protected readonly comment = signal("");
  protected readonly money = money;
  protected readonly need = computed(() => (this.d()?.action === "approve" ? 0 : 5));
  protected readonly net = computed(() => this.v().calculation?.result.net);
  protected readonly final = computed(() => {
    const chain = this.v().calculation?.approvals ?? [];
    return chain.length ? chain[chain.length - 1] : null;
  });
  protected readonly reviewOnly = computed(() => {
    const d = this.d();
    const f = this.final();
    return d?.action === "approve" && f != null && d.level < f.level;
  });
  protected readonly label = computed(() => {
    const a = this.d()?.action;
    return a === "approve" ? `Approve ${money(this.net(), true)}` : a === "reject" ? "Reject recommendation" : "Return for information";
  });
  protected readonly title = computed(() => {
    const d = this.d();
    return d ? `${d.label}: ${d.action === "approve" ? "approve" : d.action === "reject" ? "reject" : "request information"}` : "";
  });
  protected readonly variant = computed<Variant>(() => {
    const a = this.d()?.action;
    return a === "approve" ? "success" : a === "reject" ? "danger" : "primary";
  });

  constructor() {
    // React: a new decision starts the box again
    effect(() => {
      this.d();
      untracked(() => {
        this.comment.set("");
        this.act.reset();
      });
    });
  }

  protected decide() {
    const d = this.d();
    if (!d) return;
    this.act.mutate(
      {
        path: `settlement/approvals/${d.level}`,
        body: { action: d.action, comment: this.comment().trim() || null },
        ok:
          d.action === "approve"
            ? this.reviewOnly()
              ? "Approved. Sent on for final approval"
              : "Approved and recorded with your authority"
            : d.action === "reject"
              ? "Recommendation rejected"
              : "Returned to the examiner",
      },
      { onSuccess: () => this.close.emit() },
    );
  }
}

/** <ui-request-payment-modal [v]="v" [claimId]="id" [open]="o" [payee]="p" (close)="…" /> */
@Component({
  selector: "ui-request-payment-modal",
  imports: [Modal, Slot, Button, Field, Problems, LucideSend],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="open()" (close)="close.emit()" title="Request the settlement payment">
      <svg slot="icon" lucideSend class="size-5"></svg>
      <ng-container slot="footer">
        <button uiButton variant="ghost" (click)="close.emit()">Cancel</button>
        <button uiButton variant="primary" [loading]="act.isPending()" (click)="request()">Request {{ money(v().calculation?.result?.net, true) }}</button>
      </ng-container>
      <div class="space-y-4">
        <div class="rounded-xl bg-slate-50 px-4 py-3 text-[13px] text-slate-700 ring-1 ring-slate-200/80">
          <b class="num text-ink">{{ money(v().calculation?.result?.net, true) }}</b> to {{ payee() ?? "the insured" }}, from approved calculation
          <span class="mono-id">{{ v().calculation?.id }}</span
          >. The claim shows Payment processing until finance confirms it.
        </div>
        <ui-field label="Note to finance (optional)">
          <textarea class="input min-h-[72px] py-2" [value]="note()" (input)="note.set($any($event.target).value)"></textarea>
        </ui-field>
        @if (act.error() != null) {
          <ui-problems [error]="act.error()" />
        }
      </div>
    </ui-modal>
  `,
})
export class RequestPaymentModal {
  readonly v = input.required<V>();
  readonly claimId = input.required<string>();
  readonly open = input.required<boolean>();
  readonly payee = input.required<string | null>();
  readonly close = output<void>();
  protected readonly act = injectAct(() => this.claimId());
  protected readonly note = signal("");
  protected readonly money = money;
  protected request() {
    this.act.mutate(
      { path: "payments/request", body: { note: this.note().trim() || null }, ok: "Payment requested: finance can now process it" },
      { onSuccess: () => this.close.emit() },
    );
  }
}

const PAY_TITLE: Record<PayStatus, string> = {
  sent: "Mark as sent to the payment platform",
  confirmed: "Confirm the payment was made",
  failed: "Mark the payment as failed",
  cancelled: "Cancel the payment request",
};

/** <ui-pay-status-modal [claimId]="id" [target]="t" (close)="…" /> */
@Component({
  selector: "ui-pay-status-modal",
  imports: [Modal, Slot, Button, Field, Problems, LucideBanknote],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="!!target()" (close)="close.emit()" [title]="s() ? titles[s()!] : ''">
      <svg slot="icon" lucideBanknote class="size-5"></svg>
      <ng-container slot="footer">
        <button uiButton variant="ghost" (click)="close.emit()">Cancel</button>
        <button uiButton [variant]="variant()" [disabled]="!ok()" [loading]="act.isPending()" (click)="save()">{{ buttonText() }}</button>
      </ng-container>
      @if (target(); as t) {
        <div class="space-y-4">
          <div class="rounded-xl bg-slate-50 px-4 py-3 text-[13px] text-slate-700 ring-1 ring-slate-200/80">
            <span class="mono-id">{{ t.p.payment_ref }}</span> · <b class="num text-ink">{{ money(t.p.amount, true) }}</b> to {{ t.p.payee ?? "—" }}
          </div>
          @if (s() === "sent" || s() === "confirmed") {
            <ui-field label="Payment platform reference" [required]="needRef()" hint="The reference the payment system or bank gave this payment">
              <input class="input mono-id" [value]="ref()" (input)="ref.set($any($event.target).value)" placeholder="e.g. PAY-89321" />
            </ui-field>
          }
          @if (s() === "confirmed") {
            <ui-field label="Paid on" required>
              <input class="input" type="date" [value]="paidOn()" [attr.max]="today" (input)="paidOn.set($any($event.target).value)" />
            </ui-field>
          }
          <ui-field
            [label]="s() === 'confirmed' ? 'Confirmation evidence' : s() === 'sent' ? 'Note (optional)' : 'Reason'"
            [required]="needNote()"
            [hint]="needNote() ? 'At least 5 characters. Stored in the audit trail.' : null"
          >
            <textarea
              class="input min-h-[80px] py-2"
              [value]="note()"
              (input)="note.set($any($event.target).value)"
              [attr.placeholder]="s() === 'confirmed' ? 'e.g. Bank confirmation received, remittance advice on file' : null"
            ></textarea>
          </ui-field>
          @if (act.error() != null) {
            <ui-problems [error]="act.error()" />
          }
        </div>
      }
    </ui-modal>
  `,
})
export class PayStatusModal {
  readonly claimId = input.required<string>();
  readonly target = input.required<{ p: PaymentT; s: PayStatus } | null>();
  readonly close = output<void>();
  protected readonly act = injectAct(() => this.claimId());
  protected readonly ref = signal("");
  protected readonly paidOn = signal("");
  protected readonly note = signal("");
  protected readonly money = money;
  protected readonly today = todayIso();
  protected readonly titles = PAY_TITLE;
  protected readonly s = computed(() => this.target()?.s);
  protected readonly needRef = computed(() => (this.s() === "sent" || this.s() === "confirmed") && !this.target()?.p.external_ref);
  protected readonly needNote = computed(() => this.s() === "confirmed" || this.s() === "failed" || this.s() === "cancelled");
  protected readonly ok = computed(
    () => (!this.needRef() || this.ref().trim().length > 0) && (this.s() !== "confirmed" || !!this.paidOn()) && (!this.needNote() || this.note().trim().length >= 5),
  );
  protected readonly variant = computed<Variant>(() => {
    const s = this.s();
    return s === "confirmed" ? "success" : s === "failed" || s === "cancelled" ? "danger" : "primary";
  });
  protected readonly buttonText = computed(() => {
    const s = this.s();
    return s === "confirmed" ? "Confirm payment" : s === "sent" ? "Mark sent" : s === "failed" ? "Mark failed" : "Cancel request";
  });

  constructor() {
    // React: a new target starts the form again
    effect(() => {
      const t = this.target();
      untracked(() => {
        this.ref.set(t?.p.external_ref ?? "");
        this.paidOn.set("");
        this.note.set("");
        this.act.reset();
      });
    });
  }

  protected save() {
    const t = this.target();
    if (!t) return;
    this.act.mutate(
      {
        path: `payments/${t.p.id}/status`,
        body: { status: t.s, external_ref: this.ref().trim() || null, paid_on: this.paidOn() || null, note: this.note().trim() || null },
        ok: t.s === "confirmed" ? "Payment confirmed: the claim is settled" : `Payment marked ${t.s}`,
      },
      { onSuccess: () => this.close.emit() },
    );
  }
}

/** <ui-close-modal [v]="v" [claimId]="id" [open]="o" (close)="…" /> */
@Component({
  selector: "ui-close-modal",
  imports: [Modal, Slot, Button, Field, Problems, LucideLock],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="open()" (close)="close.emit()" title="Close and lock the claim" width="max-w-xl">
      <svg slot="icon" lucideLock class="size-5"></svg>
      <ng-container slot="footer">
        <button uiButton variant="ghost" (click)="close.emit()">Cancel</button>
        <button uiButton variant="dark" [disabled]="!ok()" [loading]="act.isPending()" (click)="save()"><svg lucideLock class="size-4"></svg> Close claim</button>
      </ng-container>
      <div class="space-y-4">
        <p class="text-[13px] text-slate-600">
          Closing builds the claim pack (report, decisions, calculations, payments, audit trail and documents with their checksums) and locks the claim. A claims
          manager can reopen it with a reason.
        </p>
        @if (otherFailing().length > 0) {
          <div class="rounded-xl bg-red-50 px-4 py-3 text-[13px] text-red-800 ring-1 ring-red-200">
            <div class="font-medium">Not ready</div>
            <ul class="mt-1 list-disc space-y-0.5 pl-5">
              @for (x of otherFailing(); track x.key) {
                <li>{{ x.label }}: {{ x.detail }}</li>
              }
            </ul>
          </div>
        }
        @if (payMissing()) {
          @if (manager()) {
            <ui-field label="Close without a payment" required hint="Claims manager only. At least 10 characters, for example a denial or withdrawal.">
              <textarea class="input min-h-[72px] py-2" [value]="npr()" (input)="npr.set($any($event.target).value)"></textarea>
            </ui-field>
          } @else {
            <p class="rounded-xl bg-amber-50 px-4 py-3 text-[13px] text-amber-900 ring-1 ring-amber-200">
              The payment is not confirmed yet. Only a claims manager can close a claim without a payment.
            </p>
          }
        }
        @if (v().closure.non_blocking.length > 0) {
          <label class="flex items-start gap-3 rounded-xl bg-amber-50/70 px-4 py-3 text-[13px] text-amber-950 ring-1 ring-amber-200">
            <input type="checkbox" class="mt-0.5 size-4 accent-amber-600" [checked]="ack()" (change)="ack.set($any($event.target).checked)" />
            <span>I acknowledge {{ plural(v().closure.non_blocking.length, "open non-blocking exception") }}. They are listed in the claim pack.</span>
          </label>
        }
        <ui-field label="Closing note (optional)">
          <textarea class="input min-h-[64px] py-2" [value]="reason()" (input)="reason.set($any($event.target).value)"></textarea>
        </ui-field>
        @if (act.error() != null) {
          <ui-problems [error]="act.error()" />
        }
      </div>
    </ui-modal>
  `,
})
export class CloseModal {
  readonly v = input.required<V>();
  readonly claimId = input.required<string>();
  readonly open = input.required<boolean>();
  readonly close = output<void>();
  protected readonly act = injectAct(() => this.claimId());
  protected readonly ack = signal(false);
  protected readonly reason = signal("");
  protected readonly npr = signal("");
  protected readonly plural = plural;
  protected readonly failing = computed(() => this.v().closure.checklist.filter((x) => !x.ok));
  protected readonly payMissing = computed(() => this.failing().some((x) => x.key === "payment"));
  protected readonly manager = computed(() => this.v().can.close_without_payment);
  protected readonly otherFailing = computed(() => this.failing().filter((x) => x.key !== "payment"));
  protected readonly ok = computed(
    () =>
      !this.otherFailing().length &&
      (!this.payMissing() || (this.manager() && this.npr().trim().length >= 10)) &&
      (!this.v().closure.non_blocking.length || this.ack()),
  );
  protected save() {
    this.act.mutate(
      {
        path: "close",
        body: { acknowledge: this.ack(), reason: this.reason().trim() || null, non_payment_reason: this.npr().trim() || null },
        ok: "Claim closed. The claim pack is ready to download.",
      },
      { onSuccess: () => this.close.emit() },
    );
  }
}

/** <ui-reopen-modal [claimId]="id" [open]="o" (close)="…" /> */
@Component({
  selector: "ui-reopen-modal",
  imports: [Modal, Slot, Button, Field, Problems, LucideLockOpen],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="open()" (close)="close.emit()" title="Reopen the claim">
      <svg slot="icon" lucideLockOpen class="size-5"></svg>
      <ng-container slot="footer">
        <button uiButton variant="ghost" (click)="close.emit()">Cancel</button>
        <button uiButton variant="primary" [disabled]="reason().trim().length < 10" [loading]="act.isPending()" (click)="save()">Reopen</button>
      </ng-container>
      <div class="space-y-4">
        <p class="text-[13px] text-slate-600">The claim unlocks and returns to the closure checks. The closed claim pack stays in the record.</p>
        <ui-field label="Reason" required hint="At least 10 characters. Stored in the audit trail.">
          <textarea class="input min-h-[80px] py-2" [value]="reason()" (input)="reason.set($any($event.target).value)"></textarea>
        </ui-field>
        @if (act.error() != null) {
          <ui-problems [error]="act.error()" />
        }
      </div>
    </ui-modal>
  `,
})
export class ReopenModal {
  readonly claimId = input.required<string>();
  readonly open = input.required<boolean>();
  readonly close = output<void>();
  protected readonly act = injectAct(() => this.claimId());
  protected readonly reason = signal("");
  protected save() {
    this.act.mutate({ path: "reopen", body: { reason: this.reason().trim() }, ok: "Claim reopened: closure checks run again" }, { onSuccess: () => this.close.emit() });
  }
}

/* ---------- the next action ---------- */

/** A text link in the waiting list (React's local `go`). { component: GoLink, inputs: { to, label } }  Host: display: contents. */
@Component({
  selector: "ui-go-link",
  imports: [RouterLink],
  host: { class: "contents" },
  template: `<a [routerLink]="link(to())" class="link shrink-0 text-[12.5px]">{{ label() }}</a>`,
})
export class GoLink {
  readonly to = input.required<string>();
  readonly label = input.required<string>();
  protected readonly link = injectLinkTree();
}

/** What a blocking exception says in the waiting list. { component: BlockText, inputs: { title, amount, stage } } */
@Component({
  selector: "ui-block-text",
  host: { class: "contents" },
  template: `{{ title() }}@if (amount()) {<ng-container>{{ " · " }}<span class="num">{{ money(amount(), true) }}</span></ng-container>}. Blocks approval until it is decided in {{ stage() }}.`,
})
export class BlockText {
  readonly title = input.required<string>();
  readonly amount = input<string | null>();
  readonly stage = input.required<string>();
  protected readonly money = money;
}

const goLink = (to: string, label: string): RenderNode => ({ component: GoLink, inputs: { to, label } });

/** The one workflow step this person can take now, as a Needs you row.
 * <ui-next-step [v]="v" [claimId]="id" [kind]="k" [i]="0" [payee]="p" (submit)… (decide)… (request)… (status)… (closeClaim)… />
 * Host: display: contents (the root is the row). */
@Component({
  selector: "ui-next-step",
  imports: [NeedRow, Button, Slot, Problems, RouterLink, LucideCalculator, LucideSend, LucideBadgeCheck, LucideCircleX, LucideFileDown, LucideLock],
  host: { class: "contents" },
  template: `
    @switch (kind()) {
      @case ("calculate") {
        <li uiNeedRow tone="accent" [i]="i()" [title]="calc() ? 'Recalculate the recommendation' : 'Calculate the recommendation'" [detail]="calcDetail()">
          <ng-container slot="actions">
            <button
              uiButton
              size="sm"
              variant="primary"
              [loading]="act.isPending()"
              [disabled]="!v().live.result"
              (click)="act.mutate({ path: 'settlement/calculate', ok: 'Recommendation calculated and stored' })"
            >
              <svg lucideCalculator class="size-3.5"></svg> {{ calc() ? "Recalculate" : "Calculate" }}
            </button>
          </ng-container>
          @if (act.error() != null) {
            <ui-problems [error]="act.error()" />
          }
        </li>
      }
      @case ("submit") {
        <li uiNeedRow tone="accent" [i]="i()" title="Submit the recommendation for approval" [detail]="money(net(), true) + ' net.' + (acks() ? ' ' + plural(acks(), 'exception') + ' to acknowledge when you submit.' : '') + ' You cannot approve your own recommendation.'">
          <ng-container slot="actions">
            <button uiButton size="sm" variant="primary" (click)="submit.emit()"><svg lucideSend class="size-3.5"></svg> Submit for approval</button>
          </ng-container>
        </li>
      }
      @case ("decide") {
        @if (pending(); as p) {
          @if (calc(); as c) {
            <li uiNeedRow tone="accent" [i]="i()" [title]="'Your decision: ' + p.label.toLowerCase()" [detail]="money(net(), true) + ' net, recommended by ' + (c.created_by ?? '—') + ' ' + date(c.created_at) + '. The steps are under All details.'">
              <ng-container slot="actions">
                <button uiButton size="sm" variant="success" (click)="decide.emit({ level: p.level, label: p.label, action: 'approve' })"><svg lucideBadgeCheck class="size-3.5"></svg> Approve</button>
                <button uiButton size="sm" variant="danger" (click)="decide.emit({ level: p.level, label: p.label, action: 'reject' })"><svg lucideCircleX class="size-3.5"></svg> Reject</button>
                <button uiButton size="sm" variant="secondary" (click)="decide.emit({ level: p.level, label: p.label, action: 'request_info' })">Request information</button>
              </ng-container>
            </li>
          }
        }
      }
      @case ("request") {
        <li uiNeedRow tone="accent" [i]="i()" title="Request the payment" [detail]="money(net(), true) + ' to ' + (payee() ?? 'the insured') + '. The claim settles only when finance confirms the payment.'">
          @if (evidence().length > 0) {
            <span slot="meta" class="text-warn">
              Verify the payment record on file first. <a [routerLink]="link('/claims/' + claimId() + '/supporting?tab=payments')" class="link">Open payments</a>
            </span>
          }
          <ng-container slot="actions">
            <button uiButton size="sm" variant="primary" (click)="request.emit()" [disabled]="evidence().length > 0"><svg lucideSend class="size-3.5"></svg> Request payment</button>
          </ng-container>
        </li>
      }
      @case ("record") {
        @if (moving(); as m) {
          <li uiNeedRow tone="accent" [i]="i()" [detail]="money(m.amount, true) + ' to ' + (m.payee ?? '—') + ' · ' + m.status_label.toLowerCase() + ', requested by ' + (m.requested_by ?? '—') + ' ' + dateTime(m.requested_at) + '.'">
            <ng-container slot="title">Record the payment <span class="mono-id">{{ m.payment_ref }}</span></ng-container>
            <ng-container slot="actions">
              @if (m.status === "requested") {
                <button uiButton size="sm" variant="secondary" (click)="status.emit({ p: m, s: 'sent' })"><svg lucideSend class="size-3.5"></svg> Mark sent</button>
              }
              <button uiButton size="sm" variant="success" (click)="status.emit({ p: m, s: 'confirmed' })"><svg lucideBadgeCheck class="size-3.5"></svg> Confirm paid</button>
              <button uiButton size="sm" variant="ghost" (click)="status.emit({ p: m, s: 'failed' })">Mark failed</button>
              @if (m.status === "requested") {
                <button uiButton size="sm" variant="ghost" (click)="status.emit({ p: m, s: 'cancelled' })">Cancel</button>
              }
            </ng-container>
          </li>
        }
      }
      @case ("report") {
        <li uiNeedRow tone="accent" [i]="i()" title="Generate the final report" detail="The last closure check. The report is recorded in the audit trail, then the claim can be closed.">
          <ng-container slot="actions">
            <button
              uiButton
              size="sm"
              variant="secondary"
              [loading]="act.isPending()"
              (click)="act.mutate({ path: 'report', ok: 'Final report generated and recorded in the audit trail' })"
            >
              <svg lucideFileDown class="size-3.5"></svg> Generate report
            </button>
          </ng-container>
          @if (act.error() != null) {
            <ui-problems [error]="act.error()" />
          }
        </li>
      }
      @case ("close") {
        <li uiNeedRow tone="accent" [i]="i()" title="Close the claim" detail="Every closure check passes. Closing locks the claim: every value becomes read-only, and only a manager can reopen it.">
          <ng-container slot="actions">
            <button uiButton size="sm" variant="dark" (click)="closeClaim.emit()"><svg lucideLock class="size-3.5"></svg> Close claim</button>
          </ng-container>
        </li>
      }
    }
  `,
})
export class NextStep {
  readonly v = input.required<V>();
  readonly claimId = input.required<string>();
  readonly kind = input.required<Next>();
  readonly i = input.required<number>();
  readonly payee = input.required<string | null>();
  readonly submit = output<void>();
  readonly decide = output<Decision>();
  readonly request = output<void>();
  readonly status = output<{ p: PaymentT; s: PayStatus }>();
  readonly closeClaim = output<void>();
  protected readonly act = injectAct(() => this.claimId());
  protected readonly link = injectLinkTree();
  protected readonly money = money;
  protected readonly date = date;
  protected readonly dateTime = dateTime;
  protected readonly plural = plural;
  protected readonly calc = computed(() => this.v().calculation);
  protected readonly net = computed(() => {
    const c = this.calc();
    return (c && !c.stale ? c.result : this.v().live.result)?.net;
  });
  protected readonly pending = computed(() => pendingOf(this.v()));
  protected readonly moving = computed(() => this.v().payments.find((p) => p.status === "requested" || p.status === "sent"));
  protected readonly evidence = computed(() => this.v().payment_evidence.filter((p) => p.status === "unverified"));
  protected readonly acks = computed(() => this.v().live.exceptions.filter((e) => e.treatment === "acknowledge").length);
  protected readonly calcDetail = computed(() => {
    const calc = this.calc();
    const v = this.v();
    return calc?.stale
      ? `The inputs changed after it was calculated (live net ${money(v.live.result?.net, true)}). It cannot be approved or paid until it is recalculated${calc.status === "submitted" || calc.status === "approved" ? " and submitted again; approvals start over" : ""}.`
      : calc
        ? `It was ${calc.status_label.toLowerCase()}. A new calculation is stored with its inputs and steps, then submitted again.`
        : "It is stored with its inputs and every step, so it can be submitted for approval.";
  });
}

/* ---------- page ---------- */

@Component({
  selector: "app-settlement",
  imports: [
    UI,
    StageScreen,
    ReviewList,
    ErrorBox,
    SettleHero,
    Recommendation,
    Approvals,
    Offer,
    Closure,
    PaymentCard,
    Exceptions,
    History,
    NextStep,
    SubmitModal,
    DecideModal,
    RequestPaymentModal,
    PayStatusModal,
    CloseModal,
    ReopenModal,
    LucideLock,
  ],
  host: { class: "contents" },
  template: `
    @if (q.isPending()) {
      <div class="space-y-5">
        <div class="space-y-2">
          <div uiSkeleton class="h-6 w-44"></div>
          <div uiSkeleton class="h-4 w-[30rem] max-w-full"></div>
        </div>
        <div uiSkeleton class="h-[132px]"></div>
        <div uiSkeleton class="h-44"></div>
      </div>
    } @else if (q.error() || !m()) {
      <ui-error-box [error]="q.error()" />
    } @else if (m(); as m) {
      @let v = m.v;
      @let id = m.id;
      <ui-stage-screen
        title="Settlement & Closure"
        [status]="v.stage.status"
        [lead]="m.lead"
        [needsCount]="m.needsCount"
        [progress]="m.progress"
        [allClear]="m.allClear"
        detailsSummary="How the amount is worked out, the payment, closure, every open exception and earlier recommendations"
        [detailsOpen]="detailsOpen()"
        (detailsOpenChange)="detailsOpen.set(!!$event)"
      >
        <section slot="before" uiSettleHero [v]="v"></section>
        @if (m.next; as next) {
          <ul slot="needs">
            <ui-next-step
              [v]="v"
              [claimId]="id"
              [kind]="next"
              [i]="0"
              [payee]="m.payee"
              (submit)="submit.set(true)"
              (decide)="decide.set($event)"
              (request)="pay.set(true)"
              (status)="payStatus.set($event)"
              (closeClaim)="closing.set(true)"
            />
          </ul>
        }
        <ui-review-list slot="list" [claimId]="id" [groups]="m.groups" [canAct]="m.canAct" [quick]="m.quick" [waiting]="m.waiting" />
        <div slot="after" class="space-y-4">
          <ui-approvals [v]="v" />
          <ui-offer [v]="v" [claimId]="id" [canAct]="m.canAct" />
        </div>
        <ng-container slot="details">
          <div class="grid items-stretch gap-4 lg:grid-cols-12">
            <div class="min-w-0 lg:col-span-7">
              <ui-recommendation [v]="v" [claimId]="id" (submit)="submit.set(true)" (decide)="decide.set($event)" />
            </div>
            <div class="flex min-w-0 flex-col gap-4 lg:col-span-5">
              <ui-payment-card [v]="v" (request)="pay.set(true)" (status)="payStatus.set($event)" />
              <ui-closure [v]="v" [claimId]="id" (closeClaim)="closing.set(true)" (reopen)="reopening.set(true)" />
            </div>
          </div>
          <ui-exceptions [v]="v" [claimId]="id" />
          <ui-history [v]="v" />
        </ng-container>
        @if (v.locked && v.can.reopen) {
          <p slot="bar" class="flex items-center justify-center gap-2 text-xs text-fg-3">
            <svg lucideLock class="size-3.5" aria-hidden="true"></svg> Need to change something?
            <button type="button" class="link" (click)="reopening.set(true)">Reopen the claim</button>
          </p>
        }
      </ui-stage-screen>

      <ui-submit-modal [v]="v" [claimId]="id" [open]="submit()" (close)="submit.set(false)" />
      <ui-decide-modal [v]="v" [claimId]="id" [d]="decide()" (close)="decide.set(null)" />
      <ui-request-payment-modal [v]="v" [claimId]="id" [open]="pay()" [payee]="m.payee" (close)="pay.set(false)" />
      <ui-pay-status-modal [claimId]="id" [target]="payStatus()" (close)="payStatus.set(null)" />
      <ui-close-modal [v]="v" [claimId]="id" [open]="closing()" (close)="closing.set(false)" />
      <ui-reopen-modal [claimId]="id" [open]="reopening()" (close)="reopening.set(false)" />
    }
  `,
})
export class Settlement {
  private readonly claim = injectClaim();
  protected readonly q = injectQuery(() => {
    const id = this.claim().id;
    return { queryKey: ["claim", id, "settlement"], queryFn: () => api.get<SettlementViewT>(`/api/claims/${id}/settlement`) };
  });
  protected readonly submit = signal(false);
  protected readonly decide = signal<Decision | null>(null);
  protected readonly pay = signal(false);
  protected readonly payStatus = signal<{ p: PaymentT; s: PayStatus } | null>(null);
  protected readonly closing = signal(false);
  protected readonly reopening = signal(false);
  protected readonly detailsOpen = signal(false);

  protected readonly m = computed(() => {
    const v = this.q.data() as V | undefined;
    if (!v) return null;
    const c = this.claim();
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
            panel: { component: BridgeProof, inputs: { r, claimId: c.id, doc: "Settlement letter" } },
            how: { component: FindingHow, inputs: { f } },
          }),
        ];
      }),
    };
    const reads = v.locked ? null : readingsGroup(c.id, st);
    const groups = [letter, ...(reads ? [reads] : [])].filter((g) => g.rows.length);
    const here = new Set(letter.rows.map((r) => r.key)); // a blocker that is a row on this page is decided in the list, not waited for
    const waiting: WaitingVM[] = [
      ...issues.map((x) => ({ key: x.code, text: x.text, link: x.link ? goLink(`/claims/${c.id}/${x.link}`, "Open") : undefined })),
      ...(v.locked
        ? []
        : blocking
            .filter((e) => !here.has(e.finding_id))
            .map((e) => ({
              key: e.finding_id,
              text: { component: BlockText, inputs: { title: e.title, amount: e.amount, stage: e.stage_label } } as RenderNode,
              link: goLink(`/claims/${c.id}/${stageRoute(e.stage)}?item=${encodeURIComponent(e.finding_id)}`, stageShort(e.stage)),
            }))),
      ...letterRows.filter((r) => !r.finding).map((r) => ({ key: `letter-${r.key}`, text: `Settlement letter, ${r.label}: waiting for the rules to record this line.` })),
    ];
    const openRows = groups.reduce((n, g) => n + g.rows.filter((r) => r.open).length, 0);
    return {
      v,
      id: c.id,
      payee: c.insured_name,
      lead,
      next,
      groups,
      waiting,
      progress: stageProgress(c.stages, "settlement"),
      quick: quickOn(c.stages),
      canAct: !v.locked && v.can.recommend,
      // the heading stays while the workflow step waits, even with every letter line decided
      needsCount: openRows + (next ? 1 : 0),
      allClear: v.locked ? null : waitingOn ? `Nothing here needs you. Waiting for ${waitingOn}.` : "Nothing here needs you right now.",
    };
  });
}
