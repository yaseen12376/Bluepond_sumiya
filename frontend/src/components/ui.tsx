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
import { CircleExclamationPoint as CircleAlert, CircleCheck, Info, LoaderCircle, ShieldCheck, X } from "lucide-react";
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
  primary:
    "bg-[linear-gradient(180deg,var(--color-brand-500),var(--color-brand-600))] text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.2),0_1px_2px_rgb(10_18_48/0.25),0_6px_14px_-6px_rgb(51_92_229/0.6)] hover:brightness-[1.08] hover:shadow-[inset_0_1px_0_rgb(255_255_255/0.2),0_1px_2px_rgb(10_18_48/0.25),0_10px_20px_-8px_rgb(51_92_229/0.7)]",
  secondary:
    "bg-white text-slate-700 shadow-[0_1px_2px_rgb(10_18_48/0.06)] ring-1 ring-inset ring-slate-200 hover:bg-slate-50 hover:text-slate-900 hover:ring-slate-300",
  ghost: "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
  danger: "bg-white text-red-600 shadow-[0_1px_2px_rgb(10_18_48/0.05)] ring-1 ring-inset ring-red-200 hover:bg-red-50",
  success:
    "bg-[linear-gradient(180deg,#10b981,#059669)] text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.2),0_1px_2px_rgb(10_18_48/0.2),0_6px_14px_-6px_rgb(5_150_105/0.6)] hover:brightness-[1.06]",
  subtle: "bg-brand-50 text-brand-700 ring-1 ring-inset ring-brand-100 hover:bg-brand-100",
  dark: "bg-[linear-gradient(180deg,var(--color-navy-700),var(--color-navy-900))] text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.1),0_6px_14px_-6px_rgb(10_18_48/0.6)] hover:brightness-125",
};
const SIZES = { sm: "h-8 px-2.5 text-xs", md: "h-9 px-3.5 text-sm", lg: "h-11 px-5 text-sm" };
const BTN_BASE =
  "press inline-flex items-center justify-center gap-1.5 rounded-[10px] font-medium whitespace-nowrap transition-[filter,box-shadow,background-color,color,transform] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-500 disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none disabled:brightness-100";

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
        "press inline-flex size-7 items-center justify-center rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-900 disabled:opacity-40",
        "focus-visible:outline-2 focus-visible:outline-brand-500",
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
        <header className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b border-slate-100/90 px-5 py-3.5">
          <div className="min-w-0">
            <h2 className="flex items-center gap-2 text-[15px] font-semibold tracking-[-0.015em] text-ink">
              {icon}
              {title}
            </h2>
            {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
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
        "glass anim-fade sticky bottom-3 z-20 flex flex-wrap items-center justify-end gap-x-3 gap-y-2 rounded-2xl px-4 py-3",
        "shadow-[0_0_0_1px_rgb(10_18_48/0.07),0_18px_40px_-16px_rgb(10_18_48/0.42)]",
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
      <dt className="shrink-0 text-slate-500" title={hint}>
        {label}
      </dt>
      <dd className="min-w-0 text-right font-medium text-slate-800">{children}</dd>
    </div>
  );
}

