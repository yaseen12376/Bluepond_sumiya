import { Link, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, BriefcaseBusiness, CircleCheckBig, FilePlus, History, Hourglass, ShieldCheck, TriangleExclamationPoint as TriangleAlert } from "lucide-react";
import { api } from "../api";
import { useAuth, useUser } from "../auth";
import type { ClaimCard, DashboardT } from "../types";
import { dateTime, money } from "../format";
import { recentIds, setWorkList } from "../navstate";
import { ClaimTable, isOpenClaim, LossType, needsOf } from "../components/ClaimTable";
import { Skeleton, vars } from "../components/motion";
import { Button, Card, cx, Empty, ErrorBox, Figure, Figures, PageHeader } from "../components/ui";

/* Home (v2): who needs you, four numbers, the latest claims. The stage pipeline, status mix and models are on Reports
 * and Admin › System. */

function greeting(): string {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

type Need = { c: ClaimCard; why: string; tone: "danger" | "warn" | "accent"; rank: number };

/** Open claims waiting on someone: approvals for those who approve, then exceptions, then AI items to check. */
function needsYou(claims: ClaimCard[], can: (p: string) => boolean): Need[] {
  const out: Need[] = [];
  for (const c of claims) {
    if (!isOpenClaim(c)) continue;
    if (c.status === "pending_approval" && can("settlement.approve")) {
      out.push({ c, why: "Settlement waiting for your approval", tone: "accent", rank: 1e6 });
      continue;
    }
    const n = needsOf(c);
    if (n) out.push({ c, why: n.long[0].toUpperCase() + n.long.slice(1), tone: n.tone, rank: c.open_exceptions * 10 + c.items_to_review });
  }
  return out.sort((a, b) => b.rank - a.rank);
}

const DOT = { danger: "bg-danger", warn: "bg-warn", accent: "bg-accent" } as const;

/** The claims this user opened last, newest first: one click back into the work. */
function RecentlyViewed({ claims }: { claims: ClaimCard[] }) {
  if (!claims.length) return null;
  const ids = claims.map((c) => c.id);
  return (
    <section aria-labelledby="home-viewed" className="reveal -mt-2 flex flex-wrap items-center gap-2" style={vars({ "--i": 1 })}>
      <h2 id="home-viewed" className="mr-1 flex items-center gap-1.5 text-[12.5px] font-medium text-fg-3">
        <History className="size-3.5" aria-hidden />
        Recently viewed
      </h2>
      {claims.map((c) => (
        <Link
          key={c.id}
          to={`/claims/${c.id}`}
          onClick={() => setWorkList(ids, "Recently viewed")}
          title={[c.insured_name, c.status_label].filter(Boolean).join(" · ")}
          className="press group inline-flex max-w-[280px] min-w-0 items-center gap-2 rounded-lg bg-surface py-1 pr-3 pl-1 text-[13px] shadow-[var(--shadow-btn2)] transition-colors hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-accent max-sm:[&:nth-of-type(n+4)]:hidden"
        >
          <LossType value={c.loss_type} compact />
          <span className="mono-id shrink-0 font-medium text-accent">{c.id}</span>
          <span className="min-w-0 truncate text-fg-2 group-hover:text-fg">{c.insured_name ?? "Insured not recorded"}</span>
        </Link>
      ))}
    </section>
  );
}

function NeedsList({ items }: { items: Need[] }) {
  if (!items.length)
    return (
      <Empty icon={<ShieldCheck />} title="Nothing needs you right now">
        Open exceptions, AI items to check and approvals show up here.
      </Empty>
    );
  return (
    <ul className="-my-1 divide-y divide-line">
      {items.slice(0, 5).map(({ c, why, tone }, i) => (
        <li key={c.id} className="reveal" style={vars({ "--i": i + 3 })}>
          <Link
            to={`/claims/${c.id}`}
            onClick={() => setWorkList(items.map((n) => n.c.id), "Needs you")}
            className="group -mx-2 flex items-center gap-3 rounded-lg px-2 py-2.5 transition-colors hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-accent"
          >
            <LossType value={c.loss_type} compact />
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline gap-2">
                <span className="mono-id text-[13px] font-medium text-accent">{c.id}</span>
                <span className="truncate text-[13px] font-medium text-fg">{c.insured_name ?? "Insured not recorded"}</span>
              </div>
              <div className="mt-0.5 flex items-center gap-1.5 text-[12.5px] text-fg-2">
                <span aria-hidden className={cx("size-1.5 shrink-0 rounded-full", DOT[tone])} />
                <span className="truncate">{why}</span>
              </div>
            </div>
            <ArrowRight className="size-4 shrink-0 text-fg-3 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-accent" aria-hidden />
          </Link>
        </li>
      ))}
    </ul>
  );
}

function HomeSkeleton() {
  return (
    <div className="space-y-6">
      <Skeleton className="h-9 w-72" />
      <Skeleton className="h-[104px] rounded-xl" />
      <div className="grid gap-4 *:min-w-0 lg:grid-cols-5">
        <Skeleton className="h-80 rounded-xl lg:col-span-2" />
        <Skeleton className="h-80 rounded-xl lg:col-span-3" />
      </div>
    </div>
  );
}

export default function Dashboard() {
  const user = useUser();
  const { can } = useAuth();
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<DashboardT>("/api/dashboard"), refetchInterval: 30_000 });

  if (q.isPending) return <HomeSkeleton />;
  if (!q.data) return <ErrorBox error={q.error} />;
  const d = q.data;
  const k = d.kpis;
  const num = (v: number | string | undefined) => Number(v ?? 0);
  const open = d.claims.filter(isOpenClaim);
  const needs = needsYou(d.claims, can);
  const waiting = open.filter((c) => needsOf(c)).length;
  const recent = [...d.claims].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).slice(0, 6);
  const byId = new Map(d.claims.map((c) => [c.id, c]));
  const viewed = recentIds(user.id)
    .map((id) => byId.get(id))
    .filter((c): c is ClaimCard => !!c)
    .slice(0, 5);

  return (
    <div className="space-y-6">
      <PageHeader
        title={`${greeting()}, ${user.name.split(" ")[0]}`}
        sub={
          needs.length
            ? `${needs.length} ${needs.length === 1 ? "claim needs" : "claims need"} you · as of ${dateTime(d.as_of)}`
            : `Nothing waiting on you · as of ${dateTime(d.as_of)}`
        }
        actions={
          can("claim.create") && (
            <Button onClick={() => nav("/intake")}>
              <FilePlus className="size-4" /> New claim
            </Button>
          )
        }
      />

      <RecentlyViewed claims={viewed} />

      <Figures>
        <Figure
          id="home-open"
          i={0}
          label="Open claims"
          value={open.length}
          sub={`${money(k.reported_total)} reported`}
          action={<BriefcaseBusiness className="size-4 text-fg-3" aria-hidden />}
          onClick={() => nav("/workbench?status=open")}
        />
        <Figure
          id="home-waiting"
          i={1}
          label="Waiting on someone"
          value={waiting}
          sub={`${num(k.open_exceptions)} exceptions · ${num(k.items_to_review)} AI items`}
          action={<TriangleAlert className={cx("size-4", waiting ? "text-warn" : "text-fg-3")} aria-hidden />}
          onClick={() => nav("/workbench?attention=1")}
        />
        <Figure
          id="home-approval"
          i={2}
          label="Awaiting approval"
          value={num(k.pending_approval)}
          sub={num(k.pending_approval) ? "Settlements at an approval level" : "No settlement waiting"}
          action={<Hourglass className="size-4 text-fg-3" aria-hidden />}
          onClick={() => nav("/workbench?status=pending_approval")}
        />
        <Figure
          id="home-settled"
          i={3}
          label="Settled"
          value={d.by_status["Settled"] ?? 0}
          sub="Paid and confirmed by finance"
          action={<CircleCheckBig className="size-4 text-fg-3" aria-hidden />}
          onClick={() => nav("/workbench?status=settled")}
        />
      </Figures>

      <div className="grid gap-4 *:min-w-0 lg:grid-cols-5">
        <Card
          className="lg:col-span-2"
          title="Needs you"
          subtitle={needs.length ? "Most urgent first" : undefined}
          actions={
            needs.length > 5 ? (
              <Link to="/workbench?attention=1" className="link text-[13px]">
                All {needs.length}
              </Link>
            ) : undefined
          }
        >
          <NeedsList items={needs} />
        </Card>
        <Card
          className="lg:col-span-3"
          title="Recently updated"
          flush
          actions={
            <Link to="/workbench" className="link inline-flex items-center gap-1 text-[13px]">
              All claims <ArrowRight className="size-3.5" />
            </Link>
          }
        >
          <div onClickCapture={() => setWorkList(recent.map((c) => c.id), "Recently updated")}>
            <ClaimTable claims={recent} compact emptyText="No claims yet" />
          </div>
        </Card>
      </div>
    </div>
  );
}
