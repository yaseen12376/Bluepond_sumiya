import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  CircleCheck,
  ClipboardList,
  Cpu,
  FileText,
  History,
  ListChecks,
  Mail,
  Milestone,
  Phone,
  User,
} from "lucide-react";
import { api } from "../../api";
import { useDocs, usePhotos } from "../../hooks";
import type { AuditT, BriefFigureT, BriefT, ClaimDetail, DocT, InsightCardT, PhotoT } from "../../types";
import { ACTION_VERB, ago, date, dateTime, money, titleCase } from "../../format";
import { stageLabel, stageRoute } from "../../stages";
import { DOC_TYPES, OUTPUT_LABEL } from "../../docTypes";
import { ProofChip } from "../../components/Evidence";
import { BottomLine, InsightList, topCards, useInsights, useInsightSummary } from "../../components/insights";
import { quickOn } from "../../components/reviewlist/model";
import { JobsList } from "../../components/jobs";
import { LossType } from "../../components/ClaimTable";
import { isWaiting } from "../../components/StageTracker";
import { countedBoxes, SEV_COLOR, shownGroup, worstSeverity } from "../../components/PhotoViewer";
import { vars } from "../../components/motion";
import { Amount, cx, Disclosure, ErrorBox, Figure, Figures, Pill, Skeleton } from "../../components/ui";
import { useClaim, useShowAllInsights } from "./ClaimLayout";

/* The Brief: what the claim page opens on. Answer first, proof on demand: the Bottom line, the few items that need a
 * decision (each with its proof), four key figures, the damage photos, and everything else folded away. */

const TYPE_LABEL = Object.fromEntries(DOC_TYPES);
const SEV_RANK: Record<string, number> = { severe: 3, moderate: 2, minor: 1 };
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
/** Whole dollars when the cents are zero; the proof panel shows the exact amount. */
const amount = (a: string) => money(a, !a.endsWith(".00"));

/* ---------- needs your decision ---------- */

/** The most important open cards as calm review rows, one group per stage (calm review, 2 Dec 2026): the same heading,
 *  rows and decisions as a stage's "Needs you". */
function Decisions({ c, cards, onAll }: { c: ClaimDetail; cards: InsightCardT[] | undefined; onAll: () => void }) {
  if (!cards) return <Skeleton className="h-80 rounded-xl" />;
  const shown = topCards(cards);
  return (
    <section aria-labelledby="needs" className="space-y-3">
      <header className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 px-1 pt-1">
        <div className="flex min-w-0 flex-wrap items-baseline gap-x-2.5 gap-y-1">
          <h2 id="needs" className="text-[15px] font-semibold tracking-[-0.01em] text-fg">
            Needs your decision
          </h2>
          {cards.length > 0 && (
            <span className="text-[13px] text-fg-3">
              {shown.length < cards.length
                ? `The ${shown.length} most important of ${cards.length} open groups`
                : `${plural(cards.length, "open group")}, most important first`}
            </span>
          )}
        </div>
        {cards.length > shown.length && (
          <button type="button" onClick={onAll} className="link text-[13px]">
            See all {cards.length}
          </button>
        )}
      </header>
      {shown.length ? (
        <InsightList claimId={c.id} cards={shown} locked={c.locked} quick={quickOn(c.stages)} />
      ) : (
        <p className="reveal flex items-center gap-2 rounded-xl bg-surface px-4 py-3 text-[13.5px] text-fg-2 shadow-[var(--shadow-card)]">
          <CircleCheck className="size-4 shrink-0 text-ok" aria-hidden /> No open findings or photo observations need a decision.
        </p>
      )}
    </section>
  );
}

/* ---------- key figures ---------- */

