import { Component, computed, inject, input, signal } from "@angular/core";
import { injectQuery, QueryClient } from "@tanstack/angular-query";
import { api, ApiError } from "../../lib/api";
import type { ClaimDetail, SettlementViewT, StageChecksT } from "../../lib/types";
import type { BridgeRowT, SettlementExtraT, SolViewT } from "../../lib/types/settlement";
import { cents, dd, ddt, usd } from "../fmt";
import { CasDate, CasSelect, type CasOption } from "../controls";
import { CasIcon } from "../icons";
import { Lens } from "../lens";
import { CasReviewBlock, injectDocs, injectFindings } from "../review";
import { CasModal, errText, Toasts } from "../ui";

/* The prototype's "Settlement & Closure" stage (stSET + the approve / request / confirm / pack / close handlers), on the
 * server's own figures. Every amount is a Decimal string the server computed and is only re-printed here; the browser
 * never adds or subtracts money. The file's one-click "Approve Settlement" runs the server steps in order (calculate,
 * submit, then each pending approval level) and shows the server's refusal when a rule stops it (segregation of duties,
 * authority limit). Reads: GET /settlement, /sol, /findings. Writes: POST /settlement/calculate, /settlement/submit,
 * /settlement/approvals/{level}, /payments/request, /payments/{id}/status, /report, /close. */

type SV = SettlementViewT & SettlementExtraT;
const SOURCES = ["Carrier treasury system", "Bank remittance advice", "Payee acknowledgement"];
const SRC_NOTE = "Confirmation source: ";

/** A message from a failed call; a refusal that lists problems shows them after the message. */
function failText(e: unknown): string {
  if (e instanceof ApiError && e.problems.length) return `${e.message}: ${e.problems.join("; ")}`;
  return errText(e);
}

/** "-" prefix for a "Less ..." row: the sign of a figure the server sent, not arithmetic. */
function neg(v: string | null | undefined): string | null {
  if (v === null || v === undefined || v === "") return null;
  if (v.startsWith("-")) return v.slice(1);
  return cents(v) === 0n ? v : `-${v}`;
}

/** The file's "+$5,000": an explicit plus on a positive server difference. */
function signed(v: string | null | undefined): string {
  const c = cents(v);
  if (c === null) return "-";
  return c > 0n ? `+${usd(v)}` : usd(v);
}

interface BridgeLine {
  label: string;
  sol: string | null;
  letter: string | null;
  diff: string;
  cls: "" | "bad" | "ok";
  tot?: boolean;
}

