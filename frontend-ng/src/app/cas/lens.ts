import { Component, computed, inject, Injectable, signal } from "@angular/core";
import { injectQuery } from "@tanstack/angular-query";
import { api } from "../lib/api";
import type { DocDetail, DocT, Ref } from "../lib/types";
import { CasIcon } from "./icons";
import { Esc } from "./ui";

/* The prototype's Lens ("Source Documents"): a panel that slides in from the right with the finding or check on top, a
 * tab per cited page, page and zoom controls, the page itself with the cited words highlighted, and the page strip.
 * The file draws made-up pages; here the page is the document's own page image from the server, and the highlight is
 * drawn over the cited lines (or the cited box) in the page's 0-1 frame. The cited page is read again by the server's
 * /cite (cite-v1), as the React Lens does: on a ruled form (form-v1, FORM_CHECK on) a cited line that runs across
 * several boxes is narrowed to the box that holds the value, and on a drawing the value is marked where its label is
 * printed. */

export interface LensItem {
  doc: string;
  /** the cited page (1-based, as the server counts) */
  page: number;
  /** the refs cited on that page: what is highlighted */
  refs: Ref[];
}
interface LensState {
  claimId: string;
  title: string;
  desc: string;
  list: LensItem[];
  i: number;
  ok: boolean;
  page: number;
  zoom: number;
  /** the value the finding or check states, as read: what /cite looks for on the page */
  value: string | null;
}

/** GET /api/documents/{id}/cite (cite-v1): one page read again from the PDF's text layer by rules, nothing stored
 * changes. Boxes are in the frame the page image is shown in. `piece` (form-v1) is the part of a cited line that holds
 * the value, with that box's own outline; `match` is, on a drawing, the label that prints the value. */
interface CiteT {
  version: string;
  page: number;
  lines: { id: string; box: number[] | null; text: string; piece?: { text: string; box: number[]; label: string | null; version: string } }[];
  boxes: number[][];
  drawing: { kind: string; label: string; title: string | null } | null;
  match: { text: string; label: string; how: string; box: number[] } | null;
  describe: string | null;
}

/** A finding's refs as the Lens's tabs: one per document page, in the order cited. */
export function lensItems(refs: Ref[] | null | undefined): LensItem[] {
  const out: LensItem[] = [];
  for (const r of refs ?? []) {
    if (!r?.document_id) continue;
    const page = r.page || 1;
    const hit = out.find((x) => x.doc === r.document_id && x.page === page);
    if (hit) hit.refs.push(r);
    else out.push({ doc: r.document_id, page, refs: [r] });
  }
  return out;
}

@Injectable({ providedIn: "root" })
export class Lens {
  readonly state = signal<LensState | null>(null);
  constructor() {
    inject(Esc).fallback = () => this.close();
  }
  /** The file's openLens(title, desc, list, i, ok). `value`: what the item states, so the page highlight can narrow to
   * where it is printed. */
  open(claimId: string, title: string, desc: string, refs: Ref[] | null | undefined, i = 0, ok = false, value?: string | null) {
    const list = lensItems(refs);
    if (!list.length) return;
    const at = Math.min(Math.max(0, i), list.length - 1);
    this.state.set({ claimId, title, desc, list, i: at, ok, page: list[at].page, zoom: 100, value: value?.trim() || null });
  }
  close() {
    this.state.set(null);
  }
  patch(p: Partial<LensState>) {
    this.state.update((s) => (s ? { ...s, ...p } : s));
  }
}

