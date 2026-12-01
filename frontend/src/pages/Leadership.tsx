import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { RotateCcw } from "lucide-react";
import { useAuth } from "../auth";
import { dateTime, money } from "../format";
import { useLeadership, useLeadershipReports } from "../queries/leadership";
import { ByAdjuster, CycleTime, ReviewMix, Trend } from "../components/leadership/Breakdowns";
import { ByCategory, LeakageHero } from "../components/leadership/Leakage";
import { Amount, Card, ErrorBox, Figure, Figures, PageHeader, Skeleton, Tabs, type TabDef } from "../components/ui";
import { AiTab, ProductivityTab, SettlementTab } from "./Reports";

/** Leadership Dashboard (PRD v2.1 §3.3, §4). Only users with `portfolio.view`; everyone else goes to the Workbench.
 *  Exception-led: what needs attention first, then leakage identified vs addressed. Every figure opens a filtered Workbench.
 *  The settlement register, AI quality and productivity views of the old Reports page are tabs here. */

const TABS = ["overview", "settlement", "ai", "productivity"] as const;
type TabKey = (typeof TABS)[number];

export default function Leadership() {
  const { can } = useAuth();
  if (!can("portfolio.view")) return <Navigate to="/workbench" replace />;
  return <Dashboard />;
}

function Dashboard() {
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const tab: TabKey = TABS.find((k) => k === params.get("tab")) ?? "overview";
  const q = useLeadership();
  const rep = useLeadershipReports(tab !== "overview");
  const d = q.data;

  const tabs: TabDef<TabKey>[] = [
    { key: "overview", label: "Overview" },
    { key: "settlement", label: "Settlements", count: rep.data?.settlement.rows.length },
    { key: "ai", label: "AI quality", count: rep.data?.ai.waiting, tone: rep.data?.ai.waiting ? "amber" : undefined },
    { key: "productivity", label: "Productivity" },
  ];
  const setTab = (k: TabKey) =>
    setParams(
      (p) => {
        if (k === "overview") p.delete("tab");
        else p.set("tab", k);
        return p;
      },
      { replace: true },
    );

  if (q.isPending)
    return (
      <div className="space-y-5">
        <PageHeader title="Leadership Dashboard" sub="Loading the portfolio" />
        <Skeleton className="h-[92px] rounded-xl" />
        <Skeleton className="h-64 rounded-[14px]" />
      </div>
    );
  if (!d) return <ErrorBox error={q.error} />;
  const k = d.kpis;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Leadership Dashboard"
        sub={
          <>
            Portfolio view · {d.currencies.join(", ")} · as of {dateTime(d.as_of)} UTC · Business Income is not included
          </>
        }
      />
      <Figures>
        <Figure i={0} label="Open claims" value={k.claims.open} sub={`${k.claims.closed} closed · ${money(k.open_exposure.amount)} reported`} onClick={() => nav(k.claims.drill)} title="Open all open claims in the Workbench" />
        <Figure
          i={1}
          label="Needs review"
          value={k.needs_review.value}
          sub={k.needs_review.overdue ? `${k.needs_review.overdue} past the ${d.cycle.review_sla_days}-day turnaround` : "None overdue"}
          onClick={() => nav(k.needs_review.drill)}
        />
        <Figure i={2} label="Ineligible / Hold" value={k.ineligible_hold.value} sub="Rule candidates and authorised holds" onClick={() => nav(k.ineligible_hold.drill)} />
        <Figure i={3} label="Processing issues" value={k.processing_issues.value} sub="Technical failures, not coverage decisions" onClick={() => nav(k.processing_issues.drill)} />
      </Figures>
      <Tabs tabs={tabs} value={tab} onChange={setTab} variant="underline" />
      <div key={tab} className="anim-fade space-y-5">
        {tab === "overview" && (
          <>
            <LeakageHero d={d} />
            <div className="grid gap-5 lg:grid-cols-2">
              <ByCategory rows={d.by_category} />
              <div className="space-y-5">
                <ReviewMix rows={d.review_mix} />
                <Trend rows={d.trend} />
              </div>
            </div>
            <ByAdjuster rows={d.by_adjuster} />
            <div className="grid gap-5 lg:grid-cols-2">
              <CycleTime c={d.cycle} />
              <Card title="Cycle and rework" subtitle="How long claims take, and how often work is reopened">
                <dl className="grid grid-cols-2 gap-4">
                  <Stat label="Median days to close" value={d.cycle.median_days_to_close} sub={`${d.cycle.closed_claims} closed claims`} />
                  <Stat label="Median age of open claims" value={d.cycle.median_open_age_days} sub="days" />
                </dl>
                <Link to={d.reopen.drill} className="mt-4 flex items-center justify-between gap-3 rounded-lg bg-surface-2 px-3 py-2.5 text-[13px] hover:bg-surface-3">
                  <span className="inline-flex items-center gap-2 text-fg-2">
                    <RotateCcw className="size-4 text-fg-3" aria-hidden /> Reopened claims
                  </span>
                  <span className="num font-semibold text-fg">
                    {d.reopen.claims}
                    {d.reopen.rate != null && <span className="ml-1.5 text-[11.5px] font-normal text-fg-3">{(d.reopen.rate * 100).toFixed(0)}% of claims</span>}
                  </span>
                </Link>
              </Card>
            </div>
          </>
        )}
        {tab !== "overview" &&
          (rep.data ? (
            <>
              {tab === "settlement" && (
                <>
                  <Figures cols={3}>
                    <Figure label="Recommended" value={<Amount value={money(rep.data.settlement.totals.recommended, true)} />} />
                    <Figure label="Approved" value={<Amount value={money(rep.data.settlement.totals.approved, true)} />} />
                    <Figure label="Paid, confirmed" value={<Amount value={money(rep.data.settlement.totals.paid, true)} />} />
                  </Figures>
                  <SettlementTab d={rep.data} />
                </>
              )}
              {tab === "ai" && <AiTab d={rep.data} />}
              {tab === "productivity" && <ProductivityTab d={rep.data} />}
            </>
          ) : rep.isPending ? (
            <Skeleton className="h-64 rounded-[14px]" />
          ) : (
            <ErrorBox error={rep.error} />
          ))}
      </div>
    </div>
  );
}

function Stat({ label, value, sub }: { label: string; value: number | null; sub: string }) {
  return (
    <div>
      <dt className="text-[12.5px] font-medium text-fg-2">{label}</dt>
      <dd className="num mt-1.5 text-[26px] leading-none font-semibold text-fg">{value ?? "—"}</dd>
      <dd className="mt-1 text-[11.5px] text-fg-3">{sub}</dd>
    </div>
  );
}