@Component({
  selector: "cas-stage-settlement",
  imports: [CasIcon, CasReviewBlock, CasModal, CasSelect, CasDate],
  host: { class: "contents" },
  template: `
    <div class="ov">
      <div class="ttl"><cas-i n="doc" [s]="26" /><span>Settlement &amp; Closure</span></div>
      <p>{{ para() }}</p>
    </div>

    <div class="card fin">
      <div><small>Latest SOL Amount{{ sol() ? " (" + sol()!.label + ")" : "" }}</small><b>{{ usd(sol()?.net) }}</b></div>
      <div><small>Approved Estimate (RCV)</small><b>{{ usd(res()?.gross) }}</b></div>
      <div><small>Applicable Deductible</small><b>{{ usd(res()?.deductible) }}</b></div>
      <div><small>Recoverable Depreciation</small><b>{{ usd(res()?.recoverable_depreciation_held) }}</b></div>
      <div><small>Non-Recoverable Depreciation</small><b>{{ usd(nonrec()) }}</b></div>
      <div><small>Prior Payments</small><b>{{ usd(res()?.prior_payments) }}</b></div>
      <div><small>Validated Invoice / Expense</small><b>{{ usd(validated()) }}</b></div>
      <div><small>Settlement Letter Amount</small><b [style.color]="off() ? 'var(--red)' : null">{{ usd(letter()?.net) }}</b></div>
      <div class="hi"><small>Net Settlement (reconciled)</small><b>{{ usd(res()?.net) }}</b></div>
      <div><small>Difference</small><b [style.color]="off() ? 'var(--red)' : null">{{ signed(letter()?.difference_vs_sol) }}</b></div>
    </div>

    <div class="g2s" style="margin-bottom:14px">
      <div class="card rev" style="margin:0">
        <h2 style="font-size:17px">
          Calculation Bridge <span class="demo" style="font-weight:400">{{ bridgeSub() }}</span>
        </h2>
        <table class="bridge">
          <thead>
            <tr>
              <th style="text-align:left">Component</th>
              <th class="n">SOL {{ sol()?.label ?? "" }}</th>
              <th class="n">Letter</th>
              <th class="n">Difference</th>
            </tr>
          </thead>
          <tbody>
            @for (r of lines(); track r.label) {
              <tr [class.tot]="r.tot">
                <td>{{ r.label }}</td>
                <td class="n">{{ usd(r.sol) }}</td>
                <td class="n">{{ usd(r.letter) }}</td>
                <td class="n" [class.bad]="r.cls === 'bad'" [class.ok]="r.cls === 'ok'">{{ r.diff }}</td>
              </tr>
            }
          </tbody>
        </table>
        @if (expensesNote(); as n) {
          <div class="demo" style="margin-top:8px">{{ n }}</div>
        }
      </div>

      <div class="card rev" style="margin:0">
        <h2 style="font-size:17px">
          Settlement Letter Intake
          <button class="ic" type="button" style="margin-left:auto" aria-label="Open settlement letter" [disabled]="!letterRefs().length" (click)="openLetter()">
            <cas-i n="search" />
          </button>
        </h2>
        <dl class="kvl">
          <dt>Reference</dt>
          <dd>{{ letter()?.number ?? letter()?.filename ?? "-" }}</dd>
          <dt>Document date</dt>
          <dd>{{ dd(letter()?.date) }}</dd>
          <dt>Sender</dt>
          <dd>-</dd>
          <dt>Policy / Claim</dt>
          <dd>{{ claim().policy_number ?? "-" }} / {{ claim().id }}</dd>
          <dt>Gross amount</dt>
          <dd>{{ usd(letter()?.gross) }}</dd>
          <dt>Net amount</dt>
          <dd>{{ usd(letter()?.net) }}</dd>
          <dt>Payee</dt>
          <dd>{{ letter()?.payee ?? "-" }}</dd>
          <dt>Conditions</dt>
          <dd>
            @if (letter()?.release_terms; as t) {
              {{ t }} <span class="chip c-f">Human review</span>
            } @else {
              -
            }
          </dd>
        </dl>
        <div class="demo" style="margin-top:8px">Release terms are presented for review; legal enforceability is not interpreted.</div>
      </div>
    </div>

    <div class="card rev">
      <cas-review-block [claimId]="claim().id" [stages]="['sol', 'settlement']" title="Settlement Review" [badge]="true" />
    </div>

    <div class="g2s">
      <div class="card rev" style="margin:0">
        <h2 style="font-size:17px">Approval &amp; Payment Status</h2>
        <div class="pstep">
          <div [class.on]="!!letter()"><b>1</b>Settlement Letter Received</div>
          <div [class.on]="approved()"><b>2</b>Settlement Approved</div>
          <div [class.on]="requested()"><b>3</b>Payment Requested</div>
          <div [class.on]="confirmed()"><b>4</b>Payment Confirmed</div>
        </div>
        <div class="pf">
          <div>
            <label>Payment Amount</label><input id="pamt" [value]="usd(payAmount())" readonly />
          </div>
          <div>
            <label>Payee</label><input id="ppayee" #ppayee [value]="payeeV()" (change)="payeeIn.set(ppayee.value)" />
          </div>
          <div>
            <label>Payment Date</label><cas-date btnId="pdate" [value]="dateV()" (changed)="dateIn.set($event)" />
          </div>
          <div>
            <label>Payment Reference</label><input id="pref" #pref placeholder="e.g. ACH-55871" [value]="refV()" (change)="refIn.set(pref.value)" />
          </div>
          <div>
            <label>Payment Status</label><input [value]="payStatus()" readonly />
          </div>
          <div>
            <label>Confirmation Source</label>
            <cas-select variant="field" btnId="psrc" [options]="srcOpts" [value]="srcV()" (changed)="srcIn.set($event)" />
          </div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button
            class="btn s"
            type="button"
            [disabled]="approved() || blk().length > 0 || busy()"
            [attr.title]="blk().length ? blk().length + ' findings unresolved' : ''"
            (click)="approve()"
          >
            Approve Settlement
          </button>
          <button class="btn s o" type="button" [disabled]="!approved() || requested() || busy()" (click)="request(ppayee.value)">Request Payment</button>
          <button class="btn s o" type="button" [disabled]="!requested() || confirmed() || busy()" (click)="confirm(pref.value, dateV(), srcV())">
            Record Payment Confirmation
          </button>
        </div>
        @if (blk().length) {
          <div class="demo" style="margin-top:8px;color:var(--red)">
            Approval blocked: {{ blk().length }} flagged finding(s) across stages need a decision (Confirm, Resolve or authorised Waive).
          </div>
        }
        <div class="demo" style="margin-top:6px">Prototype simulation — no real payment is requested or made.</div>
      </div>

      <div class="card rev" style="margin:0">
        <h2 style="font-size:17px">Closure Controls</h2>
        <ul class="cl-list">
          @for (c of checks(); track $index) {
            <li><cas-i [n]="c.ok ? 'ok' : 'warn'" [s]="18" /><span>{{ c.t }}</span></li>
          }
        </ul>
        <div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap">
          <button class="btn s o" type="button" (click)="pack()">Generate Audit Pack</button>
          <button class="btn s g" type="button" [disabled]="!canClose() || closed() || busy()" (click)="close()">{{ closed() ? "Claim Closed" : "Close Claim" }}</button>
        </div>
      </div>
    </div>

    @if (packOpen()) {
      <cas-modal [title]="'Claim Audit Pack — ' + claim().id" (close)="packOpen.set(false)">
        <table class="lt">
          <tbody>
            @for (r of packRows(); track r[0]) {
              <tr>
                <th>{{ r[0] }}</th>
                <td>{{ r[1] }}</td>
              </tr>
            }
          </tbody>
        </table>
        <p class="demo">Summary of the pack contents. Generated {{ packAt() }}.</p>
      </cas-modal>
    }
  `,
})
export class CasStageSettlement {
  readonly claim = input.required<ClaimDetail>();

