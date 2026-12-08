import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Camera,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleCheck,
  CircleDashed,
  ExternalLink,
  Eye,
  EyeOff,
  MapPin,
  Pencil,
  RotateCcw,
  TriangleExclamationPoint as TriangleAlert,
  ScanSearch,
  ZoomOut,
} from "lucide-react";
import type { Observation, PhotoCheckT, PhotoCtxT, PhotoGroup, PhotoT } from "../types";
import { titleCase } from "../format";
import { useDismissBox, usePhotoEvidence, useReview } from "../hooks";
import { isActive, useJobs } from "./jobs";
import { isTyping, prefersReducedMotion, useHotkey, vars } from "./motion";
import { boxStyle, ProofChip, useEvidence } from "./Evidence";
import { PhotoClaims } from "./PhotoClaims";
import { PhotoContextRows } from "../modules/photos/PhotoContext";
import { UnreadableNote, useUnreadable } from "../modules/photos/unreadable";
import { Button, cx, Disclosure, Empty, KV, Notice, Pill, ReasonModal, Spinner, Verdict } from "./ui";

/* ---------- what a photo shows, as the rules see it ---------- */

export const SEV_COLOR: Record<string, string> = { minor: "#d4a017", moderate: "#e8862a", severe: "#d64533" };
export const sevColor = (s: string | null | undefined) => SEV_COLOR[s ?? ""] ?? "#8891a1";
const SEV_RANK: Record<string, number> = { severe: 3, moderate: 2, minor: 1 };

/** The boxes that count, as services/photos.kept has it: none on a photo a reviewer said shows no damage; a box the
 * close-up check could not confirm only once a reviewer accepted the photo; never a box a reviewer set aside. */
export function countedBoxes(p: PhotoT): [number, Observation][] {
  if (p.review_status === "rejected" || p.review_status === "superseded") return [];
  const accepted = p.review_status === "accepted" || p.review_status === "corrected";
  const gone = new Set(p.dismissed ?? []);
  return (p.analysis?.observations ?? [])
    .map((o, i) => [i, o] as [number, Observation])
    .filter(([i, o]) => !gone.has(i) && (o.check !== "unsure" || accepted));
}

/** The worst severity among the boxes that count. */
export function worstSeverity(p: PhotoT): string | null {
  let w: string | null = null;
  for (const [, o] of countedBoxes(p)) if ((SEV_RANK[o.severity] ?? 0) > (SEV_RANK[w ?? ""] ?? 0)) w = o.severity;
  return w;
}

export type ShownGroup = PhotoGroup | "reading" | "failed";

/** Where a photo sits on the Photos page now: the AI's group (photo-v5, derived by the API for photo-v3), then what a
 * person decided. "No damage here" moves a photo to context; "Looks right" on a photo that needed a look moves it to
 * damage when it has areas that count; a damage photo whose areas were all set aside is context. */
export function shownGroup(p: PhotoT): ShownGroup {
  if (!p.analysis) return p.status === "failed" ? "failed" : "reading";
  if (p.review_status === "rejected") return "context";
  const g: PhotoGroup = p.group ?? (p.analysis.observations.length ? "damage" : "context");
  const counted = countedBoxes(p).length;
  if (g === "look" && (p.review_status === "accepted" || p.review_status === "corrected")) return counted ? "damage" : "context";
  if (g === "damage" && !counted) return "context";
  return g;
}

export const SIGNAL_TITLE: Record<string, string> = {
  no_metadata: "No capture metadata",
  captured_before_loss: "Captured before the date of loss",
  edited: "Saved by editing software",
  gps_far: "Taken far from the property",
  near_duplicate: "Very similar to another photo",
  blurry: "Blurry image",
  too_dark: "Underexposed image",
};

const STEP: Record<string, string> = {
  quick_look: "Quick look",
  full_read: "Full read",
  close_up: "Close-up check",
  second_opinion: "Second opinion",
  copy: "Copy of a photo already read",
};

/** EXIF times are local camera time: show them as written, without a timezone shift. */
const exifTime = (v: string) => v.replace("T", " ").slice(0, 16);
const sentence = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);
/** A long file name, shortened in the middle so its start and extension stay readable. */
const shortName = (n: string) => (n.length > 30 ? `${n.slice(0, 20)}…${n.slice(-8)}` : n);

/** The verdict sentence without the group word the pill already says ("Visible damage: …", "Needs a look: …"). */
function verdictBody(v: string): string {
  const m = /^(visible damage|needs a look):\s*/i.exec(v);
  return m ? sentence(v.slice(m[0].length)) : v;
}

const boxWords = (o: Observation): string | null =>
  o.check === "unsure" ? "Not confirmed close up" : o.checked_by === "second" ? "Confirmed by a second model" : o.check === "kept" ? "Confirmed close up" : null;

/* ---------- one image that holds several photos (photo-v5's collage split) ---------- */

type PanelView = { k: number; rect: number[]; name: string; group: PhotoGroup | null };

/** The photos of an image the split read one by one, in reading order; [] for a single photo. A reading stored before
 * the split kept its list has each box's panel only, so the list is rebuilt from the boxes (a photo without boxes is
 * then missing from it). */
function panelsOf(a: PhotoT["analysis"]): PanelView[] {
  if (!a) return [];
  if (a.panels && a.panels.length > 1) return a.panels.map((p, i) => ({ k: i + 1, rect: p.rect, name: sentence(p.name), group: p.group }));
  const seen = new Map<number, number[]>();
  for (const o of [...a.observations, ...(a.withheld ?? [])]) if (o.panel && o.panel_rect?.length === 4 && !seen.has(o.panel)) seen.set(o.panel, o.panel_rect);
  if (seen.size < 2) return [];
  return [...seen].sort((x, y) => x[0] - y[0]).map(([k, rect]) => ({ k, rect, name: `Photo ${k}`, group: null }));
}

type Seam = { at: number; from: number; to: number };

/** Where one photo meets the next: one line down the middle of each gutter (the inner edges of the panels, grouped
 * when they lie within 4 % of each other), in 0-1 image coordinates. v: vertical lines at x = at; h: horizontal. */
