import { Component, computed, inject, input, signal } from "@angular/core";
import { injectMutation, injectQuery, QueryClient } from "@tanstack/angular-query";
import { api } from "../../lib/api";
import { money } from "../../lib/format";
import { RC_STATUSES, type RcCategory, type RcItem, type RcStatus, type RuleChecksT } from "../../lib/types/estimate";
import { cents, ddt, kfmt, num2, usd } from "../fmt";
import { CasSelect, type CasOption } from "../controls";
import { CasIcon } from "../icons";
import { Lens } from "../lens";
import { CasModal, errText, Toasts } from "../ui";

/* The prototype's Rule Checks tab (rcList / rcCat / liForm and the rc* handlers) on the real endpoints:
 * GET /api/claims/:id/rule-checks, POST .../items (Add Line Item), PATCH .../items/:fid (Edit), POST .../status (the status
 * select and Approve All), POST .../items/:fid/comments, POST .../hide (Delete, Delete All). Amounts are the server's
 * strings; nothing is added up here. The server always lists its ten rules: a category is "present" when it holds a line
 * item (or was just added here), so Delete All removes it from the list and Add Category offers the others. */

type Dlg = null | "add" | "form" | "com" | "delall";

@Component({
  selector: "cas-rule-checks",
  imports: [CasIcon, CasModal, CasSelect],
  host: { class: "contents" },
  template: `
    @if (q.isError()) {
      <div class="na">{{ errText(q.error()) }}</div>
    } @else if (q.data(); as d) {
      @if (cat(); as c) {
        <div class="rch" style="display:flex;justify-content:space-between;align-items:center;gap:8px 12px;margin-bottom:10px">
          <button class="link" style="padding:0;font-weight:500;color:var(--mute)" (click)="back()">← Back to Review Findings</button>
          <span class="cnt c-p" style="border-radius:10px">Leakage Identified <b style="margin-left:4px">{{ usd(c.leakage) }}</b></span>
        </div>
        <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap;margin-bottom:14px">
          <h2 style="margin:0;font-size:21px"><span class="dotc" [style.background]="col(c.code)"></span>{{ c.name }}</h2>
          <div style="margin-left:auto;display:flex;gap:12px;align-items:center;flex-wrap:wrap">
            <label class="sa" style="display:flex;gap:8px;align-items:center"><input type="checkbox" [checked]="allSel()" (change)="selectAll($any($event.target).checked)" /> Select All</label>
            <label class="fbox" style="padding:4px 10px"
              ><small>Status</small
              ><cas-select ariaLabel="Status" [options]="bulkOpts" [value]="bulk()" (changed)="bulk.set($event)" /></label
            >
            <button class="btn s" [disabled]="!selN()" (click)="approve()">Approve All{{ selN() ? " (" + selN() + ")" : "" }}</button>
            <button class="link" style="color:var(--red)" [disabled]="!items().length" (click)="openDlg('delall')">🗑 Delete All</button>
          </div>
        </div>
        @if (c.alert) {
          <div class="alert">{{ c.alert }}</div>
        }
        <div style="border:1px solid var(--line);border-radius:12px;padding:14px 16px">
          <div style="display:flex;align-items:center;gap:12px;margin-bottom:10px;flex-wrap:wrap">
            <span style="color:var(--mute);font-weight:600">Flagged Line Items ({{ items().length }})</span
            ><button class="btn o s" style="color:var(--ink);border-color:var(--line)" (click)="addItem()">+ Add Line Item</button>
            <span style="margin-left:auto;font-size:12.5px;color:var(--mute);display:flex;gap:14px"
              ><span><span class="dotc" style="background:var(--red)"></span>Potential: {{ c.counts.Potential }}</span
              ><span><span class="dotc" style="background:#9aa"></span>Acceptable: {{ c.counts.Acceptable }}</span
              ><span><span class="dotc" style="background:#f59f00"></span>Pending: {{ c.counts.Pending }}</span></span
            >
          </div>
          <div class="fbox search"><cas-i n="search" /><input placeholder="Search line items…" [value]="liq()" (input)="liq.set($any($event.target).value)" /></div>
          <div style="overflow-x:auto">
            <table class="lit">
              <thead>
                <tr>
                  <th></th>
                  <th>DESCRIPTION</th>
                  <th class="n">LEAKAGE IDENTIFIED</th>
                  <th class="n">RCV</th>
                  <th class="n">ACV</th>
                  <th class="n">TOTAL</th>
                  <th>PAGE</th>
                  <th>STATUS</th>
                  <th class="n">CORRECTED AMOUNT</th>
                  <th>COMMENTS</th>
                  <th>VIEW</th>
                  <th>EDIT</th>
                  <th>DELETE</th>
                </tr>
              </thead>
              <tbody>
                @for (i of shownItems(); track i.id) {
                  <tr [class]="shown(i) === 'Acceptable' ? 'acc' : shown(i) === 'Potential' ? 'pot' : ''" [id]="'row-' + i.id">
                    <td><input type="checkbox" [checked]="!!sel()[i.id]" (change)="toggle(i.id, $any($event.target).checked)" aria-label="Select line item" /></td>
                    <td class="ds">
                      <b>{{ i.section ?? "" }}</b><small>{{ i.description ?? "" }}</small>
                    </td>
                    <td class="n">{{ num2(i.leakage) }}</td>
                    <td class="n">{{ num2(i.rcv) }}</td>
                    <td class="n">{{ num2(i.acv) }}</td>
                    <td class="n">{{ num2(i.total) }}</td>
                    <td>{{ i.page ?? "-" }}</td>
                    <td>
                      <cas-select
                        variant="pill"
                        [tone]="shown(i)"
                        [fixed]="true"
                        ariaLabel="Status"
                        [options]="statusOpts"
                        [value]="shown(i)"
                        (changed)="setOne(i, $event)"
                      />
                    </td>
                    <td class="n">{{ num2(i.corrected_amount) }}</td>
                    <td>
                      <button class="lic" (click)="comments(i)" aria-label="Comments" style="position:relative">
                        💬@if (i.comments.length) {
                          <span class="chip c-p" style="position:absolute;top:-6px;right:-8px;padding:0 5px;font-size:10px">{{ i.comments.length }}</span>
                        }
                      </button>
                    </td>
                    <td>
                      <button class="lic" (click)="view(c, i)" aria-label="View source document" style="color:var(--blu)"><cas-i n="eye" [s]="19" /></button>
                    </td>
                    <td>
                      <button class="lic" (click)="edit(i)" aria-label="Edit">✎</button>
                    </td>
                    <td>
                      <button class="lic" (click)="del(i)" aria-label="Delete" style="color:var(--red)">🗑</button>
                    </td>
                  </tr>
                } @empty {
                  <tr>
                    <td colspan="13" style="text-align:center;color:var(--mute)">
                      {{ items().length ? "No line items match your search." : "A category needs at least one line item — use Add Line Item." }}
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </div>
      } @else {
        <div class="rch" style="display:flex;align-items:center;gap:12px;margin-bottom:14px">
          <h2 style="margin:0;font-size:18px">Review Findings</h2>
          <div style="margin-left:auto;display:flex;gap:12px;align-items:center">
            <button class="btn o s" (click)="openDlg('add')">+ Add Category</button><span class="demo" style="font-size:13px">{{ present().length }} Categories</span>
          </div>
        </div>
        <div class="fbox search" style="margin-bottom:6px"><cas-i n="search" /><input placeholder="Search findings…" [value]="q1()" (input)="q1.set($any($event.target).value)" /></div>
        <table class="rct">
          <thead>
            <tr>
              <th>ITEM DESCRIPTION</th>
              <th style="width:120px">NO. OF ITEMS</th>
              <th style="width:190px">LEAKAGE IDENTIFIED ↓</th>
              <th style="width:150px">ACTION</th>
            </tr>
          </thead>
          <tbody>
            @for (r of rows(); track r.code) {
              <tr (click)="open(r.code)">
                <td>
                  <span class="dotc" [style.background]="col(r.code)"></span><b>{{ r.name }}</b>
                </td>
                <td>
                  <span class="pill">{{ r.count }}</span>
                </td>
                <td>{{ kfmt(r.leakage) }}</td>
                <td>
                  <span class="chip" [class]="'chip ' + (r.status === 'Reviewed' ? 'c-v' : 'c-n')">{{ r.status }}</span>
                  <span style="color:var(--pur);vertical-align:middle"><cas-i n="chev" /></span>
                </td>
              </tr>
            } @empty {
              <tr>
                <td colspan="4" class="na">No categories match your search.</td>
              </tr>
            }
          </tbody>
        </table>
      }

      @if (dlg() === "add") {
        <cas-modal title="+ Add Category" sub="A category needs at least one line item" [purple]="true" [width]="600" (close)="closeDlg()">
          <label style="font-weight:600;font-size:13px">Category <span style="color:var(--red)">*</span></label>
          <cas-select variant="field" style="margin-top:6px" [inline]="true" ariaLabel="Category" [options]="catOpts()" [value]="catPick()" (changed)="catPick.set($event)" />
          <div class="demo" style="margin-top:12px;font-size:13px">
            {{ available().length ? "Pick a category to add its first line item." : "All configured categories are already added." }}
          </div>
          <div id="merr" style="color:var(--red);font-size:13px;min-height:18px;margin-top:6px">{{ err() }}</div>
          <div style="display:flex;justify-content:flex-end;gap:10px">
            <button class="btn o" (click)="closeDlg()">Cancel</button><button class="btn" (click)="addCategory(catPick())">Add Category</button>
          </div>
        </cas-modal>
      }
      @if (dlg() === "form") {
        <cas-modal [title]="editId() ? 'Edit Line Item' : 'Add Line Item'" [sub]="cat()?.name ?? ''" [purple]="true" [width]="600" (close)="closeDlg()">
          <div class="fm">
            <label>Section<input #fsec [value]="v(editItem()?.section)" placeholder="e.g. Roofing" /></label
            ><label>Estimate Page<input #fpage type="number" min="1" [value]="v(editItem()?.page)" /></label>
            <label class="w">Description *<input #fdesc [value]="v(editItem()?.description)" /></label
            ><label>RCV<input #frcv type="number" step="0.01" [value]="v(editItem()?.rcv)" /></label
            ><label>ACV<input #facv type="number" step="0.01" [value]="v(editItem()?.acv)" /></label>
            <label>Total<input #ftot type="number" step="0.01" [value]="v(editItem()?.total)" placeholder="Defaults to RCV" /></label
            ><label>Leakage Identified<input #fleak type="number" step="0.01" [value]="v(editItem()?.leak)" /></label
            ><label>Corrected Amount<input #fcorr type="number" step="0.01" [value]="v(editItem()?.corrected_amount)" /></label>
          </div>
          <div id="merr" style="color:var(--red);font-size:13px;min-height:18px;margin-top:6px">{{ err() }}</div>
          <div style="display:flex;justify-content:flex-end;gap:10px">
            <button class="btn o" (click)="closeDlg()">Cancel</button
            ><button class="btn" (click)="save(fsec.value, fpage.value, fdesc.value, frcv.value, facv.value, ftot.value, fleak.value, fcorr.value)">
              {{ editId() ? "Save Changes" : "Add Line Item" }}
            </button>
          </div>
        </cas-modal>
      }
      @if (dlg() === "com") {
        <cas-modal title="Comments" [sub]="comItem()?.description ?? ''" [purple]="true" [width]="600" (close)="closeDlg()">
          <div style="max-height:220px;overflow:auto;margin-bottom:10px">
            @for (c of comItem()?.comments ?? []; track $index) {
              <div style="border:1px solid var(--line);border-radius:9px;padding:8px 10px;margin-bottom:6px">
                <div class="demo">{{ c.by }} · {{ ddt(c.at) }}</div>
                {{ c.text }}
              </div>
            } @empty {
              <div class="demo">No comments yet.</div>
            }
          </div>
          <div class="fm">
            <label class="w">Add comment<textarea #fcom rows="3"></textarea></label>
          </div>
          <div id="merr" style="color:var(--red);font-size:13px;min-height:18px;margin-top:6px">{{ err() }}</div>
          <div style="display:flex;justify-content:flex-end;gap:10px">
            <button class="btn o" (click)="closeDlg()">Close</button><button class="btn" (click)="addComment(fcom)">Add Comment</button>
          </div>
        </cas-modal>
      }
      @if (dlg() === "delall") {
        <cas-modal title="Delete all line items?" [purple]="true" [width]="600" (close)="closeDlg()">
          <p style="margin:0">
            This removes all {{ items().length }} line items from <b>{{ cat()?.name }}</b
            >. A category needs at least one line item, so the category will be removed too.
          </p>
          <div id="merr" style="color:var(--red);font-size:13px;min-height:18px;margin-top:6px">{{ err() }}</div>
          <div style="display:flex;justify-content:flex-end;gap:10px">
            <button class="btn o" (click)="closeDlg()">Cancel</button
            ><button class="btn" style="background:var(--red);border-color:var(--red)" (click)="deleteAll()">Delete All</button>
          </div>
        </cas-modal>
      }
    }
  `,
})
export class CasRuleChecks {
  readonly claimId = input.required<string>();

