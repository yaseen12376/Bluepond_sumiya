import { Link, useNavigate } from "react-router";
import { ChevronRight } from "lucide-react";
import type { LeadershipT } from "../../types/leadership";
import { money } from "../../format";
import { Card, cx } from "../ui";
import { SplitBar } from "./Leakage";

const n = (v: string) => Number(v) || 0;

/** Trend by month received: claims, identified and addressed. Plain SVG; each month links to its claims. */
export function Trend({ rows }: { rows: LeadershipT["trend"] }) {
  const nav = useNavigate();
  const W = 560;
  const H = 150;
  const pad = { l: 8, r: 8, t: 10, b: 24 };
  const max = Math.max(1, ...rows.map((r) => n(r.identified)));
  const slot = (W - pad.l - pad.r) / Math.max(1, rows.length);
  const bw = Math.min(26, slot / 2.6);
  const y = (v: number) => pad.t + (H - pad.t - pad.b) * (1 - v / max);
  const label = (m: string) => new Date(`${m}-01T00:00:00`).toLocaleDateString(undefined, { month: "short" });
  return (
    <Card title="Trend by month received" subtitle="Leakage identified and addressed on claims received each month">
      {rows.length ? (
        <>
          <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Leakage identified and addressed by month">
            <line x1={pad.l} x2={W - pad.r} y1={H - pad.b} y2={H - pad.b} stroke="var(--bd)" />
            {rows.map((r, i) => {
              const cx0 = pad.l + slot * i + slot / 2;
              const a = n(r.identified);
              const b = n(r.addressed);
              return (
                <g key={r.month} role="link" tabIndex={0} className="cursor-pointer outline-none" onClick={() => nav(r.drill)} onKeyDown={(e) => e.key === "Enter" && nav(r.drill)} aria-label={`${r.month}: ${r.claims} claims, ${money(r.identified)} identified, ${money(r.addressed)} addressed`}>
                  <title>{`${r.month}: ${r.claims} claims · identified ${money(r.identified, true)} · addressed ${money(r.addressed, true)}`}</title>
                  <rect x={cx0 - slot / 2} y={0} width={slot} height={H} fill="transparent" />
                  <rect x={cx0 - bw - 1} y={y(a)} width={bw} height={H - pad.b - y(a)} rx={3} fill="var(--ac)" opacity={0.85} />
                  <rect x={cx0 + 1} y={y(b)} width={bw} height={H - pad.b - y(b)} rx={3} fill="var(--gn)" />
                  <text x={cx0} y={H - 8} textAnchor="middle" fontSize={10.5} fill="var(--t3)">
                    {label(r.month)}
                  </text>
                </g>
              );
            })}
          </svg>
          <div className="mt-1 flex gap-4 text-[12px] text-fg-2">
            <span className="inline-flex items-center gap-1.5">
              <span className="size-2 rounded-sm bg-accent" /> Identified
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="size-2 rounded-sm bg-ok" /> Addressed
            </span>
          </div>
        </>
      ) : (
        <p className="text-[13px] text-fg-3">No claims yet.</p>
      )}
    </Card>
  );
}

const MIX_COLOR: Record<string, string> = {
  proceeding: "bg-ok",
  needs_review: "bg-warn",
  ineligible_hold: "bg-danger",
  processing_issues: "bg-fg-3",
};

/** Review-status mix: where open claims stand, one segment per Workbench queue. */
export function ReviewMix({ rows }: { rows: LeadershipT["review_mix"] }) {
  const total = Math.max(1, rows.reduce((s, r) => s + r.count, 0));
  return (
    <Card title="Review status" subtitle="Open claims by Workbench queue (Processing Issues can overlap another queue)">
      <div className="flex h-3 overflow-hidden rounded-full bg-surface-3">
        {rows.map((r) => (
          <Link key={r.queue} to={r.drill} title={`${r.label}: ${r.count}`} className={cx(MIX_COLOR[r.queue] ?? "bg-accent", "transition-[width] duration-700")} style={{ width: `${(r.count / total) * 100}%` }} />
        ))}
      </div>
      <ul className="mt-3 grid grid-cols-2 gap-2">
        {rows.map((r) => (
          <li key={r.queue}>
            <Link to={r.drill} className="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-[13px] hover:bg-surface-2">
              <span className="inline-flex items-center gap-2 text-fg-2">
                <span className={cx("size-2 rounded-full", MIX_COLOR[r.queue] ?? "bg-accent")} aria-hidden />
                {r.label}
              </span>
              <span className="num font-semibold text-fg">{r.count}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function ByAdjuster({ rows }: { rows: LeadershipT["by_adjuster"] }) {
  return (
    <Card title="By adjuster" subtitle="Open workload and leakage on each adjuster's claims" flush>
      {rows.length ? (
        <div className="overflow-x-auto">
          <table className="tbl tbl-hover">
            <thead>
              <tr>
                <th>Adjuster</th>
                <th className="text-right">Open</th>
                <th className="text-right">Needs review</th>
                <th className="text-right">Flags</th>
                <th className="min-w-[160px]">Identified / addressed</th>
                <th className="text-right">Median days to close</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.name}>
                  <td className="font-medium text-fg">{r.name}</td>
                  <td className="text-right tabular">
                    <Link to={r.drill} className="text-accent hover:underline">
                      {r.open}
                    </Link>
                  </td>
                  <td className="text-right tabular">
                    {r.needs_review ? (
                      <Link to={r.drill_review} className="font-medium text-warn hover:underline">
                        {r.needs_review}
                      </Link>
                    ) : (
                      <span className="text-fg-3">0</span>
                    )}
                  </td>
                  <td className="text-right tabular">{r.flags}</td>
                  <td>
                    <div className="num text-[12.5px] text-fg">
                      {money(r.identified)} <span className="text-fg-3">/</span> <span className="text-ok">{money(r.addressed)}</span>
                    </div>
                    <SplitBar className="mt-1 !h-1.5" s={{ identified: r.identified, addressed: r.addressed, under_review: String(n(r.identified) - n(r.addressed)), accepted_no_adjustment: "0", dismissed: "0", counts: { findings: 0, under_review: 0, addressed: 0 } }} />
                  </td>
                  <td className="text-right tabular">{r.median_cycle_days ?? <span className="text-fg-3">—</span>}</td>
                  <td className="text-right">
                    <Link to={r.drill} aria-label={`Open ${r.name}'s claims`}>
                      <ChevronRight className="inline size-4 text-fg-3" />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="px-5 py-6 text-[13px] text-fg-3">No claims yet.</p>
      )}
    </Card>
  );
}

function hours(h: number | null): string {
  if (h == null) return "—";
  return h < 48 ? `${h} h` : `${Math.round(h / 24)} d`;
}

/** Cycle time by module: median hours to complete and how many claims wait there now. */
export function CycleTime({ c }: { c: LeadershipT["cycle"] }) {
  return (
    <Card title="Cycle time" subtitle={`Median time to complete each module. Reviews are due ${c.review_sla_days} days after the oldest open item.`}>
      <ul className="divide-y divide-line">
        {c.stages.map((s) => (
          <li key={s.stage}>
            <Link to={s.drill} className="flex items-center justify-between gap-3 py-2 text-[13px] hover:text-accent">
              <span className="text-fg-2">{s.label}</span>
              <span className="flex items-baseline gap-4">
                <span className="text-[12px] text-fg-3">{s.waiting} waiting</span>
                <span className="num w-14 text-right font-semibold text-fg">{hours(s.median_hours)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}
