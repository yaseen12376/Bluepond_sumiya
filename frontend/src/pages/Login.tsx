import { useRef, useState, type FormEvent } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Eye, EyeOff, ShieldCheck } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { DemoUser } from "../types";
import { Logo } from "../components/Layout";
import { vars } from "../components/motion";
import { Button, cx, ErrorBox, Field, Skeleton } from "../components/ui";

function safeNext(n: string | null): string {
  return n && n.startsWith("/") && !n.startsWith("//") && !n.startsWith("/\\") && !n.startsWith("/login") ? n : "/";
}

const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => w[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

const AVATAR_TONES = [
  "from-sky-500 to-blue-600",
  "from-violet-500 to-indigo-600",
  "from-emerald-500 to-teal-600",
  "from-amber-500 to-orange-600",
  "from-rose-500 to-pink-600",
  "from-cyan-500 to-sky-700",
  "from-slate-500 to-slate-700",
];

/** The product's signature in miniature: a cited line being highlighted and a damage box being drawn. */
function EvidencePreview() {
  return (
    <div className="relative mt-12 grid max-w-[540px] grid-cols-[1.1fr_1fr] gap-4" aria-hidden>
      <div className="anim-pop rounded-2xl bg-white p-4 text-ink shadow-[0_30px_60px_-20px_rgb(0_0_0/0.6),0_0_0_1px_rgb(255_255_255/0.1)]" style={vars({ "--i": 5 })}>
        <div className="flex items-center justify-between text-[10px] font-semibold tracking-wide text-slate-400 uppercase">
          <span>FNOL · page 1</span>
          <span className="font-mono normal-case">p1:L14</span>
        </div>
        <div className="mt-3 space-y-2.5 text-[12px]">
          <div className="flex justify-between gap-2 text-slate-500">
            <span>Policy number</span>
            <span className="font-medium text-slate-700">PN-456721</span>
          </div>
          <div className="relative flex justify-between gap-2">
            <span className="hl-box" style={{ inset: "-3px -6px", ...vars({ "--i": 7 }) }} />
            <span className="relative text-slate-600">Date of loss</span>
            <span className="relative font-semibold text-ink">Mar 05, 2026</span>
          </div>
          <div className="flex justify-between gap-2 text-slate-500">
            <span>Cause of loss</span>
            <span className="font-medium text-slate-700">Pipe burst</span>
          </div>
        </div>
        <div className="mt-3.5 flex items-center gap-1.5 border-t border-slate-100 pt-2.5 text-[11px] text-emerald-700">
          <ShieldCheck className="size-3.5" /> Found in the cited line
        </div>
      </div>
      <div className="anim-pop flex flex-col overflow-hidden rounded-2xl shadow-[0_30px_60px_-20px_rgb(0_0_0/0.6),0_0_0_1px_rgb(255_255_255/0.1)]" style={vars({ "--i": 8 })}>
        <svg viewBox="0 0 200 140" className="block w-full flex-1 bg-[#e6ddcf]">
          <defs>
            <radialGradient id="lp-stain" cx="50%" cy="45%" r="55%">
              <stop offset="0" stopColor="#7d5c33" stopOpacity=".72" />
              <stop offset=".55" stopColor="#a4865a" stopOpacity=".42" />
              <stop offset="1" stopColor="#e6ddcf" stopOpacity="0" />
            </radialGradient>
          </defs>
          <path d="M0 104 L200 92 L200 140 L0 140Z" fill="#cdbfaa" />
          <ellipse cx="98" cy="54" rx="56" ry="34" fill="url(#lp-stain)" />
          <ellipse cx="90" cy="52" rx="31" ry="16" fill="none" stroke="#6f5130" strokeOpacity=".3" strokeWidth="1.5" />
          <g style={vars({ "--i": 5 })}>
            <rect className="mk-fill" x="40" y="20" width="114" height="70" rx="6" fill="#f97316" fillOpacity=".1" />
            <rect className="mk-rect" pathLength={1} x="40" y="20" width="114" height="70" rx="6" fill="none" stroke="#f97316" strokeWidth="2.5" />
            <g className="mk-badge">
              <circle cx="40" cy="20" r="9" fill="#f97316" stroke="white" strokeWidth="2" />
              <text x="40" y="20" dy="0.35em" textAnchor="middle" fontSize="10" fontWeight="700" fill="white">
                1
              </text>
            </g>
          </g>
        </svg>
        <div className="bg-navy-950 px-3 py-2 text-[11px] text-slate-200">
          <b className="font-semibold text-white">Ceiling drywall</b> · water stain · moderate
        </div>
      </div>
    </div>
  );
}

export default function Login() {
  const { user, login } = useAuth();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const pw = useRef<HTMLInputElement>(null);
  const demo = useQuery({
    queryKey: ["demo-users"],
    queryFn: () => api.get<DemoUser[]>("/api/auth/demo-users"),
    staleTime: Infinity,
    retry: false,
  });

  if (user) return <Navigate to={next} replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) return;
    setBusy(true);
    setErr(null);
    try {
      await login(username.trim(), password);
      nav(next, { replace: true });
    } catch (e2) {
      setErr(e2);
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-full bg-paper">
      <section className="midnight grain relative hidden w-[54%] max-w-[880px] overflow-hidden text-white lg:flex">
        <div
          aria-hidden
          className="absolute inset-0 bg-[radial-gradient(70%_55%_at_92%_8%,rgb(74_118_246/0.30),transparent_62%),radial-gradient(60%_50%_at_0%_100%,rgb(56_189_248/0.10),transparent_70%)]"
        />
        {/* Pond ripples: the logo's water, spreading slowly across the panel */}
        <svg aria-hidden className="pointer-events-none absolute -right-[18%] -bottom-[30%] size-[min(78vw,980px)] text-brand-300" viewBox="0 0 400 400">
          {[0, 1, 2, 3].map((k) => (
            <circle
              key={k}
              className="ripple-ring"
              cx="200"
              cy="200"
              r="190"
              fill="none"
              stroke="currentColor"
              strokeWidth={0.9 - k * 0.12}
              style={{ animationDelay: `${k * 2.25}s` }}
            />
          ))}
          <circle cx="200" cy="200" r="70" fill="none" stroke="currentColor" strokeOpacity=".10" />
          <circle cx="200" cy="200" r="120" fill="none" stroke="currentColor" strokeOpacity=".07" />
        </svg>
        <div className="relative z-10 flex flex-1 flex-col justify-between p-12 xl:p-14">
          <Logo animate live size={34} />
          <div>
            <p
              className="reveal mb-6 inline-flex items-center gap-2 rounded-full bg-white/[0.06] px-3 py-1 text-[12.5px] font-medium text-brand-200 ring-1 ring-white/10 ring-inset"
              style={vars({ "--i": 0 })}
            >
              <span className="live-dot text-emerald-400" /> Property Claim Review &amp; Settlement
            </p>
            <h1 className="font-display text-[clamp(3rem,5.2vw,5.2rem)] leading-[0.95] font-semibold tracking-[-0.045em]">
              <span className="reveal block" style={vars({ "--i": 1 })}>
                Every claim,
              </span>
              <span className="reveal relative inline-block pr-2" style={vars({ "--i": 3 })}>
                <span
                  aria-hidden
                  className="anim-grow-x absolute right-[0.3em] bottom-[0.06em] left-0 h-[0.16em] -rotate-1 rounded-full bg-marker/90"
                  style={vars({ "--i": 7 })}
                />
                <span className="serif-accent relative text-[1.12em] leading-none tracking-[-0.02em] text-white">evidenced.</span>
              </span>
            </h1>
            <p className="reveal mt-7 max-w-md text-[15px] leading-relaxed text-pretty text-slate-300" style={vars({ "--i": 5 })}>
              Local vision models read the file and mark the damage. Rules check the numbers. You make the call, and every figure links
              back to the page it came from.
            </p>
            <EvidencePreview />
          </div>
          <div className="flex items-end justify-between gap-6 text-[11.5px] text-slate-400">
            <span className="inline-flex items-center gap-2">
              <ShieldCheck className="size-3.5 text-emerald-400" /> Models run on this machine. Claim files never leave it.
            </span>
            <span className="shrink-0 font-mono text-[11px] text-slate-500">Build 2 · Nov 2026</span>
          </div>
        </div>
      </section>

      <main className="flex flex-1 items-center justify-center px-5 py-10 sm:px-10">
        <div className="w-full max-w-[400px]">
          <Logo dark animate className="mb-10 lg:hidden" />
          <h2 className="font-display text-[34px] leading-tight font-semibold text-ink">
            Welcome <span className="serif-accent font-normal text-brand-700">back</span>
          </h2>
          <p className="mt-1.5 text-sm text-slate-500">Pick a demo account to work as that role.</p>

          <div className="mt-6">
            <div className="mb-2 text-xs font-medium text-slate-500">Demo accounts</div>
            {demo.isPending ? (
              <div className="grid grid-cols-2 gap-2">
                {Array.from({ length: 4 }, (_, i) => (
                  <Skeleton key={i} className="h-14" />
                ))}
              </div>
            ) : demo.data?.length ? (
              <div className="grid grid-cols-2 gap-2">
                {demo.data.map((u, i) => (
                  <button
                    key={u.username}
                    type="button"
                    onClick={() => {
                      setUsername(u.username);
                      pw.current?.focus();
                    }}
                    aria-label={`Sign in as ${u.name}, ${u.role_label}`}
                    aria-pressed={username === u.username}
                    style={vars({ "--i": i })}
                    className={cx(
                      "reveal press flex items-center gap-2.5 rounded-xl bg-white p-2.5 text-left transition-shadow duration-200",
                      username === u.username
                        ? "shadow-[0_0_0_2px_var(--color-brand-500),0_8px_20px_-12px_rgb(51_92_229/0.6)]"
                        : "shadow-[0_0_0_1px_rgb(10_18_48/0.08),0_1px_2px_rgb(10_18_48/0.04)] hover:shadow-[0_0_0_1px_var(--color-brand-300),0_8px_18px_-12px_rgb(10_18_48/0.35)]",
                    )}
                  >
                    <span
                      className={cx(
                        "grid size-8 shrink-0 place-items-center rounded-[10px] bg-gradient-to-br text-[11px] font-semibold text-white shadow-[inset_0_1px_0_rgb(255_255_255/0.25)]",
                        AVATAR_TONES[i % AVATAR_TONES.length],
                      )}
                    >
                      {initials(u.name)}
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium text-slate-800">{u.name}</span>
                      <span className="block truncate text-[11px] text-slate-500">{u.role_label}</span>
                    </span>
                  </button>
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-500">No demo accounts found. Run the seed script first.</p>
            )}
          </div>

          <form onSubmit={(e) => void submit(e)} className="mt-6 space-y-4">
            <Field label="Username">
              <input
                className="input"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. examiner"
              />
            </Field>
            <Field label="Password">
              <div className="relative">
                <input
                  ref={pw}
                  aria-label="Password"
                  className="input pr-10"
                  type={show ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <button
                  type="button"
                  onClick={() => setShow((v) => !v)}
                  aria-label={show ? "Hide password" : "Show password"}
                  className="absolute inset-y-0 right-0 grid w-10 place-items-center text-slate-400 hover:text-slate-700"
                >
                  {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              </div>
            </Field>
            {err ? <ErrorBox error={err} /> : null}
            <Button type="submit" size="lg" className="w-full" loading={busy} disabled={!username.trim() || !password}>
              Sign in <ArrowRight className="size-4" />
            </Button>
          </form>
          <p className="mt-6 text-xs leading-relaxed text-slate-500">
            The demo password is set in <code className="rounded bg-slate-100 px-1 py-0.5 text-[11px] text-slate-700">backend/.env</code>{" "}
            (DEMO_PASSWORD). Every action you take is written to the audit trail under your name.
          </p>
        </div>
      </main>
    </div>
  );
}
