import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { BriefcaseBusiness, Calculator, Camera, Check, FileText, Flag, Landmark, Scale, ShieldCheck, Users } from "lucide-react";
import { api } from "../../api";
import { usePhotos } from "../../hooks";
import type { ClaimDetail, FieldT, StageViewT } from "../../types";
import { fmtValue, STAGE_ROUTES, titleCase } from "../../format";
import { SourceButton } from "../../components/Evidence";
import { STAGE_LABEL, STAGE_ORDER } from "../../components/ClaimTable";
import { PhotoViewer } from "../../components/PhotoViewer";
import { FieldTable, FindingList, RowsTable } from "../../components/review";
import { StageBar, useCanStage } from "../../components/StageControls";
import { vars } from "../../components/motion";
import { btnClass, Card, cx, Empty, ErrorBox, Kpi, type KpiTone, Notice, Pill, SectionHeader, Skeleton } from "../../components/ui";
import { useClaim } from "./ClaimLayout";

const COPY: Record<string, { sub: string; docs: string; icon: typeof FileText }> = {
  coverage: { sub: "Policy terms read from the policy pages, each cited, checked against the loss.", docs: "policy", icon: ShieldCheck },
  adjuster: { sub: "The adjuster's report next to what the damage photos show.", docs: "adjuster or engineering report", icon: BriefcaseBusiness },
  estimate: { sub: "Totals, line items and math checks for each estimate version.", docs: "estimate", icon: Calculator },
  financials: { sub: "Invoices and payment records matched against the estimate.", docs: "invoice or payment record", icon: Landmark },
};

const TOTALS: { key: string; label: string; tone: KpiTone }[] = [
  { key: "rcv", label: "Replacement cost (RCV)", tone: "blue" },
  { key: "depreciation", label: "Depreciation", tone: "amber" },
  { key: "acv", label: "Actual cash value (ACV)", tone: "green" },
  { key: "overhead_profit", label: "Overhead & profit", tone: "violet" },
];

/** Extracted estimate totals, shown exactly as read (no client-side arithmetic). */
function EstimateTotals({ view }: { view: StageViewT }) {
  const groups = view.groups.filter((g) => g.doc_type === "estimate");
  if (!groups.length) return null;
  return (
    <div className="space-y-4">
      {groups.map((g, gi) => {
        const by = new Map<string, FieldT>(g.fields.map((f) => [f.name, f]));
        const ver = by.get("version")?.value;
        const vendor = by.get("vendor")?.value;
        return (
          <section key={g.document.id}>
            <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
              <span className="font-display font-semibold text-ink">{ver ? `Estimate v${ver}` : g.document.filename}</span>
              {vendor && <span className="text-slate-500">· {vendor}</span>}
              {by.get("estimate_date")?.value && <span className="text-slate-500">· {fmtValue(by.get("estimate_date")!.value, "date")}</span>}
            </div>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {TOTALS.map((t, i) => {
                const f = by.get(t.key);
                const shown = f ? fmtValue(f.value, f.kind ?? "money", f.name) : "";
                const n = f?.value ? Number(String(f.value).replace(/[^0-9.-]/g, "")) : NaN;
                return (
                  <Kpi
                    key={t.key}
                    i={gi * 4 + i}
                    id={`est-${g.document.id}-${t.key}`}
                    label={t.label}
                    tone={t.tone}
                    value={Number.isFinite(n) && shown ? n : <span className="text-slate-400">—</span>}
                    final={shown}
                    format={(x) => fmtValue(String(Math.round(x)), "money")}
                    sub={
                      f ? (
                        <span className="inline-flex items-center gap-1.5">
                          <SourceButton refs={f.refs} documentId={f.document_id} title={t.label} value={shown} />
                          {f.needs_review && f.review_status === "unreviewed" && <span className="text-amber-700">needs review</span>}
                        </span>
                      ) : (
                        "Not found in this estimate"
                      )
                    }
                  />
                );
              })}
            </div>
          </section>
        );
      })}
      <p className="text-xs text-slate-500">Totals are shown exactly as read from each estimate. Version differences are calculated on the server in the next build.</p>
    </div>
  );
}

