import { afterRenderEffect, Component, computed, effect, ElementRef, inject, input, signal, untracked } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { injectQuery } from "@tanstack/angular-query";
import {
  LucideArrowLeft,
  LucideArrowRight,
  LucideChevronLeft,
  LucideChevronRight,
  LucideDownload,
  LucideImages,
  LucideRows3,
  LucideSearch,
  LucideSquarePen,
  LucideX,
  LucideZoomIn,
  LucideZoomOut,
} from "@lucide/angular";
import { Auth } from "../../core/auth";
import { hotkey, isTyping } from "../../core/motion";
import { injectSearch } from "../../core/router";
import { api } from "../../lib/api";
import { DOC_STAGE, DOC_TYPES, PACKET } from "../../lib/docTypes";
import { dateTime, fileSize, fmtValue, titleCase } from "../../lib/format";
import { stageLabel, stageRoute } from "../../lib/stages";
import type { DocDetail, DocT, FieldT, LineT, StageViewT } from "../../lib/types";
import { boxStyle, cellLabel } from "../../components/Evidence";
import { copyText, EmailCard, SovCard } from "../../components/intake";
import { ReviewActions } from "../../components/review";
import { injectCanStage } from "../../components/StageControls";
import { btnClass } from "../../ui/cx";
import { UI } from "../../ui/index";
import { injectClaim } from "./claim-context";
import { partPages, TypeModal } from "./Documents";

/* frontend/src/pages/claim/DocumentView.tsx.
 *
 * One document: its pages with the lines the AI read, a search, the fields read from it (select one to see its source
 * lines boxed), the type correction and the downloads. */

export const clamp = (n: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, n));

/** A file's reading state in words, when it is not simply "read". */
const READ_STATUS: Record<string, string> = {
  uploaded: "Queued to be read",
  processing: "Being read",
  failed: "Couldn't be read",
  duplicate: "Duplicate",
  retired: "Replaced",
};

type PageT = DocDetail["page_list"][number];
export type Match = { page: number; line: LineT };

/** Every line of every page that holds the (lower-cased) search term, from two letters on. */
export function findMatches(pages: PageT[], term: string): Match[] {
  const t = term.trim().toLowerCase();
  if (t.length < 2) return [];
  return pages.flatMap((p) => p.lines.filter((l) => l.text.toLowerCase().includes(t)).map((l) => ({ page: p.number, line: l })));
}

/** The refs of a field that point into this document. */
export const ownRefs = (f: FieldT, docId: string) => f.refs.filter((r) => !r.document_id || r.document_id === docId);

/** The boxes to draw on a page for a selected field: its cited lines, or the box it cites when no line is named. */
export function boxesFor(field: FieldT | null, pg: PageT | undefined, page: number, docId: string): number[][] {
  if (!field || !pg) return [];
  const byId = new Map(pg.lines.map((l) => [l.id, l]));
  return ownRefs(field, docId)
    .filter((r) => r.page === page)
    .flatMap((r) => {
      const ls = (r.lines ?? []).map((id) => byId.get(id)).filter((l): l is LineT => !!l);
      return ls.length ? ls.map((l) => l.bbox) : r.bbox ? [r.bbox] : [];
    });
}

/** "3 pages · Being read" under the type: the page count (or the part's pages), and the reading state when it is not "read". */
export function statusLine(d: DocDetail): string {
  return [d.is_segment ? `${partPages(d)} of the file` : `${d.pages} page${d.pages === 1 ? "" : "s"}`, d.status === "processed" ? null : (READ_STATUS[d.status] ?? titleCase(d.status))]
    .filter(Boolean)
    .join(" · ");
}

const SECONDARY_SM_FULL = btnClass("secondary", "sm", "w-full");
const SECONDARY_SM_FULL_TOP = btnClass("secondary", "sm", "mt-3 w-full");
const SUBTLE_FULL = btnClass("subtle", "md", "w-full");

