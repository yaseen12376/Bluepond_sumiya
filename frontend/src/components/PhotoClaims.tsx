import { useMutation } from "@tanstack/react-query";
import { Link } from "react-router";
import { Copy, Focus, Quote, RefreshCw, ScanSearch } from "lucide-react";
import { api } from "../api";
import { usePhotoEvidence, useRefreshClaim } from "../hooks";
import type { PhotoClaimT, PhotoEvidenceT, PhotoVerdict, Ref } from "../types";
import { SourceButton } from "./Evidence";
import { Skeleton, vars } from "./motion";
import { ReviewPill } from "./review";
import { btnClass, cx, errText, Pill, Spinner, toast, type Tone } from "./ui";

/** Verdict words: what the photo shows against what a text says. Prompts for review, never findings. */
export const VERDICT: Record<PhotoVerdict, { tone: Tone; label: string; hint: string }> = {
  supported: { tone: "green", label: "Photo shows it", hint: "The photo shows what the text says." },
  partly_supported: { tone: "amber", label: "Partly", hint: "The photo shows part of what the text says, or less of it." },
  not_supported: {
    tone: "orange",
    label: "Not seen",
    hint: "The photo does not show what the text says. A prompt for a person to look, not a finding.",
  },
  cannot_tell: { tone: "slate", label: "Can't tell", hint: "The photo cannot settle it: out of frame, too close, too dark or blurred." },
};
const ORDER: PhotoVerdict[] = ["not_supported", "partly_supported", "cannot_tell", "supported"];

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
  const shown = ORDER.filter((v) => p.counts[v] > 0);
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
        "reveal rounded-xl p-3 ring-1 transition-[box-shadow,background-color] duration-200 outline-none focus-visible:ring-2 focus-visible:ring-brand-400",
        lit ? "bg-brand-50/70 ring-brand-200" : "bg-white ring-slate-200 hover:ring-slate-300",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
          {c.component_label ?? "Damage"}
          {c.box && (
            <span className="ml-1.5 inline-flex items-center gap-0.5 font-medium tracking-normal text-brand-600 normal-case" title="Hover to see the region on the photo">
              <Focus className="size-3" aria-hidden /> on photo
            </span>
          )}
        </div>
        <VerdictPill v={c.verdict} className="shrink-0" />
      </div>
      <dl className="mt-1.5 space-y-1.5 text-sm">
        <div>
          <dt className="text-xs text-slate-500">Text says</dt>
          <dd className="font-medium text-ink">{c.asserted_text}</dd>
          {c.quote && (
            <dd className="mt-0.5 flex items-start gap-1 text-xs text-slate-500 italic">
              <Quote className="mt-0.5 size-3 shrink-0 opacity-60" aria-hidden />
              <span className="line-clamp-2">{c.quote}</span>
            </dd>
          )}
        </div>
        <div>
          <dt className="text-xs text-slate-500">Photo shows</dt>
          <dd className="text-slate-800">{c.observed || "—"}</dd>
          {c.why && <dd className="mt-0.5 text-xs text-slate-500">{c.why}</dd>}
        </div>
      </dl>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <SourceButton refs={refsOf(c)} title={c.source.document_name ?? "Text"} value={c.quote ?? c.asserted_text} label={c.source.document_name ?? undefined} />
        {c.needs_review && <ReviewPill status={c.review_status} needs />}
      </div>
    </li>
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
  if (ev.error || !p) return null;

  const claims = p.claims;
  const copies = p.copies.filter((c) => c.document_id !== documentId);
  const thisIsCopy = p.document_id !== documentId;
  const v4 = ev.data?.mode === "v4";
  const canCheck = v4 && p.texts.length > 0 && !p.job && (p.check !== "full" || p.stale);

  return (
    <section aria-labelledby={`pc-${documentId}`} className="space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 id={`pc-${documentId}`} className="flex items-center gap-1.5 text-sm font-semibold text-ink">
          <ScanSearch className="size-4 text-brand-600" aria-hidden /> Text says · Photo shows
        </h4>
        <Counts p={p} />
      </div>

      {p.job ? (
        <div className="flex items-center gap-2 rounded-lg bg-brand-50/70 px-3 py-2 text-xs text-brand-900 ring-1 ring-brand-100">
          <Spinner /> {p.job === "running" ? "Checking this photo against its texts" : "Waiting in the job lane for a check"}
        </div>
      ) : !p.texts.length ? (
        <p className="text-xs text-slate-500">No text on this claim describes this photo yet, so there is nothing to check it against.</p>
      ) : p.stale ? (
        <p className="text-xs text-amber-800">The texts that describe this photo changed since its check.</p>
      ) : p.check !== "full" && !v4 ? (
        <p className="text-xs text-slate-500">
          {p.texts.length === 1 ? "One text describes" : `${p.texts.length} texts describe`} this photo. Checking each of their claims
          against the photo is not switched on yet.
        </p>
      ) : p.check !== "full" ? (
        <p className="text-xs text-slate-500">
          {p.check === "tag" ? "A quick tag so far." : "Checked against its caption only (an older check)."} A full check reads each claim of
          its {p.texts.length === 1 ? "text" : `${p.texts.length} texts`} against the photo.
        </p>
      ) : !claims.length ? (
        <p className="text-xs text-slate-500">Its texts make no claim the photo could show (no part, damage, extent or count named).</p>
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

      {(copies.length > 0 || thisIsCopy) && (
        <div className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600 ring-1 ring-slate-200/70">
          <div className="mb-1 flex items-center gap-1 font-semibold text-slate-700">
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
                <span className="shrink-0 text-slate-400">· {c.how === "same" ? "same picture" : "tighter crop"}</span>
                {c.where?.document_id && (
                  <Link to={`/claims/${claimId}/documents/${c.where.document_id}?page=${c.where.page ?? 1}`} className="link ml-auto shrink-0">
                    Open
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
