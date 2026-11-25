import { useEffect, useRef } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CirclePause, Cpu, Gauge, Timer } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import { useDocs } from "../hooks";
import type { EtaT, JobT } from "../types";
import { elapsed, dateTime } from "../format";
import { RunAnyway, runsAnywayAt, useHealth } from "./GpuPanel";
import { Empty, Pill, Spinner } from "./ui";

export const JOB_LABEL: Record<string, string> = {
  ingest: "Reading pages",
  classify: "Classifying document",
  extract: "Extracting fields",
  photo: "Analyzing photo",
  second_opinion: "Second-opinion check",
  crosscheck: "Running rule checks",
};

export const isActive = (j: JobT) => j.status === "queued" || j.status === "running";

/** Live job list. `watch` (one caller per claim) refreshes claim data whenever a job finishes. */
export function useJobs(claimId: string, watch = false) {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["jobs", claimId],
    queryFn: () => api.get<JobT[]>(`/api/claims/${claimId}/jobs`),
    refetchInterval: (query) => (query.state.data?.some(isActive) ? 1500 : 10_000),
  });
  const finished = q.data ? q.data.filter((j) => !isActive(j)).length : -1;
  const prev = useRef(finished);
  useEffect(() => {
    if (!watch) return;
    if (prev.current !== -1 && finished !== prev.current) {
      void qc.invalidateQueries({ queryKey: ["claim", claimId] });
      void qc.invalidateQueries({ queryKey: ["doc"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    }
    prev.current = finished;
  }, [finished, watch, claimId, qc]);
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

/** The job runner is off on this server (RUN_JOBS=off): the claim's steps stay queued until it is turned on, so the
 *  banner says so instead of showing work in progress. */
function PausedBanner({ steps, work, admin }: { steps: number; work: string | null; admin: boolean }) {
  return (
    <div
      className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl bg-amber-50 px-4 py-2.5 text-sm text-amber-950 ring-1 ring-amber-200"
      role="status"
    >
      <CirclePause className="size-4 shrink-0 text-amber-600" aria-hidden />
      <span className="font-semibold">AI processing is paused</span>
      <span className="min-w-0 text-amber-900">This server's job runner is off, so these steps don't start</span>
      <span className="ml-auto text-xs text-amber-800 tabular">
        {steps} step{steps === 1 ? "" : "s"} queued{work && ` · ${work}`}
      </span>
      <span className="w-full text-xs text-amber-800">
        {admin ? (
          <>
            To run them, set <code className="font-mono text-[11px]">RUN_JOBS=on</code> in{" "}
            <code className="font-mono text-[11px]">backend/.env</code> and restart the server. Queued steps then run in order.
          </>
        ) : (
          "An administrator can turn processing on; queued steps then run in order."
        )}
      </span>
    </div>
  );
}

export function JobsBanner({ claimId }: { claimId: string }) {
  const jobs = useJobs(claimId);
  const docs = useDocs(claimId);
  const health = useHealth();
  const { can } = useAuth();
  const active = (jobs.data ?? []).filter(isActive);
  const running = active.find((j) => j.status === "running");
  // a step that runs wins over the flag: the runner may have just started (health polls every 15 s)
  const paused = !running && health.data?.jobs?.paused === true;
  const eta = useQuery({
    queryKey: ["eta", claimId],
    queryFn: () => api.get<EtaT>(`/api/claims/${claimId}/eta`),
    enabled: active.length > 0,
    refetchInterval: paused ? 30_000 : 5000,
  });
  const left = etaText(eta.data, paused);
  if (!active.length) return null;
  if (paused) return <PausedBanner steps={active.length} work={left} admin={can("admin.manage")} />;
  const name = (id: string | null) => (id ? docs.data?.find((d) => d.id === id)?.filename ?? "" : "");
  const gpu = health.data?.gpu;
  const guard = health.data?.guard;
  const waiting = guard?.state === "waiting";
  const at = runsAnywayAt(guard);
  const progress = running ? progressOf(running) : null;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl bg-brand-50 px-4 py-2.5 text-sm text-brand-900 ring-1 ring-brand-100">
      <Spinner />
      <span className="font-semibold">Local AI is working</span>
      {running ? (
        <span className="min-w-0">
          {JOB_LABEL[running.kind] ?? running.kind}
          {running.document_id ? `: ${name(running.document_id)}` : ""}
          {running.model ? ` (${running.model})` : ""} · {elapsed(running.started_at)}
          {progress && <span className="text-brand-700"> · {progress}</span>}
        </span>
      ) : (
        <span>{waitingFor(active, health.data?.jobs?.lanes)}</span>
      )}
      <span className="ml-auto text-xs text-brand-700">
        {left && (
          <span
            key={left}
            className="anim-fade mr-1 inline-flex items-center gap-1 font-semibold text-brand-800"
            title={eta.data ? `Measured on finished steps: ${Object.entries(eta.data.rates).map(([k, v]) => `${JOB_LABEL[k] ?? k} ${v} s`).join(", ")} (per page for reading, extraction and photos)` : undefined}
          >
            <Timer className="size-3.5" aria-hidden />
            {left} ·
          </span>
        )}
        {active.length} step{active.length === 1 ? "" : "s"} left · screens update as each finishes
      </span>
      {waiting ? (
        <span className="flex w-full flex-wrap items-center gap-x-2 gap-y-1.5 text-xs text-amber-900" role="status">
          <Timer className="size-3.5 shrink-0" aria-hidden />
          <span className="min-w-0 flex-1">
            The model needs more GPU memory than is free, so jobs wait rather than run partly on the CPU. Close an app that
            uses the GPU (the Local AI chip at the top lists them), or run now, slower.{at && ` They run anyway at ${at}.`}
          </span>
          <RunAnyway />
        </span>
      ) : (
        gpu?.degraded &&
        gpu.hint && (
          <span className="flex w-full items-start gap-1.5 text-xs text-amber-800" role="status">
            <Gauge className="mt-px size-3.5 shrink-0" aria-hidden />
            {gpu.hint}
          </span>
        )
      )}
    </div>
  );
}

/** Rule passes run after every decision. Back-to-back finished passes fold into the latest one, so a review session
 *  does not push the model steps out of a short list. */
function foldRulePasses(jobs: JobT[]): { job: JobT; runs: number }[] {
  const rows: { job: JobT; runs: number }[] = [];
  for (const j of jobs) {
    const last = rows[rows.length - 1];
    const fold = last && j.kind === "crosscheck" && last.job.kind === "crosscheck" && j.status === last.job.status && !isActive(j);
    if (fold) last.runs += 1;
    else rows.push({ job: j, runs: 1 });
  }
  return rows;
}

export function JobsList({ claimId, limit = 12 }: { claimId: string; limit?: number }) {
  const jobs = useJobs(claimId);
  const docs = useDocs(claimId);
  const list = foldRulePasses((jobs.data ?? []).slice().sort((a, b) => b.id - a.id)).slice(0, limit);
  if (!list.length) return <Empty icon={<Cpu className="size-8" />} title="No AI processing yet" />;
  const name = (id: string | null) => (id ? docs.data?.find((d) => d.id === id)?.filename ?? id : "Whole claim");
  return (
    <div className="overflow-x-auto">
      <table className="tbl">
        <thead>
          <tr>
            <th>Step</th>
            <th>Document</th>
            <th>Model</th>
            <th>Status</th>
            <th className="text-right">Time</th>
          </tr>
        </thead>
        <tbody>
          {list.map(({ job: j, runs }) => (
            <tr key={j.id}>
              <td className="font-medium text-slate-800">
                {JOB_LABEL[j.kind] ?? j.kind}
                {runs > 1 && <span className="ml-1.5 text-xs font-normal text-slate-400 tabular">{runs} runs</span>}
              </td>
              <td className="max-w-[220px] truncate text-slate-600" title={name(j.document_id)}>
                {name(j.document_id)}
              </td>
              <td className="text-xs text-slate-500">{j.model ?? "—"}</td>
              <td>
                <Pill status={j.status === "done" ? "completed" : j.status} />
                {j.attempts > 1 && <span className="ml-1 text-xs text-slate-400">try {j.attempts}</span>}
                {j.message && j.status !== "done" && <div className="mt-0.5 max-w-[260px] text-xs text-slate-500">{j.message}</div>}
              </td>
              <td className="text-right text-xs whitespace-nowrap text-slate-500 tabular">
                {j.started_at ? elapsed(j.started_at, j.finished_at) : dateTime(j.created_at)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
