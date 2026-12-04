import { NgTemplateOutlet } from "@angular/common";
import { Component, computed, input, output } from "@angular/core";
import { LucideDownload, LucideScale } from "@lucide/angular";
import { date, money } from "../../lib/format";
import type { EstimateReviewT, TotalT } from "../../lib/types/estimate";
import { estimateXlsxUrl } from "../../queries/estimate";
import { btnClass } from "../../ui/cx";
import { UI } from "../../ui/index";
import { SourceButton } from "../Evidence";

/* frontend/src/components/estimate/EstimateHeader.tsx. React's `onVersion` / `onCompare` are the outputs `version` /
 * `compare` (each emits the label). */

/** The estimate header (PRD v2.1 §11.1, §11.8): version picker, the headline totals with recoverable and non-recoverable
 * depreciation kept apart, and the Estimate of Loss comparison. Values are the estimate summary's, never the adjuster's scalar.
 * <ui-estimate-header [d]="rv" (version)="…($event)" (compare)="…($event)" /> */
@Component({
  selector: "ui-estimate-header",
  imports: [UI, NgTemplateOutlet, SourceButton, LucideDownload, LucideScale],
  host: { class: "block space-y-3", "[attr.title]": "null" },
  template: `
    <div class="card flex flex-wrap items-center gap-x-5 gap-y-3 px-5 py-3.5">
      <label class="flex items-center gap-2.5">
        <span class="text-[13px] text-fg-3">Estimate version</span>
        <select aria-label="Estimate version" class="input h-9 w-auto min-w-[150px] py-0 pr-8 font-medium" (change)="version.emit($any($event.target).value)">
          @for (v of d().versions; track v.document_id) {
            <option [value]="v.label" [selected]="v.label === (d().selected ?? '')">{{ v.label }}{{ v.current ? " (current)" : "" }}</option>
          }
        </select>
      </label>
      <label class="flex items-center gap-2.5">
        <span class="text-[13px] text-fg-3">Changes since</span>
        <select aria-label="Compare with" class="input h-9 w-auto min-w-[120px] py-0 pr-8" (change)="compare.emit($any($event.target).value)" [disabled]="!earlier().length">
          <option value="" [selected]="(d().compare ?? '') === ''">Nothing</option>
          @for (v of earlier(); track v.document_id) {
            <option [value]="v.label" [selected]="v.label === (d().compare ?? '')">{{ v.label }}</option>
          }
        </select>
      </label>
      <!-- min-w-fit: on a phone the export link wraps to its own line instead of sliding over "Changes since" -->
      <div class="flex min-w-fit flex-1 flex-wrap items-center justify-end gap-2 text-xs text-fg-3">
        @if (sel()?.estimate_id) {
          <span class="mono-id chip">{{ sel()!.estimate_id }}</span>
        }
        @if (sel()?.date) {
          <span>{{ date(sel()!.date) }}</span>
        }
        <a [href]="xlsx()" download [class]="btn" title="Export the findings of this estimate version to Excel">
          <svg lucideDownload class="size-3.5"></svg> Export findings (.xlsx)
        </a>
      </div>
    </div>

    <div uiFigures [cols]="5">
      <ng-container *ngTemplateOutlet="total; context: { t: d().totals?.rcv, label: 'RCV', sub: rcvSub(), i: 0 }" />
      <ng-container
        *ngTemplateOutlet="total; context: { t: d().totals?.rec_depreciation, label: 'Recoverable depreciation', sub: 'May be recoverable after qualifying repairs, under the policy terms', i: 1 }"
      />
      <ng-container *ngTemplateOutlet="total; context: { t: d().totals?.nonrec_depreciation, label: 'Non-recoverable depreciation', sub: 'A separate deduction', i: 2 }" />
      <ng-container *ngTemplateOutlet="total; context: { t: d().totals?.acv, label: 'ACV', sub: undefined, i: 3 }" />
      <ng-container *ngTemplateOutlet="total; context: { t: d().totals?.op, label: 'Overhead & profit', sub: undefined, i: 4 }" />
    </div>

    <ng-template #total let-t="t" let-label="label" let-sub="sub" let-i="i">
      <div uiFigure [i]="i" [label]="label" [sub]="subText(t, sub)">
        @if (t?.refs?.length) {
          <ui-source-button slot="action" [refs]="t.refs" [title]="label" [value]="money(t.value, true)" />
        }
        @if (t?.value) {
          <span slot="value"><span uiAmount [value]="money(t.value, true)"></span></span>
        } @else {
          <span slot="value" class="text-[17px] font-medium text-fg-3">Not shown</span>
        }
      </div>
    </ng-template>

    @if (dep(); as dep) {
      @if (!dep.verified) {
        <ui-notice tone="info"
          >Depreciation type not verified@if (dep.unlabelled) {: {{ money(dep.unlabelled, true) }} of depreciation shows neither the recoverable ( ) nor the non-recoverable &lt; &gt; mark} @else {: the estimate does not label it}. It is not assumed to be either.</ui-notice
        >
      }
      @for (c of badChecks(); track c.kind) {
        <ui-notice tone="warn">{{ c.label }}: printed {{ money(c.printed, true) }}, the lines marked this way add up to {{ money(c.lines, true) }}.</ui-notice>
      }
    }
    @if (eol(); as eol) {
      @if (eol.status !== "missing") {
        <ui-notice [tone]="eol.status === 'mismatch' ? 'warn' : eol.status === 'match' ? 'ok' : 'info'">
          <span class="inline-flex items-start gap-2">
            <svg lucideScale class="mt-0.5 size-4 shrink-0" aria-hidden="true"></svg>
            <span>
              <strong class="font-medium">{{ eol.status === "unable" ? "Estimate of Loss: Unable to Verify. " : "Estimate of Loss. " }}</strong>
              {{ eol.reason }}
              @if (eol.refs.length > 0) {
                {{ " " }}<ui-source-button [refs]="eol.refs" title="Estimate of Loss (adjuster report)" [value]="money(eol.value, true)" />
              }
            </span>
          </span>
        </ui-notice>
      }
    }
  `,
})
export class EstimateHeader {
  readonly d = input.required<EstimateReviewT>();
  readonly version = output<string>();
  readonly compare = output<string>();
  protected readonly money = money;
  protected readonly date = date;
  protected readonly btn = btnClass("secondary", "sm");
  protected readonly sel = computed(() => this.d().versions.find((v) => v.label === this.d().selected));
  protected readonly earlier = computed(() => {
    const vs = this.d().versions;
    const sel = this.sel();
    return vs.filter((v) => vs.indexOf(v) < (sel ? vs.indexOf(sel) : 0));
  });
  protected readonly dep = computed(() => this.d().controls?.depreciation);
  protected readonly eol = computed(() => this.d().controls?.eol);
  protected readonly badChecks = computed(() => this.dep()?.checks.filter((c) => c.ok === false) ?? []);
  protected readonly xlsx = computed(() => estimateXlsxUrl(this.d().claim_id, this.d().selected));
  protected readonly rcvSub = computed(() => {
    const sel = this.sel();
    return sel ? `${this.d().selected}, ${sel.lines} lines` : undefined;
  });
  protected subText(t: TotalT | undefined, sub: string | undefined) {
    return t?.value && t.from === "lines" ? `Added up from the lines. ${sub ?? ""}` : sub;
  }
}
