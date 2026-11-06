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
      <div className="anim-pop rounded-xl bg-white p-4 text-ink shadow-2xl ring-1 ring-white/20" style={vars({ "--i": 5 })}>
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
      <div className="anim-pop flex flex-col overflow-hidden rounded-xl shadow-2xl ring-1 ring-white/20" style={vars({ "--i": 8 })}>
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
      <section className="grain relative hidden w-[54%] max-w-[880px] overflow-hidden bg-navy-950 text-white lg:flex">
        <div
          aria-hidden
          className="absolute inset-0 bg-[radial-gradient(110%_70%_at_85%_0%,rgb(37_99_235/0.32),transparent_60%),radial-gradient(80%_60%_at_0%_100%,rgb(29_79_216/0.22),transparent_65%)]"
        />
        <svg
          aria-hidden
          className="wave-drift pointer-events-none absolute bottom-0 left-0 h-56 w-[200%] opacity-25"
          viewBox="0 0 1600 220"
          preserveAspectRatio="none"
        >
          <path d="M0 120 C 200 60, 600 180, 800 120 C 1000 60, 1400 180, 1600 120" fill="none" stroke="#93c5fd" strokeWidth="2" />
          <path d="M0 160 C 200 110, 600 210, 800 160 C 1000 110, 1400 210, 1600 160" fill="none" stroke="#60a5fa" strokeWidth="1.5" />
          <path d="M0 196 C 200 160, 600 232, 800 196 C 1000 160, 1400 232, 1600 196" fill="none" stroke="#3b82f6" strokeWidth="1" />
        </svg>
        <div className="relative z-10 flex flex-1 flex-col justify-between p-12 xl:p-14">
          <Logo />
          <div>
            <p className="reveal mb-5 text-sm font-medium text-brand-200" style={vars({ "--i": 0 })}>
              Property Claim Review &amp; Settlement
            </p>
            <h1 className="font-display text-[clamp(3rem,5.4vw,5.4rem)] leading-[0.92] font-semibold tracking-[-0.035em]">
              <span className="reveal block" style={vars({ "--i": 1 })}>
                Every claim,
              </span>
              <span className="reveal relative inline-block" style={vars({ "--i": 3 })}>
                evidenced.
                <span
                  aria-hidden
                  className="anim-grow-x absolute right-[0.35em] -bottom-[0.06em] left-0 h-[0.13em] -rotate-1 rounded-full bg-marker"
                  style={vars({ "--i": 7 })}
                />
              </span>
            </h1>
            <p className="reveal mt-7 max-w-md text-[15px] leading-relaxed text-slate-300" style={vars({ "--i": 5 })}>
              Local vision models read the file and mark the damage. Rules check the numbers. You make the call, and every figure links
              back to the page it came from.
            </p>
            <EvidencePreview />
          </div>
          <div className="flex items-end justify-between gap-6 text-[11px] text-slate-400">
            <span>Models run on this machine. Claim files never leave it.</span>
            <span className="shrink-0">Build 1 · Nov 2026</span>
          </div>
        </div>
      </section>

      <main className="flex flex-1 items-center justify-center px-5 py-10 sm:px-10">
        <div className="w-full max-w-[400px]">
          <Logo dark className="mb-10 lg:hidden" />
          <h2 className="font-display text-[32px] leading-tight font-semibold text-ink">Sign in</h2>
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
                    style={vars({ "--i": i })}
                    className={cx(
                      "reveal press flex items-center gap-2.5 rounded-xl bg-white p-2.5 text-left ring-1 hover:ring-brand-300",
                      username === u.username ? "ring-2 ring-brand-500" : "ring-slate-200",
                    )}
                  >
                    <span
                      className={cx(
                        "grid size-8 shrink-0 place-items-center rounded-full bg-gradient-to-br text-[11px] font-semibold text-white",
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
