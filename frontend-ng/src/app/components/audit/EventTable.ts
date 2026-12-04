import { Component, computed, inject, input, signal } from "@angular/core";
import { Router, RouterLink } from "@angular/router";
import { LucideBot, LucideChevronRight, LucideFileText, LucideUser } from "@lucide/angular";
import { dateTime, titleCase } from "../../lib/format";
import type { AuditEventT } from "../../lib/types/audit";
import { cx } from "../../ui/cx";
import { Pill } from "../../ui/pill";

/* frontend/src/components/audit/EventTable.tsx */

const flat = (v: unknown): Record<string, string> => {
  if (v === null || v === undefined) return {};
  if (typeof v !== "object" || Array.isArray(v)) return { value: typeof v === "string" ? v : JSON.stringify(v) };
  const out: Record<string, string> = {};
  for (const [k, x] of Object.entries(v as Record<string, unknown>)) out[k] = typeof x === "string" ? x : JSON.stringify(x);
  return out;
};

/** Before / after as a field-by-field diff: only changed fields highlighted, unchanged ones quiet (React <Diff>). */
@Component({
  selector: "ui-audit-diff",
  host: { class: "contents" },
  template: `
    @if (!rows().length) {
      <p class="text-sm text-fg-3">No before / after values were recorded for this event.</p>
    } @else {
      <div class="overflow-x-auto">
        <table class="w-full min-w-[28rem] text-[13px]">
          <thead>
            <tr class="text-left text-xs text-fg-3">
              <th class="w-1/4 py-1 pr-3 font-medium">Field</th>
              <th class="w-[37%] py-1 pr-3 font-medium">Before</th>
              <th class="py-1 font-medium">After</th>
            </tr>
          </thead>
          <tbody>
            @for (r of rows(); track r.k) {
              <tr class="align-top">
                <td class="py-1 pr-3 text-fg-2">{{ titleCase(r.k) }}</td>
                <td [class]="r.beforeCls">{{ r.b ?? "—" }}</td>
                <td [class]="r.afterCls">{{ r.a ?? "—" }}</td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    }
  `,
})
export class AuditDiff {
  readonly before = input<unknown>();
  readonly after = input<unknown>();
  protected readonly titleCase = titleCase;
  protected readonly rows = computed(() => {
    const b = flat(this.before());
    const a = flat(this.after());
    return Array.from(new Set([...Object.keys(b), ...Object.keys(a)])).map((k) => {
      const changed = b[k] !== a[k];
      return {
        k,
        b: b[k] as string | undefined,
        a: a[k] as string | undefined,
        beforeCls: cx("break-words py-1 pr-3 font-mono text-xs", changed && b[k] !== undefined ? "text-danger" : "text-fg-3"),
        afterCls: cx("break-words py-1 font-mono text-xs", changed && a[k] !== undefined ? "text-success" : "text-fg-3"),
      };
    });
  });
}

/** The opened row: reason, diff and provenance (React <Detail>). */
@Component({
  selector: "ui-audit-detail",
  imports: [AuditDiff],
  host: { class: "block space-y-3 bg-surface-2/60 px-4 py-3" },
  template: `
    @if (e().reason) {
      <p class="text-sm"><span class="text-fg-3">Reason </span>{{ e().reason }}</p>
    }
    <ui-audit-diff [before]="e().before" [after]="e().after" />
    @if (prov().length > 0) {
      <dl class="flex flex-wrap gap-x-6 gap-y-1 text-xs text-fg-3">
        @for (p of prov(); track p[0]) {
          <div>
            <dt class="inline">{{ p[0] }}: </dt>
            <dd class="inline font-mono text-fg-2">{{ p[1] }}</dd>
          </div>
        }
      </dl>
    }
  `,
})
export class AuditDetail {
  readonly e = input.required<AuditEventT>();
  protected readonly prov = computed(() => {
    const e = this.e();
    const rows: [string, string | null][] = [
      ["Model", e.model],
      ["Rule version", e.rule_version],
      ["Config version", e.config_version],
      ["Finding", e.finding_id],
      ["Job / correlation", e.correlation_id],
      ["Record", [e.entity, e.entity_id].filter(Boolean).join(" ") || null],
    ];
    return rows.filter(([, v]) => v);
  });
}

