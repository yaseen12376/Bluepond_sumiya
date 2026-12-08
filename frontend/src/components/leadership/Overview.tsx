import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { ArrowUpRight } from "lucide-react";
import type { LeadershipT } from "../../types/leadership";
import { money, plural } from "../../format";
import { Donut, useMounted, type Seg } from "../motion";
import { cx } from "../ui";

/* The dashboard overview in the client's reference layout (all pages, 5 Dec 2026): two rings (where open claims stand,
 * potential leakage by category), the claims received each month, and the leakage status. Calm: ink and one accent,
 * amber only for what waits, red only for ineligible or held. Every row, point and bar opens its claims in the Workbench.
 * Geometry uses Number(); every amount shown is the server's string, formatted. */

const n = (v: string) => Number(v) || 0;

/** "$79.9K" for a ring's centre; the exact figure is beside it. */
function compact(v: string): string {
  const x = n(v);
  if (x >= 1e6) return `$${(x / 1e6).toFixed(x >= 1e7 ? 0 : 1)}M`;
  if (x >= 1e4) return `$${(x / 1e3).toFixed(x >= 1e5 ? 0 : 1)}K`;
  return money(v);
}

/** A panel: title and a quiet line under it, no rule between them. */
function Panel({ title, sub, action, children, className }: { title: string; sub: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx("card flex flex-col p-5", className)}>
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-[14.5px] font-semibold tracking-[-0.01em] text-fg">{title}</h2>
          <p className="mt-0.5 text-[12px] text-fg-3">{sub}</p>
        </div>
        {action}
      </header>
      {children}
    </section>
  );
}

/** One legend row: swatch, name, figure, and a share; it opens its claims. */
function LegendRow({ seg, figure, share, to, active, onActive }: { seg: Seg; figure: ReactNode; share?: string; to?: string; active: boolean; onActive: (k: string | null) => void }) {
  const body = (
    <>
      <span aria-hidden className="size-2 shrink-0 rounded-[2px]" style={{ background: seg.color }} />
      <span className="min-w-0 flex-1 truncate text-fg-2 group-hover:text-fg">{seg.label}</span>
      <span className="num font-medium text-fg">{figure}</span>
      {share !== undefined && <span className="num w-10 text-right text-[11.5px] text-fg-3">{share}</span>}
    </>
  );
  const cls = cx(
    "group flex items-center gap-2.5 border-t border-line py-[7px] text-[13px] transition-opacity duration-150",
    !active && "opacity-40",
  );
  return (
    <li onMouseEnter={() => onActive(seg.key)} onMouseLeave={() => onActive(null)} onFocus={() => onActive(seg.key)} onBlur={() => onActive(null)}>
      {to ? (
        <Link to={to} className={cx(cls, "rounded-sm outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent")}>
          {body}
        </Link>
      ) : (
        <div className={cls}>{body}</div>
      )}
    </li>
  );
}

const OUTCOME_COLOR: Record<string, string> = {
  needs_review: "var(--am)",
  proceeding: "var(--tx)",
  ineligible_hold: "var(--rd)",
  processing_issues: "var(--t3)",
};
const OUTCOME_ORDER = ["needs_review", "proceeding", "ineligible_hold", "processing_issues"];
const OUTCOME_WORD: Record<string, string> = {
  needs_review: "Needs review",
  proceeding: "Proceeding",
  ineligible_hold: "Ineligible / hold",
  processing_issues: "Processing issues",
};

/** Audit Outcome in the client's prototype words (7 Dec 2026): every claim in the period is audited without leakage,
 *  audited with leakage (a reviewer confirmed it with an adjustment: potential leakage is not savings), or a pending
 *  audit. An older server without `outcome` gets the open claims by Workbench queue. */
