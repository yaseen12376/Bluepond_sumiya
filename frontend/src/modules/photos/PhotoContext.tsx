import { useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, ChevronDown, CircleDashed, FileText, HelpCircle, MapPin, Minus } from "lucide-react";
import { api } from "../../api";
import type { CtxFactT, CtxLabel, CtxQuoteT, CtxRowT, PhotoContextViewT, PhotoCtxT } from "../../types";
import { ProofChip } from "../../components/Evidence";
import { cx, Pill, type Tone } from "../../components/ui";

/* photo-context-v2 (7 Dec 2026): the Photos tab read as one picture. First the story the documents tell (what, when,
 * where, the cause as they state it, word for word with the page), then per photo what the AI sees beside what the
 * documents say about that spot. Labels are decided by code from the photo reading, the documents' words and, for a
 * photo no document gives a room, the photo model's sure room answer; photo readings describe visible damage only,
 * never cause, coverage or safety. */

export function usePhotoContext(claimId: string) {
  return useQuery({
    queryKey: ["claim", claimId, "photo-context"],
    queryFn: () => api.get<PhotoContextViewT>(`/api/claims/${claimId}/photo-context`),
    refetchInterval: (q) => (q.state.data?.job ? 5000 : false),
  });
}

const LABEL: Record<CtxLabel, { tone: Tone; icon: ReactNode }> = {
  matches: { tone: "green", icon: <Check className="size-3" strokeWidth={2.5} aria-hidden /> },
  fits_unconfirmed: { tone: "amber", icon: <CircleDashed className="size-3" aria-hidden /> },
  maybe: { tone: "blue", icon: <HelpCircle className="size-3" aria-hidden /> },
  light: { tone: "slate", icon: <Minus className="size-3" aria-hidden /> },
  photo_only: { tone: "slate", icon: <Minus className="size-3" aria-hidden /> },
};

const cap = (s: string) => (s ? s[0].toUpperCase() + s.slice(1) : s);

/** "Adjuster report · p.6" */
const sourceLabel = (q: { doc_type_label?: string | null; document?: string | null; page: number | null }) => {
  const name = q.doc_type_label || q.document || "Document";
  const short = name.length > 26 ? `${name.slice(0, 18)}…${name.slice(-6)}` : name;
  return q.page ? `${short} · p.${q.page}` : short;
};

/** Why this text was put beside the spot, in a reviewer's words. */
function why(q: CtxQuoteT): string | null {
  const where =
    q.tier === "cited" ? "names this photo" : q.tier === "same room" ? "same room" : q.tier === "photo room" ? "the room the photo shows" : "another or no room";
  if (q.how === "work") return `repair line, ${where}`;
  if (q.how === "meaning") return `similar wording, ${where}`;
  return where;
}

function Quote({ q, hint = true, className }: { q: CtxQuoteT; hint?: boolean; className?: string }) {
  const w = hint ? why(q) : null;
  return (
    <figure className={cx("min-w-0", className)}>
      <blockquote className="text-[13.5px] leading-[1.55] text-pretty text-fg [overflow-wrap:anywhere]">“{q.text}”</blockquote>
      <figcaption className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11.5px] text-fg-3">
        <ProofChip refs={q.refs} title={q.document ?? "Source"} value={q.text} label={sourceLabel(q)} className="max-w-full [&>span]:truncate" />
        {w && <span>{w}</span>}
      </figcaption>
    </figure>
  );
}

/* ---------------------------------------------------------------- the story card */

function Fact({ f, children }: { f: CtxFactT; children: ReactNode }) {
  return (
    <span className="whitespace-normal">
      {children}
      {f.refs.length > 0 && (
        <ProofChip refs={f.refs} title={f.document ?? "Source"} value={f.value} label={f.page ? `p.${f.page}` : undefined} className="ml-1 translate-y-[-1px] align-middle" />
      )}
    </span>
  );
}

function Count({ n, one, many, tone, onClick, pressed }: { n: number; one: string; many: string; tone: string; onClick?: () => void; pressed?: boolean }) {
  const body = (
    <>
      <span className="num text-[22px] leading-none font-semibold" style={{ color: n ? tone : "var(--fg3)" }}>
        {n}
      </span>
      <span className="mt-1.5 block text-[12.5px] leading-snug text-fg-2">{n === 1 ? one : many}</span>
    </>
  );
  const cls = "rounded-xl bg-surface-2 px-3.5 py-3 text-left";
  return onClick && n > 0 ? (
    <button type="button" onClick={onClick} aria-pressed={pressed} className={cx(cls, "press transition-shadow hover:shadow-[0_0_0_1px_var(--bd2)] focus-visible:outline-2 focus-visible:outline-accent", pressed && "shadow-[0_0_0_1.5px_var(--ac)]")}>
      {body}
    </button>
  ) : (
    <div className={cls}>{body}</div>
  );
}

