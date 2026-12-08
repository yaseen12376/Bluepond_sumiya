import { Component, computed, inject, input, signal } from "@angular/core";
import { injectMutation, injectQuery, QueryClient } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { DocT, FindingT, Ref, StageCheckT, StageChecksT } from "../lib/types";
import { ddt, usd } from "./fmt";
import { CasIcon } from "./icons";
import { Lens, lensItems } from "./lens";
import { errText, Toasts } from "./ui";

/* The prototype's review block (reviewBlock / flagRow): "Flagged Findings (n)" on a soft red card, one row per finding
 * with its sources, the Lens button and the expand chevron; opened, the detail and the four decisions (Confirm
 * discrepancy, Resolve — no issue, Request information, Waive with a required note). Under it, "Verified Checks (n)"
 * folds the checks the rules passed. Findings are the server's (GET /api/claims/:id/findings), decided through
 * POST /api/findings/:id/disposition (one audit row each); checks are GET /api/claims/:id/checks?stage=. */

/* ---------- data ---------- */

/** Every finding of the claim, once (each stage filters its own). */
export function injectFindings(claimId: () => string) {
  return injectQuery(() => ({
    queryKey: ["claim", claimId(), "findings"],
    queryFn: () => api.get<FindingT[]>(`/api/claims/${claimId()}/findings`),
    enabled: !!claimId(),
    refetchInterval: 20_000,
  }));
}

/** The claim's documents (names and kinds for the source labels and the Lens tabs). */
export function injectDocs(claimId: () => string) {
  return injectQuery(() => ({
    queryKey: ["claim", claimId(), "docs"],
    queryFn: () => api.get<DocT[]>(`/api/claims/${claimId()}/documents`),
    enabled: !!claimId(),
    staleTime: 60_000,
  }));
}

/** The checks one stage passed. */
export function injectChecks(claimId: () => string, stage: () => string) {
  return injectQuery(() => ({
    queryKey: ["claim", claimId(), "checks", stage()],
    queryFn: () => api.get<StageChecksT>(`/api/claims/${claimId()}/checks?stage=${encodeURIComponent(stage())}`),
    enabled: !!claimId() && !!stage(),
    staleTime: 30_000,
  }));
}

/* ---------- the file's decisions ---------- */

/** A decided finding's chip: the file's words and colours (decChip). */
export function decisionChip(status: string): { text: string; cls: string } | null {
  switch (status) {
    case "accepted":
      return { text: "Confirmed", cls: "c-i" };
    case "rejected":
    case "resolved":
      return { text: "Resolved", cls: "c-v" };
    case "under_review":
      return { text: "Info Requested", cls: "c-f" };
    case "waived":
      return { text: "Waived", cls: "c-n" };
    case "unable_to_verify":
      return { text: "Unable to verify", cls: "c-n" };
    case "not_applicable":
      return { text: "Not applicable", cls: "c-n" };
    default:
      return null;
  }
}
/** The file's resolved(): Confirmed, Resolved or Waived. */
export const isDecided = (status: string) => ["accepted", "rejected", "resolved", "waived", "unable_to_verify", "not_applicable"].includes(status);

const VERBS = [
  { v: "accepted", label: "Confirm discrepancy", cls: "btn s" },
  { v: "rejected", label: "Resolve — no issue", cls: "btn o s" },
  { v: "under_review", label: "Request information", cls: "btn o s" },
  { v: "waived", label: "Waive", cls: "btn o s" },
] as const;

/** The first sentence of a finding's detail: the row's one-line description (the full detail opens under it). */
export function firstSentence(s: string | null | undefined): string {
  const t = (s ?? "").trim();
  const m = t.match(/^(.+?[.!?])(\s|$)/);
  return m ? m[1] : t;
}

/** A source's label: the document's type (else its file name) and page, as the file's "FNOL · p.1". */
export function refLabel(r: Ref, docs: DocT[] | undefined): string {
  const d = docs?.find((x) => x.id === r.document_id);
  const name = d ? (d.doc_type_label && d.doc_type_label !== "Unclassified" ? d.doc_type_label : d.filename) : "Document";
  return d?.kind === "image" ? name : `${name} · p.${r.page || 1}`;
}

/* ---------- a finding row ---------- */

/** The value a finding states as read (its `submitted`), so the Lens can mark the form box that prints it. */
function stated(f: FindingT): string | null {
  const v = f.data?.["submitted"];
  return typeof v === "string" && v.trim() && v !== "None" ? v : null;
}

