import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  CircleCheckBig,
  ClipboardCheck,
  Cpu,
  Hourglass,
  Images,
  Mail,
  Phone,
  TriangleExclamationPoint as TriangleAlert,
  User,
} from "lucide-react";
import { api } from "../../api";
import { useDocs, usePhotos } from "../../hooks";
import type { AuditT, ClaimDetail, DocT, PhotoT } from "../../types";
import { ago, date, dateTime, money, STAGE_ROUTES, titleCase } from "../../format";
import { DOC_TYPES, OUTPUT_LABEL } from "../../docTypes";
import { SourceButton } from "../../components/Evidence";
import { JobsList } from "../../components/jobs";
import { LossType, STAGE_LABEL } from "../../components/ClaimTable";
import { isWaiting } from "../../components/StageTracker";
import { SEV_COLOR, worstSeverity } from "../../components/PhotoViewer";
import { vars } from "../../components/motion";
import { Card, cx, Empty, Pill } from "../../components/ui";
import { useClaim } from "./ClaimLayout";

const SEV_RANK: Record<string, number> = { severe: 3, moderate: 2, minor: 1 };

const ACTION: Record<string, string> = {
  "claim.created": "created the claim",
  "claim.intake_submitted": "submitted intake",
  "claim.updated": "updated claim details",
  "document.uploaded": "uploaded",
  "document.ingested": "read the pages of",
  "document.classified": "classified",
  "document.extracted": "extracted fields from",
  "document.second_opinion": "ran a second-opinion check on",
  "document.type_corrected": "corrected the type of",
  "document.reprocess": "asked to re-process",
  "document.downloaded": "downloaded",
  "photo.analyzed": "analyzed the photo",
  "finding.dispositioned": "recorded a decision on a finding",
  "stage.completed": "signed off",
  "stage.override_completed": "signed off with an override:",
  "stage.reopened": "reopened",
  "ai_output.accept": "marked an AI value as reviewed",
  "ai_output.correct": "corrected an AI value",
  "ai_output.reject": "rejected an AI value",
  "ai_output.reset": "reset a review",
};
const TYPE_LABEL = Object.fromEntries(DOC_TYPES);

function PhotoHero({ claimId, photos }: { claimId: string; photos: PhotoT[] | undefined }) {
  const best = [...(photos ?? [])].sort((a, b) => (SEV_RANK[worstSeverity(b) ?? ""] ?? 0) - (SEV_RANK[worstSeverity(a) ?? ""] ?? 0))[0];
  if (!best)
    return (
      <div className="grid aspect-[4/3] place-items-center rounded-xl bg-slate-50 text-center ring-1 ring-slate-200/80">
        <div className="px-4">
          <Images className="mx-auto size-7 text-slate-300" />
          <div className="mt-2 text-xs text-slate-500">No damage photos yet</div>
        </div>
      </div>
    );
  const sev = worstSeverity(best);
  const n = best.analysis?.observations.length ?? 0;
  return (
    <Link
      to={`/claims/${claimId}/photos?photo=${best.document_id}`}
      className="group relative block aspect-[4/3] overflow-hidden rounded-xl bg-navy-950 ring-1 ring-slate-200/80"
    >
      <img src={best.thumb} alt={best.analysis?.area ?? best.filename} className="size-full object-cover transition-transform duration-[700ms] ease-[var(--ease-expressive)] group-hover:scale-[1.04]" />
      <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-navy-950/85 to-transparent px-3 pt-8 pb-2.5 text-xs text-white">
        <span className="flex items-center gap-1.5 font-medium">
          {sev && <span className="size-2 rounded-full" style={{ background: SEV_COLOR[sev] }} />}
          {best.analysis ? `${n} observation${n === 1 ? "" : "s"}${sev ? ` · worst ${sev}` : ""}` : "Waiting for analysis"}
        </span>
        <span className="text-slate-300">
          {photos!.length} photo{photos!.length === 1 ? "" : "s"} · open the photo view
        </span>
      </span>
    </Link>
  );
}