  protected readonly usd = usd;
  protected readonly num2 = num2;
  protected readonly kfmt = kfmt;
  protected readonly ddt = ddt;
  protected readonly errText = errText;
  protected readonly statusOpts: CasOption[] = RC_STATUSES.map((x) => ({ value: x, label: x }));
  protected readonly bulkOpts: CasOption[] = [{ value: "", label: "Select status" }, ...RC_STATUSES.map((x) => ({ value: x, label: x }))];
  /** the Add Category dialog's pick */
  protected readonly catPick = signal("");

  private readonly qc = inject(QueryClient);
  private readonly toasts = inject(Toasts);
  private readonly lens = inject(Lens);

  protected readonly q = injectQuery(() => ({
    queryKey: ["claim", this.claimId(), "rule-checks"],
    queryFn: () => api.get<RuleChecksT>(`/api/claims/${this.claimId()}/rule-checks`),
    enabled: !!this.claimId(),
  }));

  /* the file's S.rc */
  protected readonly catCode = signal<string | null>(null);
  protected readonly q1 = signal("");
  protected readonly liq = signal("");
  protected readonly sel = signal<Record<string, boolean>>({});
  protected readonly bulk = signal("");
  protected readonly dlg = signal<Dlg>(null);
  protected readonly editId = signal<string | null>(null);
  protected readonly comId = signal<string | null>(null);
  protected readonly err = signal("");
  /** categories added here that hold no line item yet (the server lists all ten rules) */
  private readonly added = signal<string[]>([]);