@Component({
  selector: "cas-lens",
  imports: [CasIcon],
  host: { class: "contents" },
  template: `
    <div class="lens-dim" [style.display]="s() ? 'block' : 'none'" (click)="lens.close()"></div>
    <div class="lens" [class.open]="!!s()" aria-label="Source documents">
      @if (s(); as L) {
        <div class="lh">
          <h2>Source Documents</h2>
          <button class="ic bare" type="button" (click)="lens.close()" aria-label="Close source documents"><cas-i n="x" /></button>
        </div>
        <div class="lf" [class.okk]="L.ok">
          <cas-i [n]="L.ok ? 'ok' : 'warn'" />
          <div><b>{{ L.ok ? "Verified" : "Finding" }}: {{ L.title }}</b><span>{{ L.desc }}</span></div>
        </div>
        <div class="ltabs">
          @for (x of L.list; track $index; let j = $index) {
            <button type="button" [class.on]="j === L.i" (click)="tab(j)">
              <cas-i [n]="isImage(x.doc) ? 'img' : 'doc'" />{{ name(x.doc) }}{{ sameDoc(x.doc) > 1 ? " · p." + x.page : "" }}
            </button>
          }
        </div>
        <div class="lbar">
          <div class="pc">
            <button class="ic bare" type="button" (click)="pg(-1)" aria-label="Previous page">‹</button>{{ L.page }} / {{ pages() }}<button
              class="ic bare"
              type="button"
              (click)="pg(1)"
              aria-label="Next page"
            >
              ›
            </button>
          </div>
          <span class="demo"
            >Evidence on p.{{ cur()!.page }}
            @if (L.page !== cur()!.page) {
              · <button class="link" type="button" (click)="lens.patch({ page: cur()!.page })">Go to evidence</button>
            }
          </span>
          <div class="pc">
            <button class="ic" type="button" (click)="zoom(-10)" aria-label="Zoom out">−</button>{{ L.zoom }}%<button
              class="ic"
              type="button"
              (click)="zoom(10)"
              aria-label="Zoom in"
            >
              +
            </button>
          </div>
        </div>
        <div class="lview">
          <div class="dpage" [style.zoom]="L.zoom / 100">
            <div class="dh">
              <span>{{ name(cur()!.doc) }}</span><span>Page {{ L.page }} of {{ pages() }}</span>
            </div>
            @if (doc.data()?.doc_type_label; as t) {
              <h4>{{ t }}</h4>
            }
            @if (pageImg(); as src) {
              <div class="dimg" [class.photo]="doc.data()?.kind === 'image'">
                <img [src]="src" [alt]="name(cur()!.doc) + ', page ' + L.page" />
                @for (b of boxes(); track $index) {
                  <span class="hlb" [style.left.%]="b[0] * 100" [style.top.%]="b[1] * 100" [style.width.%]="(b[2] - b[0]) * 100" [style.height.%]="(b[3] - b[1]) * 100"></span>
                }
              </div>
            } @else if (doc.isPending()) {
              <p>Loading…</p>
            } @else if (doc.error()) {
              <p>{{ doc.error()?.message }}</p>
            }
            <div style="height:10px;background:repeating-linear-gradient(#fff 0 6px,#eee 6px 8px);margin-top:16px;opacity:.8"></div>
          </div>
        </div>
        <div class="lth">
          <button class="ic bare" type="button" (click)="docStep(-1)" aria-label="Previous document">‹</button>
          @for (n of pageNums(); track n) {
            <button class="pt" type="button" [class.on]="n === L.page" (click)="lens.patch({ page: n })">{{ n }}</button>
          }
          <button class="ic bare" type="button" (click)="docStep(1)" aria-label="Next document">›</button>
        </div>
      }
    </div>
  `,
})
export class CasLens {
  protected readonly lens = inject(Lens);
  protected readonly s = this.lens.state;
  protected readonly cur = computed(() => {
    const L = this.s();
    return L ? L.list[L.i] : null;
  });
  private readonly claimId = computed(() => this.s()?.claimId ?? "");
  private readonly docId = computed(() => this.cur()?.doc ?? "");

  /** the claim's documents: names and kinds for the tabs (the same cache the claim page fills) */
  protected readonly docs = injectQuery(() => ({
    queryKey: ["claim", this.claimId(), "docs"],
    queryFn: () => api.get<DocT[]>(`/api/claims/${this.claimId()}/documents`),
    enabled: !!this.claimId(),
    staleTime: 60_000,
  }));
  protected readonly doc = injectQuery(() => ({
    queryKey: ["doc", this.docId()],
    queryFn: () => api.get<DocDetail>(`/api/documents/${this.docId()}`),
    enabled: !!this.docId(),
    staleTime: 60_000,
  }));