function NextAction({ c }: { c: ClaimDetail }) {
  const na = c.next_action;
  const Icon = na.kind === "wait" ? Hourglass : na.kind === "blocked" ? TriangleAlert : na.kind === "done" ? CircleCheckBig : ClipboardCheck;
  const done = c.stages.filter((s) => s.status === "completed" || s.status === "waived").length;
  return (
    <section className="grain relative overflow-hidden rounded-2xl bg-navy-900 p-5 text-white shadow-[0_18px_40px_-22px_rgb(11_19_54/0.9)]">
      <div aria-hidden className="absolute inset-0 bg-[radial-gradient(120%_80%_at_100%_0%,rgb(45_63_148/0.9),transparent_60%)]" />
      <div className="relative">
        <div className="flex items-center justify-between gap-2 text-xs text-brand-200">
          <span className="inline-flex items-center gap-1.5 font-medium">
            {na.kind === "wait" ? <span className="live-dot" /> : <Icon className="size-3.5" />} Next action
          </span>
          <span className="tabular">
            {done} of {c.stages.length} stages done
          </span>
        </div>
        <div className="font-display mt-2 text-[22px] leading-tight font-semibold">{na.label}</div>
        {na.detail && <p className="mt-1.5 text-sm leading-relaxed text-slate-300">{na.detail}</p>}
        <div className="mt-4 flex gap-1" aria-hidden>
          {c.stages.map((s, i) => (
            <span
              key={s.key}
              className={cx(
                "anim-grow-x h-1 flex-1 rounded-full",
                s.status === "completed" || s.status === "waived" ? "bg-emerald-400" : s.key === na.stage ? "bg-white" : "bg-white/15",
              )}
              style={vars({ "--i": i })}
            />
          ))}
        </div>
        {na.stage && (
          <Link
            to={`/claims/${c.id}/${STAGE_ROUTES[na.stage] ?? ""}`}
            className="press mt-5 inline-flex items-center gap-1.5 rounded-lg bg-white px-3.5 py-2 text-sm font-semibold text-navy-900 hover:bg-brand-50"
          >
            {na.kind === "wait" ? "View progress" : na.kind === "blocked" ? "See what is blocking" : "Continue review"} <ArrowRight className="size-4" />
          </Link>
        )}
      </div>
    </section>
  );
}

