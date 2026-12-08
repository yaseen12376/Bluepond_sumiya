import { Component, computed, inject, input, signal } from "@angular/core";
import { injectQuery } from "@tanstack/angular-query";
import { api } from "../../lib/api";
import type { ClaimDetail, FindingT, FinancialsViewT, StageCheckT } from "../../lib/types";
import type { ReportsViewT, ReportView } from "../../lib/types/adjuster";
import type { EstimateReviewT } from "../../lib/types/estimate";
import { injectIcr } from "../../queries/icr";
import { usd } from "../fmt";
import { CasIcon } from "../icons";
import { Lens } from "../lens";
import { CasReviewBlock, injectChecks, injectDocs, injectFindings, isDecided } from "../review";
import { CasRuleChecks } from "./rulechecks";

/* The prototype's four review stages (stICR, stAR, stEST, stINV): an overview card ("ov") of the server's figures in
 * the file's words, then the stage's review block. Figures are Decimal strings from the server, only re-printed. */

/** The file's "ov" card: a title, then one paragraph or a row of metrics. */
@Component({
  selector: "cas-ov",
  imports: [CasIcon],
  host: { class: "contents" },
  template: `
    <div class="ov">
      <div class="ttl"><cas-i n="doc" [s]="26" /><span>{{ title() }}</span></div>
      @if (para(); as p) {
        <p>{{ p }}</p>
      } @else {
        @for (m of metrics(); track m[0]) {
          <div class="m">
            <div><small>{{ m[0] }}</small><b [title]="m[1]">{{ m[1] }}</b></div>
          </div>
        }
      }
    </div>
  `,
})
export class CasOv {
  readonly title = input.required<string>();
  readonly para = input<string | null>(null);
  readonly metrics = input<[string, string][]>([]);
}

/* ---------- shared reads ---------- */

function injectReports(claimId: () => string) {
  return injectQuery(() => ({
    queryKey: ["claim", claimId(), "adjuster", "reports"],
    queryFn: () => api.get<ReportsViewT>(`/api/claims/${claimId()}/adjuster/reports`),
    enabled: !!claimId(),
    staleTime: 30_000,
  }));
}

/** The latest adjuster report (the server marks it; else the last in sequence). */
function latestReport(r: ReportsViewT | undefined): ReportView | null {
  const all = r?.reports ?? [];
  return all.find((x) => x.status === "latest") ?? all[all.length - 1] ?? null;
}

/** The file's "2 (AR-1, AR-2)"; past three reports, the first and last ("9 (AR-1 – AR-9)") so the tile holds it. */
function arList(seqs: number[]): string {
  if (!seqs.length) return "0";
  const tags = seqs.map((n) => `AR-${n}`);
  return `${seqs.length} (${tags.length > 3 ? `${tags[0]} – ${tags[tags.length - 1]}` : tags.join(", ")})`;
}

/** The file's "2 (Original, Revised)": the first estimate and its revisions. */
function estList(n: number): string {
  if (!n) return "0";
  if (n === 1) return "1 (Original)";
  return n === 2 ? "2 (Original, Revised)" : `${n} (Original, ${n - 1} Revised)`;
}

const WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];
const inWords = (n: number) => WORDS[n] ?? String(n);

/* ---------- Initial Claim Review ---------- */

/** The ICR documents in the file's order and words ("the FNOL, policy binder, SOV and endorsement"). */
const ICR_DOCS: [string, string, string][] = [
  ["fnol", "FNOL", "FNOLs"],
  ["policy", "policy", "policies"],
  ["sov", "SOV", "SOVs"],
  ["endorsement", "endorsement", "endorsements"],
];

