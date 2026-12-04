import { Component, computed, effect, inject, input, signal, untracked } from "@angular/core";
import { injectQuery, QueryClient } from "@tanstack/angular-query";
import { LucideChevronDown, LucideCirclePause, LucideCpu, LucideGauge, LucideLoaderCircle, LucideTimer } from "@lucide/angular";
import { Auth } from "../core/auth";
import { injectDocs } from "../hooks";
import { api } from "../lib/api";
import { dateTime, elapsed } from "../lib/format";
import type { EtaT, JobT } from "../lib/types";
import { cx } from "../ui/cx";
import { Pill } from "../ui/pill";
import { Empty } from "../ui/states";
import { Slot } from "../ui/slot";
import { injectHealth, RunAnyway, runsAnywayAt } from "./GpuPanel";

/* frontend/src/components/jobs.tsx */

export const JOB_LABEL: Record<string, string> = {
  ingest: "Reading pages",
  classify: "Classifying document",
  extract: "Extracting fields",
  photo: "Analyzing photo",
  second_opinion: "Second-opinion check",
  crosscheck: "Running rule checks",
};

export const isActive = (j: JobT) => j.status === "queued" || j.status === "running";

/** Live job list (React useJobs). `watch` (one caller per claim, ClaimLayout) refreshes claim data whenever a job
 * finishes. Call it in a field initializer. */
export function injectJobs(claimId: () => string, watch = false) {
  const qc = inject(QueryClient);
  const q = injectQuery(() => {
    const id = claimId();
    return {
      queryKey: ["jobs", id],
      queryFn: () => api.get<JobT[]>(`/api/claims/${id}/jobs`),
      refetchInterval: (query: { state: { data?: JobT[] } }) => (query.state.data?.some(isActive) ? 1500 : 10_000),
    };
  });
  if (watch) {
    let prev = -1;
    effect(() => {
      const data = q.data();
      const finished = data ? data.filter((j) => !isActive(j)).length : -1;
      const id = untracked(claimId);
      if (prev !== -1 && finished !== prev) {
        void qc.invalidateQueries({ queryKey: ["claim", id] });
        void qc.invalidateQueries({ queryKey: ["doc"] });
        void qc.invalidateQueries({ queryKey: ["dashboard"] });
      }
      prev = finished;
    });
  }
  return q;
}

/** A job's own progress line ("Reading p. 3-8 (2/5 model calls)"), when it has one beyond the generic "Running". */
const progressOf = (j: JobT) => (j.message && !["Running", "Queued", "Done"].includes(j.message) ? j.message : null);

/** "about 12 min left", from the server's measured seconds per page (null while no step of a kind has finished yet).
 *  `paused` (the job runner is off): nothing counts down, so it reads "about 12 min of work". */
export function etaText(e: EtaT | undefined, paused = false): string | null {
  if (!e || !e.steps || (e.seconds <= 0 && e.unknown)) return null;
  const s = e.seconds;
  const tail = paused ? "of work" : "left";
  if (s < 60) return `under a minute ${tail}`;
  const min = Math.round(s / 60);
  if (min < 90) return `about ${min} min ${tail}`;
  const r = Math.round(min / 5) * 5; // rounded before the split, so 119 min reads "2 h", not "1 h 60 min"
  const h = Math.floor(r / 60);
  const m = r - h * 60;
  return `about ${h} h${m ? ` ${m} min` : ""} ${tail}`;
}

/** Why none of the claim's steps is running while the job runner is on: a lane its queued steps need is busy (the gpu
 *  lane holds one model call at a time; the cpu lane reads pages and runs rules), or the runner is about to pick one
 *  up (it looks every 2 s). Reading pages never waits for the GPU. */
function waitingFor(queued: JobT[], lanes: Record<string, number | null> | undefined): string {
  const needs = new Set(queued.map((j) => j.lane));
  if (needs.has("gpu") && lanes?.gpu != null) return "Waiting for the GPU";
  if (needs.has("cpu") && lanes?.cpu != null) return "Waiting for the step ahead to finish";
  return "Starting the next step";
}

/**
 * The claim's live AI work as one slim line: what runs now, the time left and the steps left. "Details" opens the rest
 * in place: the model and its progress, how the time left was measured, and what to do when processing is paused or
 * the GPU is short of memory. Nothing shows while no step is queued. <ui-jobs-banner [claimId]="c.id" />
 */
