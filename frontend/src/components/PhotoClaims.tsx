import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Link } from "react-router";
import { Ban, Check, ChevronDown, Copy, Focus, Layers, Quote, RefreshCw, RotateCcw } from "lucide-react";
import { api } from "../api";
import { usePhotoEvidence, useRefreshClaim, useReview } from "../hooks";
import type { PhotoClaimT, PhotoEvidenceT, PhotoSetT, PhotoVerdict, Ref } from "../types";
import { SourceButton } from "./Evidence";
import { Skeleton, vars } from "./motion";
import { ReviewPill } from "./review";
import { btnClass, Button, cx, errText, Pill, ReasonModal, Spinner, toast, type Tone } from "./ui";

/** Verdict words: what the photo shows against what a text says. Prompts for review, never findings. A fit is a
 *  model's reading, never a confirmation (1 Dec 2026): on the held-out photos, 21 of the 109 statements the live check
 *  read as fitting were wrong. Both fits ("Seems to match", "Nothing seen") are blue, the colour of information, not
 *  the green of a person's decision ("teal" is drawn green, ui.tsx TONES). */
const FIT_HINT =
  "The model read the photo as showing what the text says. Not a confirmation: in testing, about 1 in 5 statements it read as fitting were wrong. Look at the photo before relying on it.";
export const VERDICT: Record<PhotoVerdict, { tone: Tone; label: string; hint: string }> = {
  supported: { tone: "blue", label: "Seems to match", hint: FIT_HINT },
  partly_supported: { tone: "amber", label: "Partly", hint: "The photo shows part of what the text says, or less of it." },
  not_supported: {
    tone: "orange",
    label: "Photo differs",
    hint: "The photo differs from what the text says. A prompt for a person to look, not a finding.",
  },
  cannot_tell: { tone: "slate", label: "Can't tell", hint: "The photo cannot settle it: too small, too far, too dark or the answers are not clear." },
  consistent: {
    tone: "blue",
    label: "Nothing seen",
    hint: "The text says something is not there, and the part is in view with none of it seen. Not a confirmation.",
  },
  not_in_photo: { tone: "slate", label: "Not in this photo", hint: "The part the text names is not in view in this photo." },
  not_checked: {
    tone: "slate",
    label: "Not checkable",
    hint: "Not a thing a photo can show (a cause, a date, a measurement, who did what), or the text could not be read with certainty.",
  },
};
const ORDER: PhotoVerdict[] = ["not_supported", "partly_supported", "cannot_tell", "not_in_photo", "supported", "consistent", "not_checked"];

/** The refs of a claim, or its text's own place when the claim carries none. */
const refsOf = (c: PhotoClaimT): Ref[] =>
  c.refs?.length
    ? c.refs
    : c.source.document_id && c.source.page
      ? [{ document_id: c.source.document_id, page: c.source.page, lines: c.source.lines, bbox: c.source.bbox }]
      : [];

export function VerdictPill({ v, className }: { v: PhotoVerdict | null; className?: string }) {
  if (!v) return <Pill tone="slate">Not checked</Pill>;
  const m = VERDICT[v];
  return (
    <span title={m.hint} className={className}>
      <Pill tone={m.tone} dot>
        {m.label}
      </Pill>
    </span>
  );
}

function Counts({ p }: { p: PhotoEvidenceT }) {
  const shown = ORDER.filter((v) => (p.counts[v] ?? 0) > 0);
  if (!shown.length) return null;
  return (
    <div className="flex flex-wrap gap-1">
      {shown.map((v) => (
        <span key={v} title={VERDICT[v].hint}>
          <Pill tone={VERDICT[v].tone}>
            <span className="tabular">{p.counts[v]}</span> {VERDICT[v].label.toLowerCase()}
          </Pill>
        </span>
      ))}
    </div>
  );
}