  protected readonly present = computed(() => (this.q.data()?.categories ?? []).filter((c) => c.count > 0 || this.added().includes(c.code)));
  protected readonly available = computed(() => (this.q.data()?.categories ?? []).filter((c) => !this.present().some((p) => p.code === c.code)));
  protected readonly catOpts = computed<CasOption[]>(() => [{ value: "", label: "Select a category" }, ...this.available().map((g) => ({ value: g.code, label: g.name }))]);
  protected readonly rows = computed(() => {
    const t = this.q1().toLowerCase();
    return this.present()
      .filter((c) => c.name.toLowerCase().includes(t))
      .sort((a, b) => {
        const x = cents(a.leakage) ?? 0n;
        const y = cents(b.leakage) ?? 0n;
        return x < y ? 1 : x > y ? -1 : 0;
      });
  });
  protected readonly cat = computed<RcCategory | null>(() => {
    const code = this.catCode();
    return code ? (this.present().find((c) => c.code === code) ?? null) : null;
  });
  /** the category's line items (a deleted one is hidden on the server, never counted) */
  protected readonly items = computed(() => (this.cat()?.items ?? []).filter((i) => !i.hidden));
  protected readonly shownItems = computed(() => {
    const t = this.liq().toLowerCase();
    return this.items().filter((i) => `${i.section ?? ""} ${i.description ?? ""}`.toLowerCase().includes(t));
  });
  protected readonly selN = computed(() => this.items().filter((i) => this.sel()[i.id]).length);
  protected readonly allSel = computed(() => this.items().length > 0 && this.selN() === this.items().length);
  protected readonly editItem = computed(() => (this.editId() ? (this.items().find((i) => i.id === this.editId()) ?? null) : null));
  protected readonly comItem = computed(() => (this.comId() ? (this.items().find((i) => i.id === this.comId()) ?? null) : null));

