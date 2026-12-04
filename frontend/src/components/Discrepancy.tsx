import { useEffect, useRef, type ReactNode } from "react";
import { Link, useLocation } from "react-router";
import { ArrowUpRight, Camera, Files, Maximize2 } from "lucide-react";
import { money, plural, titleCase } from "../format";
import { plainKey } from "../navstate";
import type { DiscCardT, DiscPhotoT, DiscSideT, DiscViewT } from "../types/discrepancies";
import { Steps } from "./Compare";
import { ProofChip, useEvidence } from "./Evidence";
import { EvidenceCrop } from "./EvidenceCrop";
import { prefersReducedMotion, vars } from "./motion";
import { FindingActions } from "./review";
import { NeedBlock } from "./StageScreen";
import { Disclosure, Pill, cx } from "./ui";

/* disc-v1 (1 Dec 2026): where the file disagrees with itself, side by side, for a person to decide on Supporting. A
 * photo against the text about it ("the text says replace the whole door, the photo shows a small stain"), or two
 * documents that describe the damage, its cause or the reports differently. Layout A (the user's choice): "The file
 * says" next to "The photo shows"; on a phone they stack with the photo first. The answer and the decision come
 * first; what a photo cannot show is folded. A card raised before disc-v1 shows its own title, detail and source. */

const photoSrc = (documentId: string) => `/files/documents/${documentId}/pages/1`;
const share = (s: number) => (s < 0.01 ? "under 1%" : `about ${Math.round(s * 100)}%`);

/* Keyboard (QOL, 1 Dec): once a card is selected (clicked, tabbed to, or the next one after a decision), J and K step
 * through the cards and O opens its photo or page. J and K step through claims everywhere else (ClaimPager), so they
 * only change meaning while a card has the focus. */
const CARD = "[data-disc]";
const cardsIn = (list: HTMLElement) => Array.from(list.querySelectorAll<HTMLElement>(`:scope > ${CARD}`));

function focusCard(el: HTMLElement | null | undefined) {
  if (!el) return;
  el.focus({ preventScroll: true });
  el.scrollIntoView({ block: "nearest", behavior: prefersReducedMotion() ? "auto" : "smooth" });
}

/** After a decision the card leaves the list: the next one (or the one before, at the end) takes the focus. */
function advanceFrom(me: HTMLElement | null) {
  const list = me?.parentElement;
  if (!me || !list) return;
  const cards = cardsIn(list);
  const i = cards.indexOf(me);
  focusCard(cards[i + 1] ?? cards[i - 1]);
}

function useCardKeys(listRef: { current: HTMLElement | null }) {
  useEffect(() => {
    // on document, so it runs before the claim pager's window listener and can keep J and K for itself
    const fn = (e: KeyboardEvent) => {
      const k = e.key.toLowerCase();
      if ((k !== "j" && k !== "k" && k !== "o") || e.shiftKey || !plainKey(e)) return;
      const list = listRef.current;
      const cur = (document.activeElement as HTMLElement | null)?.closest<HTMLElement>(CARD);
      if (!list || !cur || cur.parentElement !== list) return;
      e.preventDefault();
      if (k === "o") {
        // the photo when the card has one, else the first document's page
        (cur.querySelector<HTMLButtonElement>("button[data-proof]") ?? cur.querySelector<HTMLButtonElement>("[data-proof] button"))?.click();
        return;
      }
      const cards = cardsIn(list);
      focusCard(cards[cards.indexOf(cur) + (k === "j" ? 1 : -1)]);
    };
    document.addEventListener("keydown", fn);
    return () => document.removeEventListener("keydown", fn);
  }, [listRef]);
}

/** A link to #d-<finding id> (a Brief card, a shared link) opens that card: scrolled to and selected. */
function useDeepLink(ready: boolean) {
  const { hash } = useLocation();
  useEffect(() => {
    if (!ready || !hash.startsWith("#d-")) return;
    const el = document.getElementById(hash.slice(1));
    if (!el) return;
    el.focus({ preventScroll: true });
    el.scrollIntoView({ block: "center", behavior: prefersReducedMotion() ? "auto" : "smooth" });
    el.setAttribute("data-lit", "");
    const t = window.setTimeout(() => el.removeAttribute("data-lit"), 2400);
    return () => window.clearTimeout(t);
  }, [ready, hash]);
}