function ClaimRow({ c, i, lit, onLight }: { c: PhotoClaimT; i: number; lit: boolean; onLight: (b: number[] | null) => void }) {
  const on = () => onLight(c.box ?? null);
  const off = () => onLight(null);
  return (
    <li
      tabIndex={c.box ? 0 : -1}
      onMouseEnter={on}
      onMouseLeave={off}
      onFocus={on}
      onBlur={off}
      style={vars({ "--i": Math.min(i, 8) })}
      className={cx(
        "reveal rounded-lg px-3 py-2.5 transition-[box-shadow,background-color] duration-200 outline-none focus-visible:shadow-[0_0_0_2px_var(--ac)]",
        lit ? "bg-accent-soft shadow-[0_0_0_1px_color-mix(in_oklab,var(--ac)_30%,transparent)]" : "bg-surface shadow-[0_0_0_1px_var(--bd)] hover:shadow-[0_0_0_1px_var(--bd2)]",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 text-[12px] font-medium text-fg-2">
          {c.component_label ?? "Damage"}
          {c.box && (
            <span className="ml-1.5 inline-flex items-center gap-0.5 font-normal text-fg-3" title="Hover to see the region on the photo">
              <Focus className="size-3" aria-hidden /> on the photo
            </span>
          )}
        </div>
        <VerdictPill v={c.verdict} className="shrink-0" />
      </div>
      <dl className="mt-1.5 space-y-1.5 text-sm">
        <div>
          <dt className="text-[11.5px] text-fg-3">Text says</dt>
          <dd className="font-medium text-fg">{c.asserted_text}</dd>
          {c.quote && (
            <dd className="mt-0.5 flex items-start gap-1 text-xs text-fg-3 italic">
              <Quote className="mt-0.5 size-3 shrink-0 opacity-60" aria-hidden />
              <span className="line-clamp-2">{c.quote}</span>
            </dd>
          )}
        </div>
        <div>
          <dt className="text-[11.5px] text-fg-3">Photo shows</dt>
          <dd className="text-fg">{c.observed || "—"}</dd>
          {c.why && <dd className="mt-0.5 text-xs text-fg-2">{c.why}</dd>}
        </div>
      </dl>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <SourceButton refs={refsOf(c)} title={c.source.document_name ?? "Text"} value={c.quote ?? c.asserted_text} label={c.source.document_name ?? undefined} />
        {c.needs_review && <ReviewPill status={c.review_status} needs />}
      </div>
    </li>
  );
}

/* ---------- claims-v2 (mode "v5", 28 Nov 2026): the answer first, flagged statements open with their proof ---------- */

const MAX_OPEN = 3;
const plural = (n: number, one: string, many: string) => (n === 1 ? one : many);
/** "P21" -> "21" for a sentence; other prefixes keep theirs. */
const keyText = (k: string) => (/^P\d+$/.test(k) ? k.slice(1) : k);
const listText = (ks: string[]) => (ks.length > 1 ? `${ks.slice(0, -1).join(", ")} and ${ks[ks.length - 1]}` : ks.join(""));
const whereText = (c: PhotoClaimT) => [c.source.document_name, c.source.page ? `p. ${c.source.page}` : null].filter(Boolean).join(" · ");
const SET_TONE: Record<string, Tone> = { set_supported: "blue", set_not_supported: "orange", set_cannot_tell: "slate", set_pending: "slate" };
/** The server's set label for a fit says "The photos show it" (vision/claim_check.py, kept as tested): softened here. */
const SET_LABEL: Record<string, string> = { set_supported: "The photos seem to match" };

/** The answers a verdict rests on: questions built by code, never carrying the file's words. */
function Proof({ c }: { c: PhotoClaimT }) {
  if (!c.proof?.length) return null;
  return (
    <div className="mt-2 rounded-md bg-surface-2 px-2.5 py-2 text-xs shadow-[0_0_0_1px_var(--bd)]">
      <div className="mb-1 font-medium text-fg-2">Asked without the file's words</div>
      <ul className="space-y-0.5">
        {c.proof.map((x, k) => (
          <li key={k} className="flex items-baseline justify-between gap-3">
            <span className="min-w-0 text-fg-2">{x.q}</span>
            <span className="shrink-0 font-medium text-fg tabular">
              {x.a}
              {x.p != null && <span className="ml-1 font-normal text-fg-3">{x.p.toFixed(2)}</span>}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A statement the photo differs from: the quote and its source, what was seen, the proof, and the review buttons. */
function FlagRow({ c, i, claimId, lit, onLight }: { c: PhotoClaimT; i: number; claimId: string; lit: boolean; onLight: (b: number[] | null) => void }) {
  const review = useReview(claimId);
  const [notIssue, setNotIssue] = useState(false);
  const doing = (a: string) => review.isPending && review.variables?.action === a;
  const on = () => onLight(c.box ?? null);
  const off = () => onLight(null);
  return (
    <li
      tabIndex={0}
      onMouseEnter={on}
      onMouseLeave={off}
      onFocus={on}
      onBlur={off}
      style={vars({ "--i": Math.min(i, 8) })}
      className={cx(
        "reveal rounded-lg px-3 py-2.5 transition-[box-shadow,background-color] duration-200 outline-none focus-visible:shadow-[0_0_0_2px_var(--ac)]",
        lit
          ? "bg-accent-soft shadow-[0_0_0_1px_color-mix(in_oklab,var(--ac)_30%,transparent)]"
          : "bg-surface shadow-[0_0_0_1px_var(--bd)] hover:shadow-[0_0_0_1px_var(--bd2)]",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 text-[11.5px] text-fg-3">
          {whereText(c) || "Text"}
          {c.box && (
            <span className="ml-1.5 inline-flex items-center gap-0.5" title="Hover to see the region on the photo">
              <Focus className="size-3" aria-hidden /> on the photo
            </span>
          )}
        </div>
        <VerdictPill v={c.verdict} className="shrink-0" />
      </div>
      <p className="mt-1 flex items-start gap-1 text-sm font-medium text-fg">
        <Quote className="mt-1 size-3 shrink-0 opacity-50" aria-hidden />
        <span>{c.quote ?? c.asserted_text}</span>
      </p>
      {c.observed && <p className="mt-1 text-sm text-fg-2">{c.observed}</p>}
      <Proof c={c} />
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <SourceButton refs={refsOf(c)} title={c.source.document_name ?? "Text"} value={c.quote ?? c.asserted_text} label={c.source.document_name ?? undefined} />
        {c.review_status === "unreviewed" ? (
          <>
            <Button size="sm" variant="secondary" loading={doing("accept")} disabled={review.isPending} onClick={() => review.mutate({ id: c.output_id, action: "accept" })}>
              <Check className="size-3.5" aria-hidden /> Looks right
            </Button>
            <Button size="sm" variant="ghost" disabled={review.isPending} onClick={() => setNotIssue(true)}>
              <Ban className="size-3.5" aria-hidden /> Not an issue
            </Button>
          </>
        ) : (
          <>
            <ReviewPill status={c.review_status} />
            <Button size="sm" variant="ghost" loading={doing("reset")} onClick={() => review.mutate({ id: c.output_id, action: "reset" })}>
              <RotateCcw className="size-3.5" aria-hidden /> Undo
            </Button>
          </>
        )}
      </div>
      <ReasonModal
        open={notIssue}
        title="Not an issue"
        description="Say why this needs no closer look, for example: the text was read wrongly, or the photo does show it. The check stays in the history and leaves the review queue."
        confirmLabel="Mark not an issue"
        busy={review.isPending}
        error={notIssue ? review.error : null}
        onClose={() => setNotIssue(false)}
        onSubmit={(reason) => review.mutate({ id: c.output_id, action: "reject", reason }, { onSuccess: () => setNotIssue(false) })}
      />
    </li>
  );
}

/** A folded statement: what the text says, its chip, and why. */
function QuietRow({ c, lit, onLight }: { c: PhotoClaimT; lit: boolean; onLight: (b: number[] | null) => void }) {
  const on = () => onLight(c.box ?? null);
  const off = () => onLight(null);
  const why = c.verdict === "not_checked" ? c.why_not || c.why : c.observed || c.why;
  return (
    <li
      tabIndex={c.box ? 0 : -1}
      onMouseEnter={on}
      onMouseLeave={off}
      onFocus={on}
      onBlur={off}
      className={cx("rounded-md px-2.5 py-2 text-xs outline-none focus-visible:shadow-[0_0_0_2px_var(--ac)]", lit ? "bg-accent-soft" : "bg-surface-2")}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="min-w-0 text-[12.5px] text-fg">{c.quote ?? c.asserted_text}</span>
        <SourceButton refs={refsOf(c)} title={c.source.document_name ?? "Text"} value={c.quote ?? c.asserted_text} />
      </div>
      {why && <div className="mt-0.5 text-fg-3">{why}</div>}
    </li>
  );
}

function SetLine({ s, here }: { s: PhotoSetT; here: string }) {
  const mine = s.per_photo[here] as PhotoVerdict | undefined;
  const together = s.scope !== "each";
  const absent = s.assertion === "absent";
  const how = !together
    ? absent
      ? "Each photo is checked on its own."
      : "Each photo must show it."
    : absent
      ? "Read as a set: one photo that plainly shows what the text says is not there differs from it."
      : "Read as a set: one photo that shows it is enough.";
  // A photo of a set read together is not a flag on its own: its "not_supported" says only what this photo shows.
  const mineText = !mine
    ? ""
    : together && mine === "not_supported"
      ? absent
        ? "it is seen here"
        : "not seen here"
      : (VERDICT[mine]?.label.toLowerCase() ?? mine);
  return (
    <li className="rounded-md bg-surface-2 px-2.5 py-2 text-xs shadow-[0_0_0_1px_var(--bd)]">
      <div className="flex items-start justify-between gap-2">
        <span className="inline-flex min-w-0 items-center gap-1 font-medium text-fg-2 [overflow-wrap:anywhere]">
          <Layers className="size-3.5 shrink-0" aria-hidden /> Photos {listText(s.photos.map(keyText))}
        </span>
        <span className="shrink-0" title={s.verdict === "set_supported" ? FIT_HINT : undefined}>
          <Pill tone={SET_TONE[s.verdict] ?? "slate"} dot>
            {SET_LABEL[s.verdict] ?? s.label}
          </Pill>
        </span>
      </div>
      <p className="mt-1 text-[12.5px] text-fg">{s.quote ?? s.says}</p>
      <div className="mt-0.5 text-fg-3">
        {how}
        {mineText ? ` This photo: ${mineText}.` : ""}
        {s.pending.length ? ` Waiting for ${s.pending.length} more ${plural(s.pending.length, "photo", "photos")}.` : ""}
      </div>
    </li>
  );
}

function PhotoClaimsV5({
  claimId,
  documentId,
  p,
  sets,
  lit,
  onLight,
  onCheck,
  checking,
}: {
  claimId: string;
  documentId: string;
  p: PhotoEvidenceT;
  sets: PhotoSetT[];
  lit: number[] | null;
  onLight: (b: number[] | null) => void;
  onCheck: () => void;
  checking: boolean;
}) {
  const [chip, setChip] = useState<PhotoVerdict | null>(null);
  const [more, setMore] = useState(false);
  // calm review (2 Dec 2026): only what differs shows; the statements that do not (the fits, what the photo cannot
  // settle, the set lines that are not flags) stay one click away, so every reading can still be checked
  const [quiet, setQuiet] = useState(false);
  const isLit = (c: PhotoClaimT) => !!lit && !!c.box && lit.join() === c.box.join();
  const inSet = (c: PhotoClaimT) => !!c.set_key && c.scope !== "each"; // read with the other photos, shown as a set line
  const flagged = p.claims.filter((c) => c.flag);
  const rest = p.claims.filter((c) => !c.flag && !inSet(c));
  const mySets = sets.filter((s) => s.members.includes(p.document_id) || s.members.includes(documentId));
  const setFlags = mySets.filter((s) => s.verdict === "set_not_supported" && s.scope !== "each");
  const otherSets = mySets.filter((s) => !setFlags.includes(s));
  // no number on the toggle: it opens set lines and unchecked statements too, which the panel's "n statements checked"
  // does not count, so a number there would read as a contradiction
  const nQuiet = rest.length + otherSets.length;
  const checkable = rest.filter((c) => c.verdict !== "not_checked");
  const fits = checkable.filter((c) => c.verdict === "supported" || c.verdict === "consistent");
  const chips = ORDER.filter((v) => rest.some((c) => c.verdict === v));
  const nDiff = flagged.length + setFlags.length;
  const canCheck = p.texts.length > 0 && !p.job && (p.check !== "full" || p.stale);
  // Statements read with other photos ("Photos 3-5 show ..."): this photo alone neither shows nor contradicts them, so
  // each counts once, as its set's answer (on the set line below). A set none of whose photos could show it is "not
  // checked", like a single statement. Until 1 Dec 2026 a photo with only set statements was headed "no statement".
  const setsHere = mySets.filter((s) => s.scope !== "each" && s.verdict !== "not_checked");
  const setFits = setsHere.filter((s) => s.verdict === "set_supported").length;
  const setWaits = setsHere.filter((s) => s.verdict === "set_pending").length;
  const setUnsettled = setsHere.length - setFits - setWaits; // set flags are counted in nDiff and answered first
  // (2 Dec 2026: no longer "…, below": the set lines that do not differ are folded with the other quiet statements)
  const setNote = setsHere.length ? `${setsHere.length} more ${plural(setsHere.length, "is", "are")} read with other photos` : "";
  const fitSub = "A model's reading, not a confirmation";

  let answer: { text: string; tone: string; sub?: string } | null = null;
  if (p.check === "full" && !p.job) {
    if (nDiff) answer = { text: `${nDiff} ${plural(nDiff, "statement differs", "statements differ")} from this photo`, tone: "text-warn" };
    else if (checkable.length && fits.length === checkable.length)
      answer = {
        text: checkable.length === 1 ? "The statement seems to match this photo" : `All ${checkable.length} statements seem to match this photo`,
        tone: "text-fg",
        sub: [fitSub, setNote].filter(Boolean).join(" · "),
      };
    else if (checkable.length)
      answer = {
        text: "No statement differs from this photo",
        tone: "text-fg",
        sub: [
          `${fits.length} ${plural(fits.length, "seems to match", "seem to match")}, ${checkable.length - fits.length} the photo cannot settle`,
          setNote,
        ]
          .filter(Boolean)
          .join(" · "),
      };
    else if (setsHere.length && setWaits === setsHere.length)
      answer = {
        text: setsHere.length === 1 ? "Its statement waits for the other photos in its set" : `Its ${setsHere.length} statements wait for the other photos in their sets`,
        tone: "text-fg-2",
      };
    else if (setsHere.length && setFits === setsHere.length)
      answer = {
        text: setsHere.length === 1 ? "The statement seems to match, read as a set" : `All ${setsHere.length} statements seem to match, read as sets`,
        tone: "text-fg",
        sub: fitSub,
      };
    else if (setsHere.length)
      answer = {
        text: setWaits ? "No statement differs so far" : "No statement differs from this photo",
        tone: "text-fg",
        sub:
          setsHere.length === 1
            ? "Read as a set with other photos: they cannot settle it"
            : `Read as sets with other photos: ${[
                setFits && `${setFits} ${plural(setFits, "seems", "seem")} to match`,
                setUnsettled && `${setUnsettled} the photos cannot settle`,
                setWaits && `${setWaits} ${plural(setWaits, "waits", "wait")} for more photos`,
              ]
                .filter(Boolean)
                .join(", ")}`,
      };
    else if (p.claims.length || mySets.length) answer = { text: "Its texts make no statement a photo could show", tone: "text-fg-2" };
  }

  return (
    <section aria-label="What the texts say against this photo" className="space-y-2.5">
      {p.job ? (
        <div className="flex items-center gap-2 rounded-lg bg-surface-2 px-3 py-2 text-xs text-fg-2 shadow-[0_0_0_1px_var(--bd)]">
          <Spinner /> {p.job === "running" ? "Checking this photo's texts against it" : "Waiting for the local model to check its texts"}
        </div>
      ) : !p.texts.length ? (
        <p className="text-[12.5px] text-fg-3">No text on this claim describes this photo yet, so there is nothing to check it against.</p>
      ) : p.stale ? (
        <p className="text-[12.5px] text-warn">The texts or the photo reading changed since this check.</p>
      ) : p.check !== "full" ? (
        <p className="text-[12.5px] text-fg-3">
          {p.texts.length === 1 ? "One text describes" : `${p.texts.length} texts describe`} this photo. Each statement is checked on its own after
          the photo is read.
        </p>
      ) : null}

      {answer && (
        <div>
          <p className={cx("text-sm font-semibold", answer.tone)}>{answer.text}</p>
          {answer.sub && <p className="text-xs text-fg-3">{answer.sub}</p>}
        </div>
      )}

      {canCheck && (
        <button type="button" disabled={checking} onClick={onCheck} className={btnClass("secondary", "sm", "w-full justify-center")}>
          {checking ? <Spinner /> : <RefreshCw className="size-3.5" aria-hidden />}
          {p.stale ? "Check again" : "Check its texts now"}
        </button>
      )}

      {flagged.length > 0 && (
        <ul className="space-y-2">
          {(more ? flagged : flagged.slice(0, MAX_OPEN)).map((c, i) => (
            <FlagRow key={c.output_id} c={c} i={i} claimId={claimId} lit={isLit(c)} onLight={onLight} />
          ))}
        </ul>
      )}
      {flagged.length > MAX_OPEN && (
        <button type="button" onClick={() => setMore((x) => !x)} className="link text-xs">
          {more ? "Show fewer" : `Show ${flagged.length - MAX_OPEN} more that differ`}
        </button>
      )}

      {setFlags.length > 0 && (
        <ul className="space-y-1.5">
          {setFlags.map((s) => (
            <SetLine key={s.set_key} s={s} here={p.document_id} />
          ))}
        </ul>
      )}

      {nQuiet > 0 && (
        <button type="button" aria-expanded={quiet} onClick={() => setQuiet((x) => !x)} className="link text-xs">
          {quiet ? "Hide the ones that do not differ" : nQuiet === 1 ? "Show the one that does not differ" : "Show the ones that do not differ"}
        </button>
      )}

      {quiet && otherSets.length > 0 && (
        <ul className="space-y-1.5">
          {otherSets.map((s) => (
            <SetLine key={s.set_key} s={s} here={p.document_id} />
          ))}
        </ul>
      )}

      {quiet && chips.length > 0 && (
        <div>
          <div className="flex flex-wrap gap-1">
            {chips.map((v) => {
              const n = rest.filter((c) => c.verdict === v).length;
              const open = chip === v;
              return (
                <button
                  key={v}
                  type="button"
                  aria-expanded={open}
                  title={VERDICT[v].hint}
                  onClick={() => setChip(open ? null : v)}
                  className="rounded-full outline-none focus-visible:shadow-[0_0_0_2px_var(--ac)]"
                >
                  <Pill tone={open ? VERDICT[v].tone : "slate"}>
                    <span className="tabular">{n}</span> {VERDICT[v].label.toLowerCase()}
                    <ChevronDown className={cx("ml-0.5 size-3 transition-transform", open && "rotate-180")} aria-hidden />
                  </Pill>
                </button>
              );
            })}
          </div>
          {chip && (
            <ul className="mt-1.5 space-y-1">
              {rest
                .filter((c) => c.verdict === chip)
                .map((c) => (
                  <QuietRow key={c.output_id} c={c} lit={isLit(c)} onLight={onLight} />
                ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

/**
 * "Text says · Photo shows" for one photo: each claim the claim's texts make about it, checked against the photo
 * (described blind first, then asked neutral questions; the code decides the verdict). Hovering a claim lights its
 * region on the photo through `onLight`.
 */
export function PhotoClaims({
  claimId,
  documentId,
  lit,
  onLight,
}: {
  claimId: string;
  documentId: string;
  lit: number[] | null;
  onLight: (b: number[] | null) => void;
}) {
  const ev = usePhotoEvidence(claimId);
  const refresh = useRefreshClaim(claimId);
  const p = ev.data?.photos.find((x) => x.document_id === documentId || x.copies.some((c) => c.document_id === documentId));
  const check = useMutation({
    mutationFn: () => api.post<{ queued: boolean }>(`/api/documents/${documentId}/photo-check`),
    onSuccess: () => {
      toast("Photo check queued. It runs on the local model in the job lane.", "info");
      refresh();
    },
    onError: (e) => toast(errText(e), "error"),
  });

  if (ev.isPending) return <Skeleton className="h-24" />;
  const unread = p ? undefined : ev.data?.failed?.find((x) => x.document_id === documentId);
  if (unread) return <p className="text-[12.5px] text-warn">{unread.reason}</p>;
  if (ev.error || !p) return null;

  const claims = p.claims;
  const copies = p.copies.filter((c) => c.document_id !== documentId);
  const thisIsCopy = p.document_id !== documentId;
  const v4 = ev.data?.mode === "v4";
  const canCheck = v4 && p.texts.length > 0 && !p.job && (p.check !== "full" || p.stale);

  const copiesBlock = (copies.length > 0 || thisIsCopy) && (
    <div className="rounded-lg bg-surface-2 px-3 py-2 text-xs text-fg-2 shadow-[0_0_0_1px_var(--bd)]">
      <div className="mb-1 flex items-center gap-1 font-medium text-fg">
        <Copy className="size-3.5" aria-hidden /> {thisIsCopy ? "Same photo as" : "Also printed in"}
      </div>
      <ul className="space-y-0.5">
        {thisIsCopy && (
          <li className="truncate">
            {p.filename}
            {p.where?.filename ? ` · ${p.where.filename}, p. ${p.where.page}` : ""}
          </li>
        )}
        {copies.map((c) => (
          <li key={c.document_id} className="flex min-w-0 items-center gap-1.5">
            <span className="truncate">{c.where?.filename ?? c.filename}</span>
            {c.where?.page ? <span className="shrink-0 tabular">p. {c.where.page}</span> : null}
            <span className="shrink-0 text-fg-3">· {c.how === "same" ? "same picture" : "tighter crop"}</span>
            {c.where?.document_id && (
              <Link to={`/claims/${claimId}/documents/${c.where.document_id}?page=${c.where.page ?? 1}`} className="link ml-auto shrink-0">
                Open
              </Link>
            )}
          </li>
        ))}
      </ul>
    </div>
  );

  if (ev.data?.mode === "v5")
    return (
      <div className="space-y-2.5">
        <PhotoClaimsV5
          claimId={claimId}
          documentId={documentId}
          p={p}
          sets={ev.data.sets ?? []}
          lit={lit}
          onLight={onLight}
          onCheck={() => check.mutate()}
          checking={check.isPending}
        />
        {copiesBlock}
      </div>
    );

  return (
    <section aria-label="What the texts say against this photo" className="space-y-2.5">
      <Counts p={p} />

      {p.job ? (
        <div className="flex items-center gap-2 rounded-lg bg-surface-2 px-3 py-2 text-xs text-fg-2 shadow-[0_0_0_1px_var(--bd)]">
          <Spinner /> {p.job === "running" ? "Checking this photo against its texts" : "Waiting in the job lane for a check"}
        </div>
      ) : !p.texts.length ? (
        <p className="text-[12.5px] text-fg-3">No text on this claim describes this photo yet, so there is nothing to check it against.</p>
      ) : p.stale ? (
        <p className="text-[12.5px] text-warn">The texts that describe this photo changed since its check.</p>
      ) : p.check !== "full" && !v4 ? (
        <p className="text-[12.5px] text-fg-3">
          {p.texts.length === 1 ? "One text describes" : `${p.texts.length} texts describe`} this photo. Checking each of their claims
          against the photo is not switched on yet.
        </p>
      ) : p.check !== "full" ? (
        <p className="text-[12.5px] text-fg-3">
          {p.check === "tag" ? "A quick tag so far." : "Checked against its caption only (an older check)."} A full check reads each claim of
          its {p.texts.length === 1 ? "text" : `${p.texts.length} texts`} against the photo.
        </p>
      ) : !claims.length ? (
        <p className="text-[12.5px] text-fg-3">Its texts make no claim the photo could show (no part, damage, extent or count named).</p>
      ) : null}

      {canCheck && (
        <button type="button" disabled={check.isPending} onClick={() => check.mutate()} className={btnClass("secondary", "sm", "w-full justify-center")}>
          {check.isPending ? <Spinner /> : <RefreshCw className="size-3.5" aria-hidden />}
          {p.stale ? "Check again" : "Check against its texts"}
        </button>
      )}

      {claims.length > 0 && (
        <ul className="space-y-2">
          {claims.map((c, i) => (
            <ClaimRow key={c.output_id} c={c} i={i} lit={!!lit && !!c.box && lit.join() === c.box.join()} onLight={onLight} />
          ))}
        </ul>
      )}

      {copiesBlock}
    </section>
  );
}
