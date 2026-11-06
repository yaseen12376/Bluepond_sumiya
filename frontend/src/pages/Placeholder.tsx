import type { ReactNode } from "react";
import { Link, useLocation } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  ChartColumn,
  Cpu,
  FileSearch,
  Gauge,
  House,
  Landmark,
  Scale,
  ScrollText,
  ShieldCheck,
  Timer,
  Users,
} from "lucide-react";
import { api } from "../api";
import type { DemoUser, HealthT } from "../types";
import { vars } from "../components/motion";
import { btnClass, Card, cx, ErrorBox, KV, PageHeader, Pill, Skeleton } from "../components/ui";

type Planned = { icon: ReactNode; title: string; detail: string; status?: string };

const REPORTS: Planned[] = [
  { icon: <Timer className="size-5" />, title: "Cycle time by stage", detail: "How long claims spend in each of the eight stages, and where they wait." },
  {
    icon: <Scale className="size-5" />,
    title: "Leakage: flagged vs confirmed",
    detail: "Potential leakage is kept apart from confirmed adjustments until a reviewer decides.",
  },
  { icon: <Gauge className="size-5" />, title: "Review workload", detail: "AI items waiting for a person, by stage, model and reviewer." },
  {
    icon: <ChartColumn className="size-5" />,
    title: "Extraction quality",
    detail: "Field accuracy per model on the labelled sample set. Today: run python -m app.eval from backend/.",
    status: "Command line today",
  },
  { icon: <ScrollText className="size-5" />, title: "Audit trail export", detail: "Every change with its before and after values, who made it and why." },
  { icon: <Landmark className="size-5" />, title: "Settlement register", detail: "Settled and paid claims with the rule-set version behind each figure." },
];

function PlannedGrid({ items }: { items: Planned[] }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {items.map((r, i) => (
        <div key={r.title} className="reveal card flex flex-col gap-3 p-5" style={vars({ "--i": i })}>
          <div className="flex items-start justify-between gap-3">
            <span className="grid size-10 place-items-center rounded-xl bg-brand-50 text-brand-600 ring-1 ring-brand-100">{r.icon}</span>
            <Pill tone={r.status ? "blue" : "slate"}>{r.status ?? "Planned"}</Pill>
          </div>
          <div>
            <h3 className="font-display text-base font-semibold text-ink">{r.title}</h3>
            <p className="mt-1 text-sm leading-relaxed text-slate-600">{r.detail}</p>
          </div>
        </div>
      ))}
    </div>
  );
}

function Reports() {
  return (
    <div className="space-y-5">
      <PageHeader title="Reports" sub="Portfolio reporting is planned after the 10 Nov release. Each report will read the same audited records the screens use." />
      <PlannedGrid items={REPORTS} />
      <Card>
        <div className="flex flex-wrap items-center gap-4">
          <FileSearch className="size-5 shrink-0 text-brand-600" />
          <p className="min-w-0 flex-1 text-sm text-slate-600">
            Until then, the Claim Workbench filters by status, stage and attention, and every claim keeps its full activity history.
          </p>
          <Link to="/claims" className={btnClass("secondary")}>
            Open the workbench
          </Link>
        </div>
      </Card>
    </div>
  );
}

