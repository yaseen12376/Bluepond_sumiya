import { Component, computed, effect, inject, input, signal, untracked } from "@angular/core";
import { Router } from "@angular/router";
import { injectQuery } from "@tanstack/angular-query";
import { api } from "../../lib/api";
import { titleCase } from "../../lib/format";
import { STEPS, stepOf } from "../../lib/stages";
import type { ClaimDetail } from "../../lib/types";
import { AUDIT_LABEL, dd, stCls } from "../fmt";
import { CasIcon } from "../icons";
import { Lens } from "../lens";
import { errText } from "../ui";
import { CasUpload } from "../upload";
import { CasStageSettlement } from "./settlement";
import { CasStageAr, CasStageEst, CasStageIcr, CasStageInv } from "./stages";

/* The prototype's claim workspace (header + stageTracker + the five stage views). The viewed stage is in the address
 * (/claims/:id/:step) so a link or Back lands on the same stage; with no step it opens the claim's current stage, as the
 * file opens a claim on its Audit Stage. The tracker marks the stages before the viewed one done, as the file does. */

/** The file's five stage names with their address words. */
const ROUTES = ["initial-review", "adjuster", "estimate", "invoices", "settlement"] as const;

@Component({
  selector: "cas-claim",
  imports: [CasIcon, CasUpload, CasStageIcr, CasStageAr, CasStageEst, CasStageInv, CasStageSettlement],
  host: { class: "contents" },
  template: `
    @if (q.isError()) {
      <div class="card na">{{ errText(q.error()) }}</div>
    } @else if (q.data(); as c) {
      <div class="chead">
        <button class="ic bare" type="button" aria-label="Back to workbench" (click)="back()"><cas-i n="back" /></button>
        <h1>{{ c.id }}</h1>
        @if (status(c); as s) {
          <span [class]="'chip ' + stCls(s)">{{ s }}</span>
        }
        <div style="margin-left:auto">
          <button class="btn o" type="button" (click)="upload.set(true)"><cas-i n="upload" /> Upload Documents</button>
        </div>
      </div>
      <div class="track">
        @for (s of steps; track s.key; let i = $index) {
          <button class="step" type="button" [class.done]="i < cur()" [class.cur]="i === cur()" (click)="go(i)">
            <span class="dot">
              @if (i <= cur()) {
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3.2"><path d="m5 12 5 5 9-10" /></svg>
              }
            </span>
            <span>{{ s.label }}</span>
          </button>
        }
      </div>
      <div class="meta">
        <div><small>Insured Name</small><b>{{ c.insured_name || "-" }}</b></div>
        <div><small>Date of Loss</small><b>{{ dd(c.loss_date) }}</b></div>
        <div><small>Cause of Loss</small><b>{{ cause(c) }}</b></div>
        <div><small>Policy Number</small><b>{{ c.policy_number || "-" }}</b></div>
        <div><small>Loss Location</small><span style="font-weight:500">{{ c.property_address || "-" }}</span></div>
      </div>
      @switch (cur()) {
        @case (0) {
          <cas-stage-icr [claim]="c" />
        }
        @case (1) {
          <cas-stage-ar [claim]="c" />
        }
        @case (2) {
          <cas-stage-est [claim]="c" />
        }
        @case (3) {
          <cas-stage-inv [claim]="c" />
        }
        @case (4) {
          <cas-stage-settlement [claim]="c" />
        }
      }
      @if (upload()) {
        <cas-upload [claimNo]="c.id" (closed)="upload.set(false)" />
      }
    }
  `,
})
export class CasClaim {
  /** route params (withComponentInputBinding) */
  readonly id = input.required<string>();
  readonly step = input<string | undefined>(undefined);

  private readonly router = inject(Router);
  private readonly lens = inject(Lens);
  protected readonly steps = STEPS;
  protected readonly upload = signal(false);
  protected readonly dd = dd;
  /** "theft" as the file's "Hail" */
  /** the cause as written, else the loss type; first letter capital for display only (the stored text is unchanged) */
  protected cause(c: { cause_of_loss?: string | null; loss_type?: string | null }) {
    const t = (c.cause_of_loss || "").trim();
    return t ? t[0].toUpperCase() + t.slice(1) : c.loss_type ? titleCase(c.loss_type) : "-";
  }
  protected readonly stCls = stCls;
  protected readonly errText = errText;

  protected readonly q = injectQuery(() => ({
    queryKey: ["claim", this.id()],
    queryFn: () => api.get<ClaimDetail>(`/api/claims/${this.id()}`),
    refetchInterval: 20_000,
  }));

  /** the viewed stage: the address's, else the claim's current stage */
  protected readonly cur = computed(() => {
    const i = ROUTES.indexOf((this.step() ?? "") as (typeof ROUTES)[number]);
    if (i >= 0) return i;
    const c = this.q.data();
    if (!c) return 0;
    const s = stepOf(c.current_stage);
    if (s) return STEPS.indexOf(s);
    return c.status === "closed" ? 4 : 0;
  });

  constructor() {
    // The file closes the Lens whenever the viewed stage changes.
    effect(() => {
      this.cur();
      this.id();
      untracked(() => this.lens.close());
    });
  }

  protected status(c: ClaimDetail): string {
    return c.audit_status ? AUDIT_LABEL[c.audit_status] : c.status_label;
  }

  protected go(i: number) {
    void this.router.navigateByUrl(`/claims/${this.id()}/${ROUTES[i]}`);
  }

  protected back() {
    void this.router.navigateByUrl("/workbench").then(() => scrollTo(0, 0));
  }
}