  private static readonly COLORS: Record<string, string> = {
    "EST.L01": "#3b5bdb",
    "EST.L02": "#7048e8",
    "EST.L03": "#f08c00",
    "EST.L04": "#0ca678",
    "EST.L05": "#e64980",
    "EST.L06": "#1098ad",
    "EST.L07": "#5c7cfa",
    "EST.L08": "#ae3ec9",
    "EST.L09": "#74b816",
    "EST.L10": "#868e96",
  };
  protected col = (code: string) => CasRuleChecks.COLORS[code] ?? "#868e96";
  protected v = (x: string | number | null | undefined) => (x === null || x === undefined ? "" : String(x));

  /* ---------- writes ---------- */

  private readonly run = injectMutation(() => ({
    mutationFn: (fn: () => Promise<unknown>) => fn(),
    onSettled: async () => {
      void this.qc.invalidateQueries({ queryKey: ["workbench"] });
      await this.qc.invalidateQueries({ queryKey: ["claim", this.claimId()] });
      // the server's list is read again: its statuses replace the ones shown on pick
      this.picked.set({});
    },
  }));
  /** false when a write is still running (that click is not sent) */
  private write(fn: () => Promise<unknown>, ok: () => void): boolean {
    if (this.run.isPending()) return false;
    this.run.mutate(fn, {
      onSuccess: ok,
      onError: (e) => {
        this.picked.set({});
        if (this.dlg()) this.err.set(errText(e));
        else this.toasts.show(errText(e));
      },
    });
    return true;
  }
  private get base() {
    return `/api/claims/${this.claimId()}/rule-checks`;
  }

