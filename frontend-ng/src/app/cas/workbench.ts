import { Component, computed, inject, signal } from "@angular/core";
import { Router } from "@angular/router";
import { injectMutation, injectQuery, keepPreviousData, QueryClient } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { WbRow, WorkbenchT } from "../lib/types/workbench";
import { AUDIT_LABEL, dd, isoDay, stCls, ymdToDmy } from "./fmt";
import { CasDate, CasSelect, type CasOption } from "./controls";
import { CasIcon } from "./icons";
import { Lens } from "./lens";
import { CasUpload } from "./upload";
import { CasModal, errText, Toasts } from "./ui";

/* The prototype's Claims Workbench on GET /api/workbench?queue=all: the four status tiles (audit_counts), search,
 * Business Segment, Audit Stage and Date of Loss filters, the sortable table (the server sorts: claim, insured, dol,
 * segment, stage, status) and paging. A Failed claim's ↻ reprocesses its first failed file (POST .../reprocess).
 * The row boxes pick claims for "🗑 Delete" (8 Dec, user: "the checkbox doesn't do anything, I want to delete"): the
 * file's own Delete link and confirm dialog (as Rule Checks), sent as POST /api/claims/:id/remove, which takes the
 * claim off every list and keeps its files, findings and audit trail, so it can be restored. Every row keeps its →,
 * a processing one too (8 Dec, user: "while processing I can't go in"). */

const STAGE_CHIP: Record<string, string> = { initial_review: "c-p", adjuster: "c-b", estimate: "c-f", supporting: "c-n", settlement: "c-v" };
const STAGE_ROUTE: Record<string, string> = { initial_review: "initial-review", adjuster: "adjuster", estimate: "estimate", supporting: "invoices", settlement: "settlement" };
type SortKey = "claim" | "insured" | "dol" | "segment" | "stage" | "status";

