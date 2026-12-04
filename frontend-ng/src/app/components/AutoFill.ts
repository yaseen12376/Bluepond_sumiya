import {
  afterEveryRender,
  Component,
  computed,
  contentChildren,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  input,
  output,
  signal,
  untracked,
} from "@angular/core";
import { injectQuery, QueryClient } from "@tanstack/angular-query";
import { LucideCheck, LucideFileSearch, LucideLoaderCircle, LucideTriangleExclamationPoint } from "@lucide/angular";
import { listen } from "../core/motion";
import { toast } from "../core/toast";
import { api, ApiError } from "../lib/api";
import { Button } from "../ui/button";
import { cx } from "../ui/cx";
import { Modal } from "../ui/overlays";
import { Slot, slotSet } from "../ui/slot";
import { EvidenceCrop } from "./EvidenceCrop";

/* frontend/src/components/AutoFill.tsx
 *
 * Create New Claim auto-fill (backend: services/prefill.py). The documents dropped on the form are read before the
 * claim exists and fill its empty fields. Each filled field carries a source tag (the document and page the value is
 * printed on), and a value the reader is unsure of is marked Check with its reasons. Nothing is created until Create
 * Claim, which files the staged documents and stores every reading with what the person did with it.
 *
 * Ownership: a field the documents filled is the machine's until the person edits it; a value typed before (or after)
 * the reading is never overwritten. When the prefill endpoints are missing (an older server), every file simply
 * uploads with the claim, as before.
 *
 * React's useAutoFill is `injectAutoFill({...})` (call it in a field initializer): it returns an `AutoFill`, whose
 * getters read signals, so a template may call `af.view`, `af.items`, `af.info(k)` directly. */

/* ---------- what the API answers ---------- */

export interface FillSource {
  file: string;
  name: string;
  doc_type: string | null;
  doc_label: string | null;
  page: number | null;
  lines: string[];
  bbox: number[] | null;
  value_box: number[] | null;
  text: string | null;
  label: string | null;
  how: string | null;
  ocr: boolean;
  conf: number | null;
  origin: string | null;
  printed: string | null;
}

export interface FillAlt {
  value: string;
  printed: string | null;
  sources: FillSource[];
  model?: boolean;
}

export interface Fill {
  field: string;
  label: string;
  reader_field: string;
  value: string;
  printed: string | null;
  status: "ok" | "check";
  reasons: string[];
  sources: FillSource[];
  alternatives: FillAlt[];
  origin: string;
  agree: number;
}

export interface StagedInfo {
  key: string;
  name: string;
  size: number;
  kind: string;
  status: "queued" | "reading" | "read" | "skipped" | "failed";
  detail: string | null;
  doc_type?: string | null;
  doc_label?: string | null;
  pages?: number | null;
  pages_read?: number[] | null;
  ocr_pages?: number[] | null;
  source?: string | null;
  seconds?: number | null;
}

export interface PrefillView {
  token: string;
  version: string;
  status: "reading" | "done";
  files: StagedInfo[];
  fields: Record<string, Fill>;
  scan: { status: string };
  notes: { kind: string; claim_id?: string; text: string }[];
  counts: { filled: number; check: number; read: number };
}

/** What Create Claim answered about the staged files. */
export interface PrefillFiled {
  filed?: { key: string; document_id: string; filename: string }[];
  not_staged?: string[];
  missing?: string;
}

/* ---------- small helpers ---------- */

const SHORT: Record<string, string> = {
  fnol: "Notice",
  estimate: "Estimate",
  policy: "Policy",
  adjuster_report: "Adjuster report",
  invoice: "Invoice",
  email: "Email",
  photo: "Photo",
  proof_of_loss: "Proof of loss",
};

/** "Notice", "Estimate": the document a value was read from, in a word or two. */
export const docShort = (s: { doc_type?: string | null; doc_label?: string | null }) =>
  (s.doc_type && SHORT[s.doc_type]) || (s.doc_type && s.doc_type !== "other" && s.doc_label) || "Document";

const scanBusy = (v?: PrefillView) => ["waiting", "running"].includes(String(v?.scan?.status));
const busy = (v?: PrefillView) => !!v && (v.status === "reading" || scanBusy(v));

/** The same value, as the record will compare it (amounts as numbers, email in any case). */
export function sameValue(k: string, a: string, b: string): boolean {
  if (k === "reported_amount") {
    const n = (s: string) => Number(s.replace(/[$,\s]/g, ""));
    return Number.isFinite(n(a)) && n(a) === n(b) && a.trim() !== "" && b.trim() !== "";
  }
  if (k === "contact_email") return a.trim().toLowerCase() === b.trim().toLowerCase();
  return a.trim() === b.trim();
}

export const clip = (s: string, n = 28) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

/** How a value was read, in a sentence. */
export function howText(s: FillSource): string {
  if (s.origin === "inferred") return "Not printed: inferred from the cause of loss";
  if (s.origin === "letterhead") return "From the letterhead, not a labelled field";
  if (s.origin === "model") return "Read by the local model from the scanned page";
  if (s.ocr) return `Read by OCR from a scanned page${s.conf != null && s.conf < 0.995 ? ` (${Math.round(s.conf * 100)}% sure)` : ""}`;
  return "Read from the PDF's text layer";
}

