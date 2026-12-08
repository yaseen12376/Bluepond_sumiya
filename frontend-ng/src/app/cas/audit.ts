import { Component, computed } from "@angular/core";
import { injectQuery } from "@tanstack/angular-query";
import { api } from "../lib/api";
import { ACTION_VERB, titleCase } from "../lib/format";
import type { AuditEventT, AuditPage } from "../lib/types/audit";
import { ddt } from "./fmt";

/* The prototype's Audit Trail on GET /api/audit/events: Time, User, Activity, newest first. The activity is the
 * event in words, the claim it is on and the person's note, as the file's log lines read ("Confirmed: … on CLM-20481 —
 * note"). */

const ACCOUNT: Record<string, string> = {
  "auth.login": "Signed in",
  "auth.login_failed": "Sign-in failed",
  "auth.logout": "Signed out",
  "user.super_admin_on": "Super admin switched on",
  "user.super_admin_off": "Super admin switched off",
  "claim.deleted": "Deleted the claim",
  "claim.restored": "Restored the claim",
};

function words(e: AuditEventT): string {
  const w = ACCOUNT[e.action] ?? ACTION_VERB[e.action];
  const head = w ? (w.charAt(0).toUpperCase() + w.slice(1)).replace(/:$/, "") : titleCase(e.action.split(".").pop()?.replace(/_/g, " ") ?? e.action);
  const status = e.status ? `: ${titleCase(e.status.replace(/_/g, " "))}` : "";
  const on = e.claim_id ? ` on ${e.claim_id}` : "";
  const why = e.reason ? ` — ${e.reason}` : "";
  return `${head}${status}${on}${why}`;
}

@Component({
  selector: "cas-audit",
  template: `
    <div class="ph">
      <div>
        <h1>Audit Trail</h1>
        <div class="sub">Every reviewer decision, waiver, approval and system event</div>
      </div>
    </div>
    <div class="card">
      <ul class="audit" style="list-style:none;margin:0;padding:0">
        <li style="font-weight:600;background:#f7f6fd;border:0"><span>Time</span><span>User</span><span>Activity</span></li>
        @for (l of rows(); track l.id) {
          <li>
            <span>{{ l.at }}</span><span>{{ l.who }}</span><span>{{ l.text }}</span>
          </li>
        } @empty {
          <li><span></span><span></span><span>{{ q.isPending() ? "Loading…" : q.error() ? q.error()?.message : "No events yet." }}</span></li>
        }
      </ul>
    </div>
  `,
})
export class CasAudit {
  protected readonly q = injectQuery(() => ({
    queryKey: ["audit", "cas"],
    queryFn: () => api.get<AuditPage>(`/api/audit/events?page=1&page_size=200`),
    refetchInterval: 20_000,
  }));
  protected readonly rows = computed(() =>
    (this.q.data()?.items ?? []).map((e) => ({ id: e.id, at: ddt(e.at), who: e.actor ?? "System", text: words(e) })),
  );
}