@Component({
  selector: "cas-workbench",
  imports: [CasIcon, CasUpload, CasSelect, CasDate, CasModal],
  template: `
    <div class="ph">
      <div>
        <h1>Claims Workbench</h1>
        <div class="sub">View and manage all claims across the audit process</div>
      </div>
      <button class="btn" type="button" (click)="upload.set(true)"><span style="font-size:20px;line-height:0">+</span> New Claim</button>
    </div>
    <div class="sum">
      @for (k of tiles(); track k.l) {
        <div class="kpi" [style.background]="k.bg" [style.border-left-color]="k.c">
          <div class="ico" [style.color]="k.c"><cas-i [n]="k.icon" [s]="k.icon === 'workbench' ? 26 : 28" [c]="k.icon === 'workbench' ? null : k.c" /></div>
          <div>
            <span>{{ k.l }}</span><b>{{ k.v.toLocaleString("en-US") }}</b>
          </div>
        </div>
      }
    </div>
    <div class="filters">
      <div class="fbox search">
        <cas-i n="search" /><input id="q" placeholder="Search by Claim Number or Insured Name" [value]="q()" (input)="q.set($any($event.target).value); page.set(1)" />
      </div>
      <label class="fbox"
        ><small>Business Segment</small
        ><cas-select btnId="fseg" [options]="segOpts" [value]="seg()" (changed)="seg.set($event); page.set(1)"
      /></label>
      <label class="fbox"
        ><small>Audit Stage</small
        ><cas-select btnId="fstage" [options]="stageOpts()" [value]="stage()" (changed)="stage.set($event); page.set(1)"
      /></label>
      <div class="fbox" style="cursor:pointer" (click)="dolClick($event)">
        <small>Date of Loss</small>
        <div style="display:flex;gap:8px;align-items:center"><cas-i n="cal" />{{ dmy(from()) }} – {{ dmy(to()) }}</div>
        @if (pop()) {
          <div class="pop" style="top:56px;right:0;width:260px;cursor:default">
            <div style="display:grid;gap:8px">
              <div class="demo">From<cas-date btnId="wfrom" align="right" [value]="wf()" [max]="wt()" (changed)="wf.set($event)" /></div>
              <div class="demo">To<cas-date btnId="wto" align="right" [value]="wt()" [min]="wf()" (changed)="wt.set($event)" /></div>
            </div>
            <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:10px">
              <button class="btn s" type="button" (click)="apply(wf(), wt())">Apply</button>
            </div>
          </div>
        }
      </div>
      <button class="link" type="button" (click)="clear()">Clear Filters</button>
      @if (picked().length) {
        <button class="link" type="button" style="color:var(--red)" (click)="confirmDel.set(true)">🗑 Delete ({{ picked().length }})</button>
      }
    </div>
    <div class="card" style="overflow:hidden">
      <div style="overflow-x:auto">
        <table class="tbl wb">
          <thead>
            <tr>
              <th style="width:40px">
                <input
                  type="checkbox"
                  aria-label="Select all on this page"
                  [checked]="pageAll()"
                  [indeterminate]="pageSome()"
                  [disabled]="!rows().length"
                  (change)="pickPage($any($event.target).checked)"
                />
              </th>
              @for (h of heads; track h.k) {
                <th>
                  <button type="button" (click)="sortBy(h.k)">{{ h.l }} <cas-i n="sort" /></button>
                </th>
              }
              <th></th>
            </tr>
          </thead>
          <tbody>
            @for (c of rows(); track c.claim_id) {
              <tr>
                <td>
                  <input type="checkbox" [attr.aria-label]="'Select ' + c.claim_id" [checked]="sel().has(c.claim_id)" (change)="pick(c, $any($event.target).checked)" />
                </td>
                <td><button class="cl" type="button" (click)="open(c)">{{ c.claim_id }}</button></td>
                <td>{{ c.insured_name || "-" }}</td>
                <td>{{ dd(c.loss_date) }}</td>
                <td>
                  @if (c.business_segment) {
                    <span class="chip c-b" style="background:#e9e6ff;color:#3b2a9a">{{ c.business_segment }}</span>
                  } @else {
                    <span class="demo">-</span>
                  }
                </td>
                <td>
                  <span [class]="'chip ' + (stageChip[c.step] || 'c-n')" style="font-weight:500">{{ c.step === "initial_review" ? "ICR" : c.step_label }}</span>
                </td>
                <td>
                  <span [class]="'chip ' + stCls(label(c))">{{ label(c) }}</span>
                </td>
                <td style="text-align:right;white-space:nowrap">
                  @if (c.audit_status === "failed" && c.retry_url) {
                    <button class="ic bare" type="button" title="Reprocess claim" [attr.aria-label]="'Reprocess ' + c.claim_id" (click)="retry(c)">
                      <span [class.spin]="retrying() === c.claim_id" style="display:inline-flex"><cas-i n="retry" /></span>
                    </button>
                  } @else if (c.audit_status === "processing") {
                    <span class="spin" title="Processing" style="display:inline-flex;color:var(--pur);vertical-align:middle"><cas-i n="retry" /></span>
                  }
                  <button class="ic bare" type="button" [attr.aria-label]="'Open ' + c.claim_id" (click)="open(c)"><cas-i n="arrow" /></button>
                </td>
              </tr>
            } @empty {
              <tr>
                <td colspan="8" class="na">{{ q2.isPending() ? "Loading…" : q2.error() ? q2.error()?.message : "No claims match these filters." }}</td>
              </tr>
            }
          </tbody>
        </table>
      </div>
      <div class="pg">
        <span>Showing {{ total() ? (page() - 1) * size() + 1 : 0 }} – {{ min(page() * size(), total()) }} of {{ total() }} claims</span>
        <div class="pn">
          Rows per page:
          <cas-select variant="box" btnId="psize" ariaLabel="Rows per page" [up]="true" [options]="sizeOpts" [value]="'' + size()" (changed)="size.set(+$event); page.set(1)" />
          <button class="ar" type="button" [disabled]="page() === 1" aria-label="Previous page" (click)="page.set(page() - 1)">‹</button>
          @for (n of pageNums(); track n) {
            <button type="button" [class.on]="n === page()" (click)="page.set(n)">{{ n }}</button>
          }
          <button class="ar" type="button" [disabled]="page() === pages()" aria-label="Next page" (click)="page.set(page() + 1)">›</button>
        </div>
      </div>
    </div>
    @if (upload()) {
      <cas-upload (closed)="upload.set(false)" />
    }
    @if (confirmDel()) {
      <cas-modal [title]="picked().length === 1 ? 'Delete this claim?' : 'Delete ' + picked().length + ' claims?'" [purple]="true" [width]="600" (close)="closeDel()">
        <p style="margin:0 0 10px">
          {{ picked().length === 1 ? "It leaves" : "They leave" }} the Workbench, the dashboard and reports, and any processing on
          {{ picked().length === 1 ? "it" : "them" }} stops. Nothing is erased: files, findings and the audit trail are kept, so
          {{ picked().length === 1 ? "it" : "they" }} can be restored.
        </p>
        <ul style="margin:0;padding-left:18px;max-height:180px;overflow:auto">
          @for (p of picked(); track p.id) {
            <li><b>{{ p.id }}</b> · {{ p.name || "-" }}</li>
          }
        </ul>
        <div style="color:var(--red);font-size:13px;min-height:18px;margin-top:6px">{{ delErr() }}</div>
        <div style="display:flex;justify-content:flex-end;gap:10px">
          <button class="btn o" type="button" (click)="closeDel()">Cancel</button
          ><button class="btn" type="button" style="background:var(--red);border-color:var(--red)" [disabled]="deleting()" (click)="deletePicked()">
            {{ deleting() ? "Deleting…" : "Delete" }}
          </button>
        </div>
      </cas-modal>
    }
  `,
  host: { "(document:click)": "outside($event)" },
})
export class CasWorkbench {
  private readonly router = inject(Router);
  private readonly lens = inject(Lens);
  private readonly toasts = inject(Toasts);
  private readonly qc = inject(QueryClient);
  protected readonly dd = dd;
  protected readonly dmy = ymdToDmy;
  protected readonly stCls = stCls;
  protected readonly min = Math.min;
  protected readonly stageChip = STAGE_CHIP;
  protected readonly sizes = [5, 10, 20];
  protected readonly sizeOpts: CasOption[] = this.sizes.map((n) => ({ value: String(n), label: String(n) }));
  protected readonly segOpts: CasOption[] = [
    { value: "", label: "All (SMB & MMB)" },
    { value: "SMB", label: "SMB" },
    { value: "MMB", label: "MMB" },
  ];
  /** the Date of Loss popover's two days, until Apply */
  protected readonly wf = signal("");
  protected readonly wt = signal("");
  protected readonly heads: { k: SortKey; l: string }[] = [
    { k: "claim", l: "Claim Number" },
    { k: "insured", l: "Insured Name" },
    { k: "dol", l: "Date of Loss" },
    { k: "segment", l: "Business Segment" },
    { k: "stage", l: "Audit Stage" },
    { k: "status", l: "Claim Status" },
  ];