/** The printed value found in a text, split around its (case-insensitive) first match; null when there is none. */
export function splitHighlight(text: string, find: string | null): { before: string; mid: string; after: string } | null {
  const i = find ? text.toLowerCase().indexOf(find.toLowerCase()) : -1;
  if (!find || i < 0) return null;
  return { before: text.slice(0, i), mid: text.slice(i, i + find.length), after: text.slice(i + find.length) };
}

/* ---------- the hook: staging, reading, filling ---------- */

type Own = "filled" | "typed";

interface Meta {
  own?: Own;
  /** the machine value last written into the form */
  machine?: string;
  /** the documents filled this field (the record's "filled") */
  filled?: boolean;
  opened?: boolean;
  /** "Looks right" */
  confirmed?: boolean;
  /** still Check at Create Claim: asked once, created anyway */
  asked?: boolean;
  /** picked another value the documents print */
  chose?: boolean;
  /** when the value was written (the fill flash), staggered field by field */
  at?: number;
}

export interface StagedItem {
  id: string;
  file: File;
  /** the server's key once it holds the file */
  key: string | null;
  state: "sending" | "staged" | "local";
  /** why it stays local, when that is news */
  note?: string;
}

export type FieldState = "check" | "checked" | "filled" | "edited" | "chosen" | "agrees" | "differs";

export interface FieldInfo {
  fill?: Fill;
  state: FieldState | null;
  at?: number;
}

export interface AutoFillOpts {
  /** the form's current values (a getter: it may read signals) */
  form: () => Record<string, string>;
  /** write machine values into the form (never called for a field the person owns) */
  apply: (patch: Record<string, string>) => void;
  /** the form's untouched values: a field still at its default counts as empty */
  defaults: Record<string, string> | (() => Record<string, string>);
  /** the fields the documents may fill, in form order */
  keys: readonly string[];
}

let seq = 0;

/** The state of one Create Claim form's auto-fill (React useAutoFill's return value). Build it with `injectAutoFill`. */
export class AutoFill {
  private readonly qc = inject(QueryClient);
  private readonly tokenS = signal<string | null>(null);
  private readonly itemsS = signal<StagedItem[]>([]);
  private readonly metaS = signal<Record<string, Meta>>({});
  private readonly unavailableS = signal(false);
  private readonly openKeyS = signal<string | null>(null);
  // the plain copies are the truth for the async paths (staging, Create Claim); the signals are for rendering
  private tokenRef: string | null = null;
  private metaRef: Record<string, Meta> = {};
  private itemsRef: StagedItem[] = [];
  private offRef = false;
  private readonly removed = new Set<string>();
  private chain: Promise<unknown> = Promise.resolve();

  private readonly q = injectQuery(() => {
    const token = this.tokenS();
    return {
      queryKey: ["prefill", token],
      queryFn: () => api.get<PrefillView>(`/api/intake/prefill/${token}`),
      enabled: !!token,
      staleTime: Infinity,
      gcTime: 60_000,
      retry: false,
      refetchOnWindowFocus: false,
      refetchInterval: (query: { state: { data: PrefillView | undefined } }) => (busy(query.state.data) ? 800 : false),
    };
  });
  private readonly viewS = computed(() => (this.tokenS() ? this.q.data() : undefined));

  constructor(private readonly opts: AutoFillOpts) {
    // fill the empty fields from each new reading; follow the machine's own values when the files change
    effect(() => {
      const view = this.viewS();
      if (!view) return;
      untracked(() => this.fillFrom(view));
    });
    effect(() => {
      const e = this.q.error();
      if (e instanceof ApiError && e.status === 404 && this.tokenRef) untracked(() => this.expire());
    });
    // leaving the page: the staged copies go and a waiting scan is skipped
    const bye = () => {
      const tok = this.tokenRef;
      if (tok) void fetch(`/api/intake/prefill/${tok}`, { method: "DELETE", credentials: "same-origin", keepalive: true }).catch(() => {});
    };
    listen("pagehide", bye);
    inject(DestroyRef).onDestroy(bye);
  }

  private get keys() {
    return this.opts.keys;
  }
  private get defaults(): Record<string, string> {
    const d = this.opts.defaults;
    return typeof d === "function" ? d() : d;
  }

  private putMeta(fn: (m: Record<string, Meta>) => Record<string, Meta>) {
    this.metaRef = fn(this.metaRef);
    this.metaS.set(this.metaRef);
  }
  private putItems(fn: (x: StagedItem[]) => StagedItem[]) {
    this.itemsRef = fn(this.itemsRef);
    this.itemsS.set(this.itemsRef);
  }
  private putToken(t: string | null) {
    this.tokenRef = t;
    this.tokenS.set(t);
  }

  private fillFrom(view: PrefillView) {
    const f = this.opts.form();
    const defaults = this.defaults;
    const m: Record<string, Meta> = { ...this.metaRef };
    const patch: Record<string, string> = {};
    const now = Date.now();
    let i = 0;
    for (const k of this.keys) {
      const fill = view.fields[k];
      const cur = m[k] ?? {};
      const val = f[k] ?? "";
      if (fill) {
        if (cur.own === "filled") {
          if (cur.machine !== fill.value) {
            patch[k] = fill.value;
            m[k] = { ...cur, machine: fill.value, confirmed: false, at: now + 45 * i++ };
          }
        } else if (val.trim() === "" && cur.filled) {
          // filled, then cleared by the person: stays empty
        } else if (val.trim() === "" || (cur.own !== "typed" && val === defaults[k])) {
          patch[k] = fill.value;
          m[k] = { ...cur, own: "filled", machine: fill.value, filled: true, confirmed: false, at: now + 45 * i++ };
        } else if (cur.own !== "typed") {
          m[k] = { ...cur, own: "typed" }; // typed before the reading: kept
        }
      } else if (cur.own === "filled") {
        patch[k] = defaults[k] ?? ""; // the file it came from was removed
        m[k] = {};
      }
    }
    if (Object.keys(patch).length) this.opts.apply(patch);
    this.putMeta(() => m);
  }