export function AuditOutcome({ rows, outcome }: { rows: LeadershipT["review_mix"]; outcome?: LeadershipT["outcome"] }) {
  const [active, setActive] = useState<string | null>(null);
  if (outcome) {
    const parts = [
      { key: "without", label: "Claims Without Leakage", value: outcome.without, color: "var(--gn)", to: outcome.drill_audited },
      { key: "with", label: "Claims With Leakage", value: outcome.with, color: "var(--ac)", to: outcome.drill_audited },
      { key: "pending", label: "Pending Audits", value: outcome.pending, color: "var(--am)", to: outcome.drill_pending },
    ];
    const all = parts.reduce((s, p) => s + p.value, 0);
    const osegs: Seg[] = parts.map((p) => ({ key: p.key, label: p.label, value: p.value, color: p.color }));
    return (
      <Panel title="Audit Outcome" sub="Share of claims by audit outcome in the period · leakage counts once a reviewer confirms it">
        <div className="mt-4 flex flex-1 flex-col items-center gap-5 sm:flex-row">
          <Donut segs={osegs} size={132} stroke={13} active={active} onActive={setActive}>
            <div>
              <div className="num text-[26px] leading-none font-semibold tracking-[-0.02em] text-fg">{all}</div>
              <div className="mt-1 text-[11px] text-fg-3">Total Claims</div>
            </div>
          </Donut>
          <ul className="w-full min-w-0 flex-1">
            {parts.map((p, i) => (
              <LegendRow
                key={p.key}
                seg={osegs[i]}
                figure={p.value}
                share={all ? `${((p.value / all) * 100).toFixed(1)}%` : "—"}
                to={p.to}
                active={!active || active === p.key}
                onActive={setActive}
              />
            ))}
          </ul>
        </div>
      </Panel>
    );
  }
  const sorted = [...rows].sort((a, b) => OUTCOME_ORDER.indexOf(a.queue) - OUTCOME_ORDER.indexOf(b.queue));
  const total = sorted.reduce((s, r) => s + r.count, 0);
  const segs: Seg[] = sorted.map((r) => ({ key: r.queue, label: OUTCOME_WORD[r.queue] ?? r.label, value: r.count, color: OUTCOME_COLOR[r.queue] ?? "var(--ac)" }));
  const overlap = sorted.some((r) => r.queue === "processing_issues" && r.count > 0);
  return (
    <Panel title="Audit Outcome" sub={overlap ? "Open claims by queue · a processing issue can also sit in another queue" : "Open claims by where they stand"}>
      <div className="mt-4 flex flex-1 flex-col items-center gap-5 sm:flex-row">
        <Donut segs={segs} size={132} stroke={13} active={active} onActive={setActive}>
          <div>
            <div className="num text-[26px] leading-none font-semibold tracking-[-0.02em] text-fg">{total}</div>
            <div className="mt-1 text-[11px] text-fg-3">{total === 1 ? "claim" : "claims"}</div>
          </div>
        </Donut>
        <ul className="w-full min-w-0 flex-1">
          {sorted.map((r, i) => (
            <LegendRow
              key={r.queue}
              seg={segs[i]}
              figure={r.count}
              share={total ? `${Math.round((r.count / total) * 100)}%` : "—"}
              to={r.drill}
              active={!active || active === r.queue}
              onActive={setActive}
            />
          ))}
        </ul>
      </div>
    </Panel>
  );
}

// the accent, deepest first, mixed toward the page so the ramp reads in both themes; the rest in a quiet line colour
const RAMP = [
  "color-mix(in oklab, var(--ac) 58%, var(--tx))",
  "var(--ac)",
  "color-mix(in oklab, var(--ac) 66%, var(--sf))",
  "color-mix(in oklab, var(--ac) 42%, var(--sf))",
  "color-mix(in oklab, var(--ac) 24%, var(--sf))",
];