  protected readonly usd = usd;
  protected readonly dd = dd;
  protected readonly signed = signed;
  protected readonly sources = SOURCES;
  protected readonly srcOpts: CasOption[] = [{ value: "", label: "Select…" }, ...SOURCES.map((x) => ({ value: x, label: x }))];

  private readonly qc = inject(QueryClient);
  private readonly toasts = inject(Toasts);
  private readonly lens = inject(Lens);

  private readonly id = computed(() => this.claim().id);
  protected readonly view = injectQuery(() => ({
    queryKey: ["claim", this.id(), "settlement"],
    queryFn: () => api.get<SV>(`/api/claims/${this.id()}/settlement`),
    enabled: !!this.id(),
    refetchInterval: 20_000,
  }));
  private readonly solView = injectQuery(() => ({
    queryKey: ["claim", this.id(), "sol"],
    queryFn: () => api.get<SolViewT>(`/api/claims/${this.id()}/sol`),
    enabled: !!this.id(),
    refetchInterval: 20_000,
  }));
  private readonly findings = injectFindings(() => this.id());
  private readonly docs = injectDocs(() => this.id());

  protected readonly busy = signal(false);
  protected readonly packOpen = signal(false);
  protected readonly packAt = signal("");
  private readonly packChecks = signal<number | null>(null);
  protected readonly payeeIn = signal<string | null>(null);
  protected readonly dateIn = signal<string | null>(null);
  protected readonly refIn = signal<string | null>(null);
  protected readonly srcIn = signal<string | null>(null);

  /* ---------- server state ---------- */
  private readonly v = computed(() => this.view.data() ?? null);
  protected readonly calc = computed(() => this.v()?.calculation ?? null);
  /** the stored recommendation while it still holds, else the live one */
  protected readonly res = computed(() => {
    const v = this.v();
    if (!v) return null;
    const c = v.calculation;
    return c && !c.stale ? c.result : v.live.result;
  });
  protected readonly sol = computed(() => this.v()?.sol?.latest ?? this.solView.data()?.latest ?? null);
  protected readonly letter = computed(() => this.v()?.letter ?? this.solView.data()?.letter ?? null);
  private readonly bridge = computed(() => this.solView.data()?.bridge ?? []);
  private readonly brow = (k: string): BridgeRowT | undefined => this.bridge().find((r) => r.key === k);
  protected readonly nonrec = computed(() => this.brow("nonrec_dep")?.app ?? null);
  protected readonly validated = computed(() => this.brow("expenses")?.app ?? null);
  protected readonly off = computed(() => {
    const c = cents(this.letter()?.difference_vs_sol);
    return c !== null && c !== 0n;
  });
  protected readonly expensesNote = computed(() => this.brow("expenses")?.reason ?? "");

