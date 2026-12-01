/** "Technical reference" chip (PRD v2.1 §18.7): a short label for a check's standard, with the topic citation and the
 * limits on demand. It never shows standards text; a check with no mapping renders nothing. */
import { useState } from "react";
import { BookOpen } from "lucide-react";
import { useTechRef } from "../queries/standards";
import { cx } from "./ui";

export function TechRef({ checkId, className }: { checkId: string | null | undefined; className?: string }) {
  const [open, setOpen] = useState(false);
  const q = useTechRef(checkId);
  const r = q.data;
  if (!r) return null;
  return (
    <span className={cx("inline-flex flex-col items-start gap-1.5", className)}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="inline-flex h-[22px] items-center gap-1.5 rounded-md px-2 text-[11.5px] font-medium text-slate-600 ring-1 ring-inset ring-slate-200 hover:bg-slate-50"
      >
        <BookOpen className="size-3" />
        Technical reference · {r.standard_id}
      </button>
      {open && (
        <span className="block max-w-md rounded-lg bg-slate-50 p-3 text-[12.5px] leading-relaxed text-slate-600 ring-1 ring-slate-200">
          <b className="font-semibold text-slate-800">{r.standard}</b>
          {r.edition ? ` · ${r.edition}` : ""}
          <br />
          {r.section_ref}
          <br />
          <span className="text-slate-500">Intent: </span>
          {r.intent}
          {r.limitations && (
            <>
              <br />
              <span className="text-slate-500">Limits: </span>
              {r.limitations}
            </>
          )}
        </span>
      )}
    </span>
  );
}
