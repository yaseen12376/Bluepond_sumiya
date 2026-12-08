import { Component, computed, inject, signal } from "@angular/core";
import { injectQuery, keepPreviousData } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { LeadershipT } from "../lib/types/leadership";
import { geom, isoDay, mfmt, ymdToDmy } from "./fmt";
import { CasDate, CasSelect, type CasOption } from "./controls";
import { CasIcon } from "./icons";
import { Toasts } from "./ui";

/* The prototype's Leadership Dashboard on GET /api/leadership/summary. Reporting Period: Monthly / Quarterly / Yearly
 * are this month, quarter and year to date; Custom is the range typed in its popover. "Sort by Date" picks which day the
 * period reads (received, loss, audit completed). The KPIs, both donuts and the leakage bars are the period's figures;
 * the trend draws the last six months, quarters or years of the server's monthly counts. Amounts are the server's
 * strings; Number() is used for chart geometry only. */

type P = "Monthly" | "Quarterly" | "Yearly" | "Custom";
const BASIS: Record<string, string> = { "Claim Received Date": "received", "Date of Loss": "loss", "Audit Completed Date": "audited" };
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

interface Seg {
  v: number;
  col: string;
}
interface Arc {
  len: number;
  gap: number;
  off: number;
  col: string;
  tx: number;
  ty: number;
  label: string;
}
/** The file's donut(): arcs of a 70 px ring, each labelled with its share. */
function arcs(segs: Seg[]): Arc[] {
  const R = 70;
  const C = 2 * Math.PI * R;
  let off = 0;
  return segs
    .filter((s) => s.v > 0)
    .map((s) => {
      const len = (s.v / 100) * C;
      const mid = ((off + len / 2) / C) * 2 * Math.PI - Math.PI / 2;
      const a = { len, gap: C - len, off: -off, col: s.col, tx: 100 + R * Math.cos(mid), ty: 104 + R * Math.sin(mid), label: `${s.v.toFixed(1)}%` };
      off += len;
      return a;
    });
}