/** The photo's measures in words: "Minor damage · about 4% of the door · whole door in frame". */
function photoFacts(p: DiscPhotoT): string[] {
  const item = p.item ?? "item";
  return [
    p.severity ? `${titleCase(p.severity)} damage` : null,
    p.share !== null && p.share !== undefined ? `${share(p.share)} of the ${item}` : null,
    p.whole === true ? `whole ${item} in frame` : p.whole === false ? `only part of the ${item} in frame` : null,
  ].filter((x): x is string => !!x);
}

function KindChip({ kind }: { kind: DiscCardT["kind"] }) {
  return kind === "photo_text" ? (
    <span className="inline-flex h-[22px] items-center gap-1 rounded-md bg-warn-soft px-1.5 text-[11.5px] font-medium text-warn">
      <Camera className="size-3.5" aria-hidden /> Photo vs text
    </span>
  ) : (
    <span className="inline-flex h-[22px] items-center gap-1 rounded-md bg-accent-soft px-1.5 text-[11.5px] font-medium text-accent">
      <Files className="size-3.5" aria-hidden /> Documents disagree
    </span>
  );
}

function SideHead({ eyebrow, label, tone, proof }: { eyebrow: string; label?: string | null; tone: "file" | "photo"; proof?: ReactNode }) {
  return (
    <header className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
      <span
        className={cx(
          "rounded-md px-1.5 py-0.5 text-[10.5px] font-semibold tracking-[0.06em] uppercase",
          tone === "photo" ? "bg-warn-soft text-warn" : "bg-surface-3 text-fg-2",
        )}
      >
        {eyebrow}
      </span>
      {label && <span className="min-w-0 truncate text-[12.5px] text-fg-3">{label}</span>}
      {proof && <span className="ml-auto">{proof}</span>}
    </header>
  );
}

/** What a document says: its words (clipped), its values, a note, and its page one click away. */
function TextSide({ s, eyebrow }: { s: DiscSideT; eyebrow: string }) {
  const label = s.label && s.label !== s.role ? s.label : null;
  return (
    <section aria-label={`${eyebrow}${label ? `, ${label}` : ""}`} className="flex min-w-0 flex-col gap-2.5 rounded-2xl bg-surface-2 p-3.5 ring-1 ring-line sm:p-4">
      <SideHead
        eyebrow={eyebrow}
        label={label}
        tone="file"
        proof={
          <span data-proof>
            <ProofChip refs={s.refs} documentId={s.document_id} title={s.label} detail={s.quote} className="max-md:hit-44" />
          </span>
        }
      />
      {s.quote && <blockquote className="border-l-2 border-line-2 pl-3 text-[14px] leading-snug text-pretty text-fg">“{s.quote}”</blockquote>}
      {s.values.length > 0 && (
        <dl className="divide-y divide-line rounded-xl bg-surface ring-1 ring-line">
          {s.values.map((x) => (
            <div key={x.label} className="flex items-center gap-3 px-3 py-2">
              <dt className="w-28 shrink-0 text-[12px] text-fg-3">{x.label}</dt>
              <dd className={cx("min-w-0 flex-1 truncate text-[13.5px] text-fg", x.money && "num font-medium")}>{x.value ? (x.money ? money(x.value, true) : x.value) : "—"}</dd>
            </div>
          ))}
        </dl>
      )}
      {s.note && <p className="text-[13px] text-pretty text-fg-2">{s.note}</p>}
      {!s.quote && !s.values.length && !s.note && <p className="text-[13px] text-fg-3">Open the page to read it.</p>}
    </section>
  );
}