  private clearFilled() {
    const patch: Record<string, string> = {};
    const defaults = this.defaults;
    this.putMeta((m) => {
      const next: Record<string, Meta> = {};
      for (const [k, v] of Object.entries(m)) {
        if (v.own === "filled") patch[k] = defaults[k] ?? "";
        else if (v.own === "typed") next[k] = { own: "typed" };
      }
      return next;
    });
    if (Object.keys(patch).length) this.opts.apply(patch);
  }

  private dropSession() {
    const tok = this.tokenRef;
    if (tok) void api.del(`/api/intake/prefill/${tok}`).catch(() => {});
    this.putToken(null);
  }

  private expire() {
    this.putToken(null);
    this.putItems((x) => x.map((it) => (it.state === "staged" ? { ...it, key: null, state: "local" as const } : it)));
    this.putMeta((m) => Object.fromEntries(Object.entries(m).map(([k, v]) => [k, v.own ? { own: "typed" as const } : {}])));
    toast("The reading expired. The values stay as they are, and the documents upload when you create the claim.", "info");
  }

  /* ---- what the form reads ---- */

  /** the files as they are now (after an await, `items` from the last render may be stale) */
  snapshot = () => this.itemsRef;
  /** what the form holds now for a field */
  formValue = (k: string) => this.opts.form()[k] ?? "";
  get token() {
    return this.tokenS();
  }
  get view() {
    return this.viewS();
  }
  get items() {
    return this.itemsS();
  }
  get unavailable() {
    return this.unavailableS();
  }
  get reading() {
    return this.itemsS().some((x) => x.state === "sending") || busy(this.viewS());
  }
  get scanning() {
    return scanBusy(this.viewS());
  }
  get notes() {
    return this.viewS()?.notes ?? [];
  }
  get openKey() {
    return this.openKeyS();
  }
  closeSource = () => this.openKeyS.set(null);

  /** Stage and read newly dropped files. Files the server can't take stay local and upload with the claim. */
  stage = (incoming: File[]) => {
    if (!incoming.length) return;
    const fresh: StagedItem[] = incoming.map((file) => ({
      id: `s${++seq}`,
      file,
      key: null,
      state: this.offRef ? ("local" as const) : ("sending" as const),
    }));
    this.putItems((x) => [...x, ...fresh]);
    if (this.offRef) return;
    const ids = new Set(fresh.map((x) => x.id));
    const send = (tok: string | null) =>
      api.upload<PrefillView>(tok ? `/api/intake/prefill/${tok}/files` : "/api/intake/prefill", fresh.map((x) => x.file));
    const run = async () => {
      let v: PrefillView;
      try {
        try {
          v = await send(this.tokenRef);
        } catch (e) {
          if (!(this.tokenRef && e instanceof ApiError && e.status === 404)) throw e;
          this.expire(); // the reading expired: a new one for these files
          v = await send(null);
        }
      } catch (e) {
        const off = e instanceof ApiError && (e.status === 404 || e.status === 405) && !this.tokenRef;
        if (off) {
          this.offRef = true;
          this.unavailableS.set(true);
        }
        const note = off ? undefined : e instanceof Error ? e.message : "It could not be read here";
        this.putItems((x) => x.map((it) => (ids.has(it.id) ? { ...it, state: "local" as const, note } : it)));
        return;
      }
      const newKeys = v.files.slice(-fresh.length).map((f) => f.key);
      this.qc.setQueryData(["prefill", v.token], v);
      this.putToken(v.token);
      this.putItems((x) =>
        x.map((it) => {
          const i = fresh.findIndex((y) => y.id === it.id);
          return i < 0 ? it : { ...it, key: newKeys[i] ?? null, state: newKeys[i] ? ("staged" as const) : ("local" as const) };
        }),
      );
      // removed while they were on the way: the server lets them go too
      for (const [i, it] of fresh.entries()) {
        if (this.removed.has(it.id) && newKeys[i]) {
          try {
            this.qc.setQueryData(["prefill", v.token], await api.del<PrefillView>(`/api/intake/prefill/${v.token}/files/${newKeys[i]}`));
          } catch {
            /* nothing is held for an expired reading */
          }
        }
      }
    };
    this.chain = this.chain.then(run, run);
  };

  remove = (id: string) => {
    const it = this.itemsRef.find((x) => x.id === id);
    this.removed.add(id);
    this.putItems((x) => x.filter((y) => y.id !== id));
    if (!this.itemsRef.length) {
      // the last file: the reading goes, and so do the values it filled
      this.chain = this.chain.then(() => {
        if (this.itemsRef.length) return;
        this.dropSession();
        this.clearFilled();
      });
      return;
    }
    const tok = this.tokenRef;
    if (it?.key && tok) {
      this.chain = this.chain.then(async () => {
        try {
          this.qc.setQueryData(["prefill", tok], await api.del<PrefillView>(`/api/intake/prefill/${tok}/files/${it.key}`));
        } catch {
          /* nothing is held for an expired reading */
        }
      });
    }
  };

