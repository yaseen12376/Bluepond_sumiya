/** Business Segment (the client's prototype, 7 Dec 2026): SMB or MMB, picked by a person and blank until then. It is
 *  saved through the claim edit (PATCH /api/claims/:id), which writes an audit row with the value before and after. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import type { ClaimDetail } from "../types";
import { cx, errText, toast } from "./ui";

export const SEGMENTS = ["SMB", "MMB"] as const;

export function SegmentPicker({ c }: { c: ClaimDetail }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const save = useMutation({
    mutationFn: (v: string) =>
      api.patch(`/api/claims/${c.id}`, { changes: { business_segment: v || null }, reason: "Business Segment picked on the claim page" }),
    onSuccess: (_, v) => {
      void qc.invalidateQueries({ queryKey: ["claim", c.id] });
      void qc.invalidateQueries({ queryKey: ["workbench"] });
      toast(v ? `Business Segment set to ${v}` : "Business Segment cleared");
    },
    onError: (e) => toast(errText(e), "error"),
  });
  const value = c.business_segment ?? "";
  if (!can("intake.review") || c.locked)
    return value ? <>{value}</> : <span className="font-normal text-fg-3">Not set</span>;
  return (
    <span className="relative inline-flex items-center">
      <select
        aria-label="Business Segment"
        value={value}
        disabled={save.isPending}
        onChange={(e) => save.mutate(e.target.value)}
        className={cx(
          "-ml-1 cursor-pointer appearance-none rounded-md bg-transparent py-0 pr-6 pl-1 text-[13.5px] font-medium outline-none hover:bg-surface-2 focus-visible:shadow-[var(--focus)] disabled:opacity-60",
          value ? "text-fg" : "text-accent",
        )}
        title="Picked by a person; the change is in the audit trail"
      >
        <option value="">Set segment</option>
        {SEGMENTS.map((s) => (
          <option key={s} value={s}>
            {s}
          </option>
        ))}
      </select>
      <ChevronDown aria-hidden className="pointer-events-none absolute right-1 size-3.5 text-fg-3" />
    </span>
  );
}