  /* ---------- the file's handlers ---------- */

  protected open(code: string) {
    this.catCode.set(code);
    this.sel.set({});
    this.liq.set("");
  }
  protected back() {
    this.catCode.set(null);
  }
  protected openDlg(d: Dlg) {
    if (d === "add") this.catPick.set("");
    this.err.set("");
    this.dlg.set(d);
  }
  protected closeDlg() {
    this.dlg.set(null);
    this.err.set("");
  }
  protected toggle(id: string, on: boolean) {
    this.sel.update((s) => ({ ...s, [id]: on }));
  }
  protected selectAll(on: boolean) {
    this.sel.set(on ? Object.fromEntries(this.items().map((i) => [i.id, true])) : {});
  }

  /** rcview */
  protected view(c: RcCategory, i: RcItem) {
    const pg = i.page ?? 1;
    this.lens.open(
      this.claimId(),
      i.description ?? "",
      `${i.section ?? ""} · RCV ${num2(i.rcv)} · Total ${num2(i.total)} · Estimate p.${pg}${i.note ? " — " + i.note : ""}`,
      i.refs,
      0,
      false,
      i.total ? money(i.total, true) : null,
    );
  }

  /** rcdel: one click, then the toast */
  protected del(i: RcItem) {
    this.write(
      () => api.post(`${this.base}/hide`, { ids: [i.id], reason: "Deleted from Rule Checks", hidden: true }),
      () => {
        this.sel.update(({ [i.id]: _, ...rest }) => rest);
        this.toasts.show("Line item deleted");
      },
    );
  }