  /** The person typed into a field: from now on it is theirs. */
  typed = (k: string, v: string) => {
    const cur = this.metaRef[k] ?? {};
    if (cur.own === "typed" || (cur.own === "filled" && cur.machine === v)) return;
    this.putMeta((m) => ({ ...m, [k]: { ...cur, own: "typed" } }));
  };

  confirm = (k: string) => this.putMeta((m) => ({ ...m, [k]: { ...(m[k] ?? {}), confirmed: true } }));
  choose = (k: string, value: string) => {
    this.opts.apply({ [k]: value });
    this.putMeta((m) => ({ ...m, [k]: { ...(m[k] ?? {}), own: "typed", chose: true } }));
  };
  open = (k: string) => {
    this.putMeta((m) => ({ ...m, [k]: { ...(m[k] ?? {}), opened: true } }));
    this.openKeyS.set(k);
  };

  info = (k: string): FieldInfo => {
    const fill = this.viewS()?.fields[k];
    const m = this.metaS()[k] ?? {};
    if (!fill) return { state: null };
    let state: FieldState;
    if (m.own === "filled") state = fill.status === "check" && !m.confirmed ? "check" : fill.status === "check" ? "checked" : "filled";
    else if (m.chose) state = "chosen";
    else if (m.filled) state = "edited";
    else state = sameValue(k, this.opts.form()[k] ?? "", fill.value) ? "agrees" : "differs";
    return { fill, state, at: m.at };
  };

  /** Fields still marked Check: the machine's value, not confirmed, not edited. */
  toCheck = () => {
    const view = this.viewS();
    const meta = this.metaS();
    return this.keys.filter((k) => view?.fields[k]?.status === "check" && meta[k]?.own === "filled" && !meta[k]?.confirmed);
  };

  count = (ks: readonly string[]) => {
    const view = this.viewS();
    const meta = this.metaS();
    const filled = ks.filter((k) => view?.fields[k] && meta[k]?.own === "filled").length;
    const check = this.toCheck().filter((k) => ks.includes(k)).length;
    return { filled, check };
  };

  /** Mark the fields the person chose to create with while they were still marked Check. */
  markAsked = (ks: string[]) =>
    this.putMeta((m) => ({ ...m, ...Object.fromEntries(ks.map((k) => [k, { ...(m[k] ?? {}), asked: true }])) }));

  /** For Create Claim: the reading's token and what the person did with each value. */
  payload = () => {
    const tok = this.tokenRef;
    if (!tok) return null;
    const fields: Record<string, { filled: boolean; opened: boolean; confirmed: boolean; asked: boolean }> = {};
    for (const k of this.keys) {
      const x = this.metaRef[k];
      if (x && (x.filled || x.opened || x.confirmed || x.asked))
        fields[k] = { filled: !!x.filled, opened: !!x.opened, confirmed: !!x.confirmed, asked: !!x.asked };
    }
    return { token: tok, fields };
  };

  /** After Create Claim: the files still to upload (local ones, and staged ones the server did not file). */
  leftToUpload = (r: PrefillFiled | undefined, sentToken: boolean): File[] => {
    const all = this.itemsRef;
    const local = all.filter((x) => x.state !== "staged");
    if (!sentToken) return all.map((x) => x.file);
    if (!r || r.missing) return all.map((x) => x.file); // the reading had expired: nothing was filed
    const notStaged = new Set(r.not_staged ?? []);
    return [...local, ...all.filter((x) => x.state === "staged" && x.key && notStaged.has(x.key))].map((x) => x.file);
  };

  /** The claim exists: the server has dropped the staged copies, so leaving the page deletes nothing. The last reading
   * stays on screen (under the "Done" steps) until the page moves to the claim. */
  finish = () => {
    this.tokenRef = null;
  };

  settle = () => this.chain.then(() => undefined);
}

/** React useAutoFill: staging, reading and filling for one form. Call it in a field initializer. */
export function injectAutoFill(opts: AutoFillOpts): AutoFill {
  return new AutoFill(opts);
}

/** One line under a staged file's name: how far its reading got. */
export function fileNote(af: AutoFill, it: StagedItem): { state?: "doing" | "done"; text: string } {
  if (it.state === "sending") return { state: "doing", text: "Sending to read…" };
  if (it.state === "local") return { text: it.note ? `${clip(it.note, 60)}. Uploads with the claim` : "Uploads with the claim" };
  const f = af.view?.files.find((x) => x.key === it.key);
  if (!f || f.status === "queued" || f.status === "reading") return { state: "doing", text: "Reading…" };
  if (f.status === "read") {
    const n = Object.values(af.view?.fields ?? {}).filter((x) => x.sources.some((s) => s.file === f.key)).length;
    const scan = f.ocr_pages?.length ? (af.scanning ? " · checking the scan" : " · scanned") : "";
    return { state: "done", text: `${docShort(f)} · ${n ? `${n} field${n === 1 ? "" : "s"}` : "no form fields"}${scan}` };
  }
  if (f.status === "skipped") return { text: f.detail ?? "Read after the claim is created" };
  return { text: "Not read here. Read after the claim is created" };
}