@Component({
  selector: "cas-flag-row",
  imports: [CasIcon],
  host: { class: "contents" },
  template: `
    @let f = finding();
    <div class="frow">
      <cas-i n="warn" />
      <div class="t">
        {{ f.title }}
        @if (chip(); as c) {
          <div style="margin-top:2px"><span [class]="'chip ' + c.cls">{{ c.text }}</span></div>
        }
      </div>
      <div class="d">{{ desc() }}</div>
      <div class="fsrc" style="display:flex;gap:10px;align-items:center">
        @if (photo(); as p) {
          <div class="thumb" role="button" [attr.aria-label]="'Open ' + p.name" (click)="openLens(p.i)">
            <img [src]="'/files/documents/' + p.id + '/thumb/1'" alt="" loading="lazy" /><small>{{ p.name }}</small>
          </div>
        }
        <div class="refs">
          @for (r of sources(); track $index; let i = $index) {
            <button type="button" (click)="openLens(i)"><cas-i [n]="r.image ? 'img' : 'doc'" />{{ r.label }}</button>
          }
        </div>
      </div>
      <button class="ic" type="button" title="Open source documents" [attr.aria-label]="'Open source documents for ' + f.title" [disabled]="!sources().length" (click)="openLens(0)">
        <cas-i n="search" />
      </button>
      <button class="ic bare" type="button" aria-label="Expand details" [style.transform]="'rotate(' + (open() ? 90 : 0) + 'deg)'" (click)="open.set(!open())">
        <cas-i n="chev" />
      </button>
      @if (open()) {
        <div class="fdet">
          <div>{{ f.detail || f.title }}</div>
          @if (f.amount) {
            <table>
              <tbody>
                <tr><th>Amount</th><td>{{ usd(f.amount) }}</td></tr>
              </tbody>
            </table>
          }
          @if (f.disposition && chip()) {
            <div class="demo" style="margin-top:8px">
              Decision: <b>{{ chip()!.text }}</b> by {{ f.disposition.by }} on {{ ddt(f.disposition.at) }}{{ f.disposition.reason && !isLabel(f.disposition.reason) ? " — “" + f.disposition.reason + "”" : "" }}
            </div>
          }
          <div class="dec">
            <input #note [id]="'n-' + f.id" placeholder="Reviewer note (required to waive)" [style.border-color]="noteErr() ? 'var(--red)' : null" (input)="noteErr.set(false)" />
            @for (b of verbs; track b.v) {
              <button [class]="b.cls" type="button" [disabled]="save.isPending()" (click)="decide(b.v, b.label, note)">{{ b.label }}</button>
            }
          </div>
        </div>
      }
    </div>
  `,
})
export class CasFlagRow {
  readonly finding = input.required<FindingT>();
  readonly claimId = input.required<string>();
  readonly docs = input<DocT[] | undefined>(undefined);
  protected readonly open = signal(false);
  protected readonly noteErr = signal(false);
  protected readonly verbs = VERBS;
  protected readonly usd = usd;
  protected readonly ddt = ddt;
  private readonly lens = inject(Lens);
  private readonly toasts = inject(Toasts);
  private readonly qc = inject(QueryClient);

  protected readonly chip = computed(() => decisionChip(this.finding().status));
  protected readonly desc = computed(() => firstSentence(this.finding().detail) || this.finding().title);
  /** one source per cited document page, in the Lens's order */
  protected readonly sources = computed(() =>
    lensItems(this.finding().refs).map((it) => {
      const d = this.docs()?.find((x) => x.id === it.doc);
      return { label: refLabel(it.refs[0], this.docs()), image: d?.kind === "image" };
    }),
  );
  /** a cited photo: the file's thumbnail beside the sources */
  protected readonly photo = computed(() => {
    const items = lensItems(this.finding().refs);
    const i = items.findIndex((it) => this.docs()?.find((x) => x.id === it.doc)?.kind === "image");
    if (i < 0) return null;
    const d = this.docs()!.find((x) => x.id === items[i].doc)!;
    return { i, id: d.id, name: d.filename };
  });

  protected isLabel(reason: string) {
    return VERBS.some((b) => b.label === reason);
  }

  protected openLens(i: number) {
    const f = this.finding();
    this.lens.open(this.claimId(), f.title, this.desc(), f.refs, i, false, stated(f));
  }

  protected readonly save = injectMutation(() => ({
    mutationFn: (v: { status: string; reason: string }) => api.post<FindingT>(`/api/findings/${this.finding().id}/disposition`, v),
    onSuccess: () => {
      void this.qc.invalidateQueries({ queryKey: ["claim", this.claimId()] });
      void this.qc.invalidateQueries({ queryKey: ["workbench"] });
    },
    onError: (e: unknown) => this.toasts.show(errText(e)),
  }));

  protected decide(status: string, label: string, el: HTMLInputElement) {
    // the server keeps reasons of 3+ characters: a shorter note counts as no note
    const typed = el.value.trim();
    const note = typed.length >= 3 ? typed : "";
    if (status === "waived" && !note) {
      el.focus();
      this.noteErr.set(true);
      this.toasts.show("A reason is required to record an authorised waiver");
      return;
    }
    // the server keeps a reason with every decision but a confirm; the button's own words stand in when no note is typed
    const reason = status === "accepted" ? typed : note || label;
    this.save.mutate({ status, reason }, { onSuccess: () => (el.value = "") });
  }
}

