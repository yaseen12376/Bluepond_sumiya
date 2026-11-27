import { useRef, useState, type FormEvent } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Eye, EyeOff, ShieldCheck, ShieldUser } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import { ThemeToggle } from "../theme";
import type { DemoUser } from "../types";
import { Logo } from "../components/Layout";
import { vars } from "../components/motion";
import { Button, cx, ErrorBox, Field, Skeleton, Tooltip } from "../components/ui";

/* Sign-in (v2): one card. The demo people are a row of avatars; a click fills the username only (the password is
 * always typed). The testing super admin, when the server has it on, gets its own row with what it can do. */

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

  const people = (demo.data ?? []).filter((u) => u.role !== "super_admin");
  const sup = (demo.data ?? []).find((u) => u.role === "super_admin");
  const picked = demo.data?.find((u) => u.username === username.trim());
  const pick = (u: DemoUser) => {
    setUsername(u.username);
    setErr(null);
    pw.current?.focus();
  };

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
    <div className="relative flex min-h-full flex-col items-center justify-center bg-canvas px-4 py-10">
      <div className="absolute top-4 right-4">
        <ThemeToggle />
      </div>
      <div className="w-full max-w-[400px]">
        <div className="mb-7 flex justify-center">
          <Logo tone="auto" animate live size={32} />
        </div>
        <div className="reveal rounded-2xl bg-surface p-6 shadow-[var(--shadow-raise)] sm:p-8">
          <h1 className="font-display text-[22px] leading-tight font-semibold text-fg">Sign in</h1>
          <p className="mt-1 text-[13.5px] text-fg-2">Property claim review and settlement</p>

          <div className="mt-6">
            <div className="mb-2.5 flex items-baseline justify-between gap-3">
              <span className="text-[12.5px] font-medium text-fg-2">Demo accounts</span>
              <span className="truncate text-[12px] text-fg-3" aria-live="polite">
                {picked ? `${picked.name} · ${picked.role_label}` : "Pick one to fill the username"}
              </span>
            </div>
            {demo.isPending ? (
              <div className="flex gap-2">
                {Array.from({ length: 6 }, (_, i) => (
                  <Skeleton key={i} className="size-9 rounded-full" />
                ))}
              </div>
            ) : people.length ? (
              <div className="flex flex-wrap gap-1.5">
                {people.map((u, i) => {
                  const on = username.trim() === u.username;
                  return (
                    <Tooltip key={u.username} tip={`${u.name} · ${u.role_label}`}>
                      <button
                        type="button"
                        onClick={() => pick(u)}
                        aria-label={`Use ${u.name}, ${u.role_label}`}
                        aria-pressed={on}
                        style={vars({ "--i": i + 1 })}
                        className={cx(
                          "reveal press grid size-9 place-items-center rounded-full text-[11.5px] font-semibold transition-[box-shadow,background-color,color] duration-200",
                          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
                          on
                            ? "bg-accent-solid text-on-accent shadow-[0_0_0_3px_var(--acs)]"
                            : "bg-surface-3 text-fg-2 ring-1 ring-line ring-inset hover:bg-accent-soft hover:text-accent",
                        )}
                      >
                        {initials(u.name)}
                      </button>
                    </Tooltip>
                  );
                })}
              </div>
            ) : (
              <p className="text-[13px] text-fg-3">No demo accounts found. Run the seed script first.</p>
            )}
            {sup && (
              <button
                type="button"
                onClick={() => pick(sup)}
                aria-pressed={username.trim() === sup.username}
                style={vars({ "--i": people.length + 1 })}
                className={cx(
                  "reveal press mt-3 flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left ring-1 ring-inset transition-colors",
                  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
                  username.trim() === sup.username ? "bg-warn-soft ring-warn/40" : "ring-line hover:bg-surface-2",
                )}
              >
                <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-warn-soft text-warn">
                  <ShieldUser className="size-4" aria-hidden />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2 text-[13px] font-medium text-fg">
                    Super admin
                    <span className="rounded bg-warn-soft px-1.5 text-[10.5px] leading-4 font-semibold tracking-wide text-warn uppercase">Testing</span>
                  </span>
                  <span className="block truncate text-[12px] text-fg-3">Can do everything, even delete claims</span>
                </span>
              </button>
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
                  className="absolute inset-y-0 right-0 grid w-10 place-items-center text-fg-3 hover:text-fg"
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
        </div>
        <p className="mt-5 flex items-center justify-center gap-1.5 text-center text-[12px] text-fg-3">
          <ShieldCheck className="size-3.5 shrink-0 text-ok" aria-hidden /> Models run on this machine. Claim files never leave it.
        </p>
      </div>
    </div>
  );
}
