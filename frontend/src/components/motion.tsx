import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

const join = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

export const prefersReducedMotion = (): boolean =>
  typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** Typed helper for CSS custom properties, e.g. style={vars({ "--i": 2 })}. */
export const vars = (v: Record<string, string | number>) => v as CSSProperties;

/** Keeps an overlay mounted while its exit animation plays. */
export function usePresence(open: boolean, exitMs = 180): { mounted: boolean; state: "open" | "closed" } {
  const [mounted, setMounted] = useState(open);
  useEffect(() => {
    if (open) {
      setMounted(true);
      return;
    }
    const t = window.setTimeout(() => setMounted(false), prefersReducedMotion() ? 0 : exitMs);
    return () => window.clearTimeout(t);
  }, [open, exitMs]);
  return { mounted: open || mounted, state: open ? "open" : "closed" };
}

/** True one frame after mount, so CSS transitions can run from their initial state. */
export function useMounted(): boolean {
  const [m, setM] = useState(false);
  useEffect(() => {
    const r = requestAnimationFrame(() => setM(true));
    return () => cancelAnimationFrame(r);
  }, []);
  return m;
}

export function isTyping(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null;
  return !!t && (t.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName));
}

/** Global keyboard shortcut. `match` decides which key events trigger `handler`. */
export function useHotkey(match: (e: KeyboardEvent) => boolean, handler: (e: KeyboardEvent) => void, enabled = true) {
  const m = useRef(match);
  const h = useRef(handler);
  m.current = match;
  h.current = handler;
  useEffect(() => {
    if (!enabled) return;
    const fn = (e: KeyboardEvent) => {
      if (m.current(e)) h.current(e);
    };
    window.addEventListener("keydown", fn);
    return () => window.removeEventListener("keydown", fn);
  }, [enabled]);
}

/* ---------- count-up numbers ---------- */

const played = new Set<string>();
const fmtInt = (n: number) => Math.round(n).toLocaleString("en-US");
const wantsAnimation = (id: string | undefined, value: number) =>
  !prefersReducedMotion() && Number.isFinite(value) && value !== 0 && !(id && played.has(id));

/**
 * Animates a number from 0 once per page load (per `id`), then shows `final` verbatim.
 * `final` keeps money exact: the animation is decorative and the settled text is the API's Decimal string, formatted.
 */
