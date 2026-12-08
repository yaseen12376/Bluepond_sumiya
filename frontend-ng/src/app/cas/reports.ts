import { Component, computed, inject } from "@angular/core";
import { injectQuery } from "@tanstack/angular-query";
import { Auth } from "../core/auth";
import { api } from "../lib/api";
import { ddt, isoDay } from "./fmt";
import { CasIcon } from "./icons";

/* The prototype's Reports page: one table of the audit reports and claim audit packs. Claim Audit Packs are the packs
 * made when a claim closes (GET /api/leadership/reports `files`, the latest per claim, downloadable); the portfolio row
 * is the leakage summary workbook for the current month (GET /api/leadership/summary.xlsx). The file's other two
 * portfolio rows (Duplicate Billing Review, Adjuster Variance Report) have no report behind them and are left out. */

interface FileT {
  claim_id: string;
  insured_name: string | null;
  kind: "report" | "pack";
  at: string;
  url: string | null;
  latest: boolean;
}
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

@Component({
  selector: "cas-reports",
  imports: [CasIcon],
  template: `
    <div class="ph">
      <div>
        <h1>Reports</h1>
        <div class="sub">Audit reports and claim audit packs</div>
      </div>
    </div>
    <div class="card">
      <table class="tbl rp">
        <thead>
          <tr>
            <th>Report</th>
            <th>Scope</th>
            <th>Generated</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          @for (r of rows(); track r.name) {
            <tr>
              <td><b>{{ r.name }}</b></td>
              <td>{{ r.scope }}</td>
              <td>{{ r.at }}</td>
              <td style="text-align:right">
                @if (r.href) {
                  <a class="ic bare" [href]="r.href" download aria-label="Open"><cas-i n="arrow" /></a>
                }
              </td>
            </tr>
          } @empty {
            <tr>
              <td colspan="4" class="na">{{ q.isPending() ? "Loading…" : "No reports yet." }}</td>
            </tr>
          }
        </tbody>
      </table>
    </div>
  `,
})
export class CasReports {
  private readonly auth = inject(Auth);
  protected readonly q = injectQuery(() => ({
    queryKey: ["leadership", "reports", ""],
    queryFn: () => api.get<{ as_of: string; files: FileT[] }>(`/api/leadership/reports`),
    enabled: this.auth.can("portfolio.view"),
  }));
  protected readonly rows = computed(() => {
    const files = (this.q.data()?.files ?? []).filter((f) => f.kind === "pack" && f.latest);
    const out: { name: string; scope: string; at: string; href: string | null }[] = files.map((f) => ({
      name: `Claim Audit Pack — ${f.claim_id}`,
      scope: "Single claim",
      at: ddt(f.at),
      href: f.url,
    }));
    if (this.auth.can("portfolio.view")) {
      const t = new Date();
      const from = isoDay(new Date(t.getFullYear(), t.getMonth(), 1));
      out.push({
        name: `Monthly Leakage Summary — ${MONTHS[t.getMonth()]} ${t.getFullYear()}`,
        scope: "Portfolio",
        at: this.q.data() ? ddt(this.q.data()!.as_of) : "-",
        href: `/api/leadership/summary.xlsx?from=${from}&to=${isoDay(t)}`,
      });
    }
    return out;
  });
}