  /** the settlement payment in play: the live one, else the last */
  private readonly pay = computed(() => {
    const ps = this.v()?.payments ?? [];
    return ps.find((p) => ["requested", "sent", "confirmed"].includes(p.status)) ?? ps.at(-1) ?? null;
  });
  protected readonly approved = computed(() => this.calc()?.status === "approved" && !this.calc()?.stale);
  protected readonly requested = computed(() => ["requested", "sent", "confirmed"].includes(this.pay()?.status ?? ""));
  protected readonly confirmed = computed(() => this.pay()?.status === "confirmed");
  protected readonly closed = computed(() => !!this.v()?.locked);

  /** flagged findings still waiting for a decision (the file's allFlags().filter(!resolved)) */
  protected readonly blk = computed(() => (this.findings.data() ?? []).filter((f) => f.status === "open" || f.status === "under_review"));
  private readonly total = computed(() => this.findings.data()?.length ?? 0);

  /* ---------- text ---------- */
  protected readonly para = computed(() => {
    const l = this.letter();
    const s = this.sol();
    if (l && s) return `Settlement Letter ${l.number ?? l.filename} has been reconciled against Statement of Loss ${s.label}, the approved estimate, deductible, depreciation, prior payments and validated invoices.`;
    if (l) return `Settlement Letter ${l.number ?? l.filename} has been received; no Statement of Loss has been read yet.`;
    if (s) return `Statement of Loss ${s.label} has been received; no settlement letter has been read yet.`;
    return "No Statement of Loss or settlement letter has been read yet.";
  });
  protected readonly bridgeSub = computed(() => {
    const l = this.letter();
    const s = this.sol();
    return `Deterministic · SOL ${s?.label ?? "-"} vs Settlement Letter ${l?.number ?? "-"}`;
  });

  /** The bridge, line by line: the SOL's figure, the letter's figure where the letter states one, and the server's difference. */
  protected readonly lines = computed<BridgeLine[]>(() => {
    const s = this.sol();
    const l = this.letter();
    const lrow = (k: string) => l?.rows.find((r) => r.key === k);
    const plain = (label: string, sol: string | null | undefined): BridgeLine => ({ label, sol: sol ?? null, letter: null, diff: "-", cls: "" });
    /** a line the letter states too: the server's own comparison of the two */
    const both = (label: string, sol: string | null | undefined, k: string, flip: boolean): BridgeLine => {
      const r = lrow(k);
      const letter = r?.sol ?? null;
      const so = sol ?? null;
      const x = flip ? neg(so) : so;
      const y = flip ? neg(letter) : letter;
      if (!r || letter === null || so === null) return { label, sol: x, letter: y, diff: "-", cls: "" };
      if (letter === so) return { label, sol: x, letter: y, diff: "✓", cls: "ok" };
      if (r.app === so && r.difference !== null) return { label, sol: x, letter: y, diff: signed(r.difference), cls: "bad" };
      return { label, sol: x, letter: y, diff: "-", cls: "" };
    };
    const net = s?.net ?? null;
    const ln = l?.net ?? null;
    const netLine: BridgeLine =
      net !== null && ln !== null && net === ln
        ? { label: "Net settlement", sol: net, letter: ln, diff: "✓", cls: "ok", tot: true }
        : { label: "Net settlement", sol: net, letter: ln, diff: signed(l?.difference_vs_sol), cls: l?.difference_vs_sol ? "bad" : "", tot: true };
    return [
      plain("Approved RCV", this.brow("basis")?.sol),
      plain("Less non-recoverable depreciation", neg(s?.nonrec)),
      plain("Less recoverable depreciation (held)", neg(s?.rec)),
      plain("= Actual Cash Value", null),
      plain("Plus validated invoices / expenses", s?.expenses),
      both("Less deductible", s?.deductible, "deductible", true),
      both("Less prior payments", s?.prior, "prior", true),
      netLine,
    ];
  });