/** One key figure: the exact amount from the API (cents set quieter), its proof, and what it is. */
function BriefFigure({ f, i, claimId }: { f: BriefFigureT; i: number; claimId: string }) {
  const count = f.key === "open";
  const sub = count
    ? f.value
      ? f.blocking
        ? `${f.blocking} blocking`
        : "None blocking"
      : "Nothing open"
    : f.note;
  return (
    <Figure
      i={i + 1}
      id={count ? `${claimId}-brief-open` : undefined}
      label={f.label}
      title={f.note || undefined}
      value={count ? (f.value ?? 0) : f.amount ? <Amount value={money(f.amount, true)} /> : <span className="text-fg-3">—</span>}
      action={
        f.key === "settlement" && f.amount ? (
          <Link to={`/claims/${claimId}/settlement`} className="link shrink-0 text-[11.5px]">
            Open
          </Link>
        ) : (
          <ProofChip refs={f.refs} title={f.label} value={f.amount ? money(f.amount, true) : null} detail={f.note} />
        )
      }
      sub={<span className={cx("line-clamp-2", count && f.blocking ? "text-danger" : undefined)}>{sub}</span>}
    />
  );
}

/** Potential leakage is not a saving until a reviewer confirms it (PRD §7). Invoices and the estimate are shown apart:
 * the two can describe the same overcharge, so they are never added up. */
