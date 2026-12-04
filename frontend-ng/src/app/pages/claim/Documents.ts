import { Component, computed, effect, inject, input, output, signal, untracked } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { injectMutation } from "@tanstack/angular-query";
import {
  LucideCamera,
  LucideCornerDownRight,
  LucideEllipsis,
  LucideFileText,
  LucideGrid2x2,
  LucideMail,
  LucideRefreshCw,
  LucideRows3,
  LucideSearch,
  LucideSquarePen,
  LucideX,
} from "@lucide/angular";
import { Auth } from "../../core/auth";
import { errText, toast } from "../../core/toast";
import { injectDocs, injectRefreshClaim, injectUpload } from "../../hooks";
import { api } from "../../lib/api";
import { DOC_TYPES, PACKET } from "../../lib/docTypes";
import { ago, dateTime, fileSize } from "../../lib/format";
import type { DocT, JobT } from "../../lib/types";
import { AddFiles, Dropzone } from "../../components/Dropzone";
import { isActive, JOB_LABEL, injectJobs } from "../../components/jobs";
import { breakParts, cx } from "../../ui/cx";
import { UI } from "../../ui/index";
import type { MenuItemT } from "../../ui/menu";
import { injectClaim } from "./claim-context";

/* frontend/src/pages/claim/Documents.tsx.
 *
 * The claim's files: a grid or a list, an email with the files that came with it, the one note each file may need, and
 * the type correction (TypeModal, also used by DocumentView). */

const BUSY = new Set(["uploaded", "processing"]);
const typeName = (k: string | null | undefined) => DOC_TYPES.find(([t]) => t === k)?.[1];
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** Change a document's type. The machine classification is kept; the correction is stored and audited separately.
 * <ui-type-modal [doc]="fix()" [claimId]="id" (close)="fix.set(null)" />  Open while `doc` is set. */
