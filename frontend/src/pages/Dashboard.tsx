import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BriefcaseBusiness,
  CircleCheckBig,
  ClipboardList,
  Eye,
  FilePlus,
  Files,
  Hourglass,
  Lock,
  ShieldCheck,
  Sparkles,
  TriangleExclamationPoint as TriangleAlert,
} from "lucide-react";
import { api } from "../api";
import { useAuth, useUser } from "../auth";
import type { ClaimCard, DashboardT, HealthT } from "../types";
import { dateTime, money } from "../format";
import { AttentionChips, ClaimTable, LossType, STAGE_LABEL, STAGE_ORDER } from "../components/ClaimTable";
import { Donut, Skeleton, vars, type Seg } from "../components/motion";
import { Button, Card, cx, Empty, ErrorBox, Kpi, PageHeader, Pill, STATUS_TONE, TONE_HEX, type KpiTone } from "../components/ui";

const CLOSED = new Set(["settled", "closed"]);
const isOpen = (c: ClaimCard) => !CLOSED.has(c.status);

function greeting(): string {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

function Pipeline({ claims }: { claims: ClaimCard[] }) {
  const nav = useNavigate();
  const open = claims.filter(isOpen);
  const counts = STAGE_ORDER.map((s) => open.filter((c) => (c.current_stage ?? "intake") === s).length);
  const max = Math.max(1, ...counts);
  // Horizontal bars: eight long stage names never fit under vertical bars in a one-third-width card
  return (
    <div className="-mx-1 space-y-0.5">
      {STAGE_ORDER.map((s, i) => (
        <button
          key={s}
          type="button"
          onClick={() => nav(`/claims?stage=${s}`)}
          title={`${STAGE_LABEL[s]}: ${counts[i]} open claim${counts[i] === 1 ? "" : "s"}`}
          className="group grid w-full grid-cols-[minmax(0,9rem)_1fr_1.75rem] items-center gap-2.5 rounded-md px-1 py-1 text-left transition-colors hover:bg-slate-50"
        >
          <span className="truncate text-xs text-slate-600 group-hover:text-slate-900">
            <span className="mr-1.5 text-slate-400 tabular">{i + 1}</span>
            {STAGE_LABEL[s]}
          </span>
          <span className="h-2.5 overflow-hidden rounded-full bg-slate-100">
            {counts[i] > 0 && (
              <span
                className="anim-grow-x block h-full rounded-full bg-gradient-to-r from-brand-700 to-brand-400"
                style={{ width: `${(counts[i] / max) * 100}%`, ...vars({ "--i": i * 0.5 }) }}
              />
            )}
          </span>
          <span className={`text-right text-xs font-semibold tabular ${counts[i] ? "text-slate-800" : "text-slate-300"}`}>{counts[i]}</span>
        </button>
      ))}
    </div>
  );
}

function StatusMix({ byStatus }: { byStatus: Record<string, number> }) {
  const [active, setActive] = useState<string | null>(null);
  const segs: Seg[] = Object.entries(byStatus)
    .map(([label, value]) => {
      const key = label.toLowerCase().replace(/ /g, "_");
      return { key, label, value, color: TONE_HEX[STATUS_TONE[key] ?? "slate"] };
    })
    .sort((a, b) => b.value - a.value);
  const total = segs.reduce((a, s) => a + s.value, 0);
  const cur = segs.find((s) => s.key === active);
  if (!total) return <Empty title="No claims yet" />;
  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row sm:items-center">
      <Donut segs={segs} active={active} onActive={setActive} size={152} stroke={18}>
        <div>
          <div className="num text-3xl leading-none font-semibold text-ink">{cur ? cur.value : total}</div>
          <div className="mt-1 max-w-[90px] truncate text-xs text-slate-500">{cur ? cur.label : "claims"}</div>
        </div>
      </Donut>
      <ul className="w-full min-w-0 space-y-0.5 text-sm">
        {segs.map((s) => (
          <li key={s.key}>
            <Link
              to={`/claims?status=${s.key}`}
              onMouseEnter={() => setActive(s.key)}
              onMouseLeave={() => setActive(null)}
              className={cx("flex items-center gap-2 rounded-md px-2 py-1 transition-colors hover:bg-slate-50", active === s.key && "bg-slate-50")}
            >
              <span className="size-2.5 shrink-0 rounded-sm" style={{ background: s.color }} />
              <span className="min-w-0 flex-1 truncate text-slate-600">{s.label}</span>
              <span className="font-semibold text-slate-900 tabular">{s.value}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Attention({ claims }: { claims: ClaimCard[] }) {
  const list = claims
    .filter((c) => isOpen(c) && (c.open_exceptions > 0 || c.items_to_review > 0))
    .sort((a, b) => b.open_exceptions * 10 + b.items_to_review - (a.open_exceptions * 10 + a.items_to_review))
    .slice(0, 6);
  if (!list.length)
    return (
      <Empty icon={<ShieldCheck className="size-6" />} title="Nothing waiting">
        No open exceptions or AI items to review.
      </Empty>
    );
  return (
    <ul className="-my-1 divide-y divide-slate-100">
      {list.map((c, i) => (
        <li key={c.id} className="reveal" style={vars({ "--i": i + 4 })}>
          <Link to={`/claims/${c.id}`} className="group flex items-center gap-3 py-2.5">
            <LossType value={c.loss_type} compact />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="font-display font-semibold whitespace-nowrap text-brand-700">{c.id}</span>
                {c.priority === "high" && <Pill tone="red">High</Pill>}
              </div>
              <div className="truncate text-xs text-slate-500">{c.insured_name}</div>
              {/* own line: beside the name, the chips squeezed the column until the priority pill ran into them */}
              <div className="mt-1.5">
                <AttentionChips c={c} />
              </div>
            </div>
            <ArrowRight className="size-4 shrink-0 text-slate-300 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-brand-500" />
          </Link>
        </li>
      ))}
    </ul>
  );
}

function LocalAi() {
  const h = useQuery({ queryKey: ["health"], queryFn: () => api.get<HealthT>("/api/health"), refetchInterval: 15_000 });
  if (h.isPending) return <Skeleton className="h-36" />;
  if (!h.data) return <ErrorBox error={h.error} />;
  const d = h.data;
  const ok = d.ollama?.ok;
  const running = d.jobs?.running ?? 0;
  const rows: [string, string][] = [
    ["Document extraction", d.models.extract],
    ["Classification", d.models.fast],
    ["Damage photos", d.models.photo],
    ["Second opinion", d.models.second_opinion ? d.models.second : "Off"],
  ];
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2">
        {running > 0 ? (
          <span className="live-dot text-brand-500" />
        ) : (
          <span className={cx("size-2 rounded-full", ok ? "bg-emerald-500" : "bg-red-500")} />
        )}
        <span className="text-sm font-medium text-slate-800">{ok ? "Ollama running on this machine" : "Ollama not reachable"}</span>
        {running > 0 && <Pill status="running">{running} job{running === 1 ? "" : "s"} running</Pill>}
        {d.jobs?.paused && !running && (
          <Pill tone="amber" className="cursor-help" dot>
            <span title="This server's job runner is off (RUN_JOBS=off): uploads are stored, but no AI step runs">Processing paused</span>
          </Pill>
        )}
      </div>
      <dl className="mt-3 space-y-2 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="flex items-center justify-between gap-3">
            <dt className="text-slate-500">{k}</dt>
            <dd className="rounded-md bg-slate-50 px-1.5 py-0.5 font-mono text-xs text-slate-800 ring-1 ring-slate-200/80">{v}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3.5 flex items-start gap-1.5 text-xs text-slate-500">
        <ShieldCheck className="mt-px size-3.5 shrink-0 text-emerald-600" /> Claim files and model calls stay on this computer.
      </p>
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div className="space-y-5">
      <Skeleton className="h-9 w-80" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {Array.from({ length: 8 }, (_, i) => (
          <Skeleton key={i} className="h-[104px] rounded-xl" />
        ))}
      </div>
      <div className="grid gap-4 *:min-w-0 lg:grid-cols-3">
        <Skeleton className="h-80 rounded-xl lg:col-span-2" />
        <Skeleton className="h-80 rounded-xl" />
      </div>
    </div>
  );
}

export default function Dashboard() {
  const user = useUser();
  const { can } = useAuth();
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<DashboardT>("/api/dashboard"), refetchInterval: 30_000 });

  if (q.isPending) return <DashboardSkeleton />;
  if (!q.data) return <ErrorBox error={q.error} />;
  const d = q.data;
  const k = d.kpis;
  const n = (label: string) => d.by_status[label] ?? 0;
  const num = (v: number | string | undefined) => Number(v ?? 0);

  const tiles: { label: string; value: number; tone: KpiTone; icon: ReactNode; to: string; sub?: string; id: string }[] = [
    { id: "total", label: "Total Claims", value: d.claims.length, tone: "blue", icon: <Files className="size-4" />, to: "/claims", sub: `${money(k.reported_total)} reported on open claims` },
    { id: "new", label: "New Claims", value: n("New") + n("Intake Processing"), tone: "violet", icon: <FilePlus className="size-4" />, to: "/claims?status=new" },
    { id: "review", label: "In Review", value: num(k.in_review), tone: "amber", icon: <ClipboardList className="size-4" />, to: "/claims?status=in_review" },
    { id: "items", label: "Pending Review", value: num(k.items_to_review), tone: "rose", icon: <Eye className="size-4" />, to: "/claims?attention=1", sub: "AI items waiting for a person" },
    { id: "exc", label: "Exceptions", value: num(k.open_exceptions), tone: "pink", icon: <TriangleAlert className="size-4" />, to: "/claims?attention=1", sub: `${num(k.leakage_flags)} potential leakage flag${num(k.leakage_flags) === 1 ? "" : "s"}` },
    { id: "appr", label: "Awaiting Approval", value: num(k.pending_approval), tone: "purple", icon: <Hourglass className="size-4" />, to: "/claims?status=pending_approval" },
    { id: "settled", label: "Settled Claims", value: n("Settled"), tone: "green", icon: <CircleCheckBig className="size-4" />, to: "/claims?status=settled" },
    { id: "closed", label: "Closed Claims", value: n("Closed"), tone: "sky", icon: <Lock className="size-4" />, to: "/claims?status=closed" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title={`${greeting()}, ${user.name.split(" ")[0]}`}
        sub={
          <>
            {num(k.open_claims)} open claims · figures as of {dateTime(d.as_of)}
          </>
        }
        actions={
          <>
            <Button variant="secondary" onClick={() => nav("/claims")}>
              <BriefcaseBusiness className="size-4" /> Open workbench
            </Button>
            {can("claim.create") && (
              <Button onClick={() => nav("/intake")}>
                <FilePlus className="size-4" /> New claim
              </Button>
            )}
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {tiles.map((t, i) => (
          <Kpi key={t.id} id={`dash-${t.id}`} i={i} label={t.label} value={t.value} tone={t.tone} icon={t.icon} sub={t.sub} onClick={() => nav(t.to)} />
        ))}
      </div>

      <div className="grid gap-4 *:min-w-0 lg:grid-cols-3">
        <Card
          className="lg:col-span-2"
          title="Recent Claims"
          flush
          actions={
            <Link to="/claims" className="link inline-flex items-center gap-1 text-sm">
              View all <ArrowRight className="size-3.5" />
            </Link>
          }
        >
          <ClaimTable claims={d.claims.slice(0, 7)} compact emptyText="No claims yet" />
        </Card>
        <Card
          title="Needs attention"
          subtitle="Open exceptions first, then AI items to review"
          actions={
            <Link to="/claims?attention=1" className="link text-sm">
              All
            </Link>
          }
        >
          <Attention claims={d.claims} />
        </Card>
      </div>

      <div className="grid gap-4 *:min-w-0 lg:grid-cols-3">
        <Card title="Open claims by stage" subtitle="Click a stage to see its claims">
          <Pipeline claims={d.claims} />
        </Card>
        <Card title="Status mix">
          <StatusMix byStatus={d.by_status} />
        </Card>
        <Card title="Local AI" icon={<Sparkles className="size-4 text-brand-600" />}>
          <LocalAi />
        </Card>
      </div>
    </div>
  );
}
