import { Component, computed, input } from "@angular/core";
import { RouterLink } from "@angular/router";
import { LucideCheck } from "@lucide/angular";
import { injectPath } from "../core/router";
import { titleCase } from "../lib/format";
import { stageRoute, stageShort } from "../lib/stages";
import type { ClaimDetail, StageT } from "../lib/types";
import { cx } from "../ui/cx";

/* frontend/src/components/StageTracker.tsx */

const DONE = new Set(["completed", "waived"]);

const SHORT: Record<string, string> = {
  not_started: "Not started",
  queued: "Queued",
  in_progress: "In progress",
  needs_review: "Needs review",
  blocked: "Blocked",
  completed: "Done",
  failed: "Failed",
  waived: "Waived",
};

/** Gate stages (settlement) report "blocked" while earlier stages are open: that is a wait, not a fault. */
export const isWaiting = (s: Pick<StageT, "status" | "note">) => s.status === "blocked" && (s.note ?? "").startsWith("Waiting for");

/** Status word for a stage, with gate waits shown calmly instead of as errors. */
export const stageWord = (s: StageT) => (isWaiting(s) ? "Waiting" : (SHORT[s.status] ?? titleCase(s.status)));

function look(s: StageT): { bar: string; live?: boolean } {
  if (s.status === "completed") return { bar: "bg-ok" };
  if (s.status === "waived") return { bar: "bar-waived" };
  if (isWaiting(s)) return { bar: "bg-line-2" };
  if (s.status === "blocked" || s.status === "failed") return { bar: "bg-danger" };
  if (s.status === "needs_review") return { bar: "bg-warn" };
  if (s.status === "in_progress" || s.status === "queued") return { bar: "bg-accent", live: true };
  return { bar: "bg-line-2" };
}

/** What a stage says beside its name (calm review, 2 Dec 2026): a check once signed off, an amber count while items
 *  are open, and a word only where a count cannot speak: failed, blocked, waiting, the AI at work, or a review with
 *  nothing counted. Not started says nothing. */
type Note = { kind: "check"; waived: boolean } | { kind: "count"; n: number } | { kind: "word"; text: string; tone: string } | null;

function noteOf(s: StageT): Note {
  if (DONE.has(s.status)) return { kind: "check", waived: s.status === "waived" };
  if (s.status === "failed") return { kind: "word", text: "Failed", tone: "text-danger" };
  if (isWaiting(s)) return { kind: "word", text: "Waiting", tone: "text-fg-3" };
  if (s.status === "blocked") return { kind: "word", text: "Blocked", tone: "text-danger" };
  if (s.open_items > 0) return { kind: "count", n: s.open_items };
  if (s.status === "in_progress" || s.status === "queued") return { kind: "word", text: "In progress", tone: "text-accent" };
  if (s.status === "needs_review") return { kind: "word", text: "Needs review", tone: "text-warn" };
  return null;
}

/** The note in words, for screen readers and the hover title. */
function spoken(s: StageT, n: Note): string {
  const said =
    n?.kind === "check" ? (n.waived ? "Signed off with an override" : "Done") : n?.kind === "count" ? `${n.n} open` : n?.kind === "word" ? n.text : stageWord(s);
  const tally = !DONE.has(s.status) && s.total_items ? `, ${s.decided_items ?? 0} of ${s.total_items} decided` : "";
  return said + tally;
}

type Row = { s: StageT; i: number; bar: string; n: Note; on: boolean; current: boolean; said: string; href: string; title: string };

/**
 * The claim's stages as one slim bar: a segment per stage in its state's colour; a click opens the stage. Wide
 * screens name every segment with its note on the same line (the note drops under a name that leaves it no room);
 * narrower ones name the stage you are on (else the claim's current stage) under the bar. The count is the server's
 * open_items, the same number the stage page and its sign-off bar read. <nav uiStageTracker [claim]="c"></nav>
 */
