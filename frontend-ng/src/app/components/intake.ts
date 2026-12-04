import { Component, computed, input, signal } from "@angular/core";
import { RouterLink } from "@angular/router";
import {
  LucideArrowRight,
  LucideBan,
  LucideCircleCheck,
  LucideCloudUpload,
  LucideColumns3,
  LucideFileImage,
  LucideFileSpreadsheet,
  LucideFileText,
  LucideFileType,
  LucideInfo,
  LucideLoaderCircle,
  LucideMail,
  LucideRefreshCw,
  LucideSigma,
  LucideTriangleExclamationPoint,
  LucideX,
} from "@lucide/angular";
import { toast } from "../core/toast";
import { DOC_TYPES } from "../lib/docTypes";
import { ago, dateTime, fileSize, fmtValue } from "../lib/format";
import type { DocDetail, DocT, FieldT, RowT, SovSummaryT } from "../lib/types";
import type { BulkResult, IntakeItemT } from "../lib/types/intake";
import { cx, type Tone as UiTone } from "../ui/cx";
import { UI } from "../ui/index";
import { injectBatchProgress, injectBulkUpload, injectIntakeItems, injectItemAction, injectMailStatus, injectScan, type ItemAction } from "../queries/intake";
import { uploadKind, Dropzone } from "./Dropzone";
import { RowsTable } from "./review";

/* frontend/src/components/intake.tsx.
 *
 * Claim intake and the statement of values: the email card, the SOV card and its links, the bulk upload panel and the
 * email queue. */

/** How an email, sheet or Word file is read: through its PDF reading copy. */
export function copyText(d: DocT): string {
  if (d.kind === "email") return "Reading copy of the email";
  if (d.kind === "sheet") return "Reading copy of the sheet";
  if (d.kind === "docx") return d.meta?.docx?.renderer === "word" ? "Reading copy, converted by Word" : "Text-only reading copy";
  return "Reading copy";
}

/** A file kind's icon (React <KindIcon>): <ui-kind-icon [kind]="d.kind" iconClass="size-4" />. `iconClass` is React's
 * `className` (default "size-4 shrink-0 text-slate-400"). Host: display: contents. */
