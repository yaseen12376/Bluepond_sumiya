import { Component, computed, input, signal } from "@angular/core";
import { date, money, plural } from "../../lib/format";
import type { BridgeRowT, SolVersionT } from "../../lib/types/settlement";
import { BridgeProof, BridgeTable } from "../../components/finance";
import { SourceButton } from "../../components/Evidence";
import { injectCanStage, isDone, StageBar } from "../../components/StageControls";
import { StageScreen } from "../../components/StageScreen";
import { FindingHow, ReviewList } from "../../components/reviewlist/ReviewList";
import { findingRow, firstSentence, quickOn, readingsGroup, stageProgress, type ReviewGroupVM, type WaitingVM } from "../../components/reviewlist/model";
import { injectSolView } from "../../queries/settlement";
import { cx } from "../../ui/cx";
import { UI } from "../../ui/index";
import { injectClaim } from "./claim-context";

/* frontend/src/pages/claim/Sol.tsx.
 *
 * Stage 6, Statement of Loss (PRD v2.1 §13). The latest version is reconciled line by line to the app's own figures. */

const STATUS_LABEL: Record<string, string> = { draft: "Draft", preliminary: "Preliminary", approved: "Approved", final: "Final", revised: "Revised" };

/** The statement's status in words. */
export const solStatus = (s: string | null | undefined, fallback: string | null | undefined = "—") => (s ? STATUS_LABEL[s] : (fallback ?? "—"));

