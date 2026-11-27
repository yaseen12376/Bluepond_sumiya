import { useEffect, useId, useRef, useState, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, CirclePause, Cpu, Layers, Power, ShieldCheck, Timer, Zap } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { GpuGuardT, GpuHolderT, HealthT } from "../types";
import { Skeleton, usePresence } from "./motion";
import { Button, cx, errText, toast, useAnchored } from "./ui";

/* The GPU guard (backend services/gpu.py) in the UI: the header chip and its short panel, Run anyway, and the full
 * picture (the apps holding memory, what closed, the guard) that Admin › System shows. */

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

export type AiTone = "off" | "paused" | "wait" | "slow" | "busy" | "ready";
const CHIP: Record<AiTone, string> = {
  off: "bg-danger-soft text-danger ring-danger/20",
  paused: "bg-warn-soft text-warn ring-warn/20",
  wait: "bg-warn-soft text-warn ring-warn/20",
  slow: "bg-warn-soft text-warn ring-warn/20",
  busy: "bg-accent-soft text-accent ring-accent/20",
  ready: "bg-surface text-fg-2 ring-line hover:bg-surface-3 hover:text-fg",
};
const DOT: Record<AiTone, string> = {
  off: "",
  paused: "",
  wait: "text-warn",
  slow: "text-warn",
  busy: "text-accent",
  ready: "text-ok",
};

/** The loaded model's GPU layers: the model of the job that ran last, else the first loaded model with a count. */
export function layersOf(h: HealthT): { model: string; gpu: number; total: number; planned: number | null } | null {
  const models = (h.gpu?.models ?? []).filter((m) => m.layers);
  const m = models.find((x) => x.name === h.jobs?.last_model) ?? models[0];
  return m?.layers ? { model: m.name, ...m.layers, planned: m.planned_layers ?? null } : null;
}

/** The local AI's state in two words ("AI ready", "Waiting for GPU"), its tone, one plain sentence, and the raw detail
 *  (a connection error, say) for a tooltip only. */
