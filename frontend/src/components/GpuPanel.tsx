import { useEffect, useId, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, CirclePause, Cpu, Layers, Power, ShieldCheck, Timer, Zap } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { GpuGuardT, GpuHolderT, HealthT } from "../types";
import { Skeleton, usePresence } from "./motion";
import { Button, cx, errText, toast } from "./ui";

/* The GPU guard (backend services/gpu.py) in the UI: the header chip, its GPU panel, and Run anyway. */

const BUSY_STATES = new Set(["waiting", "override"]);

/** /api/health, shared by the header chip and a claim's job banner. Polls faster while GPU jobs wait for memory. */
export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: () => api.get<HealthT>("/api/health"),
    refetchInterval: (q) => (BUSY_STATES.has(q.state.data?.guard?.state ?? "") ? 4000 : 15_000),
  });
}

const mb = (v: number | null | undefined) => (v == null ? "—" : `${Math.round(v).toLocaleString()} MB`);
const clock = (epochS: number) => new Date(epochS * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

/** When waiting jobs run anyway on their own (GPU_WAIT_MAX_S after the wait began), or null when they wait for a click. */
export function runsAnywayAt(g: GpuGuardT | undefined): string | null {
  if (!g || g.state !== "waiting" || !g.since || !g.wait_max_s) return null;
  return clock(g.since + g.wait_max_s);
}

/** "Run anyway (slower)": the waiting GPU jobs of this batch run now, with Ollama's own placement. */
export function RunAnyway({ className }: { className?: string }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: () => api.post<GpuGuardT>("/api/system/gpu/run-anyway"),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["health"] });
      void qc.invalidateQueries({ queryKey: ["gpu"] });
      toast("The waiting jobs run now, slower");
    },
    onError: (e) => toast(errText(e), "error"),
  });
  if (!can("job.retry")) return null;
  return (
    <Button variant="secondary" size="sm" loading={m.isPending} onClick={() => m.mutate()} className={className}>
      {!m.isPending && <Zap className="size-3.5" aria-hidden />}
      Run anyway (slower)
    </Button>
  );
}

type Tone = "off" | "paused" | "wait" | "slow" | "busy" | "ready";
const CHIP: Record<Tone, string> = {
  off: "bg-red-50 text-red-700 ring-red-200",
  paused: "bg-amber-50 text-amber-800 ring-amber-200 hover:bg-amber-100/70",
  wait: "bg-amber-50 text-amber-800 ring-amber-200 hover:bg-amber-100/70",
  slow: "bg-amber-50/70 text-amber-800 ring-amber-200/80 hover:bg-amber-50",
  busy: "bg-brand-50 text-brand-700 ring-brand-200 hover:bg-brand-100/70",
  ready: "bg-white text-slate-600 ring-slate-200 shadow-[0_1px_2px_rgb(10_18_48/0.05)] hover:ring-slate-300",
};
const DOT: Record<Tone, string> = {
  off: "",
  paused: "",
  wait: "text-amber-500",
  slow: "text-amber-500",
  busy: "text-brand-500",
  ready: "text-emerald-500",
};

/** The loaded model's GPU layers: the model of the job that ran last, else the first loaded model with a count. */
export function layersOf(h: HealthT): { model: string; gpu: number; total: number; planned: number | null } | null {
  const models = (h.gpu?.models ?? []).filter((m) => m.layers);
  const m = models.find((x) => x.name === h.jobs?.last_model) ?? models[0];
  return m?.layers ? { model: m.name, ...m.layers, planned: m.planned_layers ?? null } : null;
}

function chipOf(h: HealthT): { tone: Tone; label: string; title?: string } {
  const running = h.jobs?.running ?? 0;
  const g = h.guard;
  if (!h.ollama?.ok) return { tone: "off", label: "Local AI offline" };
  if (h.jobs?.paused && !running)
    return { tone: "paused", label: "AI paused", title: "This server's job runner is off (RUN_JOBS=off): uploads are stored, but no AI step runs" };
  if (g?.state === "waiting") return { tone: "wait", label: "Waiting for GPU memory" };
  const l = layersOf(h);
  const planned = l?.planned ?? null;
  const short = !!l && planned != null && l.gpu < planned;
  const jobs = `${running} job${running === 1 ? "" : "s"} running`;
  if (l) {
    const title = `${l.model}: ${l.gpu} of its ${l.total} layers on the GPU${planned != null ? ` (planned ${planned})` : ""}${running ? `, ${jobs}` : ""}`;
    if (running && (g?.override || short)) return { tone: "slow", label: `GPU · ${l.gpu}/${l.total} layers · slower`, title };
    return { tone: running ? "busy" : "ready", label: `GPU · ${l.gpu}/${l.total} layers`, title };
  }
  if (running && g?.override) return { tone: "slow", label: "AI working · slower" };
  if (running) return { tone: "busy", label: `AI working · ${running} job${running === 1 ? "" : "s"}` };
  return { tone: "ready", label: "Local AI ready" };
}