@Component({
  selector: "ui-type-modal",
  imports: [UI, LucideSquarePen],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="!!doc()" (close)="!save.isPending() && close.emit()" [title]="split() ? 'Treat as one document' : 'Document type'">
      <svg slot="icon" lucideSquarePen class="size-4"></svg>
      @if (doc(); as d) {
        <form class="space-y-4" (submit)="$event.preventDefault(); ok() && save.mutate()">
          <div class="rounded-lg bg-surface-2 px-3 py-2.5 text-sm ring-1 ring-line ring-inset">
            <div class="truncate font-medium text-fg">{{ d.filename }}</div>
            @if (split()) {
              <div class="mt-0.5 text-xs text-fg-3">
                The AI found <b class="font-medium text-fg-2">{{ parts() }} documents</b> in this file. Treating it as one retires those parts (they stay in the record) and reads the whole file as the type below.
              </div>
            } @else {
              <div class="mt-0.5 text-xs text-fg-3">
                AI read it as <b class="font-medium text-fg-2">{{ typeName(d.machine_doc_type) ?? "unclassified" }}</b>
                @if (d.doc_type_confidence !== null) {
                  {{ " (" + round(d.doc_type_confidence * 100) + "%)" }}
                }
                @if (d.classification?.reason) {
                  {{ ": " + d.classification!.reason }}
                }
              </div>
            }
          </div>
          <ui-field label="Type" required>
            <select class="input" (change)="type.set($any($event.target).value)" uiAutofocus>
              @for (t of DOC_TYPES; track t[0]) {
                <option [value]="t[0]" [selected]="t[0] === type()">{{ t[1] }}</option>
              }
            </select>
          </ui-field>
          <ui-field label="Reason" required hint="Stored in the audit trail with your name and the time.">
            <textarea
              class="input min-h-[72px]"
              [value]="reason()"
              (input)="reason.set($any($event.target).value)"
              placeholder="e.g. Page 1 is the policy declarations"
            ></textarea>
          </ui-field>
          @if (save.error()) {
            <ui-error-box [error]="save.error()" />
          }
        </form>
      }
      <ng-container slot="footer">
        <button uiButton variant="secondary" (click)="close.emit()">Cancel</button>
        <button uiButton [disabled]="!ok()" [loading]="save.isPending()" (click)="save.mutate()">
          {{ split() ? "Treat as one document" : type() !== doc()?.doc_type ? "Correct type" : "Confirm type" }}
        </button>
      </ng-container>
    </ui-modal>
  `,
})
export class TypeModal {
  readonly doc = input.required<DocT | null>();
  readonly claimId = input.required<string>();
  readonly close = output<void>();

  private readonly refresh = injectRefreshClaim(() => this.claimId());
  protected readonly type = signal("");
  protected readonly reason = signal("");
  protected readonly DOC_TYPES = DOC_TYPES;
  protected readonly typeName = typeName;
  protected readonly round = Math.round;
  /** "treat as one document": the parts are retired, the whole file is read */
  protected readonly split = computed(() => this.doc()?.doc_type === PACKET);
  protected readonly parts = computed(() => this.doc()?.segmentation?.parts.length ?? 0);
  protected readonly ok = computed(() => !!this.type() && this.reason().trim().length >= 3);
  protected readonly save = injectMutation(() => ({
    mutationFn: () => api.patch<DocT>(`/api/documents/${this.doc()!.id}/type`, { doc_type: this.type(), reason: this.reason().trim() }),
    onSuccess: () => {
      this.refresh();
      toast(
        this.split()
          ? "The file is being read as one document. Its parts are kept in the record."
          : this.type() !== this.doc()?.doc_type
            ? "Type corrected. The document is being re-read as its new type."
            : "Type confirmed",
      );
      this.close.emit();
    },
  }));

  constructor() {
    effect(() => {
      const doc = this.doc();
      if (!doc) return;
      untracked(() => {
        this.type.set(doc.doc_type === PACKET ? (doc.segmentation?.whole_doc_type ?? "other") : (doc.doc_type ?? "other"));
        this.reason.set("");
      });
    });
  }
}

/** "pp. 12-30" for a part of a split file. */
export const partPages = (d: Pick<DocT, "page_from" | "page_to">) =>
  d.page_from == null ? "" : d.page_to && d.page_to !== d.page_from ? `pp. ${d.page_from}–${d.page_to}` : `p. ${d.page_from}`;

/** A photo printed on a page of another file, filed as its own document (fig-v1). Shown through its file's line. */
export const isFigure = (d: DocT) => d.source?.channel === "figure";

/** "Scan read on page 6": a scanned paper placed on a page with text, read into that page by OCR. Not shown when every
 * page is a scan (the OCR note already says so). */
function scanNote(d: DocT): string | null {
  const f = d.meta?.figures;
  const pages = f?.document_pages ?? [];
  if (!f?.documents || (pages.length && pages.length >= d.pages)) return null;
  if (!pages.length) return `${plural(f.documents, "scan")} read by OCR`;
  return `Scan read on page${pages.length === 1 ? "" : "s"} ${pages.join(", ")}`;
}

/** What the file's one line leaves out, for its tooltip: how it was read, and when it arrived. Every fact is also on the
 * document's own page. */
export function facts(d: DocT): string {
  const out: string[] = [];
  if (d.machine_doc_type && d.doc_type !== PACKET) {
    const conf = d.doc_type_confidence == null ? "" : `, ${Math.round(d.doc_type_confidence * 100)}%`;
    out.push(`AI read it as ${typeName(d.machine_doc_type) ?? "unclassified"}${conf}`);
  }
  if (d.doc_type_corrected) out.push("Type corrected by a reviewer");
  const scans = scanNote(d);
  if (scans) out.push(scans);
  else if (d.ocr_used) out.push("Text read by OCR");
  if (d.kind === "sheet" && d.doc_type === "sov") out.push("Totals added up by rules");
  if (d.status === "processed" && d.status_detail && d.doc_type !== PACKET) out.push(d.status_detail);
  out.push(`${fileSize(d.size)}, uploaded ${dateTime(d.uploaded_at)}`);
  return out.join(" · ");
}

/** The steps a file is read in. A step's place gives the bar its length; the step running gives it its sheen. */
const STEP: Record<string, number> = { ingest: 1, classify: 2, extract: 3, photo: 3, second_opinion: 3 };
const STEPS = 3;
export type Reading = { label: string; step: number; running: boolean };

/** Each file's current reading step, from the claim's job list (the same request the claim header's jobs line uses). */
export function readingOf(jobs: JobT[] | undefined): Map<string, Reading> {
  const m = new Map<string, Reading>();
  for (const j of jobs ?? []) {
    if (!j.document_id || !isActive(j)) continue;
    const running = j.status === "running";
    const cur = m.get(j.document_id);
    if (cur && (cur.running || !running)) continue; // a running step wins over a queued one
    m.set(j.document_id, { label: JOB_LABEL[j.kind] ?? "Reading", step: STEP[j.kind] ?? 1, running });
  }
  return m;
}

/** Photos printed in a file: how many, how many are still being read, and where they open. */
export type PhotosIn = { n: number; busy: number; href: string };
export type Progress = { value: number; running: boolean; text: string };

/** Where a file is in its reading, for the bar and its line: null when nothing about it is being read. */
export function progressOf(d: DocT, reading: Reading | undefined, photos: PhotosIn | undefined): Progress | null {
  if (BUSY.has(d.status)) {
    const r = reading ?? { label: d.status === "uploaded" ? "Queued" : "Reading", step: 1, running: d.status === "processing" };
    return { value: (r.step - 0.5) / STEPS, running: r.running, text: `${r.running ? r.label : "Queued"} · step ${r.step} of ${STEPS}` };
  }
  if (photos?.busy) return { value: (photos.n - photos.busy) / photos.n, running: true, text: `Reading its photos · ${photos.n - photos.busy} of ${photos.n} done` };
  return null;
}

/** A file's type and pages ("Invoice · 2 pages"); a part of a split packet names its pages in the packet instead. */
export const metaText = (d: DocT, parent?: DocT, pages = true) =>
  [
    d.doc_type === PACKET && d.segmentation ? `Split into ${plural(d.segmentation.parts.length, "document")}` : d.doc_type_label,
    d.is_segment ? `${partPages(d)}${parent ? ` of ${parent.filename}` : ""}` : pages && d.pages > 0 ? plural(d.pages, "page") : null,
  ]
    .filter(Boolean)
    .join(" · ");

/** The one thing to know about a file, when there is one: how far its reading is, a failed read, a copy of another file,
 * or a type the AI was unsure of. Nothing for a file read without a problem. */
export type NoteKind = "progress" | "failed" | "duplicate" | "check";
export function noteKind(d: DocT, progress: Progress | null): NoteKind | null {
  if (progress) return "progress";
  if (d.status === "failed") return "failed";
  if (d.status === "duplicate") return "duplicate";
  if (d.classification_needs_review) return "check";
  return null;
}

/** The outermost email above a document (an attachment, a nested email, a part of an attachment), or null. */
export function emailOf(d: DocT, byId: Map<string, DocT>): DocT | null {
  let root: DocT | null = null;
  const seen = new Set<string>();
  for (let cur = d; cur.parent_id && !seen.has(cur.id); ) {
    seen.add(cur.id);
    const p = byId.get(cur.parent_id);
    if (!p) break;
    if (p.kind === "email") root = p;
    cur = p;
  }
  return root;
}

/** One card in the file grid, or an email with every file that arrived with it. */
export type Entry = { kind: "doc"; doc: DocT } | { kind: "email"; email: DocT; items: DocT[]; total: number };

/** An email and the files that came with it stay together; the type filter and search apply to each file. */
export function groupEntries(all: DocT[], byId: Map<string, DocT>, type: string, term: string): Entry[] {
  const match = (d: DocT) =>
    (!type || d.doc_type_label === type) && (!term || d.filename.toLowerCase().includes(term) || !!d.meta?.email?.subject?.toLowerCase().includes(term));
  const owner = new Map(all.map((d) => [d.id, emailOf(d, byId)]));
  const members = new Map<string, DocT[]>();
  all.forEach((d) => {
    const e = owner.get(d.id) ?? (d.kind === "email" ? d : null);
    if (!e) return;
    const m = members.get(e.id);
    if (m) m.push(d);
    else members.set(e.id, [d]);
  });
  const out: Entry[] = [];
  all.forEach((d) => {
    if (owner.get(d.id)) return; // shown inside its email's group
    const group = d.kind === "email" ? (members.get(d.id) ?? []) : [];
    if (group.length > 1) {
      const items = group.filter(match);
      if (items.length) out.push({ kind: "email", email: d, items, total: group.length });
    } else if (match(d)) out.push({ kind: "doc", doc: d });
  });
  return out;
}

/** A thin bar: how far along a file is (its step of three, or its photos read so far), with a sheen while work runs.
 * <ui-read-bar [value]="p.value" [running]="p.running" class="absolute inset-x-0 bottom-0" /> */
@Component({
  selector: "ui-read-bar",
  host: { class: "block h-[3px] overflow-hidden bg-surface-3", "aria-hidden": "true", "[attr.title]": "null" },
  template: `<div [class]="cls()" [style.width]="width()"></div>`,
})
export class ReadBar {
  readonly value = input.required<number>();
  readonly running = input.required<boolean>();
  protected readonly width = computed(() => `${Math.max(6, Math.min(100, this.value() * 100))}%`);
  protected readonly cls = computed(() =>
    cx("relative h-full overflow-hidden rounded-r-full bg-accent-solid transition-[width] duration-700 ease-[var(--ease-expressive)]", this.running() && "seg-live"),
  );
}

/** One quiet line: what the file is and how long it is. Photos printed in it link to them.
 * <p uiDocMeta [d]="d" [parent]="p" [photos]="x" [pages]="false" class="…"></p> */
@Component({
  selector: "p[uiDocMeta]",
  imports: [RouterLink, LucideCamera],
  host: { class: "flex min-w-0 items-center gap-1.5 text-[12px] text-fg-3" },
  template: `
    <span class="min-w-0 truncate" [attr.title]="tip()">{{ text() }}</span>
    <span class="sr-only">. {{ tip() }}</span>
    @if (photos(); as p) {
      @if (p.n > 0) {
        <a
          [routerLink]="tree()"
          class="press inline-flex shrink-0 items-center gap-1 rounded font-medium text-accent hover:underline focus-visible:outline-2 focus-visible:outline-accent"
          title="Open the photos printed in this file"
        >
          <span aria-hidden="true">·</span>
          <svg lucideCamera class="size-3" aria-hidden="true"></svg>
          {{ plural(p.n, "photo") }}
        </a>
      }
    }
  `,
})
export class DocMeta {
  readonly d = input.required<DocT>();
  readonly parent = input<DocT>();
  readonly photos = input<PhotosIn>();
  readonly pages = input(true);
  private readonly router = inject(Router);
  protected readonly plural = plural;
  protected readonly tip = computed(() => facts(this.d()));
  protected readonly text = computed(() => metaText(this.d(), this.parent(), this.pages()));
  protected readonly tree = computed(() => this.router.parseUrl(this.photos()?.href ?? "/"));
}

/** The one note a file may need (see noteKind). Nothing when it needs none. Host: display: contents.
 * <ui-doc-note [d]="d" [progress]="p" [canType]="can" (fix)="fix.set(d)" /> */
@Component({
  selector: "ui-doc-note",
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @switch (kind()) {
      @case ("progress") {
        <p class="flex min-w-0 items-center gap-1.5 text-[12px] font-medium text-accent" role="status">
          <span class="live-dot shrink-0" aria-hidden="true"></span>
          <span class="truncate">{{ progress()?.text }}</span>
        </p>
      }
      @case ("failed") {
        <p class="line-clamp-2 text-[12px] text-danger" [attr.title]="d().status_detail ?? null">
          Couldn't be read{{ d().status_detail ? ": " + d().status_detail : "" }}
        </p>
      }
      @case ("duplicate") {
        <p class="truncate text-[12px] text-fg-3" [attr.title]="d().status_detail ?? null">{{ d().status_detail ?? "A copy of another file" }}, so not read twice</p>
      }
      @case ("check") {
        @if (canType()) {
          <button
            type="button"
            (click)="fix.emit()"
            class="press -mx-1 inline-flex w-fit items-center gap-1.5 rounded px-1 text-left text-[12px] font-medium text-warn hover:bg-warn-soft focus-visible:outline-2 focus-visible:outline-accent"
          >
            <span aria-hidden="true" class="size-1.5 shrink-0 rounded-full bg-warn"></span>
            Type to check: the AI wasn't sure
          </button>
        } @else {
          <p class="inline-flex items-center gap-1.5 text-[12px] font-medium text-warn">
            <span aria-hidden="true" class="size-1.5 shrink-0 rounded-full bg-warn"></span>
            Type to check: the AI wasn't sure
          </p>
        }
      }
    }
  `,
})
export class DocNote {
  readonly d = input.required<DocT>();
  readonly progress = input.required<Progress | null>();
  readonly canType = input.required<boolean>();
  readonly fix = output<void>();
  protected readonly kind = computed(() => noteKind(this.d(), this.progress()));
}