function seamsOf(panels: PanelView[]): { v: Seam[]; h: Seam[] } {
  const v: Seam[] = [];
  const h: Seam[] = [];
  for (const { rect } of panels) {
    const [x0, y0, x1, y1] = rect;
    if (x0 > 0.02) v.push({ at: x0, from: y0, to: y1 });
    if (x1 < 0.98) v.push({ at: x1, from: y0, to: y1 });
    if (y0 > 0.02) h.push({ at: y0, from: x0, to: x1 });
    if (y1 < 0.98) h.push({ at: y1, from: x0, to: x1 });
  }
  const join = (edges: Seam[]) => {
    const out: Seam[] = [];
    let run: Seam[] = [];
    const flush = () => {
      if (run.length) out.push({ at: run.reduce((t, e) => t + e.at, 0) / run.length, from: Math.min(...run.map((e) => e.from)), to: Math.max(...run.map((e) => e.to)) });
      run = [];
    };
    for (const e of edges.sort((x, y) => x.at - y.at)) {
      if (run.length && e.at - run[run.length - 1].at > 0.04) flush();
      run.push(e);
    }
    flush();
    return out;
  };
  return { v: join(v), h: join(h) };
}

let pen: CanvasRenderingContext2D | null = null;
/** The width of a tag's text at 11.5px in the page's font (a canvas measure: no layout pass). */
function tagWidth(text: string, weight = 400): number {
  pen ??= document.createElement("canvas").getContext("2d");
  if (!pen) return text.length * 6.6;
  pen.font = `${weight} 11.5px ${getComputedStyle(document.body).fontFamily}`;
  return pen.measureText(text).width;
}

/** A photo of a collage, in a few words for its tag and its heading: "2 areas", "no damage seen". */
function panelWords(n: number, group: PhotoGroup | null): string {
  if (n) return `${n} area${n === 1 ? "" : "s"}`;
  return group === "look" ? "needs a look" : "no damage seen";
}

/* ---------- small parts ---------- */

/** The AI's answer for a photo, in the page's three words. */
export function GroupVerdict({ p, className }: { p: PhotoT; className?: string }) {
  const g = p.group ?? (p.analysis ? (p.analysis.observations.length ? "damage" : "context") : null);
  if (!g) return null;
  if (g === "damage") {
    const sev = worstSeverity(p) ?? p.severity;
    return (
      <Verdict tone="neutral" className={className} icon={<span className="block size-2 rounded-full" style={{ background: sevColor(sev) }} />}>
        Damage{sev ? ` · ${sev}` : ""}
      </Verdict>
    );
  }
  if (g === "look")
    return (
      <Verdict tone="warn" className={className}>
        Needs a look
      </Verdict>
    );
  return (
    <Verdict tone="neutral" className={className}>
      No damage
    </Verdict>
  );
}

/** What a person decided about the photo (the AI's answer stays next to it). */
function DecisionPill({ p }: { p: PhotoT }) {
  const s = p.review_status ?? "unreviewed";
  if (s === "accepted")
    return (
      <Pill tone="green">
        <Check className="size-3" aria-hidden /> Looks right
      </Pill>
    );
  if (s === "rejected") return <Pill tone="slate">No damage, per reviewer</Pill>;
  if (s === "corrected") return <Pill tone="blue">Edited</Pill>;
  if (p.needs_review)
    return (
      <Pill tone="amber" dot>
        Needs review
      </Pill>
    );
  return null;
}

function AreaBadge({ n, sev, unsure, off }: { n: number; sev: string; unsure?: boolean; off?: boolean }) {
  const col = off ? "#8891a1" : sevColor(sev);
  return (
    <span
      aria-hidden
      className="grid size-[22px] shrink-0 place-items-center rounded-full text-[11px] font-semibold tabular-nums"
      style={unsure || off ? { boxShadow: `inset 0 0 0 1.5px ${col}`, color: col } : { background: col, color: "#fff" }}
    >
      {n}
    </span>
  );
}

function StageButton({ title, onClick, disabled, children, on }: { title: string; onClick: () => void; disabled?: boolean; children: ReactNode; on?: boolean }) {
  return (
    <button type="button" title={title} aria-label={title} aria-pressed={on} disabled={disabled} onClick={onClick} className="stage-btn press grid size-8 place-items-center rounded-lg disabled:opacity-30">
      {children}
    </button>
  );
}

function Steps({ checks }: { checks: PhotoCheckT[] }) {
  if (!checks.length) return null;
  return (
    <ol className="relative space-y-3 before:absolute before:top-2 before:bottom-2 before:left-[3px] before:w-px before:bg-line">
      {checks.map((c, i) => (
        <li key={`${c.step}-${i}`} className="relative grid grid-cols-[7px_minmax(0,1fr)_auto] gap-x-3">
          <span aria-hidden className="mt-[7px] size-[7px] rounded-full bg-surface shadow-[inset_0_0_0_1.5px_var(--t3)]" />
          <div className="min-w-0">
            <div className="text-[13px] font-medium text-fg">{STEP[c.step] ?? sentence(c.step.replace(/_/g, " "))}</div>
            <div className="text-[12.5px] text-fg-2">{sentence(c.answer)}</div>
            {c.model && <div className="mt-0.5 truncate font-mono text-[11px] text-fg-3">{c.model}</div>}
          </div>
          <span className="num pt-0.5 text-[12px] text-fg-3">{c.seconds !== null && c.seconds !== undefined ? `${c.seconds < 0.1 ? "<0.1" : c.seconds.toFixed(1)} s` : ""}</span>
        </li>
      ))}
    </ol>
  );
}

const sub = "text-[12px] font-semibold text-fg-2";

/* ---------- the viewer ---------- */

