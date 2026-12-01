/**
 * Create New Claim auto-fill (backend: services/prefill.py). The documents dropped on the form are read before the
 * claim exists and fill its empty fields. Each filled field carries a source tag (the document and page the value is
 * printed on), and a value the reader is unsure of is marked Check with its reasons. Nothing is created until Create
 * Claim, which files the staged documents and stores every reading with what the person did with it.
 *
 * Ownership: a field the documents filled is the machine's until the person edits it; a value typed before (or after)
 * the reading is never overwritten. When the prefill endpoints are missing (an older server), every file simply
 * uploads with the claim, as before.
 */
import {
  cloneElement,
  isValidElement,
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type ReactElement,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, FileSearch, LoaderCircle, TriangleAlert } from "lucide-react";
import { api, ApiError } from "../api";
import { EvidenceCrop } from "./EvidenceCrop";
import { Button, cx, Modal, toast } from "./ui";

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

const clip = (s: string, n = 28) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

function howText(s: FillSource): string {
  if (s.origin === "inferred") return "Not printed: inferred from the cause of loss";
  if (s.origin === "letterhead") return "From the letterhead, not a labelled field";
  if (s.origin === "model") return "Read by the local model from the scanned page";
  if (s.ocr) return `Read by OCR from a scanned page${s.conf != null && s.conf < 0.995 ? ` (${Math.round(s.conf * 100)}% sure)` : ""}`;
  return "Read from the PDF's text layer";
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

let seq = 0;

export function useAutoFill({
  form,
  apply,
  defaults,
  keys,
}: {
  form: Record<string, string>;
  /** write machine values into the form (never called for a field the person owns) */
  apply: (patch: Record<string, string>) => void;
  /** the form's untouched values: a field still at its default counts as empty */
  defaults: Record<string, string>;
  /** the fields the documents may fill, in form order */
  keys: readonly string[];
}) {
  const qc = useQueryClient();
  const [token, setToken] = useState<string | null>(null);
  const [items, setItems] = useState<StagedItem[]>([]);
  const [meta, setMeta] = useState<Record<string, Meta>>({});
  const [unavailable, setUnavailable] = useState(false);
  const [openKey, setOpenKey] = useState<string | null>(null);
  // refs are the truth for the async paths (staging, Create Claim); state is for rendering
  const tokenRef = useRef<string | null>(null);
  const metaRef = useRef<Record<string, Meta>>({});
  const itemsRef = useRef<StagedItem[]>([]);
  const offRef = useRef(false);
  const removed = useRef(new Set<string>());
  const chain = useRef<Promise<unknown>>(Promise.resolve());
  const formRef = useRef(form);
  useEffect(() => {
    formRef.current = form;
  });

  const putMeta = useCallback((fn: (m: Record<string, Meta>) => Record<string, Meta>) => {
    const next = fn(metaRef.current);
    metaRef.current = next;
    setMeta(next);
  }, []);
  const putItems = useCallback((fn: (x: StagedItem[]) => StagedItem[]) => {
    const next = fn(itemsRef.current);
    itemsRef.current = next;
    setItems(next);
  }, []);
  const putToken = useCallback((t: string | null) => {
    tokenRef.current = t;
    setToken(t);
  }, []);

  const q = useQuery({
    queryKey: ["prefill", token],
    queryFn: () => api.get<PrefillView>(`/api/intake/prefill/${token}`),
    enabled: !!token,
    staleTime: Infinity,
    gcTime: 60_000,
    retry: false,
    refetchOnWindowFocus: false,
    refetchInterval: (query) => (busy(query.state.data) ? 800 : false),
  });
  const view = token ? q.data : undefined;

  // fill the empty fields from each new reading; follow the machine's own values when the files change
  useEffect(() => {
    if (!view) return;
    const f = formRef.current;
    const m: Record<string, Meta> = { ...metaRef.current };
    const patch: Record<string, string> = {};
    const now = Date.now();
    let i = 0;
    for (const k of keys) {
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
    if (Object.keys(patch).length) apply(patch);
    putMeta(() => m);
    // `view` is the only trigger: the form and meta are read from refs, so typing never re-runs the fill
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view]);

  const clearFilled = useCallback(() => {
    const patch: Record<string, string> = {};
    putMeta((m) => {
      const next: Record<string, Meta> = {};
      for (const [k, v] of Object.entries(m)) {
        if (v.own === "filled") patch[k] = defaults[k] ?? "";
        else if (v.own === "typed") next[k] = { own: "typed" };
      }
      return next;
    });
    if (Object.keys(patch).length) apply(patch);
  }, [apply, defaults, putMeta]);

  const dropSession = useCallback(() => {
    const tok = tokenRef.current;
    if (tok) void api.del(`/api/intake/prefill/${tok}`).catch(() => {});
    putToken(null);
  }, [putToken]);

  const expire = useCallback(() => {
    putToken(null);
    putItems((x) => x.map((it) => (it.state === "staged" ? { ...it, key: null, state: "local" as const } : it)));
    putMeta((m) => Object.fromEntries(Object.entries(m).map(([k, v]) => [k, v.own ? { own: "typed" as const } : {}])));
    toast("The reading expired. The values stay as they are, and the documents upload when you create the claim.", "info");
  }, [putItems, putMeta, putToken]);

  useEffect(() => {
    if (q.error instanceof ApiError && q.error.status === 404 && tokenRef.current) expire();
  }, [q.error, expire]);

  // leaving the page: the staged copies go and a waiting scan is skipped
  useEffect(() => {
    const bye = () => {
      const tok = tokenRef.current;
      if (tok) void fetch(`/api/intake/prefill/${tok}`, { method: "DELETE", credentials: "same-origin", keepalive: true }).catch(() => {});
    };
    window.addEventListener("pagehide", bye);
    return () => {
      window.removeEventListener("pagehide", bye);
      bye();
    };
  }, []);

  /** Stage and read newly dropped files. Files the server can't take stay local and upload with the claim. */
  const stage = useCallback(
    (incoming: File[]) => {
      if (!incoming.length) return;
      const fresh: StagedItem[] = incoming.map((file) => ({
        id: `s${++seq}`,
        file,
        key: null,
        state: offRef.current ? ("local" as const) : ("sending" as const),
      }));
      putItems((x) => [...x, ...fresh]);
      if (offRef.current) return;
      const ids = new Set(fresh.map((x) => x.id));
      const send = (tok: string | null) =>
        api.upload<PrefillView>(tok ? `/api/intake/prefill/${tok}/files` : "/api/intake/prefill", fresh.map((x) => x.file));
      const run = async () => {
        let v: PrefillView;
        try {
          try {
            v = await send(tokenRef.current);
          } catch (e) {
            if (!(tokenRef.current && e instanceof ApiError && e.status === 404)) throw e;
            expire(); // the reading expired: a new one for these files
            v = await send(null);
          }
        } catch (e) {
          const off = e instanceof ApiError && (e.status === 404 || e.status === 405) && !tokenRef.current;
          if (off) {
            offRef.current = true;
            setUnavailable(true);
          }
          const note = off ? undefined : e instanceof Error ? e.message : "It could not be read here";
          putItems((x) => x.map((it) => (ids.has(it.id) ? { ...it, state: "local" as const, note } : it)));
          return;
        }
        const newKeys = v.files.slice(-fresh.length).map((f) => f.key);
        qc.setQueryData(["prefill", v.token], v);
        putToken(v.token);
        putItems((x) =>
          x.map((it) => {
            const i = fresh.findIndex((y) => y.id === it.id);
            return i < 0 ? it : { ...it, key: newKeys[i] ?? null, state: newKeys[i] ? ("staged" as const) : ("local" as const) };
          }),
        );
        // removed while they were on the way: the server lets them go too
        for (const [i, it] of fresh.entries()) {
          if (removed.current.has(it.id) && newKeys[i]) {
            try {
              qc.setQueryData(["prefill", v.token], await api.del<PrefillView>(`/api/intake/prefill/${v.token}/files/${newKeys[i]}`));
            } catch {
              /* nothing is held for an expired reading */
            }
          }
        }
      };
      chain.current = chain.current.then(run, run);
    },
    [expire, putItems, putToken, qc],
  );

  const remove = useCallback(
    (id: string) => {
      const it = itemsRef.current.find((x) => x.id === id);
      removed.current.add(id);
      putItems((x) => x.filter((y) => y.id !== id));
      if (!itemsRef.current.length) {
        // the last file: the reading goes, and so do the values it filled
        chain.current = chain.current.then(() => {
          if (itemsRef.current.length) return;
          dropSession();
          clearFilled();
        });
        return;
      }
      const tok = tokenRef.current;
      if (it?.key && tok) {
        chain.current = chain.current.then(async () => {
          try {
            qc.setQueryData(["prefill", tok], await api.del<PrefillView>(`/api/intake/prefill/${tok}/files/${it.key}`));
          } catch {
            /* nothing is held for an expired reading */
          }
        });
      }
    },
    [clearFilled, dropSession, putItems, qc],
  );

  /** The person typed into a field: from now on it is theirs. */
  const typed = useCallback(
    (k: string, v: string) => {
      const cur = metaRef.current[k] ?? {};
      if (cur.own === "typed" || (cur.own === "filled" && cur.machine === v)) return;
      putMeta((m) => ({ ...m, [k]: { ...cur, own: "typed" } }));
    },
    [putMeta],
  );

  const confirm = (k: string) => putMeta((m) => ({ ...m, [k]: { ...(m[k] ?? {}), confirmed: true } }));
  const choose = (k: string, value: string) => {
    apply({ [k]: value });
    putMeta((m) => ({ ...m, [k]: { ...(m[k] ?? {}), own: "typed", chose: true } }));
  };
  const open = (k: string) => {
    putMeta((m) => ({ ...m, [k]: { ...(m[k] ?? {}), opened: true } }));
    setOpenKey(k);
  };

  const info = (k: string): FieldInfo => {
    const fill = view?.fields[k];
    const m = meta[k] ?? {};
    if (!fill) return { state: null };
    let state: FieldState;
    if (m.own === "filled") state = fill.status === "check" && !m.confirmed ? "check" : fill.status === "check" ? "checked" : "filled";
    else if (m.chose) state = "chosen";
    else if (m.filled) state = "edited";
    else state = sameValue(k, form[k] ?? "", fill.value) ? "agrees" : "differs";
    return { fill, state, at: m.at };
  };

  /** Fields still marked Check: the machine's value, not confirmed, not edited. */
  const toCheck = () =>
    keys.filter((k) => view?.fields[k]?.status === "check" && meta[k]?.own === "filled" && !meta[k]?.confirmed);

  const count = (ks: readonly string[]) => {
    const filled = ks.filter((k) => view?.fields[k] && meta[k]?.own === "filled").length;
    const check = toCheck().filter((k) => ks.includes(k)).length;
    return { filled, check };
  };

  /** Mark the fields the person chose to create with while they were still marked Check. */
  const markAsked = (ks: string[]) => putMeta((m) => ({ ...m, ...Object.fromEntries(ks.map((k) => [k, { ...(m[k] ?? {}), asked: true }])) }));

  /** For Create Claim: the reading's token and what the person did with each value. */
  const payload = () => {
    const tok = tokenRef.current;
    if (!tok) return null;
    const fields: Record<string, { filled: boolean; opened: boolean; confirmed: boolean; asked: boolean }> = {};
    for (const k of keys) {
      const x = metaRef.current[k];
      if (x && (x.filled || x.opened || x.confirmed || x.asked))
        fields[k] = { filled: !!x.filled, opened: !!x.opened, confirmed: !!x.confirmed, asked: !!x.asked };
    }
    return { token: tok, fields };
  };

  /** After Create Claim: the files still to upload (local ones, and staged ones the server did not file). */
  const leftToUpload = (r: PrefillFiled | undefined, sentToken: boolean): File[] => {
    const all = itemsRef.current;
    const local = all.filter((x) => x.state !== "staged");
    if (!sentToken) return all.map((x) => x.file);
    if (!r || r.missing) return all.map((x) => x.file); // the reading had expired: nothing was filed
    const notStaged = new Set(r.not_staged ?? []);
    return [...local, ...all.filter((x) => x.state === "staged" && x.key && notStaged.has(x.key))].map((x) => x.file);
  };

  /** The claim exists: the server has dropped the staged copies, so leaving the page deletes nothing. The last reading
   * stays on screen (under the "Done" steps) until the page moves to the claim. */
  const finish = () => {
    tokenRef.current = null;
  };

  const settle = () => chain.current.then(() => undefined);

  return {
    /** the files as they are now (after an await, `items` from the last render may be stale) */
    snapshot: () => itemsRef.current,
    /** what the form holds now for a field */
    formValue: (k: string) => form[k] ?? "",
    token,
    view,
    items,
    unavailable,
    reading: items.some((x) => x.state === "sending") || busy(view),
    scanning: scanBusy(view),
    notes: view?.notes ?? [],
    openKey,
    closeSource: () => setOpenKey(null),
    stage,
    remove,
    typed,
    confirm,
    choose,
    open,
    info,
    toCheck,
    count,
    markAsked,
    payload,
    leftToUpload,
    finish,
    settle,
  };
}

export type AutoFill = ReturnType<typeof useAutoFill>;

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

/** Where a filled value is printed: "Notice · p.1 +1". A tap opens the page with the value boxed. */
export function SourceTag({ fill, onOpen }: { fill: Fill; onOpen: () => void }) {
  const head = fill.sources[0];
  const more = Math.max(0, fill.agree - 1);
  if (!head) return null;
  return (
    <button
      type="button"
      onClick={onOpen}
      title={more ? `Show where this is printed (${fill.agree} documents agree)` : "Show where this is printed"}
      className={cx(TAG, "anim-pop")}
    >
      <FileSearch className="size-3.5 text-fg-3 transition-colors group-hover/proof:text-accent" aria-hidden />
      <span className="sr-only">Source: </span>
      <span>{docShort(head)}</span>
      {head.page != null && (
        <>
          <span aria-hidden className="text-fg-3">
            ·
          </span>
          <span className="font-mono text-[11px] tracking-[-0.01em] text-accent">p.{head.page}</span>
        </>
      )}
      {more > 0 && (
        <span className="text-fg-3">
          +{more}
          <span className="sr-only"> more</span>
        </span>
      )}
    </button>
  );
}

const MARK: Partial<Record<FieldState, ReactNode>> = {
  check: (
    <span className="inline-flex h-5 items-center gap-1 rounded-md bg-warn-soft px-1.5 text-[11.5px] font-medium text-warn">
      <TriangleAlert className="size-3" aria-hidden />
      Check
    </span>
  ),
  checked: (
    <span className="anim-pop inline-flex h-5 items-center gap-1 rounded-md bg-ok-soft px-1.5 text-[11.5px] font-medium text-ok">
      <Check className="size-3" aria-hidden />
      Checked
    </span>
  ),
  edited: <span className="text-[11.5px] font-normal text-fg-3">Edited</span>,
  chosen: <span className="text-[11.5px] font-normal text-fg-3">Your choice</span>,
};

type ControlProps = { id?: string; className?: string; "aria-describedby"?: string; "aria-required"?: boolean };

/**
 * A form field the documents may fill: the label with its state (Check, Checked, Edited) and the source tag, the
 * control, its error or hint, and for a Check value the reasons with "Use this" and "Looks right".
 */
export function FillField({
  name,
  af,
  label,
  required,
  error,
  hint,
  className,
  children,
}: {
  name: string;
  af: AutoFill;
  label: ReactNode;
  required?: boolean;
  error?: string | null;
  hint?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  const info = af.info(name);
  const auto = useId();
  const child = isValidElement(children) ? (children as ReactElement<ControlProps>) : null;
  const id = child?.props.id ?? auto;
  const msgId = `${id}-msg`;
  const chkId = `${id}-chk`;
  const [hot, setHot] = useState(false);
  useEffect(() => {
    if (!info.at) return;
    const d = Math.max(0, info.at - Date.now());
    const a = window.setTimeout(() => setHot(true), d);
    const b = window.setTimeout(() => setHot(false), d + 1100);
    return () => {
      window.clearTimeout(a);
      window.clearTimeout(b);
    };
  }, [info.at]);
  const check = info.state === "check";
  const describedBy = [error || hint ? msgId : null, check ? chkId : null].filter(Boolean).join(" ") || undefined;
  const control = child
    ? cloneElement(child, {
        id,
        "aria-describedby": describedBy,
        "aria-required": required || undefined,
        className: cx(child.props.className, hot ? "ring-accent/70" : check && "ring-warn/70"),
      })
    : children;
  const fill = info.fill;
  return (
    <div className={cx("block", className)}>
      <div className="mb-1.5 flex min-h-[22px] items-center justify-between gap-2">
        <label htmlFor={id} className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-[13px] font-medium text-fg-2">
          <span>
            {label} {required && <span aria-hidden className="text-danger">*</span>}
          </span>
          {info.state && MARK[info.state]}
        </label>
        {fill && <SourceTag fill={fill} onOpen={() => af.open(name)} />}
      </div>
      {control}
      {error ? (
        <span id={msgId} className="mt-1 block text-xs text-danger">
          {error}
        </span>
      ) : hint ? (
        <span id={msgId} className="mt-1 block text-xs text-fg-3">
          {hint}
        </span>
      ) : null}
      {check && fill && <CheckNote id={chkId} fill={fill} onUse={(v) => af.choose(name, v)} onOk={() => af.confirm(name)} />}
      {info.state === "differs" && fill && (
        <p className="anim-fade mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs text-fg-3">
          The documents print <span className="font-medium text-fg-2">{clip(fill.value, 48)}</span>
          <button type="button" onClick={() => af.choose(name, fill.value)} className="font-medium text-accent hover:underline">
            Use this
          </button>
        </p>
      )}
    </div>
  );
}

function CheckNote({ id, fill, onUse, onOk }: { id: string; fill: Fill; onUse: (v: string) => void; onOk: () => void }) {
  const alts = fill.alternatives.slice(0, 2);
  if (!alts.length && fill.reasons.length === 1) {
    // one reason and nothing to choose between: a single line, so the fields of a scanned page don't stack amber boxes
    return (
      <div id={id} className="anim-fade mt-1.5 flex items-center justify-between gap-2 text-xs leading-snug text-warn">
        <span className="flex min-w-0 items-center gap-1.5">
          <TriangleAlert className="size-3.5 shrink-0" aria-hidden />
          {fill.reasons[0]}
        </span>
        <Button size="sm" variant="secondary" onClick={onOk} className="relative shrink-0 before:absolute before:inset-x-0 before:-inset-y-1.5 before:content-['']">
          <Check className="size-3.5" /> Looks right
        </Button>
      </div>
    );
  }
  return (
    <div id={id} className="anim-fade mt-2 rounded-lg bg-warn-soft px-3 py-2.5 text-[13px] leading-snug text-warn">
      <p>{fill.reasons.join(" · ")}</p>
      {alts.map((a) => (
        <p key={a.value} className="mt-1 text-xs">
          {docShort(a.sources[0] ?? {})}
          {a.sources[0]?.page != null && <span className="font-mono"> p.{a.sources[0].page}</span>} prints “{a.printed ?? a.value}”
          {a.model && " (the local model's reading)"}
        </p>
      ))}
      <div className="mt-2 flex flex-wrap gap-2">
        {alts.map((a) => (
          <Button key={a.value} size="sm" variant="secondary" onClick={() => onUse(a.value)} title={`Use ${a.value}`}>
            Use “{clip(a.value)}”
          </Button>
        ))}
        <Button size="sm" variant="secondary" onClick={onOk}>
          <Check className="size-3.5" /> Looks right
        </Button>
      </div>
    </div>
  );
}

/* ---------- the source view ---------- */

function Highlight({ text, find }: { text: string; find: string | null }) {
  const i = find ? text.toLowerCase().indexOf(find.toLowerCase()) : -1;
  if (!find || i < 0) return <>{text}</>;
  return (
    <>
      {text.slice(0, i)}
      <mark className="rounded bg-accent-soft px-0.5 text-accent">{text.slice(i, i + find.length)}</mark>
      {text.slice(i + find.length)}
    </>
  );
}

/** The page a filled value was read from, the value boxed, the printed line and how it was read. */
export function SourceView({ af }: { af: AutoFill }) {
  const k = af.openKey;
  const fill = k ? af.view?.fields[k] : undefined;
  const [pick, setPick] = useState(0);
  const options = fill
    ? [
        ...fill.sources.map((s) => ({ s, value: fill.value, printed: s.printed ?? fill.printed, alt: false })),
        ...fill.alternatives.flatMap((a) => a.sources.map((s) => ({ s, value: a.value, printed: s.printed ?? a.printed, alt: true }))),
      ]
    : [];
  const inForm = (v: string) => !!k && sameValue(k, af.formValue(k), v);
  // open on the reading that is in the form now (after "Use this" that is the other document's)
  useEffect(() => {
    if (!k) return;
    const i = options.findIndex((o) => inForm(o.value));
    setPick(i < 0 ? 0 : i);
    // only when another field's source opens
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [k]);
  const cur = options[Math.min(pick, Math.max(0, options.length - 1))];
  const info = k ? af.info(k) : null;
  const check = info?.state === "check";
  const close = af.closeSource;
  const how = cur ? howText(cur.s) : "";
  const mine = check && !!cur && !cur.alt;
  const howIsReason = mine && !!fill && fill.reasons.some((r) => how.startsWith(r));
  const otherReasons = mine && fill ? fill.reasons.filter((r) => !how.startsWith(r)) : [];
  return (
    <Modal
      open={!!fill}
      onClose={close}
      icon={<FileSearch className="size-4" />}
      title={fill ? `${fill.label}: where it is printed` : ""}
      width="max-w-xl"
      footer={
        fill && k ? (
          <>
            {cur && !inForm(cur.value) && (
              <Button
                variant="secondary"
                onClick={() => {
                  af.choose(k, cur.value);
                  close();
                }}
              >
                Use “{clip(cur.value, 22)}”
              </Button>
            )}
            {check ? (
              <Button
                onClick={() => {
                  af.confirm(k);
                  close();
                }}
              >
                <Check className="size-4" /> Looks right
              </Button>
            ) : (
              <Button onClick={close}>Close</Button>
            )}
          </>
        ) : undefined
      }
    >
      {fill && cur && af.token && (
        <div className="space-y-4">
          <div>
            <div className="text-xs text-fg-3">
              {inForm(cur.value) ? "The value in the form" : cur.alt ? "Another value the documents print" : "The value the documents agree on"}
            </div>
            <div className="mt-0.5 text-[15px] font-semibold break-words text-fg">{cur.value}</div>
          </div>
          {options.length > 1 && (
            <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Documents">
              {options.map((o, i) => (
                <button
                  key={`${o.s.file}:${o.s.page}:${i}`}
                  type="button"
                  role="radio"
                  aria-checked={i === pick}
                  onClick={() => setPick(i)}
                  className={cx(
                    "press inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-medium ring-1 ring-inset transition-colors",
                    i === pick ? "bg-accent-soft text-accent ring-accent/30" : "bg-surface text-fg-2 ring-line hover:bg-surface-2",
                    o.alt && "italic",
                  )}
                >
                  {docShort(o.s)} <span className="font-mono">p.{o.s.page}</span>
                  {o.alt && <span className="not-italic text-warn">· differs</span>}
                </button>
              ))}
            </div>
          )}
          {cur.s.text && (
            <div>
              <div className="mb-1 text-xs text-fg-3">
                Printed in {cur.s.name}, page {cur.s.page}
              </div>
              <div className="rounded-lg bg-surface-2 px-3 py-2 font-mono text-[12.5px] leading-relaxed whitespace-pre-wrap text-fg ring-1 ring-line">
                <Highlight text={cur.s.text} find={cur.printed} />
              </div>
            </div>
          )}
          {cur.s.page != null && (
            <EvidenceCrop
              key={`${cur.s.file}:${cur.s.page}:${pick}`}
              src={`/api/intake/prefill/${af.token}/pages/${cur.s.file}/${cur.s.page}`}
              box={cur.s.value_box ?? cur.s.bbox}
              region={cur.s.bbox}
              alt={`${cur.s.name}, page ${cur.s.page}`}
              label={`Page ${cur.s.page}`}
              pad={0.3}
            />
          )}
          {/* how it was read; when that is itself why it needs a check, it says so once, in amber */}
          <p className={cx("flex items-center gap-1.5 text-xs", howIsReason ? "font-medium text-warn" : "text-fg-3")}>
            {howIsReason && <TriangleAlert className="size-3.5 shrink-0" aria-hidden />}
            {how}
          </p>
          {otherReasons.length > 0 && (
            <ul className="space-y-1 rounded-lg bg-warn-soft px-3 py-2 text-[13px] text-warn">
              {otherReasons.map((r) => (
                <li key={r} className="flex gap-1.5">
                  <TriangleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                  {r}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Modal>
  );
}

/* ---------- Create Claim with values still to check: asked once ---------- */

export function CheckConfirm({
  fields,
  draft,
  onGo,
  onCreate,
  onClose,
}: {
  fields: { key: string; label: string }[] | null;
  draft: boolean;
  onGo: () => void;
  onCreate: () => void;
  onClose: () => void;
}) {
  const n = fields?.length ?? 0;
  return (
    <Modal
      open={!!fields}
      onClose={onClose}
      icon={<TriangleAlert className="size-4 text-warn" />}
      title={`${n} field${n === 1 ? "" : "s"} still to check`}
      width="max-w-md"
      footer={
        <>
          <Button variant="secondary" onClick={onGo}>
            Go to the first
          </Button>
          <Button onClick={onCreate}>{draft ? "Save draft anyway" : "Create anyway"}</Button>
        </>
      }
    >
      <p className="text-sm text-fg-2">
        {n === 1
          ? "The reader was unsure of this value. It is saved with your choice and its source."
          : "The reader was unsure of these values. Each one is saved with your choice and its source."}
      </p>
      <ul className="mt-3 flex flex-wrap gap-1.5">
        {fields?.map((f) => (
          <li key={f.key} className="inline-flex h-6 items-center rounded-md bg-warn-soft px-2 text-xs font-medium text-warn">
            {f.label}
          </li>
        ))}
      </ul>
    </Modal>
  );
}

/** The reading's status for the upload card's header. */
export function ReadingPill({ af }: { af: AutoFill }) {
  if (!af.reading) return null;
  return (
    <span className="inline-flex h-[22px] items-center gap-1.5 rounded-md bg-accent-soft px-2 text-[11.5px] font-medium text-accent">
      <LoaderCircle className="size-3 animate-spin" aria-hidden />
      {af.scanning && af.view?.status === "done" ? "Checking the scan" : "Reading"}
    </span>
  );
}