  /* ---------- the payment form ---------- */
  protected readonly payAmount = computed(() => this.pay()?.amount ?? this.res()?.net ?? null);
  protected readonly payeeV = computed(() => this.payeeIn() ?? this.pay()?.payee ?? this.letter()?.payee ?? this.claim().insured_name ?? "");
  protected readonly dateV = computed(() => this.dateIn() ?? this.pay()?.paid_on ?? "");
  protected readonly refV = computed(() => this.refIn() ?? this.pay()?.external_ref ?? "");
  protected readonly srcV = computed(() => {
    const n = this.pay()?.note ?? "";
    return this.srcIn() ?? (n.startsWith(SRC_NOTE) ? n.slice(SRC_NOTE.length) : "");
  });
  protected readonly payStatus = computed(() => {
    const p = this.pay();
    if (!p) return "Not requested";
    if (p.status === "confirmed") return "Confirmed";
    if (p.status === "requested" || p.status === "sent") return "Requested — awaiting confirmation";
    return p.status_label || "Not requested";
  });

  /* ---------- closure controls ---------- */
  private readonly approver = computed(() => {
    const c = this.calc();
    if (!c) return null;
    const last = c.approvals.at(-1) ?? null;
    return last;
  });
  protected readonly checks = computed(() => {
    const s = this.sol();
    const l = this.letter();
    const n = this.blk().length;
    const p = this.pay();
    const a = this.approver();
    let who = "";
    if (a?.status === "approved" && a.by) who = `${a.by}${a.authority_limit ? `, up to ${usd(a.authority_limit)}` : ""}`;
    else if (a) {
      const pend = this.calc()?.approvals.find((x) => x.status === "pending");
      const names = pend?.candidates.map((x) => x.name).join(" or ");
      who = names ? `${names}${pend?.candidates[0]?.authority_limit ? `, up to ${usd(pend.candidates[0].authority_limit)}` : ""}` : a.required_authority ? `authority of at least ${usd(a.required_authority)}` : "";
    }
    return [
      { t: `Latest Statement of Loss (${s?.label ?? "-"}) and Settlement Letter (${l?.number ?? "-"}) confirmed`, ok: !!s && !!l },
      { t: `Mandatory findings resolved or formally waived (${this.total() - n}/${this.total()})`, ok: n === 0 },
      { t: `Settlement approved under authority matrix${who ? ` (${who})` : ""}`, ok: this.approved() },
      { t: "Payment details recorded", ok: !!p && p.status === "confirmed" && !!p.external_ref && !!p.paid_on },
      { t: "Verified payment confirmation received", ok: this.confirmed() },
    ];
  });
  protected readonly canClose = computed(() => this.checks().every((c) => c.ok));

  /* ---------- the audit pack modal ---------- */
  protected readonly packRows = computed<[string, string][]>(() => {
    const s = this.sol();
    const l = this.letter();
    const p = this.pay();
    const st = this.claim().stages;
    const done = st.filter((x) => x.status === "completed" || x.status === "waived").length;
    const n = this.blk().length;
    const c = this.packChecks();
    const diff = l?.difference_vs_sol;
    return [
      ["Claim", `${this.claim().id} · ${this.claim().insured_name ?? "-"} · ${this.claim().policy_number ?? "-"}`],
      ["Stages reviewed", `${done} of ${st.length}`],
      ["Flagged findings", `${this.total()} (${this.total() - n} decided)`],
      ["Verified checks", c === null ? "-" : String(c)],
      ["Statement of Loss", s ? `${s.label} — net ${usd(s.net)}` : "-"],
      ["Settlement letter", l ? `${l.number ?? l.filename} — net ${usd(l.net)}${diff ? ` (difference ${signed(diff)})` : ""}` : "-"],
      ["Approval", this.approved() ? "Approved" : "Pending"],
      ["Payment", this.confirmed() ? `Confirmed — ${p?.external_ref ?? "-"}` : this.requested() ? "Requested, not confirmed" : "Not requested"],
      ["Source documents", this.docs.data() ? `${this.docs.data()!.length} documents` : "-"],
    ];
  });