function Leakage({ f }: { f: BriefFigureT }) {
  const rows = [
    { label: "Invoices", review: f.leakage_under_review ?? "0.00", confirmed: f.leakage_confirmed ?? "0.00" },
    { label: "Estimate", review: f.variance_under_review ?? "0.00", confirmed: f.variance_confirmed ?? "0.00" },
  ].filter((r) => Number(r.review) || Number(r.confirmed));
  if (!rows.length) return null;
  return (
    <div className="card reveal px-4 py-3.5" style={vars({ "--i": 5 })}>
      <div className="text-[12.5px] font-medium text-fg-2">Potential leakage</div>
      <dl className="mt-2 space-y-1 text-[13px]">
        {rows.map((r) => (
          <div key={r.label} className="flex items-baseline justify-between gap-3">
            <dt className="text-fg-2">{r.label}</dt>
            <dd className="text-right tabular">
              {Number(r.review) > 0 && (
                <span className="text-fg">
                  <span className="num font-semibold">{amount(r.review)}</span> <span className="text-fg-3">under review</span>
                </span>
              )}
              {Number(r.review) > 0 && Number(r.confirmed) > 0 && <span className="text-fg-3"> · </span>}
              {Number(r.confirmed) > 0 && (
                <span className="text-fg">
                  <span className="num font-semibold">{amount(r.confirmed)}</span> <span className="text-fg-3">confirmed</span>
                </span>
              )}
            </dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-[11.5px] leading-snug text-fg-3">
        Not a saving until a reviewer confirms it. Invoices and the estimate are kept apart, never added up.
      </p>
    </div>
  );
}

/* ---------- damage photos ---------- */

/** A photo that shows damage, as the Photos tab groups it: the AI's group, then what a reviewer decided. */
const isDamage = (p: PhotoT) => shownGroup(p) === "damage";
const photoRank = (p: PhotoT) => (SEV_RANK[worstSeverity(p) ?? ""] ?? 0) * 100 + countedBoxes(p).length;

function DamagePhotos({ claimId, photos }: { claimId: string; photos: PhotoT[] | undefined }) {
  if (!photos) return <Skeleton className="h-52 rounded-xl" />;
  const damage = photos.filter(isDamage).sort((a, b) => photoRank(b) - photoRank(a));
  const shown = damage.slice(0, 6);
  return (
    <section aria-labelledby="damage" className="card reveal" style={vars({ "--i": 6 })}>
      <header className="flex items-baseline justify-between gap-3 px-4 pt-3.5 pb-3">
        <h2 id="damage" className="text-[14px] font-semibold text-fg">
          Damage photos
        </h2>
        {photos.length > 0 && (
          <Link to={`/claims/${claimId}/photos`} className="link inline-flex items-center gap-1 text-[12.5px]">
            All {photos.length} <ArrowRight className="size-3.5" aria-hidden />
          </Link>
        )}
      </header>
      {!photos.length ? (
        <p className="px-4 pb-4 text-[13px] text-fg-3">No photos on this claim yet.</p>
      ) : !damage.length ? (
        <p className="px-4 pb-4 text-[13px] text-fg-3">
          No damage seen in the {plural(photos.length, "photo")}. They are kept as context.
        </p>
      ) : (
        <>
          <ul className="grid grid-cols-3 gap-1.5 px-4 md:grid-cols-6 xl:grid-cols-3">
            {shown.map((p, i) => {
              const sev = worstSeverity(p);
              const label = p.analysis?.area || p.analysis?.subject || p.filename;
              return (
                <li key={p.document_id} className="reveal" style={vars({ "--i": i + 7 })}>
                  <Link
                    to={`/claims/${claimId}/photos?photo=${p.document_id}`}
                    title={label}
                    className="group relative block aspect-square overflow-hidden rounded-[10px] bg-surface-3 shadow-[inset_0_0_0_1px_rgb(16_24_40/0.08)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                  >
                    <img
                      src={p.thumb}
                      alt={label}
                      loading="lazy"
                      className="size-full object-cover transition-transform duration-500 ease-out-soft group-hover:scale-[1.06]"
                    />
                    {sev && (
                      <span
                        aria-hidden
                        className="absolute top-1.5 left-1.5 size-2.5 rounded-full ring-2 ring-white/85"
                        style={{ background: SEV_COLOR[sev] }}
                      />
                    )}
                  </Link>
                </li>
              );
            })}
          </ul>
          <p className="px-4 pt-2.5 pb-3.5 text-[12px] text-fg-3">
            {damage.length} of {plural(photos.length, "photo")} show damage, worst first
          </p>
        </>
      )}
    </section>
  );
}

/* ---------- everything else ---------- */

function ReviewQueue({ claimId }: { claimId: string }) {
  const q = useQuery({
    queryKey: ["claim", claimId, "review-queue"],
    queryFn: () => api.get<{ stage: string; type: string; count: number }[]>(`/api/claims/${claimId}/review-queue`),
  });
  const rows = (q.data ?? []).filter((r) => r.count > 0);
  if (!rows.length)
    return (
      <p className="flex items-center gap-2 text-[13px] text-fg-3">
        <CircleCheck className="size-4 text-ok" aria-hidden /> {q.isPending ? "Checking…" : "None. Every AI result has been reviewed."}
      </p>
    );
  return (
    <ul className="-mx-2 space-y-0.5">
      {rows.map((r) => (
        <li key={`${r.stage}:${r.type}`}>
          <Link
            to={`/claims/${claimId}/${r.stage === "adjuster" && r.type === "image_observation" ? "photos" : (stageRoute(r.stage))}`}
            className="flex items-center gap-3 rounded-md px-2 py-1.5 text-[13px] hover:bg-surface-3"
          >
            <span className="min-w-0 flex-1">
              <span className="text-fg">{titleCase(OUTPUT_LABEL[r.type] ?? r.type)}</span>
              <span className="text-fg-3"> · {stageLabel(r.stage)}</span>
            </span>
            <span className="font-medium text-warn tabular">{r.count}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Checks({ c, brief }: { c: ClaimDetail; brief?: BriefT }) {
  const open = Object.entries(brief?.findings.open_by_stage ?? {}).sort(
    (a, b) => (c.stages.find((s) => s.key === a[0])?.seq ?? 0) - (c.stages.find((s) => s.key === b[0])?.seq ?? 0),
  );
  return (
    <div className="grid gap-5 md:grid-cols-2">
      <div>
        <h3 className="mb-1.5 text-[12px] font-medium text-fg-3">Open exceptions, by stage</h3>
        {open.length ? (
          <ul className="-mx-2 space-y-0.5">
            {open.map(([stage, n]) => (
              <li key={stage}>
                <Link to={`/claims/${c.id}/${stageRoute(stage)}`} className="flex items-center justify-between gap-3 rounded-md px-2 py-1.5 text-[13px] hover:bg-surface-3">
                  <span className="text-fg">{stageLabel(stage)}</span>
                  <span className="font-medium text-fg-2 tabular">{n}</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="flex items-center gap-2 text-[13px] text-fg-3">
            <CircleCheck className="size-4 text-ok" aria-hidden /> None open.
          </p>
        )}
        {brief && brief.findings.closed > 0 && (
          <p className="mt-2 text-[12px] text-fg-3">{plural(brief.findings.closed, "exception")} closed by a reviewer or resolved.</p>
        )}
      </div>
      <div>
        <h3 className="mb-1.5 text-[12px] font-medium text-fg-3">AI results waiting for a person</h3>
        <ReviewQueue claimId={c.id} />
        {brief && brief.ai.reviewed > 0 && <p className="mt-2 text-[12px] text-fg-3">{plural(brief.ai.reviewed, "AI result")} reviewed so far.</p>}
      </div>
    </div>
  );
}

function Documents({ c, brief }: { c: ClaimDetail; brief?: BriefT }) {
  if (!brief) return <Skeleton className="h-24" />;
  if (!brief.documents.total) return <p className="text-[13px] text-fg-3">No documents yet.</p>;
  return (
    <>
      <ul className="grid gap-x-8 sm:grid-cols-2">
        {brief.documents.by_type.map((t) => (
          <li key={t.type} className="flex items-baseline justify-between gap-3 border-b border-line py-1.5 text-[13px]">
            <span className="text-fg-2">{t.label}</span>
            <span className="font-medium text-fg tabular">{t.count}</span>
          </li>
        ))}
      </ul>
      <Link to={`/claims/${c.id}/documents`} className="link mt-3 inline-flex items-center gap-1 text-[13px]">
        Open documents <ArrowRight className="size-3.5" aria-hidden />
      </Link>
    </>
  );
}

function Stages({ c }: { c: ClaimDetail }) {
  return (
    <div className="-mx-1 overflow-x-auto">
      <table className="tbl tbl-hover">
        <thead>
          <tr>
            <th>Stage</th>
            <th>Status</th>
            <th className="text-right">Open</th>
            <th>Started</th>
            <th>Signed off</th>
          </tr>
        </thead>
        <tbody>
          {c.stages.map((s) => (
            <tr key={s.key}>
              <td>
                <Link to={`/claims/${c.id}/${stageRoute(s.key)}`} className="font-medium text-fg hover:text-accent hover:underline">
                  {s.seq}. {stageLabel(s.key)}
                </Link>
                {s.note && (
                  <div className="max-w-[340px] truncate text-xs text-fg-3" title={s.note}>
                    {s.note}
                  </div>
                )}
              </td>
              <td>
                {isWaiting(s) ? (
                  <Pill tone="slate" dot>
                    Waiting
                  </Pill>
                ) : (
                  <Pill status={s.status} dot />
                )}
              </td>
              <td className="text-right tabular">
                {s.open_items ? (
                  <span className={cx("font-medium", s.blocker ? "text-danger" : "text-warn")}>{s.open_items}</span>
                ) : (
                  <span className="text-fg-3">0</span>
                )}
              </td>
              <td className="text-xs whitespace-nowrap text-fg-3">{s.started_at ? dateTime(s.started_at) : "—"}</td>
              <td className="text-xs whitespace-nowrap text-fg-3">
                {s.completed_at ? `${dateTime(s.completed_at)}${s.completed_by ? ` · ${s.completed_by}` : ""}` : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Details({ c }: { c: ClaimDetail }) {
  const contact = c.contact && (c.contact.name || c.contact.phone || c.contact.email) ? c.contact : null;
  const rows: [string, ReactNode][] = [
    ["Policy number", c.policy_number ?? "—"],
    ["Carrier", c.carrier ?? "—"],
    ["Property type", c.property_type ?? "—"],
    ["Loss type", <LossType key="lt" value={c.loss_type} />],
    ["Cause of loss", c.cause_of_loss ?? "—"],
    ["Date of loss", date(c.loss_date)],
    ["Reported", date(c.reported_date)],
    ["Property", c.property_address ?? "—"],
  ];
  return (
    <div className="space-y-4">
      <dl className="grid gap-x-8 sm:grid-cols-2">
        {rows.map(([k, v]) => (
          <div key={k} className="flex items-start justify-between gap-4 border-b border-line py-2 text-[13px]">
            <dt className="shrink-0 text-fg-3">{k}</dt>
            <dd className="min-w-0 text-right font-medium text-fg">{v}</dd>
          </div>
        ))}
      </dl>
      {c.description && (
        <blockquote className="rounded-lg bg-surface-2 px-4 py-3 text-[13px] leading-relaxed text-fg-2 ring-1 ring-line ring-inset">
          {c.description}
        </blockquote>
      )}
      <div>
        <h3 className="mb-1.5 text-[12px] font-medium text-fg-3">Contact</h3>
        {contact ? (
          <ul className="flex flex-wrap gap-x-6 gap-y-1.5 text-[13px]">
            {contact.name && (
              <li className="flex items-center gap-2 text-fg">
                <User className="size-4 text-fg-3" aria-hidden /> {contact.name}
              </li>
            )}
            {contact.phone && (
              <li className="flex items-center gap-2">
                <Phone className="size-4 text-fg-3" aria-hidden />
                <a className="link" href={`tel:${contact.phone}`}>
                  {contact.phone}
                </a>
              </li>
            )}
            {contact.email && (
              <li className="flex min-w-0 items-center gap-2">
                <Mail className="size-4 shrink-0 text-fg-3" aria-hidden />
                <a className="link truncate" href={`mailto:${contact.email}`}>
                  {contact.email}
                </a>
              </li>
            )}
          </ul>
        ) : (
          <p className="text-[13px] text-fg-3">No contact recorded. The FNOL extraction fills this in when it finds one.</p>
        )}
      </div>
    </div>
  );
}

function activityObject(a: AuditT, docs: DocT[] | undefined): ReactNode {
  if (a.entity === "stage" && a.entity_id) return <b className="font-medium text-fg">{stageLabel(a.entity_id)}</b>;
  if (a.entity === "document" && a.entity_id) {
    const name = (a.after?.filename as string | undefined) ?? docs?.find((d) => d.id === a.entity_id)?.filename ?? a.entity_id;
    const change =
      a.action === "document.type_corrected"
        ? ` (${TYPE_LABEL[String(a.before?.doc_type ?? "")] ?? "unclassified"} → ${TYPE_LABEL[String(a.after?.doc_type ?? "")] ?? a.after?.doc_type})`
        : "";
    return (
      <>
        <b className="font-medium text-fg">{name}</b>
        {change}
      </>
    );
  }
  return null;
}

function Activity({ items, claimId }: { items: AuditT[]; claimId: string }) {
  const docs = useDocs(claimId);
  const [all, setAll] = useState(false);
  const list = [...items].sort((a, b) => b.id - a.id).slice(0, all ? undefined : 8);
  if (!items.length) return <p className="text-[13px] text-fg-3">No activity yet.</p>;
  return (
    <>
      <ol className="relative space-y-3.5">
        <span aria-hidden className="absolute top-2 bottom-2 left-[13px] w-px bg-line" />
        {list.map((a) => {
          const ai = !a.actor;
          const override = a.action === "stage.override_completed" || a.after?.override === "super_admin";
          return (
            <li key={a.id} className="relative flex gap-3">
              <span
                className={cx(
                  "relative mt-0.5 grid size-7 shrink-0 place-items-center rounded-full ring-4 ring-surface",
                  override ? "bg-warn-soft text-warn" : ai ? "bg-accent-soft text-accent" : "bg-surface-3 text-fg-2",
                )}
              >
                {ai ? <Cpu className="size-3.5" aria-hidden /> : <User className="size-3.5" aria-hidden />}
              </span>
              <div className="min-w-0 flex-1 text-[13px]">
                <p className="text-fg-2">
                  <b className="font-medium text-fg">{a.actor ?? "Local AI"}</b>
                  {a.role && <span className="text-xs text-fg-3"> · {titleCase(a.role)}</span>}{" "}
                  {ACTION_VERB[a.action] ?? titleCase(a.action.replace(".", " "))} {activityObject(a, docs.data)}
                </p>
                {a.reason && <p className="mt-0.5 border-l-2 border-line pl-2 text-xs text-fg-3 italic">“{a.reason}”</p>}
                <time className="mt-0.5 block text-xs text-fg-3" title={dateTime(a.at)}>
                  {ago(a.at)}
                </time>
              </div>
            </li>
          );
        })}
      </ol>
      {items.length > 8 && (
        <button type="button" onClick={() => setAll((v) => !v)} className="link mt-3 text-[13px]">
          {all ? "Show recent only" : `Show all ${items.length} events`}
        </button>
      )}
    </>
  );
}

function EverythingElse({ c, brief }: { c: ClaimDetail; brief?: BriefT }) {
  const signed = c.stages.filter((s) => s.status === "completed" || s.status === "waived").length;
  const last = c.activity.reduce<AuditT | null>((m, a) => (!m || a.id > m.id ? a : m), null);
  const f = brief?.findings;
  const checks = f
    ? [`${f.open} open`, f.blocking ? `${f.blocking} blocking` : null, `${f.closed} closed`, brief.ai.waiting ? `${brief.ai.waiting} AI results waiting` : null]
        .filter(Boolean)
        .join(" · ")
    : "Loading…";
  const docs = brief ? `${plural(brief.documents.total, "document")}${brief.documents.photos ? `, ${plural(brief.documents.photos, "photo")}` : ""}` : "Loading…";
  const details = [c.policy_number && `Policy ${c.policy_number}`, c.carrier].filter(Boolean).join(" · ") || "Policy, property and contact";
  return (
    <section aria-labelledby="else" className="card reveal" style={vars({ "--i": 8 })}>
      <h2 id="else" className="px-5 pt-4 pb-1 text-[15px] font-semibold text-fg sm:px-6">
        Everything else
      </h2>
      <div className="divide-y divide-line px-4 pb-2 sm:px-5">
        <Disclosure plain icon={<ListChecks />} title="Checks and exceptions" summary={checks}>
          <Checks c={c} brief={brief} />
        </Disclosure>
        <Disclosure plain icon={<FileText />} title="Documents" summary={docs}>
          <Documents c={c} brief={brief} />
        </Disclosure>
        <Disclosure plain icon={<Milestone />} title="Stages" summary={`${signed} of ${c.stages.length} signed off`}>
          <Stages c={c} />
        </Disclosure>
        <Disclosure plain icon={<ClipboardList />} title="Claim details" summary={details}>
          <Details c={c} />
        </Disclosure>
        <Disclosure plain icon={<History />} title="Activity" summary={last ? `${plural(c.activity.length, "event")} · last ${ago(last.at)}` : "No activity yet"}>
          <Activity items={c.activity} claimId={c.id} />
        </Disclosure>
        <Disclosure plain icon={<Cpu />} title="Local AI processing" summary="The steps the local models ran on this claim">
          <JobsList claimId={c.id} limit={8} />
        </Disclosure>
      </div>
    </section>
  );
}

/* ---------- the Brief ---------- */

export default function Brief() {
  const c = useClaim();
  const showAll = useShowAllInsights();
  const brief = useQuery({
    queryKey: ["claim", c.id, "brief"],
    queryFn: () => api.get<BriefT>(`/api/claims/${c.id}/brief`),
  });
  const insights = useInsights(c.id);
  const summary = useInsightSummary(c.id);
  const photos = usePhotos(c.id);
  const figures = brief.data?.figures;
  const open = figures?.find((f) => f.key === "open");
  return (
    <div className="space-y-5">
      {brief.isError ? (
        <ErrorBox error={brief.error} />
      ) : figures ? (
        <Figures>
          {figures.map((f, i) => (
            <BriefFigure key={f.key} f={f} i={i} claimId={c.id} />
          ))}
        </Figures>
      ) : (
        <Skeleton className="h-[106px] rounded-xl" />
      )}
      <div className="grid gap-5 *:min-w-0 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-5">
          {!summary.isError && <BottomLine summary={summary.data} />}
          {insights.isError ? <ErrorBox error={insights.error} /> : <Decisions c={c} cards={insights.data} onAll={showAll} />}
        </div>
        <aside className="space-y-5" aria-label="Potential leakage and damage photos">
          {open && <Leakage f={open} />}
          <DamagePhotos claimId={c.id} photos={photos.data} />
        </aside>
      </div>
      <EverythingElse c={c} brief={brief.data} />
    </div>
  );
}