@Component({
  selector: "nav[uiStageTracker]",
  imports: [RouterLink, LucideCheck],
  host: { "aria-label": "Claim stages" },
  template: `
    <ol class="grid gap-1 sm:gap-1.5" [style.grid-template-columns]="'repeat(' + (claim().stages.length || 1) + ', minmax(0, 1fr))'">
      @for (r of rows(); track r.s.key) {
        <li class="min-w-0">
          <a
            [routerLink]="r.href"
            [attr.aria-current]="r.on ? 'page' : r.current ? 'step' : null"
            [attr.aria-label]="r.s.label + ': ' + r.said"
            [attr.title]="r.title"
            class="group block rounded-md py-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            <span
              [class]="
                r.on
                  ? 'relative block h-2 overflow-hidden rounded-full bg-line transition-[height] duration-200 ease-out-soft'
                  : 'relative block h-1.5 overflow-hidden rounded-full bg-line transition-[height] duration-200 ease-out-soft group-hover:h-2'
              "
            >
              <span [class]="r.bar" [style.--i]="r.i"></span>
            </span>
            <span class="mt-2 hidden min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 lg:flex">
              <span
                [class]="
                  r.on
                    ? 'max-w-full min-w-0 truncate text-[12px] font-semibold text-fg'
                    : 'max-w-full min-w-0 truncate text-[12px] font-medium text-fg-2 group-hover:text-fg'
                "
                >{{ stageShort(r.s.key) }}</span
              >
              @if (r.current) {<span aria-hidden="true" class="size-1.5 shrink-0 rounded-full bg-accent"></span>}
              @switch (r.n?.kind) {
                @case ("check") {
                  <svg lucideCheck aria-hidden="true" [strokeWidth]="2.5" [class]="checkCls(r.n)"></svg>
                }
                @case ("count") {
                  <span aria-hidden="true" class="num shrink-0 rounded-full bg-warn-soft px-1.5 text-[11px] leading-[17px] font-semibold text-warn">{{
                    countOf(r.n)
                  }}</span>
                }
                @case ("word") {
                  <span aria-hidden="true" [class]="wordCls(r.n)">{{ wordOf(r.n) }}</span>
                }
              }
            </span>
          </a>
        </li>
      }
    </ol>
    @if (focus(); as f) {
      <p class="mt-2 flex min-w-0 items-center gap-1.5 text-[12.5px] lg:hidden">
        <span class="shrink-0 text-fg-3 tabular">{{ done() }} of {{ claim().stages.length }} done ·</span>
        <span class="truncate font-medium text-fg">{{ stageShort(f.key) }}</span>
        @if (focusNote(); as fn) {
          <span [class]="focusCls()">
            <span aria-hidden="true" class="text-fg-3">·</span>
            @if (fn.kind === "check") {
              <svg lucideCheck aria-hidden="true" [strokeWidth]="2.5" [class]="fn.waived ? 'size-3.5 text-fg-3' : 'size-3.5 text-ok'"></svg>
            }
            {{ focusText() }}
          </span>
        }
      </p>
    }
  `,
})
export class StageTracker {
  readonly claim = input.required<ClaimDetail>();
  protected readonly stageShort = stageShort;
  private readonly rawPath = injectPath();
  private readonly path = computed(() => decodeURIComponent(this.rawPath()));

  private hrefOf(s: StageT) {
    return `/claims/${this.claim().id}/${stageRoute(s.key)}`;
  }
  // intake's page is Documents (its sub-pages light it up too)
  private isHere(s: StageT) {
    const p = this.path();
    return p === this.hrefOf(s) || (s.key === "intake" && p.startsWith(`/claims/${this.claim().id}/documents`));
  }
  private readonly here = computed(() => this.claim().stages.find((s) => this.isHere(s)));
  protected readonly focus = computed(() => this.here() ?? this.claim().stages.find((s) => s.key === this.claim().current_stage));
  protected readonly focusNote = computed(() => {
    const f = this.focus();
    return f ? noteOf(f) : null;
  });
  protected readonly done = computed(() => this.claim().stages.filter((s) => DONE.has(s.status)).length);
  protected readonly rows = computed<Row[]>(() => {
    const c = this.claim();
    const here = this.here();
    return c.stages.map((s, i) => {
      const l = look(s);
      const n = noteOf(s);
      const said = spoken(s, n);
      return {
        s,
        i,
        n,
        said,
        bar: cx("anim-grow-x absolute inset-0 rounded-full", l.bar, l.live && "seg-live"),
        on: here?.key === s.key,
        current: c.current_stage === s.key && !DONE.has(s.status),
        href: this.hrefOf(s),
        title: [s.note, said].filter(Boolean).join(" · "),
      };
    });
  });
  protected readonly focusCls = computed(() => {
    const n = this.focusNote();
    return cx("flex shrink-0 items-center gap-1", n?.kind === "count" ? "font-medium text-warn" : n?.kind === "word" ? n.tone : "text-fg-3");
  });
  protected readonly focusText = computed(() => {
    const n = this.focusNote();
    return n?.kind === "count" ? `${n.n} open` : n?.kind === "word" ? n.text : n?.kind === "check" && n.waived ? "Waived" : "Done";
  });

  protected checkCls(n: Note) {
    return cx("size-3.5 shrink-0", n?.kind === "check" && n.waived ? "text-fg-3" : "text-ok");
  }
  protected countOf(n: Note) {
    return n?.kind === "count" ? n.n : "";
  }
  protected wordOf(n: Note) {
    return n?.kind === "word" ? n.text : "";
  }
  protected wordCls(n: Note) {
    return cx("shrink-0 text-[11.5px]", n?.kind === "word" ? n.tone : "");
  }
}