@Component({
  selector: "cas-dashboard",
  imports: [CasIcon, CasSelect, CasDate],
  template: `
    <div class="ph">
      <div>
        <h1>Leadership Dashboard</h1>
        <div class="sub">Overall claim audit performance, financial impact and audit health</div>
      </div>
      <div class="ctrl">
        <div style="position:relative">
          <label><cas-i n="cal" /> Reporting Period</label>
          <div class="seg">
            @for (x of periods; track x) {
              <button type="button" [class.on]="p() === x" (click)="setP(x)">{{ x }}</button>
            }
          </div>
          @if (pop()) {
            <div class="pop" style="right:0;top:64px;width:280px">
              <b>Custom date range</b>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:10px 0">
                <div><label>From</label><cas-date btnId="dfrom" [value]="pf()" [max]="pt()" (changed)="pf.set($event)" /></div>
                <div><label>To</label><cas-date btnId="dto" align="right" [value]="pt()" [min]="pf()" (changed)="pt.set($event)" /></div>
              </div>
              <div style="display:flex;gap:8px;justify-content:flex-end">
                <button class="btn o s" type="button" (click)="pop.set(false)">Cancel</button>
                <button class="btn s" type="button" (click)="apply(pf(), pt())">Apply</button>
              </div>
            </div>
          }
        </div>
        <div>
          <label>Sort by Date</label>
          <cas-select variant="box" btnId="dsort" ariaLabel="Sort by Date" [options]="basisOpts" [value]="basis()" (changed)="basis.set($event)" />
        </div>
        <button class="btn" type="button" (click)="exportCsv()"><cas-i n="download" /> Export</button>
      </div>
    </div>
    @if (p() === "Custom") {
      <div class="demo" style="margin:-8px 0 10px">Showing {{ dmy(from()) }} – {{ dmy(to()) }}</div>
    }
    @if (d(); as d) {
      <div class="kpis">
        @for (k of kpis(); track k.l) {
          <div class="kpi" [style.background]="k.bg">
            <div class="ico" [style.color]="k.c"><cas-i [n]="k.icon" [s]="26" /></div>
            <div>
              <span>{{ k.l }}</span><b>{{ k.v }}</b>
            </div>
          </div>
        }
      </div>
      <div class="g2">
        <div class="card panel">
          <h3>Audit Outcome <span title="Share of claims by audit outcome in the period" class="demo">ⓘ</span></h3>
          <div class="dn">
            <svg viewBox="0 0 200 200" width="210" height="210" style="flex:none">
              @for (a of outcomeArcs(); track $index) {
                <circle r="70" cx="100" cy="100" fill="none" [attr.stroke]="a.col" stroke-width="44" [attr.stroke-dasharray]="a.len + ' ' + a.gap" [attr.stroke-dashoffset]="a.off" transform="rotate(-90 100 100)" />
                <text [attr.x]="a.tx" [attr.y]="a.ty" text-anchor="middle" font-size="11" font-weight="700" fill="#fff">{{ a.label }}</text>
              }
              <text x="100" y="98" text-anchor="middle" font-size="20" font-weight="800" fill="#14123a">{{ outcomeTotal().toLocaleString("en-US") }}</text>
              <text x="100" y="116" text-anchor="middle" font-size="11.5" fill="#333">Total Claims</text>
            </svg>
            <ul class="leg">
              @for (r of outcomeRows(); track r.l) {
                <li>
                  <i [style.background]="r.col"></i>{{ r.l }}<em>{{ r.n.toLocaleString("en-US") }} <span class="demo">({{ r.pct }}%)</span></em>
                </li>
              }
            </ul>
          </div>
        </div>
        <div class="card panel">
          <h3>Leakage by Category</h3>
          <div class="dn">
            <svg viewBox="0 0 200 200" width="210" height="210" style="flex:none">
              @for (a of catArcs(); track $index) {
                <circle r="70" cx="100" cy="100" fill="none" [attr.stroke]="a.col" stroke-width="44" [attr.stroke-dasharray]="a.len + ' ' + a.gap" [attr.stroke-dashoffset]="a.off" transform="rotate(-90 100 100)" />
                <text [attr.x]="a.tx" [attr.y]="a.ty" text-anchor="middle" font-size="11" font-weight="700" fill="#fff">{{ a.label }}</text>
              }
              <!-- two lines: "Potential Leakage" on one line is wider than the ring's hole -->
              <text x="100" y="95" text-anchor="middle" font-size="20" font-weight="800" fill="#14123a">{{ m(d.leakage.identified) }}</text>
              <text x="100" y="112" text-anchor="middle" font-size="11.5" fill="#333">Potential</text>
              <text x="100" y="125" text-anchor="middle" font-size="11.5" fill="#333">Leakage</text>
            </svg>
            <ul class="leg">
              @for (c of cats(); track c.label) {
                <li>
                  <i [style.background]="c.col"></i>{{ c.label }}<em>{{ m(c.v) }} <span class="demo">({{ c.pct }}%)</span></em>
                </li>
              }
            </ul>
          </div>
        </div>
      </div>
      <div class="g2">
        <div class="card panel">
          <h3>
            Audit Performance Trend
            <span style="margin-left:auto;font-size:12px;font-weight:500;display:flex;gap:14px"
              ><span><i style="display:inline-block;width:18px;height:3px;background:#4c2bb8;vertical-align:middle"></i> Claims Received</span
              ><span><i style="display:inline-block;width:18px;height:3px;background:#3b82f6;vertical-align:middle"></i> Claims Audited</span></span
            >
          </h3>
          <svg viewBox="0 0 540 230" width="100%">
            @for (t of ticks; track t) {
              <line x1="40" x2="530" [attr.y1]="200 - t * 170" [attr.y2]="200 - t * 170" stroke="#eee" />
              <text x="34" [attr.y]="204 - t * 170" text-anchor="end" font-size="11" fill="#555">{{ trend().step * t * 4 }}</text>
            }
            <polygon [attr.points]="trend().area" fill="#3b82f6" opacity=".1" />
            @for (s of trend().series; track s.c) {
              <polyline [attr.points]="s.pts" fill="none" [attr.stroke]="s.c" stroke-width="2.5" />
              @for (pt of s.dots; track $index) {
                <circle [attr.cx]="pt.x" [attr.cy]="pt.y" r="4.5" [attr.fill]="s.c" />
                @if (pt.show) {
                  <text [attr.x]="pt.lx" [attr.y]="pt.ly" [attr.text-anchor]="pt.anchor" font-size="12" font-weight="700" [attr.fill]="pt.tc">{{ pt.v }}</text>
                }
              }
            }
            @for (l of trend().labels; track $index) {
              <text [attr.x]="60 + $index * 88" y="222" text-anchor="middle" font-size="12">{{ l }}</text>
            }
          </svg>
        </div>
        <div class="card panel">
          <h3>Financial Leakage Status</h3>
          <svg viewBox="0 0 540 230" width="100%">
            @for (t of barTicks; track t) {
              <line x1="50" x2="530" [attr.y1]="190 - t * 80" [attr.y2]="190 - t * 80" stroke="#eee" />
              <text x="44" [attr.y]="194 - t * 80" text-anchor="end" font-size="11" fill="#555">{{ t ? bars().axis(t) : "0" }}</text>
            }
            @for (b of bars().rows; track b.l; let i = $index) {
              <rect [attr.x]="90 + i * 150" [attr.y]="190 - b.h" width="110" [attr.height]="b.h" rx="5" [attr.fill]="b.c" />
              <text [attr.x]="90 + i * 150 + 55" [attr.y]="182 - b.h" text-anchor="middle" font-size="15" font-weight="800">{{ m(b.v) }}</text>
              <text [attr.x]="90 + i * 150 + 55" y="212" text-anchor="middle" font-size="12.5">{{ b.l }}</text>
            }
          </svg>
        </div>
      </div>
    } @else if (q.error()) {
      <div class="card na">{{ q.error()?.message }}</div>
    }
  `,
})
export class CasDashboard {
  private readonly toasts = inject(Toasts);
  protected readonly periods: P[] = ["Monthly", "Quarterly", "Yearly", "Custom"];
  protected readonly ticks = [0, 0.25, 0.5, 0.75, 1];
  protected readonly barTicks = [0, 0.5, 1, 1.5, 2];
  protected readonly p = signal<P>("Monthly");
  protected readonly pop = signal(false);
  protected readonly from = signal(isoDay(new Date(new Date().getFullYear(), new Date().getMonth() - 5, 1)));
  protected readonly to = signal(isoDay(new Date()));
  protected readonly basis = signal("Claim Received Date");
  protected readonly basisOpts: CasOption[] = Object.keys(BASIS).map((k) => ({ value: k, label: k }));
  /** the Custom popover's two days, until Apply */
  protected readonly pf = signal("");
  protected readonly pt = signal("");
  protected readonly m = mfmt;
  protected readonly dmy = ymdToDmy;