function joinAnd(xs: string[]): string {
  return xs.length < 2 ? (xs[0] ?? "") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`;
}

@Component({
  selector: "cas-stage-icr",
  imports: [CasOv, CasReviewBlock],
  host: { class: "contents" },
  template: `
    <cas-ov title="Claim Overview" [para]="para()" />
    <div class="card rev">
      <cas-review-block [claimId]="claim().id" [stages]="['initial_review']" title="Initial Claim Review" [badge]="true" />
    </div>
  `,
})
export class CasStageIcr {
  readonly claim = input.required<ClaimDetail>();
  private readonly docs = injectDocs(() => this.claim().id);
  private readonly findings = injectFindings(() => this.claim().id);

  /** The file's three sentences, each from the server's facts: what arrived, whether an adjuster reported, and how many
   *  of this stage's discrepancies are still open. */
  protected readonly para = computed(() => {
    const c = this.claim();
    const all = this.docs.data();
    if (!all) return null;
    const docs = all.filter((d) => d.active !== false);
    // a claim with no files was never reviewed: say so, not that documents arrived and passed the checklist
    if (!docs.length) return "No documents have been received for this claim yet.";
    const n = (t: string) => docs.filter((d) => d.doc_type === t).length;
    const got = ICR_DOCS.filter(([t]) => n(t) > 0).map(([t, one, many]) => (n(t) > 1 ? many : one));
    // the short loss type ("water", "hail"), as the file's "a hail loss"; the cause is a sentence of its own
    const loss = (c.loss_type || "").toLowerCase();
    const a = /^[aeiou]/.test(loss) ? "an" : "a";
    const s1 =
      `We received the ${got.length ? joinAnd(got) : "documents"} for ${loss ? `${a} ${loss}` : "a"} loss` +
      (c.property_address ? ` at ${c.property_address}.` : ".");
    const s2 = n("adjuster_report") > 0 ? " The claim has been assigned to an adjuster for loss assessment." : "";
    const open = (this.findings.data() ?? []).filter((f) => f.stage === "initial_review" && !isDecided(f.status)).length;
    const s3 =
      ` An initial review against the audit checklist identified ${inWords(open)} ` +
      (open === 1 ? "discrepancy that requires attention." : "discrepancies that require attention.");
    return s1 + s2 + s3;
  });
}

/* ---------- Adjuster Report ---------- */

@Component({
  selector: "cas-stage-ar",
  imports: [CasOv, CasReviewBlock],
  host: { class: "contents" },
  template: `
    <cas-ov title="Adjuster Report Overview" [metrics]="metrics()" />
    <div class="card rev">
      <cas-review-block [claimId]="claim().id" [stages]="['adjuster']" title="Adjuster Report – Review" [badge]="true" />
    </div>
  `,
})
export class CasStageAr {
  readonly claim = input.required<ClaimDetail>();
  private readonly reports = injectReports(() => this.claim().id);
  // the server's report fields carry no deductible; the policy's, as the Initial Claim Review read it, is the one that applies
  private readonly icr = injectIcr(() => this.claim().id);

  protected readonly metrics = computed<[string, string][]>(() => {
    const all = this.reports.data()?.reports ?? [];
    const last = latestReport(this.reports.data());
    const who = last?.adjuster;
    return [
      // "-" until the reports arrive, so a slow read never shows as "No" / "0"
      ["Adjuster Assigned", !this.reports.data() ? "-" : all.length ? (who ? `Yes — ${who}` : "Yes") : "No"],
      ["Adjuster Reports", !this.reports.data() ? "-" : arList(all.map((r) => r.seq))],
      ["Estimated Loss", usd(last?.estimate_of_loss.value)],
      ["Deductible", usd(this.icr.data()?.header?.deductible?.value)],
    ];
  });
}

/* ---------- Estimate Report ---------- */

@Component({
  selector: "cas-stage-est",
  imports: [CasOv, CasReviewBlock, CasRuleChecks, CasIcon],
  host: { class: "contents" },
  template: `
    <cas-ov title="Estimate Report Overview" [metrics]="metrics()" />
    <div class="tabs">
      <button class="tab" [class.on]="tab() === 'rules'" type="button" (click)="setTab('rules')"><cas-i n="img" [s]="18" /> Rule Checks</button>
      <button class="tab" [class.on]="tab() === 'review'" type="button" (click)="setTab('review')"><cas-i n="clip" [s]="18" /> Review</button>
    </div>
    <div class="card rev" style="border-top-left-radius:0">
      @if (tab() === "review") {
        <div class="rvh">
          <cas-i n="clip" [s]="40" />
          <div>
            <h2>Review</h2>
            <p>Comprehensive review of the estimate, documents and supporting evidence.</p>
          </div>
          <div class="cs">
            <span class="cnt c-p">☰ {{ nFlag() + nVer() }} Checks</span>
            <span class="cnt c-i"><cas-i n="warn" [s]="16" /> {{ nFlag() }} Flagged</span>
            <span class="cnt c-v"><cas-i n="ok" [s]="16" /> {{ nVer() }} Verified</span>
          </div>
        </div>
        <cas-review-block [claimId]="claim().id" [stages]="['estimate']" layout="one" [startOpen]="true" />
      } @else {
        <cas-rule-checks [claimId]="claim().id" />
      }
    </div>
  `,
})
export class CasStageEst {
  readonly claim = input.required<ClaimDetail>();
  /** the file opens on Review */
  protected readonly tab = signal<"rules" | "review">("review");
  private readonly lens = inject(Lens);
  /** the file closes the Lens on every Rule Checks / Review switch */
  protected setTab(t: "rules" | "review") {
    this.tab.set(t);
    this.lens.close();
  }
  /* the header's counts, from the same cached reads the review block shows */
  private readonly findings = injectFindings(() => this.claim().id);
  private readonly checks = injectChecks(() => this.claim().id, () => "estimate");
  protected readonly nFlag = computed(() => (this.findings.data() ?? []).filter((f) => f.stage === "estimate").length);
  protected readonly nVer = computed(() => this.checks.data()?.passed.length ?? 0);
  private readonly reports = injectReports(() => this.claim().id);
  private readonly est = injectQuery(() => ({
    queryKey: ["claim", this.claim().id, "estimate-review", "", ""],
    queryFn: () => api.get<EstimateReviewT>(`/api/claims/${this.claim().id}/estimate-review`),
    staleTime: 30_000,
  }));

  protected readonly metrics = computed<[string, string][]>(() => {
    const e = this.est.data();
    const v = e?.versions ?? [];
    const t = e?.totals;
    return [
      ["Estimate Reports", !e ? "-" : estList(v.length)],
      ["Estimated Loss (RCV)", usd(t?.rcv.value)],
      ["Adjuster Estimate", usd(latestReport(this.reports.data())?.estimate_of_loss.value)],
      ["Deductible", usd(t?.deductible.value)],
      ["ACV", usd(t?.acv.value)],
    ];
  });
}

/* ---------- Invoices ---------- */

/** The invoice checks that need the estimate (quantities, prices, scope, reconciliation); every other invoice check works
 *  from the invoices alone (duplicates, totals, pay applications, payments, documentation standards). */
const VS_ESTIMATE = /^FIN\.(quantity|price|out_of_scope|separate_scope|reconcile)\b/;
const vsEst = (code: string) => VS_ESTIMATE.test(code);

@Component({
  selector: "cas-stage-inv",
  imports: [CasOv, CasReviewBlock],
  host: { class: "contents" },
  template: `
    <cas-ov title="Invoices Overview" [metrics]="metrics()" />
    <div class="tabs">
      <button class="tab" [class.on]="tab() === 0" type="button" (click)="go(0, s0)">Invoice-to-Invoice Review</button>
      <button class="tab" [class.on]="tab() === 1" type="button" (click)="go(1, s1)">Invoice vs Estimate Review</button>
    </div>
    <div class="card rev" #s0 id="sec0" style="border-top-left-radius:0" [style.box-shadow]="tab() === 0 ? '0 0 0 2px #e3dcff' : null">
      <h2 style="font-size:17px">Invoice-to-Invoice Review <span class="demo" style="font-weight:400">Works without an estimate</span></h2>
      <cas-review-block [claimId]="claim().id" [stages]="['supporting']" [pickFinding]="notEstF" [pickCheck]="notEstC" />
    </div>
    <div class="card rev" #s1 id="sec1" [style.box-shadow]="tab() === 1 ? '0 0 0 2px #e3dcff' : null">
      <h2 style="font-size:17px">
        Invoice vs Estimate Review
        @if (estLabel(); as l) {
          <span class="demo" style="font-weight:400">{{ l }}</span>
        }
      </h2>
      <cas-review-block [claimId]="claim().id" [stages]="['supporting']" [pickFinding]="estF" [pickCheck]="estC" />
    </div>
  `,
})
export class CasStageInv {
  readonly claim = input.required<ClaimDetail>();
  protected readonly tab = signal(0);
  private readonly fin = injectQuery(() => ({
    queryKey: ["claim", this.claim().id, "financials"],
    queryFn: () => api.get<FinancialsViewT>(`/api/claims/${this.claim().id}/financials`),
    staleTime: 30_000,
  }));

  protected readonly estF = (f: FindingT) => vsEst(f.code);
  protected readonly notEstF = (f: FindingT) => !vsEst(f.code);
  protected readonly estC = (c: StageCheckT) => vsEst(c.check_id);
  protected readonly notEstC = (c: StageCheckT) => !vsEst(c.check_id);

  protected readonly estLabel = computed(() => {
    const f = this.fin.data();
    return f?.summary.estimate.label ?? f?.estimate_label ?? null;
  });

  protected readonly metrics = computed<[string, string][]>(() => {
    const f = this.fin.data();
    const inv = f?.invoices ?? [];
    const vendors = new Set(inv.map((i) => (i.vendor ?? "").trim().toLowerCase()).filter(Boolean));
    return [
      ["Invoices Received", f ? String(inv.length) : "-"],
      ["Vendors", f ? String(vendors.size) : "-"],
      ["Total Invoiced", usd(f?.summary.invoiced.submitted)],
      ["Linked Estimate", usd(f?.summary.estimate.rcv)],
    ];
  });

  protected go(i: number, el: HTMLElement) {
    this.tab.set(i);
    el.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}