@Component({
  selector: "ui-kind-icon",
  imports: [LucideMail, LucideFileImage, LucideFileSpreadsheet, LucideFileType, LucideFileText],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @switch (kind()) {
      @case ("email") {<svg lucideMail [class]="iconClass()" aria-hidden="true"></svg>}
      @case ("image") {<svg lucideFileImage [class]="iconClass()" aria-hidden="true"></svg>}
      @case ("sheet") {<svg lucideFileSpreadsheet [class]="iconClass()" aria-hidden="true"></svg>}
      @case ("docx") {<svg lucideFileType [class]="iconClass()" aria-hidden="true"></svg>}
      @default {<svg lucideFileText [class]="iconClass()" aria-hidden="true"></svg>}
    }
  `,
})
export class KindIcon {
  readonly kind = input<string>();
  readonly iconClass = input("size-4 shrink-0 text-slate-400");
}

const typeLabel = (t: string | null) => DOC_TYPES.find(([k]) => k === t)?.[1] ?? "Not read yet";

/** The email's headers, the files filed from it, and what was left out.
 * <ui-email-card [d]="doc" [claimId]="id" />  Nothing when the document has no email facts. Host: display: contents. */
@Component({
  selector: "ui-email-card",
  imports: [UI, RouterLink, KindIcon, LucideMail, LucideBan],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (d().meta?.email; as m) {
      <section uiCard title="Email">
        <svg slot="icon" lucideMail class="size-4 text-brand-600"></svg>
        <span slot="actions" uiPill tone="slate">{{ m.body_type === "html" ? "HTML body" : "Plain text body" }}</span>
        <dl class="-mt-2 divide-y divide-slate-100">
          @if (m.from) {
            <div uiKv label="From"><span class="break-words">{{ m.from }}</span></div>
          }
          @if (m.to) {
            <div uiKv label="To"><span class="break-words">{{ m.to }}</span></div>
          }
          @if (m.cc) {
            <div uiKv label="Cc"><span class="break-words">{{ m.cc }}</span></div>
          }
          @if (m.date) {
            <div uiKv label="Sent">{{ dateTime(m.date) }}</div>
          }
          @if (m.subject) {
            <div uiKv label="Subject"><span class="break-words">{{ m.subject }}</span></div>
          }
        </dl>
        @if (kids().length > 0 || (m.not_filed ?? []).length > 0) {
          <div class="mt-3 text-xs font-medium text-slate-500">{{ kids().length ? kids().length + " attachment" + (kids().length === 1 ? "" : "s") + " filed as documents" : "Attachments" }}</div>
          <ul class="mt-1.5 divide-y divide-slate-100 overflow-hidden rounded-lg ring-1 ring-slate-200">
            @for (k of kids(); track k.id; let i = $index) {
              <li class="anim-fade" [style.--i]="min(i, 8)">
                <a [routerLink]="'/claims/' + claimId() + '/documents/' + k.id" class="flex items-center gap-2.5 px-3 py-2 text-sm transition-colors hover:bg-slate-50">
                  <ui-kind-icon [kind]="k.kind" />
                  <span class="min-w-0 flex-1">
                    <span class="block truncate text-slate-800" [attr.title]="typeLabel(k.doc_type)">{{ typeLabel(k.doc_type) }}</span>
                    <span class="block truncate text-xs text-slate-500">{{ k.filename }}</span>
                  </span>
                  <span uiPill [status]="k.status"></span>
                </a>
              </li>
            }
            @for (n of m.not_filed ?? []; track $index) {
              <li class="flex items-start gap-2.5 bg-slate-50/60 px-3 py-2 text-xs text-slate-500">
                <svg lucideBan class="mt-0.5 size-3.5 shrink-0 text-slate-400" aria-hidden="true"></svg>
                <span class="min-w-0">
                  <span class="block truncate font-medium text-slate-600">{{ n.filename }}</span>
                  Not filed: {{ n.reason }}
                </span>
              </li>
            }
          </ul>
        }
        @if (left().length > 0) {
          <p class="mt-2 text-xs leading-relaxed text-slate-500">Left in the email: {{ left().join(" and ") }}.</p>
        }
      </section>
    }
  `,
})
export class EmailCard {
  readonly d = input.required<DocDetail>();
  readonly claimId = input.required<string>();
  protected readonly dateTime = dateTime;
  protected readonly typeLabel = typeLabel;
  protected readonly min = Math.min;
  protected readonly kids = computed(() => (this.d().children ?? []).filter((k) => k.status !== "retired" && k.page_from == null));
  protected readonly left = computed(() => {
    const m = this.d().meta?.email;
    if (!m) return [];
    return [
      m.inline_images_skipped > 0 && `${m.inline_images_skipped} small inline image${m.inline_images_skipped === 1 ? "" : "s"} (logos, signatures)`,
      m.other_parts_skipped > 0 && `${m.other_parts_skipped} other part${m.other_parts_skipped === 1 ? "" : "s"} (calendar invites, Outlook data)`,
    ].filter(Boolean) as string[];
  });
}

const PARTS: [string, string][] = [
  ["building_value", "building"],
  ["contents_value", "contents"],
  ["bi_value", "BI"],
  ["other_value", "other"],
];

const compactUsd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", notation: "compact", maximumFractionDigits: 2 });
/** "$1.2M" for a printed money value, "—" when it has no digits. */
export function short(v: string | null | undefined): string {
  const n = Number(String(v ?? "").replace(/[^0-9.-]/g, ""));
  return v && /\d/.test(v) && Number.isFinite(n) ? compactUsd.format(n) : "—";
}

export type SovTone = "ok" | "warn" | "info";
export type SovTile = { key: string; label: string; value: string; exact?: string; status?: string };

/** The tiles above the SOV card: locations, then the totals the sheet or its columns give. */
export function sovTiles(sov: SovSummaryT, fields: FieldT[]): SovTile[] {
  const field = (k: string) => fields.find((f) => f.name === k);
  return [
    { key: "locations", label: "Locations", value: sov.locations.toLocaleString("en-US") },
    ...(
      [
        ["total_tiv", "tiv", "Total TIV"],
        ["total_building", "building_value", "Building"],
        ["total_contents", "contents_value", "Contents"],
        ["total_bi", "bi_value", "Business income"],
      ] as const
    )
      .filter(([k, col]) => field(k) || sov.columns.includes(col))
      .map(([k, col, label]) => {
        const f = field(k);
        const v = f ? f.value : (sov.sums[col] ?? null);
        return { key: k, label, value: short(v), exact: fmtValue(v, "money"), status: f?.check.status };
      }),
  ];
}