/** Potential leakage by category: the five biggest and the rest as one row, which opens the full list below. */
export function CategoryRing({ rows, total, onAll }: { rows: LeadershipT["by_category"]; total: string; onAll: () => void }) {
  const [active, setActive] = useState<string | null>(null);
  const top = rows.slice(0, 5);
  const rest = rows.slice(5);
  const restSum = rest.reduce((s, r) => s + n(r.identified), 0);
  const segs: Seg[] = [
    ...top.map((r, i) => ({ key: r.category, label: r.label, value: n(r.identified), color: RAMP[i] })),
    ...(rest.length ? [{ key: "_rest", label: `${plural(rest.length, "other")}`, value: restSum, color: "var(--bd2)" }] : []),
  ];
  return (
    <Panel
      title="Leakage by Category"
      sub="Potential, biggest first · not savings until confirmed"
      action={
        rows.length > 0 && (
          <button type="button" onClick={onAll} className="shrink-0 text-[12.5px] font-medium text-fg-3 hover:text-fg">
            All {rows.length}
          </button>
        )
      }
    >
      {rows.length ? (
        <div className="mt-4 flex flex-1 flex-col items-center gap-5 sm:flex-row">
          <Donut segs={segs} size={132} stroke={13} active={active} onActive={setActive}>
            <div>
              <div className="num text-[19px] leading-none font-semibold tracking-[-0.02em] text-fg">{compact(total)}</div>
              <div className="mt-1 text-[11px] text-fg-3">Potential Leakage</div>
            </div>
          </Donut>
          <ul className="w-full min-w-0 flex-1">
            {top.map((r, i) => (
              <LegendRow key={r.category} seg={segs[i]} figure={money(r.identified)} to={r.drill} active={!active || active === r.category} onActive={setActive} />
            ))}
            {rest.length > 0 && (
              <li onMouseEnter={() => setActive("_rest")} onMouseLeave={() => setActive(null)}>
                <button
                  type="button"
                  onClick={onAll}
                  className="group flex w-full items-center gap-2.5 border-t border-line py-[7px] text-left text-[13px] outline-none focus-visible:outline-2 focus-visible:outline-accent"
                >
                  <span aria-hidden className="size-2 shrink-0 rounded-[2px] bg-line-2" />
                  <span className="min-w-0 flex-1 truncate text-fg-3 group-hover:text-fg">{plural(rest.length, "other category", "other categories")}</span>
                  <span className="num font-medium text-fg-2">{money(String(restSum))}</span>
                </button>
              </li>
            )}
          </ul>
        </div>
      ) : (
        <p className="mt-6 text-[13px] text-fg-3">No finding carries an amount in this period.</p>
      )}
    </Panel>
  );
}

/** Audit Performance Trend (the client's prototype, 7 Dec 2026): Claims Received each month and, of those, Claims
 *  Audited (nothing left open for a person); each month opens its claims. */