@Component({
  selector: "app-document-view",
  imports: [UI, RouterLink, EmailCard, ReviewActions, SovCard, TypeModal, LucideArrowLeft, LucideArrowRight, LucideChevronLeft, LucideChevronRight, LucideDownload, LucideImages, LucideRows3, LucideSearch, LucideSquarePen, LucideX, LucideZoomIn, LucideZoomOut],
  host: { class: "contents" },
  template: `
    @if (doc.isPending()) {
      <div class="grid gap-4 *:min-w-0 lg:grid-cols-[minmax(0,1fr)_340px] xl:grid-cols-[88px_minmax(0,1fr)_340px]">
        <div uiSkeleton class="hidden h-96 xl:block"></div>
        <div uiSkeleton class="h-[70vh]"></div>
        <div uiSkeleton class="h-96"></div>
      </div>
    } @else if (doc.error() || !doc.data()) {
      <ui-error-box [error]="doc.error()" />
    } @else if (doc.data()!.claim_id !== c().id) {
      <ui-empty title="This document belongs to another claim" />
    } @else {
      @let d = doc.data()!;
      <!-- the page thumbnails need 1280 px: at 1024 they left the page itself 260 px and pushed the zoom buttons under the
           side panel (27 Nov); the arrows and "Page 1 / 4" still move between pages there -->
      <div class="grid gap-4 *:min-w-0 lg:grid-cols-[minmax(0,1fr)_340px] xl:grid-cols-[88px_minmax(0,1fr)_340px]">
        <nav aria-label="Pages" class="hidden xl:block">
          <div class="sticky top-4 max-h-[calc(100vh-6rem)] space-y-2 overflow-y-auto p-0.5 scroll-thin">
            @for (p of d.page_list; track p.number) {
              <button
                type="button"
                (click)="setPage(p.number)"
                [attr.aria-current]="p.number === page() ? 'page' : null"
                [class]="thumbCls(p.number === page())"
              >
                <img [src]="'/files/documents/' + d.id + '/thumb/' + p.number" alt="" loading="lazy" class="block w-full" />
                <span class="block border-t border-line bg-surface py-0.5 text-center text-[11px] text-fg-3 tabular">{{ p.number }}</span>
                @if (activePages().has(p.number) || matchPages().has(p.number)) {
                  <span class="absolute top-1 right-1 flex gap-0.5">
                    @if (activePages().has(p.number)) {
                      <span class="size-2 rounded-full bg-warn ring-2 ring-surface" title="Cited by the selected field"></span>
                    }
                    @if (matchPages().has(p.number)) {
                      <span class="size-2 rounded-full bg-accent ring-2 ring-surface" title="Search matches"></span>
                    }
                  </span>
                }
              </button>
            }
          </div>
        </nav>

        <section class="min-w-0 space-y-3">
          <div class="flex flex-wrap items-center gap-2 rounded-xl bg-surface px-3 py-2 shadow-[var(--shadow-card)]">
            <a [routerLink]="'/claims/' + c().id + '/documents'" class="inline-flex items-center gap-1 rounded text-sm text-fg-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent">
              <svg lucideArrowLeft class="size-4"></svg>&ngsp;<span class="max-sm:sr-only">Documents</span>
            </a>
            <span class="h-5 w-px bg-line" aria-hidden="true"></span>
            <span class="min-w-0 flex-1 truncate text-sm font-medium text-fg" [attr.title]="d.filename">{{ d.filename }}</span>
            <div class="flex items-center gap-0.5">
              <button uiIconButton title="Previous page" [disabled]="page() <= lo()" (click)="setPage(page() - 1)"><svg lucideChevronLeft class="size-4"></svg></button>
              <span class="min-w-16 text-center text-xs text-fg-2 tabular">
                {{ d.is_segment ? "p. " + page() + " · " + (page() - lo() + 1) + " of " + total() : "Page " + page() + " / " + (total() || 1) }}
              </span>
              <button uiIconButton title="Next page" [disabled]="page() >= hi()" (click)="setPage(page() + 1)"><svg lucideChevronRight class="size-4"></svg></button>
            </div>
            <!-- find and zoom stay together; on phones they take their own row, and in a narrow column the zoom buttons
                 wrap under the search box rather than run out of the bar -->
            <div class="flex min-w-0 flex-wrap items-center gap-1 max-sm:basis-full">
              <div class="relative max-sm:flex-1">
                <svg lucideSearch class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-fg-3"></svg>
                <input
                  class="input !w-48 !py-1 pr-14 pl-8 text-xs max-sm:!w-full"
                  placeholder="Find in document"
                  [value]="term()"
                  (input)="term.set($any($event.target).value)"
                  (keydown)="onFindKey($event)"
                  aria-label="Find in document"
                />
                @if (term()) {
                  <span class="absolute top-1/2 right-2 flex -translate-y-1/2 items-center gap-1 text-[11px] text-fg-3 tabular">
                    {{ matches().length ? hit() + 1 + "/" + matches().length : term().trim().length < 2 ? "" : "0" }}
                    <button type="button" aria-label="Clear search" (click)="term.set('')" class="hover:text-fg"><svg lucideX class="size-3.5"></svg></button>
                  </span>
                }
              </div>
              <button
                uiIconButton
                [title]="showLines() ? 'Hide text lines' : 'Show text lines'"
                [attr.aria-pressed]="showLines()"
                [class]="showLines() ? 'bg-accent-soft text-accent' : ''"
                (click)="showLines.set(!showLines())"
              >
                <svg lucideRows3 class="size-4"></svg>
              </button>
              <button uiIconButton title="Zoom out" [disabled]="zoom() <= 0.5" (click)="zoom.set(max(0.5, zoom() - 0.25))"><svg lucideZoomOut class="size-4"></svg></button>
              <button type="button" (click)="zoom.set(1)" class="w-11 rounded text-center text-xs text-fg-3 tabular hover:text-fg" title="Fit width">{{ round(zoom() * 100) }}%</button>
              <button uiIconButton title="Zoom in" [disabled]="zoom() >= 3" (click)="zoom.set(min(3, zoom() + 0.25))"><svg lucideZoomIn class="size-4"></svg></button>
            </div>
          </div>

          <div class="relative max-h-[calc(100vh-13rem)] min-h-[420px] overflow-auto rounded-xl bg-surface-3 p-4 ring-1 ring-line ring-inset scroll-thin">
            @if (pg(); as pg) {
              <div
                class="relative mx-auto bg-[#fff] shadow-[var(--shadow-raise)]"
                [style.width.%]="zoom() * 100"
                [style.max-width.px]="zoom() === 1 ? 980 : null"
                [style.aspect-ratio]="pg.width + ' / ' + pg.height"
              >
                <img [src]="pg.image" [alt]="'Page ' + page() + ' of ' + d.filename" class="absolute inset-0 block size-full" (load)="loaded.set(pg.image)" />
                @if (loaded() !== pg.image) {
                  <div class="skeleton absolute inset-0"></div>
                }
                @if (loaded() === pg.image) {
                  @if (showLines()) {
                    @for (l of pg.lines; track l.id) {
                      <div
                        [attr.title]="l.id + ': ' + l.text"
                        class="absolute rounded-sm border border-[rgb(56_189_248/0.6)] bg-[rgb(125_211_252/0.1)] hover:bg-[rgb(125_211_252/0.35)]"
                        [style]="boxStyle(l.bbox)"
                      ></div>
                    }
                  }
                  @for (m of pageMatches(); track 'm-' + page() + '-' + m.line.id + '-' + term(); let j = $index) {
                    <div
                      [attr.data-focus]="m.i === hit() && firstActive() < 0 ? '' : null"
                      [attr.title]="m.line.text"
                      [class]="m.i === hit() ? 'hl-box find ring-2 ring-[#0ea5e9]' : 'hl-box find'"
                      [style]="boxStyle(m.line.bbox, 0.003)"
                      [style.--i]="min(j, 6)"
                    ></div>
                  }
                  @for (b of activeBoxes(); track 'a-' + active() + '-' + page() + '-' + $index; let i = $index) {
                    <div [attr.data-focus]="i === firstActive() ? '' : null" class="hl-box" [style]="boxStyle(b, 0.004)" [style.--i]="i"></div>
                  }
                }
              </div>
            } @else {
              <ui-empty [title]="d.status === 'failed' ? 'This document could not be read' : 'Pages are still being rendered'">{{ d.status_detail }}</ui-empty>
            }
          </div>
          <p class="text-xs text-fg-3">
            ← → turn pages · Enter in the search box jumps to the next match ·
            {{ pg()?.source === "ocr" ? "text from OCR" : d.has_copy ? "text from the reading copy" : "text from the PDF text layer" }}
          </p>
        </section>

        <aside class="space-y-4">
          <section uiCard title="Document">
            @if (canType() && d.status !== "retired" && d.status !== "duplicate") {
              <button slot="actions" uiButton size="sm" variant="secondary" (click)="fix.set(d)">
                <svg lucideSquarePen class="size-3.5"></svg> {{ d.doc_type === PACKET ? "Treat as one document" : "Change type" }}
              </button>
            }
            <div class="font-display text-lg leading-tight font-semibold text-fg">{{ d.doc_type_label }}</div>
            <p class="mt-0.5 text-[12.5px] text-fg-3">{{ statusLine(d) }}</p>
            @if (d.doc_type_corrected) {
              <p class="mt-1.5 text-xs text-accent">Type set by a reviewer. The AI's original reading is kept.</p>
            }
            @if (d.classification_output_id && d.classification_needs_review) {
              <div class="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-warn-soft px-3 py-2 ring-1 ring-warn/25 ring-inset">
                <span class="text-xs font-medium text-warn">The AI wasn't sure of the type</span>
                <ui-review-actions [outputId]="d.classification_output_id" [claimId]="c().id" status="unreviewed" label="Document type" [value]="d.doc_type_label" [allowCorrect]="false" />
              </div>
            }
            @if (d.parent || d.duplicate_of) {
              <dl class="mt-2 divide-y divide-line">
                @if (d.is_segment && d.parent) {
                  <div uiKv label="Part of">
                    <a [routerLink]="'/claims/' + c().id + '/documents/' + d.parent.id" class="link break-all">{{ d.parent.filename }}</a>
                  </div>
                }
                @if (d.parent && !d.is_segment && d.source?.channel === "figure") {
                  <!-- a photo cut from a page of another file (fig-v1): it points back to that page, not to an email -->
                  <div uiKv [label]="'From PDF p. ' + figurePage(d)">
                    <a [routerLink]="'/claims/' + c().id + '/documents/' + d.parent.id" [queryParams]="{ page: figurePage(d) }" class="link break-all">{{ d.parent.filename }}</a>
                  </div>
                }
                @if (d.parent && !d.is_segment && d.source?.channel !== "figure") {
                  <div uiKv label="From email">
                    <a [routerLink]="'/claims/' + c().id + '/documents/' + d.parent.id" class="link break-all">{{ d.parent.filename }}</a>
                  </div>
                }
                @if (d.duplicate_of) {
                  <div uiKv label="Duplicate of">{{ d.status_detail ?? d.duplicate_of }}</div>
                }
              </dl>
            }
            @if (d.doc_type === PACKET && d.children) {
              <div class="mt-3">
                <div class="text-xs font-medium text-fg-3">Documents found in this file</div>
                <ul class="mt-1.5 divide-y divide-line rounded-lg ring-1 ring-line ring-inset">
                  @for (k of liveChildren(d); track k.id) {
                    <li>
                      <a
                        [routerLink]="'/claims/' + c().id + '/documents/' + k.id"
                        class="flex items-center gap-2 px-3 py-2 text-sm first:rounded-t-lg last:rounded-b-lg hover:bg-surface-2"
                      >
                        <span class="min-w-0 flex-1 truncate text-fg">{{ typeOf(k.doc_type) ?? "Unclassified" }}</span>
                        <span class="chip shrink-0 tabular">{{ partPages(k) }}</span>
                        @if (k.status === "duplicate") {
                          <span uiPill tone="amber">Repeat</span>
                        }
                      </a>
                    </li>
                  }
                </ul>
              </div>
            }
            @if (d.has_copy) {
              <div class="mt-3 grid grid-cols-2 gap-2">
                <a
                  [href]="'/files/documents/' + d.id + '/copy'"
                  [attr.download]="d.filename.replace(EXT, '') + ' (reading copy).pdf'"
                  title="The PDF this page shows. Citations point at its lines."
                  [class]="SECONDARY_SM_FULL"
                >
                  <svg lucideDownload class="size-3.5"></svg> Reading copy
                </a>
                <a [href]="'/files/documents/' + d.id + '/original'" [attr.download]="d.filename" [attr.title]="'The file as received: ' + d.filename" [class]="SECONDARY_SM_FULL">
                  <svg lucideDownload class="size-3.5"></svg> Original
                </a>
              </div>
            } @else {
              <a [href]="'/files/documents/' + d.id + '/original'" [attr.download]="d.is_segment && d.parent ? d.parent.filename : d.filename" [class]="SECONDARY_SM_FULL_TOP">
                <svg lucideDownload class="size-3.5"></svg> {{ d.is_segment ? "Download the whole file" : "Download original" }}
              </a>
            }
            <section uiDisclosure plain title="How this was read" class="mt-3 border-t border-line pt-1" bodyClass="pt-0 pb-1">
              <dl class="divide-y divide-line">
                @if (d.machine_doc_type && d.doc_type !== PACKET) {
                  <div uiKv label="AI's reading">
                    <span class="inline-flex flex-wrap items-center justify-end gap-1.5">
                      {{ typeOf(d.machine_doc_type) ?? "Unclassified" }}
                      <ui-confidence [value]="d.doc_type_confidence" />
                    </span>
                  </div>
                }
                @if (d.classification?.reason) {
                  <p class="py-2 text-xs leading-relaxed text-fg-3">{{ d.classification!.reason }}</p>
                }
                <div uiKv label="Text">{{ d.has_copy ? copyText(d) : d.ocr_used ? "OCR (scanned)" : "PDF text layer" }}</div>
                <div uiKv label="Status"><span uiPill [status]="d.status"></span></div>
                @if (!d.is_segment) {
                  <div uiKv label="Size">{{ fileSize(d.size) }}</div>
                }
                <div uiKv label="Uploaded">{{ dateTime(d.uploaded_at) }}</div>
              </dl>
            </section>
          </section>

          @if (d.kind === "email") {
            <ui-email-card [d]="d" [claimId]="c().id" />
          }

          @if (d.doc_type === "photo") {
            <a [routerLink]="'/claims/' + c().id + '/photos'" [queryParams]="{ photo: d.id }" [class]="SUBTLE_FULL"><svg lucideImages class="size-4"></svg> Open in photo analysis</a>
          }

          @if (stageKey(); as sk) {
            <section uiCard title="Read from this document" subtitle="Select a field to highlight its source lines" flush>
              <a slot="actions" [routerLink]="'/claims/' + c().id + '/' + stageRoute(sk)" class="link inline-flex items-center gap-1 text-xs">
                Review in {{ stageLabel(sk) }} <svg lucideArrowRight class="size-3"></svg>
              </a>
              @if (view.isPending()) {
                <div class="space-y-2 p-4">
                  @for (k of [0, 1, 2, 3, 4]; track k) {
                    <div uiSkeleton class="h-9"></div>
                  }
                </div>
              } @else if (!fields().length) {
                <p class="px-5 py-4 text-sm text-fg-3">No fields extracted from this document yet.</p>
              } @else {
                <ul class="max-h-[52vh] divide-y divide-line overflow-y-auto scroll-thin">
                  @for (f of fields(); track f.output_id) {
                    @let v = fmtValue(f.value, f.kind, f.name);
                    <li>
                      <button type="button" (click)="pick(f)" [attr.aria-pressed]="active() === f.output_id" [class]="fieldCls(active() === f.output_id)">
                        <span class="min-w-0 flex-1">
                          <span class="block text-xs text-fg-3">{{ f.label || titleCase(f.name) }}</span>
                          <span [class]="v ? 'block truncate font-medium text-fg' : 'block truncate font-medium text-fg-3'">{{ v || "Not found" }}</span>
                          @if (f.corrected_value !== null) {
                            <span class="block text-[11px] text-accent">Corrected by a reviewer</span>
                          }
                        </span>
                        @if (f.needs_review && f.review_status === "unreviewed") {
                          <span class="mt-1.5 size-2 shrink-0 rounded-full bg-warn" title="Needs review"></span>
                        }
                        @if (f.page) {
                          <span class="chip shrink-0">{{ cellLabel(f.refs) ?? "p." + f.page }}</span>
                        }
                      </button>
                    </li>
                  }
                </ul>
              }
            </section>
          }
        </aside>
        @if (d.doc_type === "sov" && d.meta?.sheet?.sov; as sov) {
          <div class="lg:col-span-3">
            <ui-sov-card [sov]="sov" [fields]="fields()" [rows]="group()?.rows ?? []" [total]="group()?.rows_total" [claimId]="c().id" [canReview]="canReviewRows()" />
          </div>
        }
        <ui-type-modal [doc]="fix()" [claimId]="c().id" (close)="fix.set(null)" />
      </div>
    }
  `,
})
export class DocumentView {
  /** the route's :docId */
  readonly docId = input("");