function SettlementPreview({ c }: { c: ClaimDetail }) {
  const feeds = c.stages.filter((s) => STAGE_ORDER.indexOf(s.key) < STAGE_ORDER.indexOf("settlement"));
  const chain = [
    { role: "Claims Examiner", step: "Recommends the settlement", icon: Scale },
    { role: "Claims Manager", step: "Approves within their authority", icon: Users },
    { role: "Final approval", step: "Above-authority amounts", icon: ShieldCheck },
  ];
  return (
    <div className="space-y-5">
      <SectionHeader title="Settlement & Approval" sub="Recommendation, approval chain, payment and closure." />
      <Notice tone="info">
        The settlement calculation, approvals and closure checklist arrive in the release build on Tue 10 Nov. Figures will be computed in exact
        decimals under rule set RS-DEMO-1, with every input and step stored.
      </Notice>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Readiness" subtitle="Stages that feed the settlement" flush>
          <ul className="divide-y divide-slate-100">
            {feeds.map((s, i) => (
              <li key={s.key} className="reveal flex items-center gap-3 px-5 py-3" style={vars({ "--i": i })}>
                <span
                  className={cx(
                    "grid size-7 shrink-0 place-items-center rounded-full text-xs font-semibold",
                    s.status === "completed" || s.status === "waived" ? "bg-emerald-500 text-white" : "bg-slate-100 text-slate-500",
                  )}
                >
                  {s.status === "completed" || s.status === "waived" ? <Check className="size-3.5" /> : s.seq}
                </span>
                <Link to={`/claims/${c.id}/${STAGE_ROUTES[s.key] ?? ""}`} className="min-w-0 flex-1 text-sm font-medium text-slate-800 hover:text-brand-700">
                  {STAGE_LABEL[s.key] ?? s.label}
                </Link>
                {s.open_items > 0 && <span className="text-xs text-amber-700">{s.open_items} open</span>}
                <Pill status={s.status} />
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Approval chain" subtitle="Who signs, in order">
          <ol className="relative space-y-5">
            <span aria-hidden className="absolute top-3 bottom-3 left-[17px] w-px bg-slate-200" />
            {chain.map((s, i) => (
              <li key={s.role} className="reveal relative flex items-start gap-3" style={vars({ "--i": i })}>
                <span className="relative grid size-9 shrink-0 place-items-center rounded-full bg-white text-slate-500 ring-1 ring-slate-300">
                  <s.icon className="size-4" />
                </span>
                <div className="pt-1">
                  <div className="text-sm font-medium text-slate-800">{s.role}</div>
                  <div className="text-xs text-slate-500">{s.step}</div>
                </div>
                <Pill tone="slate" className="ml-auto">
                  Not started
                </Pill>
              </li>
            ))}
          </ol>
          <p className="mt-5 text-xs text-slate-500">Segregation of duties: nobody approves a settlement they recommended or changed.</p>
        </Card>
      </div>
    </div>
  );
}

export default function StagePage({ stage }: { stage: string }) {
  const c = useClaim();
  const canAct = useCanStage(stage) && !c.locked;
  const photos = usePhotos(c.id);
  const q = useQuery({
    queryKey: ["claim", c.id, "stage", stage],
    queryFn: () => api.get<StageViewT>(`/api/claims/${c.id}/stage/${stage}`),
    enabled: stage !== "settlement",
  });
  if (stage === "settlement") return <SettlementPreview c={c} />;

  const copy = COPY[stage] ?? { sub: "", docs: "matching", icon: FileText };
  const title = STAGE_LABEL[stage] ?? titleCase(stage);
  if (q.isPending)
    return (
      <div className="space-y-5">
        <Skeleton className="h-10 w-96" />
        <Skeleton className="h-40" />
        <Skeleton className="h-80" />
      </div>
    );
  if (q.error || !q.data) return <ErrorBox error={q.error} />;

  const v = q.data;
  const open = v.findings.filter((f) => f.status === "open");
  const cats = Object.entries(
    open.reduce<Record<string, number>>((m, f) => ((m[f.category ?? "other"] = (m[f.category ?? "other"] ?? 0) + 1), m), {}),
  );
  const toReview = v.groups.reduce((n, g) => n + g.fields.filter((f) => f.needs_review && f.review_status === "unreviewed").length + g.rows.filter((r) => r.needs_review && r.review_status === "unreviewed").length, 0);

  return (
    <div className="space-y-5">
      <SectionHeader
        title={
          <span className="flex items-center gap-2.5">
            <copy.icon className="size-5 text-brand-600" /> {title}
          </span>
        }
        sub={copy.sub}
        actions={<Pill status={v.stage.status} dot />}
      />

      {stage === "estimate" && <EstimateTotals view={v} />}

      <Card
        title={
          <span className="flex items-center gap-2">
            <Flag className="size-4 text-slate-400" /> Findings
          </span>
        }
        subtitle="Rules flag, AI suggests, a person decides"
        actions={
          <>
            {cats.map(([k, n]) => (
              <span key={k} className="chip">
                {n} {titleCase(k)}
              </span>
            ))}
            <Pill tone={open.length ? "amber" : "green"}>{open.length ? `${open.length} open` : "None open"}</Pill>
          </>
        }
        flush
      >
        <FindingList findings={v.findings} claimId={c.id} canAct={canAct} />
      </Card>

      {!v.groups.length ? (
        <div className="card">
          <Empty
            icon={<FileText className="size-6" />}
            title={`No ${copy.docs} on this claim yet`}
            action={
              <Link to={`/claims/${c.id}/documents`} className={btnClass("secondary")}>
                Go to Documents
              </Link>
            }
          >
            When one is uploaded and classified, its fields appear here with their sources.
          </Empty>
        </div>
      ) : (
        v.groups.map((g) => (
          <Card
            key={g.document.id}
            title={
              <span className="flex min-w-0 items-center gap-2">
                <FileText className="size-4 shrink-0 text-slate-400" />
                <span className="truncate">{g.document.filename}</span>
              </span>
            }
            subtitle={`${g.document.doc_type_label} · ${g.document.pages} page${g.document.pages === 1 ? "" : "s"}`}
            actions={
              <Link to={`/claims/${c.id}/documents/${g.document.id}`} className={btnClass("secondary", "sm")}>
                Open document
              </Link>
            }
            flush
          >
            <FieldTable fields={g.fields} claimId={c.id} canReview={canAct} />
            {g.rows.length > 0 && (
              <div className="border-t border-slate-100">
                <RowsTable rows={g.rows} claimId={c.id} canReview={canAct} title={g.table ? titleCase(g.table) : "Line items"} />
              </div>
            )}
          </Card>
        ))
      )}

      {stage === "adjuster" && (photos.data?.length ?? 0) > 0 && (
        <section className="space-y-3">
          <SectionHeader
            title={
              <span className="flex items-center gap-2">
                <Camera className="size-4 text-slate-400" /> Damage photos
              </span>
            }
            sub="Compare what the report describes with what the photos show."
          />
          <PhotoViewer claimId={c.id} photos={photos.data!} canReview={canAct} />
        </section>
      )}

      <StageBar
        claimId={c.id}
        stage={stage}
        status={v.stage.status}
        completedAt={v.stage.completed_at}
        note={v.stage.note}
        locked={c.locked}
        hint={
          <span className={cx(toReview || open.length ? "text-amber-800" : "text-slate-600")}>
            {toReview || open.length
              ? [toReview && `${toReview} to review`, open.length && `${open.length} finding${open.length === 1 ? "" : "s"} open`].filter(Boolean).join(" · ")
              : "All set. Decisions save as you go."}
          </span>
        }
      />
    </div>
  );
}