/** <section uiVersions> content: the version history card. <ui-sol-versions [versions]="v.versions" /> */
@Component({
  selector: "ui-sol-versions",
  imports: [UI, SourceButton],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard title="Version history" subtitle="The latest version is the one reconciled; earlier versions are kept as superseded" flush>
      <div class="overflow-x-auto">
        <table class="w-full min-w-[640px] text-left text-[13px]">
          <thead class="border-b border-line text-[11.5px] tracking-wide text-fg-3 uppercase">
            <tr>
              <th class="px-5 py-2 font-medium">Version</th>
              <th class="px-3 py-2 font-medium">Date</th>
              <th class="px-3 py-2 font-medium">Status</th>
              <th class="px-3 py-2 text-right font-medium">Estimate amount</th>
              <th class="px-3 py-2 text-right font-medium">Net payable</th>
              <th class="px-5 py-2 font-medium">Source</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-line">
            @for (v of versions(); track v.document_id) {
              <tr [class]="rowCls(v)">
                <td class="px-5 py-2.5">
                  <span class="font-medium text-fg">{{ v.label }}</span>
                  {{ " " }}
                  @if (v.latest) {
                    <span uiPill tone="green">Latest</span>
                  } @else {
                    <span uiPill tone="slate">Superseded</span>
                  }
                </td>
                <td class="px-3 py-2.5">{{ date(v.date) }}</td>
                <td class="px-3 py-2.5">{{ v.status ? STATUS_LABEL[v.status] : (v.version_text ?? "—") }}</td>
                <td class="num px-3 py-2.5 text-right">
                  {{ money(v.basis, true) }}@if (v.estimate_version) {
                    <span class="ml-1.5 text-[11px] text-fg-3">estimate {{ v.estimate_version }}</span>
                  }
                </td>
                <td class="num px-3 py-2.5 text-right">{{ money(v.net, true) }}</td>
                <td class="px-5 py-2.5">
                  <ui-source-button [refs]="v.refs" [documentId]="v.document_id" [title]="'Statement of Loss ' + v.label" [value]="v.net" />
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    </section>
  `,
})
export class SolVersions {
  readonly versions = input.required<SolVersionT[]>();
  protected readonly money = money;
  protected readonly date = date;
  protected readonly STATUS_LABEL = STATUS_LABEL;
  protected rowCls(v: SolVersionT) {
    return cx(v.superseded && "text-fg-3");
  }
}

/** The notice "Which statement is the latest?". { component: SolLatest, inputs: { text } }  Host: display: contents. */
@Component({
  selector: "ui-sol-latest",
  host: { class: "contents", "[attr.title]": "null" },
  template: `<span class="font-medium text-fg">Which statement is the latest?</span> {{ text() }}`,
})
export class SolLatest {
  readonly text = input.required<string>();
}

@Component({
  selector: "app-sol",
  imports: [UI, StageScreen, StageBar, ReviewList, BridgeTable, SolVersions],
  host: { class: "contents" },
  template: `
    @if (q.isPending()) {
      <div class="block space-y-5">
        <div uiSkeleton class="h-6 w-56"></div>
        <div uiSkeleton class="h-4 w-[30rem] max-w-full"></div>
        <div uiSkeleton class="h-48"></div>
      </div>
    } @else if (m(); as m) {
      <ui-stage-screen
        title="Statement of Loss"
        [status]="m.v.stage.status"
        [lead]="m.lead"
        [needsCount]="m.needsCount"
        [progress]="m.progress"
        [allClear]="m.done ? null : m.latest ? 'Nothing here needs you. ' + m.v.counts.pass + ' lines pass' + (m.unable.length ? ', ' + m.unable.length + ' could not be verified' : '') + '.' : 'No Statement of Loss to review yet.'"
        [figureCols]="4"
        detailsSummary="Every line of the bridge, the version history and how participation is treated"
        [detailsOpen]="detailsOpen()"
        (detailsOpenChange)="detailsOpen.set(!!$event)"
      >
        <ng-container slot="list">
          <ui-review-list [claimId]="m.claim.id" [groups]="m.groups" [canAct]="m.canAct" [quick]="m.quick" [waiting]="m.waiting" />
        </ng-container>
        @if (m.latest; as latest) {
          <ng-container slot="figures">
            <div uiFigure [i]="0" label="SOL net payable" [sub]="latest.label + ' · ' + date(latest.date)">
              <span slot="value"><span uiAmount [value]="money(latest.net, true)"></span></span>
            </div>
            <div uiFigure [i]="1" label="Net rebuilt by the app" sub="From the estimate, policy and payments">
              <span slot="value" [class]="m.net?.app ? '' : 'text-fg-3'">
                @if (m.net?.app) {
                  <span uiAmount [value]="money(m.net!.app, true)"></span>
                } @else {
                  —
                }
              </span>
            </div>
            <div uiFigure [i]="2" label="Difference" [sub]="m.net?.status === 'pass' ? 'None beyond $1.00' : 'SOL minus the app\\'s net'">
              <span slot="value" [class]="m.net?.difference ? '' : 'text-fg-3'">
                @if (m.net?.difference) {
                  <span uiAmount [value]="money(m.net!.difference, true)"></span>
                } @else {
                  —
                }
              </span>
            </div>
            <div uiFigure [i]="3" label="Lines" [value]="m.v.counts.pass + ' / ' + m.v.bridge.length" [sub]="m.v.counts.flag + ' flag · ' + m.v.counts.review + ' review · ' + m.v.counts.unable + ' unable'"></div>
          </ng-container>
        }
        @if (m.latest; as latest) {
          <ng-container slot="details">
            <section
              uiCard
              title="Bridge: estimate to net payable"
              [subtitle]="'Statement of Loss ' + latest.label + ' against ' + (m.v.estimate ? 'estimate ' + m.v.estimate.label : 'the estimate') + ', the policy and the payment records'"
              flush
            >
              <ui-bridge-table [rows]="m.v.bridge" [claimId]="m.claim.id" [canAct]="m.canAct" />
            </section>
            @if (m.v.participation && m.v.participation.pct != null) {
              <p class="rounded-xl bg-surface px-4 py-3 text-[13px] text-fg-2 shadow-[var(--shadow-card)]">
                <span class="font-medium text-fg">Participation {{ m.v.participation.pct }}%.</span> {{ m.v.participation.note }}
              </p>
            }
            <ui-sol-versions [versions]="m.v.versions" />
          </ng-container>
        }
        <ng-container slot="bar">
          <ui-stage-bar
            [claimId]="m.claim.id"
            stage="sol"
            [status]="m.v.stage.status"
            [completedAt]="m.v.stage.completed_at"
            [note]="m.v.stage.note"
            [locked]="m.claim.locked"
            [progress]="m.progress"
          >
            @if (m.hint; as h) {
              <span slot="hint" [class]="h.cls">{{ h.text }}</span>
            }
          </ui-stage-bar>
        </ng-container>
      </ui-stage-screen>
    } @else {
      <ui-error-box [error]="q.error()" />
    }
  `,
})
export class Sol {
  protected readonly claim = injectClaim();
  private readonly canStage = injectCanStage(() => "sol");
  protected readonly q = injectSolView(() => this.claim().id);
  protected readonly detailsOpen = signal(false);
  protected readonly money = money;
  protected readonly date = date;

  protected readonly m = computed(() => {
    const v = this.q.data();
    if (this.q.error() || !v) return null;
    const c = this.claim();
    const canAct = this.canStage() && v.can_review && !c.locked;
    const exceptions = v.bridge.filter((r) => r.status === "flag" || r.status === "review");
    const unable = v.bridge.filter((r) => r.status === "unable");
    const net = v.bridge.find((r) => r.key === "net");
    const latest = v.latest;
    const done = isDone(v.stage.status);

    // calm review (2 Dec 2026): one row per line that differs, decided as its finding; the server's count for the stage
    // (the tracker and the sign-off bar read it too) is these rows plus the statement's readings. Which statement is the
    // latest is a check of the ledger, not a decision, so it waits outside the count, as a line whose finding the rules
    // have not written yet does.
    const st = c.stages.find((x) => x.key === "sol");
    const lines: ReviewGroupVM = {
      key: "bridge",
      label: "Lines that differ from the app",
      shared: "Each line of the Statement of Loss against the app's own figures: the estimate, the policy and the payment records.",
      rows: exceptions.flatMap((r: BridgeRowT) => {
        const f = r.finding;
        if (!f) return [];
        return [
          findingRow(f, {
            tone: r.status === "flag" ? "danger" : "warn",
            name: r.label,
            full: `${r.label}: ${r.reason}`,
            reason: firstSentence(r.reason),
            deduct: false, // a Statement of Loss line is not leakage
            panel: { component: BridgeProof, inputs: { r, claimId: c.id, doc: "Statement of Loss" } },
            how: { component: FindingHow, inputs: { f } },
          }),
        ];
      }),
    };
    const reads = readingsGroup(c.id, st);
    const groups = [lines, ...(reads ? [reads] : [])].filter((g) => g.rows.length);
    const waiting: WaitingVM[] = [
      ...(v.ambiguity ? [{ key: "latest", text: { component: SolLatest, inputs: { text: v.ambiguity } } }] : []),
      ...exceptions.filter((r) => !r.finding).map((r) => ({ key: r.key, text: `${r.label}: waiting for the rules to record this line.` })),
    ];
    const progress = stageProgress(c.stages, "sol");
    const openRows = groups.reduce((n, g) => n + g.rows.filter((r) => r.open).length, 0);
    const readN = (st?.readings ?? []).reduce((n, d) => n + d.n, 0);
    const lineN = (progress ? progress.open : openRows) - readN;
    const needsCount = openRows;

    const lead = !latest
      ? "No Statement of Loss has been received. When one is uploaded and read, its bridge is compared with the estimate, the policy and the payment records."
      : [
          `Statement of Loss ${latest.label}${latest.status ? ` (${STATUS_LABEL[latest.status].toLowerCase()})` : ""}${v.versions.length > 1 ? `, ${plural(v.versions.length - 1, "earlier version")} superseded` : ""}.`,
          lineN > 0
            ? `${plural(lineN, "line")} ${lineN === 1 ? "differs" : "differ"} from the app's own figures and ${lineN === 1 ? "needs" : "need"} a decision.`
            : exceptions.length > 0
              ? "Every line that differs from the app's own figures is decided."
              : "Every line agrees with the app's own figures.",
          readN > 0 && `${plural(readN, "reading")} of the statement to check.`,
          unable.length > 0 && `${plural(unable.length, "line")} could not be verified.`,
        ]
          .filter(Boolean)
          .join(" ");

    const hint =
      progress && progress.total > 0
        ? unable.length > 0
          ? { cls: "text-fg-3", text: `· ${plural(unable.length, "line")} could not be verified` }
          : null
        : {
            cls: cx(openRows ? "text-warn" : "text-fg-2"),
            text: !latest ? "No Statement of Loss received" : openRows ? `${plural(openRows, "line")} to decide` : "Every line agrees or is decided",
          };
    return { v, claim: c, canAct, unable, net, latest, done, groups, waiting, progress, needsCount, lead, hint, quick: quickOn(c.stages) };
  });
}
