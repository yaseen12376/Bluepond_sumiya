import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";
import {
  Camera,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Eye,
  EyeOff,
  FileText,
  Focus,
  MapPin,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  TriangleExclamationPoint as TriangleAlert,
  ZoomOut,
} from "lucide-react";
import type { CaptionMatch, PhotoSourceT, PhotoT } from "../types";
import { titleCase } from "../format";
import { isActive, useJobs } from "./jobs";
import { isTyping, useHotkey, vars } from "./motion";
import { boxStyle } from "./Evidence";
import { PhotoClaims } from "./PhotoClaims";
import { ReviewActions, ReviewPill } from "./review";
import { Confidence, cx, Empty, KV, Notice, Pill, Spinner, type Tone } from "./ui";

const MATCH: Record<CaptionMatch, { tone: Tone; label: string }> = {
  yes: { tone: "green", label: "Caption matches" },
  partly: { tone: "amber", label: "Caption partly matches" },
  no: { tone: "amber", label: "Caption doesn't match" },
  unclear: { tone: "slate", label: "Caption check unclear" },
  none: { tone: "slate", label: "No caption" },
};
const KIND: Record<string, string> = { damage_photo: "Damage photo", document: "Document", diagram: "Diagram", other: "Other image" };

/** Where a photo printed in a file was found (its page, its place on the page, the caption printed with it), and
 * whether the model sees what the caption says. The caption is the file's own, unverified words: a mismatch is a
 * prompt for review, never a finding. */
function PhotoSource({ claimId, src, a }: { claimId: string; src: PhotoSourceT; a: PhotoT["analysis"] }) {
  const m = a?.caption_match;
  const flag = m === "no" || m === "partly";
  return (
    <div className={cx("rounded-xl p-3 ring-1 transition-colors duration-300", flag ? "bg-amber-50/60 ring-amber-200/80" : "bg-slate-50/70 ring-slate-200/80")}>
      <Link
        to={`/claims/${claimId}/documents/${src.parent_id}?page=${src.page}`}
        className="group/src flex min-w-0 items-center gap-1.5 text-sm font-medium text-brand-700 hover:text-brand-800"
        title="Open the page this photo is printed on"
      >
        <FileText className="size-4 shrink-0" />
        <span className="truncate">
          From {src.parent_filename ?? "another file of this claim"} · page {src.page}
        </span>
        <ExternalLink className="size-3.5 shrink-0 opacity-60 transition-transform duration-200 group-hover/src:translate-x-0.5 motion-reduce:transition-none" />
      </Link>
      <div className="mt-0.5 text-xs text-slate-500">
        Photo {src.k} of {src.of} on this page
      </div>
      {src.caption ? (
        <figure className="mt-2.5">
          <figcaption className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">Caption in the file</figcaption>
          <blockquote className="mt-0.5 text-sm text-slate-800">“{src.caption}”</blockquote>
        </figure>
      ) : (
        <p className="mt-2 text-xs text-slate-500">No caption is printed with this photo.</p>
      )}
      {m && m !== "none" && (
        <div className="mt-2.5 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <Pill tone={MATCH[m].tone} dot>
              {MATCH[m].label}
            </Pill>
            {flag && <span className="text-xs font-medium text-amber-800">Needs review</span>}
          </div>
          {a?.caption_note && <p className="text-xs text-slate-600">{a.caption_note}</p>}
        </div>
      )}
    </div>
  );
}

export const SEV_COLOR: Record<string, string> = { minor: "#eab308", moderate: "#f97316", severe: "#ef4444" };
export const sevColor = (s: string) => SEV_COLOR[s] ?? "#38bdf8";
const SEV_RANK: Record<string, number> = { severe: 3, moderate: 2, minor: 1 };

export function worstSeverity(p: PhotoT): string | null {
  let w: string | null = null;
  for (const o of p.analysis?.observations ?? []) if ((SEV_RANK[o.severity] ?? 0) > (SEV_RANK[w ?? ""] ?? 0)) w = o.severity;
  return w;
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

/** EXIF times are local camera time: show them as written, without a timezone shift. */
const exifTime = (v: string) => v.replace("T", " ").slice(0, 16);

function ToolbarButton({ title, onClick, disabled, children, on }: { title: string; onClick: () => void; disabled?: boolean; children: ReactNode; on?: boolean }) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      aria-pressed={on}
      disabled={disabled}
      onClick={onClick}
      className={cx(
        "press grid size-8 place-items-center rounded-lg text-slate-300 hover:bg-white/10 hover:text-white disabled:opacity-30",
        on && "bg-white/10 text-white",
      )}
    >
      {children}
    </button>
  );
}