/** A file's actions: change its type, read it again. On a grid card (`compact`) the two fold into one menu on phones so
 * the file name keeps the card's width. Host: display: contents.
 * <ui-doc-actions [d]="d" compact [canType]="a" [canRetry]="b" (fix)="…" (reprocess)="…" /> */
@Component({
  selector: "ui-doc-actions",
  imports: [UI, LucideEllipsis, LucideSquarePen, LucideRefreshCw],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (showType() || showRetry()) {
      @if (compact()) {
        <span class="sm:hidden">
          <ui-menu [label]="'Actions for ' + d().filename" width="w-56" [items]="items()" [triggerClass]="TRIGGER">
            <svg lucideEllipsis class="size-4"></svg>
          </ui-menu>
        </span>
      }
      <div [class]="wrapCls()">
        @if (showType()) {
          <button uiIconButton [title]="typeLabel()" (click)="fix.emit()"><svg lucideSquarePen class="size-4"></svg></button>
        }
        @if (showRetry()) {
          <button uiIconButton title="Read this document again" (click)="reprocess.emit()"><svg lucideRefreshCw class="size-4"></svg></button>
        }
      </div>
    }
  `,
})
export class DocActions {
  readonly d = input.required<DocT>();
  readonly canType = input.required<boolean>();
  readonly canRetry = input.required<boolean>();
  /** a grid card: on phones the two buttons fold into one menu so the file name keeps the card's width */
  readonly compact = input(false);
  readonly fix = output<void>();
  readonly reprocess = output<void>();

  protected readonly TRIGGER =
    "press inline-flex size-8 items-center justify-center rounded-lg text-fg-3 hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent";
  protected readonly typeLabel = computed(() => (this.d().doc_type === PACKET ? "Treat as one document" : "Change document type"));
  protected readonly showType = computed(() => this.canType() && this.d().status !== "duplicate");
  protected readonly showRetry = computed(() => this.canRetry() && !BUSY.has(this.d().status));
  protected readonly wrapCls = computed(() => cx("flex items-center gap-0.5", this.compact() && "max-sm:hidden"));
  protected readonly items = computed<MenuItemT[]>(() => [
    ...(this.showType() ? [{ id: "type", label: this.typeLabel(), icon: LucideSquarePen, onSelect: () => this.fix.emit() }] : []),
    ...(this.showRetry() ? [{ id: "retry", label: "Read this document again", icon: LucideRefreshCw, onSelect: () => this.reprocess.emit() }] : []),
  ]);
}

/** One card in the file grid.
 * <li uiDocCard [d]="d" [i]="i" [href]="url" [parent]="p" [photos]="x" [reading]="r" [canType]="a" [canRetry]="b" (fix)="…" (reprocess)="…"></li> */
@Component({
  selector: "li[uiDocCard]",
  imports: [RouterLink, DocActions, DocMeta, DocNote, ReadBar, LucideFileText, LucideMail],
  // no overflow-hidden here: the phone menu opens below the card (the thumbnail rounds its own corners), and an
  // open menu lifts its card above the next row
  host: {
    class: "reveal group/doc flex flex-col rounded-xl bg-surface shadow-[var(--shadow-card)] transition-shadow duration-200 hover:shadow-[var(--shadow-raise)]",
    "[style.--i]": "delay()",
  },
  template: `
    <a [routerLink]="href()" tabindex="-1" aria-hidden="true" class="relative block aspect-[4/3] overflow-hidden rounded-t-xl bg-surface-3">
      @if (d().thumb) {
        <img [src]="d().thumb" alt="" loading="lazy" [class]="imgCls()" />
      } @else {
        <div class="grid size-full place-items-center text-fg-3">
          <svg lucideFileText class="size-9 opacity-60"></svg>
        </div>
      }
      @if (d().kind === "email") {
        <span class="absolute top-2 left-2 inline-flex items-center gap-1 rounded-md bg-surface/95 px-1.5 py-0.5 text-[11px] font-medium text-fg-2 shadow-[var(--shadow-btn2)]">
          <svg lucideMail class="size-3"></svg> Email
        </span>
      }
      @if (progress(); as p) {
        <ui-read-bar [value]="p.value" [running]="p.running" class="absolute inset-x-0 bottom-0" />
      }
    </a>
    <div class="flex flex-1 flex-col gap-1 px-3.5 pt-2.5 pb-3">
      <div class="flex min-h-7 items-center gap-1">
        <a
          [routerLink]="href()"
          class="min-w-0 flex-1 truncate rounded text-[13.5px] font-medium text-fg hover:text-accent focus-visible:outline-2 focus-visible:outline-accent max-sm:line-clamp-2 max-sm:whitespace-normal max-sm:[overflow-wrap:anywhere]"
          [attr.title]="d().filename"
        >
          @for (p of parts(); track $index) {@if ($index) {<wbr />}{{ p }}}
        </a>
        <span class="-mr-1.5 shrink-0 opacity-0 transition-opacity duration-150 group-focus-within/doc:opacity-100 group-hover/doc:opacity-100 pointer-coarse:opacity-100">
          <ui-doc-actions [d]="d()" [compact]="true" [canType]="canType()" [canRetry]="canRetry()" (fix)="fix.emit()" (reprocess)="reprocess.emit()" />
        </span>
      </div>
      <!-- two columns on phones: the type and page count wrap rather than cut off -->
      <p uiDocMeta [d]="d()" [parent]="parent()" [photos]="photos()" class="max-sm:[&>span:first-child]:whitespace-normal"></p>
      <ui-doc-note [d]="d()" [progress]="progress()" [canType]="canType()" (fix)="fix.emit()" />
    </div>
  `,
})
export class DocCard {
  readonly d = input.required<DocT>();
  readonly i = input.required<number>();
  readonly href = input.required<string>();
  readonly parent = input<DocT>();
  readonly photos = input<PhotosIn>();
  readonly reading = input<Reading>();
  readonly canType = input.required<boolean>();
  readonly canRetry = input.required<boolean>();
  readonly fix = output<void>();
  readonly reprocess = output<void>();
  protected readonly delay = computed(() => Math.min(this.i(), 10));
  protected readonly progress = computed(() => progressOf(this.d(), this.reading(), this.photos()));
  protected readonly parts = computed(() => breakParts(this.d().filename));
  protected readonly imgCls = computed(() =>
    cx("size-full object-cover object-top transition-[transform,opacity,filter] duration-500 group-hover/doc:scale-[1.02]", BUSY.has(this.d().status) && "opacity-55 saturate-50"),
  );
}

/** Subject, sender and what intake did with the email's parts.
 * <ui-email-head [email]="e" [href]="url" [files]="n" [hidden]="k" /> */
@Component({
  selector: "ui-email-head",
  imports: [UI, RouterLink, LucideMail],
  host: { class: "flex flex-wrap items-center gap-x-3 gap-y-1.5 px-1 pb-3", "[attr.title]": "null" },
  template: `
    <span class="grid size-8 shrink-0 place-items-center rounded-lg bg-surface text-fg-2 shadow-[var(--shadow-btn2)]">
      <svg lucideMail class="size-4" aria-hidden="true"></svg>
    </span>
    <div class="min-w-0 flex-1 basis-72">
      <a [routerLink]="href()" class="block truncate text-[13.5px] font-semibold text-fg hover:text-accent" [attr.title]="subject()">{{ subject() }}</a>
      <div class="truncate text-[12px] text-fg-3" [attr.title]="inlineTip()">{{ line() }}</div>
    </div>
    @if (notFiled().length > 0) {
      <span uiVerdict tone="warn" [attr.title]="notFiledTip()">{{ notFiled().length }} not filed</span>
    }
    @if (hidden() > 0) {
      <span class="text-[12px] text-fg-3">{{ hidden() }} hidden by the filter</span>
    }
  `,
})
export class EmailHead {
  readonly email = input.required<DocT>();
  readonly href = input.required<string>();
  readonly files = input.required<number>();
  readonly hidden = input.required<number>();
  private readonly m = computed(() => this.email().meta?.email);
  protected readonly notFiled = computed(() => this.m()?.not_filed ?? []);
  protected readonly notFiledTip = computed(() => this.notFiled().map((x) => `${x.filename}: ${x.reason}`).join("\n"));
  protected readonly subject = computed(() => this.m()?.subject || this.email().filename);
  protected readonly inlineTip = computed(() => {
    const inline = this.m()?.inline_images_skipped ?? 0;
    return inline ? `${plural(inline, "inline image")} in the message body skipped` : null;
  });
  protected readonly line = computed(() => {
    const m = this.m();
    return [m?.from, m?.date && dateTime(m.date), plural(this.files(), "attached file")].filter(Boolean).join(" · ");
  });
}

/** "Read", "Queued", "Couldn't read": a list row's status in words. Host: display: contents. */
@Component({
  selector: "ui-status-cell",
  imports: [ReadBar],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (progress(); as p) {
      <div class="w-36">
        <div class="truncate text-[12.5px] font-medium text-accent">{{ p.text }}</div>
        <ui-read-bar [value]="p.value" [running]="p.running" class="mt-1.5 rounded-full" />
      </div>
    } @else if (d().status === "failed") {
      <span class="text-[12.5px] font-medium text-danger">Couldn't read</span>
    } @else if (d().status === "duplicate") {
      <span class="text-[12.5px] text-fg-3">Duplicate</span>
    } @else {
      <span class="text-[12.5px] text-fg-3">Read</span>
    }
  `,
})
export class StatusCell {
  readonly d = input.required<DocT>();
  readonly progress = input.required<Progress | null>();
}

