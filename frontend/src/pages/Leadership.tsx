import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { Download, RotateCcw } from "lucide-react";
import { useAuth } from "../auth";
import { dateTime, money, plural } from "../format";
import { useLeadership, useLeadershipReports } from "../queries/leadership";
import { ByAdjuster, CycleTime } from "../components/leadership/Breakdowns";
import { ByCategory } from "../components/leadership/Leakage";
import { AuditOutcome, CategoryRing, ClaimsReceived, LeakageStatus } from "../components/leadership/Overview";
import { PeriodSwitch, periodQuery, periodText, usePeriod } from "../components/leadership/Period";
import { Amount, btnClass, Card, cx, ErrorBox, Figure, Figures, PageHeader, Skeleton, Tabs, type TabDef } from "../components/ui";
import { AiTab, ProductivityTab, SettlementTab } from "./Reports";

/** Leadership Dashboard (PRD v2.1 §3.3, §4), in the client's reference layout (all pages, 5 Dec 2026). Only users with
 *  `portfolio.view`; everyone else goes to the Workbench. A reporting period on top (All, Month, Quarter, Year, Custom)
 *  narrows every figure on the server; four headline figures; where open claims stand and potential leakage by category
 *  as rings; claims received by month; the leakage status. The team, the full category list, the settlement register,
 *  AI quality and productivity follow as tabs. Every figure opens its claims in the Workbench, for the same period. */

const TABS = ["team", "categories", "settlement", "ai", "productivity"] as const;
type TabKey = (typeof TABS)[number];

export default function Leadership() {
  const { can } = useAuth();
  if (!can("portfolio.view")) return <Navigate to="/workbench" replace />;
  return <Dashboard />;
}

function Dashboard() {
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const [period, setPeriod] = usePeriod();
  const qs = periodQuery(period);
  const tab: TabKey = TABS.find((k) => k === params.get("tab")) ?? "team";
  const q = useLeadership(qs);
  const reportTab = tab === "settlement" || tab === "ai" || tab === "productivity";
  const rep = useLeadershipReports(reportTab, qs);
  const d = q.data;

  const setTab = (k: TabKey, scroll = false) => {
    setParams(
      (p) => {
        if (k === "team") p.delete("tab");
        else p.set("tab", k);
        return p;
      },
      { replace: true },
    );
    if (scroll) requestAnimationFrame(() => document.getElementById("dash-tabs")?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };

  const header = (
    <PageHeader
      title="Leadership Dashboard"
      sub={
        <>
          Overall claim audit performance, financial impact and audit health
          {d && (
            <span className="mt-0.5 block text-[12px] text-fg-3">
              {periodText(period)} · {d.currencies.join(", ")} · as of {dateTime(d.as_of)} UTC · Business Income not included
            </span>
          )}
        </>
      }
      actions={
        <>
          <PeriodSwitch period={period} onChange={setPeriod} />
          <a href={`/api/leadership/summary.xlsx${qs}`} download className={btnClass("secondary", "sm")} title="Download these figures for this period as an Excel workbook">
            <Download className="size-4" aria-hidden /> Export
          </a>
        </>
      }
    />
  );

  if (q.isPending)
    return (
      <div className="space-y-5">
        {header}
        <Skeleton className="h-[104px] rounded-xl" />
        <div className="grid gap-5 lg:grid-cols-2">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-[236px] rounded-[14px]" />
          ))}
        </div>
      </div>
    );
  if (!d)
    return (
      <div className="space-y-5">
        {header}
        <ErrorBox error={q.error} />
      </div>
    );
  const k = d.kpis;
  const l = d.leakage;
  const pct = Number(l.identified) ? Math.round((Number(l.addressed) / Number(l.identified)) * 100) : 0;

  const tabs: TabDef<TabKey>[] = [
    { key: "team", label: "Team and cycle time" },
    { key: "categories", label: "All categories", count: d.by_category.length },
    { key: "settlement", label: "Settlements", count: rep.data?.settlement.rows.length },
    { key: "ai", label: "AI quality", count: rep.data?.ai.waiting, tone: rep.data?.ai.waiting ? "amber" : undefined },
    { key: "productivity", label: "Productivity" },
  ];

  return (
    <div className={cx("space-y-5 transition-opacity duration-200", q.isPlaceholderData && "opacity-60")} aria-busy={q.isPlaceholderData}>
      {header}

      <Figures>
        <Figure i={0} label="Total Claims" value={k.claims.value} sub={`${k.claims.open} open · ${k.claims.closed} closed`} onClick={() => nav(k.claims.drill)} title="Open these claims in the Workbench" />
        <Figure
          i={1}
          label="Potential Leakage"
          value={<Amount value={money(l.identified)} />}
          sub={`${plural(l.counts.findings, "finding")} · not savings yet`}
          onClick={() => nav(l.drill)}
          title="Open the claims that carry it"
        />
        <Figure
          i={2}
          label="Pending Claims"
          value={k.needs_review.value}
          sub={k.needs_review.overdue ? <span className="text-warn">{k.needs_review.overdue} past the {d.cycle.review_sla_days}-day turnaround</span> : "None overdue"}
          onClick={() => nav(k.needs_review.drill)}
        />
        <Figure
          i={3}
          label="Validated Leakage"
          value={<Amount value={money(l.addressed)} />}
          sub={pct ? `${pct}% of potential, accepted with an adjustment` : "Accepted with an adjustment"}
          onClick={() => nav(l.drill)}
        />
      </Figures>

      <div className="grid gap-5 lg:grid-cols-2">
        <AuditOutcome rows={d.review_mix} outcome={d.outcome} />
        <CategoryRing rows={d.by_category} total={l.identified} onAll={() => setTab("categories", true)} />
        <ClaimsReceived rows={d.trend} />
        <LeakageStatus l={l} />
      </div>

      <div id="dash-tabs" className="scroll-mt-20 pt-2">
        <Tabs tabs={tabs} value={tab} onChange={(t) => setTab(t)} variant="underline" />
      </div>
      <div key={tab} className="anim-fade space-y-5">
        {tab === "team" && (
          <>
            <ByAdjuster rows={d.by_adjuster} />
            <div className="grid gap-5 lg:grid-cols-2">
              <CycleTime c={d.cycle} />
              <Card title="Cycle and rework" subtitle="How long claims take, and how often work is reopened">
                <dl className="grid grid-cols-2 gap-4">
                  <Stat label="Median days to close" value={d.cycle.median_days_to_close} sub={plural(d.cycle.closed_claims, "closed claim")} />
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
        {tab === "categories" && <ByCategory rows={d.by_category} />}
        {reportTab &&
          (rep.data ? (
            <div className={cx("space-y-5 transition-opacity duration-200", rep.isPlaceholderData && "opacity-60")}>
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
            </div>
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