export function ClaimsReceived({ rows }: { rows: LeadershipT["trend"] }) {
  const nav = useNavigate();
  const mounted = useMounted();
  const [hover, setHover] = useState<string | null>(null);
  const W = 520;
  const H = 168;
  const pad = { l: 14, r: 14, t: 26, b: 26 };
  const max = Math.max(1, ...rows.map((r) => r.claims));
  const span = W - pad.l - pad.r;
  const x = (i: number) => (rows.length === 1 ? W / 2 : pad.l + 18 + ((span - 36) * i) / (rows.length - 1));
  const y = (v: number) => pad.t + (H - pad.t - pad.b) * (1 - v / max);
  const years = new Set(rows.map((r) => r.month.slice(0, 4))).size > 1;
  const label = (m: string) =>
    new Date(`${m}-01T00:00:00`).toLocaleDateString("en-US", years ? { month: "short", year: "2-digit" } : { month: "short" });
  const pts = rows.map((r, i) => [x(i), y(r.claims)] as const);
  const line = pts.map(([a, b]) => `${a},${b}`).join(" ");
  const area = pts.length > 1 ? `M${pts[0][0]} ${H - pad.b} L${line.replaceAll(" ", " L")} L${pts[pts.length - 1][0]} ${H - pad.b} Z` : "";
  const total = rows.reduce((s, r) => s + r.claims, 0);
  const hasAud = rows.some((r) => r.audited !== undefined);
  const apts = rows.map((r, i) => [x(i), y(r.audited ?? 0)] as const);
  const aline = apts.map(([a, b]) => `${a},${b}`).join(" ");
  const swatch = (c: string, t: string) => (
    <span className="inline-flex items-center gap-1.5">
      <i aria-hidden className="inline-block h-[3px] w-4 rounded-full" style={{ background: c }} />
      {t}
    </span>
  );
  return (
    <Panel
      title="Audit Performance Trend"
      sub={`By month received · ${plural(total, "claim")}`}
      action={
        hasAud && (
          <div className="flex shrink-0 flex-wrap items-center gap-3 text-[11.5px] font-medium text-fg-3">
            {swatch("var(--ac)", "Claims Received")}
            {swatch("var(--gn)", "Claims Audited")}
          </div>
        )
      }
    >
      {rows.length ? (
        <svg viewBox={`0 0 ${W} ${H}`} className="mt-3 h-auto w-full overflow-visible" role="img" aria-label={rows.map((r) => `${label(r.month)}: ${r.claims}`).join(", ")}>
          {[0, 0.5, 1].map((t) => (
            <line key={t} x1={pad.l} x2={W - pad.r} y1={y(max * t)} y2={y(max * t)} stroke={t === 0 ? "var(--bd2)" : "var(--bd)"} strokeDasharray={t === 0 ? undefined : "2 4"} />
          ))}
          {area && <path d={area} fill="var(--ac)" opacity={mounted ? 0.09 : 0} style={{ transition: "opacity 700ms var(--ease-expressive) 200ms" }} />}
          {pts.length > 1 && (
            <polyline
              points={line}
              fill="none"
              stroke="var(--ac)"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
              pathLength={1}
              strokeDasharray={1}
              strokeDashoffset={mounted ? 0 : 1}
              style={{ transition: "stroke-dashoffset 900ms var(--ease-expressive)" }}
            />
          )}
          {hasAud && apts.length > 1 && (
            <polyline
              points={aline}
              fill="none"
              stroke="var(--gn)"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
              pathLength={1}
              strokeDasharray={1}
              strokeDashoffset={mounted ? 0 : 1}
              style={{ transition: "stroke-dashoffset 900ms var(--ease-expressive) 150ms" }}
            />
          )}
          {rows.map((r, i) => {
            const [px, py] = pts[i];
            const on = hover === r.month;
            return (
              <g
                key={r.month}
                role="link"
                tabIndex={0}
                aria-label={`${label(r.month)}: ${plural(r.claims, "claim")}, ${money(r.identified)} potential leakage. Open these claims`}
                className="cursor-pointer outline-none"
                onClick={() => nav(r.drill)}
                onKeyDown={(e) => e.key === "Enter" && nav(r.drill)}
                onMouseEnter={() => setHover(r.month)}
                onMouseLeave={() => setHover(null)}
                onFocus={() => setHover(r.month)}
                onBlur={() => setHover(null)}
              >
                <title>{`${label(r.month)}: ${plural(r.claims, "claim")} received${hasAud ? `, ${r.audited ?? 0} audited` : ""} · ${money(r.identified)} potential`}</title>
                <rect x={px - 24} y={0} width={48} height={H} fill="transparent" />
                {on && <line x1={px} x2={px} y1={pad.t - 6} y2={H - pad.b} stroke="var(--bd2)" />}
                <circle
                  cx={px}
                  cy={py}
                  r={on ? 5 : 3.75}
                  fill="var(--ac)"
                  stroke="var(--sf)"
                  strokeWidth={2}
                  style={{ transition: "r 150ms var(--ease-snap), opacity 400ms", opacity: mounted ? 1 : 0, transitionDelay: `${300 + i * 60}ms` }}
                />
                <text x={px} y={py - 11} textAnchor="middle" fontSize={11} fontWeight={on ? 600 : 500} fill="var(--tx)" className="num">
                  {r.claims}
                </text>
                {hasAud && (
                  <>
                    <circle
                      cx={apts[i][0]}
                      cy={apts[i][1]}
                      r={on ? 4.5 : 3.25}
                      fill="var(--gn)"
                      stroke="var(--sf)"
                      strokeWidth={2}
                      style={{ transition: "r 150ms var(--ease-snap), opacity 400ms", opacity: mounted ? 1 : 0, transitionDelay: `${360 + i * 60}ms` }}
                    />
                    {apts[i][1] - py > 14 && apts[i][1] + 16 < H - 20 && (
                      <text x={px} y={apts[i][1] + 16} textAnchor="middle" fontSize={11} fontWeight={on ? 600 : 500} fill="var(--gn)" className="num">
                        {r.audited ?? 0}
                      </text>
                    )}
                  </>
                )}
                <text x={px} y={H - 7} textAnchor="middle" fontSize={10.5} fill={on ? "var(--tx)" : "var(--t3)"}>
                  {label(r.month)}
                </text>
              </g>
            );
          })}
        </svg>
      ) : (
        <p className="mt-6 text-[13px] text-fg-3">No claims were received in this period.</p>
      )}
    </Panel>
  );
}