/** The lines under the tiles: how the value columns add up, the totals row, and what was read from the header. */
export function sovChecks(sov: SovSummaryT, fields: FieldT[]): { tone: SovTone; text: string }[] {
  const parts = PARTS.filter(([c]) => sov.columns.includes(c)).map(([, w]) => w);
  const partsText = parts.join(" + ");
  const vals = sov.values;
  const totalsChecks = fields.filter((f) => f.name.startsWith("total_")).map((f) => f.check.status);
  const checks: { tone: SovTone; text: string }[] = [];
  if (vals.method === "sum" && parts.length) {
    // counted over every sheet row with a TIV, so subtotal and totals rows are included
    const [a, n] = [vals.rows_adding_up ?? 0, vals.rows ?? 0].map((x) => x.toLocaleString("en-US"));
    const lead = `${partsText[0].toUpperCase()}${partsText.slice(1)} equals the TIV`;
    checks.push({
      tone: vals.rows_adding_up === vals.rows ? "ok" : "warn",
      text: vals.rows_adding_up === vals.rows ? `${lead} on every row that has one (${n})` : `${lead} on ${a} of the ${n} rows that have one`,
    });
  } else checks.push({ tone: "info", text: "No set of value columns adds up to the TIV, so the columns were picked by their names" });
  if (vals.other_sets)
    checks.push({ tone: "warn", text: `Another set of columns also adds up to the TIV on ${vals.other_set_rows ?? "some"} rows. Check which values are current.` });
  if (sov.totals_row)
    checks.push(
      totalsChecks.includes("conflict")
        ? { tone: "warn", text: `The totals row (R${sov.totals_row}) differs from the sum of the rows. A reviewer decides which is right.` }
        : { tone: "ok", text: `The sheet's totals row (R${sov.totals_row}) matches the sum of the rows` },
    );
  else checks.push({ tone: "info", text: "The sheet has no totals row, so the totals are added up from the cited rows" });
  checks.push({
    tone: "info",
    text:
      `${sov.columns.length} columns read from the header on row ${sov.header_row}` +
      (sov.subtotal_rows ? `, ${sov.subtotal_rows} subtotal row${sov.subtotal_rows === 1 ? "" : "s"} skipped` : "") +
      (sov.unmapped_columns ? ` · ${sov.unmapped_columns} other column${sov.unmapped_columns === 1 ? "" : "s"} not used` : ""),
  });
  return checks;
}

/** A statement of values read by rules: totals, how the value columns add up, and every location with its sheet row.
 * <ui-sov-card [sov]="s" [fields]="f" [rows]="r" [total]="n" [claimId]="id" [canReview]="can" />  Host: display: contents. */
