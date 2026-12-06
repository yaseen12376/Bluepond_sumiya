import { useState } from "react";
import { Link } from "react-router";
import { Bot, ChevronRight, FileText, User } from "lucide-react";
import type { AuditEventT } from "../../types/audit";
import { ACTION_VERB, dateTime, titleCase } from "../../format";
import { cx, Pill } from "../ui";

// account events the claim wording does not cover (all pages, 5 Dec 2026: rows read "auth.login")
const ACCOUNT: Record<string, string> = {
  "auth.login": "Signed in",
  "auth.login_failed": "Sign-in failed",
  "auth.logout": "Signed out",
  "user.super_admin_on": "Super admin switched on",
  "user.super_admin_off": "Super admin switched off",
  "claim.deleted": "Deleted the claim",
  "claim.restored": "Restored the claim",
};

/** An event in words ("Signed off", "Uploaded"); its code stays beside it for anyone who searches by code. */
function eventWords(action: string): string {
  const w = ACCOUNT[action] ?? ACTION_VERB[action];
  if (w) return (w.charAt(0).toUpperCase() + w.slice(1)).replace(/:$/, "");
  return titleCase(action.split(".").pop()?.replace(/_/g, " ") ?? action);
}

const flat = (v: unknown): Record<string, string> => {
  if (v === null || v === undefined) return {};
  if (typeof v !== "object" || Array.isArray(v)) return { value: typeof v === "string" ? v : JSON.stringify(v) };
  const out: Record<string, string> = {};
  for (const [k, x] of Object.entries(v as Record<string, unknown>)) out[k] = typeof x === "string" ? x : JSON.stringify(x);
  return out;
};

/** Before / after as a field-by-field diff: only changed fields highlighted, unchanged ones quiet. */
function Diff({ before, after }: { before: unknown; after: unknown }) {
  const b = flat(before);
  const a = flat(after);
  const keys = Array.from(new Set([...Object.keys(b), ...Object.keys(a)]));
  if (!keys.length) return <p className="text-sm text-fg-3">No before / after values were recorded for this event.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[28rem] text-[13px]">
        <thead>
          <tr className="text-left text-xs text-fg-3">
            <th className="w-1/4 py-1 pr-3 font-medium">Field</th>
            <th className="w-[37%] py-1 pr-3 font-medium">Before</th>
            <th className="py-1 font-medium">After</th>
          </tr>
        </thead>
        <tbody>
          {keys.map((k) => {
            const changed = b[k] !== a[k];
            return (
              <tr key={k} className="align-top">
                <td className="py-1 pr-3 text-fg-2">{titleCase(k)}</td>
                <td className={cx("break-words py-1 pr-3 font-mono text-xs", changed && b[k] !== undefined ? "text-danger" : "text-fg-3")}>
                  {b[k] ?? "—"}
                </td>
                <td className={cx("break-words py-1 font-mono text-xs", changed && a[k] !== undefined ? "text-success" : "text-fg-3")}>
                  {a[k] ?? "—"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Detail({ e }: { e: AuditEventT }) {
  const prov = [
    ["Model", e.model],
    ["Rule version", e.rule_version],
    ["Config version", e.config_version],
    ["Finding", e.finding_id],
    ["Job / correlation", e.correlation_id],
    ["Record", [e.entity, e.entity_id].filter(Boolean).join(" ") || null],
  ].filter(([, v]) => v);
  return (
    <div className="space-y-3 bg-surface-2/60 px-4 py-3">
      {e.reason && (
        <p className="text-sm">
          <span className="text-fg-3">Reason </span>
          {e.reason}
        </p>
      )}
      <Diff before={e.before} after={e.after} />
      {prov.length > 0 && (
        <dl className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-fg-3">
          {prov.map(([k, v]) => (
            <div key={k as string}>
              <dt className="inline">{k}: </dt>
              <dd className="inline font-mono text-fg-2">{v}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}

function Links({ e }: { e: AuditEventT }) {
  const cls = "inline-flex items-center gap-1 text-accent hover:underline";
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px]">
      {e.claim_id && (
        <Link to={`/claims/${e.claim_id}`} className={cls}>
          {e.claim_id}
        </Link>
      )}
      {e.stage_label && (e.stage_href ? <Link to={e.stage_href} className={cls}>{e.stage_label}</Link> : <span className="text-fg-2">{e.stage_label}</span>)}
      {e.source?.href && (
        <Link to={e.source.href} className={cls} title="Open the source">
          <FileText className="size-3.5" />
          {e.source.document ?? "Source"}
          {e.source.page ? ` p${e.source.page}` : ""}
        </Link>
      )}
    </span>
  );
}

/** Dense, calm event list: one line each, tap to see the reason, the before/after diff and provenance. */
export function EventTable({ items }: { items: AuditEventT[] }) {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <ul className="divide-y divide-line overflow-hidden rounded-xl bg-surface ring-1 ring-line">
      {items.map((e) => {
        const isOpen = open === e.id;
        return (
          <li key={e.id}>
            <button
              type="button"
              aria-expanded={isOpen}
              onClick={() => setOpen(isOpen ? null : e.id)}
              className="flex w-full items-start gap-2.5 px-3 py-2.5 text-left transition-colors hover:bg-surface-2 sm:px-4"
            >
              <ChevronRight className={cx("mt-0.5 size-4 shrink-0 text-fg-3 transition-transform", isOpen && "rotate-90")} />
              <span className="grid min-w-0 flex-1 gap-x-4 gap-y-0.5 sm:grid-cols-[8.5rem_minmax(0,1fr)_11rem]">
                <span className="text-xs tabular-nums text-fg-3 sm:pt-0.5">{dateTime(e.at)}</span>
                <span className="min-w-0">
                  <span className="text-[13.5px] font-medium text-fg">{eventWords(e.action)}</span>
                  <span className="ml-2 font-mono text-[11px] text-fg-3">{e.action}</span>
                  {e.status && <Pill status={e.status} className="ml-2" />}
                  {e.reason && !isOpen && <span className="mt-0.5 block truncate text-xs text-fg-3">{e.reason}</span>}
                </span>
                <span className="flex items-center gap-1.5 text-[13px] text-fg-2">
                  {e.actor_type === "system" ? <Bot className="size-3.5 text-fg-3" /> : <User className="size-3.5 text-fg-3" />}
                  <span className="truncate">{e.actor ?? "System"}</span>
                </span>
              </span>
            </button>
            <div className="px-3 pb-2 pl-[2.4rem] sm:pl-[2.9rem]">
              <Links e={e} />
            </div>
            {isOpen && <Detail e={e} />}
          </li>
        );
      })}
    </ul>
  );
}
