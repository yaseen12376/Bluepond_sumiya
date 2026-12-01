import { ArrowRight, GitCompareArrows } from "lucide-react";
import { date, money } from "../../format";
import type { DiffChangeT, DiffLineT, EstDiffT } from "../../types/estimate";
import { Signed } from "../finance";
import { Button, Notice, Pill, cx, type Tone } from "../ui";

const FIELD: Record<string, string> = {
  qty: "Quantity",
  unit: "Unit",
  unit_price: "Unit rate",
  total: "Total",
  description: "Description",
  room: "Room",
  tax: "Tax",
  op: "O&P",
  dep_pct: "Depreciation",
  depreciation: "Depreciation",
};
const MONEY = new Set(["unit_price", "total", "tax", "op", "depreciation"]);
const KIND: Record<DiffChangeT["kind"], { label: string; tone: Tone }> = {
  added: { label: "Added", tone: "sky" },
  removed: { label: "Removed", tone: "slate" },
  quantity: { label: "Quantity", tone: "amber" },
  rate: { label: "Rate", tone: "amber" },
  changed: { label: "Changed", tone: "purple" },
};

const show = (f: string, l: DiffLineT | null) => {
  const v = l ? (l as unknown as Record<string, string | null>)[f] : null;
  if (v === null || v === undefined || v === "") return "none";
  if (MONEY.has(f)) return money(v, true);
  if (f === "dep_pct") return `${Number(v)}%`;
  if (f === "qty") return Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 });
  return v;
};

function What({ c }: { c: DiffChangeT }) {
  if (c.kind === "added" && c.after)
    return (
      <span className="text-fg-2">
        {c.after.room ? `${c.after.room}: ` : ""}
        {show("qty", c.after)} {c.after.unit ?? ""} {c.after.unit_price ? `at ${money(c.after.unit_price, true)}` : ""}
      </span>
    );
  if (c.kind === "removed" && c.before)
    return <span className="text-fg-3">Was {money(c.before.total, true)} in the earlier version</span>;
  return (
    <ul className="space-y-0.5">
      {c.fields.map((f) => (
        <li key={f} className="text-[12.5px]">
          <span className="text-fg-3">{FIELD[f] ?? f}: </span>
          <span className="text-fg-3 line-through decoration-fg-3/40">{show(f, c.before)}</span> <ArrowRight className="mx-0.5 inline size-3 text-fg-3" aria-hidden />{" "}
          <span className="font-medium text-warn">{show(f, c.after)}</span>
        </li>
      ))}
    </ul>
  );
}

/** Changes only between two estimate versions (PRD v2.1 §11.6): added, removed and modified lines, the net effect and
 * whether new evidence supports the increases. Unchanged lines are not shown here; "View All Line Items" has them. */
export function ChangesOnly({ diff, onViewAll }: { diff: EstDiffT; onViewAll: () => void }) {
  const hdr = diff.header.filter((h) => h.before !== null || h.after !== null);
  return (
    <section className="card overflow-hidden" aria-label={`Changes from ${diff.from} to ${diff.to}`}>
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line px-5 py-3.5 sm:px-6">
        <GitCompareArrows className="size-4 text-fg-3" aria-hidden />
        <h3 className="text-[14px] font-semibold text-fg">
          What changed, {diff.from} → {diff.to}
        </h3>
        <span className="text-[12.5px] text-fg-3">
          {diff.from_date ? date(diff.from_date) : diff.from_estimate_id} → {diff.to_date ? date(diff.to_date) : diff.to_estimate_id}
        </span>
        <Button variant="secondary" size="sm" className="ml-auto" onClick={onViewAll}>
          View All Line Items
        </Button>
      </header>

      <div className="grid grid-cols-2 divide-line border-b border-line sm:grid-cols-4 sm:divide-x [&>div]:px-5 [&>div]:py-3 max-sm:[&>div:nth-child(n+3)]:border-t max-sm:[&>div]:border-line">
        {(
          [
            ["Added", diff.net.added, `${diff.net.counts.added} line${diff.net.counts.added === 1 ? "" : "s"}`],
            ["Removed", diff.net.removed, `${diff.net.counts.removed} line${diff.net.counts.removed === 1 ? "" : "s"}`],
            ["Modified", diff.net.modified, `${diff.net.counts.modified} line${diff.net.counts.modified === 1 ? "" : "s"}`],
            ["Net movement", diff.net.net, "of the line items"],
          ] as const
        ).map(([label, v, sub]) => (
          <div key={label}>
            <div className="text-[12px] text-fg-3">{label}</div>
            <div className={cx("text-[17px] font-semibold", label === "Net movement" && "text-fg")}>
              <Signed v={v} />
            </div>
            <div className="text-[11.5px] text-fg-3">{sub}</div>
          </div>
        ))}
      </div>

      {hdr.length > 0 && (
        <p className="flex flex-wrap gap-x-5 gap-y-1 border-b border-line px-5 py-2.5 text-[12.5px] text-fg-2 sm:px-6">
          {hdr.map((h) => (
            <span key={h.key}>
              {h.label}: {money(h.before, true)} → <span className="font-medium text-fg">{money(h.after, true)}</span>{" "}
              {h.delta && <Signed v={h.delta} className="text-[12px]" />}
            </span>
          ))}
        </p>
      )}

      <div className="px-5 py-3 sm:px-6">
        <Notice tone={diff.rationale.unsupported ? "warn" : "info"}>
          {diff.rationale.text}
          {diff.rationale.new_evidence.length > 0 && <> Newer: {diff.rationale.new_evidence.slice(0, 4).map((e) => e.name).join(", ")}{diff.rationale.new_evidence.length > 4 ? "…" : ""}.</>}
        </Notice>
      </div>

      {diff.changes.length === 0 ? (
        <p className="px-5 pb-4 text-[13.5px] text-fg-2 sm:px-6">No line changed between these versions.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="tbl w-full">
            <thead>
              <tr>
                <th className="w-24">Change</th>
                <th className="w-12">Line</th>
                <th>Description</th>
                <th>What changed</th>
                <th className="text-right">Effect</th>
              </tr>
            </thead>
            <tbody>
              {diff.changes.map((c, i) => (
                <tr key={`${c.kind}-${c.code}-${i}`} className={cx(c.kind === "removed" && "text-fg-3")}>
                  <td>
                    <Pill tone={KIND[c.kind].tone}>{KIND[c.kind].label}</Pill>
                  </td>
                  <td>
                    <span className="mono-id text-[11.5px]">{c.code ?? ""}</span>
                  </td>
                  <td className="min-w-[220px]">
                    <span className={cx(c.kind === "removed" && "line-through")}>{c.description}</span>
                    {c.unsupported && <span className="mt-0.5 block text-[11.5px] text-warn">No new evidence on file for this increase</span>}
                  </td>
                  <td className="min-w-[220px]">
                    <What c={c} />
                  </td>
                  <td className="text-right">
                    <Signed v={c.delta} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