@Component({
  selector: "ui-sov-card",
  imports: [UI, RowsTable, LucideSigma, LucideCircleCheck, LucideTriangleExclamationPoint, LucideInfo, LucideColumns3],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard title="Statement of values" [subtitle]="subtitle()" flush>
      <svg slot="icon" lucideSigma class="size-4 text-brand-600"></svg>
      <span slot="actions" uiPill tone="teal">Rules sov-v1</span>
      <div class="grid grid-cols-2 gap-2.5 p-5 pb-0 sm:grid-cols-3 lg:grid-cols-5">
        @for (t of tiles(); track t.key; let i = $index) {
          <div class="reveal min-w-0 rounded-xl bg-slate-50 px-3.5 py-3 ring-1 ring-slate-200/70" [style.--i]="i" [attr.title]="t.exact || null">
            <div class="truncate text-xs text-slate-500">{{ t.label }}</div>
            <div class="mt-0.5 truncate font-display text-xl font-semibold tracking-[-0.02em] text-ink tabular">{{ t.value }}</div>
            @if (t.status) {
              <div [class]="statusCls(t.status)">
                {{ t.status === "verified" ? "Matches the totals row" : t.status === "conflict" ? "Differs from the totals row" : "Added up from the rows" }}
              </div>
            }
          </div>
        }
      </div>
      <ul class="space-y-1.5 px-5 py-4 text-sm">
        @for (c of checks(); track $index; let i = $index) {
          <li [class]="checkCls(c.tone)" [style.--i]="i + 2">
            @switch (c.tone) {
              @case ("ok") {<svg lucideCircleCheck class="mt-0.5 size-4 shrink-0 text-emerald-600" aria-hidden="true"></svg>}
              @case ("warn") {<svg lucideTriangleExclamationPoint class="mt-0.5 size-4 shrink-0 text-amber-600" aria-hidden="true"></svg>}
              @default {<svg lucideInfo class="mt-0.5 size-4 shrink-0 text-slate-400" aria-hidden="true"></svg>}
            }
            <span>{{ c.text }}</span>
          </li>
        }
      </ul>
      @if (rows().length > 0) {
        <div class="max-h-[560px] overflow-auto border-t border-slate-100 scroll-thin">
          <ui-rows-table [rows]="rows()" [total]="total()" [claimId]="claimId()" [canReview]="canReview()" title="Locations" />
        </div>
      } @else {
        <p class="flex items-center gap-2 border-t border-slate-100 px-5 py-4 text-sm text-slate-500">
          <svg lucideColumns3 class="size-4"></svg> The location rows appear here once the sheet is read.
        </p>
      }
    </section>
  `,
})
export class SovCard {
  readonly sov = input.required<SovSummaryT>();
  readonly fields = input.required<FieldT[]>();
  readonly rows = input.required<RowT[]>();
  readonly total = input<number>();
  readonly claimId = input.required<string>();
  readonly canReview = input.required<boolean>();
  protected readonly tiles = computed(() => sovTiles(this.sov(), this.fields()));
  protected readonly checks = computed(() => sovChecks(this.sov(), this.fields()));
  protected readonly subtitle = computed(() => `Read by rules from the sheet "${this.sov().sheet}". Every number cites its row.`);
  protected statusCls(status: string) {
    return cx("mt-0.5 text-[11px]", status === "conflict" ? "text-amber-700" : "text-slate-400");
  }
  protected checkCls(tone: SovTone) {
    return cx("anim-fade flex items-start gap-2", tone === "warn" ? "text-amber-900" : tone === "ok" ? "text-slate-700" : "text-slate-500");
  }
}

const INACTIVE = new Set(["duplicate", "failed", "retired"]);

/** On the coverage page: each statement of values on the claim, with a link to its rows.
 * <ui-sov-links [docs]="docs" [claimId]="id" />  Nothing without one. Host: display: contents. */
@Component({
  selector: "ui-sov-links",
  imports: [RouterLink, LucideSigma, LucideArrowRight],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (items().length) {
      <div class="grid gap-3 lg:grid-cols-2">
        @for (x of items(); track x.d.id; let i = $index) {
          <a
            [routerLink]="'/claims/' + claimId() + '/documents/' + x.d.id"
            class="reveal group card flex items-center gap-3 px-4 py-3 transition-[box-shadow,transform] duration-200 hover:-translate-y-px hover:shadow-[var(--shadow-raise)]"
            [style.--i]="i"
          >
            <svg lucideSigma class="size-[18px] shrink-0 text-fg-3" aria-hidden="true"></svg>
            <span class="min-w-0 flex-1">
              <span class="block truncate text-sm font-semibold text-fg">Statement of values</span>
              <span class="block truncate text-xs text-fg-3" [attr.title]="x.line">{{ x.line }}</span>
            </span>
            <span class="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-accent">
              Open <svg lucideArrowRight class="size-3.5 transition-transform group-hover:translate-x-0.5"></svg>
            </span>
          </a>
        }
      </div>
    }
  `,
})
export class SovLinks {
  readonly docs = input.required<DocT[]>();
  readonly claimId = input.required<string>();
  protected readonly items = computed(() =>
    this.docs()
      .filter((d) => d.doc_type === "sov" && !INACTIVE.has(d.status) && d.meta?.sheet?.sov)
      .map((d) => {
        const s = d.meta!.sheet!.sov!;
        const tiv = s.sums["tiv"] ?? s.totals["tiv"];
        const line = `${d.filename} · ${s.locations.toLocaleString("en-US")} location${s.locations === 1 ? "" : "s"}${tiv ? ` · TIV ${short(tiv)}` : ""} · read by rules`;
        return { d, line };
      }),
  );
}