export function aiStatus(h: HealthT): { tone: AiTone; label: string; title?: string; detail?: string } {
  const running = h.jobs?.running ?? 0;
  const g = h.guard;
  if (!h.ollama?.ok)
    return { tone: "off", label: "AI offline", title: "Ollama isn't answering on this machine. Start it to run AI steps.", detail: h.ollama?.error ?? undefined };
  if (h.jobs?.paused && !running)
    return { tone: "paused", label: "AI paused", title: "This server's job runner is off (RUN_JOBS=off): uploads are stored, but no AI step runs" };
  if (g?.state === "waiting") return { tone: "wait", label: "Waiting for GPU", title: "AI steps wait until the GPU has enough free memory" };
  const l = layersOf(h);
  const planned = l?.planned ?? null;
  const short = !!l && planned != null && l.gpu < planned;
  const jobs = `${running} job${running === 1 ? "" : "s"} running`;
  if (l) {
    const title = `${l.model}: ${l.gpu} of its ${l.total} layers on the GPU${planned != null ? ` (planned ${planned})` : ""}${running ? `, ${jobs}` : ""}`;
    if (running && (g?.override || short)) return { tone: "slow", label: "AI working · slower", title };
    return { tone: running ? "busy" : "ready", label: running ? "AI working" : "AI ready", title };
  }
  if (running && g?.override) return { tone: "slow", label: "AI working · slower", title: jobs };
  if (running) return { tone: "busy", label: "AI working", title: jobs };
  return { tone: "ready", label: "AI ready", title: "The local AI is ready" };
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

/** Header chip with the local AI's status. A click opens a short panel: memory, and what to do while jobs wait. */
export function GpuChip() {
  const h = useHealth();
  useAutoCloseToasts(h.data);
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const down = (e: PointerEvent) => {
      const t = e.target as Node;
      if (!wrap.current?.contains(t) && !panel.current?.contains(t)) setOpen(false);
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
  const c = aiStatus(h.data);
  return (
    <div ref={wrap} className="relative hidden sm:block">
      <button
        ref={btn}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        title={c.detail ? `${c.title}\n${c.detail}` : c.title}
        className={cx(
          "press inline-flex h-8 shrink-0 items-center gap-2 whitespace-nowrap rounded-lg px-2.5 text-[12.5px] font-medium ring-1 ring-inset transition-[background-color,box-shadow,color] max-lg:px-2",
          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
          CHIP[c.tone],
        )}
      >
        {c.tone === "off" ? (
          <Cpu className="size-3.5" aria-hidden />
        ) : c.tone === "paused" ? (
          <CirclePause className="size-3.5" aria-hidden />
        ) : (
          <span className={cx("live-dot", DOT[c.tone])} />
        )}
        {/* tablets: the icon or dot alone (the title says the rest), so the header keeps room for the claim number */}
        <span className="max-lg:sr-only">{c.label}</span>
      </button>
      <GpuPanel open={open} health={h.data} onClose={() => setOpen(false)} anchor={btn} panel={panel} />
    </div>
  );
}

function Heading({ children }: { children: string }) {
  return <h3 className="mb-1.5 text-[11px] font-semibold tracking-[0.06em] text-fg-3 uppercase">{children}</h3>;
}

/** GPU memory in use, as a bar. */
export function GpuMemory({ health }: { health: HealthT }) {
  const card = health.gpu?.card;
  const usedPct = card && card.total_mb ? Math.min(100, Math.round((card.used_mb / card.total_mb) * 100)) : 0;
  return (
    <section>
      <div className="flex items-baseline justify-between gap-2 text-xs">
        <span className="font-medium text-fg-2">GPU memory</span>
        <span className="text-fg-3 tabular">{card ? `${card.used_mb.toLocaleString()} of ${card.total_mb.toLocaleString()} MB in use` : "No reading from the card"}</span>
      </div>
      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-surface-3" aria-hidden>
        <div className={cx("h-full rounded-full transition-[width] duration-700", usedPct >= 85 ? "bg-warn" : "bg-accent-solid")} style={{ width: `${usedPct}%` }} />
      </div>
    </section>
  );
}

const NOTE = "rounded-lg bg-warn-soft px-3 py-2.5 text-xs text-fg ring-1 ring-warn/25 ring-inset";

/** What the guard is doing right now, when it is anything but ready: paused, waiting for memory (with Run anyway),
 * running slower by override, or at a lower GPU step. `freeHint` says where apps holding memory can be closed. */
export function GpuNotices({ health, guard, freeHint }: { health: HealthT; guard: GpuGuardT | undefined; freeHint: ReactNode }) {
  const { can } = useAuth();
  const g = guard;
  const admin = can("admin.manage");
  const at = runsAnywayAt(g);
  return (
    <>
      {health.jobs?.paused && (
        <div className={NOTE} role="status">
          <div className="flex items-center gap-1.5 font-semibold text-warn">
            <CirclePause className="size-3.5" aria-hidden />
            AI processing is paused on this server
          </div>
          <p className="mt-1 leading-relaxed">
            Uploads are stored, but no step runs: the server started with its job runner off.
            {admin ? (
              <>
                {" "}
                Set <code className="font-mono text-[11px]">RUN_JOBS=on</code> in <code className="font-mono text-[11px]">backend/.env</code> and
                restart the server; queued steps then run in order.
              </>
            ) : (
              " An administrator can turn it on."
            )}
          </p>
        </div>
      )}
      {g?.state === "waiting" && (
        <div className={NOTE} role="status">
          <div className="flex items-center gap-1.5 font-semibold text-warn">
            <Timer className="size-3.5" aria-hidden />
            GPU jobs are waiting for memory
          </div>
          <p className="mt-1 leading-relaxed">
            {mb(g.free_mb)} free, {mb(g.need_mb)} needed to keep {g.model ?? "the model"} on the GPU. {freeHint}
            {at && ` They run anyway at ${at}.`}
          </p>
          <RunAnyway className="mt-2" />
        </div>
      )}
      {g?.override && g.state !== "idle" && (
        <div className="flex items-start gap-1.5 rounded-lg bg-warn-soft px-3 py-2 text-xs text-fg ring-1 ring-warn/20 ring-inset">
          <Zap className="mt-px size-3.5 shrink-0 text-warn" aria-hidden />
          <span>
            Running without waiting, slower
            {g.override_why === "timeout" ? " (the wait limit passed)" : g.override_by ? ` (${g.override_by})` : ""}. Jobs wait for memory again
            from the next batch.
          </span>
        </div>
      )}
      {g?.state === "ok" && g.fallback && !g.override && (
        <div className="flex items-start gap-1.5 text-xs leading-relaxed text-fg-2">
          <Layers className="mt-px size-3.5 shrink-0 text-fg-3" aria-hidden />
          <span>
            {g.model} runs at a lower GPU step: still all on the GPU, a few seconds slower per call. Freeing memory gives it the full step from the
            next batch.
          </span>
        </div>
      )}
    </>
  );
}

/** The guard's own setting, in one line. */
export function GuardNote({ guard }: { guard: GpuGuardT | undefined }) {
  const g = guard;
  return (
    <p className="flex items-start gap-2 text-[11.5px] leading-relaxed text-fg-3">
      <ShieldCheck className={cx("mt-px size-3.5 shrink-0", g?.enabled === false ? "text-fg-3" : "text-ok")} aria-hidden />
      {g?.enabled === false ? (
        <span>GPU guard off (GPU_GUARD=off): jobs never wait for memory.</span>
      ) : g?.auto_close ? (
        <span>
          GPU guard on. Only listed launchers and overlays close on their own, when a job needs their memory; Windows, editors, terminals and this
          app never do.
        </span>
      ) : (
        <span>GPU guard on. On this server it closes no app on its own: it lists them, and jobs wait.</span>
      )}
    </p>
  );
}

/** The short panel under the header chip: memory and what to do while jobs wait. The apps holding memory, what closed
 * and the models are in Admin › System. */
function GpuPanel({
  open,
  health,
  onClose,
  anchor,
  panel,
}: {
  open: boolean;
  health: HealthT;
  onClose: () => void;
  anchor: RefObject<HTMLButtonElement | null>;
  panel: RefObject<HTMLDivElement | null>;
}) {
  const p = usePresence(open, 150);
  const titleId = useId();
  const { can } = useAuth();
  const pos = useAnchored(p.mounted, anchor, panel, { align: "end", gap: 8 });
  if (!p.mounted) return null;
  const admin = can("admin.manage");
  const c = aiStatus(health);
  return createPortal(
    <div
      ref={panel}
      role="dialog"
      aria-labelledby={titleId}
      data-state={p.state}
      style={pos}
      className="ov-popover z-[75] w-[340px] rounded-xl bg-surface text-left shadow-[var(--shadow-pop)]"
    >
      <div className="flex items-center gap-2 border-b border-line px-4 py-3">
        <Cpu className="size-4 text-fg-3" aria-hidden />
        <h2 id={titleId} className="text-sm font-semibold text-fg">
          Local AI
        </h2>
        <span className="ml-auto text-[12px] text-fg-3">{c.label}</span>
      </div>
      <div className="space-y-3.5 px-4 py-3.5">
        <GpuMemory health={health} />
        <GpuNotices
          health={health}
          guard={health.guard}
          freeHint={admin ? "Close an app in Admin › System, or run now with part of the model on the CPU." : "Run now with part of the model on the CPU, or wait."}
        />
        {c.title && c.tone !== "wait" && c.tone !== "paused" && (
          <p className="text-[11.5px] leading-relaxed text-fg-3" title={c.detail}>
            {c.title}
          </p>
        )}
      </div>
      {admin && (
        <Link
          to="/admin?tab=system"
          onClick={onClose}
          className="group flex items-center gap-1.5 rounded-b-xl border-t border-line bg-surface-2 px-4 py-2.5 text-[12.5px] font-medium text-fg-2 hover:text-fg focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent"
        >
          Apps using GPU memory, models and the guard
          <ArrowRight className="ml-auto size-3.5 transition-transform duration-200 group-hover:translate-x-0.5" aria-hidden />
        </Link>
      )}
    </div>,
    document.body,
  );
}

/** Admin › System: the GPU guard in full. Memory, the apps holding it (an administrator may close one, after a confirm),
 * what closed recently, and the guard's setting. Live while shown. */
export function GpuDetails({ health }: { health: HealthT }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [asking, setAsking] = useState<number | null>(null);
  const detail = useQuery({ queryKey: ["gpu"], queryFn: () => api.get<GpuGuardT>("/api/system/gpu"), refetchInterval: 8000 });
  const close = useMutation({
    mutationFn: (x: GpuHolderT) => api.post<{ name: string; how: string; status: GpuGuardT }>("/api/system/gpu/close", { pid: x.pid, name: x.name }),
    onSuccess: (r) => {
      qc.setQueryData(["gpu"], r.status);
      void qc.invalidateQueries({ queryKey: ["health"] });
      setAsking(null);
      toast(r.how === "terminated" ? `${r.name} did not close when asked, so it was ended` : `${r.name} closed`);
    },
    onError: (e) => toast(errText(e), "error"),
  });
  const g = detail.data ?? health.guard;
  const admin = can("admin.manage");
  const holders = detail.data?.holders ?? [];
  const closed = (g?.closed ?? []).slice(-4).reverse();
  return (
    <div className="space-y-5">
      <GpuMemory health={health} />
      <GpuNotices health={health} guard={g} freeHint="Close an app below, or run now with part of the model on the CPU." />
      <section aria-busy={detail.isPending}>
        <Heading>Apps using GPU memory</Heading>
        {detail.isPending ? (
          <div className="space-y-2 py-1">
            <Skeleton className="h-3.5 w-3/4" />
            <Skeleton className="h-3.5 w-1/2" />
          </div>
        ) : detail.isError ? (
          <p className="py-1 text-xs text-fg-3">Could not read the per-app numbers: {errText(detail.error)}</p>
        ) : holders.length ? (
          <ul className="divide-y divide-line">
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
          <p className="py-1 text-xs text-fg-3">No other app holds GPU memory.</p>
        )}
      </section>
      {closed.length > 0 && (
        <section>
          <Heading>Closed recently</Heading>
          <ul className="space-y-1 text-xs text-fg-2">
            {closed.map((c) => (
              <li key={c.id} className="flex items-center gap-2">
                <Power className="size-3 shrink-0 text-fg-3" aria-hidden />
                <span className="truncate font-medium text-fg">{c.name}</span>
                <span className="text-fg-3 tabular">{mb(c.mb)}</span>
                <span className="ml-auto shrink-0 text-fg-3">
                  {c.how === "failed" ? "did not exit" : c.auto ? "automatically" : (c.by ?? "by hand")} · {clock(c.at)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <GuardNote guard={g} />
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
    <li className="py-2">
      <div className="flex items-center gap-2 text-[13px]">
        <span className="min-w-0 flex-1 truncate font-medium text-fg" title={`${x.name} (process ${x.pid})`}>
          {x.name}
        </span>
        <span className="text-xs text-fg-3 tabular">{mb(x.mb)}</span>
        {label && <span className="chip whitespace-nowrap">{label}</span>}
        {admin && x.kind !== "protected" && !asking && (
          <Button size="sm" variant="danger" onClick={onAsk} className="!h-7">
            Close
          </Button>
        )}
      </div>
      {asking && (
        <div className="anim-pop mt-1.5 flex flex-wrap items-center gap-2 rounded-lg bg-danger-soft px-3 py-2 text-xs text-fg ring-1 ring-danger/20 ring-inset">
          <span className="min-w-0 flex-1">Close {x.name}? Unsaved work in it may be lost.</span>
          <Button size="sm" variant="danger" loading={busy} onClick={onClose} className="!h-7">
            Close app
          </Button>
          <Button size="sm" variant="ghost" onClick={onCancel} className="!h-7">
            Cancel
          </Button>
        </div>
      )}
    </li>
  );
}