/* ---------- the field, its source tag and its check ---------- */

const TAG =
  "group/proof press relative inline-flex h-[22px] shrink-0 items-center gap-1 rounded-[6px] bg-surface px-1.5 text-[11.5px] font-medium whitespace-nowrap text-fg-2 " +
  "shadow-[0_0_0_1px_var(--bd2),0_1px_1px_rgb(16_24_40/0.04)] transition-[box-shadow,color,background-color] duration-150 hover:bg-accent-soft hover:text-accent " +
  "hover:shadow-[0_0_0_1px_color-mix(in_oklab,var(--ac)_35%,transparent)] focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent " +
  // a 44px touch target around the 22px tag
  "before:absolute before:-inset-x-1 before:-inset-y-[11px] before:content-['']";

/** Where a filled value is printed: "Notice · p.1 +1". A tap opens the page with the value boxed.
 * <button uiSourceTag [fill]="fill" (open)="af.open('claim_number')"></button> */
@Component({
  selector: "button[uiSourceTag]",
  imports: [LucideFileSearch],
  host: {
    type: "button",
    "[class]": "cls",
    "[attr.title]": "tip()",
    "[hidden]": "!head()",
    "(click)": "open.emit()",
  },
  template: `
    <svg lucideFileSearch class="size-3.5 text-fg-3 transition-colors group-hover/proof:text-accent" aria-hidden="true"></svg>
    <span class="sr-only">Source: </span>
    <span>{{ short() }}</span>
    @if (head()?.page != null) {
      <span aria-hidden="true" class="text-fg-3">·</span>
      <span class="font-mono text-[11px] tracking-[-0.01em] text-accent">p.{{ head()?.page }}</span>
    }
    @if (more() > 0) {
      <span class="text-fg-3">+{{ more() }}<span class="sr-only"> more</span></span>
    }
  `,
})
export class SourceTag {
  readonly fill = input.required<Fill>();
  readonly open = output<void>();
  protected readonly cls = cx(TAG, "anim-pop");
  protected readonly head = computed<FillSource | undefined>(() => this.fill().sources[0]);
  protected readonly more = computed(() => Math.max(0, this.fill().agree - 1));
  protected readonly short = computed(() => {
    const h = this.head();
    return h ? docShort(h) : "";
  });
  protected readonly tip = computed(() =>
    this.more() ? `Show where this is printed (${this.fill().agree} documents agree)` : "Show where this is printed",
  );
}

/** The one-line check note of a Check value, or the amber box with the reasons, the other readings and "Use this" /
 * "Looks right". <ui-check-note [noteId]="id" [fill]="f" (use)="v" (ok)="…" />. The host takes no room. */