/** One toast per app the GPU guard closed on its own (seen once; closes from before this page loaded stay quiet). */
function useAutoCloseToasts(h: HealthT | undefined) {
  const seen = useRef<Set<number> | null>(null);
  const closed = h?.guard?.closed;
  useEffect(() => {
    if (!closed) return;
    if (seen.current === null) {
      seen.current = new Set(closed.map((c) => c.id));
      return;
    }
    for (const c of closed) {
      if (seen.current.has(c.id)) continue;
      seen.current.add(c.id);
      if (!c.auto) continue;
      const name = c.name ?? "An app";
      if (c.how === "failed") toast(`${name} held GPU memory and did not close; the jobs keep waiting`, "error");
      else toast(`${name} was closed to free ${c.mb != null ? mb(c.mb) : "GPU memory"} for the local AI`, "info");
    }
  }, [closed]);
}

/** Header chip with the local AI's status. A click opens the GPU panel: memory, the apps holding it, and the guard. */
export function GpuChip() {
  const h = useHealth();
  useAutoCloseToasts(h.data);
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const down = (e: PointerEvent) => {
      if (!wrap.current?.contains(e.target as Node)) setOpen(false);
    };
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("pointerdown", down);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("pointerdown", down);
      window.removeEventListener("keydown", key);
    };
  }, [open]);
  if (!h.data) return null;
  const c = chipOf(h.data);
  return (
    <div ref={wrap} className="relative hidden sm:block">
      <button
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        title={h.data.ollama?.ok ? c.title : `Local AI offline: ${h.data.ollama?.error ?? "Ollama not reachable"}`}
        className={cx(
          "press inline-flex h-8 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full pr-2 pl-3 text-xs font-medium ring-1 ring-inset transition-[background-color,box-shadow]",
          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-500",
          CHIP[c.tone],
        )}
      >
        {c.tone === "off" ? (
          <Cpu className="size-3.5" aria-hidden />
        ) : c.tone === "paused" ? (
          <CirclePause className="size-3.5 text-amber-600" aria-hidden />
        ) : (
          <span className={cx("live-dot", DOT[c.tone])} />
        )}
        {c.label}
        <ChevronDown className={cx("size-3.5 opacity-60 transition-transform duration-200", open && "rotate-180")} aria-hidden />
      </button>
      <GpuPanel open={open} health={h.data} />
    </div>
  );
}

function Heading({ children }: { children: string }) {
  return <h3 className="mb-1 text-[10.5px] font-semibold tracking-[0.08em] text-slate-400 uppercase">{children}</h3>;
}

