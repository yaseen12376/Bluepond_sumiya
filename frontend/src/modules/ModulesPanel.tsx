/**
 * Admin > Modules (modules-v1, 6 Dec 2026): every module of the app with its own on/off, and every switch it is made of.
 * A choice here wins over backend/.env and applies at once; a switch set where the server is started is shown locked.
 * Each change is written to the audit trail ("module.switch").
 */
import { useState } from "react";
import { Lock, RotateCcw } from "lucide-react";
import { useModulesAdmin, useSetModule } from "./queries";
import type { ModulePartT, ModuleSource, ModuleT } from "./types";
import { Button, Card, cx, ErrorBox, Notice, Pill, Skeleton, toast, type Tone } from "../components/ui";

const SOURCE: Record<ModuleSource, { label: string; title: string }> = {
  server: { label: "Set by the server", title: "Set where the server is started: change it there" },
  "module off": { label: "Module off", title: "Its module is switched off, so this is off too" },
  admin: { label: "Set here", title: "Chosen on this page: it wins over backend/.env" },
  ".env": { label: "From .env", title: "backend/.env decides: nothing chosen here" },
  default: { label: "Default", title: "Neither this page nor backend/.env says: the code's own default" },
};

const PROOF: Record<string, { tone: Tone; label: string }> = {
  passed: { tone: "green", label: "Passed its check" },
  trial: { tone: "amber", label: "Not proven yet" },
  failed: { tone: "red", label: "Failed its check" },
};

function SourceChip({ source }: { source: ModuleSource }) {
  const s = SOURCE[source];
  return (
    <span
      title={s.title}
      className={cx(
        "inline-flex items-center gap-1 whitespace-nowrap text-[11px]",
        source === "admin" ? "font-medium text-accent" : "text-fg-3",
      )}
    >
      {source === "server" && <Lock className="size-3" aria-hidden />}
      {s.label}
    </span>
  );
}

function Toggle({ on, disabled, label, onChange }: { on: boolean; disabled?: boolean; label: string; onChange: (v: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!on)}
      className="relative h-5 w-9 shrink-0 rounded-full focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-45"
    >
      <span aria-hidden className={cx("absolute inset-0 rounded-full transition-colors duration-200", on ? "bg-accent-solid" : "bg-line-2")} />
      <span
        aria-hidden
        className={cx(
          "absolute top-0.5 left-0.5 size-4 rounded-full bg-[#fff] shadow-[0_1px_2px_rgb(0_0_0/0.25)] transition-transform duration-200 ease-out-soft",
          on && "translate-x-4",
        )}
      />
    </button>
  );
}

function Choices({ part, disabled, onPick }: { part: ModulePartT; disabled?: boolean; onPick: (v: string) => void }) {
  return (
    <div role="radiogroup" aria-label={part.label} className="inline-flex rounded-lg bg-surface-3 p-0.5 ring-1 ring-line ring-inset">
      {part.choices.map((c) => (
        <button
          key={c}
          type="button"
          role="radio"
          aria-checked={part.value === c}
          disabled={disabled}
          onClick={() => part.value !== c && onPick(c)}
          className={cx(
            "h-6 rounded-md px-2.5 text-[11.5px] font-medium capitalize transition-colors disabled:cursor-not-allowed disabled:opacity-45",
            part.value === c ? "bg-surface text-fg shadow-[0_1px_2px_rgb(0_0_0/0.12)]" : "text-fg-3 hover:text-fg",
          )}
        >
          {c}
        </button>
      ))}
    </div>
  );
}