  /** the period's first and last day */
  private readonly range = computed(() => {
    const t = new Date();
    const y = t.getFullYear();
    const mo = t.getMonth();
    switch (this.p()) {
      case "Monthly":
        return { from: isoDay(new Date(y, mo, 1)), to: isoDay(t) };
      case "Quarterly":
        return { from: isoDay(new Date(y, mo - (mo % 3), 1)), to: isoDay(t) };
      case "Yearly":
        return { from: isoDay(new Date(y, 0, 1)), to: isoDay(t) };
      default:
        return { from: this.from(), to: this.to() };
    }
  });
  protected readonly q = injectQuery(() => {
    const r = this.range();
    const qs = new URLSearchParams({ from: r.from, to: r.to, date: BASIS[this.basis()] ?? "received" });
    return {
      queryKey: ["leadership", "summary", qs.toString()],
      queryFn: () => api.get<LeadershipT>(`/api/leadership/summary?${qs.toString()}`),
      placeholderData: keepPreviousData,
    };
  });
  /** the trend reads every claim, by month received */
  private readonly all = injectQuery(() => ({
    queryKey: ["leadership", "summary", "all"],
    queryFn: () => api.get<LeadershipT>(`/api/leadership/summary`),
  }));
  protected readonly d = computed(() => this.q.data());

