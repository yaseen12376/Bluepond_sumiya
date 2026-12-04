import { Component } from "@angular/core";
import { Empty, ErrorBox, Notice } from "../ui/states";
import { Card } from "../ui/surfaces";
import { Pill } from "../ui/pill";
import { Skeleton } from "../ui/motion";
import { injectJurisdictions, injectStandards, injectWages } from "../queries/standards";

/* frontend/src/components/StandardsPanel.tsx
 * Admin -> Standards: catalogue, versioned check mappings, jurisdiction registry and wage benchmarks (PRD v2.1 §18-§19). */

const LICENCE: Record<string, string> = { licensed: "Licensed", not_licensed: "Licence pending", public_guidance: "Public guidance" };
const usd = (v: string | null) => (v ? `$${Number(v).toFixed(2)}` : "—");

@Component({
  selector: "app-standards-panel",
  imports: [Card, Empty, ErrorBox, Notice, Pill, Skeleton],
  host: { class: "block space-y-5" },
  template: `
    <ui-notice tone="info">
      Technical references are review prompts, not compliance rulings. The app stores edition and topic citations only, never the standards' text. IICRC
      section numbers wait for a licensed copy.
    </ui-notice>
    <section uiCard title="Standards catalogue" subtitle="Edition, status date and licence for each reference; mappings are versioned." flush>
      @if (std.isPending()) {
        <div class="space-y-2 p-5">
          <div uiSkeleton class="h-10"></div>
          <div uiSkeleton class="h-10"></div>
        </div>
      } @else if (std.error()) {
        <div class="p-5"><ui-error-box [error]="std.error()" /></div>
      } @else {
        <div class="divide-y divide-slate-100">
          @for (s of std.data() ?? []; track s.id) {
            <details class="group px-5 py-3">
              <summary class="flex cursor-pointer flex-wrap items-center gap-x-3 gap-y-1">
                <span class="font-medium text-slate-900">{{ s.title }}</span>
                <span class="text-[12.5px] text-slate-500">{{ s.edition }}</span>
                <span uiPill [tone]="s.license_status === 'public_guidance' ? 'green' : 'amber'">{{ LICENCE[s.license_status ?? ""] ?? s.license_status }}</span>
                <span class="text-[12px] text-slate-400">checked {{ s.status_date }} · mappings {{ s.mapping_version }}</span>
              </summary>
              <p class="mt-2 text-[13px] text-slate-600">{{ s.status_note }}</p>
              <div class="mt-2 overflow-x-auto">
                <table class="tbl">
                  <thead>
                    <tr>
                      <th>Check</th>
                      <th>Reference (topic)</th>
                      <th>Intent</th>
                      <th>Limits</th>
                      <th>Version</th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (m of s.mappings; track m.id) {
                      <tr>
                        <td class="font-mono text-[12px]">{{ m.check_id }}</td>
                        <td>{{ m.section_ref }}</td>
                        <td>{{ m.intent }}</td>
                        <td class="text-slate-500">{{ m.limitations }}</td>
                        <td>
                          {{ m.version }}@if (!m.approved_by) {<span class="block text-[11px] text-amber-600">expert approval pending</span>}
                        </td>
                      </tr>
                    }
                  </tbody>
                </table>
              </div>
            </details>
          }
        </div>
      }
    </section>

    <section uiCard title="Jurisdiction registry" subtitle="Authority having jurisdiction, code family in force, and labour taxability." flush>
      @if (jur.error()) {
        <div class="p-5"><ui-error-box [error]="jur.error()" /></div>
      } @else {
        <div class="divide-y divide-slate-100">
          @for (j of jur.data() ?? []; track j.id) {
            <div class="space-y-2 px-5 py-3">
              <div class="flex flex-wrap items-center gap-2">
                <span class="font-medium text-slate-900">{{ j.name }}</span>
                <span uiPill [tone]="j.verified ? 'green' : 'amber'">{{ j.verified ? "Verified " + j.verified_at : "Code reference not verified" }}</span>
                @if (j.labor_taxable) {<span uiPill tone="slate">Repair labour taxable: {{ j.labor_taxable }}</span>}
              </div>
              @if (j.note) {<p class="text-[13px] text-slate-600">{{ j.note }}</p>}
              @if ((j.codes ?? []).length > 0) {
                <ul class="space-y-1 text-[13px] text-slate-600">
                  @for (c of j.codes ?? []; track c.code) {
                    <li>
                      <b class="font-medium text-slate-800">{{ c.discipline }}:</b> {{ c.code }} · {{ c.edition }}
                      @if (c.source_url) {
                        {{ " " }}<a class="text-indigo-600 hover:underline" [href]="c.source_url" target="_blank" rel="noreferrer">source</a>
                      }
                    </li>
                  }
                </ul>
              }
              @if (j.tax_note) {<p class="text-[12.5px] text-slate-500">{{ j.tax_note }}</p>}
            </div>
          }
        </div>
      }
    </section>

    @let w = wages.data();
    <section uiCard title="Labour wage benchmarks" [subtitle]="w ? w.source + ', ' + w.reference_period + ' · ' + w.area_name : 'BLS OEWS'" flush>
      @if (wages.error()) {
        <div class="p-5"><ui-error-box [error]="wages.error()" /></div>
      } @else if (w && w.rows.length === 0) {
        <ui-empty title="Benchmark unavailable">
          The BLS figures are not loaded yet{{ w.status_note ? ": " + w.status_note : "." }} Labour lines show "Benchmark unavailable" until they are.
        </ui-empty>
      } @else {
        <div class="overflow-x-auto">
          <table class="tbl">
            <thead>
              <tr>
                <th>Occupation</th>
                <th>SOC</th>
                <th>Mean</th>
                <th>Median</th>
                <th>75th</th>
                <th>90th</th>
                <th>Period</th>
                <th>Retrieved</th>
              </tr>
            </thead>
            <tbody>
              @for (r of w?.rows ?? []; track r.id) {
                <tr>
                  <td>{{ r.occupation }}</td>
                  <td class="font-mono text-[12px]">{{ r.soc_code }}</td>
                  <td>{{ usd(r.hourly_mean) }}</td>
                  <td>{{ usd(r.hourly_median) }}</td>
                  <td>{{ usd(r.hourly_p75) }}</td>
                  <td>{{ usd(r.hourly_p90) }}</td>
                  <td>{{ r.reference_period }}</td>
                  <td>{{ r.retrieved_at?.slice(0, 10) }}</td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      }
      @if (w) {
        <p class="border-t border-slate-100 px-5 py-3 text-[12.5px] text-slate-500">
          {{ w.basis }} A line is flagged only above the 90th percentile by {{ w.outlier_margin_pct }}%.
        </p>
      }
    </section>
  `,
})
export class StandardsPanel {
  protected readonly std = injectStandards();
  protected readonly jur = injectJurisdictions();
  protected readonly wages = injectWages();
  protected readonly LICENCE = LICENCE;
  protected readonly usd = usd;
}