/* ---------- the review block ---------- */

@Component({
  selector: "cas-review-block",
  imports: [CasIcon, CasFlagRow],
  host: { class: "contents" },
  template: `
    @if (title()) {
      <h2>
        <cas-i n="clip" />{{ title() }}
        @if (badge()) {
          <span class="badge">{{ flagged().length + verified().length }} Checks</span>
        }
      </h2>
    }
    <div class="flag">
      <h3><cas-i n="warn" />Flagged Findings ({{ flagged().length }})</h3>
      @for (f of flagged(); track f.id) {
        <cas-flag-row [finding]="f" [claimId]="claimId()" [docs]="docs.data()" />
      }
    </div>
    <div class="ver">
      <button type="button" [attr.aria-expanded]="vopen()" (click)="vset.set(!vopen())">
        <cas-i n="ok" />Verified Checks ({{ verified().length }})<cas-i n="down" [rot]="vopen() ? 180 : 0" />
      </button>
      @if (vopen()) {
        @if (layout() === "one") {
          <div class="vgrid one">
            @for (v of verified(); track $index) {
              <div class="vrow vw">
                <cas-i n="ok" [s]="18" /><b class="vn">{{ v.label }}</b><span class="vd">{{ vdesc(v) }}</span
                ><span class="vr"><cas-i n="doc" />{{ vsrc(v) }}</span>
                <button class="ic" type="button" [attr.aria-label]="'Open source for ' + v.label" [disabled]="!v.source_refs.length" (click)="openCheck(v)">
                  <cas-i n="search" />
                </button>
              </div>
            }
          </div>
        } @else {
          <div class="vgrid">
            @for (v of verified(); track $index) {
              <div class="vrow">
                <cas-i n="ok" [s]="18" />
                <div class="vt">
                  {{ v.label }}
                  @if (vsmall(v); as sm) {
                    <br /><small>{{ sm }}</small>
                  }
                </div>
                <button class="ic bare" type="button" [attr.aria-label]="'Open source for ' + v.label" [disabled]="!v.source_refs.length" (click)="openCheck(v)">
                  <cas-i n="search" />
                </button>
              </div>
            }
          </div>
        }
      }
    </div>
  `,
})
export class CasReviewBlock {
  readonly claimId = input.required<string>();
  /** the server stages this block shows (Settlement shows sol + settlement) */
  readonly stages = input.required<string[]>();
  readonly title = input("");
  readonly badge = input(false);
  /** "one": the Estimate's one-column verified rows (name, description, source); else the two-column grid */
  readonly layout = input<"grid" | "one">("grid");
  /** Verified Checks start open (the file opens the Estimate's) */
  readonly startOpen = input(false);
  /** which findings and checks belong here when a stage is split in two (Invoices) */
  readonly pickFinding = input<((f: FindingT) => boolean) | null>(null);
  readonly pickCheck = input<((c: StageCheckT) => boolean) | null>(null);

  private readonly lens = inject(Lens);
  protected readonly findings = injectFindings(() => this.claimId());
  protected readonly docs = injectDocs(() => this.claimId());
  private readonly c0 = injectChecks(() => this.claimId(), () => this.stages()[0] ?? "");
  private readonly c1 = injectChecks(() => this.claimId(), () => this.stages()[1] ?? "");
  /** the person's toggle; until then the block's default */
  protected readonly vset = signal<boolean | null>(null);
  protected readonly vopen = computed(() => this.vset() ?? this.startOpen());

  readonly flagged = computed(() => {
    const st = this.stages();
    const pick = this.pickFinding();
    return (this.findings.data() ?? []).filter((f) => st.includes(f.stage) && (!pick || pick(f)));
  });
  readonly verified = computed(() => {
    const pick = this.pickCheck();
    const all = [...(this.c0.data()?.passed ?? []), ...(this.stages()[1] ? (this.c1.data()?.passed ?? []) : [])];
    return pick ? all.filter(pick) : all;
  });

  /** "how it compares": the value read and what it was checked against */
  protected vsmall(c: StageCheckT): string | null {
    if (c.value && c.reference && c.value !== c.reference) return `${c.value} · against ${c.reference}`;
    return c.value ?? c.reference ?? null;
  }
  protected vdesc(c: StageCheckT): string {
    return c.reason ?? this.vsmall(c) ?? "Check passed against the source evidence.";
  }
  protected vsrc(c: StageCheckT): string {
    const items = lensItems(c.source_refs);
    return items.map((it) => refLabel(it.refs[0], this.docs.data())).join(", ") || "-";
  }
  protected openCheck(c: StageCheckT) {
    this.lens.open(this.claimId(), c.label, this.vsmall(c) || "Check passed against the source evidence below.", c.source_refs, 0, true, c.value);
  }
}