  protected readonly kpis = computed(() => {
    const d = this.d()!;
    return [
      { l: "Total Claims", v: d.kpis.claims.value.toLocaleString("en-US"), bg: "#e8f0ff", c: "#2563eb", icon: "workbench" },
      { l: "Potential Leakage", v: mfmt(d.leakage.identified), bg: "#fff3e6", c: "#e08a00", icon: "reports" },
      { l: "Pending Claims", v: d.kpis.needs_review.value.toLocaleString("en-US"), bg: "#f0ebff", c: "#6d28d9", icon: "audit" },
      { l: "Validated Leakage", v: mfmt(d.leakage.addressed), bg: "#eaf8ef", c: "#1e9e5a", icon: "shield" },
    ];
  });

  protected readonly outcomeTotal = computed(() => {
    const o = this.d()?.outcome;
    return o ? o.without + o.with + o.pending : 0;
  });
  protected readonly outcomeRows = computed(() => {
    const o = this.d()?.outcome ?? { without: 0, with: 0, pending: 0 };
    const tot = this.outcomeTotal() || 1;
    return [
      { l: "Claims Without Leakage", n: o.without, col: "#3cc160" },
      { l: "Claims With Leakage", n: o.with, col: "#7c4ddd" },
      { l: "Pending Audits", n: o.pending, col: "#5aa9f5" },
    ].map((r) => ({ ...r, share: (r.n / tot) * 100, pct: ((r.n / tot) * 100).toFixed(1) }));
  });
  protected readonly outcomeArcs = computed(() => arcs(this.outcomeRows().map((r) => ({ v: r.share, col: r.col }))));

  protected readonly cats = computed(() => {
    const d = this.d();
    if (!d) return [];
    const total = geom(d.leakage.identified) || 1;
    const cols = ["#4c1d95", "#8b5cf6", "#2563eb", "#60a5fa", "#bfdbfe"];
    return d.by_category.slice(0, 5).map((c, i) => ({ label: c.label, v: c.identified, col: cols[i], share: (geom(c.identified) / total) * 100, pct: ((geom(c.identified) / total) * 100).toFixed(1) }));
  });
  protected readonly catArcs = computed(() => arcs(this.cats().map((c) => ({ v: c.share, col: c.col }))));