/** What the photo shows: the photo with the damage boxed and the whole item outlined, then the reading in words. */
function PhotoSide({ s, p, eyebrow }: { s: DiscSideT; p: DiscPhotoT; eyebrow: string }) {
  const show = useEvidence();
  const facts = photoFacts(p);
  const open = () => show({ refs: s.refs.length ? s.refs : [{ document_id: p.document_id, page: 1 }], documentId: p.document_id, title: s.label, detail: s.quote });
  return (
    // on a phone the photo comes first (the user's choice, 1 Dec)
    <section aria-label={`${eyebrow}, ${s.label}`} className="flex min-w-0 flex-col gap-2.5 rounded-2xl bg-surface-2 p-3.5 ring-1 ring-line max-md:order-first sm:p-4">
      <SideHead eyebrow={eyebrow} label={s.label} tone="photo" />
      <button
        type="button"
        data-proof
        onClick={open}
        className="group/ph press relative block w-full rounded-xl text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
        aria-label={`Open ${s.label} full size`}
      >
        <EvidenceCrop src={photoSrc(p.document_id)} box={p.box} region={p.item_box} outline={p.item_box} alt={s.quote ?? s.label} pad={p.item_box ? 0.12 : 0.6} />
        <span className="pointer-events-none absolute top-2 right-2 grid size-8 place-items-center rounded-full bg-navy-950/70 text-white opacity-0 ring-1 ring-white/15 transition-opacity group-hover/ph:opacity-100 group-focus-visible/ph:opacity-100 max-md:opacity-100">
          <Maximize2 className="size-4" aria-hidden />
        </span>
      </button>
      {s.quote && <p className="text-[13.5px] leading-snug text-pretty text-fg">{s.quote}</p>}
      {facts.length > 0 && <p className="text-[12.5px] text-fg-3">{facts.join(" · ")}</p>}
      {s.note && <p className="text-[13px] text-pretty text-fg-2">{s.note}</p>}
    </section>
  );
}

/** One side of a two-sided card: a photo with its boxes, or what a document says. Also used by Estimate > Rooms. */
export function Side({ s, kind, item }: { s: DiscSideT; kind: DiscCardT["kind"]; item?: DiscPhotoT | null }) {
  if (s.photo) {
    // the whole-item reading of the same photo (a merged card) lends its item outline and share
    const p = item && !s.photo.item_box ? { ...s.photo, item_box: item.item_box, share: item.share, whole: item.whole, item: item.item } : s.photo;
    return <PhotoSide s={s} p={p} eyebrow="The photo shows" />;
  }
  return <TextSide s={s} eyebrow={kind === "photo_text" ? "The file says" : `${s.role} says`} />;
}

const photoOf = (c: DiscCardT) => c.compare?.right?.photo ?? c.compare?.left?.photo ?? null;

/** A card raised before disc-v1: its title, detail and source. */
function Fallback({ c }: { c: DiscCardT }) {
  const f = c.finding;
  return (
    <div className="mt-2 flex flex-wrap items-start gap-x-3 gap-y-1.5">
      {f.detail && <p className="min-w-0 flex-1 basis-[280px] text-[13px] leading-snug text-pretty text-fg-2">{f.detail}</p>}
      <ProofChip refs={f.refs} title={f.title} detail={f.detail} className="max-md:hit-44" />
    </div>
  );
}

/** Another reading on the same card (the same photo, or the same topic between documents), decided on its own. */
function Also({ a, claimId, onDecided }: { a: DiscCardT; claimId: string; onDecided?: () => void }) {
  const p = photoOf(a);
  const facts = p ? photoFacts(p) : [];
  const photo = a.kind === "photo_text";
  const refs = a.compare ? [...a.compare.left.refs, ...a.compare.right.refs] : a.finding.refs;
  return (
    <div className="mt-3 rounded-xl bg-surface-2 px-3.5 py-3 ring-1 ring-line">
      <div className="flex items-center gap-2">
        <span className="text-[11px] font-medium tracking-[0.06em] text-fg-3 uppercase">{photo ? "Also about this photo" : "Also on this topic"}</span>
        {/* decided while the card's other reading is still open: it stays here, with its decision and Reopen */}
        {!a.open && <Pill status={a.finding.status} />}
        {!photo && refs.length > 0 && (
          <span className="ml-auto">
            <ProofChip refs={refs} title={a.topic} detail={a.answer} className="max-md:hit-44" />
          </span>
        )}
      </div>
      {/* the same topic by construction when it is a difference between documents: said once, on the card */}
      {photo && <div className="mt-1 text-[13.5px] font-medium text-fg">{a.topic}</div>}
      <p className={cx("text-[13px] text-fg-2", !photo && "mt-1")}>
        {a.answer}
        {facts.length > 0 && <span className="text-fg-3"> · {facts.join(" · ")}</span>}
      </p>
      {!a.open && a.finding.disposition && (
        <p className="mt-0.5 text-[12.5px] text-pretty text-fg-3">
          {a.finding.disposition.by}
          {a.finding.disposition.reason ? `: ${a.finding.disposition.reason}` : ""}
        </p>
      )}
      {a.can_act && <FindingActions f={a.finding} claimId={claimId} onDecided={onDecided} />}
    </div>
  );
}

