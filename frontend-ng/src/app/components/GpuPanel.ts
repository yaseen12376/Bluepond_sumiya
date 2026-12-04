import {
  Component,
  computed,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  Injector,
  input,
  output,
  signal,
  TemplateRef,
  untracked,
  viewChild,
  ViewContainerRef,
} from "@angular/core";
import type { OverlayRef } from "@angular/cdk/overlay";
import { RouterLink } from "@angular/router";
import { injectMutation, injectQuery, QueryClient } from "@tanstack/angular-query";
import { LucideArrowRight, LucideCirclePause, LucideCpu, LucideLayers, LucidePower, LucideShieldCheck, LucideTimer, LucideZap } from "@lucide/angular";
import { Auth } from "../core/auth";
import { presence } from "../core/motion";
import { openAnchored } from "../core/overlay";
import { errText, toast } from "../core/toast";
import { api } from "../lib/api";
import type { GpuGuardT, GpuHolderT, HealthT } from "../lib/types";
import { Button } from "../ui/button";
import { cx } from "../ui/cx";
import { Skeleton } from "../ui/motion";

/* frontend/src/components/GpuPanel.tsx. The GPU guard (backend services/gpu.py) in the UI: the header chip and its
 * short panel, Run anyway, and the full picture (the apps holding memory, what closed, the guard) that Admin › System
 * shows. */

const BUSY_STATES = new Set(["waiting", "override"]);

/** /api/health, shared by the header chip and a claim's job banner. Polls faster while GPU jobs wait for memory. */
export function injectHealth() {
  return injectQuery(() => ({
    queryKey: ["health"],
    queryFn: () => api.get<HealthT>("/api/health"),
    refetchInterval: (q: { state: { data?: HealthT } }) => (BUSY_STATES.has(q.state.data?.guard?.state ?? "") ? 4000 : 15_000),
  }));
}