  protected readonly c = injectClaim();
  private readonly auth = inject(Auth);
  private readonly router = inject(Router);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private readonly search = injectSearch();

  protected readonly doc = injectQuery(() => {
    const id = this.docId();
    return { queryKey: ["doc", id], queryFn: () => api.get<DocDetail>(`/api/documents/${id}`) };
  });
  private readonly d = computed(() => this.doc.data());
  protected readonly total = computed(() => this.d()?.page_list.length ?? 0);
  // a part of a split file shows the file's real page numbers (p. 57-80), so citations open the right page
  protected readonly lo = computed(() => this.d()?.page_list[0]?.number ?? 1);
  protected readonly hi = computed(() => this.d()?.page_list[this.total() - 1]?.number ?? 1);
  protected readonly page = computed(() => clamp(Number(new URLSearchParams(this.search()).get("page")) || this.lo(), this.lo(), Math.max(this.lo(), this.hi())));
  protected setPage(n: number) {
    void this.router.navigate([], { queryParams: { page: clamp(n, this.lo(), Math.max(this.lo(), this.hi())) }, queryParamsHandling: "merge", replaceUrl: true });
  }

  protected readonly stageKey = computed(() => {
    const t = this.d()?.doc_type;
    return t ? DOC_STAGE[t] : undefined;
  });
  protected readonly view = injectQuery(() => {
    const id = this.c().id;
    const key = this.stageKey();
    return { queryKey: ["claim", id, "stage", key], queryFn: () => api.get<StageViewT>(`/api/claims/${id}/stage/${key}`), enabled: !!key };
  });
  protected readonly group = computed(() => this.view.data()?.groups.find((g) => g.document.id === this.docId()));
  protected readonly fields = computed(() => this.group()?.fields ?? []);
  private readonly canStage = injectCanStage(() => this.stageKey() ?? "");
  protected readonly canReviewRows = computed(() => this.canStage() && !this.c().locked);