export function CountUp({
  value,
  id,
  format = fmtInt,
  final,
  duration = 900,
  delay = 0,
  className,
}: {
  value: number;
  id?: string;
  format?: (n: number) => string;
  final?: string;
  duration?: number;
  delay?: number;
  className?: string;
}) {
  const [shown, setShown] = useState(() => (wantsAnimation(id, value) ? 0 : value));
  const cur = useRef(shown);
  useEffect(() => {
    const start = cur.current;
    if (start === value || !Number.isFinite(value)) {
      cur.current = value;
      setShown(value);
      return;
    }
    if (prefersReducedMotion()) {
      cur.current = value;
      setShown(value);
      return;
    }
    if (id) played.add(id);
    let raf = 0;
    const t0 = performance.now() + delay;
    const tick = (t: number) => {
      const p = Math.min(1, Math.max(0, (t - t0) / duration));
      const eased = p >= 1 ? 1 : 1 - Math.pow(2, -10 * p);
      const v = p >= 1 ? value : start + (value - start) * eased;
      cur.current = v;
      setShown(v);
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, duration, delay, id]);
  const end = final ?? format(value);
  const text = shown === value ? end : format(shown);
  return (
    <span className={join("inline-grid", className)}>
      <span className="sr-only">{end}</span>
      <span aria-hidden className="invisible col-start-1 row-start-1">
        {end}
      </span>
      <span aria-hidden className="col-start-1 row-start-1">
        {text}
      </span>
    </span>
  );
}

/* ---------- skeleton ---------- */

export function Skeleton({ className, style }: { className?: string; style?: CSSProperties }) {
  return <div aria-hidden className={join("skeleton", className)} style={style} />;
}

/* ---------- small charts (real data only, no invented series) ---------- */

export function Ring({
  value,
  size = 72,
  stroke = 8,
  color = "var(--ac)",
  track = "var(--sf3)",
  children,
  className,
}: {
  value: number;
  size?: number;
  stroke?: number;
  color?: string;
  track?: string;
  children?: ReactNode;
  className?: string;
}) {
  const mounted = useMounted();
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const v = Math.max(0, Math.min(1, Number.isFinite(value) ? value : 0));
  return (
    <div className={join("relative shrink-0", className)} style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90" aria-hidden>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} style={{ stroke: track }} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={mounted ? c * (1 - v) : c}
          opacity={v === 0 ? 0 : 1}
          style={{ stroke: color, transition: "stroke-dashoffset 900ms var(--ease-expressive)" }}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">{children}</div>
    </div>
  );
}

export interface Seg {
  key: string;
  label: string;
  value: number;
  color: string;
}

export function Donut({
  segs,
  size = 168,
  stroke = 20,
  active,
  onActive,
  children,
}: {
  segs: Seg[];
  size?: number;
  stroke?: number;
  active?: string | null;
  onActive?: (k: string | null) => void;
  children?: ReactNode;
}) {
  const mounted = useMounted();
  const total = segs.reduce((a, s) => a + s.value, 0);
  const r = (size - stroke - 6) / 2;
  const c = 2 * Math.PI * r;
  const gap = segs.filter((s) => s.value > 0).length > 1 ? 3 : 0;
  let acc = 0;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90" role="img" aria-label={segs.map((s) => `${s.label}: ${s.value}`).join(", ")}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} style={{ stroke: "var(--sf3)" }} />
        {segs.map((s, i) => {
          const len = total ? (s.value / total) * c : 0;
          const dash = Math.max(0, len - gap);
          const off = -acc;
          acc += len;
          if (!s.value) return null;
          return (
            <circle
              key={s.key}
              cx={size / 2}
              cy={size / 2}
              r={r}
              fill="none"
              strokeWidth={active === s.key ? stroke + 6 : stroke}
              strokeDasharray={`${mounted ? dash : 0} ${c}`}
              strokeDashoffset={off}
              opacity={active && active !== s.key ? 0.35 : 1}
              onMouseEnter={() => onActive?.(s.key)}
              onMouseLeave={() => onActive?.(null)}
              className="cursor-pointer"
              style={{
                stroke: s.color,
                transition: `stroke-dasharray 900ms var(--ease-expressive) ${i * 90}ms, stroke-width 150ms var(--ease-snap), opacity 150ms`,
              }}
            />
          );
        })}
      </svg>
      <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">{children}</div>
    </div>
  );
}

/** Horizontal bars with labels; widths grow from zero on mount. */
export function BarList({
  items,
  format = fmtInt,
}: {
  items: { key: string; label: ReactNode; value: number; color?: string; sub?: ReactNode; onClick?: () => void }[];
  format?: (n: number) => string;
}) {
  const mounted = useMounted();
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <ul className="space-y-2.5">
      {items.map((it, i) => {
        const Tag = it.onClick ? "button" : "div";
        return (
          <li key={it.key}>
            <Tag
              type={it.onClick ? "button" : undefined}
              onClick={it.onClick}
              className={join("group block w-full text-left", it.onClick && "cursor-pointer")}
            >
              <div className="flex items-baseline justify-between gap-3 text-sm">
                <span className="truncate text-fg-2 group-hover:text-fg">{it.label}</span>
                <span className="shrink-0 font-semibold text-fg tabular">{format(it.value)}</span>
              </div>
              <div className="mt-1 h-2 overflow-hidden rounded-full bg-surface-3">
                <div
                  className="h-full rounded-full"
                  style={{
                    width: mounted ? `${(it.value / max) * 100}%` : "0%",
                    background: it.color ?? "var(--ac)",
                    transition: `width 800ms var(--ease-expressive) ${i * 70}ms`,
                  }}
                />
              </div>
              {it.sub && <div className="mt-0.5 text-xs text-fg-3">{it.sub}</div>}
            </Tag>
          </li>
        );
      })}
    </ul>
  );
}