function Locked({ c, locked }: { c: DiscCardT; locked: boolean }) {
  return (
    <p className="mt-2.5 text-[12.5px] text-fg-3">
      {locked ? "The claim is closed and locked." : `Your role cannot decide this here. It is decided in ${c.stage_label}.`}
    </p>
  );
}

export function DiscrepancyCard({ c, claimId, locked, i = 0 }: { c: DiscCardT; claimId: string; locked: boolean; i?: number }) {
  const f = c.finding;
  const cmp = c.compare;
  const item = c.also.map(photoOf).find((p) => p?.item_box) ?? null;
  const ref = useRef<HTMLLIElement>(null);
  // decide and move on: the card's last open decision moves the focus to the next card
  const openLeft = [c, ...c.also].filter((x) => x.open).length;
  const onDecided = () => openLeft <= 1 && advanceFrom(ref.current);
  return (
    <li
      ref={ref}
      id={`d-${c.id}`}
      tabIndex={-1}
      data-disc={c.id}
      aria-label={`${c.kind === "photo_text" ? "Photo vs text" : "Documents disagree"}: ${c.topic}`}
      className="disc-card reveal scroll-mt-24 px-5 py-4 outline-none sm:px-6"
      style={vars({ "--i": Math.min(i, 10) })}
    >
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
        <KindChip kind={c.kind} />
        <Link to={`/claims/${claimId}/${c.stage_route}`} className="press inline-flex h-[22px] items-center gap-0.5 rounded-md px-1.5 text-[11.5px] font-medium text-fg-3 ring-1 ring-line hover:bg-surface-2 hover:text-fg max-md:hit-44">
          {c.stage_label} <ArrowUpRight className="size-3" aria-hidden />
        </Link>
        {f.amount && <span className="num text-[12.5px] font-medium text-fg-2">{money(f.amount, true)}</span>}
        {!c.open && <Pill status={f.status} />}
      </div>
      <h4 className="mt-2 text-[14.5px] leading-snug font-semibold text-pretty text-fg">{c.topic}</h4>
      {c.answer !== c.topic && <p className="mt-0.5 text-[13.5px] leading-snug text-pretty text-fg-2">{c.answer}</p>}
      {cmp ? (
        <div className="mt-3 grid items-start gap-3 md:grid-cols-2">
          <Side s={cmp.left} kind={c.kind} item={item} />
          <Side s={cmp.right} kind={c.kind} item={item} />
        </div>
      ) : (
        <Fallback c={c} />
      )}
      {cmp && cmp.steps.length > 0 && (
        <div className="mt-3">
          <Steps steps={cmp.steps} />
        </div>
      )}
      {c.cant_show && (
        <Disclosure plain title="What a photo can't show" className="mt-1.5" bodyClassName="pt-0 pb-1">
          <p className="pl-7 text-[13px] text-pretty text-fg-2">{c.cant_show}</p>
        </Disclosure>
      )}
      {/* each decision sits under its own reading: the card's first, then each merged reading in its box */}
      {c.can_act ? <FindingActions f={f} claimId={claimId} onDecided={onDecided} /> : c.open && <Locked c={c} locked={locked} />}
      {c.also.map((a) => (
        <Also key={a.id} a={a} claimId={claimId} onDecided={onDecided} />
      ))}
    </li>
  );
}

