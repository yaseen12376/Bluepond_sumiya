/**
 * Admin: who can sign in, the modules that are on (modules-v1: on/off per module and switch), this machine's local AI (the GPU guard in full, the models, the rule set) and, for the testing
 * super admin only, permanent deletion. Read-only apart from the GPU guard's Close and the deletion.
 */
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { Cpu, Search, ShieldCheck, Trash, X } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { ClaimCard, DemoUser, RemovedClaimT } from "../types";
import { ago, dateTime } from "../format";
import { DeleteClaimModal } from "../components/DeleteClaim";
import { aiStatus, GpuDetails, useHealth } from "../components/GpuPanel";
import { vars } from "../components/motion";
import { StandardsPanel } from "../components/StandardsPanel";
import { ModulesPanel } from "../modules/ModulesPanel";
import { Avatar, Button, Card, cx, Empty, ErrorBox, Figure, Figures, KV, Notice, PageHeader, Skeleton, Tabs, Verdict, type TabDef } from "../components/ui";

type TabKey = "users" | "modules" | "system" | "standards" | "danger";

const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");

/* ---------- users ---------- */

function Users() {
  const users = useQuery({ queryKey: ["demo-users"], queryFn: () => api.get<DemoUser[]>("/api/auth/demo-users"), staleTime: 60_000 });
  const list = users.data ?? [];
  const sup = list.some((u) => u.role === "super_admin");
  return (
    <div className="space-y-4">
      {sup && (
        <Notice tone="warn">
          <b className="font-semibold">The testing super admin is on.</b> It can do everything, delete claims included, and signs in from anywhere,
          the tunnel too. Before you share the link, set <code className="font-mono text-[12px]">SUPERADMIN=off</code> in{" "}
          <code className="font-mono text-[12px]">backend/.env</code> and restart the server.
        </Notice>
      )}
      <Card title="People who can sign in" subtitle="Read-only in this build: the accounts are seeded from backend/.env. Passwords are never shown." flush>
        {users.isPending ? (
          <div className="space-y-2 p-5">
            {Array.from({ length: 5 }, (_, i) => (
              <Skeleton key={i} className="h-10" />
            ))}
          </div>
        ) : users.error ? (
          <div className="p-5">
            <ErrorBox error={users.error} />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="tbl [&_td]:align-middle">
              <thead>
                <tr>
                  <th>Name</th>
                  <th className="max-sm:hidden">Username</th>
                  <th>Role</th>
                  <th className="max-md:hidden">Title</th>
                </tr>
              </thead>
              <tbody>
                {list.map((u, i) => (
                  <tr key={u.username} className="reveal" style={vars({ "--i": Math.min(i, 8) })}>
                    <td>
                      <span className="flex items-center gap-2.5">
                        <Avatar initials={initials(u.name)} className="size-7 shrink-0 text-[11px]" />
                        <span className="min-w-0">
                          <span className="block font-medium text-fg">{u.name}</span>
                          {/* phones drop the Username column, so it sits under the name */}
                          <span className="block font-mono text-[11.5px] text-fg-3 sm:hidden">{u.username}</span>
                        </span>
                      </span>
                    </td>
                    <td className="font-mono text-[12.5px] text-fg-2 max-sm:hidden">{u.username}</td>
                    <td>
                      <span className="inline-flex flex-wrap items-center gap-2 text-fg-2">
                        {u.role_label}
                        {u.role === "super_admin" && <Verdict tone="warn">Testing only</Verdict>}
                      </span>
                    </td>
                    <td className="text-fg-2 max-md:hidden">{u.title ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

/* ---------- system ---------- */

const TONE_TEXT = { off: "text-danger", paused: "text-warn", wait: "text-warn", slow: "text-warn", busy: "text-accent", ready: "text-fg" } as const;

function System() {
  const health = useHealth();
  const h = health.data;
  if (health.isPending)
    return (
      <div className="space-y-4" aria-busy="true">
        <Skeleton className="h-[92px] rounded-xl" />
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          <Skeleton className="h-72 rounded-xl" />
          <Skeleton className="h-72 rounded-xl" />
        </div>
      </div>
    );
  if (!h) return <ErrorBox error={health.error} />;
  const st = aiStatus(h);
  const word = st.label.startsWith("AI ") ? st.label.charAt(3).toUpperCase() + st.label.slice(4) : st.label;
  const card = h.gpu?.card;
  const installed = h.ollama.models ?? [];
  const model = (m: string) => <span className="font-mono text-[12.5px] font-medium">{m}</span>;
  return (
    <div className="space-y-4">
      <Figures>
        <Figure
          i={0}
          label="Local AI"
          value={<span className={TONE_TEXT[st.tone]}>{word}</span>}
          sub={h.ollama.ok ? `${installed.length} model${installed.length === 1 ? "" : "s"} installed in Ollama` : st.title}
          title={st.detail ?? st.title}
        />
        <Figure
          i={1}
          label="GPU memory in use"
          value={
            card ? (
              <>
                {Math.round(card.used_mb).toLocaleString()}
                <span className="cents"> of {Math.round(card.total_mb).toLocaleString()} MB</span>
              </>
            ) : (
              <span className="text-fg-3">No reading</span>
            )
          }
          sub={h.gpu?.hint ?? "Models are kept whole on the GPU when they fit"}
        />
        <Figure
          i={2}
          id="sys-jobs"
          label="AI steps running"
          value={h.jobs?.running ?? 0}
          sub={h.jobs?.paused ? "The job runner is off (RUN_JOBS=off)" : "One GPU step at a time on this machine"}
        />
        <Figure
          i={3}
          label="Rule set"
          value="RS-DEMO-1"
          sub="Demo methodology, pending carrier approval"
          title={
            "Money is calculated in exact decimals, never floating point.\n" +
            "Each calculation stores this version, its inputs and every step.\n" +
            "Potential leakage counts only after a reviewer confirms it."
          }
        />
      </Figures>
      <div className="grid gap-4 *:min-w-0 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <Card title="GPU and memory" icon={<Cpu className="size-4" />} subtitle="AI steps wait for free memory rather than spill onto the CPU">
          <GpuDetails health={h} />
        </Card>
        <Card title="Models" subtitle="Every job a local model does. Set in backend/.env; every model runs on this machine">
          {h.model_jobs ? (
            <ul className="divide-y divide-line">
              {h.model_jobs.map((m) => (
                <li key={m.key} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 py-2">
                  <span className={cx("min-w-0 text-[13px]", m.on ? "text-fg-2" : "text-fg-3")}>
                    {m.job}
                    {m.note && <span className="text-fg-3">{m.note}</span>}
                  </span>
                  <span className="inline-flex items-baseline gap-2.5">
                    {m.model ? <span className={cx(!m.on && "opacity-60")}>{model(m.model)}</span> : <span className="text-xs text-fg-3">not set</span>}
                    <span className={cx("w-6 text-right text-xs", m.on ? "text-ok" : "text-fg-3")}>{m.on ? "on" : "off"}</span>
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <dl className="divide-y divide-line">
              <KV label="Document extraction">{model(h.models.extract)}</KV>
              <KV label="Classification">{model(h.models.fast)}</KV>
              <KV label="Photo analysis">{model(h.models.photo)}</KV>
              <KV label="Second opinion">
                <span className="inline-flex items-center gap-2">
                  {model(h.models.second)}
                  <span className={cx("text-xs font-normal", h.models.second_opinion ? "text-ok" : "text-fg-3")}>{h.models.second_opinion ? "on" : "off"}</span>
                </span>
              </KV>
            </dl>
          )}
          {installed.length > 0 && (
            <div className="mt-3 border-t border-line pt-3">
              <div className="mb-1.5 text-xs font-medium text-fg-3">Installed in Ollama</div>
              <div className="flex flex-wrap gap-1.5">
                {installed.map((m) => (
                  <span key={m} className="chip font-mono">
                    {m}
                  </span>
                ))}
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

/* ---------- danger zone (the testing super admin) ---------- */

type Row = ClaimCard & { removed_at?: string };

function Danger() {
  const all = useQuery({ queryKey: ["claims", "list"], queryFn: () => api.get<ClaimCard[]>("/api/claims") });
  const removed = useQuery({ queryKey: ["claims", "removed"], queryFn: () => api.get<RemovedClaimT[]>("/api/claims/removed") });
  const [q, setQ] = useState("");
  const [target, setTarget] = useState<string | null>(null);
  const rows: Row[] = useMemo(() => [...(removed.data ?? []), ...(all.data ?? [])], [all.data, removed.data]);
  const term = q.trim().toLowerCase();
  const shown = term ? rows.filter((c) => c.id.toLowerCase().includes(term) || (c.insured_name ?? "").toLowerCase().includes(term)) : rows;
  const loading = all.isPending || removed.isPending;
  return (
    <div className="space-y-4">
      <Notice tone="danger">
        Deleting erases a claim's documents, page images, AI results, findings, calculations and payments from this machine, and can't be undone.
        The audit trail keeps its history and a record of the deletion; the claim number is never reused. To hide a claim but keep it, use{" "}
        <b>Remove claim</b> in its actions menu.
      </Notice>
      <Card
        title="Delete a claim permanently"
        subtitle={loading ? "Loading the claims" : `${rows.length} claim${rows.length === 1 ? "" : "s"}, removed ones first`}
        flush
        actions={
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-fg-3" aria-hidden />
            <input className="input !w-56 !py-1.5 pr-7 pl-8" placeholder="Find a claim" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Find a claim" />
            {q && (
              <button type="button" aria-label="Clear" onClick={() => setQ("")} className="absolute top-1/2 right-2 -translate-y-1/2 rounded text-fg-3 hover:text-fg">
                <X className="size-3.5" />
              </button>
            )}
          </div>
        }
      >
        {loading ? (
          <div className="space-y-2 p-5">
            {Array.from({ length: 4 }, (_, i) => (
              <Skeleton key={i} className="h-10" />
            ))}
          </div>
        ) : all.error || removed.error ? (
          <div className="p-5">
            <ErrorBox error={all.error ?? removed.error} />
          </div>
        ) : !shown.length ? (
          <Empty title={rows.length ? "No claim matches" : "No claims"}>{rows.length ? "Try another claim number or name." : undefined}</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="tbl tbl-hover [&_td]:align-middle">
              <thead>
                <tr>
                  <th>Claim</th>
                  <th className="max-sm:hidden">Status</th>
                  <th className="text-right max-sm:hidden">Documents</th>
                  <th className="max-sm:hidden">Updated</th>
                  <th>
                    <span className="sr-only">Delete</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {shown.map((c) => (
                  <tr key={c.id}>
                    <td>
                      {c.removed_at ? (
                        <span className="mono-id text-[13px] font-semibold text-fg">{c.id}</span>
                      ) : (
                        <Link to={`/claims/${c.id}`} className="link mono-id text-[13px]">
                          {c.id}
                        </Link>
                      )}
                      <div className="max-w-[18rem] truncate text-xs text-fg-3">{c.insured_name ?? "Insured not recorded"}</div>
                      {/* phones fold the Status column in here, so the Delete button fits */}
                      <div className="text-xs font-medium text-fg-2 sm:hidden">{c.removed_at ? `Removed ${ago(c.removed_at)}` : c.status_label}</div>
                    </td>
                    <td className="max-sm:hidden">
                      {c.removed_at ? (
                        <Verdict tone="neutral" title={`Removed ${dateTime(c.removed_at)}`}>
                          Removed {ago(c.removed_at)}
                        </Verdict>
                      ) : (
                        <span className="text-fg-2">{c.status_label}</span>
                      )}
                    </td>
                    <td className="text-right tabular max-sm:hidden">{c.documents}</td>
                    <td className="text-xs whitespace-nowrap text-fg-3 max-sm:hidden" title={dateTime(c.updated_at)}>
                      {ago(c.updated_at)}
                    </td>
                    <td className="text-right">
                      <Button size="sm" variant="danger" onClick={() => setTarget(c.id)} aria-label={`Delete ${c.id} permanently`}>
                        <Trash className="size-3.5" aria-hidden /> Delete<span className="max-sm:hidden"> permanently</span>
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <DeleteClaimModal claimId={target ?? ""} open={!!target} onClose={() => setTarget(null)} />
    </div>
  );
}

/* ---------- page ---------- */

export default function Admin() {
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const purge = can("claim.purge");
  const tabs: TabDef<TabKey>[] = [
    { key: "users", label: "Users" },
    { key: "modules", label: "Modules", title: "Turn modules and their parts on or off" },
    { key: "system", label: "System" },
    { key: "standards", label: "Standards" },
    ...(purge ? [{ key: "danger" as const, label: "Danger zone", title: "Permanent deletion, for the testing super admin" }] : []),
  ];
  const raw = params.get("tab");
  const tab: TabKey = tabs.find((t) => t.key === raw)?.key ?? "users";
  const setTab = (k: TabKey) =>
    setParams(
      (p) => {
        const x = new URLSearchParams(p);
        x.set("tab", k);
        return x;
      },
      { replace: true },
    );
  if (!can("admin.manage"))
    return (
      <div className="card">
        <Empty icon={<ShieldCheck className="size-6" />} title="Administrators only">
          Admin shows who can sign in and this machine's local AI. Ask an administrator if you need something changed.
        </Empty>
      </div>
    );
  return (
    <div className="space-y-5">
      <PageHeader title="Admin" sub="Who can sign in, the modules that are on, this machine's local AI, and the rule set." />
      <Tabs tabs={tabs} value={tab} onChange={setTab} variant="underline" />
      <div key={tab} className="anim-fade">
        {tab === "users" && <Users />}
        {tab === "modules" && <ModulesPanel />}
        {tab === "system" && <System />}
        {tab === "standards" && <StandardsPanel />}
        {tab === "danger" && purge && <Danger />}
      </div>
    </div>
  );
}