export function PhotoViewer({
  claimId,
  photos,
  canReview,
  selected,
  onSelect,
  below,
  contexts,
}: {
  claimId: string;
  /** In page order: the arrows and ← → step through them. */
  photos: PhotoT[];
  canReview: boolean;
  selected?: string | null;
  onSelect?: (id: string) => void;
  /** Shown under the photo (the page's photo groups); on a phone it comes after the panel. */
  below?: ReactNode;
  /** photo-context-v1 (PHOTO_CONTEXT on): per photo, what the AI sees beside what the documents say, shown under the
   *  photo; the panel's statement checks then sit in "How the AI checked". Undefined while it is off. */
  contexts?: Record<string, PhotoCtxT>;
}) {
  const lens = useEvidence();
  const [own, setOwn] = useState<string | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [focus, setFocus] = useState<number | null>(null);
  // the region a text's claim is about, lit while the claim is hovered or focused (PhotoClaims)
  const [lit, setLit] = useState<number[] | null>(null);
  const [showBoxes, setShowBoxes] = useState(true);
  const [editing, setEditing] = useState(false);
  // the folded Details (provenance, marked areas, the model, photo details): kept as set from photo to photo
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [ask, setAsk] = useState<null | "reject" | { n: number }>(null);
  const [ratio, setRatio] = useState(4 / 3);
  const [loaded, setLoaded] = useState("");
  const [size, setSize] = useState({ w: 0, h: 0 });
  const frame = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const jobs = useJobs(claimId);
  const review = useReview(claimId);
  const dismiss = useDismissBox(claimId);
  const ev = usePhotoEvidence(claimId);

  const wanted = selected ?? own;
  const idx = Math.max(0, photos.findIndex((p) => p.document_id === wanted));
  const photo = photos[idx] as PhotoT | undefined;

  // another photo: drop the zoom, the lit claim and edit mode (adjusted while rendering, not in an effect)
  const [seen, setSeen] = useState(photo?.document_id);
  if (photo && photo.document_id !== seen) {
    setSeen(photo.document_id);
    setFocus(null);
    setHover(null);
    setLit(null);
    setEditing(false);
  }

  useEffect(() => {
    const el = frame.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    return () => ro.disconnect();
  }, [photo?.document_id]);

  // picked from the groups below while the photo is scrolled away: bring it back into view
  useEffect(() => {
    const el = stage.current;
    if (!el || !wanted) return;
    const r = el.getBoundingClientRect();
    if (r.bottom < 120 || r.top > window.innerHeight - 120) el.scrollIntoView({ behavior: prefersReducedMotion() ? "auto" : "smooth", block: "start" });
  }, [wanted]);

  const select = (id: string) => {
    setOwn(id);
    onSelect?.(id);
  };
  useHotkey(
    (e) => !e.defaultPrevented && !isTyping(e) && !e.ctrlKey && !e.metaKey && (e.key === "ArrowRight" || e.key === "ArrowLeft"),
    (e) => {
      if (photos.length < 2) return;
      e.preventDefault();
      const n = photos[(idx + (e.key === "ArrowRight" ? 1 : -1) + photos.length) % photos.length];
      select(n.document_id);
    },
  );
  // unreadable-v1 (PHOTO_UNREADABLE): a black-and-white scan or a blank image says why nothing was found on it
  const unreadable = useUnreadable(photo);

  if (!photo) return <Empty icon={<Camera className="size-6" />} title="No photos yet">Upload damage photos on the Documents tab.</Empty>;

  const a = photo.analysis;
  const obs = a?.observations ?? [];
  const gone = new Set(photo.dismissed ?? []);
  const drawn = obs.map((o, i) => [i, o] as [number, Observation]).filter(([i]) => !gone.has(i));
  const running = (jobs.data ?? []).some((j) => isActive(j) && j.document_id === photo.document_id);
  const analyzing = !a && (running || photo.status === "processing" || photo.status === "uploaded");
  const failed = !a && !analyzing && photo.status === "failed";
  const status = photo.review_status ?? "unreviewed";
  const rejected = status === "rejected";
  const group = photo.group ?? (a ? (obs.length ? "damage" : "context") : null);
  const anyUnsure = drawn.some(([, o]) => o.check === "unsure");
  const ctxOn = contexts !== undefined;
  const pcx = contexts?.[photo.document_id] ?? null;

  // Zoom to the focused box: scale about the top-left, then translate so the box centre lands mid-frame.
  const fb = focus !== null ? obs[focus]?.bbox : null;
  let s = 1;
  let tx = 0;
  let ty = 0;
  if (fb) {
    const bw = Math.max(0.03, fb[2] - fb[0]);
    const bh = Math.max(0.03, fb[3] - fb[1]);
    s = Math.min(4, Math.max(1.25, Math.min(0.72 / bw, 0.72 / bh)));
    tx = Math.min(0, Math.max(1 - s, 0.5 - s * ((fb[0] + fb[2]) / 2)));
    ty = Math.min(0, Math.max(1 - s, 0.5 - s * ((fb[1] + fb[3]) / 2)));
  }
  const k = 1 / s;
  const active = hover ?? focus;
  const signals = photo.meta?.signals ?? [];
  const flagged = signals.filter((x) => x.severity === "review");
  const exif = photo.meta?.exif;
  const q = photo.meta?.quality;
  const src = photo.source;
  const withheld = a?.withheld ?? [];
  // a collage read photo by photo: dividers, a tag per photo, the other photos dimmed while a box is active
  const panels = panelsOf(a);
  const multi = panels.length > 1;
  const seams = multi ? seamsOf(panels) : { v: [], h: [] };
  const panelOf = (o: Observation | undefined) => (multi && o?.panel ? panels.find((p) => p.k === o.panel) : undefined);
  const activePanel = active !== null ? panelOf(obs[active]) : undefined;
  const drawnIn = (k: number) => drawn.filter(([, o]) => o.panel === k).length;
  const overlay = showBoxes && multi && loaded === photo.image && size.w > 0;

  const evp = ev.data?.photos.find((x) => x.document_id === photo.document_id || x.copies.some((c) => c.document_id === photo.document_id));
  const notSeen = evp?.counts?.not_supported ?? 0;
  const v5 = ev.data?.mode === "v5";
  // claims-v2: only flags count as differing: the photo's flagged statements, and the statements about a set of photos
  // read together that the photos differ from (a photo inside such a set is read with the others, never on its own)
  const setFlags = v5 && evp ? (ev.data?.sets ?? []).filter((s) => s.verdict === "set_not_supported" && s.scope !== "each" && s.members.includes(evp.document_id)).length : 0;
  const differs = v5 ? (evp?.claims.filter((c) => c.flag).length ?? 0) + setFlags : notSeen;
  const checkedN = v5 ? (evp?.claims.filter((c) => c.verdict !== "not_checked").length ?? 0) : (evp?.claims.length ?? 0);
  // "9 statements checked, none differs" once a full check is current (calm review, 2 Dec 2026): the panel's one line
  const settled = v5 && evp?.check === "full" && !evp.job && !evp.stale;
  const textsSummary = !evp
    ? undefined
    : checkedN
      ? `${checkedN} statement${checkedN === 1 ? "" : "s"} checked${differs ? ` · ${differs} ${v5 ? (differs === 1 ? "differs" : "differ") : "not seen"}` : settled ? ", none differs" : ""}`
      : evp.texts.length
        ? `${evp.texts.length === 1 ? "One text" : `${evp.texts.length} texts`} describe it`
        : "No text describes it";
  const detailsText = [
    drawn.length ? `${drawn.length} marked area${drawn.length === 1 ? "" : "s"}` : null,
    exif?.captured_at ? `taken ${exifTime(exif.captured_at)}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const detailsSummary = detailsText.charAt(0).toUpperCase() + detailsText.slice(1);

  const busy = review.isPending;
  const doing = (x: string) => busy && review.variables?.action === x;
  const act = (action: "accept" | "reject" | "reset", reason?: string) =>
    photo.output_id && review.mutate({ id: photo.output_id, action, reason }, { onSuccess: () => setAsk(null) });
  const askBox = ask && typeof ask === "object" ? obs[ask.n] : null;
  // how the steps agree, unless it only repeats the verdict (a photo that needs a look gives its reason in both)
  const norm = (t: string) => t.toLowerCase().replace(/[.\s]+$/, "").trim();
  const agreement = photo.agreement ? photo.agreement.replace(/\s*\(photo-v\d+\)/g, "") : "";
  const shownAgreement = agreement && (!photo.verdict || norm(verdictBody(photo.verdict)) !== norm(agreement)) ? agreement : "";

  /** One marked area of the list: zoom on click, set aside while editing. */
  const areaRow = (i: number, o: Observation) => {
    const off = gone.has(i);
    const words = off ? "Set aside by a reviewer" : boxWords(o);
    return (
      <li key={i} className="flex items-start gap-1">
        <button
          type="button"
          disabled={off}
          onMouseEnter={() => setHover(i)}
          onMouseLeave={() => setHover(null)}
          onFocus={() => setHover(i)}
          onBlur={() => setHover(null)}
          onClick={() => o.bbox && setFocus(focus === i ? null : i)}
          aria-pressed={focus === i}
          title={o.bbox && !off ? (focus === i ? "Zoomed in: click to zoom out" : "Zoom to this area") : undefined}
          className={cx(
            "flex min-w-0 flex-1 gap-3 rounded-lg px-2 py-2 text-left transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-accent disabled:cursor-default",
            off ? "opacity-55" : focus === i ? "bg-accent-soft" : hover === i ? "bg-surface-2" : "",
          )}
        >
          <AreaBadge n={i + 1} sev={o.severity} unsure={o.check === "unsure"} off={off} />
          <span className="min-w-0 flex-1">
            <span className="flex items-baseline gap-2">
              <span className={cx("truncate text-[13.5px] font-medium text-fg", off && "line-through decoration-fg-3")}>
                {titleCase(o.component)} · {titleCase(o.damage_type)}
              </span>
              <span className="ml-auto shrink-0 text-[12px] text-fg-3">{o.severity}</span>
            </span>
            {o.description && !off && <span className="mt-0.5 line-clamp-2 block text-[12.5px] text-fg-2">{o.description}</span>}
            {o.also && o.also.length > 0 && !off && (
              <span className="mt-0.5 block text-[12px] text-fg-3">Could also be {o.also.map((x) => titleCase(x.damage_type).toLowerCase()).join(", ")}</span>
            )}
            {words && (
              <span className={cx("mt-1 flex items-center gap-1 text-[11.5px]", o.check === "unsure" && !off ? "text-warn" : "text-fg-3")}>
                {o.check === "unsure" && !off ? <CircleDashed className="size-3" aria-hidden /> : o.check === "kept" && !off ? <Check className="size-3" aria-hidden /> : null}
                {words}
              </span>
            )}
          </span>
        </button>
        {editing && !off && (
          <Button size="sm" variant="secondary" className="mt-1.5 shrink-0" onClick={() => setAsk({ n: i })}>
            Not damage
          </Button>
        )}
      </li>
    );
  };

  return (
    <div className="viewer-grid">
      {/* the photo, on a darkroom stage in both themes */}
      <div ref={stage} className="v-stage min-w-0 scroll-mt-8">
        <div className="stage overflow-hidden rounded-[14px] shadow-[var(--shadow-card)]">
          <div className="stage-bar flex flex-wrap items-center gap-2 border-b px-3.5 py-2 text-[13px]">
            <span className="stage-title max-w-[40ch] truncate font-medium" title={photo.filename}>
              {photo.filename}
            </span>
            <span className="text-[12px] tabular-nums opacity-70">
              {idx + 1} of {photos.length}
            </span>
            {multi && (
              <span className="rounded-full bg-white/[0.08] px-2 py-0.5 text-[11.5px] whitespace-nowrap" title="The image was split and each photo read on its own">
                {panels.length} photos in one image
              </span>
            )}
            <div className="ml-auto flex items-center gap-0.5">
              <StageButton title={showBoxes ? "Hide the marked areas" : "Show the marked areas"} on={showBoxes} onClick={() => setShowBoxes((v) => !v)}>
                {showBoxes ? <Eye className="size-4" /> : <EyeOff className="size-4" />}
              </StageButton>
              <StageButton title="Reset zoom" disabled={focus === null} onClick={() => setFocus(null)}>
                <ZoomOut className="size-4" />
              </StageButton>
              <StageButton title="Open in Lens: zoom, pan, every photo and the original" onClick={() => lens({ refs: [{ document_id: photo.document_id, page: 1 }], documentId: photo.document_id, title: photo.filename })}>
                <ScanSearch className="size-4" />
              </StageButton>
              <a href={photo.image} target="_blank" rel="noreferrer" title="Open full size" aria-label="Open full size" className="stage-btn grid size-8 place-items-center rounded-lg">
                <ExternalLink className="size-4" />
              </a>
            </div>
          </div>

          {/* One stage height across photos from sm up. On a phone the photo is width-bound, so the stage follows it. */}
          <div className="relative grid min-h-56 place-items-center px-3 py-4 sm:min-h-[min(62vh,560px)] sm:px-12">
            <div
              ref={frame}
              className="stage-frame relative overflow-hidden rounded-[8px]"
              style={{ width: `min(100%, calc(min(58vh, 520px) * ${ratio}))`, aspectRatio: String(ratio) }}
            >
              <div
                className="absolute inset-0 origin-top-left"
                style={{ transform: `translate(${tx * 100}%, ${ty * 100}%) scale(${s})`, transition: "transform 650ms var(--ease-expressive)" }}
              >
                <img
                  key={photo.document_id}
                  src={photo.image}
                  alt={`Claim photo ${photo.filename}`}
                  draggable={false}
                  className="anim-fade absolute inset-0 size-full object-cover select-none"
                  onLoad={(e) => {
                    const im = e.currentTarget;
                    if (im.naturalWidth && im.naturalHeight) setRatio(im.naturalWidth / im.naturalHeight);
                    setLoaded(photo.image);
                  }}
                />
                {overlay && (
                  <svg key={`p-${photo.document_id}`} aria-hidden className="pointer-events-none absolute inset-0 size-full overflow-visible" viewBox={`0 0 ${size.w} ${size.h}`}>
                    {panels.map((p) => {
                      const [x0, y0, x1, y1] = p.rect;
                      const dim = !!activePanel && activePanel.k !== p.k;
                      return (
                        <rect
                          key={p.k}
                          x={x0 * size.w}
                          y={y0 * size.h}
                          width={(x1 - x0) * size.w}
                          height={(y1 - y0) * size.h}
                          fill="#0e1117"
                          style={{ opacity: dim ? 0.55 : 0, transition: "opacity 220ms var(--ease-standard)" }}
                        />
                      );
                    })}
                    {seams.v.map((l, j) => (
                      <line key={`v${j}`} x1={l.at * size.w} x2={l.at * size.w} y1={l.from * size.h} y2={l.to * size.h} stroke="#fff" strokeOpacity={0.55} strokeWidth={1.5 * k} strokeDasharray={`${5 * k} ${5 * k}`} />
                    ))}
                    {seams.h.map((l, j) => (
                      <line key={`h${j}`} y1={l.at * size.h} y2={l.at * size.h} x1={l.from * size.w} x2={l.to * size.w} stroke="#fff" strokeOpacity={0.55} strokeWidth={1.5 * k} strokeDasharray={`${5 * k} ${5 * k}`} />
                    ))}
                  </svg>
                )}
                {showBoxes && loaded === photo.image && size.w > 0 && drawn.length > 0 && (
                  <svg key={`b-${photo.document_id}`} className={cx("absolute inset-0 size-full overflow-visible", rejected && "opacity-45")} viewBox={`0 0 ${size.w} ${size.h}`}>
                    {drawn.map(([i, o], j) => {
                      if (!o.bbox || o.bbox.length < 4) return null;
                      const [x0, y0, x1, y1] = o.bbox;
                      const x = x0 * size.w;
                      const y = y0 * size.h;
                      const w = Math.max(4, (x1 - x0) * size.w);
                      const h = Math.max(4, (y1 - y0) * size.h);
                      const col = sevColor(o.severity);
                      const on = active === i;
                      const dim = active !== null && !on;
                      const unsure = o.check === "unsure";
                      const bx = Math.max(x, 13 * k);
                      const by = Math.max(y, 13 * k);
                      return (
                        <g
                          key={i}
                          className="cursor-pointer"
                          style={{ ...vars({ "--i": j }), opacity: dim ? 0.3 : 1, transition: "opacity 150ms" }}
                          onMouseEnter={() => setHover(i)}
                          onMouseLeave={() => setHover(null)}
                          onClick={() => setFocus(focus === i ? null : i)}
                        >
                          <rect className="mk-fill" x={x} y={y} width={w} height={h} rx={6 * k} fill={col} fillOpacity={on ? 0.2 : unsure ? 0.04 : 0.08} />
                          <rect
                            className={unsure ? "mk-rect-unsure" : "mk-rect"}
                            pathLength={1}
                            x={x}
                            y={y}
                            width={w}
                            height={h}
                            rx={6 * k}
                            fill="none"
                            stroke={col}
                            strokeWidth={(on ? 3 : 2.2) * k}
                          />
                          <g className="mk-badge">
                            <circle cx={bx} cy={by} r={11 * k} fill={unsure ? "#0e1117" : col} stroke={unsure ? col : "#fff"} strokeWidth={(unsure ? 1.8 : 2) * k} />
                            <text x={bx} y={by} dy="0.35em" textAnchor="middle" fontSize={11.5 * k} fontWeight={650} fill={unsure ? col : "#fff"}>
                              {i + 1}
                            </text>
                          </g>
                        </g>
                      );
                    })}
                  </svg>
                )}
                {/* a tag at each photo's bottom-left, kept at screen size while zoomed (scale k), hidden while a box is active */}
                {overlay &&
                  panels.map((p) => {
                    const [x0, , x1, y1] = p.rect;
                    // a narrow photo (a phone, three photos in a row) drops the count, then "photo", rather than cut a word
                    const words = panelWords(drawnIn(p.k), p.group);
                    const room = (x1 - x0) * size.w - 16 - 22; // the tag's margin, then its padding
                    const whole = tagWidth(p.name, 500);
                    const name = whole <= room ? p.name : p.name.replace(/ photo$/i, "");
                    const both = whole + 6 + tagWidth(words) <= room;
                    return (
                      <div
                        key={`t-${p.k}`}
                        aria-hidden
                        className="pointer-events-none absolute origin-bottom-left"
                        style={{ left: `${x0 * 100}%`, bottom: `${(1 - y1) * 100}%`, transform: `scale(${k})`, opacity: active !== null ? 0 : 1, transition: "opacity 200ms" }}
                      >
                        <span
                          className="stage-tip m-2 flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11.5px] leading-none whitespace-nowrap"
                          style={{ maxWidth: Math.max(48, (x1 - x0) * size.w - 16) }}
                        >
                          {pcx?.panels.find((x) => x.k === p.k) && <span className="shrink-0 font-semibold">{pcx.panels.find((x) => x.k === p.k)!.letter}</span>}
                          <span className="truncate font-medium">{name}</span>
                          {both && <span className="shrink-0 opacity-60">{words}</span>}
                        </span>
                      </div>
                    );
                  })}
                {lit && loaded === photo.image && <div key={lit.join()} className="claim-box" style={boxStyle(lit, 0.004)} />}
              </div>
              {analyzing && (
                <div className="pointer-events-none absolute inset-0 bg-[rgb(14_17_23/0.38)]">
                  <div className="stage-tip absolute bottom-3 left-3 flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-[12px]">
                    <Spinner className="size-3.5 text-current" /> Reading this photo on the local model
                  </div>
                  <div className="stage-progress absolute inset-x-0 bottom-0 h-[2px]" />
                </div>
              )}
              {active !== null && obs[active] && (
                <div className="stage-tip anim-fade pointer-events-none absolute right-3 bottom-3 left-3 flex items-center gap-2 rounded-lg px-3 py-2 text-[12px]">
                  <AreaBadge n={active + 1} sev={obs[active].severity} unsure={obs[active].check === "unsure"} />
                  <span className="truncate">
                    <b className="font-semibold">{titleCase(obs[active].component)}</b> · {titleCase(obs[active].damage_type)} · {obs[active].severity}
                    {obs[active].check === "unsure" && <span className="opacity-70"> · not confirmed close up</span>}
                    {activePanel && <span className="opacity-70"> · {activePanel.name.toLowerCase()}</span>}
                  </span>
                </div>
              )}
            </div>
            {photos.length > 1 && (
              <>
                <button
                  type="button"
                  aria-label="Previous photo"
                  onClick={() => select(photos[(idx - 1 + photos.length) % photos.length].document_id)}
                  className="stage-btn press absolute top-1/2 left-2 hidden size-9 -translate-y-1/2 place-items-center rounded-full sm:grid"
                >
                  <ChevronLeft className="size-5" />
                </button>
                <button
                  type="button"
                  aria-label="Next photo"
                  onClick={() => select(photos[(idx + 1) % photos.length].document_id)}
                  className="stage-btn press absolute top-1/2 right-2 hidden size-9 -translate-y-1/2 place-items-center rounded-full sm:grid"
                >
                  <ChevronRight className="size-5" />
                </button>
              </>
            )}
          </div>

          <div className="stage-bar flex flex-wrap items-center gap-x-4 gap-y-1 border-t px-3.5 py-2 text-[11.5px] opacity-90">
            {Object.entries(SEV_COLOR).map(([name, col]) => (
              <span key={name} className="inline-flex items-center gap-1.5">
                <span className="size-2 rounded-full" style={{ background: col }} /> {titleCase(name)}
              </span>
            ))}
            {anyUnsure && (
              <span className="inline-flex items-center gap-1.5">
                <span className="size-2 rounded-full shadow-[inset_0_0_0_1.5px_#aeb5c2]" /> Not confirmed close up
              </span>
            )}
            <span className="ml-auto hidden opacity-70 sm:inline">Click an area to zoom · ← → for the next photo</span>
          </div>
        </div>
        {ctxOn && pcx && a && (
          <PhotoContextRows pc={pcx} multi={multi} onSpot={setHover} onZoom={(i) => obs[i]?.bbox && setFocus(focus === i ? null : i)} />
        )}
      </div>

      {/* the answer, the decision, what else to know with the source, then how it was found, folded (calm review,
          2 Dec 2026: one look gives the verdict and its buttons; provenance, marked areas and the model sit in Details) */}
      <aside className="v-panel card flex min-w-0 flex-col divide-y divide-line overflow-hidden" aria-label="This photo">
        <div className="px-5 pt-4 pb-4">
          <div className="flex min-h-[24px] items-center gap-2">
            {analyzing ? (
              <Verdict tone="neutral">Being read</Verdict>
            ) : unreadable && shownGroup(photo) === "context" ? (
              <Verdict tone="warn" className="shrink-0">
                Too degraded to read
              </Verdict>
            ) : (
              <GroupVerdict p={photo} className="shrink-0" />
            )}
            {photo.area && (
              <span className="min-w-0 truncate text-[12.5px] text-fg-2" title={titleCase(photo.area)}>
                {titleCase(photo.area)}
              </span>
            )}
            <span className="ml-auto shrink-0">
              <DecisionPill p={photo} />
            </span>
          </div>

          {analyzing ? (
            <p className="mt-3 text-[14px] leading-relaxed text-fg-2">The local vision model is describing what it can see. A photo takes about half a minute on this GPU.</p>
          ) : failed ? (
            <Notice tone="danger" className="mt-3">
              The photo could not be read. Reprocess it from the Documents tab.
            </Notice>
          ) : !a ? (
            <p className="mt-3 text-[14px] text-fg-2">Waiting for the vision model.</p>
          ) : (
            <>
              <p className={cx("mt-3 text-[15px] leading-[1.55] text-pretty", rejected ? "text-fg-2" : "text-fg")}>
                {photo.verdict ? verdictBody(photo.verdict) : a.summary || "No reading for this photo."}
              </p>
              {shownAgreement && (
                <p className="mt-2 flex items-start gap-1.5 text-[12.5px] leading-snug text-fg-2">
                  {group === "damage" && /confirmed close up/i.test(agreement) ? (
                    <CircleCheck className="mt-px size-3.5 shrink-0 text-ok" aria-hidden />
                  ) : group === "look" ? (
                    <CircleDashed className="mt-px size-3.5 shrink-0 text-warn" aria-hidden />
                  ) : (
                    <span aria-hidden className="mt-[5px] size-1.5 shrink-0 rounded-full bg-fg-3" />
                  )}
                  <span>{shownAgreement}</span>
                </p>
              )}
            </>
          )}
          {unreadable && <UnreadableNote why={unreadable} className="mt-3" />}
        </div>

        {canReview && photo.output_id && a && (
          <div className="flex flex-wrap items-center gap-2 bg-surface-2 px-5 py-3">
            {status !== "accepted" && (
              <Button size="sm" loading={doing("accept")} disabled={busy} onClick={() => act("accept")}>
                <Check className="size-3.5" /> Looks right
              </Button>
            )}
            {status !== "rejected" && group !== "context" && (
              <Button size="sm" variant="secondary" disabled={busy} onClick={() => setAsk("reject")}>
                No damage here
              </Button>
            )}
            {drawn.length > 0 && !rejected && (
              <Button
                size="sm"
                variant="ghost"
                disabled={busy}
                aria-pressed={editing}
                onClick={() => {
                  if (!editing) setDetailsOpen(true);
                  setEditing(!editing);
                }}
              >
                <Pencil className="size-3.5" /> {editing ? "Done" : "Edit"}
              </Button>
            )}
            {status !== "unreviewed" && (
              <Button size="sm" variant="ghost" className="ml-auto" loading={doing("reset")} disabled={busy} onClick={() => act("reset")}>
                <RotateCcw className="size-3.5" /> Undo
              </Button>
            )}
          </div>
        )}

        {(src || flagged.length > 0) && (
          <div className="space-y-2.5 px-5 py-3.5">
            {photo.caption_mismatch && src?.caption && (
              <figure className="rounded-lg bg-warn-soft px-3 py-2.5">
                <figcaption className="text-[12px] font-medium text-warn">The file's caption does not fit what the photo shows</figcaption>
                <blockquote className="mt-1 text-[13px] text-fg">“{src.caption}”</blockquote>
                {a?.caption_note && <p className="mt-1 text-[12px] text-fg-2">{a.caption_note}</p>}
              </figure>
            )}
            {flagged.map((sg) => (
              <p key={sg.code} className="flex items-start gap-1.5 text-[12.5px] leading-snug text-warn">
                <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
                <span>
                  <b className="font-medium">{SIGNAL_TITLE[sg.code] ?? titleCase(sg.code)}.</b> <span className="text-fg-2">{sg.message}</span>
                </span>
              </p>
            ))}
            {src && (
              <div className="flex min-w-0">
                <ProofChip
                  refs={[{ document_id: src.parent_id, page: src.page, bbox: src.bbox, lines: src.caption_lines }]}
                  title="Where this photo is printed"
                  value={src.caption || null}
                  label={`${shortName(src.parent_filename ?? "File")} · p.${src.page}`}
                  className="max-w-full [&>span]:truncate"
                />
              </div>
            )}
          </div>
        )}

        {a && (
          <div className="divide-y divide-line px-4">
            {!ctxOn && (
              <Disclosure key={v5 && differs > 0 ? "differs" : "quiet"} plain defaultOpen={v5 && differs > 0} title="Texts vs this photo" summary={textsSummary}>
                <div className="px-1 pb-2">
                  <PhotoClaims claimId={claimId} documentId={photo.document_id} lit={lit} onLight={setLit} />
                </div>
              </Disclosure>
            )}

            {/* held open while editing: the marked areas are where an area is set aside */}
            <Disclosure
              plain
              title={ctxOn ? "How the AI checked" : "Details"}
              summary={(ctxOn && textsSummary ? [textsSummary, detailsSummary].filter(Boolean).join(" · ") : detailsSummary) || undefined}
              open={editing || detailsOpen}
              onOpenChange={setDetailsOpen}
            >
              <div className="space-y-5 px-1 pb-2">
                {ctxOn && (
                  <section aria-label="Each statement checked against the photo">
                    <h4 className={sub}>Each statement checked against the photo</h4>
                    <div className="mt-1.5">
                      <PhotoClaims claimId={claimId} documentId={photo.document_id} lit={lit} onLight={setLit} />
                    </div>
                  </section>
                )}
                {src && (
                  <p className="text-[12.5px] text-fg-2">
                    Photo {src.k} of {src.of} on page {src.page} of {src.parent_filename ?? "its file"}.
                  </p>
                )}
                {obs.length > 0 && (
                  <section aria-label="Marked areas">
                    <div className="flex items-baseline justify-between gap-2">
                      <h4 className={sub}>
                        Marked areas <span className="font-normal text-fg-3 tabular-nums">{drawn.length}</span>
                      </h4>
                      {editing && <span className="text-[11.5px] text-fg-3">Set aside an area that is not damage</span>}
                    </div>
                  <ul className="-mx-2 mt-1.5 space-y-0.5">
                    {(multi
                      ? [
                          ...panels.map((p) => ({ p, rows: obs.map((o, i) => [i, o] as [number, Observation]).filter(([, o]) => o.panel === p.k) })),
                          // a box with no photo of the list (not expected): listed last, without a heading
                          { p: null, rows: obs.map((o, i) => [i, o] as [number, Observation]).filter(([, o]) => !panels.some((p) => p.k === o.panel)) },
                        ]
                      : [{ p: null, rows: obs.map((o, i) => [i, o] as [number, Observation]) }]
                    ).flatMap(({ p, rows }) => [
                      ...(p
                        ? [
                            <li key={`p${p.k}`} className={cx("flex items-baseline justify-between gap-2 px-2 pb-0.5 text-[12px]", p.k > 1 ? "pt-2.5" : "pt-1")}>
                              <span className="font-medium text-fg-2">{p.name}</span>
                              {!rows.length && <span className="text-fg-3">{panelWords(0, p.group)}</span>}
                            </li>,
                          ]
                        : []),
                      ...rows.map(([i, o]) => areaRow(i, o)),
                    ])}
                  </ul>
                  </section>
                )}
                <section aria-label="How the AI read this">
                  <h4 className={sub}>How the AI read this</h4>
                  <div className="mt-2 space-y-4">
                    <Steps checks={photo.checks} />
                    {a.copy_of && <p className="text-[12.5px] text-fg-2">The same picture as a photo already read, so its result is reused and not sent to review.</p>}
                    {withheld.length > 0 && (
                      <p className="text-[12.5px] text-fg-2">
                        The close-up check found no damage in {withheld.length === 1 ? "one more area" : `${withheld.length} more areas`} the full read marked. {withheld.length === 1 ? "It is" : "They are"} kept in the audit trail and not shown.
                      </p>
                    )}
                    <dl className="divide-y divide-line">
                      <KV label="Reading">{a.pipeline === "v5" ? "photo-v5" : "photo-v3"}</KV>
                      {photo.model && (
                        <KV label="Model">
                          <span className="font-mono text-[12px]">{photo.model}</span>
                        </KV>
                      )}
                      {a.image_quality && <KV label="Image quality">{titleCase(a.image_quality)}</KV>}
                      {a.subject && <KV label="Subject">{a.subject}</KV>}
                    </dl>
                    {a.limitations?.length > 0 && (
                      <div>
                        <div className={sub}>Limitations</div>
                        <ul className="mt-1 list-disc space-y-0.5 pl-4 text-[12.5px] text-fg-2">
                          {a.limitations.map((l, i) => (
                            <li key={i}>{l}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                    <p className="text-[12px] text-fg-3">
                      Photo readings describe visible damage only: never cause, coverage or safety.
                      {a.guardrail_flags?.length > 0 &&
                        ` ${a.guardrail_flags.length} statement${a.guardrail_flags.length === 1 ? " that went" : "s that went"} beyond that ${a.guardrail_flags.length === 1 ? "was" : "were"} removed.`}
                      {(a.merged_duplicates ?? 0) > 0 && ` ${a.merged_duplicates} overlapping area${a.merged_duplicates === 1 ? " was" : "s were"} merged into the ones shown.`}
                      {src?.heading_removed && " The file's page heading was not used as this photo's caption."}
                    </p>
                    {a.context?.text && (
                      <div>
                        <div className={sub}>Context given to the model</div>
                        <p className="mt-1 text-[12px] whitespace-pre-line text-fg-2">{a.context.text}</p>
                      </div>
                    )}
                  </div>
                </section>
                <section aria-label="Photo details">
                  <h4 className={sub}>Photo details</h4>
                  <div className="mt-1 space-y-3">
                    <dl className="divide-y divide-line">
                      <KV label="Captured">{exif?.captured_at ? exifTime(exif.captured_at) : "Not recorded"}</KV>
                      <KV label="Camera">{[exif?.make, exif?.model].filter(Boolean).join(" ") || "Unknown"}</KV>
                      <KV label="Software">{exif?.software || "None recorded"}</KV>
                      <KV label="Location">
                        {exif?.gps?.length ? (
                          <span className="inline-flex items-center gap-1">
                            <MapPin className="size-3.5 text-fg-3" />
                            {exif.gps.map((n) => n.toFixed(4)).join(", ")}
                          </span>
                        ) : (
                          "Not recorded"
                        )}
                      </KV>
                      <KV label="Pixels">{exif?.width && exif?.height ? `${exif.width} × ${exif.height}` : "—"}</KV>
                      <KV label="Sharpness">{q ? `${q.blurry ? "Blurry" : "Sharp"} (${Math.round(q.blur_var)})` : "—"}</KV>
                      <KV label="Exposure">{q ? (q.too_dark ? "Too dark" : q.overexposed ? "Overexposed" : "OK") : "—"}</KV>
                      <KV label="Image hash">{photo.meta?.phash ? <span className="font-mono text-[11.5px]">{photo.meta.phash}</span> : "—"}</KV>
                    </dl>
                    {signals.length > 0 && (
                      <div>
                        <div className={sub}>Review signals</div>
                        <ul className="mt-1.5 space-y-1.5">
                          {signals.map((sg) => (
                            <li key={sg.code} className="text-[12.5px]">
                              <span className={cx("font-medium", sg.severity === "review" ? "text-warn" : "text-fg")}>{SIGNAL_TITLE[sg.code] ?? titleCase(sg.code)}</span>
                              <span className="text-fg-2"> · {sg.message}</span>
                            </li>
                          ))}
                        </ul>
                        <p className="mt-1.5 text-[12px] text-fg-3">Signals are prompts for review, not findings of misconduct.</p>
                      </div>
                    )}
                  </div>
                </section>
              </div>
            </Disclosure>
          </div>
        )}
      </aside>

      {below && <div className="v-groups min-w-0">{below}</div>}

      <ReasonModal
        open={ask === "reject"}
        title={`No damage here: ${photo.filename}`}
        confirmLabel="Record no damage"
        confirmVariant="danger"
        description="The photo's marked areas are left out of the checks. The AI reading stays in the history, and you can undo this."
        busy={busy}
        error={ask === "reject" ? review.error : null}
        onClose={() => setAsk(null)}
        onSubmit={(reason) => act("reject", reason)}
      />
      <ReasonModal
        open={!!askBox}
        title={askBox ? `Not damage: area ${(ask as { n: number }).n + 1}, ${titleCase(askBox.component).toLowerCase()} · ${titleCase(askBox.damage_type).toLowerCase()}` : ""}
        confirmLabel="Set aside"
        description="This area is left out of the checks and of the photo's severity. The AI reading stays in the history, and the audit trail records who set it aside and why."
        busy={dismiss.isPending}
        error={askBox ? dismiss.error : null}
        onClose={() => setAsk(null)}
        onSubmit={(reason) =>
          photo.output_id && typeof ask === "object" && ask && dismiss.mutate({ outputId: photo.output_id, n: ask.n, reason }, { onSuccess: () => setAsk(null) })
        }
      />
    </div>
  );
}