function ReviewQueue({ claimId }: { claimId: string }) {
  const q = useQuery({
    queryKey: ["claim", claimId, "review-queue"],
    queryFn: () => api.get<{ stage: string; type: string; count: number }[]>(`/api/claims/${claimId}/review-queue`),
  });
  const rows = (q.data ?? []).filter((r) => r.count > 0);
  return (
    <Card title="Waiting for a person" subtitle="AI results below the confidence bar" flush>
      {!rows.length ? (
        <div className="flex items-center gap-2 px-5 py-4 text-sm text-slate-500">
          <CircleCheckBig className="size-4 text-emerald-500" /> {q.isPending ? "Checking…" : "Nothing waiting. Every AI result has been reviewed."}
        </div>
      ) : (
        <ul className="divide-y divide-slate-100">
          {rows.map((r) => (
            <li key={`${r.stage}:${r.type}`}>
              <Link
                to={`/claims/${claimId}/${r.stage === "adjuster" && r.type === "image_observation" ? "photos" : STAGE_ROUTES[r.stage] ?? ""}`}
                className="flex items-center gap-3 px-5 py-3 text-sm hover:bg-slate-50"
              >
                <span className="num grid size-8 shrink-0 place-items-center rounded-lg bg-amber-50 text-sm font-semibold text-amber-800 ring-1 ring-amber-200">
                  {r.count}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block font-medium text-slate-800">{titleCase(OUTPUT_LABEL[r.type] ?? r.type)}</span>
                  <span className="block text-xs text-slate-500">{STAGE_LABEL[r.stage] ?? r.stage}</span>
                </span>
                <ArrowRight className="size-4 text-slate-400" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function activityObject(a: AuditT, docs: DocT[] | undefined): ReactNode {
  if (a.entity === "stage" && a.entity_id) return <b className="font-medium text-slate-800">{STAGE_LABEL[a.entity_id] ?? a.entity_id}</b>;
  if (a.entity === "document" && a.entity_id) {
    const name = (a.after?.filename as string | undefined) ?? docs?.find((d) => d.id === a.entity_id)?.filename ?? a.entity_id;
    const change =
      a.action === "document.type_corrected"
        ? ` (${TYPE_LABEL[String(a.before?.doc_type ?? "")] ?? "unclassified"} → ${TYPE_LABEL[String(a.after?.doc_type ?? "")] ?? a.after?.doc_type})`
        : "";
    return (
      <>
        <b className="font-medium text-slate-800">{name}</b>
        {change}
      </>
    );
  }
  return null;
}

function Activity({ items, claimId }: { items: AuditT[]; claimId: string }) {
  const docs = useDocs(claimId);
  const [all, setAll] = useState(false);
  const list = [...items].sort((a, b) => b.id - a.id).slice(0, all ? undefined : 10);
  if (!items.length) return <Empty title="No activity yet" />;
  return (
    <>
      <ol className="relative space-y-4">
        <span aria-hidden className="absolute top-2 bottom-2 left-[13px] w-px bg-slate-200" />
        {list.map((a, i) => {
          const ai = !a.actor;
          const override = a.action === "stage.override_completed";
          return (
            <li key={a.id} className="reveal relative flex gap-3" style={vars({ "--i": Math.min(i, 8) })}>
              <span
                className={cx(
                  "relative mt-0.5 grid size-7 shrink-0 place-items-center rounded-full ring-4 ring-white",
                  override ? "bg-amber-100 text-amber-700" : ai ? "bg-violet-100 text-violet-700" : "bg-brand-100 text-brand-700",
                )}
              >
                {ai ? <Cpu className="size-3.5" /> : <User className="size-3.5" />}
              </span>
              <div className="min-w-0 flex-1 text-sm">
                <p className="text-slate-600">
                  <b className="font-medium text-slate-900">{a.actor ?? "Local AI"}</b>
                  {a.role && <span className="text-xs text-slate-400"> · {titleCase(a.role)}</span>} {ACTION[a.action] ?? titleCase(a.action.replace(".", " "))}{" "}
                  {activityObject(a, docs.data)}
                </p>
                {a.reason && <p className="mt-0.5 border-l-2 border-slate-200 pl-2 text-xs text-slate-500 italic">“{a.reason}”</p>}
                <time className="mt-0.5 block text-xs text-slate-400" title={dateTime(a.at)}>
                  {ago(a.at)}
                </time>
              </div>
            </li>
          );
        })}
      </ol>
      {items.length > 10 && (
        <button type="button" onClick={() => setAll((v) => !v)} className="link mt-4 text-sm">
          {all ? "Show recent only" : `Show all ${items.length} events`}
        </button>
      )}
    </>
  );
}

export default function Overview() {
  const c = useClaim();
  const photos = usePhotos(c.id);
  const contact = c.contact && (c.contact.name || c.contact.phone || c.contact.email) ? c.contact : null;
  const rows: [string, ReactNode][] = [
    ["Insured", c.insured_name ?? "—"],
    ["Policy number", c.policy_number ?? "—"],
    ["Carrier", c.carrier ?? "—"],
    ["Property type", c.property_type ?? "—"],
    ["Loss type", <LossType key="lt" value={c.loss_type} />],
    ["Cause of loss", c.cause_of_loss ?? "—"],
    ["Date of loss", date(c.loss_date)],
    ["Reported", date(c.reported_date)],
    ["Reported amount", <span key="ra" className="num">{money(c.reported_amount)}</span>],
    [
      "Current exposure",
      <span key="ex" className="inline-flex flex-wrap items-center justify-end gap-1.5">
        <span className="num">{money(c.exposure.amount)}</span>
        <SourceButton refs={c.exposure.refs} title="Current exposure" value={money(c.exposure.amount)} />
      </span>,
    ],
  ];

  return (
    <div className="grid gap-5 *:min-w-0 xl:grid-cols-[minmax(0,1fr)_380px]">
      <div className="min-w-0 space-y-5">
        <Card title="Claim Summary" subtitle={c.property_address ?? undefined}>
          <div className="grid gap-5 md:grid-cols-[minmax(0,240px)_minmax(0,1fr)]">
            <PhotoHero claimId={c.id} photos={photos.data} />
            <dl className="grid content-start gap-x-8 sm:grid-cols-2">
              {rows.map(([label, value]) => (
                <div key={label} className="flex items-start justify-between gap-4 border-b border-slate-100 py-2.5 text-sm">
                  <dt className="shrink-0 text-slate-500">{label}</dt>
                  <dd className="min-w-0 text-right font-medium text-slate-800">{value}</dd>
                </div>
              ))}
            </dl>
          </div>
          {c.exposure.basis && <p className="mt-3 text-xs text-slate-500">Exposure basis: {c.exposure.basis}</p>}
          {c.description && (
            <blockquote className="mt-4 rounded-xl bg-paper px-4 py-3 text-sm leading-relaxed text-slate-700 ring-1 ring-slate-200/70">
              {c.description}
            </blockquote>
          )}
        </Card>

        <Card title="Stage progress" flush>
          <div className="overflow-x-auto">
            <table className="tbl tbl-hover">
              <thead>
                <tr>
                  <th>Stage</th>
                  <th>Status</th>
                  <th className="text-right">Open items</th>
                  <th>Started</th>
                  <th>Signed off</th>
                </tr>
              </thead>
              <tbody>
                {c.stages.map((s) => (
                  <tr key={s.key}>
                    <td>
                      <Link to={`/claims/${c.id}/${STAGE_ROUTES[s.key] ?? ""}`} className="font-medium text-slate-800 hover:text-brand-700 hover:underline">
                        {s.seq}. {STAGE_LABEL[s.key] ?? s.label}
                      </Link>
                      {s.note && <div className="max-w-[340px] truncate text-xs text-slate-500" title={s.note}>{s.note}</div>}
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
                      {s.open_items ? <span className={cx("font-medium", s.blocker ? "text-red-600" : "text-amber-700")}>{s.open_items}</span> : <span className="text-slate-400">0</span>}
                    </td>
                    <td className="text-xs whitespace-nowrap text-slate-500">{s.started_at ? dateTime(s.started_at) : "—"}</td>
                    <td className="text-xs whitespace-nowrap text-slate-500">{s.completed_at ? dateTime(s.completed_at) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card title="Activity" subtitle="Every change, with who made it and why">
          <Activity items={c.activity} claimId={c.id} />
        </Card>
      </div>

      <aside className="space-y-5">
        <NextAction c={c} />
        <ReviewQueue claimId={c.id} />
        <Card title="Contact">
          {contact ? (
            <ul className="space-y-2 text-sm">
              {contact.name && (
                <li className="flex items-center gap-2 text-slate-800">
                  <User className="size-4 text-slate-400" /> {contact.name}
                </li>
              )}
              {contact.phone && (
                <li className="flex items-center gap-2">
                  <Phone className="size-4 text-slate-400" />
                  <a className="link" href={`tel:${contact.phone}`}>
                    {contact.phone}
                  </a>
                </li>
              )}
              {contact.email && (
                <li className="flex items-center gap-2">
                  <Mail className="size-4 text-slate-400" />
                  <a className="link truncate" href={`mailto:${contact.email}`}>
                    {contact.email}
                  </a>
                </li>
              )}
            </ul>
          ) : (
            <p className="text-sm text-slate-500">No contact recorded. The FNOL extraction fills this in when it finds one.</p>
          )}
        </Card>
        <Card title="Local AI processing" subtitle="Most recent steps on this claim" flush>
          <JobsList claimId={c.id} limit={6} />
        </Card>
      </aside>
    </div>
  );
}