function PartRow({ part, moduleOff, busy, onSet }: { part: ModulePartT; moduleOff: boolean; busy: boolean; onSet: (value: string | null) => void }) {
  const [confirm, setConfirm] = useState(false);
  const off = part.choices[0];
  const on = part.value !== off;
  const binary = part.choices.length === 2;
  const disabled = busy || part.locked || moduleOff;
  const proof = PROOF[part.proof];
  const set = (v: string) => {
    if (part.proof === "failed" && v !== off && !confirm) return setConfirm(true);
    setConfirm(false);
    onSet(v);
  };
  return (
    <li className={cx("grid gap-x-6 gap-y-2 px-5 py-3.5 sm:grid-cols-[minmax(0,1fr)_auto]", moduleOff && "opacity-60")}>
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-[13.5px] font-medium text-fg">{part.label}</span>
          {proof && <Pill tone={proof.tone}>{proof.label}</Pill>}
          <code className="font-mono text-[11px] text-fg-3">{part.key}</code>
        </div>
        <p className="mt-0.5 text-[12.5px] leading-relaxed text-fg-2">{part.about}</p>
        {part.note && <p className="mt-1 text-[12px] leading-relaxed text-fg-3">{part.note}</p>}
        {part.restart && <p className="mt-1 text-[11.5px] text-fg-3">Read when the server starts: a change applies at the next restart.</p>}
        {confirm && (
          <Notice tone="warn" className="mt-2">
            <span className="flex flex-wrap items-center gap-2">
              <span>This failed its check. Turn it on anyway?</span>
              <Button size="sm" variant="danger" onClick={() => set(binary ? "on" : part.choices[part.choices.length - 1])}>
                Turn on
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setConfirm(false)}>
                Keep off
              </Button>
            </span>
          </Notice>
        )}
      </div>
      <div className="flex items-center gap-3 sm:flex-col sm:items-end sm:gap-1.5">
        {binary ? (
          <Toggle on={on} disabled={disabled} label={`${part.label}: ${on ? "on" : "off"}`} onChange={(v) => set(v ? part.choices[1] : off)} />
        ) : (
          <Choices part={part} disabled={disabled} onPick={set} />
        )}
        <span className="flex items-center gap-2">
          <SourceChip source={part.source} />
          {part.source === "admin" && (
            <button
              type="button"
              onClick={() => onSet(null)}
              disabled={busy}
              title={`Hand ${part.key} back to backend/.env (${part.env_file ?? `default: ${part.default}`})`}
              aria-label={`Use .env for ${part.label}`}
              className="inline-flex items-center gap-1 text-[11px] text-fg-3 underline-offset-2 hover:text-fg hover:underline disabled:opacity-45"
            >
              <RotateCcw className="size-3" aria-hidden /> Use .env
            </button>
          )}
        </span>
      </div>
    </li>
  );
}

function ModuleCard({ m, busy, onSet }: { m: ModuleT; busy: boolean; onSet: (key: string, value: string | null, label: string) => void }) {
  const on = m.value === "on";
  return (
    <Card
      flush
      title={
        <span className="flex items-center gap-2">
          {m.label}
          <span className="sr-only">, </span>
          <span className="text-[11.5px] font-normal text-fg-3 tabular">
            {on ? `${m.on_parts} of ${m.parts.length} on` : "off"}
          </span>
        </span>
      }
      subtitle={
        <>
          {m.about}
          {m.screens && <span className="block">Shows in: {m.screens}.</span>}
        </>
      }
      actions={
        <span className="flex items-center gap-3">
          {m.source === "admin" && (
            <button
              type="button"
              onClick={() => onSet(m.switch, null, m.label)}
              disabled={busy}
              className="inline-flex items-center gap-1 text-[11px] text-fg-3 hover:text-fg disabled:opacity-45"
              title="Hand the module's switch back to backend/.env"
              aria-label={`Use .env for the ${m.label} module`}
            >
              <RotateCcw className="size-3" aria-hidden /> Use .env
            </button>
          )}
          <SourceChip source={m.source} />
          <Toggle
            on={on}
            disabled={busy || m.locked}
            label={`${m.label} module: ${on ? "on" : "off"}`}
            onChange={(v) => onSet(m.switch, v ? "on" : "off", `${m.label} module`)}
          />
        </span>
      }
    >
      <ul className="divide-y divide-line">
        {m.parts.map((p) => (
          <PartRow key={p.key} part={p} moduleOff={!on} busy={busy} onSet={(v) => onSet(p.key, v, p.label)} />
        ))}
      </ul>
    </Card>
  );
}

export function ModulesPanel() {
  const q = useModulesAdmin();
  const set = useSetModule();
  const onSet = (key: string, value: string | null, label: string) =>
    set.mutate(
      { key, value },
      {
        onSuccess: (d) => {
          const c = d.change;
          if (!c) return;
          toast(value === null ? `${label}: back to backend/.env (${c.after})` : `${label}: ${c.after}`);
        },
        onError: (e) => toast(e instanceof Error ? e.message : "Could not change it", "error"),
      },
    );
  if (q.isPending)
    return (
      <div className="space-y-4">
        {Array.from({ length: 3 }, (_, i) => (
          <Skeleton key={i} className="h-40" />
        ))}
      </div>
    );
  if (q.error) return <ErrorBox error={q.error} />;
  const mods = q.data.modules;
  const chosen = mods.reduce((n, m) => n + (m.saved ? 1 : 0) + m.parts.filter((p) => p.saved).length, 0);
  return (
    <div className="space-y-4">
      <Notice tone="info">
        Turn a whole module or one part of it on or off. A choice here wins over <code className="font-mono text-[12px]">backend/.env</code>{" "}
        and applies at once, with no restart; each change goes to the audit trail. {chosen ? `${chosen} chosen here.` : "Nothing chosen here yet: backend/.env decides."}
      </Notice>
      {mods.map((m) => (
        <ModuleCard key={m.key} m={m} busy={set.isPending} onSet={onSet} />
      ))}
    </div>
  );
}