  protected name(id: string): string {
    return this.docs.data()?.find((d) => d.id === id)?.filename ?? (this.doc.data()?.id === id ? this.doc.data()!.filename : "Document");
  }
  protected isImage(id: string): boolean {
    return this.docs.data()?.find((d) => d.id === id)?.kind === "image";
  }
  protected sameDoc(id: string): number {
    return this.s()?.list.filter((y) => y.doc === id).length ?? 0;
  }
  protected readonly pages = computed(() => this.doc.data()?.page_list.length || this.doc.data()?.pages || 1);
  protected readonly pageNums = computed(() => Array.from({ length: this.pages() }, (_, i) => i + 1));
  private readonly pageRow = computed(() => {
    const d = this.doc.data();
    const L = this.s();
    if (!d || !L || d.id !== this.docId()) return null;
    return d.page_list.find((p) => p.number === L.page) ?? null;
  });
  protected readonly pageImg = computed(() => this.pageRow()?.image ?? null);

  /** /cite's query for the cited page: the page, the value, the cited line ids, or the cited box when there are none.
   * Empty off the cited page, where nothing is highlighted. */
  private readonly citeQs = computed(() => {
    const L = this.s();
    const it = this.cur();
    if (!L || !it || L.page !== it.page) return "";
    const q = new URLSearchParams({ page: String(it.page) });
    if (L.value) q.set("value", L.value);
    const ids = Array.from(new Set(it.refs.flatMap((r) => r.lines ?? [])));
    if (ids.length) q.set("lines", ids.join(","));
    const box = it.refs.find((r) => r.bbox?.length === 4 && !(r.lines ?? []).length)?.bbox;
    if (box) q.set("box", box.join(","));
    return q.toString();
  });
  protected readonly cite = injectQuery(() => ({
    queryKey: ["cite", this.docId(), this.citeQs()],
    queryFn: () => api.get<CiteT>(`/api/documents/${this.docId()}/cite?${this.citeQs()}`),
    enabled: !!this.docId() && !!this.citeQs() && !!this.pageRow() && this.doc.data()?.kind !== "image",
    staleTime: 5 * 60_000,
    retry: false,
  }));

  /** The file highlights only on the cited page (hl = L.page === cur.p ? cur.h : []). A cited line is drawn over its
   * stored box until /cite answers, then over the form box that holds the value; on a drawing, over the value's label. */
  protected readonly boxes = computed<number[][]>(() => {
    const L = this.s();
    const it = this.cur();
    const p = this.pageRow();
    if (!L || !it || !p || L.page !== it.page) return [];
    const c = this.doc.data()?.kind !== "image" && this.cite.data()?.page === it.page ? this.cite.data() : undefined;
    if (c?.drawing && c.match?.box?.length === 4) return [c.match.box];
    const pieces = new Map<string, number[]>();
    for (const l of c?.lines ?? []) if (l.piece?.box?.length === 4) pieces.set(l.id, l.piece.box);
    const byId = new Map(p.lines.map((l) => [l.id, l]));
    const out: number[][] = [];
    for (const r of it.refs) {
      const ls = (r.lines ?? []).map((id) => byId.get(id)).filter((l) => !!l);
      if (ls.length)
        ls.forEach((l) => {
          const b = pieces.get(l!.id) ?? l!.bbox;
          if (b?.length === 4) out.push(b);
        });
      else if (r.bbox?.length === 4) out.push(r.bbox);
    }
    return out;
  });

  protected tab(j: number) {
    const L = this.s();
    if (L) this.lens.patch({ i: j, page: L.list[j].page });
  }
  protected docStep(d: number) {
    const L = this.s();
    if (!L) return;
    const n = L.list.length;
    const i = (L.i + d + n) % n;
    this.lens.patch({ i, page: L.list[i].page });
  }
  protected pg(d: number) {
    const L = this.s();
    if (L) this.lens.patch({ page: Math.min(this.pages(), Math.max(1, L.page + d)) });
  }
  protected zoom(d: number) {
    const L = this.s();
    if (L) this.lens.patch({ zoom: Math.min(160, Math.max(60, L.zoom + d)) });
  }
}