/** The claim, stage and source links under a row (React <Links>). */
@Component({
  selector: "span[uiAuditLinks]",
  imports: [RouterLink, LucideFileText],
  host: { class: "flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px]" },
  template: `
    @if (e().claim_id) {
      <a [routerLink]="['/claims', e().claim_id]" [class]="cls">{{ e().claim_id }}</a>
    }
    @if (e().stage_label) {
      @if (e().stage_href) {
        <a [routerLink]="tree(e().stage_href!)" [class]="cls">{{ e().stage_label }}</a>
      } @else {
        <span class="text-fg-2">{{ e().stage_label }}</span>
      }
    }
    @if (e().source?.href; as href) {
      <a [routerLink]="tree(href)" [class]="cls" title="Open the source"
        ><svg lucideFileText class="size-3.5"></svg>{{ e().source?.document ?? "Source" }}{{ e().source?.page ? " p" + e().source?.page : "" }}</a
      >
    }
  `,
})
export class AuditLinks {
  readonly e = input.required<AuditEventT>();
  private readonly router = inject(Router);
  protected readonly cls = "inline-flex items-center gap-1 text-accent hover:underline";
  /** React Router's `to="/path?query"`: parsed so the query string is not encoded into the path. */
  protected tree(href: string) {
    return this.router.parseUrl(href);
  }
}

/** Dense, calm event list: one line each, tap to see the reason, the before/after diff and provenance. */
@Component({
  selector: "ul[uiEventTable]",
  imports: [Pill, AuditDetail, AuditLinks, LucideBot, LucideChevronRight, LucideUser],
  host: { class: "divide-y divide-line overflow-hidden rounded-xl bg-surface ring-1 ring-line" },
  template: `
    @for (e of items(); track e.id) {
      @let isOpen = open() === e.id;
      <li>
        <button
          type="button"
          [attr.aria-expanded]="isOpen"
          (click)="open.set(isOpen ? null : e.id)"
          class="flex w-full items-start gap-2.5 px-3 py-2.5 text-left transition-colors hover:bg-surface-2 sm:px-4"
        >
          <svg lucideChevronRight [class]="chevron(isOpen)"></svg>
          <span class="grid min-w-0 flex-1 gap-x-4 gap-y-0.5 sm:grid-cols-[8.5rem_minmax(0,1fr)_11rem]">
            <span class="text-xs tabular-nums text-fg-3 sm:pt-0.5">{{ dateTime(e.at) }}</span>
            <span class="min-w-0">
              <span class="font-mono text-[13px] font-medium text-fg">{{ e.action }}</span>
              @if (e.status) {<span uiPill [status]="e.status" class="ml-2"></span>}
              @if (e.reason && !isOpen) {<span class="mt-0.5 block truncate text-xs text-fg-3">{{ e.reason }}</span>}
            </span>
            <span class="flex items-center gap-1.5 text-[13px] text-fg-2">
              @if (e.actor_type === "system") {
                <svg lucideBot class="size-3.5 text-fg-3"></svg>
              } @else {
                <svg lucideUser class="size-3.5 text-fg-3"></svg>
              }
              <span class="truncate">{{ e.actor ?? "System" }}</span>
            </span>
          </span>
        </button>
        <div class="px-3 pb-2 pl-[2.4rem] sm:pl-[2.9rem]">
          <span uiAuditLinks [e]="e"></span>
        </div>
        @if (isOpen) {<ui-audit-detail [e]="e" />}
      </li>
    }
  `,
})
export class EventTable {
  readonly items = input.required<AuditEventT[]>();
  protected readonly open = signal<number | null>(null);
  protected readonly dateTime = dateTime;
  protected chevron(isOpen: boolean) {
    return cx("mt-0.5 size-4 shrink-0 text-fg-3 transition-transform", isOpen && "rotate-90");
  }
}