/** Where the potential leakage stands: identified, under review, confirmed with an adjustment, dismissed. */
export function LeakageStatus({ l }: { l: LeadershipT["leakage"] }) {
  const mounted = useMounted();
  const top = Math.max(1, n(l.identified));
  const bars = [
    { k: "identified", label: "Potential Leakage", v: l.identified, c: "color-mix(in oklab, var(--ac) 58%, var(--tx))", to: l.drill },
    { k: "review", label: "Under review", v: l.under_review, c: "var(--am)", to: l.drill_review },
    { k: "addressed", label: "Validated Leakage", v: l.addressed, c: "var(--gn)" },
    ...(n(l.accepted_no_adjustment) ? [{ k: "kept", label: "Accepted, no adjustment", v: l.accepted_no_adjustment, c: "var(--ac)" }] : []),
    { k: "dismissed", label: "Dismissed", v: l.dismissed, c: "var(--t3)", muted: true },
  ];
  const pct = n(l.identified) ? Math.round((n(l.addressed) / n(l.identified)) * 100) : 0;
  return (
    <Panel
      title="Financial Leakage Status"
      sub={`Not savings until a reviewer confirms it · ${pct}% confirmed so far`}
      action={
        <Link to={l.drill_review} className="inline-flex shrink-0 items-center gap-1 text-[12.5px] font-medium text-fg-3 hover:text-fg">
          Review <ArrowUpRight className="size-3.5" aria-hidden />
        </Link>
      }
    >
      <ul className="mt-4 grid flex-1 content-start gap-3.5">
        {bars.map((b, i) => {
          const row = (
            <>
              <div className={cx("flex items-baseline gap-3 text-[13px]", b.muted ? "text-fg-3" : "text-fg-2")}>
                <span className="min-w-0 flex-1 truncate">{b.label}</span>
                <span className={cx("num font-medium", b.muted ? "text-fg-2" : "text-fg")}>{money(b.v)}</span>
              </div>
              <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-surface-3">
                <div
                  className="h-full rounded-full"
                  style={{
                    background: b.c,
                    width: mounted ? `${(n(b.v) / top) * 100}%` : "0%",
                    transition: `width 800ms var(--ease-expressive) ${i * 70}ms`,
                  }}
                />
              </div>
            </>
          );
          return (
            <li key={b.k}>
              {b.to ? (
                <Link to={b.to} className="block rounded-sm outline-none hover:[&_span]:text-fg focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent" title="Open these claims">
                  {row}
                </Link>
              ) : (
                row
              )}
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}