function Admin() {
  const users = useQuery({ queryKey: ["demo-users"], queryFn: () => api.get<DemoUser[]>("/api/auth/demo-users"), staleTime: Infinity });
  const health = useQuery({ queryKey: ["health"], queryFn: () => api.get<HealthT>("/api/health"), refetchInterval: 15_000 });
  const h = health.data;
  return (
    <div className="space-y-5">
      <PageHeader title="Administration" sub="Read-only in this build. User management, rule editing and exports come after release." />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card title="Users and roles" icon={<Users className="size-4 text-brand-600" />} subtitle="Demo accounts seeded from backend/.env" flush>
          {users.isPending ? (
            <div className="space-y-2 p-5">
              {Array.from({ length: 5 }, (_, i) => (
                <Skeleton key={i} className="h-9" />
              ))}
            </div>
          ) : users.error ? (
            <div className="p-5">
              <ErrorBox error={users.error} />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Username</th>
                    <th>Role</th>
                    <th>Title</th>
                  </tr>
                </thead>
                <tbody>
                  {(users.data ?? []).map((u) => (
                    <tr key={u.username}>
                      <td className="font-medium text-slate-800">{u.name}</td>
                      <td className="font-mono text-xs text-slate-500">{u.username}</td>
                      <td>
                        <Pill tone="indigo">{u.role_label}</Pill>
                      </td>
                      <td className="text-slate-600">{u.title ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <div className="space-y-5">
          <Card
            title="Local models"
            icon={<Cpu className="size-4 text-brand-600" />}
            actions={h && <Pill tone={h.ollama.ok ? "green" : "red"} dot>{h.ollama.ok ? "Ollama running" : "Ollama offline"}</Pill>}
          >
            {health.isPending ? (
              <Skeleton className="h-32" />
            ) : h ? (
              <>
                <dl className="divide-y divide-slate-100">
                  <KV label="Document extraction">{h.models.extract}</KV>
                  <KV label="Classification">{h.models.fast}</KV>
                  <KV label="Photo analysis">{h.models.photo}</KV>
                  <KV label="Second opinion">
                    {h.models.second}
                    <span className={cx("ml-2 text-xs font-normal", h.models.second_opinion ? "text-emerald-600" : "text-slate-400")}>
                      {h.models.second_opinion ? "on" : "off"}
                    </span>
                  </KV>
                </dl>
                {h.ollama.models?.length ? (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {h.ollama.models.map((m) => (
                      <span key={m} className="chip font-mono">
                        {m}
                      </span>
                    ))}
                  </div>
                ) : null}
                <p className="mt-3 text-xs text-slate-500">Set in backend/.env. One GPU job runs at a time on this machine.</p>
              </>
            ) : (
              <ErrorBox error={health.error} />
            )}
          </Card>

          <Card title="Rule set" icon={<ShieldCheck className="size-4 text-brand-600" />} actions={<Pill tone="amber">Demo</Pill>}>
            <div className="font-display text-lg font-semibold text-ink">RS-DEMO-1</div>
            <p className="mt-1 text-sm text-slate-600">Demo methodology, pending carrier approval.</p>
            <ul className="mt-3 space-y-1.5 text-sm text-slate-600">
              <li>Money is calculated in exact decimals, never floating point.</li>
              <li>Each calculation stores this version, its inputs and every step.</li>
              <li>Potential leakage counts only after a reviewer confirms it.</li>
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}

function NotFound() {
  const loc = useLocation();
  return (
    <div className="grid min-h-[60vh] place-items-center">
      <div className="text-center">
        <div className="relative inline-block">
          <span className="hl-box" style={{ inset: "18% -6% 8%", ...vars({ "--i": 0 }) }} />
          <span className="font-display relative text-[clamp(6rem,18vw,11rem)] leading-none font-bold tracking-[-0.05em] text-ink">404</span>
        </div>
        <h1 className="font-display mt-4 text-2xl font-semibold text-ink">No evidence at this address</h1>
        <p className="mx-auto mt-2 max-w-sm text-sm text-slate-500">
          Nothing lives at <code className="rounded bg-slate-100 px-1 py-0.5 text-xs text-slate-700">{loc.pathname}</code>. The link may be
          old, or the claim number mistyped.
        </p>
        <div className="mt-6 flex justify-center gap-2">
          <Link to="/" className={btnClass()}>
            <House className="size-4" /> Dashboard
          </Link>
          <Link to="/claims" className={btnClass("secondary")}>
            <ArrowLeft className="size-4" /> All claims
          </Link>
        </div>
      </div>
    </div>
  );
}

export default function Placeholder({ title, notFound }: { title: string; notFound?: boolean }) {
  if (notFound) return <NotFound />;
  if (title === "Reports") return <Reports />;
  if (title === "Administration") return <Admin />;
  return <PageHeader title={title} sub="Planned after the 10 Nov release." />;
}