export function PageHeader({ title, sub, actions, eyebrow }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode; eyebrow?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
      <div className="min-w-0">
        {eyebrow && <div className="mb-1 text-xs font-medium text-slate-500">{eyebrow}</div>}
        <h1 className="font-display text-[28px] leading-[1.1] font-semibold text-ink">{title}</h1>
        {sub && <p className="mt-1 text-sm text-slate-500">{sub}</p>}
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
        <h2 className="font-display text-[22px] leading-tight font-semibold text-ink">{title}</h2>
        {sub && <p className="mt-0.5 text-sm text-slate-500">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

/* ---------- pills ---------- */

export type Tone = "green" | "blue" | "sky" | "amber" | "orange" | "red" | "purple" | "slate" | "teal" | "indigo" | "pink";
const TONES: Record<Tone, string> = {
  green: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  blue: "bg-blue-50 text-blue-700 ring-blue-600/20",
  sky: "bg-sky-50 text-sky-700 ring-sky-600/20",
  amber: "bg-amber-50 text-amber-800 ring-amber-600/25",
  orange: "bg-orange-50 text-orange-700 ring-orange-600/20",
  red: "bg-red-50 text-red-700 ring-red-600/20",
  purple: "bg-violet-50 text-violet-700 ring-violet-600/20",
  slate: "bg-slate-100 text-slate-600 ring-slate-500/20",
  teal: "bg-teal-50 text-teal-700 ring-teal-600/20",
  indigo: "bg-indigo-50 text-indigo-700 ring-indigo-600/20",
  pink: "bg-pink-50 text-pink-700 ring-pink-600/20",
};
export const TONE_HEX: Record<Tone, string> = {
  green: "#10b981",
  blue: "#3b82f6",
  sky: "#0ea5e9",
  amber: "#f59e0b",
  orange: "#f97316",
  red: "#ef4444",
  purple: "#8b5cf6",
  slate: "#94a3b8",
  teal: "#14b8a6",
  indigo: "#6366f1",
  pink: "#ec4899",
};

export const STATUS_TONE: Record<string, Tone> = {
  // claim
  new: "sky", intake_processing: "blue", in_review: "green", pending_information: "orange", pending_approval: "purple",
  approved: "indigo", payment_processing: "indigo", settled: "teal", closed: "slate", on_hold: "amber",
  // stage
  not_started: "slate", queued: "sky", in_progress: "blue", needs_review: "amber", blocked: "red", completed: "green",
  failed: "red", waived: "purple",
  // documents / jobs
  uploaded: "slate", processing: "blue", processed: "green", duplicate: "purple", running: "blue", done: "green",
  // review
  unreviewed: "amber", accepted: "green", corrected: "blue", rejected: "red", superseded: "slate",
  // findings
  open: "amber", evidence_requested: "orange", confirmed: "red", dismissed: "slate", resolved: "green",
  // severity
  info: "sky", low: "slate", medium: "amber", high: "orange", blocker: "red", minor: "amber", moderate: "orange", severe: "red",
  // validations / completeness
  pass: "green", warning: "amber", fail: "red", not_applicable: "slate", received: "green", missing: "red", pending: "slate",
  // money: invoices, payments, settlement
  unverified: "amber", verified: "green", requested: "blue", sent: "indigo", cancelled: "slate", draft: "slate", submitted: "purple",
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
        "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset",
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
        "relative flex overflow-x-auto scroll-thin",
        seg ? "w-fit max-w-full gap-1 rounded-xl bg-slate-100/80 p-1 ring-1 ring-slate-200/70 ring-inset" : "gap-7 border-b border-slate-200",
        className,
      )}
    >
      {ind && (
        <span
          aria-hidden
          className={cx(
            "absolute left-0",
            seg ? "inset-y-1 rounded-lg bg-white shadow-[0_1px_2px_rgb(10_18_48/0.08),0_0_0_1px_rgb(10_18_48/0.05)]" : "-bottom-px h-0.5 rounded-full bg-brand-600",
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
              "relative z-10 flex items-center gap-1.5 text-sm font-medium whitespace-nowrap transition-colors focus-visible:outline-2 focus-visible:outline-brand-500",
              seg ? "rounded-lg px-3.5 py-1.5" : "pt-1 pb-3",
              on ? "text-brand-700" : "text-slate-500 hover:text-slate-900",
              t.disabled && "cursor-not-allowed opacity-50",
            )}
          >
            {t.label}
            {t.count !== undefined && t.count > 0 && (
              <span
                className={cx(
                  "rounded-full px-1.5 text-[11px] leading-[18px] font-semibold tabular",
                  t.tone === "red"
                    ? "bg-red-100 text-red-700"
                    : t.tone === "amber"
                      ? "bg-amber-100 text-amber-800"
                      : on
                        ? "bg-brand-100 text-brand-700"
                        : "bg-slate-200/80 text-slate-600",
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

/* ---------- KPI tiles (reference board: pastel 4 x 2 grid) ---------- */

const KPI_TONES = {
  blue: { tile: "from-[#e8eeff]", icon: "from-[#6e95ff] to-[#335ce5]", glow: "rgb(51 92 229 / 0.55)", bar: "#4a76f6" },
  violet: { tile: "from-[#efeafe]", icon: "from-[#a78bfa] to-[#7c3aed]", glow: "rgb(124 58 237 / 0.5)", bar: "#8b5cf6" },
  amber: { tile: "from-[#fff1e2]", icon: "from-[#fbbf24] to-[#ea580c]", glow: "rgb(234 88 12 / 0.45)", bar: "#f59e0b" },
  rose: { tile: "from-[#ffebee]", icon: "from-[#fb7185] to-[#e11d48]", glow: "rgb(225 29 72 / 0.45)", bar: "#f43f5e" },
  pink: { tile: "from-[#fde9f2]", icon: "from-[#f472b6] to-[#db2777]", glow: "rgb(219 39 119 / 0.45)", bar: "#ec4899" },
  purple: { tile: "from-[#f3eafe]", icon: "from-[#c084fc] to-[#9333ea]", glow: "rgb(147 51 234 / 0.45)", bar: "#a855f7" },
  green: { tile: "from-[#e5f7ee]", icon: "from-[#34d399] to-[#059669]", glow: "rgb(5 150 105 / 0.45)", bar: "#10b981" },
  sky: { tile: "from-[#e3f3fc]", icon: "from-[#38bdf8] to-[#0284c7]", glow: "rgb(2 132 199 / 0.45)", bar: "#0ea5e9" },
} as const;

/** The brand's pond ripples, drawn faintly in a tile corner. */
export function Ripples({ className }: { className?: string }) {
  return (
    <svg aria-hidden viewBox="0 0 120 120" className={cx("pointer-events-none absolute", className)} fill="none" stroke="currentColor">
      <circle cx="120" cy="120" r="34" strokeWidth="1.5" />
      <circle cx="120" cy="120" r="58" strokeWidth="1.25" />
      <circle cx="120" cy="120" r="84" strokeWidth="1" />
      <circle cx="120" cy="120" r="112" strokeWidth=".75" />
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
  const t = KPI_TONES[tone];
  return (
    <Tag
      type={onClick ? "button" : undefined}
      onClick={onClick}
      title={title}
      style={vars({ "--i": i })}
      className={cx(
        "reveal spotlight relative flex min-h-[108px] flex-col items-start overflow-hidden rounded-[14px] bg-gradient-to-br to-white to-[72%] p-4 text-left",
        "shadow-[0_0_0_1px_rgb(10_18_48/0.06),0_1px_2px_rgb(10_18_48/0.04)]",
        t.tile,
        onClick &&
          "press cursor-pointer transition-[transform,box-shadow] duration-200 hover:-translate-y-0.5 hover:shadow-[0_0_0_1px_rgb(10_18_48/0.08),0_14px_28px_-16px_rgb(10_18_48/0.4)] focus-visible:outline-2 focus-visible:outline-brand-500",
        active && "shadow-[0_0_0_2px_var(--color-brand-500),0_14px_28px_-16px_rgb(51_92_229/0.5)]",
      )}
    >
      <Ripples className="-right-3 -bottom-3 size-28 text-ink/[0.045]" />
      <div className="flex w-full items-start justify-between gap-2">
        <span className="num text-[30px] leading-none font-semibold text-ink">
          {typeof value === "number" ? <CountUp value={value} id={id} format={format} final={final} delay={i * 45} /> : value}
        </span>
        {icon && (
          <span
            className={cx("grid size-9 place-items-center rounded-[10px] bg-gradient-to-br text-white [&_svg]:size-[17px]", t.icon)}
            style={{ boxShadow: `inset 0 1px 0 rgb(255 255 255 / 0.25), 0 6px 14px -6px ${t.glow}` }}
          >
            {icon}
          </span>
        )}
      </div>
      <span className="mt-2.5 text-[13.5px] font-medium text-slate-800">{label}</span>
      {sub && <span className="mt-0.5 text-xs text-slate-500">{sub}</span>}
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
    <div className="flex items-center gap-3 rounded-[14px] bg-white px-4 py-3 shadow-[var(--shadow-card)]">
      {icon && <span className={cx("grid size-9 shrink-0 place-items-center rounded-[10px] ring-1 ring-inset", TONES[tone])}>{icon}</span>}
      <div className="min-w-0">
        <div className="num text-xl leading-tight font-semibold text-ink">{value}</div>
        <div className="truncate text-xs text-slate-500">{label}</div>
        {hint && <div className="truncate text-[11px] text-slate-400">{hint}</div>}
      </div>
    </div>
  );
}

/* ---------- states ---------- */

export function Spinner({ className }: { className?: string }) {
  return <LoaderCircle className={cx("size-4 animate-spin text-brand-600", className)} />;
}

export function Loading({ full, label = "Loading" }: { full?: boolean; label?: string }) {
  return (
    <div className={cx("flex items-center justify-center gap-2 text-sm text-slate-500", full ? "h-screen" : "py-16")}>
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
        <h2 className="font-semibold text-ink">This screen could not be shown</h2>
        <p className="mt-1 text-sm text-pretty text-slate-600">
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
    <div className={cx("flex items-start gap-2 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-700 ring-1 ring-red-200", className)}>
      <CircleAlert className="mt-0.5 size-4 shrink-0" />
      <span>{errText(error)}</span>
    </div>
  );
}

export function Empty({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="anim-fade flex flex-col items-center justify-center gap-2 px-4 py-10 text-center">
      {icon && (
        <div className="relative mb-1 grid size-14 place-items-center rounded-2xl bg-gradient-to-b from-white to-slate-50 text-slate-400 shadow-[0_0_0_1px_rgb(10_18_48/0.06),0_8px_18px_-10px_rgb(10_18_48/0.25)]">
          {icon}
        </div>
      )}
      <div className="font-display text-base font-semibold text-slate-800">{title}</div>
      {children && <div className="max-w-md text-sm text-slate-500">{children}</div>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function Notice({ tone = "info", children, className }: { tone?: "info" | "warn" | "ok" | "danger"; children: ReactNode; className?: string }) {
  const styles = {
    info: "bg-brand-50 text-brand-900 ring-brand-100",
    warn: "bg-amber-50 text-amber-900 ring-amber-200",
    ok: "bg-emerald-50 text-emerald-800 ring-emerald-200",
    danger: "bg-red-50 text-red-800 ring-red-200",
  }[tone];
  const Icon = tone === "warn" || tone === "danger" ? CircleAlert : tone === "ok" ? CircleCheck : Info;
  return (
    <div className={cx("flex items-start gap-2 rounded-lg px-3 py-2.5 text-sm ring-1", styles, className)}>
      <Icon className="mt-0.5 size-4 shrink-0" />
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
      {label} {required && <span aria-hidden className="text-red-500">*</span>}
    </>
  );
  // A single native control gets an explicit label (htmlFor/id) and its hint or error as its description, so screen
  // readers and the accessibility tree name it. Anything else keeps the wrapping <label>.
  const direct = isValidElement(children) && typeof children.type === "string";
  const id = direct ? ((children.props as { id?: string }).id ?? auto) : auto;
  const msgId = error || hint ? `${id}-msg` : undefined;
  const note = error ? (
    <span id={msgId} className="mt-1 block text-xs text-red-600">
      {error}
    </span>
  ) : hint ? (
    <span id={msgId} className="mt-1 block text-xs text-slate-500">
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
  if (value === null || value === undefined) return <span className="text-xs text-slate-400">n/a</span>;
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
      <span className="h-1 w-6 overflow-hidden rounded-full bg-white/80">
        <span className={cx("block h-full rounded-full", bar)} style={{ width: `${pct}%` }} />
      </span>
      {shown}%
      {(calibrated ? verified : status === "verified") && <ShieldCheck className="size-3" />}
    </span>
  );
}

export function Progress({ value, tone = "bg-brand-600", className }: { value: number; tone?: string; className?: string }) {
  const mounted = useMounted();
  const v = Math.max(0, Math.min(100, value));
  return (
    <div className={cx("h-2 w-full overflow-hidden rounded-full bg-slate-100", className)}>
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
        "inline-flex size-8 shrink-0 items-center justify-center rounded-[10px] bg-gradient-to-br from-brand-400 to-brand-700 text-[11px] font-semibold tracking-[0.02em] text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.25)]",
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
      <div data-state={p.state} className="ov-backdrop absolute inset-0 bg-navy-950/45 backdrop-blur-[3px]" onClick={onClose} />
      <div
        role="dialog"
        aria-modal="true"
        data-state={p.state}
        className={cx("ov-modal relative flex max-h-[90vh] w-full flex-col rounded-[18px] bg-white shadow-[var(--shadow-pop)]", width)}
      >
        <header className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
          <h3 className="flex items-center gap-2 font-semibold text-ink">
            {icon}
            {title}
          </h3>
          <IconButton title="Close" onClick={onClose}>
            <X className="size-4" />
          </IconButton>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4 scroll-thin">{children}</div>
        {footer && <footer className="flex justify-end gap-2 rounded-b-[18px] border-t border-slate-100 bg-slate-50/70 px-5 py-3">{footer}</footer>}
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
      <div data-state={p.state} className="ov-backdrop absolute inset-0 bg-navy-950/35 backdrop-blur-[2px]" onClick={onClose} />
      <aside
        role="dialog"
        aria-modal="true"
        data-state={p.state}
        className={cx("ov-drawer absolute inset-y-0 right-0 flex w-full flex-col bg-white shadow-2xl", width)}
      >
        <header className="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
          <div className="min-w-0">
            <h3 className="font-semibold text-ink">{title}</h3>
            {subtitle && <div className="mt-0.5 truncate text-sm text-slate-500">{subtitle}</div>}
          </div>
          <IconButton title="Close" onClick={onClose}>
            <X className="size-4" />
          </IconButton>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto scroll-thin">{children}</div>
        {footer && <footer className="border-t border-slate-100 bg-slate-50/80 px-5 py-3">{footer}</footer>}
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
        {description && <div className="text-sm text-slate-600">{description}</div>}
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
          className="toast pointer-events-auto relative overflow-hidden rounded-[14px] bg-white text-sm text-slate-700 shadow-[var(--shadow-pop)]"
        >
          <div className="flex items-start gap-2.5 px-4 py-3">
            <span
              className={cx(
                "mt-0.5 grid size-5 shrink-0 place-items-center rounded-full",
                t.kind === "error" ? "bg-red-100 text-red-600" : t.kind === "info" ? "bg-brand-100 text-brand-600" : "bg-emerald-100 text-emerald-600",
              )}
            >
              {t.kind === "error" ? <CircleAlert className="size-3.5" /> : t.kind === "info" ? <Info className="size-3.5" /> : <CircleCheck className="size-3.5" />}
            </span>
            <span className="min-w-0 flex-1">{t.text}</span>
            <button type="button" onClick={() => close(t.id)} className="-mr-1 rounded p-0.5 text-slate-400 hover:text-slate-700" aria-label="Dismiss">
              <X className="size-3.5" />
            </button>
          </div>
          <span
            className={cx(
              "toast-timer absolute inset-x-0 bottom-0 h-0.5",
              t.kind === "error" ? "bg-red-400" : t.kind === "info" ? "bg-brand-400" : "bg-emerald-400",
            )}
            style={{ animationDuration: `${t.ms}ms` }}
          />
        </div>
      ))}
    </div>,
    document.body,
  );
}