  protected readonly zoom = signal(1);
  protected readonly showLines = signal(false);
  protected readonly term = signal("");
  protected readonly hit = signal(0);
  protected readonly active = signal<string | null>(null);
  protected readonly fix = signal<DocT | null>(null);
  protected readonly loaded = signal("");
  protected readonly pg = computed(() => this.d()?.page_list.find((p) => p.number === this.page()));

  protected readonly matches = computed(() => {
    const d = this.d();
    return d ? findMatches(d.page_list, this.term()) : [];
  });
  protected readonly activeField = computed(() => this.fields().find((f) => f.output_id === this.active()) ?? null);
  protected readonly activeBoxes = computed(() => boxesFor(this.activeField(), this.pg(), this.page(), this.docId()));
  protected readonly firstActive = computed(() => (this.activeBoxes().length ? 0 : -1));
  protected readonly pageMatches = computed(() =>
    this.matches()
      .map((m, i) => ({ ...m, i }))
      .filter((m) => m.page === this.page()),
  );
  protected readonly activePages = computed(() => {
    const f = this.activeField();
    return new Set(f ? ownRefs(f, this.docId()).map((r) => r.page) : []);
  });
  protected readonly matchPages = computed(() => new Set(this.matches().map((m) => m.page)));
  protected readonly canType = computed(() => this.auth.can("intake.review") && !this.c().locked);

