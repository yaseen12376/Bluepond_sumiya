import { Link } from "react-router";
import { ChevronRight, Download } from "lucide-react";
import { useLeadershipReports } from "../queries/leadership";
import { dateTime } from "../format";
import { vars } from "../components/motion";
import { Empty, ErrorBox, PageHeader, Pill, Skeleton } from "../components/ui";
import type { ReportFile } from "../types";

/** Reports (the client's "Claim Audit System" prototype, 7 Dec 2026): one list of the audit reports and claim audit packs.
 *  Claim files are the final reports and audit packs made at closure (their sha256 is in the audit trail); portfolio
 *  reports open the Leadership Dashboard's views or download its figures. Nothing here is generated on opening. */

type Row = { key: string; name: string; scope: string; sub?: string | null; generated: string; to?: string; href?: string; label?: string; muted?: boolean };

const PORTFOLIO: Row[] = [
  { key: "summary", name: "Leadership Summary", scope: "Portfolio", generated: "When you download it", href: "/api/leadership/summary.xlsx", label: "Excel" },
  { key: "settlement", name: "Settlement Register", scope: "Portfolio", generated: "Live", to: "/leadership?tab=settlement" },
  { key: "categories", name: "Leakage by Category", scope: "Portfolio", generated: "Live", to: "/leadership?tab=categories" },
  { key: "ai", name: "AI Quality", scope: "Portfolio", generated: "Live", to: "/leadership?tab=ai" },
  { key: "productivity", name: "Review Productivity", scope: "Portfolio", generated: "Live", to: "/leadership?tab=productivity" },
  { key: "audit", name: "Audit Trail", scope: "Every claim", generated: "Live", to: "/audit" },
];

function fileRow(f: ReportFile): Row {
  return {
    key: `${f.claim_id}-${f.kind}-${f.at}`,
    name: `${f.kind === "pack" ? "Claim Audit Pack" : "Final Report"} — ${f.claim_id}`,
    scope: "Single claim",
    sub: f.insured_name,
    generated: `${dateTime(f.at)} UTC${f.by ? ` by ${f.by}` : ""}`,
    href: f.url ?? undefined,
    label: f.kind === "pack" ? "ZIP" : "PDF",
    muted: !f.latest,
  };
}

export default function ReportsList() {
  const q = useLeadershipReports(true, "");
  const files = (q.data?.files ?? []).map(fileRow);
  const rows = [...files, ...PORTFOLIO];
  return (
    <div className="space-y-5">
      <PageHeader title="Reports" sub="Audit reports and claim audit packs" />
      <section className="card overflow-hidden">
        {q.isPending ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 5 }, (_, i) => (
              <Skeleton key={i} className="h-11" />
            ))}
          </div>
        ) : q.isError ? (
          <ErrorBox error={q.error} />
        ) : (
          <div className="overflow-x-auto">
            <table className="tbl tbl-hover">
              <thead>
                <tr>
                  <th>Report</th>
                  <th>Scope</th>
                  <th>Generated</th>
                  <th className="text-right">
                    <span className="sr-only">Open or download</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={r.key} className="reveal" style={vars({ "--i": Math.min(i, 8) })}>
                    <td className="align-middle">
                      <div className={r.muted ? "text-fg-3" : "font-semibold text-fg"}>{r.name}</div>
                      {r.sub && <div className="truncate text-[11.5px] text-fg-3">{r.sub}</div>}
                    </td>
                    <td className="align-middle text-[13px] text-fg-2">{r.scope}</td>
                    <td className="num align-middle text-[13px] whitespace-nowrap text-fg-2">
                      {r.generated}
                      {r.muted && <span className="ml-2 text-fg-3">· Older version</span>}
                    </td>
                    <td className="text-right align-middle">
                      {r.to ? (
                        <Link to={r.to} aria-label={`Open ${r.name}`} className="ml-auto grid size-8 place-items-center rounded-lg text-fg-3 hover:bg-surface-2 hover:text-fg">
                          <ChevronRight className="size-4" aria-hidden />
                        </Link>
                      ) : r.href ? (
                        <a
                          href={r.href}
                          download
                          aria-label={`Download ${r.name}`}
                          className="ml-auto inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[12.5px] font-medium text-fg-2 hover:bg-surface-2 hover:text-fg"
                        >
                          <Download className="size-3.5" aria-hidden /> {r.label}
                        </a>
                      ) : (
                        <Pill tone="slate">File missing</Pill>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {files.length === 0 && (
              <div className="border-t border-line">
                <Empty title="No claim audit pack yet">A claim's final report and audit pack are made when it is closed.</Empty>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