const mb = (v: number | null | undefined) => (v == null ? "—" : `${Math.round(v).toLocaleString()} MB`);
const clock = (epochS: number) => new Date(epochS * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

/** When waiting jobs run anyway on their own (GPU_WAIT_MAX_S after the wait began), or null when they wait for a click. */
export function runsAnywayAt(g: GpuGuardT | undefined): string | null {
  if (!g || g.state !== "waiting" || !g.since || !g.wait_max_s) return null;
  return clock(g.since + g.wait_max_s);
}

/** "Run anyway (slower)": the waiting GPU jobs of this batch run now, with Ollama's own placement. The host takes no
 * room (display: contents), so `btnClass` goes on the button itself, as React's className did. */
@Component({
  selector: "ui-run-anyway",
  imports: [Button, LucideZap],
  host: { class: "contents" },
  template: `
    @if (auth.can("job.retry")) {
      <button uiButton variant="secondary" size="sm" [loading]="m.isPending()" (click)="m.mutate()" [class]="btnClass() ?? ''">
        @if (!m.isPending()) {<svg lucideZap class="size-3.5" aria-hidden="true"></svg>}
        Run anyway (slower)
      </button>
    }
  `,
})
export class RunAnyway {
  readonly btnClass = input<string>();
  protected readonly auth = inject(Auth);
  private readonly qc = inject(QueryClient);
  protected readonly m = injectMutation(() => ({
    mutationFn: () => api.post<GpuGuardT>("/api/system/gpu/run-anyway"),
    onSuccess: () => {
      void this.qc.invalidateQueries({ queryKey: ["health"] });
      void this.qc.invalidateQueries({ queryKey: ["gpu"] });
      toast("The waiting jobs run now, slower");
    },
    onError: (e: unknown) => toast(errText(e), "error"),
  }));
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

/** GPU memory in use, as a bar (React <GpuMemory>). */
@Component({
  selector: "section[uiGpuMemory]",
  template: `
    <div class="flex items-baseline justify-between gap-2 text-xs">
      <span class="font-medium text-fg-2">GPU memory</span>
      <span class="text-fg-3 tabular">{{ text() }}</span>
    </div>
    <div class="mt-1.5 h-1.5 overflow-hidden rounded-full bg-surface-3" aria-hidden="true">
      <div [class]="bar()" [style.width.%]="usedPct()"></div>
    </div>
  `,
})
export class GpuMemory {
  readonly health = input.required<HealthT>();
  private readonly card = computed(() => this.health().gpu?.card);
  protected readonly usedPct = computed(() => {
    const c = this.card();
    return c && c.total_mb ? Math.min(100, Math.round((c.used_mb / c.total_mb) * 100)) : 0;
  });
  protected readonly text = computed(() => {
    const c = this.card();
    return c ? `${c.used_mb.toLocaleString()} of ${c.total_mb.toLocaleString()} MB in use` : "No reading from the card";
  });
  protected readonly bar = computed(() => cx("h-full rounded-full transition-[width] duration-700", this.usedPct() >= 85 ? "bg-warn" : "bg-accent-solid"));
}

const NOTE = "rounded-lg bg-warn-soft px-3 py-2.5 text-xs text-fg ring-1 ring-warn/25 ring-inset";

/** What the guard is doing right now, when it is anything but ready: paused, waiting for memory (with Run anyway),
 * running slower by override, or at a lower GPU step. `freeHint` says where apps holding memory can be closed. */
@Component({
  selector: "ui-gpu-notices",
  imports: [RunAnyway, LucideCirclePause, LucideTimer, LucideZap, LucideLayers],
  host: { class: "contents" },
  template: `
    @if (health().jobs?.paused) {
      <div [class]="noteCls('paused')" role="status">
        <div class="flex items-center gap-1.5 font-semibold text-warn">
          <svg lucideCirclePause class="size-3.5" aria-hidden="true"></svg>
          AI processing is paused on this server
        </div>
        <p class="mt-1 leading-relaxed">
          Uploads are stored, but no step runs: the server started with its job runner off.
          @if (auth.can("admin.manage")) {
            Set <code class="font-mono text-[11px]">RUN_JOBS=on</code> in <code class="font-mono text-[11px]">backend/.env</code> and restart the
            server; queued steps then run in order.
          } @else {
            An administrator can turn it on.
          }
        </p>
      </div>
    }
    @if (guard()?.state === "waiting") {
      <div [class]="noteCls('waiting')" role="status">
        <div class="flex items-center gap-1.5 font-semibold text-warn">
          <svg lucideTimer class="size-3.5" aria-hidden="true"></svg>
          GPU jobs are waiting for memory
        </div>
        <p class="mt-1 leading-relaxed">
          {{ waitText() }}
        </p>
        <ui-run-anyway btnClass="mt-2" />
      </div>
    }
    @if (guard()?.override && guard()?.state !== "idle") {
      <div class="flex items-start gap-1.5 rounded-lg bg-warn-soft px-3 py-2 text-xs text-fg ring-1 ring-warn/20 ring-inset" [class]="gapAfter('override')">
        <svg lucideZap class="mt-px size-3.5 shrink-0 text-warn" aria-hidden="true"></svg>
        <span>{{ overrideText() }}</span>
      </div>
    }
    @if (guard()?.state === "ok" && guard()?.fallback && !guard()?.override) {
      <div class="flex items-start gap-1.5 text-xs leading-relaxed text-fg-2" [class]="gapAfter('fallback')">
        <svg lucideLayers class="mt-px size-3.5 shrink-0 text-fg-3" aria-hidden="true"></svg>
        <span
          >{{ guard()?.model }} runs at a lower GPU step: still all on the GPU, a few seconds slower per call. Freeing memory gives it the full step
          from the next batch.</span
        >
      </div>
    }
  `,
})
export class GpuNotices {
  readonly health = input.required<HealthT>();
  readonly guard = input<GpuGuardT | undefined>();
  readonly freeHint = input("");
  /** React renders the notices as a Fragment, so each one is a child of the caller's space-y list. Here they share a
   *  display: contents host: styles.css hands them the list's gap while the host is not the list's last child, but when
   *  it is (the AI chip's popover without its footnote), every notice but the last still needs the gap. `gap` is that
   *  list's margin class, e.g. "mb-3.5" in a space-y-3.5 list. */
  readonly gap = input("");
  protected readonly auth = inject(Auth);
  /** The notices showing, in their order on the page. */
  private readonly shown = computed(() => {
    const g = this.guard();
    return [
      this.health().jobs?.paused ? "paused" : "",
      g?.state === "waiting" ? "waiting" : "",
      g?.override && g.state !== "idle" ? "override" : "",
      g?.state === "ok" && g.fallback && !g.override ? "fallback" : "",
    ].filter(Boolean);
  });
  protected gapAfter(key: string) {
    const s = this.shown();
    return s.indexOf(key) < s.length - 1 ? this.gap() : "";
  }
  protected noteCls(key: string) {
    return cx(NOTE, this.gapAfter(key));
  }
  protected readonly waitText = computed(() => {
    const g = this.guard();
    if (!g) return "";
    const at = runsAnywayAt(g);
    return `${mb(g.free_mb)} free, ${mb(g.need_mb)} needed to keep ${g.model ?? "the model"} on the GPU. ${this.freeHint()}${at ? ` They run anyway at ${at}.` : ""}`;
  });
  protected readonly overrideText = computed(() => {
    const g = this.guard();
    if (!g) return "";
    const why = g.override_why === "timeout" ? " (the wait limit passed)" : g.override_by ? ` (${g.override_by})` : "";
    return `Running without waiting, slower${why}. Jobs wait for memory again from the next batch.`;
  });
}

/** The guard's own setting, in one line (React <GuardNote>). */
@Component({
  selector: "p[uiGuardNote]",
  imports: [LucideShieldCheck],
  host: { class: "flex items-start gap-2 text-[11.5px] leading-relaxed text-fg-3" },
  template: `
    <svg lucideShieldCheck [class]="guard()?.enabled === false ? 'mt-px size-3.5 shrink-0 text-fg-3' : 'mt-px size-3.5 shrink-0 text-ok'" aria-hidden="true"></svg>
    @if (guard()?.enabled === false) {
      <span>GPU guard off (GPU_GUARD=off): jobs never wait for memory.</span>
    } @else if (guard()?.auto_close) {
      <span
        >GPU guard on. Only listed launchers and overlays close on their own, when a job needs their memory; Windows, editors, terminals and this
        app never do.</span
      >
    } @else {
      <span>GPU guard on. On this server it closes no app on its own: it lists them, and jobs wait.</span>
    }
  `,
})
export class GuardNote {
  readonly guard = input<GpuGuardT | undefined>();
}

/** Header chip with the local AI's status. A click opens a short panel: memory, and what to do while jobs wait. */
@Component({
  selector: "ui-gpu-chip",
  imports: [RouterLink, GpuMemory, GpuNotices, LucideCpu, LucideCirclePause, LucideArrowRight],
  host: { class: "contents" },
  template: `
    @if (h.data(); as health) {
      <div #wrap class="relative hidden sm:block">
        <button #btn type="button" aria-haspopup="dialog" [attr.aria-expanded]="open()" (click)="open.set(!open())" [attr.title]="chipTitle()" [class]="chipCls()">
          @if (status()?.tone === "off") {
            <svg lucideCpu class="size-3.5" aria-hidden="true"></svg>
          } @else if (status()?.tone === "paused") {
            <svg lucideCirclePause class="size-3.5" aria-hidden="true"></svg>
          } @else {
            <span [class]="dotCls()"></span>
          }
          <!-- tablets: the icon or dot alone (the title says the rest), so the header keeps room for the claim number -->
          <span class="max-lg:sr-only">{{ status()?.label }}</span>
        </button>
      </div>
    }
    <ng-template #panel>
      @if (h.data(); as health) {
        <div
          role="dialog"
          [attr.aria-labelledby]="titleId"
          [attr.data-state]="p.state()"
          class="ov-popover z-[75] w-[340px] rounded-xl bg-surface text-left shadow-[var(--shadow-pop)]"
        >
          <div class="flex items-center gap-2 border-b border-line px-4 py-3">
            <svg lucideCpu class="size-4 text-fg-3" aria-hidden="true"></svg>
            <h2 [id]="titleId" class="text-sm font-semibold text-fg">Local AI</h2>
            <span class="ml-auto text-[12px] text-fg-3">{{ status()?.label }}</span>
          </div>
          <div class="space-y-3.5 px-4 py-3.5">
            <section uiGpuMemory [health]="health"></section>
            <ui-gpu-notices
              gap="mb-3.5"
              [health]="health"
              [guard]="health.guard"
              [freeHint]="
                auth.can('admin.manage')
                  ? 'Close an app in Admin › System, or run now with part of the model on the CPU.'
                  : 'Run now with part of the model on the CPU, or wait.'
              "
            />
            @if (status()?.title && status()?.tone !== "wait" && status()?.tone !== "paused") {
              <p class="text-[11.5px] leading-relaxed text-fg-3" [attr.title]="status()?.detail ?? null">{{ status()?.title }}</p>
            }
          </div>
          @if (auth.can("admin.manage")) {
            <a
              routerLink="/admin"
              [queryParams]="{ tab: 'system' }"
              (click)="open.set(false)"
              class="group flex items-center gap-1.5 rounded-b-xl border-t border-line bg-surface-2 px-4 py-2.5 text-[12.5px] font-medium text-fg-2 hover:text-fg focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent"
            >
              Apps using GPU memory, models and the guard
              <svg lucideArrowRight class="ml-auto size-3.5 transition-transform duration-200 group-hover:translate-x-0.5" aria-hidden="true"></svg>
            </a>
          }
        </div>
      }
    </ng-template>
  `,
})
export class GpuChip {
  protected readonly h = injectHealth();
  protected readonly auth = inject(Auth);
  protected readonly open = signal(false);
  protected readonly p = presence(() => this.open(), 150);
  protected readonly titleId = `gpu${Math.random().toString(36).slice(2, 8)}`;
  protected readonly status = computed(() => {
    const d = this.h.data();
    return d ? aiStatus(d) : null;
  });
  protected readonly chipTitle = computed(() => {
    const c = this.status();
    return c ? (c.detail ? `${c.title}\n${c.detail}` : (c.title ?? null)) : null;
  });
  protected readonly chipCls = computed(() =>
    cx(
      "press inline-flex h-8 shrink-0 items-center gap-2 whitespace-nowrap rounded-lg px-2.5 text-[12.5px] font-medium ring-1 ring-inset transition-[background-color,box-shadow,color] max-lg:px-2",
      "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
      CHIP[this.status()?.tone ?? "ready"],
    ),
  );
  protected readonly dotCls = computed(() => cx("live-dot", DOT[this.status()?.tone ?? "ready"]));
  private readonly wrap = viewChild<ElementRef<HTMLElement>>("wrap");
  private readonly btn = viewChild<ElementRef<HTMLButtonElement>>("btn");
  private readonly panel = viewChild.required<TemplateRef<unknown>>("panel");

  constructor() {
    const injector = inject(Injector);
    const vcr = inject(ViewContainerRef);
    let ref: OverlayRef | null = null;
    effect(() => {
      const on = this.p.mounted();
      const anchor = this.btn()?.nativeElement;
      untracked(() => {
        if (on && anchor && !ref) ref = openAnchored(injector, vcr, this.panel(), anchor, { align: "end", gap: 8, z: 75 });
        else if (!on && ref) {
          ref.dispose();
          ref = null;
        }
      });
    });
    effect((onCleanup) => {
      if (!this.open()) return;
      const down = (e: PointerEvent) => {
        const t = e.target as Node;
        if (!this.wrap()?.nativeElement.contains(t) && !ref?.overlayElement.contains(t)) this.open.set(false);
      };
      const key = (e: KeyboardEvent) => {
        if (e.key === "Escape") this.open.set(false);
      };
      window.addEventListener("pointerdown", down);
      window.addEventListener("keydown", key);
      onCleanup(() => {
        window.removeEventListener("pointerdown", down);
        window.removeEventListener("keydown", key);
      });
    });
    inject(DestroyRef).onDestroy(() => ref?.dispose());

    // One toast per app the GPU guard closed on its own (seen once; closes from before this page loaded stay quiet).
    let seen: Set<number> | null = null;
    effect(() => {
      const closed = this.h.data()?.guard?.closed;
      if (!closed) return;
      if (seen === null) {
        seen = new Set(closed.map((c) => c.id));
        return;
      }
      for (const c of closed) {
        if (seen.has(c.id)) continue;
        seen.add(c.id);
        if (!c.auto) continue;
        const name = c.name ?? "An app";
        if (c.how === "failed") toast(`${name} held GPU memory and did not close; the jobs keep waiting`, "error");
        else toast(`${name} was closed to free ${c.mb != null ? mb(c.mb) : "GPU memory"} for the local AI`, "info");
      }
    });
  }
}

/** One app holding GPU memory (React HolderRow). */
@Component({
  selector: "li[uiHolderRow]",
  imports: [Button],
  host: { class: "py-2" },
  template: `
    <div class="flex items-center gap-2 text-[13px]">
      <span class="min-w-0 flex-1 truncate font-medium text-fg" [attr.title]="x().name + ' (process ' + x().pid + ')'">{{ x().name }}</span>
      <span class="text-xs text-fg-3 tabular">{{ mb(x().mb) }}</span>
      @if (label()) {<span class="chip whitespace-nowrap">{{ label() }}</span>}
      @if (admin() && x().kind !== "protected" && !asking()) {
        <button uiButton size="sm" variant="danger" (click)="ask.emit()" class="!h-7">Close</button>
      }
    </div>
    @if (asking()) {
      <div class="anim-pop mt-1.5 flex flex-wrap items-center gap-2 rounded-lg bg-danger-soft px-3 py-2 text-xs text-fg ring-1 ring-danger/20 ring-inset">
        <span class="min-w-0 flex-1">Close {{ x().name }}? Unsaved work in it may be lost.</span>
        <button uiButton size="sm" variant="danger" [loading]="busy()" (click)="closeApp.emit()" class="!h-7">Close app</button>
        <button uiButton size="sm" variant="ghost" (click)="cancel.emit()" class="!h-7">Cancel</button>
      </div>
    }
  `,
})
export class HolderRow {
  readonly x = input.required<GpuHolderT>();
  readonly admin = input(false);
  readonly asking = input(false);
  readonly busy = input(false);
  readonly ask = output<void>();
  readonly cancel = output<void>();
  readonly closeApp = output<void>();
  protected readonly mb = mb;
  protected readonly label = computed(() => {
    const x = this.x();
    return x.kind === "protected" ? (x.name.toLowerCase().startsWith("ollama") ? "Local models" : "Never closed") : x.kind === "auto" ? "Closes on its own" : null;
  });
}

/** Admin › System: the GPU guard in full. Memory, the apps holding it (an administrator may close one, after a confirm),
 * what closed recently, and the guard's setting. Live while shown. */
@Component({
  selector: "ui-gpu-details",
  imports: [GpuMemory, GpuNotices, GuardNote, HolderRow, Skeleton, LucidePower],
  host: { class: "block space-y-5" },
  template: `
    <section uiGpuMemory [health]="health()"></section>
    <ui-gpu-notices [health]="health()" [guard]="g()" freeHint="Close an app below, or run now with part of the model on the CPU." />
    <section [attr.aria-busy]="detail.isPending()">
      <h3 class="mb-1.5 text-[11px] font-semibold tracking-[0.06em] text-fg-3 uppercase">Apps using GPU memory</h3>
      @if (detail.isPending()) {
        <div class="space-y-2 py-1">
          <div uiSkeleton class="h-3.5 w-3/4"></div>
          <div uiSkeleton class="h-3.5 w-1/2"></div>
        </div>
      } @else if (detail.isError()) {
        <p class="py-1 text-xs text-fg-3">Could not read the per-app numbers: {{ errText(detail.error()) }}</p>
      } @else if (holders().length) {
        <ul class="divide-y divide-line">
          @for (x of holders(); track x.pid) {
            <li
              uiHolderRow
              [x]="x"
              [admin]="auth.can('admin.manage')"
              [asking]="asking() === x.pid"
              [busy]="close.isPending() && close.variables()?.pid === x.pid"
              (ask)="asking.set(x.pid)"
              (cancel)="asking.set(null)"
              (closeApp)="close.mutate(x)"
            ></li>
          }
        </ul>
      } @else {
        <p class="py-1 text-xs text-fg-3">No other app holds GPU memory.</p>
      }
    </section>
    @if (closed().length > 0) {
      <section>
        <h3 class="mb-1.5 text-[11px] font-semibold tracking-[0.06em] text-fg-3 uppercase">Closed recently</h3>
        <ul class="space-y-1 text-xs text-fg-2">
          @for (c of closed(); track c.id) {
            <li class="flex items-center gap-2">
              <svg lucidePower class="size-3 shrink-0 text-fg-3" aria-hidden="true"></svg>
              <span class="truncate font-medium text-fg">{{ c.name }}</span>
              <span class="text-fg-3 tabular">{{ mb(c.mb) }}</span>
              <span class="ml-auto shrink-0 text-fg-3"
                >{{ c.how === "failed" ? "did not exit" : c.auto ? "automatically" : (c.by ?? "by hand") }} · {{ clock(c.at) }}</span
              >
            </li>
          }
        </ul>
      </section>
    }
    <p uiGuardNote [guard]="g()"></p>
  `,
})
export class GpuDetails {
  readonly health = input.required<HealthT>();
  protected readonly auth = inject(Auth);
  private readonly qc = inject(QueryClient);
  protected readonly asking = signal<number | null>(null);
  protected readonly mb = mb;
  protected readonly clock = clock;
  protected readonly errText = errText;
  protected readonly detail = injectQuery(() => ({ queryKey: ["gpu"], queryFn: () => api.get<GpuGuardT>("/api/system/gpu"), refetchInterval: 8000 }));
  protected readonly close = injectMutation(() => ({
    mutationFn: (x: GpuHolderT) => api.post<{ name: string; how: string; status: GpuGuardT }>("/api/system/gpu/close", { pid: x.pid, name: x.name }),
    onSuccess: (r: { name: string; how: string; status: GpuGuardT }) => {
      this.qc.setQueryData(["gpu"], r.status);
      void this.qc.invalidateQueries({ queryKey: ["health"] });
      this.asking.set(null);
      toast(r.how === "terminated" ? `${r.name} did not close when asked, so it was ended` : `${r.name} closed`);
    },
    onError: (e: unknown) => toast(errText(e), "error"),
  }));
  protected readonly g = computed(() => this.detail.data() ?? this.health().guard);
  protected readonly holders = computed(() => this.detail.data()?.holders ?? []);
  protected readonly closed = computed(() => (this.g()?.closed ?? []).slice(-4).reverse());
}
