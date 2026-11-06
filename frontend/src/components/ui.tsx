import { useEffect, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { CircleExclamationPoint as CircleAlert, CircleCheck, Info, LoaderCircle, ShieldCheck, X } from "lucide-react";
import { ApiError } from "../api";
import { titleCase } from "../format";

export function cx(...c: (string | false | null | undefined)[]): string {
  return c.filter(Boolean).join(" ");
}

export function errText(e: unknown): string {
  if (e instanceof ApiError) return e.problems.length ? `${e.message}: ${e.problems.join("; ")}` : e.message;
  return e instanceof Error ? e.message : String(e);
}

/* ---------- buttons ---------- */

type Variant = "primary" | "secondary" | "ghost" | "danger" | "success" | "subtle";
const VARIANTS: Record<Variant, string> = {
  primary: "bg-brand-600 text-white shadow-sm hover:bg-brand-700",
  secondary: "bg-white text-slate-700 ring-1 ring-inset ring-slate-300 hover:bg-slate-50",
  ghost: "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
  danger: "bg-white text-red-600 ring-1 ring-inset ring-red-200 hover:bg-red-50",
  success: "bg-emerald-600 text-white shadow-sm hover:bg-emerald-700",
  subtle: "bg-brand-50 text-brand-700 hover:bg-brand-100",
};

export function Button({
  variant = "primary",
  size = "md",
  loading,
  className,
  children,
  disabled,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md"; loading?: boolean }) {
  return (
    <button
      type="button"
      {...rest}
      disabled={disabled || loading}
      className={cx(
        "inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-colors",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-500",
        "disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-3.5 py-2 text-sm",
        VARIANTS[variant],
        className,
      )}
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
        "inline-flex size-7 items-center justify-center rounded-md text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 disabled:opacity-40",
        className,
      )}
    />
  );
}

/* ---------- surfaces ---------- */

export function Card({
  title,
  actions,
  children,
  className,
  bodyClass,
  icon,
}: {
  title?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClass?: string;
  icon?: ReactNode;
}) {
  return (
    <section className={cx("rounded-xl bg-white shadow-sm ring-1 ring-slate-200/80", className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
          <h2 className="flex items-center gap-2 text-[15px] font-semibold text-slate-900">
            {icon}
            {title}
          </h2>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cx("p-4", bodyClass)}>{children}</div>
    </section>
  );
}

export function KV({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <div className="flex items-start justify-between gap-4 py-1.5 text-sm">
      <dt className="text-slate-500" title={hint}>
        {label}
      </dt>
      <dd className="min-w-0 text-right font-medium text-slate-800">{children}</dd>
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

export const STATUS_TONE: Record<string, Tone> = {
  // claim
  new: "sky", intake_processing: "blue", in_review: "green", pending_information: "orange", pending_approval: "purple",
  approved: "teal", payment_processing: "indigo", settled: "green", closed: "slate", on_hold: "amber",
  // stage
  not_started: "slate", queued: "sky", in_progress: "blue", needs_review: "amber", blocked: "red", completed: "green",
  failed: "red", waived: "purple",
  // documents / jobs
  uploaded: "slate", processing: "blue", processed: "green", duplicate: "purple", running: "blue", done: "green",
  // review
  unreviewed: "amber", accepted: "green", corrected: "blue", rejected: "red", superseded: "slate",
  // findings
  open: "amber", confirmed: "red", dismissed: "slate", resolved: "green",
  // severity
  info: "sky", low: "slate", medium: "amber", high: "orange", blocker: "red", minor: "amber", moderate: "orange", severe: "red",
  // validations / completeness
  pass: "green", warning: "amber", fail: "red", not_applicable: "slate", received: "green", missing: "red", pending: "slate",
};

export function Pill({ status, tone, children, className }: { status?: string | null; tone?: Tone; children?: ReactNode; className?: string }) {
  const t = tone ?? STATUS_TONE[status ?? ""] ?? "slate";
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset",
        TONES[t],
        className,
      )}
    >
      {children ?? titleCase(status)}
    </span>
  );
}

/* ---------- tabs ---------- */