  protected readonly q = signal("");
  protected readonly seg = signal("");
  protected readonly stage = signal("");
  /** Date of Loss: unset shows the year's range and filters nothing, as the file's default range holds every claim */
  private readonly dol = signal<{ from: string; to: string } | null>(null);
  protected readonly pop = signal(false);
  protected readonly sort = signal<SortKey>("dol");
  protected readonly dir = signal(-1);
  protected readonly page = signal(1);
  protected readonly size = signal(10);
  protected readonly upload = signal(false);
  protected readonly retrying = signal<string | null>(null);
  private readonly year = new Date().getFullYear();
  protected readonly from = computed(() => this.dol()?.from ?? `${this.year}-01-01`);
  protected readonly to = computed(() => this.dol()?.to ?? `${this.year}-12-31`);

  private readonly params = computed(() => {
    const p: Record<string, string> = { queue: "all", sort: (this.dir() < 0 ? "-" : "") + this.sort() };
    if (this.q().trim()) p["q"] = this.q().trim();
    if (this.seg()) p["segment"] = this.seg();
    if (this.stage()) p["step"] = this.stage();
    const d = this.dol();
    if (d) Object.assign(p, { dol_from: d.from, dol_to: d.to });
    p["limit"] = String(this.size());
    p["offset"] = String((this.page() - 1) * this.size());
    return new URLSearchParams(p).toString();
  });
  protected readonly q2 = injectQuery(() => ({
    queryKey: ["workbench", this.params()],
    queryFn: () => api.get<WorkbenchT>(`/api/workbench?${this.params()}`),
    placeholderData: keepPreviousData,
    refetchInterval: 20_000,
  }));
  protected readonly rows = computed<WbRow[]>(() => this.q2.data()?.rows ?? []);
  protected readonly total = computed(() => this.q2.data()?.total ?? 0);
  protected readonly pages = computed(() => Math.max(1, Math.ceil(this.total() / this.size())));
  protected readonly pageNums = computed(() => Array.from({ length: this.pages() }, (_, i) => i + 1));
  protected readonly steps = computed(() => this.q2.data()?.steps ?? []);
  protected readonly stageOpts = computed<CasOption[]>(() => [{ value: "", label: "All Stages" }, ...this.steps().map((x) => ({ value: x.key, label: x.label }))]);
  protected readonly tiles = computed(() => {
    const a = this.q2.data()?.audit_counts;
    return [
      { l: "All Claims", v: a?.all ?? 0, bg: "#f0ecff", c: "#6d4ae0", icon: "workbench" },
      { l: "Valid Claims", v: a?.valid ?? 0, bg: "#ebf8f0", c: "#1e9e5a", icon: "ok" },
      { l: "Invalid Claims", v: a?.invalid ?? 0, bg: "#fdecee", c: "#d93045", icon: "xcircle" },
      { l: "Failed Claims", v: a?.failed ?? 0, bg: "#fff3e2", c: "#e08a00", icon: "warn" },
    ];
  });