  /** rcdelallok: hide every line item; the category goes with them */
  protected deleteAll() {
    const ids = this.items().map((i) => i.id);
    this.write(
      () => api.post(`${this.base}/hide`, { ids, reason: "Deleted from Rule Checks", hidden: true }),
      () => {
        const code = this.catCode();
        this.added.update((a) => a.filter((x) => x !== code));
        this.catCode.set(null);
        this.dlg.set(null);
        this.toasts.show("Category removed");
      },
    );
  }

  /** the status select on a row */
  private setStatus(ids: string[], status: RcStatus, ok: () => void): boolean {
    return this.write(() => api.post(`${this.base}/status`, { ids, status, reason: `Set to ${status} in Rule Checks` }), ok);
  }
  /** a row's pick shows at once (as the browser's select did) until the server's list is read again; an error puts
   *  the server's status back */
  protected readonly picked = signal<Record<string, RcStatus>>({});
  protected shown(i: RcItem): RcStatus {
    return this.picked()[i.id] ?? i.status;
  }
  protected setOne(i: RcItem, status: string) {
    const st = status as RcStatus;
    if (this.setStatus([i.id], st, () => undefined)) this.picked.update((p) => ({ ...p, [i.id]: st }));
  }
  /** rcapprove */
  protected approve() {
    const st = (this.bulk() || "Acceptable") as RcStatus;
    const ids = this.items()
      .filter((i) => this.sel()[i.id])
      .map((i) => i.id);
    this.setStatus(ids, st, () => {
      this.sel.set({});
      this.toasts.show(`${ids.length} line item(s) set to ${st}`);
    });
  }

  /** rcadd / rcaddok */
  protected addCategory(code: string) {
    if (!code) {
      this.err.set("Select a category.");
      return;
    }
    if (this.present().some((c) => c.code === code)) {
      this.err.set("This category already exists.");
      return;
    }
    this.added.update((a) => [...a, code]);
    this.catCode.set(code);
    this.sel.set({});
    this.addItem();
  }

  /** rcli */
  protected addItem() {
    this.editId.set(null);
    this.openDlg("form");
  }
  /** rcedit */
  protected edit(i: RcItem) {
    this.editId.set(i.id);
    this.openDlg("form");
  }

  /** rcsave: typed values go to the server as strings */
  protected save(sec: string, page: string, desc: string, rcv: string, acv: string, tot: string, leak: string, corr: string) {
    const t = (s: string) => s.trim();
    const s = (x: string) => (t(x) === "" ? null : t(x));
    if (!t(desc)) {
      this.err.set("Description is required.");
      return;
    }
    const pg = s(page) === null ? null : Number(t(page));
    const values = { section: t(sec) || "General", description: t(desc), page: pg, rcv: s(rcv), acv: s(acv), total: s(tot) ?? s(rcv), leak: s(leak) ?? "0" };
    const id = this.editId();
    this.err.set("");
    if (id) {
      this.write(
        () => api.patch(`${this.base}/items/${encodeURIComponent(id)}`, { values, corrected_amount: s(corr), reason: "Edited in Rule Checks" }),
        () => this.dlg.set(null),
      );
    } else {
      const rule = this.catCode();
      this.write(
        () => api.post(`${this.base}/items`, { rule, ...values, corrected_amount: s(corr) }),
        () => {
          this.added.update((a) => a.filter((x) => x !== rule));
          this.dlg.set(null);
        },
      );
    }
  }

  /** rccom / rccomadd */
  protected comments(i: RcItem) {
    this.comId.set(i.id);
    this.openDlg("com");
  }
  protected addComment(el: HTMLTextAreaElement) {
    const text = el.value.trim();
    const id = this.comId();
    if (!text) {
      this.err.set("Write a comment first.");
      return;
    }
    this.err.set("");
    this.write(
      () => api.post(`${this.base}/items/${encodeURIComponent(id ?? "")}/comments`, { text }),
      () => this.dlg.set(null),
    );
  }
}