export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
}: {
  tabs: { key: T; label: ReactNode; count?: number; disabled?: boolean; title?: string }[];
  value: T;
  onChange: (k: T) => void;
}) {
  return (
    <div className="flex gap-1 overflow-x-auto rounded-xl bg-slate-100/90 p-1 scroll-thin" role="tablist">
      {tabs.map((t) => (
        <button
          key={t.key}
          type="button"
          role="tab"
          aria-selected={value === t.key}
          disabled={t.disabled}
          title={t.title}
          onClick={() => onChange(t.key)}
          className={cx(
            "flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3.5 py-2 text-sm font-medium transition",
            value === t.key ? "bg-white text-brand-700 shadow-sm ring-1 ring-slate-200" : "text-slate-600 hover:text-slate-900",
            t.disabled && "cursor-not-allowed opacity-50",
          )}
        >
          {t.label}
          {t.count !== undefined && t.count > 0 && (
            <span className={cx("rounded-full px-1.5 text-[11px] tabular", value === t.key ? "bg-brand-100 text-brand-700" : "bg-slate-200 text-slate-600")}>
              {t.count}
            </span>
          )}
        </button>
      ))}
    </div>
  );
}

/* ---------- KPI ---------- */

const KPI_TONES = {
  blue: "from-blue-50 to-blue-100/60 ring-blue-100",
  violet: "from-violet-50 to-violet-100/60 ring-violet-100",
  amber: "from-amber-50 to-orange-100/60 ring-amber-100",
  rose: "from-rose-50 to-rose-100/60 ring-rose-100",
  pink: "from-pink-50 to-fuchsia-100/50 ring-pink-100",
  purple: "from-purple-50 to-indigo-100/60 ring-purple-100",
  green: "from-emerald-50 to-green-100/60 ring-emerald-100",
  sky: "from-sky-50 to-cyan-100/60 ring-sky-100",
} as const;

export function Kpi({
  label,
  value,
  tone,
  sub,
  onClick,
  icon,
}: {
  label: string;
  value: ReactNode;
  tone: keyof typeof KPI_TONES;
  sub?: ReactNode;
  onClick?: () => void;
  icon?: ReactNode;
}) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      onClick={onClick}
      className={cx(
        "flex flex-col items-start rounded-xl bg-gradient-to-br p-4 text-left ring-1 transition",
        KPI_TONES[tone],
        onClick && "hover:-translate-y-0.5 hover:shadow-md",
      )}
    >
      <div className="flex w-full items-start justify-between">
        <span className="text-2xl font-bold text-slate-900 tabular">{value}</span>
        {icon && <span className="text-slate-500">{icon}</span>}
      </div>
      <span className="mt-1 text-sm font-medium text-slate-600">{label}</span>
      {sub && <span className="mt-0.5 text-xs text-slate-500">{sub}</span>}
    </Tag>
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

export function ErrorBox({ error, className }: { error: unknown; className?: string }) {
  return (
    <div className={cx("flex items-start gap-2 rounded-lg bg-red-50 px-3 py-2.5 text-sm text-red-700 ring-1 ring-red-200", className)}>
      <CircleAlert className="mt-0.5 size-4 shrink-0" />
      <span>{errText(error)}</span>
    </div>
  );
}

export function Empty({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-4 py-10 text-center">
      {icon && <div className="text-slate-300">{icon}</div>}
      <div className="text-sm font-medium text-slate-700">{title}</div>
      {children && <div className="max-w-md text-sm text-slate-500">{children}</div>}
    </div>
  );
}

export function Notice({ tone = "info", children, className }: { tone?: "info" | "warn" | "ok"; children: ReactNode; className?: string }) {
  const styles = {
    info: "bg-brand-50 text-brand-800 ring-brand-100",
    warn: "bg-amber-50 text-amber-900 ring-amber-200",
    ok: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  }[tone];
  const Icon = tone === "warn" ? CircleAlert : tone === "ok" ? CircleCheck : Info;
  return (
    <div className={cx("flex items-start gap-2 rounded-lg px-3 py-2.5 text-sm ring-1", styles, className)}>
      <Icon className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0">{children}</div>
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
};

export function Confidence({ value, status }: { value: number | null | undefined; status?: string }) {
  if (value === null || value === undefined) return <span className="text-xs text-slate-400">n/a</span>;
  const tone =
    value >= 0.9 ? "bg-emerald-50 text-emerald-700" : value >= 0.75 ? "bg-amber-50 text-amber-800" : "bg-red-50 text-red-700";
  return (
    <span
      title={status ? `${titleCase(status)}: ${CHECK_TEXT[status] ?? ""}` : undefined}
      className={cx("inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-semibold tabular", tone)}
    >
      {Math.round(value * 100)}%
      {status === "verified" && <ShieldCheck className="size-3" />}
    </span>
  );
}

export function Progress({ value, tone = "bg-brand-600" }: { value: number; tone?: string }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
      <div className={cx("h-full rounded-full transition-all", tone)} style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}

export function Avatar({ initials, className }: { initials: string; className?: string }) {
  return (
    <span className={cx("inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-brand-600 text-xs font-semibold text-white", className)}>
      {initials}
    </span>
  );
}

/* ---------- overlays ---------- */

function useEscape(open: boolean, onClose: () => void) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
}