/** A decided card, one line: what it was, the decision and its reason, and Reopen. */
function DecidedRow({ c, claimId }: { c: DiscCardT; claimId: string }) {
  const f = c.finding;
  return (
    <li id={`d-${c.id}`} tabIndex={-1} className="scroll-mt-24 px-5 py-3 outline-none sm:px-6">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <KindChip kind={c.kind} />
        <span className="min-w-0 flex-1 basis-[220px] text-[13.5px] font-medium text-pretty text-fg">{c.topic}</span>
        <Pill status={f.status} />
      </div>
      {f.disposition && (
        <p className="mt-1 text-[12.5px] text-pretty text-fg-3">
          {f.disposition.by}
          {f.disposition.reason ? `: ${f.disposition.reason}` : ""}
        </p>
      )}
      {c.can_act && <FindingActions f={f} claimId={claimId} />}
      {/* the card's other readings, each with its own decision and Reopen */}
      {c.also.map((a) => (
        <div key={a.id} className="mt-2 border-l-2 border-line pl-3">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="min-w-0 flex-1 basis-[200px] text-[13px] text-pretty text-fg-2">{a.kind === "photo_text" ? a.topic : a.answer}</span>
            <Pill status={a.finding.status} />
          </div>
          {a.finding.disposition && (
            <p className="mt-0.5 text-[12.5px] text-pretty text-fg-3">
              {a.finding.disposition.by}
          {a.finding.disposition.reason ? `: ${a.finding.disposition.reason}` : ""}
            </p>
          )}
          {a.can_act && <FindingActions f={a.finding} claimId={claimId} />}
        </div>
      ))}
    </li>
  );
}

export function DecidedFold({ cards, claimId, plain }: { cards: DiscCardT[]; claimId: string; plain?: boolean }) {
  if (!cards.length) return null;
  return (
    <Disclosure plain={plain} title={`Decided (${cards.length})`} summary="Reopen one to decide it again" className={plain ? "px-4 sm:px-5" : undefined} bodyClassName={plain ? "pt-0 pb-1" : "p-0"}>
      <ul className="divide-y divide-line">
        {cards.map((c) => (
          <DecidedRow key={c.id} c={c} claimId={claimId} />
        ))}
      </ul>
    </Disclosure>
  );
}

/** The differences that stay on their own pages (the user's choice, 1 Dec): one line, a link each. */
export function Elsewhere({ v, claimId, className }: { v: DiscViewT; claimId: string; className?: string }) {
  if (!v.elsewhere.length) return null;
  return (
    <p className={cx("flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12.5px] text-fg-3", className)}>
      <span>Other differences are decided on their own pages:</span>
      {v.elsewhere.map((e) => (
        <Link key={e.label} to={`/claims/${claimId}/${e.stage_route}`} className="link inline-flex items-center gap-0.5">
          {e.label} ({e.count}) <ArrowUpRight className="size-3" aria-hidden />
        </Link>
      ))}
    </p>
  );
}

/** The answer line: "1 photo differs from the file · 2 differences between documents · 0 of 3 decided" (cards for the
 * first two, decisions for the last: a card that merges two readings carries two decisions). */
export function discAnswer(v: DiscViewT): string {
  const n = v.counts;
  const done = n.decided_findings ?? n.decided;
  return [
    n.photo_text > 0 && (n.photo_text === 1 ? "1 photo differs from the file" : `${n.photo_text} photos differ from the file`),
    n.text_text > 0 && plural(n.text_text, "difference") + " between documents",
    `${done} of ${n.open_findings + done} decided`,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** "Discrepancies to decide", the first block of Needs you on Supporting. */
export function DiscrepancyBlock({ v, claimId, i = 0 }: { v: DiscViewT; claimId: string; i?: number }) {
  const list = useRef<HTMLUListElement>(null);
  useCardKeys(list);
  useDeepLink(true);
  return (
    <NeedBlock title="Discrepancies to decide" count={v.counts.open_findings} i={i}>
      <p className="-mt-1 px-5 pb-1 text-[13px] text-fg-2 sm:px-6 sm:pl-[47px]">{discAnswer(v)}</p>
      <ul ref={list} aria-label="Discrepancies to decide" className="divide-y divide-line">
        {v.open.map((c, j) => (
          <DiscrepancyCard key={c.id} c={c} claimId={claimId} locked={v.locked} i={i + j} />
        ))}
      </ul>
      {(v.decided.length > 0 || v.elsewhere.length > 0) && (
        <div className="border-t border-line pb-2">
          <DecidedFold cards={v.decided} claimId={claimId} plain />
          <Elsewhere v={v} claimId={claimId} className="px-5 pt-1.5 sm:px-6" />
        </div>
      )}
    </NeedBlock>
  );
}
