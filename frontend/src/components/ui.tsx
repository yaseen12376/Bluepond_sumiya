import {
  cloneElement,
  Component,
  isValidElement,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactElement,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { ChevronRight, CircleExclamationPoint as CircleAlert, CircleCheck, Info, LoaderCircle, ShieldCheck, X } from "lucide-react";
import { ApiError } from "../api";
import { titleCase } from "../format";
import { CountUp, useMounted, usePresence, vars } from "./motion";

export { Skeleton } from "./motion";

export function cx(...c: (string | false | null | undefined)[]): string {
  return c.filter(Boolean).join(" ");
}

export function errText(e: unknown): string {
  if (e instanceof ApiError) return e.problems.length ? `${e.message}: ${e.problems.join("; ")}` : e.message;
  return e instanceof Error ? e.message : String(e);
}

/* ---------- buttons ---------- */

export type Variant = "primary" | "secondary" | "ghost" | "danger" | "success" | "subtle" | "dark";
const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent-solid text-on-accent shadow-[var(--shadow-btn)] hover:brightness-[1.07]",
  secondary: "bg-surface text-fg shadow-[var(--shadow-btn2)] hover:bg-surface-2",
  ghost: "text-fg-2 hover:bg-surface-3 hover:text-fg",
  danger: "bg-surface text-danger shadow-[var(--shadow-btn2)] hover:bg-danger-soft",
  success:
    "bg-[#0d7a4e] text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.16),0_0_0_1px_#0a6340,0_1px_2px_rgb(6_60_38/0.3)] hover:brightness-110",
  subtle: "bg-accent-soft text-accent hover:brightness-[0.97]",
  dark: "bg-fg text-canvas hover:opacity-90",
};
const SIZES = { sm: "h-8 px-2.5 text-xs", md: "h-9 px-3.5 text-sm", lg: "h-10 px-4 text-sm" };
const BTN_BASE =
  "press inline-flex items-center justify-center gap-1.5 rounded-lg font-medium whitespace-nowrap transition-[filter,box-shadow,background-color,color,transform,opacity] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none disabled:brightness-100";

/** Button look for links (a Link must not wrap a <button>). */
export const btnClass = (variant: Variant = "primary", size: keyof typeof SIZES = "md", className?: string) =>
  cx(BTN_BASE, SIZES[size], VARIANTS[variant], className);

export function Button({
  variant = "primary",
  size = "md",
  loading,
  className,
  children,
  disabled,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: keyof typeof SIZES; loading?: boolean }) {
  return (
    <button
      type="button"
      {...rest}
      disabled={disabled || loading}
      className={btnClass(variant, size, className)}
    >
      {loading && <LoaderCircle className="size-4 animate-spin" />}
      {children}
    </button>
  );
}