export function Modal({
  open,
  onClose,
  title,
  children,
  footer,
  width = "max-w-lg",
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  width?: string;
}) {
  useEscape(open, onClose);
  if (!open) return null;
  return createPortal(
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/40" onClick={onClose} />
      <div role="dialog" aria-modal="true" className={cx("relative w-full rounded-2xl bg-white shadow-2xl", width)}>
        <header className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
          <h3 className="font-semibold text-slate-900">{title}</h3>
          <IconButton title="Close" onClick={onClose}>
            <X className="size-4" />
          </IconButton>
        </header>
        <div className="max-h-[70vh] overflow-y-auto px-5 py-4">{children}</div>
        {footer && <footer className="flex justify-end gap-2 rounded-b-2xl border-t border-slate-100 bg-slate-50 px-5 py-3">{footer}</footer>}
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
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  subtitle?: ReactNode;
  children: ReactNode;
  width?: string;
  z?: string;
}) {
  useEscape(open, onClose);
  if (!open) return null;
  return createPortal(
    <div className={cx("fixed inset-0", z)}>
      <div className="absolute inset-0 bg-slate-900/30" onClick={onClose} />
      <aside role="dialog" aria-modal="true" className={cx("absolute inset-y-0 right-0 flex w-full flex-col bg-white shadow-2xl", width)}>
        <header className="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
          <div className="min-w-0">
            <h3 className="font-semibold text-slate-900">{title}</h3>
            {subtitle && <div className="mt-0.5 text-sm text-slate-500">{subtitle}</div>}
          </div>
          <IconButton title="Close" onClick={onClose}>
            <X className="size-4" />
          </IconButton>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto scroll-thin">{children}</div>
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
          <Button variant={confirmVariant} disabled={!ok} loading={busy} onClick={() => onSubmit(reason.trim(), value.trim())}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        {description && <div className="text-sm text-slate-600">{description}</div>}
        {valueLabel && (
          <label className="block">
            <span className="text-sm font-medium text-slate-700">{valueLabel}</span>
            <input className="input mt-1" value={value} autoFocus onChange={(e) => setValue(e.target.value)} />
          </label>
        )}
        <label className="block">
          <span className="text-sm font-medium text-slate-700">Reason {reasonRequired ? <span className="text-red-500">*</span> : "(optional)"}</span>
          <textarea
            className="input mt-1 min-h-[80px]"
            value={reason}
            autoFocus={!valueLabel}
            placeholder="Why is this change being made? This is stored in the audit trail."
            onChange={(e) => setReason(e.target.value)}
          />
        </label>
        {error ? <ErrorBox error={error} /> : null}
      </div>
    </Modal>
  );
}

/* ---------- toasts ---------- */

type ToastT = { id: number; kind: "ok" | "error" | "info"; text: string };
let push: (t: Omit<ToastT, "id">) => void = () => {};

export function toast(text: string, kind: ToastT["kind"] = "ok") {
  push({ text, kind });
}

export function Toaster() {
  const [items, setItems] = useState<ToastT[]>([]);
  useEffect(() => {
    push = (t) => {
      const id = Date.now() + Math.random();
      setItems((x) => [...x, { ...t, id }]);
      setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), t.kind === "error" ? 7000 : 4000);
    };
    return () => {
      push = () => {};
    };
  }, []);
  return createPortal(
    <div className="pointer-events-none fixed bottom-4 right-4 z-[90] flex w-[min(380px,calc(100vw-2rem))] flex-col gap-2">
      {items.map((t) => (
        <div
          key={t.id}
          role="status"
          className={cx(
            "pointer-events-auto flex items-start gap-2 rounded-xl px-4 py-3 text-sm shadow-lg ring-1",
            t.kind === "error" ? "bg-red-50 text-red-800 ring-red-200" : t.kind === "info" ? "bg-white text-slate-700 ring-slate-200" : "bg-emerald-50 text-emerald-800 ring-emerald-200",
          )}
        >
          {t.kind === "error" ? <CircleAlert className="mt-0.5 size-4 shrink-0" /> : <CircleCheck className="mt-0.5 size-4 shrink-0" />}
          <span>{t.text}</span>
        </div>
      ))}
    </div>,
    document.body,
  );
}