@Component({
  selector: "ui-jobs-banner",
  imports: [RunAnyway, LucideChevronDown, LucideCirclePause, LucideGauge, LucideLoaderCircle, LucideTimer],
  host: { class: "contents" },
  template: `
    @if (active().length) {
      <div role="status" [class]="rootCls()">
        <div class="flex min-h-10 flex-wrap items-center gap-x-2.5 gap-y-1 px-3.5 py-1.5">
          @if (paused()) {
            <svg lucideCirclePause class="size-4 shrink-0 text-warn" aria-hidden="true"></svg>
          } @else if (waiting()) {
            <svg lucideTimer class="size-4 shrink-0 text-warn" aria-hidden="true"></svg>
          } @else {
            <svg lucideLoaderCircle class="size-4 animate-spin text-accent size-3.5 shrink-0"></svg>
          }
          <span class="shrink-0 font-medium text-fg">{{ head() }}</span>
          <span class="min-w-0 flex-1 basis-40 truncate text-fg-2">{{ what() }}</span>
          <!-- keyed by the time left, so a new estimate fades in (React key={left}) -->
          @for (k of [left() ?? ""]; track k) {
            <span class="anim-fade shrink-0 text-[12.5px] text-fg-3 tabular"
              >{{ left() ? left() + " · " : "" }}{{ active().length }} step{{ active().length === 1 ? "" : "s" }} {{ paused() ? "queued" : "left" }}</span
            >
          }
          @if (waiting()) {<ui-run-anyway />}
          <button
            type="button"
            [attr.aria-expanded]="open()"
            (click)="open.set(!open())"
            class="inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-1 text-[12.5px] font-medium text-fg-2 hover:bg-surface/70 hover:text-fg focus-visible:outline-2 focus-visible:outline-accent"
          >
            Details
            <svg lucideChevronDown [class]="open() ? 'size-3.5 transition-transform duration-200 rotate-180' : 'size-3.5 transition-transform duration-200'" aria-hidden="true"></svg>
          </button>
        </div>
        <div class="disclosure" [attr.data-open]="open()" [attr.inert]="open() ? null : ''">
          <div class="disclosure-inner">
            <div class="space-y-1.5 border-t border-line px-3.5 py-2.5 text-[12.5px] leading-relaxed text-fg-2">
              @if (running(); as r) {
                <p>{{ label(r.kind) }} has run for {{ elapsed(r.started_at) }}{{ r.model ? " on " + r.model : "" }}{{ progress() ? ": " + progress() : "" }}.</p>
              }
              @if (rates().length > 0) {
                <p>Time left is measured on finished steps: {{ ratesText() }} (per page for reading, extraction and photos).</p>
              }
              @if (paused()) {
                @if (auth.can("admin.manage")) {
                  <p>
                    To run them, set <code class="font-mono text-[11.5px]">RUN_JOBS=on</code> in
                    <code class="font-mono text-[11.5px]">backend/.env</code> and restart the server. Queued steps then run in order.
                  </p>
                } @else {
                  <p>An administrator can turn processing on; queued steps then run in order.</p>
                }
              }
              @if (waiting()) {
                <p>
                  The model needs more GPU memory than is free, so jobs wait rather than run partly on the CPU. Close an app that uses the GPU
                  (the AI status chip at the top lists them), or run now, slower.{{ at() ? " They run anyway at " + at() + "." : "" }}
                </p>
              }
              @if (!waiting() && gpu()?.degraded && gpu()?.hint) {
                <p class="flex items-start gap-1.5 text-warn">
                  <svg lucideGauge class="mt-0.5 size-3.5 shrink-0" aria-hidden="true"></svg>
                  {{ gpu()?.hint }}
                </p>
              }
              <p class="text-fg-3">Screens update as each step finishes.</p>
            </div>
          </div>
        </div>
      </div>
    }
  `,
})
export class JobsBanner {
  readonly claimId = input.required<string>();
  protected readonly auth = inject(Auth);
  private readonly jobs = injectJobs(() => this.claimId());
  private readonly docs = injectDocs(() => this.claimId());
  private readonly health = injectHealth();
  protected readonly open = signal(false);
  protected readonly elapsed = elapsed;
  protected readonly active = computed(() => (this.jobs.data() ?? []).filter(isActive));
  protected readonly running = computed(() => this.active().find((j) => j.status === "running"));
  // a step that runs wins over the flag: the runner may have just started (health polls every 15 s)
  protected readonly paused = computed(() => !this.running() && this.health.data()?.jobs?.paused === true);
  private readonly eta = injectQuery(() => {
    const id = this.claimId();
    return {
      queryKey: ["eta", id],
      queryFn: () => api.get<EtaT>(`/api/claims/${id}/eta`),
      enabled: this.active().length > 0,
      refetchInterval: this.paused() ? 30_000 : 5000,
    };
  });
  protected readonly left = computed(() => etaText(this.eta.data(), this.paused()));
  protected readonly gpu = computed(() => this.health.data()?.gpu);
  private readonly guard = computed(() => this.health.data()?.guard);
  protected readonly waiting = computed(() => !this.paused() && this.guard()?.state === "waiting");
  protected readonly at = computed(() => runsAnywayAt(this.guard()));
  protected readonly progress = computed(() => {
    const r = this.running();
    return r ? progressOf(r) : null;
  });
  protected readonly rates = computed(() => {
    const e = this.eta.data();
    return e ? Object.entries(e.rates) : [];
  });
  protected readonly ratesText = computed(() =>
    this.rates()
      .map(([k, v]) => `${JOB_LABEL[k] ?? k} ${v} s`)
      .join(", "),
  );
  protected readonly head = computed(() => (this.paused() ? "AI processing is paused" : this.waiting() ? "Waiting for GPU memory" : "Local AI is working"));
  protected readonly what = computed(() => {
    const r = this.running();
    if (this.paused()) return "This server's job runner is off";
    if (r) return `${JOB_LABEL[r.kind] ?? r.kind}${r.document_id ? `: ${this.name(r.document_id)}` : ""}`;
    return waitingFor(this.active(), this.health.data()?.jobs?.lanes);
  });
  protected readonly rootCls = computed(() =>
    cx("anim-fade rounded-xl text-[13px] ring-1 ring-inset", this.paused() || this.waiting() ? "bg-warn-soft ring-warn/20" : "bg-accent-soft ring-accent/15"),
  );
  protected label(kind: string) {
    return JOB_LABEL[kind] ?? kind;
  }
  private name(id: string | null) {
    return id ? (this.docs.data()?.find((d) => d.id === id)?.filename ?? "") : "";
  }
}