  protected readonly PACKET = PACKET;
  protected readonly EXT = /\.[^.]+$/;
  protected readonly SECONDARY_SM_FULL = SECONDARY_SM_FULL;
  protected readonly SECONDARY_SM_FULL_TOP = SECONDARY_SM_FULL_TOP;
  protected readonly SUBTLE_FULL = SUBTLE_FULL;
  protected readonly boxStyle = boxStyle;
  protected readonly cellLabel = cellLabel;
  protected readonly copyText = copyText;
  protected readonly dateTime = dateTime;
  protected readonly fileSize = fileSize;
  protected readonly fmtValue = fmtValue;
  protected readonly titleCase = titleCase;
  protected readonly stageLabel = stageLabel;
  protected readonly stageRoute = stageRoute;
  protected readonly statusLine = statusLine;
  protected readonly partPages = partPages;
  protected readonly min = Math.min;
  protected readonly max = Math.max;
  protected readonly round = Math.round;
  protected readonly typeOf = (t: string | null | undefined) => DOC_TYPES.find(([k]) => k === t)?.[1];

  constructor() {
    effect(() => {
      this.term();
      untracked(() => this.hit.set(0));
    });
    // the selected field's box, or the current match, is scrolled to once its page image has loaded
    afterRenderEffect(() => {
      const loaded = this.loaded();
      const img = this.pg()?.image;
      this.active();
      this.hit();
      if (loaded && loaded === img) {
        untracked(() => this.host.querySelector("[data-focus]")?.scrollIntoView({ block: "center", inline: "nearest", behavior: "smooth" }));
      }
    });
    hotkey(
      (e) => (e.key === "ArrowRight" || e.key === "ArrowLeft") && !e.defaultPrevented && !isTyping(e) && !e.ctrlKey && !e.metaKey && !e.altKey,
      (e) => {
        e.preventDefault();
        this.setPage(this.page() + (e.key === "ArrowRight" ? 1 : -1));
      },
      () => this.total() > 1,
    );
  }