type ListRow = { d: DocT; nested: boolean; grouped: boolean };

@Component({
  selector: "app-documents",
  imports: [
    UI,
    RouterLink,
    AddFiles,
    Dropzone,
    DocActions,
    DocCard,
    DocMeta,
    DocNote,
    EmailHead,
    StatusCell,
    TypeModal,
    LucideCornerDownRight,
    LucideFileText,
    LucideGrid2x2,
    LucideRows3,
    LucideSearch,
    LucideX,
  ],
  host: { class: "contents" },
  template: `
    @if (docs.isPending()) {
      <div class="space-y-4" aria-busy="true">
        <div uiSkeleton class="h-6 w-80 max-w-full"></div>
        <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          @for (k of [0, 1, 2, 3]; track k) {
            <div uiSkeleton class="h-60 rounded-xl"></div>
          }
        </div>
      </div>
    } @else if (docs.error()) {
      <ui-error-box [error]="docs.error()" />
    } @else if (!all().length) {
      <div class="card p-5 sm:p-6">
        @if (canUpload()) {
          <ui-dropzone (files)="up.mutate($event)" [disabled]="up.isPending()" />
          <p class="mx-auto mt-3 max-w-xl text-center text-[12.5px] text-pretty text-fg-3">
            Add the FNOL, policy, adjuster report, estimates, invoices, emails, spreadsheets and photos. Each file is read on this machine, and you can drop files anywhere on the claim.
          </p>
        } @else {
          <ui-empty title="No documents yet">
            <svg slot="icon" lucideFileText class="size-6"></svg>
            Files added to this claim show here once they are uploaded.
          </ui-empty>
        }
      </div>
    } @else {
      <div class="space-y-4">
        <!-- the dialog's hidden host first: at the end it would give the list above it an extra space-y-4 gap -->
        <ui-type-modal [doc]="fix()" [claimId]="c().id" (close)="fix.set(null)" />
        <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
          <p class="text-[15px] leading-snug text-fg-2">
            <span class="num font-semibold text-fg">{{ nDocs() }}</span> {{ nDocs() === 1 ? "document" : "documents" }}, <span class="num font-semibold text-fg">{{ pages() }}</span> {{ pages() === 1 ? "page" : "pages" }}
            @if (busyFiles() > 0) {
              <span><span aria-hidden="true" class="text-fg-3">{{ " · " }}</span><span class="text-accent"><span class="num font-semibold text-fg">{{ busyFiles() }}</span> being read</span></span>
            }
            @if (busyPhotos() > 0) {
              <span><span aria-hidden="true" class="text-fg-3">{{ " · " }}</span><span class="text-accent"><span class="num font-semibold text-fg">{{ busyPhotos() }}</span> {{ busyPhotos() === 1 ? "photo" : "photos" }} being read</span></span>
            }
            @if (toCheck() > 0) {
              <span><span aria-hidden="true" class="text-fg-3">{{ " · " }}</span><span class="text-warn"><span class="num font-semibold text-fg">{{ toCheck() }}</span> {{ toCheck() === 1 ? "type" : "types" }} to check</span></span>
            }
            @if (failed() > 0) {
              <span><span aria-hidden="true" class="text-fg-3">{{ " · " }}</span><span class="text-danger"><span class="num font-semibold text-fg">{{ failed() }}</span> couldn't be read</span></span>
            }
          </p>
          <div class="ml-auto flex items-center gap-2 max-sm:w-full">
            <div class="relative max-sm:flex-1">
              <svg lucideSearch class="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-fg-3" aria-hidden="true"></svg>
              <input
                class="input !w-52 !py-1.5 pr-7 pl-8 max-sm:!w-full"
                placeholder="Find a file"
                [value]="q()"
                (input)="q.set($any($event.target).value)"
                aria-label="Find a file"
              />
              @if (q()) {
                <button type="button" aria-label="Clear" (click)="q.set('')" class="absolute top-1/2 right-2 -translate-y-1/2 rounded text-fg-3 hover:text-fg">
                  <svg lucideX class="size-3.5"></svg>
                </button>
              }
            </div>
            <div class="flex rounded-lg bg-surface-3 p-[3px] ring-1 ring-line ring-inset" role="group" aria-label="Layout">
              <button type="button" [attr.aria-pressed]="view() === 'grid'" title="Grid" aria-label="Grid" (click)="view.set('grid')" [class]="viewCls('grid')">
                <svg lucideGrid2x2 class="size-4"></svg>
              </button>
              <button type="button" [attr.aria-pressed]="view() === 'list'" title="List" aria-label="List" (click)="view.set('list')" [class]="viewCls('list')">
                <svg lucideRows3 class="size-4"></svg>
              </button>
            </div>
            @if (canUpload()) {
              <ui-add-files (files)="up.mutate($event)" [loading]="up.isPending()" title="Choose files, or drop them anywhere on the claim">
                <span class="max-sm:sr-only">Add files</span>
              </ui-add-files>
            }
          </div>
        </div>

        <div class="card overflow-hidden">
          @if (types().length > 1) {
            <div class="flex gap-1.5 overflow-x-auto border-b border-line px-4 py-2.5 scroll-thin sm:px-5" role="group" aria-label="Filter by type">
              @for (ch of chips(); track ch[0] || "all") {
                <button type="button" [attr.aria-pressed]="type() === ch[0]" (click)="type.set(ch[0])" [class]="chipCls(type() === ch[0])">
                  {{ ch[0] || "All" }} <span [class]="countCls(type() === ch[0])">{{ ch[1] }}</span>
                </button>
              }
            </div>
          }

          @if (!entries().length) {
            <ui-empty title="No files match">
              <svg slot="icon" lucideFileText class="size-6"></svg>
              Try another name or type.
            </ui-empty>
          } @else if (view() === "grid") {
            <ul class="grid grid-cols-2 gap-3 p-3 sm:gap-4 sm:p-5 lg:grid-cols-3 xl:grid-cols-4">
              @for (e of entries(); track e.kind === "doc" ? e.doc.id : e.email.id; let i = $index) {
                @if (e.kind === "doc") {
                  <li
                    uiDocCard
                    [d]="e.doc"
                    [i]="i"
                    [href]="href(e.doc)"
                    [parent]="parentOf(e.doc)"
                    [photos]="photosOf(e.doc)"
                    [reading]="reading().get(e.doc.id)"
                    [canType]="canType()"
                    [canRetry]="canRetry()"
                    (fix)="fix.set(e.doc)"
                    (reprocess)="reprocess.mutate(e.doc)"
                  ></li>
                } @else {
                  <li class="reveal col-span-full rounded-xl bg-surface-2 p-3 ring-1 ring-line ring-inset sm:p-4" [style.--i]="min(i, 10)">
                    <ui-email-head [email]="e.email" [href]="href(e.email)" [files]="e.total - 1" [hidden]="e.total - e.items.length" />
                    <ul class="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-3 xl:grid-cols-4" [attr.aria-label]="'Files from the email ' + (e.email.meta?.email?.subject || e.email.filename)">
                      @for (d of e.items; track d.id; let j = $index) {
                        <li
                          uiDocCard
                          [d]="d"
                          [i]="i + j + 1"
                          [href]="href(d)"
                          [parent]="parentOf(d)"
                          [photos]="photosOf(d)"
                          [reading]="reading().get(d.id)"
                          [canType]="canType()"
                          [canRetry]="canRetry()"
                          (fix)="fix.set(d)"
                          (reprocess)="reprocess.mutate(d)"
                        ></li>
                      }
                    </ul>
                  </li>
                }
              }
            </ul>
          } @else {
            <div class="overflow-x-auto">
              <table class="tbl tbl-hover [&_td]:align-middle">
                <thead>
                  <tr>
                    <th>File</th>
                    <th class="max-sm:hidden">Type</th>
                    <th class="text-right max-sm:hidden">Pages</th>
                    <th class="max-sm:hidden">Status</th>
                    <th class="max-sm:hidden">Uploaded</th>
                    <th><span class="sr-only">Actions</span></th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of listRows(); track r.d.id) {
                    @let d = r.d;
                    @let photos = photosOf(d);
                    @let progress = progressFor(d, photos);
                    <tr [class]="r.grouped ? 'bg-surface-2/70' : ''">
                      <td [class]="r.grouped ? 'max-w-[340px] shadow-[inset_2px_0_0_var(--bd2)]' : 'max-w-[340px]'">
                        <a [routerLink]="href(d)" [class]="r.nested ? 'flex items-center gap-3 pl-4' : 'flex items-center gap-3'">
                          @if (r.nested) {
                            <svg lucideCornerDownRight class="-mr-1 size-3.5 shrink-0 text-fg-3" aria-label="Attached to the email above"></svg>
                          }
                          <span class="size-10 shrink-0 overflow-hidden rounded-md bg-surface-3 ring-1 ring-line ring-inset">
                            @if (d.thumb) {
                              <img [src]="d.thumb" alt="" loading="lazy" class="size-full object-cover object-top" />
                            }
                          </span>
                          <span class="min-w-0">
                            <span
                              class="block truncate font-medium text-fg hover:text-accent max-sm:line-clamp-2 max-sm:whitespace-normal max-sm:[overflow-wrap:anywhere]"
                              [attr.title]="d.filename"
                            >
                              @for (p of breakParts(d.filename); track $index) {@if ($index) {<wbr />}{{ p }}}
                            </span>
                            <span class="block text-xs text-fg-3 max-sm:hidden">{{ fileSize(d.size) }}</span>
                            <!-- phones fold the Type and Pages columns into a line under the name -->
                            <span class="block truncate text-xs text-fg-3 sm:hidden">{{ metaText(d, parentOf(d)) }}</span>
                          </span>
                        </a>
                        <!-- and the Status column into its one note (reading, couldn't read, a copy, a type to check), under the name -->
                        @if (noteKind(d, progress)) {
                          <div [class]="r.nested ? 'mt-1.5 sm:hidden pl-[90px]' : 'mt-1.5 sm:hidden pl-[52px]'">
                            <ui-doc-note [d]="d" [progress]="progress" [canType]="canType()" (fix)="fix.set(d)" />
                          </div>
                        }
                      </td>
                      <td class="min-w-[180px] max-sm:hidden">
                        <p uiDocMeta [d]="d" [pages]="false" [parent]="parentOf(d)" [photos]="photos" class="!text-[13px] !text-fg-2"></p>
                        @if (!progress && d.classification_needs_review) {
                          <ui-doc-note [d]="d" [progress]="null" [canType]="canType()" (fix)="fix.set(d)" />
                        }
                      </td>
                      <td class="text-right tabular max-sm:hidden">{{ d.pages }}</td>
                      <td class="max-sm:hidden"><ui-status-cell [d]="d" [progress]="progress" /></td>
                      <td class="text-xs whitespace-nowrap text-fg-3 max-sm:hidden" [attr.title]="dateTime(d.uploaded_at)">{{ ago(d.uploaded_at) }}</td>
                      <td class="text-right">
                        <ui-doc-actions [d]="d" [compact]="true" [canType]="canType()" [canRetry]="canRetry()" (fix)="fix.set(d)" (reprocess)="reprocess.mutate(d)" />
                      </td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          }
        </div>
      </div>
    }
  `,
})
export class Documents {
  protected readonly c = injectClaim();
  protected readonly docs = injectDocs(() => this.c().id);
  private readonly auth = inject(Auth);
  protected readonly up = injectUpload(() => this.c().id);
  private readonly refresh = injectRefreshClaim(() => this.c().id);
  private readonly jobs = injectJobs(() => this.c().id);
  protected readonly reading = computed(() => readingOf(this.jobs.data()));
  protected readonly view = signal<"grid" | "list">("grid");
  protected readonly q = signal("");
  protected readonly type = signal("");
  protected readonly fix = signal<DocT | null>(null);
  protected readonly reprocess = injectMutation(() => ({
    mutationFn: (d: DocT) => api.post(`/api/documents/${d.id}/reprocess`),
    onSuccess: () => {
      this.refresh();
      toast("Queued to be read again");
    },
    onError: (e: unknown) => toast(errText(e), "error"),
  }));
  protected readonly canUpload = computed(() => this.auth.can("document.upload") && !this.c().locked);
  protected readonly canType = computed(() => this.auth.can("intake.review") && !this.c().locked);
  protected readonly canRetry = computed(() => this.auth.can("job.retry") && !this.c().locked);

