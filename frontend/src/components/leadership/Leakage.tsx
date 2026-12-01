import { Link } from "react-router";
import { ChevronRight } from "lucide-react";
import type { LeadershipT, LeakSplit } from "../../types/leadership";
import { money } from "../../format";
import { Amount, Card, cx } from "../ui";
import { useMounted } from "../motion";

/* Leakage identified vs addressed (PRD v2.1 §15, §20). Identified is potential, never savings; only an accepted finding with
 * the "adjust" treatment is addressed. Widths use Number() for geometry only; amounts are formatted strings. */

const n = (v: string) => Number(v) || 0;

/** One stacked bar: addressed, still under review, accepted without an adjustment, dismissed. */
export function SplitBar({ s, className }: { s: LeakSplit; className?: string }) {
  const mounted = useMounted();
  const total = Math.max(1, n(s.identified));
  const parts = [
    { v: n(s.addressed), c: "bg-ok", t: "Addressed" },
    { v: n(s.under_review), c: "bg-warn", t: "Under review" },
    { v: n(s.accepted_no_adjustment), c: "bg-accent", t: "Accepted, no adjustment" },
    { v: n(s.dismissed), c: "bg-line-2", t: "Dismissed" },
  ];
  return (
    <div className={cx("flex h-2.5 overflow-hidden rounded-full bg-surface-3", className)} role="img" aria-label={parts.map((p) => `${p.t} ${money(String(p.v))}`).join(", ")}>
      {parts.map((p) => (
        <span key={p.t} className={p.c} title={`${p.t}: ${money(String(p.v), true)}`} style={{ width: mounted ? `${(p.v / total) * 100}%` : "0%", transition: "width 800ms var(--ease-expressive)" }} />
      ))}
    </div>
  );
}

export function LeakageHero({ d }: { d: LeadershipT }) {
  const l = d.leakage;
  const pctAddr = n(l.identified) ? Math.round((n(l.addressed) / n(l.identified)) * 100) : 0;
  return (
    <Card title="Leakage identified vs addressed" subtitle="Identified is the potential amount flagged on findings. It is not savings until a reviewer accepts it with a settlement adjustment.">
      <div className="grid gap-5 sm:grid-cols-2">
        <Link to={l.drill} className="group block rounded-lg p-1 -m-1 hover:bg-surface-2" title="Open the claims behind this figure">
          <div className="text-[12.5px] font-medium text-fg-2">Identified (potential)</div>
          <div className="num mt-1.5 text-[30px] leading-none font-semibold text-fg">
            <Amount value={money(l.identified, true)} />
          </div>
          <div className="mt-1.5 text-[11.5px] text-fg-3">{l.counts.findings} findings with an amount</div>
        </Link>
        <Link to={l.drill_review} className="group block rounded-lg p-1 -m-1 hover:bg-surface-2" title="Open the claims that still need a reviewer">
          <div className="text-[12.5px] font-medium text-fg-2">Addressed (accepted with adjustment)</div>
          <div className="num mt-1.5 text-[30px] leading-none font-semibold text-ok">
            <Amount value={money(l.addressed, true)} />
          </div>
          <div className="mt-1.5 text-[11.5px] text-fg-3">
            {l.counts.addressed} findings · {pctAddr}% of identified
          </div>
        </Link>
      </div>
      <SplitBar s={l} className="mt-5" />
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[12px] text-fg-2">
        <Key c="bg-ok" label="Addressed" v={l.addressed} />
        <Key c="bg-warn" label="Under review" v={l.under_review} />
        <Key c="bg-accent" label="Accepted, no adjustment" v={l.accepted_no_adjustment} />
        <Key c="bg-line-2" label="Dismissed" v={l.dismissed} />
      </ul>
    </Card>
  );
}

function Key({ c, label, v }: { c: string; label: string; v: string }) {
  return (
    <li className="inline-flex items-center gap-1.5">
      <span className={cx("size-2 rounded-full", c)} aria-hidden />
      {label} <span className="num font-medium text-fg">{money(v)}</span>
    </li>
  );
}

/** Leakage by category: each row links to the claims that carry it. */
export function ByCategory({ rows }: { rows: LeadershipT["by_category"] }) {
  const max = Math.max(1, ...rows.map((r) => n(r.identified)));
  return (
    <Card title="Leakage by category" subtitle="Select a category to open its claims in the Workbench" flush>
      {rows.length ? (
        <ul className="divide-y divide-line">
          {rows.map((r) => (
            <li key={r.category}>
              <Link to={r.drill} className="group flex items-center gap-3 px-4 py-3 hover:bg-surface-2 sm:px-5">
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="truncate text-[13.5px] font-medium text-fg">{r.label}</span>
                    <span className="num shrink-0 text-[13.5px] font-semibold text-fg">{money(r.identified)}</span>
                  </div>
                  <div style={{ width: `${Math.max(6, (n(r.identified) / max) * 100)}%` }} className="mt-1.5">
                    <SplitBar s={r} />
                  </div>
                  <div className="mt-1 text-[11.5px] text-fg-3">
                    {money(r.addressed)} addressed · {money(r.under_review)} under review · {r.open_findings} open
                  </div>
                </div>
                <ChevronRight className="size-4 shrink-0 text-fg-3 transition-transform group-hover:translate-x-0.5" aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="px-5 py-6 text-[13px] text-fg-3">No findings carry an amount yet.</p>
      )}
    </Card>
  );
}