  protected goHit(i: number) {
    const ms = this.matches();
    if (!ms.length) return;
    const k = (i + ms.length) % ms.length;
    this.hit.set(k);
    if (ms[k].page !== this.page()) this.setPage(ms[k].page);
  }

  protected onFindKey(e: KeyboardEvent) {
    if (e.key === "Enter") {
      e.preventDefault();
      this.goHit(this.hit() + (e.shiftKey ? -1 : 1));
    } else if (e.key === "Escape") this.term.set("");
  }

  protected pick(f: FieldT) {
    if (this.active() === f.output_id) return this.active.set(null);
    this.active.set(f.output_id);
    const p = ownRefs(f, this.docId())[0]?.page;
    if (p && p !== this.page()) this.setPage(p);
  }

  protected liveChildren(d: DocDetail) {
    return (d.children ?? []).filter((k) => k.status !== "retired");
  }
  protected figurePage(d: DocDetail) {
    return Number(d.source?.page) || 1;
  }

  protected thumbCls(on: boolean) {
    return "press relative block w-full overflow-hidden rounded-lg bg-[#fff] ring-2 transition-shadow " + (on ? "ring-accent" : "ring-line hover:ring-line-2");
  }
  protected fieldCls(on: boolean) {
    return (
      "flex w-full items-start gap-3 px-5 py-2.5 text-left text-sm transition-colors hover:bg-surface-2 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent" +
      (on ? " bg-warn-soft shadow-[inset_3px_0_0_var(--am)] hover:bg-warn-soft" : "")
    );
  }
}