export function IconButton({ title, className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { title: string }) {
  return (
    <button
      type="button"
      title={title}
      aria-label={title}
      {...rest}
      className={cx(
        "press inline-flex size-7 items-center justify-center rounded-md text-fg-3 hover:bg-surface-3 hover:text-fg disabled:opacity-40",
        "focus-visible:outline-2 focus-visible:outline-accent",
        className,
      )}
    />
  );
}

/* ---------- surfaces ---------- */

export function Card({
  title,
  subtitle,
  actions,
  children,
  className,
  bodyClass,
  icon,
  flush,
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClass?: string;
  icon?: ReactNode;
  flush?: boolean;
}) {
  return (
    <section className={cx("card", className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b border-line px-5 py-3.5">
          <div className="min-w-0">
            <h2 className="flex items-center gap-2 text-[14.5px] font-semibold tracking-[-0.01em] text-fg [&_svg]:text-fg-3">
              {icon}
              {title}
            </h2>
            {subtitle && <p className="mt-0.5 text-xs text-fg-3">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cx(flush ? "" : "p-5", bodyClass)}>{children}</div>
    </section>
  );
}

/** Floating, sticky bar for a page's primary actions (sticky, not fixed: the page transition uses transform). */
export function ActionBar({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={cx(
        "glass anim-fade sticky bottom-3 z-20 flex flex-wrap items-center justify-end gap-x-3 gap-y-2 rounded-xl px-4 py-3",
        "shadow-[var(--shadow-raise)]",
        className,
      )}
    >
      {children}
    </div>
  );
}

export function KV({ label, children, hint }: { label: ReactNode; children: ReactNode; hint?: string }) {
  return (
    <div className="flex items-start justify-between gap-4 py-2 text-sm">
      <dt className="shrink-0 text-fg-3" title={hint}>
        {label}
      </dt>
      <dd className="min-w-0 text-right font-medium text-fg">{children}</dd>
    </div>
  );
}

export function PageHeader({ title, sub, actions, eyebrow }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode; eyebrow?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
      <div className="min-w-0">
        {eyebrow && <div className="mb-1 text-xs font-medium text-fg-3">{eyebrow}</div>}
        <h1 className="font-display text-[24px] leading-[1.15] font-semibold text-fg">{title}</h1>
        {sub && <p className="mt-1 text-sm text-fg-2">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

/** Heading for a section inside the claim workspace (the claim header already carries the page title). */
export function SectionHeader({ title, sub, actions }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
      <div className="min-w-0">
        <h2 className="font-display text-[19px] leading-tight font-semibold text-fg">{title}</h2>
        {sub && <p className="mt-0.5 text-sm text-fg-2">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

/* ---------- pills ---------- */

export type Tone = "green" | "blue" | "sky" | "amber" | "orange" | "red" | "purple" | "slate" | "teal" | "indigo" | "pink";
const TONES: Record<Tone, string> = {
  green: "bg-emerald-50 text-emerald-700 ring-emerald-600/15",
  blue: "bg-blue-50 text-blue-700 ring-blue-600/15",
  sky: "bg-blue-50 text-blue-700 ring-blue-600/15",
  amber: "bg-amber-50 text-amber-800 ring-amber-600/20",
  orange: "bg-orange-50 text-orange-700 ring-orange-600/15",
  red: "bg-red-50 text-red-700 ring-red-600/15",
  // one accent: the old purple, teal, indigo and pink fold into the neutral, ok, accent and danger tones
  purple: "bg-surface-3 text-fg-2 ring-line",
  slate: "bg-surface-3 text-fg-2 ring-line",
  teal: "bg-emerald-50 text-emerald-700 ring-emerald-600/15",
  indigo: "bg-blue-50 text-blue-700 ring-blue-600/15",
  pink: "bg-red-50 text-red-700 ring-red-600/15",
};
export const TONE_HEX: Record<Tone, string> = {
  green: "#10b981",
  blue: "#3b82f6",
  sky: "#0ea5e9",
  amber: "#f59e0b",
  orange: "#f97316",
  red: "#ef4444",
  purple: "#94a3b8",
  slate: "#94a3b8",
  teal: "#10b981",
  indigo: "#3b82f6",
  pink: "#ef4444",
};

export const STATUS_TONE: Record<string, Tone> = {
  // claim
  new: "sky", intake_processing: "blue", in_review: "green", pending_information: "orange", pending_approval: "blue",
  approved: "green", payment_processing: "blue", settled: "green", closed: "slate", on_hold: "amber",
  // stage
  not_started: "slate", queued: "sky", in_progress: "blue", needs_review: "amber", blocked: "red", completed: "green",
  failed: "red", waived: "slate",
  // documents / jobs
  uploaded: "slate", processing: "blue", processed: "green", duplicate: "amber", running: "blue", done: "green",
  // review
  unreviewed: "amber", accepted: "green", corrected: "blue", rejected: "red", superseded: "slate",
  // findings
  open: "amber", evidence_requested: "orange", confirmed: "red", dismissed: "slate", resolved: "green",
  // severity
  info: "sky", low: "slate", medium: "amber", high: "orange", blocker: "red", minor: "amber", moderate: "orange", severe: "red",
  // validations / completeness
  pass: "green", warning: "amber", fail: "red", not_applicable: "slate", received: "green", missing: "red", pending: "slate",
  // money: invoices, payments, settlement
  unverified: "amber", verified: "green", requested: "blue", sent: "blue", cancelled: "slate", draft: "slate", submitted: "blue",
  returned: "orange", info_requested: "orange", matched: "green", match: "green", variance: "amber", total_mismatch: "red", unread: "slate",
  not_in_estimate: "red",
};

const LIVE = new Set(["processing", "running", "intake_processing", "queued"]);

export function Pill({
  status,
  tone,
  children,
  className,
  dot,
}: {
  status?: string | null;
  tone?: Tone;
  children?: ReactNode;
  className?: string;
  dot?: boolean;
}) {
  const t = tone ?? STATUS_TONE[status ?? ""] ?? "slate";
  const live = LIVE.has(status ?? "");
  return (
    <span
      className={cx(
        "inline-flex h-[22px] items-center gap-1.5 whitespace-nowrap rounded-md px-2 text-[11.5px] font-medium ring-1 ring-inset",
        TONES[t],
        className,
      )}
    >
      {live ? <span className="live-dot" /> : dot ? <span className="size-1.5 rounded-full bg-current" /> : null}
      {children ?? titleCase(status)}
    </span>
  );
}

/* ---------- tabs (sliding indicator, arrow-key navigation) ---------- */

export interface TabDef<T extends string> {
  key: T;
  label: ReactNode;
  count?: number;
  disabled?: boolean;
  title?: string;
  tone?: "amber" | "red";
}

export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
  variant = "segment",
  className,
}: {
  tabs: TabDef<T>[];
  value: T;
  onChange: (k: T) => void;
  variant?: "segment" | "underline";
  className?: string;
}) {
  const wrap = useRef<HTMLDivElement>(null);
  const [ind, setInd] = useState<{ x: number; w: number } | null>(null);
  const [ready, setReady] = useState(false);
  const sig = tabs.map((t) => `${t.key}:${t.count ?? ""}`).join("|");
  useLayoutEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const measure = () => {
      const a = el.querySelector<HTMLElement>(`[data-tab="${value}"]`);
      setInd(a ? { x: a.offsetLeft, w: a.offsetWidth } : null);
      // a strip wider than its box (four claim tabs on a phone): bring the active tab into view, in the strip only
      if (a && el.scrollWidth > el.clientWidth) {
        const left = a.offsetLeft;
        const right = left + a.offsetWidth;
        if (left < el.scrollLeft || right > el.scrollLeft + el.clientWidth) el.scrollLeft = Math.max(0, left - 16);
      }
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [value, sig]);
  useEffect(() => {
    if (!ind || ready) return;
    const r = requestAnimationFrame(() => setReady(true));
    return () => cancelAnimationFrame(r);
  }, [ind, ready]);
  const keys = tabs.filter((t) => !t.disabled).map((t) => t.key);
  const onKey = (e: ReactKeyboardEvent) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const i = keys.indexOf(value);
    const next = keys[(i + (e.key === "ArrowRight" ? 1 : -1) + keys.length) % keys.length];
    onChange(next);
    wrap.current?.querySelector<HTMLElement>(`[data-tab="${next}"]`)?.focus();
  };
  const seg = variant === "segment";
  return (
    <div
      ref={wrap}
      role="tablist"
      onKeyDown={onKey}
      className={cx(
        "relative flex overflow-x-auto overflow-y-hidden scroll-thin",
        seg ? "w-fit max-w-full gap-0.5 rounded-lg bg-surface-3 p-[3px] ring-1 ring-line ring-inset" : "gap-6 border-b border-line",
        className,
      )}
    >
      {ind && (
        <span
          aria-hidden
          className={cx(
            "absolute left-0",
            seg ? "inset-y-[3px] rounded-md bg-surface shadow-[0_0_0_1px_var(--bd),0_1px_2px_rgb(14_20_32/0.08)]" : "bottom-0 h-0.5 rounded-full bg-accent",
            ready && "transition-[transform,width] duration-[380ms] ease-spring",
          )}
          style={{ transform: `translateX(${ind.x}px)`, width: ind.w }}
        />
      )}
      {tabs.map((t) => {
        const on = value === t.key;
        return (
          <button
            key={t.key}
            data-tab={t.key}
            type="button"
            role="tab"
            aria-selected={on}
            tabIndex={on ? 0 : -1}
            disabled={t.disabled}
            title={t.title}
            onClick={() => onChange(t.key)}
            className={cx(
              "relative z-10 flex items-center gap-1.5 text-[13px] font-medium whitespace-nowrap transition-colors focus-visible:outline-2 focus-visible:outline-accent",
              seg ? "rounded-md px-3 py-1" : "pt-1 pb-3",
              on ? "text-fg" : "text-fg-3 hover:text-fg",
              t.disabled && "cursor-not-allowed opacity-50",
            )}
          >
            {t.label}
            {t.count !== undefined && t.count > 0 && (
              <span
                className={cx(
                  "rounded-full px-1.5 text-[11px] leading-[18px] font-semibold tabular",
                  t.tone === "red"
                    ? "bg-danger-soft text-danger"
                    : t.tone === "amber"
                      ? "bg-warn-soft text-warn"
                      : on
                        ? "bg-accent-soft text-accent"
                        : "bg-surface-3 text-fg-3",
                )}
              >
                {t.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

/* ---------- KPI tiles: a number, its label, and (optionally) what it means. Calm: no tints, no glow ---------- */

const KPI_TONES = {
  blue: "var(--ac)",
  violet: "#8b5cf6",
  amber: "var(--am)",
  rose: "var(--rd)",
  pink: "#db2777",
  purple: "#9333ea",
  green: "var(--gn)",
  sky: "#0ea5e9",
} as const;

/** The brand's pond ripples (v1 decoration, kept for screens not yet rewritten). */
export function Ripples({ className }: { className?: string }) {
  return (
    <svg aria-hidden viewBox="0 0 120 120" className={cx("pointer-events-none absolute", className)} fill="none" stroke="currentColor">
      <circle cx="120" cy="120" r="34" strokeWidth="1.5" />
      <circle cx="120" cy="120" r="58" strokeWidth="1.25" />
      <circle cx="120" cy="120" r="84" strokeWidth="1" />
    </svg>
  );
}
export type KpiTone = keyof typeof KPI_TONES;

export function Kpi({
  label,
  value,
  tone,
  sub,
  onClick,
  icon,
  i = 0,
  id,
  format,
  final,
  active,
  title,
}: {
  label: string;
  value: number | ReactNode;
  tone: KpiTone;
  sub?: ReactNode;
  onClick?: () => void;
  icon?: ReactNode;
  i?: number;
  id?: string;
  format?: (n: number) => string;
  final?: string;
  active?: boolean;
  title?: string;
}) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      type={onClick ? "button" : undefined}
      onClick={onClick}
      title={title}
      style={vars({ "--i": i, "--kpi": KPI_TONES[tone] })}
      className={cx(
        "reveal relative flex min-h-[96px] flex-col items-start rounded-xl bg-surface p-4 text-left shadow-[var(--shadow-card)]",
        onClick &&
          "press cursor-pointer transition-[transform,box-shadow] duration-200 hover:-translate-y-px hover:shadow-[var(--shadow-raise)] focus-visible:outline-2 focus-visible:outline-accent",
        active && "shadow-[0_0_0_2px_var(--ac)]",
      )}
    >
      <div className="flex w-full items-center justify-between gap-2">
        <span className="text-[13px] font-medium text-fg-2">{label}</span>
        {icon && <span className="text-fg-3 [&_svg]:size-4">{icon}</span>}
      </div>
      <span className="num mt-2 text-[26px] leading-none font-semibold text-fg">
        {typeof value === "number" ? <CountUp value={value} id={id} format={format} final={final} delay={i * 45} /> : value}
      </span>
      {sub && <span className="mt-1.5 text-xs text-fg-3">{sub}</span>}
    </Tag>
  );
}

/** Compact stat for summary strips. */
export function Stat({
  label,
  value,
  icon,
  tone = "slate",
  hint,
}: {
  label: ReactNode;
  value: ReactNode;
  icon?: ReactNode;
  tone?: Tone;
  hint?: ReactNode;
}) {
  return (
    <div className="flex items-center gap-3 rounded-xl bg-surface px-4 py-3 shadow-[var(--shadow-card)]">
      {icon && <span className={cx("grid size-8 shrink-0 place-items-center rounded-lg ring-1 ring-inset [&_svg]:size-4", TONES[tone])}>{icon}</span>}
      <div className="min-w-0">
        <div className="num text-lg leading-tight font-semibold text-fg">{value}</div>
        <div className="truncate text-xs text-fg-3">{label}</div>
        {hint && <div className="truncate text-[11px] text-fg-3">{hint}</div>}
      </div>
    </div>
  );
}

/** An exact money string from the API ("$185,000.00") with its cents set smaller and quieter. Display only: never parsed. */
export function Amount({ value, className }: { value: string; className?: string }) {
  const m = /^(.*?)(\.\d{2})(\s*\S*)$/.exec(value);
  if (!m) return <span className={className}>{value}</span>;
  return (
    <span className={className}>
      {m[1]}
      <span className="cents">{m[2]}</span>
      {m[3]}
    </span>
  );
}

/** Key figures as one statement strip: hairline-divided cells in a single card, read left to right like a ledger
 *  header (not a row of identical tiles). Two columns on phones. */
export function Figures({ children, className, cols = 4 }: { children: ReactNode; className?: string; cols?: 3 | 4 | 5 }) {
  return (
    <div
      className={cx(
        "card grid grid-cols-2 overflow-hidden",
        cols === 5 ? "lg:grid-cols-5" : cols === 4 ? "lg:grid-cols-4" : "lg:grid-cols-3",
        "[&>*]:border-line max-lg:[&>*:nth-child(odd)]:border-r max-lg:[&>*:nth-child(n+3)]:border-t lg:[&>*:not(:last-child)]:border-r",
        // an odd one out on phones (the 3rd of 3, the 5th of 5) takes the whole row instead of leaving a half cell
        "max-lg:[&>*:last-child:nth-child(odd)]:col-span-2 max-lg:[&>*:last-child:nth-child(odd)]:border-r-0",
        className,
      )}
    >
      {children}
    </div>
  );
}

export function Figure({
  label,
  value,
  sub,
  extra,
  action,
  i = 0,
  id,
  onClick,
  title,
  className,
}: {
  label: ReactNode;
  /** a number counts up once; anything else (an <Amount>, text) shows as is */
  value: number | ReactNode;
  sub?: ReactNode;
  extra?: ReactNode;
  action?: ReactNode;
  i?: number;
  id?: string;
  onClick?: () => void;
  title?: string;
  className?: string;
}) {
  const body = (
    <>
      <div className="flex min-h-5 items-center justify-between gap-2">
        <span className="truncate text-[12.5px] font-medium text-fg-2">{label}</span>
        {action}
      </div>
      <div className="num mt-2 truncate text-[26px] leading-none font-semibold text-fg">
        {typeof value === "number" ? <CountUp value={value} id={id} delay={i * 45} /> : value}
      </div>
      {extra}
      {sub && <div className="mt-1.5 text-[11.5px] leading-snug text-fg-3">{sub}</div>}
    </>
  );
  const cls = cx("reveal min-w-0 px-4 py-3.5 text-left sm:px-5 sm:py-4", className);
  if (onClick)
    return (
      <button
        type="button"
        onClick={onClick}
        title={title}
        style={vars({ "--i": i })}
        className={cx(cls, "group transition-colors duration-150 hover:bg-surface-2 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent")}
      >
        {body}
      </button>
    );
  return (
    <div className={cls} style={vars({ "--i": i })} title={title}>
      {body}
    </div>
  );
}

/* ---------- states ---------- */

export function Spinner({ className }: { className?: string }) {
  return <LoaderCircle className={cx("size-4 animate-spin text-accent", className)} />;
}

export function Loading({ full, label = "Loading" }: { full?: boolean; label?: string }) {
  return (
    <div className={cx("flex items-center justify-center gap-2 text-sm text-fg-3", full ? "h-screen" : "py-16")}>
      <Spinner /> {label}…
    </div>
  );
}

/** Keeps a crash inside one screen: the shell, navigation and other screens keep working. Resets when `resetKey` changes. */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey?: string }, { error: unknown }> {
  state: { error: unknown } = { error: null };
  static getDerivedStateFromError(error: unknown) {
    return { error };
  }
  componentDidUpdate(prev: { resetKey?: string }) {
    if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null });
  }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="card mx-auto my-10 max-w-xl p-6">
        <h2 className="font-semibold text-fg">This screen could not be shown</h2>
        <p className="mt-1 text-sm text-pretty text-fg-2">
          Nothing was changed on the claim. The rest of the app still works: open another tab, or reload this screen.
        </p>
        <ErrorBox error={this.state.error} className="mt-4" />
        <button type="button" className={btnClass("secondary", "sm", "mt-4")} onClick={() => window.location.reload()}>
          Reload
        </button>
      </div>
    );
  }
}

export function ErrorBox({ error, className }: { error: unknown; className?: string }) {
  return (
    <div className={cx("flex items-start gap-2 rounded-lg bg-danger-soft px-3 py-2.5 text-sm text-danger ring-1 ring-danger/20", className)}>
      <CircleAlert className="mt-0.5 size-4 shrink-0" />
      <span>{errText(error)}</span>
    </div>
  );
}

export function Empty({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="anim-fade flex flex-col items-center justify-center gap-2 px-4 py-10 text-center">
      {icon && (
        <div className="relative mb-1 grid size-11 place-items-center rounded-xl bg-surface-3 text-fg-3 ring-1 ring-line ring-inset [&_svg]:size-5">
          {icon}
        </div>
      )}
      <div className="font-display text-[15px] font-semibold text-fg">{title}</div>
      {children && <div className="max-w-md text-sm text-pretty text-fg-2">{children}</div>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function Notice({ tone = "info", children, className }: { tone?: "info" | "warn" | "ok" | "danger"; children: ReactNode; className?: string }) {
  const styles = {
    info: ["bg-accent-soft ring-accent/15", "text-accent"],
    warn: ["bg-warn-soft ring-warn/20", "text-warn"],
    ok: ["bg-ok-soft ring-ok/20", "text-ok"],
    danger: ["bg-danger-soft ring-danger/20", "text-danger"],
  }[tone];
  const Icon = tone === "warn" || tone === "danger" ? CircleAlert : tone === "ok" ? CircleCheck : Info;
  return (
    <div className={cx("flex items-start gap-2 rounded-lg px-3 py-2.5 text-sm text-fg ring-1 ring-inset", styles[0], className)}>
      <Icon className={cx("mt-0.5 size-4 shrink-0", styles[1])} />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

/* ---------- forms ---------- */

export function Field({
  label,
  required,
  error,
  hint,
  children,
  className,
}: {
  label: ReactNode;
  required?: boolean;
  error?: string | null;
  hint?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const auto = useId();
  const caption = (
    <>
      {label} {required && <span aria-hidden className="text-danger">*</span>}
    </>
  );
  // A single native control gets an explicit label (htmlFor/id) and its hint or error as its description, so screen
  // readers and the accessibility tree name it. Anything else keeps the wrapping <label>.
  const direct = isValidElement(children) && typeof children.type === "string";
  const id = direct ? ((children.props as { id?: string }).id ?? auto) : auto;
  const msgId = error || hint ? `${id}-msg` : undefined;
  const note = error ? (
    <span id={msgId} className="mt-1 block text-xs text-danger">
      {error}
    </span>
  ) : hint ? (
    <span id={msgId} className="mt-1 block text-xs text-fg-3">
      {hint}
    </span>
  ) : null;
  if (!direct)
    return (
      <label className={cx("block", className)}>
        <span className="label">{caption}</span>
        {children}
        {note}
      </label>
    );
  const control = cloneElement(children as ReactElement<{ id?: string; "aria-describedby"?: string; "aria-required"?: boolean }>, {
    id,
    "aria-describedby": msgId,
    "aria-required": required || undefined,
  });
  return (
    <div className={cx("block", className)}>
      <label htmlFor={id} className="label">
        {caption}
      </label>
      {control}
      {note}
    </div>
  );
}

/* ---------- confidence ---------- */

export const CHECK_TEXT: Record<string, string> = {
  verified: "Value found in the cited lines of the document",
  relocated: "Value found on the page, but not where the model cited it",
  unverified: "Value could not be found in the document text",
  missing: "Not present in the document",
  cited: "Narrative text; cited lines shown for review",
  conflict: "Another value is printed for this field too, or it clashes with another field, so a person should check it",
  partial: "Only part of a printed reference matches; check the full identifier",
  computed: "Added up by rules from the cited rows",
};

/** Check results that need no warning: found as printed, narrative with its lines shown, or added up by rules. */
export const OK_CHECKS = new Set(["verified", "cited", "computed"]);

/** `verified`: the calibrated verdict (confidence-v1) when the field has one; it replaces the grounding status for the
 * shield and the colour, since a calibrated p under the threshold can still be high. */
export function Confidence({ value, status, verified }: { value: number | null | undefined; status?: string; verified?: boolean }) {
  if (value === null || value === undefined) return <span className="text-xs text-fg-3">n/a</span>;
  const pct = Math.round(value * 100);
  const calibrated = verified !== undefined;
  const [chip, bar] =
    (calibrated ? verified : value >= 0.9)
      ? ["bg-emerald-50 text-emerald-700 ring-emerald-600/15", "bg-emerald-500"]
      : value >= 0.75
        ? ["bg-amber-50 text-amber-800 ring-amber-600/20", "bg-amber-500"]
        : ["bg-red-50 text-red-700 ring-red-600/15", "bg-red-500"];
  // a calibrated 99.6% under the threshold must not read as "100%"
  const shown = calibrated && value >= 0.99 && value < 1 ? (Math.floor(value * 1000) / 10).toFixed(1) : String(pct);
  const title = calibrated
    ? verified
      ? `Verified: calibrated confidence ${shown}%, above the threshold set for 99% precision on held-out answer keys`
      : `Calibrated confidence ${shown}%: below the verified threshold, so a person looks`
    : status
      ? `${titleCase(status)}: ${CHECK_TEXT[status] ?? ""}`
      : `Confidence ${pct}%`;
  return (
    <span
      title={title}
      className={cx("inline-flex items-center gap-1.5 rounded-md px-1.5 py-0.5 text-xs font-semibold ring-1 ring-inset tabular", chip)}
    >
      <span className="h-1 w-6 overflow-hidden rounded-full bg-surface/80">
        <span className={cx("block h-full rounded-full", bar)} style={{ width: `${pct}%` }} />
      </span>
      {shown}%
      {(calibrated ? verified : status === "verified") && <ShieldCheck className="size-3" />}
    </span>
  );
}

export function Progress({ value, tone = "bg-accent-solid", className }: { value: number; tone?: string; className?: string }) {
  const mounted = useMounted();
  const v = Math.max(0, Math.min(100, value));
  return (
    <div className={cx("h-1.5 w-full overflow-hidden rounded-full bg-surface-3", className)}>
      <div
        className={cx("h-full rounded-full", tone)}
        style={{ width: `${mounted ? v : 0}%`, transition: "width 800ms var(--ease-expressive)" }}
      />
    </div>
  );
}

export function Avatar({ initials, className }: { initials: string; className?: string }) {
  return (
    <span
      className={cx(
        "inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-accent-soft text-[11px] font-semibold tracking-[0.02em] text-accent ring-1 ring-accent/15 ring-inset",
        className,
      )}
    >
      {initials}
    </span>
  );
}

/* ---------- overlays ---------- */

function useEscape(open: boolean, onClose: () => void) {
  const ref = useRef(onClose);
  ref.current = onClose;
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && ref.current();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open]);
}

function useScrollLock(open: boolean) {
  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, [open]);
}

export function Modal({
  open,
  onClose,
  title,
  children,
  footer,
  width = "max-w-lg",
  icon,
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  width?: string;
  icon?: ReactNode;
}) {
  useEscape(open, onClose);
  useScrollLock(open);
  const p = usePresence(open, 160);
  if (!p.mounted) return null;
  return createPortal(
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-4">
      <div data-state={p.state} className="ov-backdrop absolute inset-0" onClick={onClose} />
      <div
        role="dialog"
        aria-modal="true"
        data-state={p.state}
        className={cx("ov-modal relative flex max-h-[90vh] w-full flex-col rounded-xl bg-surface shadow-[var(--shadow-pop)]", width)}
      >
        <header className="flex items-center justify-between gap-3 border-b border-line px-5 py-3.5">
          <h3 className="flex items-center gap-2 text-[15px] font-semibold text-fg [&_svg]:text-fg-3">
            {icon}
            {title}
          </h3>
          <IconButton title="Close" onClick={onClose}>
            <X className="size-4" />
          </IconButton>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4 scroll-thin">{children}</div>
        {footer && <footer className="flex justify-end gap-2 rounded-b-xl border-t border-line bg-surface-2 px-5 py-3">{footer}</footer>}
      </div>
    </div>,
    document.body,
  );
}

export function Drawer({
  open,
  onClose,
  title,
  subtitle,
  children,
  width = "max-w-xl",
  z = "z-50",
  footer,
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  subtitle?: ReactNode;
  children: ReactNode;
  width?: string;
  z?: string;
  footer?: ReactNode;
}) {
  useEscape(open, onClose);
  useScrollLock(open);
  const p = usePresence(open, 240);
  if (!p.mounted) return null;
  return createPortal(
    <div className={cx("fixed inset-0", z)}>
      <div data-state={p.state} className="ov-backdrop absolute inset-0" onClick={onClose} />
      <aside
        role="dialog"
        aria-modal="true"
        data-state={p.state}
        className={cx("ov-drawer absolute inset-y-0 right-0 flex w-full flex-col bg-surface shadow-[var(--shadow-pop)]", width)}
      >
        <header className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
          <div className="min-w-0">
            <h3 className="font-semibold text-fg">{title}</h3>
            {subtitle && <div className="mt-0.5 truncate text-sm text-fg-3">{subtitle}</div>}
          </div>
          <IconButton title="Close" onClick={onClose}>
            <X className="size-4" />
          </IconButton>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto scroll-thin">{children}</div>
        {footer && <footer className="border-t border-line bg-surface-2 px-5 py-3">{footer}</footer>}
      </aside>
    </div>,
    document.body,
  );
}

/** Asks for a reason (and optionally a value) before an audited action. */
export function ReasonModal({
  open,
  title,
  description,
  valueLabel,
  initialValue = "",
  confirmLabel = "Save",
  confirmVariant = "primary",
  reasonRequired = true,
  busy,
  error,
  onClose,
  onSubmit,
}: {
  open: boolean;
  title: string;
  description?: ReactNode;
  valueLabel?: string;
  initialValue?: string;
  confirmLabel?: string;
  confirmVariant?: Variant;
  reasonRequired?: boolean;
  busy?: boolean;
  error?: unknown;
  onClose: () => void;
  onSubmit: (reason: string, value: string) => void;
}) {
  const [reason, setReason] = useState("");
  const [value, setValue] = useState(initialValue);
  useEffect(() => {
    if (open) {
      setReason("");
      setValue(initialValue);
    }
  }, [open, initialValue]);
  const ok = (!reasonRequired || reason.trim().length >= 3) && (!valueLabel || value.trim().length > 0);
  const submit = () => ok && !busy && onSubmit(reason.trim(), value.trim());
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant={confirmVariant} disabled={!ok} loading={busy} onClick={submit}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        {description && <div className="text-sm text-fg-2">{description}</div>}
        {valueLabel && (
          <Field label={valueLabel} required>
            <input className="input" value={value} autoFocus onChange={(e) => setValue(e.target.value)} />
          </Field>
        )}
        <Field label="Reason" required={reasonRequired} hint="Stored in the audit trail with your name and the time.">
          <textarea
            className="input min-h-[84px]"
            value={reason}
            autoFocus={!valueLabel}
            placeholder="Why is this change being made?"
            onChange={(e) => setReason(e.target.value)}
          />
        </Field>
        {error ? <ErrorBox error={error} /> : null}
      </form>
    </Modal>
  );
}

/* ---------- toasts ---------- */

type ToastT = { id: number; kind: "ok" | "error" | "info"; text: string; ms: number; leaving?: boolean };
let push: (t: { kind: ToastT["kind"]; text: string }) => void = () => {};

export function toast(text: string, kind: ToastT["kind"] = "ok") {
  push({ text, kind });
}

export function Toaster() {
  const [items, setItems] = useState<ToastT[]>([]);
  useEffect(() => {
    const dismiss = (id: number) => {
      setItems((x) => x.map((i) => (i.id === id ? { ...i, leaving: true } : i)));
      window.setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 160);
    };
    push = (t) => {
      const id = Date.now() + Math.random();
      const ms = t.kind === "error" ? 7000 : 4200;
      setItems((x) => [...x.slice(-3), { ...t, id, ms }]);
      window.setTimeout(() => dismiss(id), ms);
    };
    return () => {
      push = () => {};
    };
  }, []);
  const close = (id: number) => {
    setItems((x) => x.map((i) => (i.id === id ? { ...i, leaving: true } : i)));
    window.setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 160);
  };
  return createPortal(
    <div className="pointer-events-none fixed right-4 bottom-4 z-[90] flex w-[min(380px,calc(100vw-2rem))] flex-col gap-2">
      {items.map((t) => (
        <div
          key={t.id}
          role="status"
          data-state={t.leaving ? "closed" : "open"}
          className="toast pointer-events-auto relative overflow-hidden rounded-xl bg-surface text-sm text-fg shadow-[var(--shadow-pop)]"
        >
          <div className="flex items-start gap-2.5 px-4 py-3">
            <span
              className={cx(
                "mt-0.5 grid size-5 shrink-0 place-items-center rounded-full",
                t.kind === "error" ? "bg-danger-soft text-danger" : t.kind === "info" ? "bg-accent-soft text-accent" : "bg-ok-soft text-ok",
              )}
            >
              {t.kind === "error" ? <CircleAlert className="size-3.5" /> : t.kind === "info" ? <Info className="size-3.5" /> : <CircleCheck className="size-3.5" />}
            </span>
            <span className="min-w-0 flex-1">{t.text}</span>
            <button type="button" onClick={() => close(t.id)} className="-mr-1 rounded p-0.5 text-fg-3 hover:text-fg" aria-label="Dismiss">
              <X className="size-3.5" />
            </button>
          </div>
          <span
            className={cx(
              "toast-timer absolute inset-x-0 bottom-0 h-0.5",
              t.kind === "error" ? "bg-danger" : t.kind === "info" ? "bg-accent" : "bg-ok",
            )}
            style={{ animationDuration: `${t.ms}ms` }}
          />
        </div>
      ))}
    </div>,
    document.body,
  );
}

/* ---------- v2: answer first, the rest folded ---------- */

/** A folded section: one line (title, then a short summary); the body opens in place (grid rows, no measuring). The
 * body is built on first open and then kept, so a heavy table costs nothing until someone asks for it. */
export function Disclosure({
  title,
  summary,
  icon,
  right,
  children,
  defaultOpen = false,
  open: controlled,
  onOpenChange,
  plain,
  className,
  bodyClassName,
}: {
  title: ReactNode;
  summary?: ReactNode;
  icon?: ReactNode;
  right?: ReactNode;
  children: ReactNode;
  defaultOpen?: boolean;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  /** no card around it (for use inside another card) */
  plain?: boolean;
  className?: string;
  bodyClassName?: string;
}) {
  const [own, setOwn] = useState(defaultOpen);
  const open = controlled ?? own;
  const [seen, setSeen] = useState(open);
  if (open && !seen) setSeen(true);
  const id = useId();
  const toggle = () => {
    setOwn(!open);
    onOpenChange?.(!open);
  };
  return (
    <section className={cx(!plain && "rounded-xl bg-surface shadow-[var(--shadow-card)]", className)}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={toggle}
        className={cx(
          "flex w-full items-center gap-2.5 text-left transition-colors focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent",
          plain ? "rounded-lg px-1 py-2 hover:text-fg" : cx("px-4 py-3 hover:bg-surface-2", open ? "rounded-t-xl" : "rounded-xl"),
        )}
      >
        <ChevronRight className="chev size-4 shrink-0 text-fg-3" aria-hidden />
        {icon && <span className="shrink-0 text-fg-3 [&_svg]:size-4">{icon}</span>}
        <span className="shrink-0 text-[13.5px] font-medium text-fg">{title}</span>
        {summary && <span className="min-w-0 truncate text-[13px] text-fg-3">{summary}</span>}
        {right && <span className="ml-auto shrink-0">{right}</span>}
      </button>
      <div id={id} className="disclosure" data-open={open} inert={!open}>
        <div className="disclosure-inner">
          <div className={cx(plain ? "pt-1 pb-2" : "border-t border-line px-4 py-4", bodyClassName)}>{seen ? children : null}</div>
        </div>
      </div>
    </section>
  );
}

const VERDICT = {
  danger: "bg-danger-soft text-danger",
  warn: "bg-warn-soft text-warn",
  ok: "bg-ok-soft text-ok",
  accent: "bg-accent-soft text-accent",
  neutral: "bg-surface-3 text-fg-2",
} as const;
export type VerdictTone = keyof typeof VERDICT;

/** The short answer for an item, in its tone: "Damage", "Needs a look", "Context", "Passed". */
export function Verdict({
  tone,
  children,
  icon,
  className,
  title,
}: {
  tone: VerdictTone;
  children: ReactNode;
  icon?: ReactNode;
  className?: string;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={cx(
        "inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-[12px] leading-5 font-medium whitespace-nowrap",
        VERDICT[tone],
        className,
      )}
    >
      {icon ? <span className="[&_svg]:size-3.5">{icon}</span> : <span aria-hidden className="size-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}

/** A short hint on hover (after a beat) or keyboard focus. CSS only; anything longer or clickable belongs in a popover. */
export function Tooltip({
  tip,
  children,
  side = "top",
  className,
}: {
  tip: ReactNode;
  children: ReactNode;
  side?: "top" | "bottom";
  className?: string;
}) {
  const id = useId();
  const child = isValidElement(children)
    ? cloneElement(children as ReactElement<{ "aria-describedby"?: string }>, { "aria-describedby": id })
    : children;
  return (
    <span className={cx("group/tt relative inline-flex", className)}>
      {child}
      <span
        id={id}
        role="tooltip"
        className={cx(
          "pointer-events-none absolute left-1/2 z-50 w-max max-w-64 -translate-x-1/2 rounded-md bg-fg px-2 py-1 text-[11.5px] leading-snug font-medium text-canvas opacity-0 shadow-[var(--shadow-pop)]",
          "transition-[opacity,translate] duration-150 group-hover/tt:opacity-100 group-hover/tt:delay-300 group-focus-within/tt:opacity-100",
          side === "top"
            ? "bottom-full mb-1.5 translate-y-1 group-hover/tt:translate-y-0 group-focus-within/tt:translate-y-0"
            : "top-full mt-1.5 -translate-y-1 group-hover/tt:translate-y-0 group-focus-within/tt:translate-y-0",
        )}
      >
        {tip}
      </span>
    </span>
  );
}

export type MenuItemT =
  | { label: ReactNode; icon?: ReactNode; onSelect: () => void; danger?: boolean; disabled?: boolean; hint?: ReactNode; id?: string }
  | { divider: true; id?: string }
  | { node: ReactNode; id?: string };

/** A small dropdown of actions (claim actions, the account menu). A click outside or Escape closes it; the arrow keys
 * move between its items. */
export function Menu({
  label,
  trigger,
  items,
  align = "end",
  width = "w-60",
  triggerClassName,
  header,
}: {
  label: string;
  trigger: ReactNode;
  items: MenuItemT[];
  align?: "start" | "end";
  width?: string;
  triggerClassName?: string;
  header?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const p = usePresence(open, 140);
  const wrap = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const id = useId();
  // keep the open menu inside the viewport: a card's menu in the left column of a phone grid would run off the left edge
  const [shift, setShift] = useState(0);
  useLayoutEffect(() => {
    const el = list.current;
    if (!p.mounted || !el) {
      setShift(0);
      return;
    }
    const w = el.offsetWidth;
    const r = el.getBoundingClientRect();
    const left = align === "end" ? r.right - w : r.left; // the edge at the transform origin stays put while it scales in
    const pad = 8;
    setShift(left < pad ? pad - left : left + w > window.innerWidth - pad ? window.innerWidth - pad - (left + w) : 0);
  }, [p.mounted, align]);
  useEffect(() => {
    if (!open) return;
    const down = (e: PointerEvent) => {
      if (!wrap.current?.contains(e.target as Node)) setOpen(false);
    };
    window.addEventListener("pointerdown", down);
    const r = requestAnimationFrame(() => focusMenuItem(list.current, 0));
    return () => {
      window.removeEventListener("pointerdown", down);
      cancelAnimationFrame(r);
    };
  }, [open]);
  const onKey = (e: ReactKeyboardEvent) => {
    if (!open) return;
    if (e.key === "Escape") {
      e.preventDefault();
      setOpen(false);
      btn.current?.focus();
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      focusMenuItem(list.current, e.key === "ArrowDown" ? 1 : -1);
    } else if (e.key === "Tab") setOpen(false);
  };
  return (
    <div ref={wrap} className="relative" onKeyDown={onKey}>
      <button
        ref={btn}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        aria-label={label}
        title={label}
        onClick={() => setOpen((o) => !o)}
        className={
          triggerClassName ??
          "press inline-flex size-8 items-center justify-center rounded-lg text-fg-3 hover:bg-surface-3 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent"
        }
      >
        {trigger}
      </button>
      {p.mounted && (
        <div
          ref={list}
          id={id}
          role="menu"
          aria-label={label}
          data-state={p.state}
          style={shift ? { translate: `${shift}px 0` } : undefined}
          className={cx(
            "ov-popover absolute top-full z-50 mt-1.5 rounded-xl bg-surface p-1 shadow-[var(--shadow-pop)]",
            align === "end" ? "right-0" : "left-0 [transform-origin:top_left]",
            width,
          )}
        >
          {header}
          {items.map((it, i) =>
            "divider" in it ? (
              <div key={it.id ?? i} role="separator" className="my-1 h-px bg-line" />
            ) : "node" in it ? (
              <div key={it.id ?? i} className="p-1">
                {it.node}
              </div>
            ) : (
              <button
                key={it.id ?? i}
                type="button"
                role="menuitem"
                disabled={it.disabled}
                onClick={() => {
                  setOpen(false);
                  it.onSelect();
                }}
                className={cx(
                  "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[13px] font-medium outline-none disabled:opacity-45",
                  it.danger ? "text-danger hover:bg-danger-soft focus-visible:bg-danger-soft" : "text-fg hover:bg-surface-3 focus-visible:bg-surface-3",
                )}
              >
                {it.icon && <span className={cx("shrink-0 [&_svg]:size-4", !it.danger && "text-fg-3")}>{it.icon}</span>}
                <span className="min-w-0 flex-1">
                  {it.label}
                  {it.hint && <span className="block text-[11.5px] font-normal text-fg-3">{it.hint}</span>}
                </span>
              </button>
            ),
          )}
        </div>
      )}
    </div>
  );
}

function focusMenuItem(list: HTMLElement | null, dir: 1 | -1 | 0) {
  const els = [...(list?.querySelectorAll<HTMLButtonElement>("[role=menuitem]:not(:disabled)") ?? [])];
  if (!els.length) return;
  const i = els.indexOf(document.activeElement as HTMLButtonElement);
  els[dir === 0 || i < 0 ? 0 : (i + dir + els.length) % els.length]?.focus();
}