/** Rule passes run after every decision. Back-to-back finished passes fold into the latest one, so a review session
 *  does not push the model steps out of a short list. */
export function foldRulePasses(jobs: JobT[]): { job: JobT; runs: number }[] {
  const rows: { job: JobT; runs: number }[] = [];
  for (const j of jobs) {
    const last = rows[rows.length - 1];
    const fold = last && j.kind === "crosscheck" && last.job.kind === "crosscheck" && j.status === last.job.status && !isActive(j);
    if (fold) last.runs += 1;
    else rows.push({ job: j, runs: 1 });
  }
  return rows;
}

/** The claim's recent AI steps as a table. <ui-jobs-list [claimId]="c.id" [limit]="8" /> */
@Component({
  selector: "ui-jobs-list",
  imports: [Empty, Pill, Slot, LucideCpu],
  host: { class: "contents" },
  template: `
    @if (!list().length) {
      <ui-empty title="No AI processing yet"><svg slot="icon" lucideCpu class="size-8"></svg></ui-empty>
    } @else {
      <div class="overflow-x-auto">
        <table class="tbl">
          <thead>
            <tr>
              <th>Step</th>
              <th>Document</th>
              <th>Model</th>
              <th>Status</th>
              <th class="text-right">Time</th>
            </tr>
          </thead>
          <tbody>
            @for (row of list(); track row.job.id) {
              @let j = row.job;
              <tr>
                <td class="font-medium text-fg">
                  {{ label(j.kind) }}@if (row.runs > 1) {<span class="ml-1.5 text-xs font-normal text-fg-3 tabular">{{ row.runs }} runs</span>}
                </td>
                <td class="max-w-[220px] truncate text-fg-2" [title]="name(j.document_id)">{{ name(j.document_id) }}</td>
                <td class="text-xs text-fg-3">{{ j.model ?? "—" }}</td>
                <td>
                  <span uiPill [status]="j.status === 'done' ? 'completed' : j.status"></span>
                  @if (j.attempts > 1) {<span class="ml-1 text-xs text-fg-3">try {{ j.attempts }}</span>}
                  @if (j.message && j.status !== "done") {<div class="mt-0.5 max-w-[260px] text-xs text-fg-3">{{ j.message }}</div>}
                </td>
                <td class="text-right text-xs whitespace-nowrap text-fg-3 tabular">{{ j.started_at ? elapsed(j.started_at, j.finished_at) : dateTime(j.created_at) }}</td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    }
  `,
})
export class JobsList {
  readonly claimId = input.required<string>();
  readonly limit = input(12);
  private readonly jobs = injectJobs(() => this.claimId());
  private readonly docs = injectDocs(() => this.claimId());
  protected readonly elapsed = elapsed;
  protected readonly dateTime = dateTime;
  protected readonly list = computed(() =>
    foldRulePasses((this.jobs.data() ?? []).slice().sort((a, b) => b.id - a.id)).slice(0, this.limit()),
  );
  protected label(kind: string) {
    return JOB_LABEL[kind] ?? kind;
  }
  protected name(id: string | null) {
    return id ? (this.docs.data()?.find((d) => d.id === id)?.filename ?? id) : "Whole claim";
  }
}