  /** six buckets of the chosen size, ending with the period's last day */
  protected readonly trend = computed(() => {
    const rows = this.all.data()?.trend ?? [];
    const end = new Date(`${this.range().to}T00:00:00`);
    const p = this.p();
    const buckets: { label: string; keys: string[] }[] = [];
    for (let i = 5; i >= 0; i--) {
      if (p === "Yearly") {
        const y = end.getFullYear() - i;
        buckets.push({ label: String(y), keys: MON.map((_, k) => `${y}-${String(k + 1).padStart(2, "0")}`) });
      } else if (p === "Quarterly") {
        const q0 = new Date(end.getFullYear(), end.getMonth() - (end.getMonth() % 3) - i * 3, 1);
        const keys = [0, 1, 2].map((k) => {
          const d = new Date(q0.getFullYear(), q0.getMonth() + k, 1);
          return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
        });
        buckets.push({ label: `Q${Math.floor(q0.getMonth() / 3) + 1} ${String(q0.getFullYear()).slice(2)}`, keys });
      } else {
        const d = new Date(end.getFullYear(), end.getMonth() - i, 1);
        buckets.push({ label: MON[d.getMonth()], keys: [`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`] });
      }
    }
    const sum = (keys: string[], k: "claims" | "audited") => rows.filter((r) => keys.includes(r.month)).reduce((s, r) => s + (r[k] ?? 0), 0);
    const rec = buckets.map((b) => sum(b.keys, "claims"));
    const aud = buckets.map((b) => sum(b.keys, "audited"));
    // whole-number gridlines (0, step, ... 4 steps) with room above the highest point; the file's Math.round(mx * t)
    // gave uneven ones (0, 2, 5, 7, 10) on small counts
    const step = Math.max(1, Math.ceil((Math.max(0, ...rec, ...aud) * 1.15) / 4));
    const mx = step * 4;
    const X = (i: number) => 60 + i * 88;
    const Y = (v: number) => 200 - (v / mx) * 170;
    // the file's labels (received above its dot, audited 20 below); one label where both are the same, and an audited label
    // that would sit on the month names goes beside its dot instead
    const dots = (vals: number[], received: boolean) =>
      vals.map((v, i) => {
        const x = X(i);
        const y = Y(v);
        if (received) return { x, y, v, show: true, lx: x, ly: y - 10, anchor: "middle", tc: "#14123a" };
        const same = rec[i] === v;
        const low = y + 20 > 206;
        return { x, y, v, show: !same, lx: low ? x + 9 : x, ly: low ? y - 7 : y + 20, anchor: low ? "start" : "middle", tc: "#2563eb" };
      });
    const series = [
      { c: "#4c2bb8", vals: rec, dots: dots(rec, true) },
      { c: "#3b82f6", vals: aud, dots: dots(aud, false) },
    ].map((s) => ({ ...s, pts: s.vals.map((v, i) => `${X(i)},${Y(v)}`).join(" ") }));
    return {
      step,
      labels: buckets.map((b) => b.label),
      series,
      area: `${X(0)},200 ${aud.map((v, i) => `${X(i)},${Y(v)}`).join(" ")} ${X(5)},200`,
    };
  });

  /** Identified (all potential leakage found), Potential (still under review), Acceptable Estimate (found acceptable) */
  protected readonly bars = computed(() => {
    const l = this.d()!.leakage;
    const vals = [
      { l: "Identified Leakage", v: l.identified, c: "#5b3bb8" },
      { l: "Potential Leakage", v: l.under_review, c: "#a78bfa" },
      { l: "Acceptable Estimate", v: l.dismissed, c: "#d8ccff" },
    ];
    // the file's axis runs 0 to 2.0M in five lines; here the same five lines run to 4 round steps (1, 2, 2.5 or 5 x 10^n)
    // at or above the largest bar, so no two gridlines print the same amount
    const big = Math.max(...vals.map((x) => geom(x.v)), 0);
    const raw = Math.max(big, 1000) / 4;
    const mag = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((s) => s >= raw) ?? 10 * mag;
    const top = step * 4;
    return {
      rows: vals.map((x) => ({ ...x, h: Math.min(160, (geom(x.v) / top) * 160) })),
      axis: (t: number) => mfmt(String(step * t * 2)),
    };
  });

  protected setP(x: P) {
    this.p.set(x);
    if (x === "Custom") {
      this.pf.set(this.from());
      this.pt.set(this.to());
    }
    this.pop.set(x === "Custom");
  }
  protected apply(f: string, t: string) {
    if (f) this.from.set(f);
    if (t) this.to.set(t);
    this.pop.set(false);
  }
  protected exportCsv() {
    const d = this.d();
    if (!d) return;
    const csv = `Metric,Value\nTotal Claims,${d.kpis.claims.value}\nPotential Leakage,${d.leakage.identified}\nPending Claims,${d.kpis.needs_review.value}\nValidated Leakage,${d.leakage.addressed}`;
    navigator.clipboard?.writeText(csv).then(
      () => this.toasts.show("Dashboard summary copied as CSV"),
      () => this.toasts.show("Export prepared"),
    );
  }
}