  /* ---------- picking claims and deleting them ---------- */

  /** picked claims, number -> insured (kept across pages and filters; the dialog lists every one before anything goes) */
  protected readonly sel = signal<Map<string, string>>(new Map());
  protected readonly picked = computed(() => [...this.sel()].map(([id, name]) => ({ id, name })));
  protected readonly pageAll = computed(() => this.rows().length > 0 && this.rows().every((c) => this.sel().has(c.claim_id)));
  protected readonly pageSome = computed(() => !this.pageAll() && this.rows().some((c) => this.sel().has(c.claim_id)));
  protected readonly confirmDel = signal(false);
  protected readonly deleting = signal(false);
  protected readonly delErr = signal("");

  protected pick(c: WbRow, on: boolean) {
    const m = new Map(this.sel());
    if (on) m.set(c.claim_id, c.insured_name ?? "");
    else m.delete(c.claim_id);
    this.sel.set(m);
  }
  protected pickPage(on: boolean) {
    const m = new Map(this.sel());
    for (const c of this.rows()) {
      if (on) m.set(c.claim_id, c.insured_name ?? "");
      else m.delete(c.claim_id);
    }
    this.sel.set(m);
  }
  protected closeDel() {
    if (this.deleting()) return;
    this.confirmDel.set(false);
    this.delErr.set("");
  }
  /** one POST .../remove per claim (audited as claim.removed); a claim the server refuses stays picked, with its reason */
  protected async deletePicked() {
    this.deleting.set(true);
    this.delErr.set("");
    const left = new Map(this.sel());
    const errs: string[] = [];
    for (const { id } of this.picked()) {
      try {
        await api.post(`/api/claims/${encodeURIComponent(id)}/remove`, { reason: "Deleted from the Claims Workbench" });
        left.delete(id);
      } catch (e) {
        errs.push(`${id}: ${errText(e)}`);
      }
    }
    const gone = this.sel().size - left.size;
    this.sel.set(left);
    this.deleting.set(false);
    void this.qc.invalidateQueries({ queryKey: ["workbench"] });
    void this.qc.invalidateQueries({ queryKey: ["leadership"] });
    if (errs.length) this.delErr.set(errs.join(" · "));
    else this.confirmDel.set(false);
    if (gone) this.toasts.show(gone === 1 ? "1 claim deleted" : `${gone} claims deleted`);
  }

  protected label(c: WbRow) {
    return AUDIT_LABEL[c.audit_status] ?? c.status_label;
  }
  protected sortBy(k: SortKey) {
    this.dir.set(this.sort() === k ? -this.dir() : 1);
    this.sort.set(k);
  }
  protected apply(f: string, t: string) {
    this.dol.set({ from: f || this.from(), to: t || this.to() });
    this.pop.set(false);
    this.page.set(1);
  }
  protected clear() {
    this.q.set("");
    this.seg.set("");
    this.stage.set("");
    this.dol.set(null);
    this.page.set(1);
  }
  /** the file closes the date popover on a click anywhere else */
  protected outside(e: Event) {
    // the event's path, not its target: a calendar day re-renders away before this runs
    if (this.pop() && !e.composedPath().some((n) => n instanceof HTMLElement && n.classList.contains("fbox"))) this.pop.set(false);
  }
  /** the Date of Loss box opens or closes its popover; a click inside the popover does neither */
  protected dolClick(e: Event) {
    if (e.composedPath().some((n) => n instanceof HTMLElement && n.classList.contains("pop"))) return;
    if (!this.pop()) {
      this.wf.set(this.from());
      this.wt.set(this.to());
    }
    this.pop.set(!this.pop());
  }
  protected open(c: WbRow) {
    this.lens.close();
    void this.router.navigateByUrl(`/claims/${c.claim_id}/${STAGE_ROUTE[c.step] ?? "initial-review"}`).then(() => scrollTo(0, 0));
  }

  private readonly reprocess = injectMutation(() => ({
    mutationFn: (url: string) => api.post<unknown>(url),
  }));
  protected retry(c: WbRow) {
    this.retrying.set(c.claim_id);
    this.reprocess.mutate(c.retry_url!, {
      onSuccess: () => this.toasts.show(`${c.claim_id} queued for reprocessing`),
      onError: (e) => this.toasts.show(errText(e)),
      onSettled: () => {
        this.retrying.set(null);
        void this.qc.invalidateQueries({ queryKey: ["workbench"] });
      },
    });
  }
}