  /* ---------- actions ---------- */
  private async run(fn: () => Promise<void>): Promise<void> {
    this.busy.set(true);
    try {
      await fn();
    } catch (e) {
      this.toasts.show(failText(e));
    } finally {
      await this.qc.invalidateQueries({ queryKey: ["claim", this.id()] });
      void this.qc.invalidateQueries({ queryKey: ["workbench"] });
      this.busy.set(false);
    }
  }
  private post(path: string, body: unknown = {}) {
    return api.post<SV>(`/api/claims/${this.id()}/${path}`, body);
  }

  /** The file's Approve Settlement: one click runs what the server needs, in order. */
  protected approve() {
    return this.run(async () => {
      let s = await api.get<SV>(`/api/claims/${this.id()}/settlement`);
      let c = s.calculation;
      // A settlement an approver rejected or returned is not re-run until its inputs change (a decision, a document):
      // the approver's reason is shown instead, so one click never resubmits what was sent back.
      if (c && !c.stale && (c.status === "rejected" || c.status === "returned")) {
        const a = [...c.approvals].reverse().find((x) => x.status === "rejected" || x.status === "info_requested");
        this.toasts.show(`Settlement ${c.status_label.toLowerCase()}${a?.by ? ` by ${a.by}` : ""}${a?.comment ? ` — “${a.comment}”` : ""}`);
        return;
      }
      if (!c || c.stale || c.status === "rejected" || c.status === "returned") {
        s = await this.post("settlement/calculate");
        c = s.calculation;
      }
      // No acknowledgement is sent for the person: Approve opens only once every flagged finding has a person's decision,
      // and anything the server still wants acknowledged comes back as its refusal, shown in the toast.
      if (c?.status === "draft") {
        s = await this.post("settlement/submit", { comment: "Recommended from Settlement & Closure" });
        c = s.calculation;
      }
      for (let i = 0; i < 4 && c?.status === "submitted" && c.pending_level !== null; i++) {
        s = await this.post(`settlement/approvals/${c.pending_level}`, { action: "approve", comment: "Approved from Settlement & Closure" });
        c = s.calculation;
      }
      if (c?.status !== "approved") this.toasts.show(`Settlement is ${(c?.status_label ?? "not calculated").toLowerCase()}`);
    });
  }

  protected request(payee: string) {
    return this.run(async () => {
      await this.post("payments/request", { payee: payee.trim() || null });
    });
  }

  protected confirm(ref: string, date: string, src: string) {
    const r = ref.trim();
    if (!r || !date || !src) {
      this.toasts.show("Enter payment date, reference and confirmation source");
      return;
    }
    const p = this.pay();
    if (!p || !["requested", "sent"].includes(p.status)) {
      this.toasts.show("Request Payment first");
      return;
    }
    return this.run(async () => {
      await this.post(`payments/${p.id}/status`, { status: "confirmed", external_ref: r, paid_on: date, note: SRC_NOTE + src });
    });
  }

  protected pack() {
    this.packAt.set(ddt(new Date().toISOString()));
    this.packChecks.set(null);
    this.packOpen.set(true);
    const stages = this.claim().stages.map((s) => s.key);
    void Promise.all(
      stages.map((k) =>
        this.qc.fetchQuery({
          queryKey: ["claim", this.id(), "checks", k],
          queryFn: () => api.get<StageChecksT>(`/api/claims/${this.id()}/checks?stage=${encodeURIComponent(k)}`),
          staleTime: 30_000,
        }),
      ),
    )
      .then((all) => this.packChecks.set(all.reduce((n, x) => n + x.passed.length, 0)))
      .catch(() => undefined);
    // the server makes the report the closure needs when the pack is generated
    return this.run(async () => {
      await this.post("report");
    });
  }

  protected close() {
    return this.run(async () => {
      let s = await api.get<SV>(`/api/claims/${this.id()}/settlement`);
      if (!s.closure.report?.current) s = await this.post("report");
      await this.post("close", {});
      this.toasts.show(`${this.id()} closed`);
    });
  }

  protected readonly letterRefs = computed(() => [...(this.letter()?.refs ?? []), ...(this.sol()?.refs ?? [])]);
  protected openLetter() {
    this.lens.open(this.id(), "Settlement Letter", `${this.letter()?.number ?? this.letter()?.filename ?? "Settlement letter"} extracted values`, this.letterRefs(), 0, true);
  }
}