export function PhotoViewer({
  claimId,
  photos,
  canReview,
  selected,
  onSelect,
}: {
  claimId: string;
  photos: PhotoT[];
  canReview: boolean;
  selected?: string | null;
  onSelect?: (id: string) => void;
}) {
  const [own, setOwn] = useState<string | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [focus, setFocus] = useState<number | null>(null);
  // the region a text's claim is about, lit while the claim is hovered or focused (PhotoClaims)
  const [lit, setLit] = useState<number[] | null>(null);
  const [showBoxes, setShowBoxes] = useState(true);
  const [ratio, setRatio] = useState(4 / 3);
  const [loaded, setLoaded] = useState("");
  const [size, setSize] = useState({ w: 0, h: 0 });
  const frame = useRef<HTMLDivElement>(null);
  const jobs = useJobs(claimId);

  const wanted = selected ?? own;
  const idx = Math.max(0, photos.findIndex((p) => p.document_id === wanted));
  const photo = photos[idx] as PhotoT | undefined;

  useEffect(() => {
    const el = frame.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    return () => ro.disconnect();
  }, [photo?.document_id]);

  const select = (id: string) => {
    setOwn(id);
    onSelect?.(id);
    setFocus(null);
    setHover(null);
    setLit(null);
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

  if (!photo) return <Empty icon={<Camera className="size-6" />} title="No photos yet">Upload damage photos on the Documents tab.</Empty>;

  const a = photo.analysis;
  const obs = a?.observations ?? [];
  const running = (jobs.data ?? []).some((j) => isActive(j) && j.document_id === photo.document_id);
  const analyzing = !a && (running || photo.status === "processing" || photo.status === "uploaded");
  const failed = !a && !analyzing && photo.status === "failed";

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
  const reviewed = photo.review_status && photo.review_status !== "unreviewed";
  const signals = photo.meta?.signals ?? [];
  const exif = photo.meta?.exif;
  const q = photo.meta?.quality;

  return (
    <div className="grid gap-4 *:min-w-0 xl:grid-cols-[minmax(0,1fr)_400px]">
      <div className="min-w-0 space-y-3">
        <div className="overflow-hidden rounded-2xl bg-navy-950 shadow-[0_24px_60px_-34px_rgb(11_19_54/0.9)] ring-1 ring-navy-800">
          <div className="flex flex-wrap items-center gap-2 border-b border-white/10 px-4 py-2 text-sm text-slate-300">
            <Camera className="size-4 text-slate-400" />
            <span className="max-w-[40ch] truncate font-medium text-white" title={photo.filename}>
              {photo.filename}
            </span>
            {a?.area && <span className="rounded-md bg-white/10 px-1.5 py-0.5 text-xs">{titleCase(a.area)}</span>}
            <span className="text-xs text-slate-400 tabular">
              {idx + 1} / {photos.length}
            </span>
            <div className="ml-auto flex items-center gap-0.5">
              <ToolbarButton title={showBoxes ? "Hide damage boxes" : "Show damage boxes"} on={showBoxes} onClick={() => setShowBoxes((v) => !v)}>
                {showBoxes ? <Eye className="size-4" /> : <EyeOff className="size-4" />}
              </ToolbarButton>
              <ToolbarButton title="Reset zoom" disabled={focus === null} onClick={() => setFocus(null)}>
                <ZoomOut className="size-4" />
              </ToolbarButton>
              <a
                href={photo.image}
                target="_blank"
                rel="noreferrer"
                title="Open full size"
                aria-label="Open full size"
                className="grid size-8 place-items-center rounded-lg text-slate-300 hover:bg-white/10 hover:text-white"
              >
                <ExternalLink className="size-4" />
              </a>
            </div>
          </div>

          {/* The stage keeps one height across photos from sm up. On a phone the photo is width-bound, so a tall stage
              would only add empty space: there it follows the photo. */}
          <div className="relative grid min-h-56 place-items-center px-3 py-4 sm:min-h-[min(64vh,580px)] sm:px-12">
            <div
              ref={frame}
              className="relative overflow-hidden rounded-lg bg-navy-900"
              style={{ width: `min(100%, calc(min(60vh, 540px) * ${ratio}))`, aspectRatio: String(ratio) }}
            >
              <div
                className="absolute inset-0 origin-top-left"
                style={{
                  transform: `translate(${tx * 100}%, ${ty * 100}%) scale(${s})`,
                  transition: "transform 650ms var(--ease-expressive)",
                }}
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
                {showBoxes && loaded === photo.image && size.w > 0 && obs.length > 0 && (
                  <svg key={photo.document_id} className="absolute inset-0 size-full overflow-visible" viewBox={`0 0 ${size.w} ${size.h}`}>
                    {obs.map((o, i) => {
                      if (!o.bbox || o.bbox.length < 4) return null;
                      const [x0, y0, x1, y1] = o.bbox;
                      const x = x0 * size.w;
                      const y = y0 * size.h;
                      const w = Math.max(4, (x1 - x0) * size.w);
                      const h = Math.max(4, (y1 - y0) * size.h);
                      const col = sevColor(o.severity);
                      const on = active === i;
                      const dim = active !== null && !on;
                      const bx = Math.max(x, 13 * k);
                      const by = Math.max(y, 13 * k);
                      return (
                        <g
                          key={i}
                          className="cursor-pointer"
                          style={{ ...vars({ "--i": i }), opacity: dim ? 0.3 : 1, transition: "opacity 150ms" }}
                          onMouseEnter={() => setHover(i)}
                          onMouseLeave={() => setHover(null)}
                          onClick={() => setFocus(focus === i ? null : i)}
                        >
                          <rect className="mk-fill" x={x} y={y} width={w} height={h} rx={6 * k} fill={col} fillOpacity={on ? 0.22 : 0.08} />
                          <rect
                            className="mk-rect"
                            pathLength={1}
                            x={x}
                            y={y}
                            width={w}
                            height={h}
                            rx={6 * k}
                            fill="none"
                            stroke={col}
                            strokeWidth={(on ? 3.2 : 2.4) * k}
                          />
                          <g className="mk-badge">
                            <circle cx={bx} cy={by} r={11.5 * k} fill={col} stroke="white" strokeWidth={2 * k} />
                            <text x={bx} y={by} dy="0.35em" textAnchor="middle" fontSize={12 * k} fontWeight={700} fill="white">
                              {i + 1}
                            </text>
                          </g>
                        </g>
                      );
                    })}
                  </svg>
                )}
                {lit && loaded === photo.image && <div key={lit.join()} className="claim-box" style={boxStyle(lit, 0.004)} />}
              </div>
              {analyzing && (
                <div className="pointer-events-none absolute inset-0 overflow-hidden">
                  <div className="scan-grid absolute inset-0" />
                  <div className="scan-beam" />
                  <div className="absolute bottom-3 left-3 flex items-center gap-2 rounded-full bg-navy-950/85 px-3 py-1.5 text-xs text-white ring-1 ring-white/10 backdrop-blur">
                    <span className="live-dot text-sky-400" /> Analyzing locally{photo.model ? ` with ${photo.model}` : ""}
                  </div>
                </div>
              )}
              {active !== null && obs[active] && (
                <div className="anim-fade pointer-events-none absolute right-3 bottom-3 left-3 flex items-center gap-2 rounded-lg bg-navy-950/85 px-3 py-2 text-xs text-white ring-1 ring-white/10 backdrop-blur">
                  <span className="grid size-5 shrink-0 place-items-center rounded-full font-bold" style={{ background: sevColor(obs[active].severity) }}>
                    {active + 1}
                  </span>
                  <span className="truncate">
                    <b className="font-semibold">{titleCase(obs[active].component)}</b> · {titleCase(obs[active].damage_type)} ·{" "}
                    {titleCase(obs[active].severity)}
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
                  className="press absolute top-1/2 left-2 hidden size-9 -translate-y-1/2 place-items-center rounded-full bg-white/10 text-white hover:bg-white/20 sm:grid"
                >
                  <ChevronLeft className="size-5" />
                </button>
                <button
                  type="button"
                  aria-label="Next photo"
                  onClick={() => select(photos[(idx + 1) % photos.length].document_id)}
                  className="press absolute top-1/2 right-2 hidden size-9 -translate-y-1/2 place-items-center rounded-full bg-white/10 text-white hover:bg-white/20 sm:grid"
                >
                  <ChevronRight className="size-5" />
                </button>
              </>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-white/10 px-4 py-2 text-xs text-slate-400">
            {Object.entries(SEV_COLOR).map(([name, col]) => (
              <span key={name} className="inline-flex items-center gap-1.5">
                <span className="size-2.5 rounded-sm" style={{ background: col }} /> {titleCase(name)}
              </span>
            ))}
            <span className="ml-auto hidden sm:inline">Click a box or an observation to zoom · ← → switch photos</span>
          </div>
        </div>

        <div className="flex gap-2 overflow-x-auto pb-1 scroll-thin" aria-label="Photos">
          {photos.map((p) => {
            const w = worstSeverity(p);
            const on = p.document_id === photo.document_id;
            const busy = !p.analysis && (p.status === "processing" || p.status === "uploaded");
            return (
              <button
                key={p.document_id}
                type="button"
                title={p.filename}
                aria-current={on}
                onClick={() => select(p.document_id)}
                className={cx(
                  "press relative h-16 w-24 shrink-0 overflow-hidden rounded-lg ring-2 ring-offset-2 ring-offset-paper",
                  on ? "ring-brand-500" : "ring-transparent opacity-75 hover:opacity-100",
                )}
              >
                <img src={p.thumb} alt="" loading="lazy" className="size-full object-cover" />
                {w && <span className="absolute top-1 left-1 size-2.5 rounded-full ring-2 ring-white" style={{ background: sevColor(w) }} />}
                {p.source && (
                  <span className="absolute bottom-1 left-1 rounded bg-navy-950/75 px-1 text-[10px] font-medium text-white backdrop-blur">
                    p. {p.source.page}
                  </span>
                )}
                {p.review_status && p.review_status !== "unreviewed" && (
                  <span className="absolute right-1 bottom-1 grid size-4 place-items-center rounded-full bg-emerald-500 text-white">
                    <Check className="size-3" />
                  </span>
                )}
                {busy && (
                  <span className="absolute inset-0 grid place-items-center bg-navy-950/55">
                    <Spinner className="text-white" />
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      <aside className="card flex min-w-0 flex-col self-start">
        <header className="border-b border-slate-100 px-5 py-3.5">
          <div className="flex items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-[15px] font-semibold text-ink">
              <ScanSearch className="size-4 text-brand-600" /> What the model sees
            </h3>
            {photo.output_id && <ReviewPill status={photo.review_status ?? "unreviewed"} needs={photo.needs_review} />}
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            {photo.model && (
              <span className="chip">
                <Sparkles className="size-3" /> {photo.model}
              </span>
            )}
            {photo.confidence !== null && <Confidence value={photo.confidence} />}
            {a?.image_quality && (
              <span>
                Image quality <b className="font-medium text-slate-700">{titleCase(a.image_quality)}</b>
              </span>
            )}
          </div>
        </header>

        <div className="space-y-4 px-5 py-4">
          {photo.source && <PhotoSource claimId={claimId} src={photo.source} a={a} />}
          {analyzing ? (
            <div className="flex items-start gap-3 rounded-xl bg-brand-50/70 p-3 text-sm text-brand-900 ring-1 ring-brand-100">
              <Spinner className="mt-0.5" />
              <div>
                <div className="font-medium">Analyzing this photo</div>
                <div className="text-brand-800/80">The local vision model is describing visible damage. This takes about half a minute per photo on this GPU.</div>
              </div>
            </div>
          ) : failed ? (
            <Notice tone="danger">Photo analysis failed. Reprocess the photo from the Documents tab.</Notice>
          ) : !a ? (
            <Empty title="Not analyzed yet">This photo is waiting for the vision model.</Empty>
          ) : (
            <>
              {!a.is_damage_photo && (
                <Notice tone="warn">The model does not see property damage in this photo. Check that it belongs to this claim.</Notice>
              )}
              {(a.subject || a.image_kind) && (
                <div className="flex flex-wrap items-center gap-2">
                  {a.image_kind && <Pill tone={a.image_kind === "damage_photo" ? "blue" : "slate"}>{KIND[a.image_kind] ?? titleCase(a.image_kind)}</Pill>}
                  {a.subject && <span className="text-sm font-medium text-slate-800">{a.subject}</span>}
                </div>
              )}
              {a.summary && (
                <div>
                  <div className="mb-1 flex items-center gap-2 text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
                    Summary
                    <span
                      className={cx(
                        "rounded px-1.5 py-px text-[10px] tracking-normal normal-case",
                        reviewed ? "bg-emerald-50 text-emerald-700" : "bg-amber-100 text-amber-800",
                      )}
                    >
                      {reviewed ? "Reviewed by a person" : "AI observation, unreviewed"}
                    </span>
                  </div>
                  <p className="text-sm leading-relaxed text-slate-700">{a.summary}</p>
                </div>
              )}
              <div>
                <div className="mb-1.5 text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
                  Observations <span className="text-slate-400">({obs.length})</span>
                </div>
                {obs.length === 0 ? (
                  <p className="text-sm text-slate-500">No damage observed.</p>
                ) : (
                  <ul className="space-y-2">
                    {obs.map((o, i) => (
                      <li key={i}>
                        <button
                          type="button"
                          onMouseEnter={() => setHover(i)}
                          onMouseLeave={() => setHover(null)}
                          onFocus={() => setHover(i)}
                          onBlur={() => setHover(null)}
                          onClick={() => o.bbox && setFocus(focus === i ? null : i)}
                          className={cx(
                            "w-full rounded-xl p-3 text-left ring-1 transition-[background-color,box-shadow] duration-150",
                            focus === i ? "bg-brand-50 ring-brand-300" : hover === i ? "bg-slate-50 ring-slate-300" : "bg-white ring-slate-200",
                          )}
                        >
                          <div className="flex items-start gap-2.5">
                            <span
                              className="grid size-6 shrink-0 place-items-center rounded-full text-xs font-bold text-white"
                              style={{ background: sevColor(o.severity) }}
                            >
                              {i + 1}
                            </span>
                            <div className="min-w-0 flex-1">
                              <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
                                <span className="font-medium text-slate-900">{titleCase(o.component)}</span>
                                <span className="text-slate-300">·</span>
                                <span className="text-slate-700">{titleCase(o.damage_type)}</span>
                                <Pill status={o.severity} className="ml-auto" />
                              </div>
                              {o.description && <p className="mt-1 text-sm text-slate-600">{o.description}</p>}
                              {o.also && o.also.length > 0 && (
                                <p className="mt-1 text-xs text-slate-500">
                                  <span className="font-medium text-slate-600">Also consistent with:</span>{" "}
                                  {o.also.map((x) => `${titleCase(x.damage_type)} (${Math.round(x.confidence * 100)}%)`).join(", ")}
                                </p>
                              )}
                              <div className="mt-1.5 flex items-center gap-2 text-xs text-slate-500">
                                <Confidence value={o.confidence} />
                                {o.bbox ? (
                                  <span className="inline-flex items-center gap-1">
                                    <Focus className="size-3" /> {focus === i ? "Zoomed in" : "Click to zoom"}
                                  </span>
                                ) : (
                                  <span>No location box</span>
                                )}
                              </div>
                            </div>
                          </div>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              {a.limitations?.length > 0 && (
                <div>
                  <div className="mb-1 text-[11px] font-semibold tracking-wide text-slate-500 uppercase">Limitations</div>
                  <ul className="list-disc space-y-0.5 pl-4 text-sm text-slate-600">
                    {a.limitations.map((l, i) => (
                      <li key={i}>{l}</li>
                    ))}
                  </ul>
                </div>
              )}
              <div className="flex items-start gap-2 rounded-lg bg-slate-50 px-3 py-2.5 text-xs text-slate-600 ring-1 ring-slate-200/80">
                <ShieldCheck className="mt-px size-4 shrink-0 text-slate-400" />
                <span>
                  Describes visible damage only. It does not determine cause, coverage or safety.
                  {a.guardrail_flags?.length > 0 &&
                    ` The guardrail removed ${a.guardrail_flags.length} statement${a.guardrail_flags.length === 1 ? "" : "s"} that went beyond that.`}
                  {(a.merged_duplicates ?? 0) > 0 &&
                    ` ${a.merged_duplicates} overlapping observation${a.merged_duplicates === 1 ? " was" : "s were"} merged into the ones shown.`}
                </span>
              </div>
            </>
          )}

          {signals.length > 0 && (
            <div>
              <div className="mb-1.5 text-[11px] font-semibold tracking-wide text-slate-500 uppercase">Review signals</div>
              <ul className="space-y-2">
                {signals.map((sg) => (
                  <li
                    key={sg.code}
                    className={cx(
                      "flex gap-2 rounded-lg px-3 py-2 text-sm ring-1",
                      sg.severity === "review" ? "bg-amber-50/80 ring-amber-200/80" : "bg-slate-50 ring-slate-200/80",
                    )}
                  >
                    <TriangleAlert className={cx("mt-0.5 size-4 shrink-0", sg.severity === "review" ? "text-amber-600" : "text-slate-400")} />
                    <div className="min-w-0">
                      <div className={cx("font-medium", sg.severity === "review" ? "text-amber-900" : "text-slate-700")}>
                        {SIGNAL_TITLE[sg.code] ?? titleCase(sg.code)}
                      </div>
                      <div className="text-xs text-slate-600">{sg.message}</div>
                    </div>
                  </li>
                ))}
              </ul>
              <p className="mt-1.5 text-xs text-slate-500">Signals are prompts for review, not findings of misconduct.</p>
            </div>
          )}

          <PhotoClaims claimId={claimId} documentId={photo.document_id} lit={lit} onLight={setLit} />

          <details className="group rounded-lg ring-1 ring-slate-200">
            <summary className="flex cursor-pointer list-none items-center justify-between px-3 py-2 text-sm font-medium text-slate-700 [&::-webkit-details-marker]:hidden">
              Photo details
              <ChevronDown className="size-4 text-slate-400 transition-transform duration-200 group-open:rotate-180" />
            </summary>
            <dl className="border-t border-slate-100 px-3 py-1">
              <KV label="Captured">{exif?.captured_at ? exifTime(exif.captured_at) : "Not recorded"}</KV>
              <KV label="Camera">{[exif?.make, exif?.model].filter(Boolean).join(" ") || "Unknown"}</KV>
              <KV label="Software">{exif?.software || "None recorded"}</KV>
              <KV label="Location">
                {exif?.gps?.length ? (
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="size-3.5 text-slate-400" />
                    {exif.gps.map((n) => n.toFixed(4)).join(", ")}
                  </span>
                ) : (
                  "Not recorded"
                )}
              </KV>
              <KV label="Pixels">{exif?.width && exif?.height ? `${exif.width} × ${exif.height}` : "—"}</KV>
              <KV label="Sharpness">{q ? `${q.blurry ? "Blurry" : "Sharp"} (${Math.round(q.blur_var)})` : "—"}</KV>
              <KV label="Exposure">{q ? (q.too_dark ? "Too dark" : q.overexposed ? "Overexposed" : "OK") : "—"}</KV>
              <KV label="Image hash">{photo.meta?.phash ? <span className="font-mono text-xs">{photo.meta.phash}</span> : "—"}</KV>
            </dl>
            {a?.context?.text && (
              <div className="border-t border-slate-100 px-3 py-2.5">
                <div className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">Context given to the model</div>
                <p className="mt-1 text-xs whitespace-pre-line text-slate-600">{a.context.text}</p>
              </div>
            )}
          </details>
        </div>

        {canReview && photo.output_id && (
          <footer className="border-t border-slate-100 bg-slate-50/70 px-5 py-3">
            <ReviewActions
              buttons
              outputId={photo.output_id}
              claimId={claimId}
              status={photo.review_status ?? "unreviewed"}
              label={photo.filename}
              allowCorrect={false}
            />
          </footer>
        )}
      </aside>
    </div>
  );
}