export function StoryCard({ ctx, onPick }: { ctx: PhotoContextViewT; onPick: (documentId: string) => void }) {
  const [missing, setMissing] = useState(false);
  const s = ctx.story;
  const counts = ctx.counts ?? { match: 0, decide: 0, unphotographed: 0 };
  const photos = Object.entries(ctx.photos ?? {});
  const first = (status: PhotoCtxT["status"]) => photos.find(([, p]) => p.status === status)?.[0];
  if (!s) return null;
  const what = s.what?.value;
  const facts = !!(s.what || s.when || s.where);
  return (
    <section className="card reveal overflow-hidden" aria-label="What happened, from the documents">
      <div className="px-5 pt-4 pb-4">
        <h3 className="flex items-center gap-2 text-[13.5px] font-semibold text-fg">
          <FileText className="size-4 text-fg-3" aria-hidden /> What happened, from the documents
        </h3>
        {facts && (
          <p className="mt-2.5 text-[15px] leading-[1.65] text-pretty text-fg">
            {s.what && <Fact f={s.what}>{cap(what?.toLowerCase().includes("loss") ? what : `${what} loss`)}</Fact>}
            {s.when && (
              <>
                {s.what ? " on " : "Loss on "}
                <Fact f={s.when}>{s.when.value}</Fact>
              </>
            )}
            {s.where && (
              <>
                {s.what || s.when ? ", at " : "At "}
                <Fact f={s.where}>{s.where.value}</Fact>
              </>
            )}
            .
            {s.cause && (
              <>
                {" "}
                The documents give the cause as <Fact f={s.cause}>“{s.cause.value}”</Fact>.
              </>
            )}
          </p>
        )}
        {s.quotes.length > 0 && (
          <div className="mt-3 space-y-3 border-l-2 border-line pl-3.5">
            {s.quotes.map((q) => (
              <Quote key={q.key} q={q} hint={false} />
            ))}
          </div>
        )}
        {!facts && !s.quotes.length && <p className="mt-2 text-[13.5px] text-fg-2">The documents read so far do not say what happened.</p>}
      </div>
      {ctx.counts && (
        <div className="grid grid-cols-1 gap-2 border-t border-line bg-surface px-5 py-3.5 sm:grid-cols-3">
          <Count n={counts.match} one="photo matches the texts" many="photos match the texts" tone="var(--ok, #0d7a4e)" onClick={() => first("match") && onPick(first("match")!)} />
          <Count n={counts.decide} one="photo for you to decide" many="photos for you to decide" tone="#b7791f" onClick={() => first("decide") && onPick(first("decide")!)} />
          <Count
            n={counts.unphotographed}
            one="thing said in a document, no photo"
            many="things said in a document, no photo"
            tone="var(--fg2)"
            pressed={missing}
            onClick={() => setMissing(!missing)}
          />
        </div>
      )}
      {missing && (ctx.unphotographed?.length ?? 0) > 0 && (
        <ul className="anim-fade divide-y divide-line border-t border-line">
          {ctx.unphotographed!.map((q) => (
            <li key={`${q.key}-${q.part}`} className="grid gap-x-4 gap-y-1 px-5 py-3 sm:grid-cols-[9rem_minmax(0,1fr)]">
              <span className="text-[12.5px] font-medium text-fg-2">
                {cap(q.part_label)}
                {q.place && <span className="block font-normal text-fg-3">{q.place}</span>}
              </span>
              <Quote q={q} hint={false} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- one photo: the AI sees | the documents say */

const PLACE_HOW: Record<string, string> = {
  cited: "a document names this photo",
  "best fit": "the documents' words fit this room best",
  seen: "the room the photo shows, by the photo model",
};

function Row({ row, multi, onSpot, onZoom }: { row: CtxRowT; multi: boolean; onSpot: (i: number | null) => void; onZoom: (i: number) => void }) {
  const [more, setMore] = useState(false);
  const sp = row.spot;
  const i = sp.observations[0] ?? null;
  const [lead, ...rest] = row.quotes;
  const l = LABEL[row.label] ?? LABEL.photo_only;
  return (
    <li className="grid gap-x-5 gap-y-2.5 px-5 py-3.5 sm:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
      <button
          type="button"
          onMouseEnter={() => onSpot(i)}
          onMouseLeave={() => onSpot(null)}
          onFocus={() => onSpot(i)}
          onBlur={() => onSpot(null)}
          onClick={() => i !== null && onZoom(i)}
          title="Show this area on the photo"
          className="-mx-2 -my-1 flex min-w-0 items-start gap-2.5 self-start rounded-lg px-2 py-1 text-left transition-colors hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-accent"
        >
          {multi && sp.letter && (
            <span className="mt-px grid size-5 shrink-0 place-items-center rounded-md bg-fg text-[11px] font-semibold text-surface">{sp.letter}</span>
          )}
          <span className="min-w-0">
            <span className="block text-[13.5px] font-medium text-fg">
              {cap(sp.damage_label)} on the {sp.part_label}
            </span>
            <span className={cx("mt-0.5 flex items-center gap-1 text-[11.5px]", sp.check === "unsure" ? "text-warn" : "text-fg-3")}>
              {sp.check === "kept" ? <Check className="size-3" aria-hidden /> : sp.check === "unsure" ? <CircleDashed className="size-3" aria-hidden /> : null}
              {sp.check === "kept" ? "Confirmed close up" : sp.check === "unsure" ? "Not confirmed close up" : sp.severity ? cap(sp.severity) : ""}
            </span>
          </span>
      </button>
      <div className="min-w-0 space-y-2">
        <Pill tone={l.tone} className="gap-1">
          {l.icon}
          {row.label_text}
        </Pill>
        {lead ? (
          <Quote q={lead} />
        ) : (
          <p className="text-[12.5px] text-fg-3">
            {row.label === "light"
              ? "A light mark: light marks rarely match a document's text, so none is put beside it."
              : "No document names this damage on this part in the photo's room."}
          </p>
        )}
        {row.label === "maybe" && <p className="text-[11.5px] text-fg-3">A repair line for this damage, but no document ties it to this photo's room: you decide if it is the same spot.</p>}
        {rest.length > 0 && (
          <>
            <button
              type="button"
              onClick={() => setMore(!more)}
              aria-expanded={more}
              className="link inline-flex items-center gap-1 text-[12px] font-medium"
            >
              {more ? "Fewer" : `${rest.length} more from the documents`}
              <ChevronDown className={cx("size-3.5 transition-transform", more && "rotate-180")} aria-hidden />
            </button>
            {more && (
              <div className="anim-fade space-y-2.5 border-l-2 border-line pl-3">
                {rest.map((q) => (
                  <Quote key={q.key} q={q} />
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </li>
  );
}

export function PhotoContextRows({
  pc,
  multi,
  onSpot,
  onZoom,
}: {
  pc: PhotoCtxT;
  multi: boolean;
  onSpot: (i: number | null) => void;
  onZoom: (i: number) => void;
}) {
  const place = pc.place.label;
  return (
    <section className="card mt-4 overflow-hidden" aria-label="What the AI sees and what the documents say">
      {(place || pc.named.length > 0) && (
        <div className="space-y-2.5 border-b border-line px-5 py-3.5">
          {place && (
            <p className="flex items-center gap-1.5 text-[12.5px] text-fg-2">
              <MapPin className="size-3.5 text-fg-3" aria-hidden />
              <span className="font-medium text-fg">{place}</span>
              {pc.place.how && <span className="text-fg-3">· {PLACE_HOW[pc.place.how] ?? "from the documents"}</span>}
            </p>
          )}
          {pc.named.map((q) => (
            <div key={q.key} className="flex items-start gap-2">
              <span className="mt-0.5 shrink-0 text-[11.5px] font-medium tracking-wide text-fg-3 uppercase">Named</span>
              <Quote q={q} hint={false} />
            </div>
          ))}
        </div>
      )}
      <div className="hidden grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] gap-x-5 border-b border-line bg-surface-2 px-5 py-2 text-[11.5px] font-semibold tracking-wide text-fg-3 uppercase sm:grid">
        <span>The AI sees</span>
        <span>The documents say</span>
      </div>
      {pc.rows.length ? (
        <ul className="divide-y divide-line">
          {pc.rows.map((r, n) => (
            <Row key={`${r.spot?.observations.join() ?? "t"}-${n}`} row={r} multi={multi} onSpot={onSpot} onZoom={onZoom} />
          ))}
        </ul>
      ) : (
        <p className="px-5 py-4 text-[13px] text-fg-2">The AI marked no damage on this photo{pc.named.length ? ", and the text that names it gives none." : "."}</p>
      )}
      <p className="border-t border-line px-5 py-2.5 text-[11.5px] text-fg-3">
        Labels compare the photo reading with the documents' own words. Photo readings describe visible damage only: never cause, coverage or safety.
      </p>
    </section>
  );
}
