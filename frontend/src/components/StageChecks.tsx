import { useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, CircleCheck, Minus } from "lucide-react";
import { api } from "../api";
import type { StageCheckT, StageChecksT, StageT } from "../types";
import { ProofChip } from "./Evidence";
import { vars } from "./motion";
import { cx, Disclosure, ErrorBox, Skeleton } from "./ui";

/* Claim pages (5 Dec 2026, after the reference board): a stage reads as a checklist. Its header counts what waits for a
 * person, what a person decided and what the rules passed, with one thin bar split the same way; the flagged findings
 * follow (the review list), and the checks that passed fold under them as "Verified Checks (N)" (the client's prototype). Every
 * count is the server's: the stage's open and decided items (workflow.stage_counts) and its rules checks by outcome. */

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** The checklist's heading: its title, the three counts and the split bar. */
export function ChecklistHead({
  title,
  open,
  decided,
  passed,
}: {
  title: ReactNode;
  open: number;
  decided: number;
  passed: number;
}) {
  const total = open + decided + passed;
  const parts: { n: number; text: string; cls: string; bar: string }[] = [
    { n: decided, text: `${decided} decided`, cls: "text-fg-2", bar: "bg-fg/70" },
    { n: passed, text: plural(passed, "check") + " passed", cls: "text-fg-3", bar: "bg-fg/20" },
    { n: open, text: `${open} to decide`, cls: "font-medium text-warn", bar: "bg-warn" },
  ];
  const said = [parts[2], parts[0], parts[1]].filter((p) => p.n > 0);
  return (
    <header className="px-1 pt-1">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 id="needs-you" className="text-[15px] font-semibold tracking-[-0.01em] text-fg">
          {title}
        </h3>
        <p className="num text-[13px] text-fg-3">
          {said.map((p, i) => (
            <span key={p.text}>
              {i > 0 && <span aria-hidden> · </span>}
              <span className={p.cls}>{p.text}</span>
            </span>
          ))}
        </p>
      </div>
      {total > 0 && (
        <div
          role="img"
          aria-label={said.map((p) => p.text).join(", ")}
          className="mt-2.5 flex h-[3px] gap-[2px] overflow-hidden rounded-full"
        >
          {parts
            .filter((p) => p.n > 0)
            .map((p, i) => (
              <span key={p.text} className={cx("anim-grow-x h-full rounded-full", p.bar)} style={{ flexGrow: p.n, ...vars({ "--i": i }) }} />
            ))}
        </div>
      )}
    </header>
  );
}

/** "How it compares": the value read and what it was checked against, when the check has both. */
function compared(c: StageCheckT): string | null {
  if (c.value && c.reference && c.value !== c.reference) return `${c.value} · against ${c.reference}`;
  return c.value ?? c.reference ?? null;
}

function CheckLine({ c, mark }: { c: StageCheckT; mark: "pass" | "unable" }) {
  const line = mark === "pass" ? compared(c) : (c.reason ?? compared(c));
  return (
    <li className="flex min-w-0 items-start gap-2.5 border-b border-line py-2.5">
      {mark === "pass" ? (
        <Check aria-hidden strokeWidth={2.5} className="mt-[3px] size-3.5 shrink-0 text-fg-3" />
      ) : (
        <Minus aria-hidden strokeWidth={2.5} className="mt-[3px] size-3.5 shrink-0 text-fg-3" />
      )}
      <div className="min-w-0 flex-1">
        <p className="text-[13px] leading-5 text-pretty text-fg">{c.label}</p>
        {line && (
          <p className="num truncate text-[12px] leading-[18px] text-fg-3" title={line}>
            {line}
          </p>
        )}
      </div>
      <ProofChip refs={c.source_refs} title={c.label} value={c.value} className="mt-px" />
    </li>
  );
}

/** The checks the stage passed, folded: one line until opened, then two columns of label, value and source. The checks
 *  the rules could not run and those that do not apply follow, quieter. Fetched when first opened. */
export function VerifiedChecks({ claimId, stage }: { claimId: string; stage?: StageT }) {
  const [open, setOpen] = useState(false);
  const counts = stage?.checks ?? {};
  const passed = counts.pass ?? 0;
  const unable = counts.unable ?? 0;
  const q = useQuery({
    queryKey: ["claim", claimId, "checks", stage?.key],
    queryFn: () => api.get<StageChecksT>(`/api/claims/${claimId}/checks?stage=${encodeURIComponent(stage?.key ?? "")}`),
    enabled: open && !!stage,
    staleTime: 30_000,
  });
  if (!stage || (!passed && !unable)) return null;
  const d = q.data;
  return (
    <Disclosure
      plain
      open={open}
      onOpenChange={setOpen}
      className="rounded-xl bg-surface-2 px-3 shadow-[inset_0_0_0_1px_var(--bd)]"
      title={
        <span className="flex items-center gap-2">
          <CircleCheck className="size-[18px] shrink-0 text-ok" strokeWidth={2} aria-hidden />
          {passed ? (
            <span>
              Verified Checks <span className="num">({passed})</span>
            </span>
          ) : (
            `${plural(unable, "check")} could not run`
          )}
        </span>
      }
      summary={passed ? `Nothing to do${unable ? ` · ${unable} could not run` : ""}` : "Nothing to decide"}
    >
      {q.isPending ? (
        <div className="grid gap-x-8 md:grid-cols-2">
          {Array.from({ length: Math.min(passed || unable, 6) }, (_, i) => (
            <Skeleton key={i} className="my-2 h-9 w-full rounded-md" />
          ))}
        </div>
      ) : q.error ? (
        <ErrorBox error={q.error} />
      ) : d ? (
        <div className="space-y-5 pt-1">
          {d.passed.length > 0 && (
            <ul aria-label="Checks passed" className="grid gap-x-8 md:grid-cols-2">
              {d.passed.map((c, i) => (
                <CheckLine key={`${c.check_id}-${i}`} c={c} mark="pass" />
              ))}
            </ul>
          )}
          {d.unable.length > 0 && (
            <section>
              <h4 className="px-0.5 text-[12px] font-medium text-fg-3">Could not run: nothing to compare yet</h4>
              <ul className="grid gap-x-8 md:grid-cols-2">
                {d.unable.map((c, i) => (
                  <CheckLine key={`${c.check_id}-${i}`} c={c} mark="unable" />
                ))}
              </ul>
            </section>
          )}
          {d.not_applicable.length > 0 && (
            <p className="px-0.5 text-[12.5px] text-pretty text-fg-3">
              Not applicable to this claim: {d.not_applicable.map((c) => c.label).join("; ")}.
            </p>
          )}
        </div>
      ) : null}
    </Disclosure>
  );
}