  protected readonly breakParts = breakParts;
  protected readonly metaText = metaText;
  protected readonly noteKind = noteKind;
  protected readonly dateTime = dateTime;
  protected readonly fileSize = fileSize;
  protected readonly ago = ago;
  protected readonly min = Math.min;

  // parts replaced by a re-split or "treat as one document" stay in the record but not in the file list
  private readonly active = computed(() => (this.docs.data() ?? []).filter((d) => d.status !== "retired"));
  private readonly byId = computed(() => new Map(this.active().map((d) => [d.id, d])));
  // photos printed in a file are counted on that file's line ("10 photos"), not listed as cards
  private readonly split = computed(() => {
    const byId = this.byId();
    const n = new Map<string, { n: number; busy: number }>();
    const rest = this.active().filter((d) => {
      if (!isFigure(d) || !d.parent_id || !byId.has(d.parent_id)) return true;
      const x = n.get(d.parent_id) ?? { n: 0, busy: 0 };
      x.n += 1;
      if (BUSY.has(d.status)) x.busy += 1;
      n.set(d.parent_id, x);
      return false;
    });
    return { all: rest, photosIn: n };
  });
  protected readonly all = computed(() => this.split().all);
  private readonly photosIn = computed(() => this.split().photosIn);
  protected photosOf(d: DocT): PhotosIn | undefined {
    const x = this.photosIn().get(d.id);
    return x ? { ...x, href: `/claims/${this.c().id}/photos?from=${d.id}` } : undefined;
  }
  protected parentOf(d: DocT): DocT | undefined {
    return d.parent_id ? this.byId().get(d.parent_id) : undefined;
  }
  protected progressFor(d: DocT, photos: PhotosIn | undefined) {
    return progressOf(d, this.reading().get(d.id), photos);
  }
  protected href(d: DocT) {
    return `/claims/${this.c().id}/documents/${d.id}`;
  }