@Component({
  selector: "ui-check-note",
  imports: [Button, LucideCheck, LucideTriangleExclamationPoint],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    @if (!alts().length && fill().reasons.length === 1) {
      <!-- one reason and nothing to choose between: a single line, so the fields of a scanned page don't stack amber boxes -->
      <div [id]="noteId()" class="anim-fade mt-1.5 flex items-center justify-between gap-2 text-xs leading-snug text-warn">
        <span class="flex min-w-0 items-center gap-1.5">
          <svg lucideTriangleExclamationPoint class="size-3.5 shrink-0" aria-hidden="true"></svg>
          {{ fill().reasons[0] }}
        </span>
        <button uiButton size="sm" variant="secondary" (click)="ok.emit()" class="relative shrink-0 before:absolute before:inset-x-0 before:-inset-y-1.5 before:content-['']">
          <svg lucideCheck class="size-3.5"></svg> Looks right
        </button>
      </div>
    } @else {
      <div [id]="noteId()" class="anim-fade mt-2 rounded-lg bg-warn-soft px-3 py-2.5 text-[13px] leading-snug text-warn">
        <p>{{ fill().reasons.join(" · ") }}</p>
        @for (a of alts(); track a.value) {
          <p class="mt-1 text-xs">
            {{ short(a) }}
            @if (a.sources[0]?.page != null) {<span class="font-mono"> p.{{ a.sources[0].page }}</span>}
            prints “{{ a.printed ?? a.value }}”
            @if (a.model) { (the local model's reading)}
          </p>
        }
        <div class="mt-2 flex flex-wrap gap-2">
          @for (a of alts(); track a.value) {
            <button uiButton size="sm" variant="secondary" (click)="use.emit(a.value)" [attr.title]="'Use ' + a.value">Use “{{ clip(a.value) }}”</button>
          }
          <button uiButton size="sm" variant="secondary" (click)="ok.emit()"><svg lucideCheck class="size-3.5"></svg> Looks right</button>
        </div>
      </div>
    }
  `,
})
export class CheckNote {
  readonly noteId = input.required<string>();
  readonly fill = input.required<Fill>();
  /** "Use this": the value of the other reading picked */
  readonly use = output<string>();
  readonly ok = output<void>();
  protected readonly alts = computed(() => this.fill().alternatives.slice(0, 2));
  protected readonly clip = clip;
  protected short(a: FillAlt) {
    return docShort(a.sources[0] ?? {});
  }
}

/**
 * A form field the documents may fill: the label with its state (Check, Checked, Edited) and the source tag, the
 * control, its error or hint, and for a Check value the reasons with "Use this" and "Looks right".
 * <ui-fill-field name="insured_name" [af]="af" label="Insured name" required class="sm:col-span-2"><input class="input" …></ui-fill-field>
 * The host is React's root <div> (React's className is the host's own `class`). The first element projected is the
 * control: it gets the label's `for` id, aria-describedby / aria-required and the Check ring. Slots: label (rich label),
 * hint (rich hint).
 */
@Component({
  selector: "ui-fill-field",
  imports: [SourceTag, CheckNote, LucideCheck, LucideTriangleExclamationPoint],
  host: { class: "block", "[attr.title]": "null" },
  template: `
    <div class="mb-1.5 flex min-h-[22px] items-center justify-between gap-2">
      <label [attr.for]="ctlId()" class="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-[13px] font-medium text-fg-2">
        <span>{{ label() }}<ng-content select="[slot=label]" />&ngsp;@if (required()) {<span aria-hidden="true" class="text-danger">*</span>}</span>
        @switch (info().state) {
          @case ("check") {
            <span class="inline-flex h-5 items-center gap-1 rounded-md bg-warn-soft px-1.5 text-[11.5px] font-medium text-warn">
              <svg lucideTriangleExclamationPoint class="size-3" aria-hidden="true"></svg>
              Check
            </span>
          }
          @case ("checked") {
            <span class="anim-pop inline-flex h-5 items-center gap-1 rounded-md bg-ok-soft px-1.5 text-[11.5px] font-medium text-ok">
              <svg lucideCheck class="size-3" aria-hidden="true"></svg>
              Checked
            </span>
          }
          @case ("edited") {
            <span class="text-[11.5px] font-normal text-fg-3">Edited</span>
          }
          @case ("chosen") {
            <span class="text-[11.5px] font-normal text-fg-3">Your choice</span>
          }
        }
      </label>
      @if (info().fill; as f) {
        @if (f.sources.length) {
          <button uiSourceTag [fill]="f" (open)="af().open(name())"></button>
        }
      }
    </div>
    <ng-content />
    @if (error()) {
      <span [id]="msgId()" class="mt-1 block text-xs text-danger">{{ error() }}</span>
    } @else if (hint() || s.has("hint")) {
      <span [id]="msgId()" class="mt-1 block text-xs text-fg-3">{{ hint() }}<ng-content select="[slot=hint]" /></span>
    }
    @if (isCheck()) {
      @if (info().fill; as f) {
        <ui-check-note [noteId]="chkId()" [fill]="f" (use)="af().choose(name(), $event)" (ok)="af().confirm(name())" />
      }
    }
    @if (info().state === "differs") {
      @if (info().fill; as f) {
        <p class="anim-fade mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs text-fg-3">
          The documents print <span class="font-medium text-fg-2">{{ clip(f.value, 48) }}</span>
          <button type="button" (click)="af().choose(name(), f.value)" class="font-medium text-accent hover:underline">Use this</button>
        </p>
      }
    }
  `,
})
export class FillField {
  readonly name = input.required<string>();
  readonly af = input.required<AutoFill>();
  readonly label = input<string>();
  readonly required = input(false, { transform: (v: unknown) => v === "" || !!v });
  readonly error = input<string | null>();
  readonly hint = input<string | null>();

  private readonly slotEls = contentChildren(Slot);
  protected readonly s = slotSet(this.slotEls);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private readonly auto = `ff${++seq}`;
  /** the control's own id when it has one, else ours (React `child.props.id ?? useId()`) */
  protected readonly ctlId = signal(this.auto);
  protected readonly msgId = computed(() => `${this.ctlId()}-msg`);
  protected readonly chkId = computed(() => `${this.ctlId()}-chk`);
  protected readonly info = computed(() => this.af().info(this.name()));
  protected readonly isCheck = computed(() => this.info().state === "check");
  private readonly hot = signal(false);
  protected readonly clip = clip;

  private readonly describedBy = computed(
    () =>
      [this.error() || this.hint() || this.s.has("hint") ? this.msgId() : null, this.isCheck() ? this.chkId() : null].filter(Boolean).join(" ") ||
      null,
  );

  constructor() {
    // the fill flash: the ring is accent for a moment after the value is written
    effect((onCleanup) => {
      const at = this.info().at;
      if (!at) return;
      const d = Math.max(0, at - Date.now());
      const a = window.setTimeout(() => this.hot.set(true), d);
      const b = window.setTimeout(() => this.hot.set(false), d + 1100);
      onCleanup(() => {
        window.clearTimeout(a);
        window.clearTimeout(b);
      });
    });
    // React cloned the child control with id, aria-describedby, aria-required and the ring class; here the projected
    // control is found in the host (the first element after the header that is not one of ours) and given the same.
    afterEveryRender(() => this.wire());
  }

  private control(): HTMLElement | null {
    const own = (el: Element) =>
      el.id === this.msgId() || el.id === this.chkId() || (el.tagName === "P" && el.classList.contains("anim-fade")) || el.tagName === "UI-CHECK-NOTE";
    return (Array.from(this.host.children).slice(1).find((el) => !own(el)) as HTMLElement | undefined) ?? null;
  }

  private wire() {
    const el = this.control();
    if (!el) return;
    const id = el.id || this.auto;
    if (!el.id) el.id = id;
    if (this.ctlId() !== id) this.ctlId.set(id);
    const d = this.describedBy();
    if (d) el.setAttribute("aria-describedby", d);
    else el.removeAttribute("aria-describedby");
    if (this.required()) el.setAttribute("aria-required", "true");
    else el.removeAttribute("aria-required");
    const hot = this.hot();
    el.classList.toggle("ring-accent/70", hot);
    el.classList.toggle("ring-warn/70", !hot && this.isCheck());
  }
}

/* ---------- the source view ---------- */

interface Pick {
  s: FillSource;
  value: string;
  printed: string | null;
  alt: boolean;
}

/** The page a filled value was read from, the value boxed, the printed line and how it was read.
 * <ui-source-view [af]="af" /> (a dialog in the overlay layer: the host takes no room). */
@Component({
  selector: "ui-source-view",
  imports: [Modal, Button, Slot, EvidenceCrop, LucideFileSearch, LucideCheck, LucideTriangleExclamationPoint],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="!!fill()" (close)="af().closeSource()" [title]="title()" width="max-w-xl">
      <svg slot="icon" lucideFileSearch class="size-4"></svg>
      @let f = fill();
      @let c = cur();
      @if (f && c && af().token) {
        <div class="space-y-4">
          <div>
            <div class="text-xs text-fg-3">{{ heading() }}</div>
            <div class="mt-0.5 text-[15px] font-semibold break-words text-fg">{{ c.value }}</div>
          </div>
          @if (options().length > 1) {
            <div class="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Documents">
              @for (o of options(); track $index; let i = $index) {
                <button type="button" role="radio" [attr.aria-checked]="i === pickIdx()" (click)="pick.set(i)" [class]="chipCls(i, o.alt)">
                  {{ short(o.s) }} <span class="font-mono">p.{{ o.s.page }}</span>
                  @if (o.alt) {<span class="not-italic text-warn">· differs</span>}
                </button>
              }
            </div>
          }
          @if (c.s.text) {
            <div>
              <div class="mb-1 text-xs text-fg-3">Printed in {{ c.s.name }}, page {{ c.s.page }}</div>
              <div class="rounded-lg bg-surface-2 px-3 py-2 font-mono text-[12.5px] leading-relaxed whitespace-pre-wrap text-fg ring-1 ring-line">@if (hl(); as h) {<ng-container>{{ h.before }}</ng-container><mark class="rounded bg-accent-soft px-0.5 text-accent">{{ h.mid }}</mark><ng-container>{{ h.after }}</ng-container>} @else {<ng-container>{{ c.s.text }}</ng-container>}</div>
            </div>
          }
          @if (c.s.page != null) {
            @for (k of [cropKey()]; track k) {
              <ui-evidence-crop
                [src]="'/api/intake/prefill/' + af().token + '/pages/' + c.s.file + '/' + c.s.page"
                [box]="c.s.value_box ?? c.s.bbox"
                [region]="c.s.bbox"
                [alt]="c.s.name + ', page ' + c.s.page"
                [label]="'Page ' + c.s.page"
                [pad]="0.3"
              />
            }
          }
          <!-- how it was read; when that is itself why it needs a check, it says so once, in amber -->
          <p [class]="howCls()">
            @if (howIsReason()) {<svg lucideTriangleExclamationPoint class="size-3.5 shrink-0" aria-hidden="true"></svg>}
            {{ how() }}
          </p>
          @if (otherReasons().length > 0) {
            <ul class="space-y-1 rounded-lg bg-warn-soft px-3 py-2 text-[13px] text-warn">
              @for (r of otherReasons(); track r) {
                <li class="flex gap-1.5"><svg lucideTriangleExclamationPoint class="mt-0.5 size-3.5 shrink-0" aria-hidden="true"></svg>{{ r }}</li>
              }
            </ul>
          }
        </div>
      }
      @if (fill() && af().openKey) {
        <ng-container slot="footer">
          @if (cur(); as c) {
            @if (!inForm(c.value)) {
              <button uiButton variant="secondary" (click)="use(c.value)">Use “{{ clip(c.value, 22) }}”</button>
            }
          }
          @if (check()) {
            <button uiButton (click)="looksRight()"><svg lucideCheck class="size-4"></svg> Looks right</button>
          } @else {
            <button uiButton (click)="af().closeSource()">Close</button>
          }
        </ng-container>
      }
    </ui-modal>
  `,
})
export class SourceView {
  readonly af = input.required<AutoFill>();
  protected readonly pick = signal(0);
  protected readonly clip = clip;

  private readonly k = computed(() => this.af().openKey);
  protected readonly fill = computed(() => {
    const k = this.k();
    return k ? this.af().view?.fields[k] : undefined;
  });
  protected readonly title = computed(() => {
    const f = this.fill();
    return f ? `${f.label}: where it is printed` : "";
  });
  protected readonly options = computed<Pick[]>(() => {
    const fill = this.fill();
    if (!fill) return [];
    return [
      ...fill.sources.map((s) => ({ s, value: fill.value, printed: s.printed ?? fill.printed, alt: false })),
      ...fill.alternatives.flatMap((a) => a.sources.map((s) => ({ s, value: a.value, printed: s.printed ?? a.printed, alt: true }))),
    ];
  });
  protected readonly pickIdx = computed(() => Math.min(this.pick(), Math.max(0, this.options().length - 1)));
  protected readonly cur = computed<Pick | undefined>(() => this.options()[this.pickIdx()]);
  private readonly info = computed(() => {
    const k = this.k();
    return k ? this.af().info(k) : null;
  });
  protected readonly check = computed(() => this.info()?.state === "check");
  protected readonly how = computed(() => {
    const c = this.cur();
    return c ? howText(c.s) : "";
  });
  private readonly mine = computed(() => this.check() && !!this.cur() && !this.cur()?.alt);
  protected readonly howIsReason = computed(() => {
    const f = this.fill();
    return this.mine() && !!f && f.reasons.some((r) => this.how().startsWith(r));
  });
  protected readonly otherReasons = computed(() => {
    const f = this.fill();
    return this.mine() && f ? f.reasons.filter((r) => !this.how().startsWith(r)) : [];
  });
  protected readonly howCls = computed(() => cx("flex items-center gap-1.5 text-xs", this.howIsReason() ? "font-medium text-warn" : "text-fg-3"));
  protected readonly hl = computed(() => {
    const c = this.cur();
    return c?.s.text ? splitHighlight(c.s.text, c.printed) : null;
  });
  protected readonly cropKey = computed(() => {
    const c = this.cur();
    return c ? `${c.s.file}:${c.s.page}:${this.pickIdx()}` : "";
  });
  protected readonly heading = computed(() => {
    const c = this.cur();
    if (!c) return "";
    return this.inForm(c.value) ? "The value in the form" : c.alt ? "Another value the documents print" : "The value the documents agree on";
  });

  constructor() {
    // open on the reading that is in the form now (after "Use this" that is the other document's), only when another
    // field's source opens
    effect(() => {
      const k = this.k();
      if (!k) return;
      untracked(() => {
        const i = this.options().findIndex((o) => this.inForm(o.value));
        this.pick.set(i < 0 ? 0 : i);
      });
    });
  }

  protected inForm(v: string) {
    const k = this.k();
    return !!k && sameValue(k, this.af().formValue(k), v);
  }
  protected short(s: FillSource) {
    return docShort(s);
  }
  protected chipCls(i: number, alt: boolean) {
    return cx(
      "press inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium ring-1 ring-inset transition-colors",
      i === this.pickIdx() ? "bg-accent-soft text-accent ring-accent/30" : "bg-surface text-fg-2 ring-line hover:bg-surface-2",
      alt && "italic",
    );
  }
  protected use(v: string) {
    const k = this.k();
    if (!k) return;
    this.af().choose(k, v);
    this.af().closeSource();
  }
  protected looksRight() {
    const k = this.k();
    if (!k) return;
    this.af().confirm(k);
    this.af().closeSource();
  }
}

/* ---------- Create Claim with values still to check: asked once ---------- */

/** Create Claim with values still to check: asked once.
 * <ui-check-confirm [fields]="list" [draft]="false" (go)="…" (create)="…" (close)="…" /> */
@Component({
  selector: "ui-check-confirm",
  imports: [Modal, Button, Slot, LucideTriangleExclamationPoint],
  host: { class: "hidden" },
  template: `
    <ui-modal [open]="!!fields()" (close)="close.emit()" [title]="title()" width="max-w-md">
      <svg slot="icon" lucideTriangleExclamationPoint class="size-4 text-warn"></svg>
      <p class="text-sm text-fg-2">{{ lead() }}</p>
      <ul class="mt-3 flex flex-wrap gap-1.5">
        @for (f of fields(); track f.key) {
          <li class="inline-flex h-6 items-center rounded-md bg-warn-soft px-2 text-xs font-medium text-warn">{{ f.label }}</li>
        }
      </ul>
      <ng-container slot="footer">
        <button uiButton variant="secondary" (click)="go.emit()">Go to the first</button>
        <button uiButton (click)="create.emit()">{{ draft() ? "Save draft anyway" : "Create anyway" }}</button>
      </ng-container>
    </ui-modal>
  `,
})
export class CheckConfirm {
  readonly fields = input.required<{ key: string; label: string }[] | null>();
  readonly draft = input.required<boolean>();
  readonly go = output<void>();
  readonly create = output<void>();
  readonly close = output<void>();
  private readonly n = computed(() => this.fields()?.length ?? 0);
  protected readonly title = computed(() => `${this.n()} field${this.n() === 1 ? "" : "s"} still to check`);
  protected readonly lead = computed(() =>
    this.n() === 1
      ? "The reader was unsure of this value. It is saved with your choice and its source."
      : "The reader was unsure of these values. Each one is saved with your choice and its source.",
  );
}

/** The reading's status for the upload card's header: <ui-reading-pill [af]="af" /> (nothing when not reading). */
@Component({
  selector: "ui-reading-pill",
  imports: [LucideLoaderCircle],
  host: { class: "contents" },
  template: `
    @if (af().reading) {
      <span class="inline-flex h-[22px] items-center gap-1.5 rounded-md bg-accent-soft px-2 text-[11.5px] font-medium text-accent">
        <svg lucideLoaderCircle class="size-3 animate-spin" aria-hidden="true"></svg>
        {{ af().scanning && af().view?.status === "done" ? "Checking the scan" : "Reading" }}
      </span>
    }
  `,
})
export class ReadingPill {
  readonly af = input.required<AutoFill>();
}