function GpuPanel({ open, health }: { open: boolean; health: HealthT }) {
  const p = usePresence(open, 150);
  const titleId = useId();
  const { can } = useAuth();
  const qc = useQueryClient();
  const [asking, setAsking] = useState<number | null>(null);
  const detail = useQuery({
    queryKey: ["gpu"],
    queryFn: () => api.get<GpuGuardT>("/api/system/gpu"),
    enabled: open,
    refetchInterval: open ? 8000 : false,
  });
  const close = useMutation({
    mutationFn: (x: GpuHolderT) =>
      api.post<{ name: string; how: string; status: GpuGuardT }>("/api/system/gpu/close", { pid: x.pid, name: x.name }),
    onSuccess: (r) => {
      qc.setQueryData(["gpu"], r.status);
      void qc.invalidateQueries({ queryKey: ["health"] });
      setAsking(null);
      toast(r.how === "terminated" ? `${r.name} did not close when asked, so it was ended` : `${r.name} closed`);
    },
    onError: (e) => toast(errText(e), "error"),
  });
  if (!p.mounted) return null;
  const g = detail.data ?? health.guard;
  const card = health.gpu?.card;
  const usedPct = card && card.total_mb ? Math.min(100, Math.round((card.used_mb / card.total_mb) * 100)) : 0;
  const admin = can("admin.manage");
  const at = runsAnywayAt(g);
  const holders = detail.data?.holders ?? [];
  const closed = (g?.closed ?? []).slice(-4).reverse();
  return (
    <div
      role="dialog"
      aria-labelledby={titleId}
      data-state={p.state}
      className="ov-popover absolute top-full right-0 z-40 mt-2 w-[360px] max-w-[calc(100vw-2rem)] rounded-[16px] bg-white text-left shadow-[var(--shadow-pop)]"
    >
      <div className="flex items-center gap-2 border-b border-slate-100 px-4 py-3">
        <Cpu className="size-4 text-slate-400" aria-hidden />
        <h2 id={titleId} className="text-sm font-semibold text-ink">
          Local AI
        </h2>
        <span className="ml-auto text-[11px] text-slate-400">Models on this machine</span>
      </div>

      <div className="max-h-[min(70vh,560px)] space-y-4 overflow-y-auto px-4 py-3.5 scroll-thin">
        <section>
          <div className="flex items-baseline justify-between gap-2 text-xs">
            <span className="font-medium text-slate-600">GPU memory</span>
            <span className="text-slate-500 tabular">
              {card ? `${card.used_mb.toLocaleString()} of ${card.total_mb.toLocaleString()} MB in use` : "No reading from the card"}
            </span>
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-100" aria-hidden>
            <div
              className={cx("h-full rounded-full transition-[width] duration-700", usedPct >= 85 ? "bg-amber-500" : "bg-brand-500")}
              style={{ width: `${usedPct}%` }}
            />
          </div>
        </section>

        {health.jobs?.paused && (
          <div className="rounded-xl bg-amber-50 px-3 py-2.5 text-xs text-amber-900 ring-1 ring-amber-200" role="status">
            <div className="flex items-center gap-1.5 font-semibold">
              <CirclePause className="size-3.5" aria-hidden />
              AI processing is paused on this server
            </div>
            <p className="mt-1 leading-relaxed">
              Uploads are stored, but no step runs: the server started with its job runner off.
              {admin ? (
                <>
                  {" "}
                  Set <code className="font-mono text-[11px]">RUN_JOBS=on</code> in{" "}
                  <code className="font-mono text-[11px]">backend/.env</code> and restart the server; queued steps then run in order.
                </>
              ) : (
                " An administrator can turn it on."
              )}
            </p>
          </div>
        )}
        {g?.state === "waiting" && (
          <div className="rounded-xl bg-amber-50 px-3 py-2.5 text-xs text-amber-900 ring-1 ring-amber-200" role="status">
            <div className="flex items-center gap-1.5 font-semibold">
              <Timer className="size-3.5" aria-hidden />
              GPU jobs are waiting for memory
            </div>
            <p className="mt-1 leading-relaxed">
              {mb(g.free_mb)} free, {mb(g.need_mb)} needed to keep {g.model ?? "the model"} on the GPU. Close an app below, or run
              now with part of the model on the CPU.{at && ` They run anyway at ${at}.`}
            </p>
            <RunAnyway className="mt-2" />
          </div>
        )}
        {g?.override && g.state !== "idle" && (
          <div className="flex items-start gap-1.5 rounded-xl bg-amber-50/70 px-3 py-2 text-xs text-amber-900 ring-1 ring-amber-200/70">
            <Zap className="mt-px size-3.5 shrink-0" aria-hidden />
            <span>
              Running without waiting, slower
              {g.override_why === "timeout" ? " (the wait limit passed)" : g.override_by ? ` (${g.override_by})` : ""}. Jobs wait
              for memory again from the next batch.
            </span>
          </div>
        )}
        {g?.state === "ok" && g.fallback && !g.override && (
          <div className="flex items-start gap-1.5 text-xs leading-relaxed text-slate-600">
            <Layers className="mt-px size-3.5 shrink-0 text-slate-400" aria-hidden />
            <span>
              {g.model} runs at a lower GPU step: still all on the GPU, a few seconds slower per call. Freeing memory gives it
              the full step from the next batch.
            </span>
          </div>
        )}

        <section aria-busy={detail.isPending}>
          <Heading>Apps using GPU memory</Heading>
          {detail.isPending ? (
            <div className="space-y-2 py-1">
              <Skeleton className="h-3.5 w-3/4" />
              <Skeleton className="h-3.5 w-1/2" />
            </div>
          ) : detail.isError ? (
            <p className="py-1 text-xs text-slate-500">Could not read the per-app numbers: {errText(detail.error)}</p>
          ) : holders.length ? (
            <ul className="divide-y divide-slate-100">
              {holders.map((x) => (
                <HolderRow
                  key={x.pid}
                  x={x}
                  admin={admin}
                  asking={asking === x.pid}
                  busy={close.isPending && close.variables?.pid === x.pid}
                  onAsk={() => setAsking(x.pid)}
                  onCancel={() => setAsking(null)}
                  onClose={() => close.mutate(x)}
                />
              ))}
            </ul>
          ) : (
            <p className="py-1 text-xs text-slate-500">No other app holds GPU memory.</p>
          )}
        </section>

        {closed.length > 0 && (
          <section>
            <Heading>Closed recently</Heading>
            <ul className="space-y-1 text-xs text-slate-600">
              {closed.map((c) => (
                <li key={c.id} className="flex items-center gap-2">
                  <Power className="size-3 shrink-0 text-slate-400" aria-hidden />
                  <span className="truncate font-medium text-slate-700">{c.name}</span>
                  <span className="text-slate-400 tabular">{mb(c.mb)}</span>
                  <span className="ml-auto shrink-0 text-slate-400">
                    {c.how === "failed" ? "did not exit" : c.auto ? "automatically" : (c.by ?? "by hand")} · {clock(c.at)}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section>
          <Heading>Models</Heading>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs">
            <dt className="text-slate-400">Extract</dt>
            <dd className="truncate text-slate-700">{health.models.extract}</dd>
            <dt className="text-slate-400">Classify</dt>
            <dd className="truncate text-slate-700">{health.models.fast}</dd>
            <dt className="text-slate-400">Photos</dt>
            <dd className="truncate text-slate-700">{health.models.photo}</dd>
          </dl>
        </section>
      </div>

      <div className="flex items-start gap-2 rounded-b-[16px] border-t border-slate-100 bg-slate-50/70 px-4 py-2.5 text-[11px] leading-relaxed text-slate-500">
        <ShieldCheck className={cx("mt-px size-3.5 shrink-0", g?.enabled === false ? "text-slate-400" : "text-emerald-600")} aria-hidden />
        {g?.enabled === false ? (
          <span>GPU guard off (GPU_GUARD=off): jobs never wait for memory.</span>
        ) : g?.auto_close ? (
          <span>
            GPU guard on. Only listed launchers and overlays close on their own, when a job needs their memory; Windows, editors,
            terminals and this app never do.
          </span>
        ) : (
          <span>GPU guard on. On this server it closes no app on its own: it lists them, and jobs wait.</span>
        )}
      </div>
    </div>
  );
}

function HolderRow({
  x,
  admin,
  asking,
  busy,
  onAsk,
  onCancel,
  onClose,
}: {
  x: GpuHolderT;
  admin: boolean;
  asking: boolean;
  busy: boolean;
  onAsk: () => void;
  onCancel: () => void;
  onClose: () => void;
}) {
  const label =
    x.kind === "protected" ? (x.name.toLowerCase().startsWith("ollama") ? "Local models" : "Never closed") : x.kind === "auto" ? "Closes on its own" : null;
  return (
    <li className="py-1.5">
      <div className="flex items-center gap-2 text-xs">
        <span className="min-w-0 flex-1 truncate font-medium text-slate-700" title={`${x.name} (process ${x.pid})`}>
          {x.name}
        </span>
        <span className="text-slate-500 tabular">{mb(x.mb)}</span>
        {label && <span className="rounded-full bg-slate-100 px-1.5 py-px text-[10.5px] whitespace-nowrap text-slate-500">{label}</span>}
        {admin && x.kind !== "protected" && !asking && (
          <button
            type="button"
            onClick={onAsk}
            className="press rounded-md px-1.5 py-0.5 text-[11px] font-medium text-red-600 ring-1 ring-red-200 ring-inset hover:bg-red-50 focus-visible:outline-2 focus-visible:outline-red-400"
          >
            Close
          </button>
        )}
      </div>
      {asking && (
        <div className="anim-pop mt-1.5 flex items-center gap-2 rounded-lg bg-red-50 px-2.5 py-1.5 text-[11px] text-red-800 ring-1 ring-red-200">
          <span className="min-w-0 flex-1">Close {x.name}? Unsaved work in it may be lost.</span>
          <button
            type="button"
            disabled={busy}
            onClick={onClose}
            className="press rounded-md bg-red-600 px-2 py-0.5 font-medium text-white hover:bg-red-700 disabled:opacity-60"
          >
            {busy ? "Closing…" : "Close app"}
          </button>
          <button type="button" onClick={onCancel} className="font-medium text-red-700 hover:underline">
            Cancel
          </button>
        </div>
      )}
    </li>
  );
}