/* ---------- PRD v2.1 §7 Claim Intake: bulk upload and the email queue ---------- */

const OUTCOME_TONE: Record<string, UiTone> = { duplicate: "amber", unreadable: "red", conflict: "orange", failed: "red", unclassified: "amber" };
const OUTCOME_LABEL: Record<string, string> = {
  duplicate: "Duplicate",
  unreadable: "Unreadable",
  conflict: "Claim number conflict",
  failed: "Failed",
  unclassified: "Unclassified",
};

type Exception = { key: string; filename: string; kind: string; message: string; documentId?: string | null; hint?: string };

/** Bulk upload: the claim number is the only thing typed. Normal files are linked automatically; only exceptions show.
 * <ui-bulk-panel />  Host: display: contents. */
@Component({
  selector: "ui-bulk-panel",
  imports: [UI, RouterLink, Dropzone, KindIcon, LucideX, LucideCloudUpload, LucideArrowRight, LucideLoaderCircle],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard title="Bulk upload" subtitle="Enter the claim number and drop the documents. Everything else is read from them.">
      <div class="space-y-4">
        <div class="grid gap-4 sm:grid-cols-[minmax(0,16rem)_minmax(0,1fr)]">
          <ui-field label="Claim number" required hint="An existing claim is used; a new number creates a provisional claim.">
            <input
              class="input"
              [value]="claimNo()"
              placeholder="CLM-78452"
              autocomplete="off"
              [disabled]="bulk.isPending()"
              (input)="claimNo.set($any($event.target).value)"
              (keydown)="$event.key === 'Enter' && ready() && send()"
            />
          </ui-field>
          <div class="min-w-0 self-end text-sm text-fg-2">
            @if (files().length) {
              <span>
                <span class="font-medium text-fg">{{ files().length }} file{{ files().length === 1 ? "" : "s" }}</span> · {{ fileSize(bytes()) }}<button type="button" class="ml-2 text-accent underline underline-offset-2" (click)="files.set([])">Clear</button>
              </span>
            } @else {
              <span class="text-fg-3">No files chosen yet</span>
            }
          </div>
        </div>
        <ui-dropzone (files)="add($event)" [disabled]="bulk.isPending()" [compact]="!!files().length" />
        @if (files().length > 0) {
          <ul class="max-h-40 divide-y divide-line overflow-auto rounded-lg ring-1 ring-line ring-inset">
            @for (f of files(); track f.name + f.size) {
              <li class="flex items-center gap-2 px-3 py-1.5 text-sm">
                <ui-kind-icon [kind]="uploadKind(f) ?? undefined" />
                <span class="min-w-0 flex-1 truncate">{{ f.name }}</span>
                <span class="text-xs text-fg-3">{{ fileSize(f.size) }}</span>
                <button type="button" [attr.aria-label]="'Remove ' + f.name" class="text-fg-3 hover:text-fg" (click)="remove(f)">
                  <svg lucideX class="size-4"></svg>
                </button>
              </li>
            }
          </ul>
        }
        <div class="flex flex-wrap items-center justify-end gap-3">
          @if (bulk.isError()) {
            <ui-error-box [error]="bulk.error()" class="mr-auto" />
          }
          <button uiButton [disabled]="!ready()" [loading]="bulk.isPending()" (click)="send()">
            <svg lucideCloudUpload class="size-4"></svg> Upload{{ files().length ? " " + files().length + " file" + (files().length === 1 ? "" : "s") : "" }}
          </button>
        </div>

        @if (result(); as r) {
          <div class="anim-fade space-y-3 border-t border-line pt-4">
            <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
              <span class="font-display text-[15px] font-semibold text-fg">{{ r.claim_id }}</span>
              <span class="text-fg-2">
                {{ r.counts.filed + r.counts.duplicate }} filed{{ r.claim_created ? " · provisional claim created" : "" }}{{ r.submitted ? " · submitted for processing" : "" }}
              </span>
              <a [routerLink]="'/claims/' + r.claim_id" class="ml-auto inline-flex items-center gap-1 text-accent hover:underline">
                Open claim <svg lucideArrowRight class="size-3.5"></svg>
              </a>
            </div>
            @if (reading(); as rd) {
              <div class="flex items-center gap-2 text-sm text-fg-2">
                <svg lucideLoaderCircle class="size-4 animate-spin text-accent"></svg> Reading {{ rd.done }} of {{ rd.total }}
              </div>
            }
            @if (exceptions().length === 0) {
              <ui-notice tone="ok">{{ reading() ? "No file needs you so far." : "Every file was linked automatically. Nothing needs you." }}</ui-notice>
            } @else {
              <div>
                <div class="mb-1.5 text-xs font-semibold tracking-wide text-fg-3 uppercase">Needs you · {{ exceptions().length }}</div>
                <ul class="divide-y divide-line rounded-lg ring-1 ring-line ring-inset">
                  @for (x of exceptions(); track x.key) {
                    <li class="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2">
                      <ui-kind-icon />
                      <div class="min-w-0 flex-1">
                        <div class="truncate text-sm font-medium text-fg">{{ x.filename }}</div>
                        <div class="text-xs text-fg-2">{{ x.hint ?? x.message }}</div>
                      </div>
                      <span uiPill [tone]="outcomeTone(x.kind)">{{ outcomeLabel(x.kind) }}</span>
                      @if (x.documentId) {
                        <a [routerLink]="'/claims/' + r.claim_id + '/documents/' + x.documentId" class="text-xs text-accent hover:underline">Open</a>
                      }
                    </li>
                  }
                </ul>
              </div>
            }
          </div>
        }
      </div>
    </section>
  `,
})
export class BulkPanel {
  protected readonly claimNo = signal("");
  protected readonly files = signal<File[]>([]);
  protected readonly result = signal<BulkResult | null>(null);
  protected readonly bulk = injectBulkUpload();
  private readonly progress = injectBatchProgress(
    () => this.result()?.claim_id,
    () => this.result()?.since,
  );
  protected readonly fileSize = fileSize;
  protected readonly uploadKind = uploadKind;
  protected readonly bytes = computed(() => this.files().reduce((n, f) => n + f.size, 0));
  protected readonly ready = computed(() => this.claimNo().trim().length >= 4 && this.files().length > 0);
  protected readonly reading = computed(() => {
    const p = this.progress.data();
    return p && p.pending > 0 ? p : null;
  });

  // exceptions: what the upload itself rejected or held, then what reading found (unclassified, failed, duplicates)
  protected readonly exceptions = computed<Exception[]>(() => {
    const out: Exception[] = [];
    const seen = new Set<string>();
    for (const f of this.result()?.files ?? []) {
      if (!f.needs_action) continue;
      const k = `${f.filename}|${f.outcome}`;
      seen.add(`${f.filename}|${f.outcome}`);
      out.push({
        key: k + out.length,
        filename: f.filename,
        kind: f.outcome,
        message: f.message,
        documentId: f.document_id,
        hint: f.outcome === "conflict" ? "Held in the Email intake queue: assign it to the right claim there." : undefined,
      });
    }
    for (const n of this.progress.data()?.needs_action ?? []) {
      if (n.kind === "duplicate" && seen.has(`${n.filename}|duplicate`)) continue;
      out.push({ key: n.document_id, filename: n.filename, kind: n.kind, message: n.message, documentId: n.document_id });
    }
    return out;
  });

  protected outcomeTone(k: string): UiTone {
    return OUTCOME_TONE[k] ?? "slate";
  }
  protected outcomeLabel(k: string) {
    return OUTCOME_LABEL[k] ?? k;
  }

  protected add(incoming: File[]) {
    this.files.update((cur) => {
      const seen = new Set(cur.map((f) => `${f.name}:${f.size}`));
      return [...cur, ...incoming.filter((f) => !seen.has(`${f.name}:${f.size}`))];
    });
  }
  protected remove(f: File) {
    this.files.update((c) => c.filter((x) => x !== f));
  }

  protected send() {
    this.bulk.mutate(
      { claimNumber: this.claimNo().trim(), files: this.files() },
      {
        onSuccess: (r) => {
          this.result.set(r);
          this.files.set([]);
          toast(r.claim_created ? `${r.claim_id} created and submitted` : `Files added to ${r.claim_id}`);
        },
      },
    );
  }
}

const WHERE: Record<string, string> = { subject: "subject", filename: "file name", body: "message", attachment: "attachment text" };

/** Email intake: poller status, "Check inbox now" and the Ambiguous Intake queue with its three actions.
 * <ui-email-panel />  Host: display: contents. */
@Component({
  selector: "ui-email-panel",
  imports: [UI, LucideMail, LucideRefreshCw],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard title="Email intake" subtitle="Claim emails are read automatically. Anything that cannot be tied to exactly one claim waits here.">
      <button slot="actions" uiButton variant="secondary" size="sm" [loading]="scan.isPending()" (click)="check()">
        <svg lucideRefreshCw class="size-3.5"></svg> Check inbox now
      </button>
      <div class="space-y-4">
        <div class="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm text-fg-2">
          <span class="inline-flex items-center gap-1.5">
            <span [class]="dotCls()"></span>
            {{ s() ? (s()!.running ? "Watching every " + s()!.interval_seconds + "s" : "Checks run on request") : "Loading" }}
          </span>
          @if (s(); as st) {
            <span>Folder{{ st.imap.enabled ? " + IMAP" : "" }}: {{ st.imap.enabled ? st.imap.host : "IMAP off" }}</span>
            @if (st.last_run) {
              <span>Last check {{ ago(st.last_run) }}</span>
            }
            @if (st.last_result; as lr) {
              <span>
                Last: {{ lr.attached }} attached · {{ lr.ambiguous }} to review{{ lr.duplicate ? " · " + lr.duplicate + " duplicate" : "" }}{{ lr.failed ? " · " + lr.failed + " failed" : "" }}
              </span>
            }
          }
        </div>
        @if (s()?.last_error; as le) {
          <ui-notice tone="warn">Mailbox problem: {{ le }}</ui-notice>
        }

        @if (items.isLoading()) {
          <ui-loading label="Loading the queue" />
        } @else if (queue().length === 0) {
          <ui-notice tone="ok">Nothing waiting. Emails with one known claim number are attached automatically.</ui-notice>
        } @else {
          <div>
            <div class="mb-1.5 text-xs font-semibold tracking-wide text-fg-3 uppercase">Ambiguous intake · {{ queue().length }}</div>
            <ul class="space-y-2">
              @for (it of queue(); track it.id) {
                <li class="rounded-lg p-3 ring-1 ring-line ring-inset">
                  <div class="flex flex-wrap items-start gap-x-3 gap-y-1">
                    <svg lucideMail class="mt-0.5 size-4 shrink-0 text-fg-3" aria-hidden="true"></svg>
                    <div class="min-w-0 flex-1">
                      <div class="truncate text-sm font-medium text-fg">{{ it.subject || "(no subject)" }}</div>
                      <div class="truncate text-xs text-fg-3">
                        {{ it.sender ?? "unknown sender" }}{{ it.received_at ? " · " + dateTime(it.received_at) : "" }}{{ it.attachments.length ? " · " + it.attachments.length + " attachment" + (it.attachments.length === 1 ? "" : "s") : "" }}
                      </div>
                    </div>
                    <span uiPill tone="amber">{{ it.channel === "upload" ? "Claim number conflict" : "Needs a claim" }}</span>
                  </div>
                  <div class="mt-2 text-sm text-fg-2">{{ it.reason }}</div>
                  @if (it.candidates.length > 0) {
                    <div class="mt-1.5 flex flex-wrap gap-1.5">
                      @for (c of it.candidates; track c.claim_id) {
                        <span class="rounded-md bg-surface-3 px-2 py-0.5 text-xs text-fg-2 ring-1 ring-line ring-inset">
                          {{ c.claim_id }} · in {{ where(c.where) }}{{ c.known ? "" : " · not in system" }}
                        </span>
                      }
                    </div>
                  }
                  @if (it.body_excerpt && it.channel !== "upload") {
                    <section uiDisclosure title="Message" plain class="mt-2">
                      <p class="max-h-40 overflow-auto text-xs whitespace-pre-wrap text-fg-2">{{ it.body_excerpt }}</p>
                      @if (it.attachments.length > 0) {
                        <ul class="mt-2 text-xs text-fg-3">
                          @for (a of it.attachments; track a.sha256) {
                            <li>{{ a.filename }} · {{ fileSize(a.size) }}</li>
                          }
                        </ul>
                      }
                    </section>
                  }
                  <div class="mt-3 flex flex-wrap gap-2">
                    <button uiButton size="sm" (click)="dialog.set({ item: it, action: 'assign' })">Assign to claim</button>
                    <button uiButton size="sm" variant="secondary" (click)="dialog.set({ item: it, action: 'create-claim' })">Create claim</button>
                    <button uiButton size="sm" variant="ghost" (click)="dialog.set({ item: it, action: 'discard' })">Discard</button>
                  </div>
                </li>
              }
            </ul>
          </div>
        }
      </div>

      <ui-reason-modal
        [open]="!!dialog()"
        [title]="dialogTitle()"
        [description]="dialogDescription()"
        [valueLabel]="valueLabel()"
        [initialValue]="first()"
        [reasonRequired]="true"
        [confirmLabel]="confirmLabel()"
        [confirmVariant]="dialog()?.action === 'discard' ? 'danger' : 'primary'"
        [busy]="act.isPending()"
        [error]="act.error()"
        (close)="dialog.set(null)"
        (confirm)="run($event.reason, $event.value)"
      />
    </section>
  `,
})
export class EmailPanel {
  private readonly status = injectMailStatus();
  protected readonly items = injectIntakeItems();
  protected readonly scan = injectScan();
  protected readonly act = injectItemAction();
  protected readonly dialog = signal<{ item: IntakeItemT; action: ItemAction } | null>(null);
  protected readonly s = computed(() => this.status.data());
  protected readonly queue = computed(() => this.items.data() ?? []);
  protected readonly ago = ago;
  protected readonly dateTime = dateTime;
  protected readonly fileSize = fileSize;
  protected readonly first = computed(() => this.dialog()?.item.candidates[0]?.claim_id ?? "");
  protected readonly dotCls = computed(() => cx("size-2 rounded-full", this.s()?.running ? "bg-ok" : "bg-fg-3"));
  protected readonly dialogTitle = computed(() => {
    const a = this.dialog()?.action;
    return a === "assign" ? "Assign to a claim" : a === "create-claim" ? "Create a claim from this item" : "Discard this item";
  });
  protected readonly dialogDescription = computed(() =>
    this.dialog()?.action === "discard"
      ? "The original stays stored; nothing is attached to any claim."
      : "The email and its attachments are filed to the claim and it is submitted for processing.",
  );
  protected readonly valueLabel = computed(() => {
    const a = this.dialog()?.action;
    return a === "discard" ? undefined : a === "create-claim" ? "New claim number (leave the suggestion or change it)" : "Claim number";
  });
  protected readonly confirmLabel = computed(() => {
    const a = this.dialog()?.action;
    return a === "discard" ? "Discard" : a === "create-claim" ? "Create and file" : "Assign";
  });

  protected where(w: string) {
    return WHERE[w] ?? w;
  }

  protected check() {
    this.scan.mutate(undefined, {
      onSuccess: (r) => {
        const c = r.counts;
        const total = c.attached + c.ambiguous + c.duplicate + c.failed;
        toast(total ? `${c.attached} attached, ${c.ambiguous} to review${c.duplicate ? `, ${c.duplicate} duplicate` : ""}${c.failed ? `, ${c.failed} failed` : ""}` : "Inbox checked: nothing new");
      },
    });
  }

  protected run(reason: string, value: string) {
    const dialog = this.dialog();
    if (!dialog) return;
    const body: Record<string, string> = { reason };
    if (dialog.action !== "discard") body["claim_id"] = value;
    this.act.mutate(
      { id: dialog.item.id, action: dialog.action, body },
      {
        onSuccess: (r) => {
          this.dialog.set(null);
          toast(dialog.action === "discard" ? "Discarded" : `Filed to ${r.claim_id}`);
        },
      },
    );
  }
}