  protected readonly types = computed(() => {
    const m = new Map<string, number>();
    this.all().forEach((d) => m.set(d.doc_type_label, (m.get(d.doc_type_label) ?? 0) + 1));
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  });
  protected readonly chips = computed(() => [["", this.all().length] as [string, number], ...this.types()]);
  private readonly term = computed(() => this.q().trim().toLowerCase());
  protected readonly entries = computed(() => groupEntries(this.all(), this.byId(), this.type(), this.term()));
  protected readonly listRows = computed<ListRow[]>(() =>
    this.entries().flatMap((e): ListRow[] =>
      e.kind === "doc" ? [{ d: e.doc, nested: false, grouped: false }] : e.items.map((d) => ({ d, nested: d.id !== e.email.id, grouped: true })),
    ),
  );
  protected readonly pages = computed(() => this.all().reduce((n, d) => n + (d.is_segment ? 0 : d.pages), 0)); // a part's pages are its file's pages
  protected readonly nDocs = computed(() => this.all().filter((d) => d.doc_type !== PACKET).length);
  protected readonly busyFiles = computed(() => this.all().filter((d) => BUSY.has(d.status)).length);
  protected readonly busyPhotos = computed(() => [...this.photosIn().values()].reduce((n, x) => n + x.busy, 0));
  protected readonly toCheck = computed(() => this.all().filter((d) => d.classification_needs_review && !BUSY.has(d.status)).length);
  protected readonly failed = computed(() => this.all().filter((d) => d.status === "failed").length);

  protected viewCls(k: "grid" | "list") {
    return cx(
      "press grid size-7 place-items-center rounded-md transition-colors focus-visible:outline-2 focus-visible:outline-accent",
      this.view() === k ? "bg-surface text-fg shadow-[0_0_0_1px_var(--bd),0_1px_2px_rgb(14_20_32/0.08)]" : "text-fg-3 hover:text-fg",
    );
  }
  protected chipCls(on: boolean) {
    return cx(
      "press inline-flex h-7 shrink-0 items-center gap-1.5 rounded-lg px-2.5 text-[12.5px] font-medium ring-1 ring-inset transition-colors focus-visible:outline-2 focus-visible:outline-accent",
      on ? "bg-fg text-canvas ring-fg" : "bg-surface text-fg-2 ring-line hover:bg-surface-3 hover:text-fg",
    );
  }
  protected countCls(on: boolean) {
    return cx("tabular", on ? "opacity-70" : "text-fg-3");
  }
}
