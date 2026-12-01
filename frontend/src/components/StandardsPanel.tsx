/** Admin -> Standards: catalogue, versioned check mappings, jurisdiction registry and wage benchmarks (PRD v2.1 §18-§19). */
import { Card, Empty, ErrorBox, Notice, Pill, Skeleton } from "./ui";
import { useJurisdictions, useStandards, useWages } from "../queries/standards";

const LICENCE: Record<string, string> = { licensed: "Licensed", not_licensed: "Licence pending", public_guidance: "Public guidance" };
const usd = (v: string | null) => (v ? `$${Number(v).toFixed(2)}` : "—");

export function StandardsPanel() {
  const std = useStandards();
  const jur = useJurisdictions();
  const wages = useWages();
  return (
    <div className="space-y-5">
      <Notice tone="info">
        Technical references are review prompts, not compliance rulings. The app stores edition and topic citations only, never the standards' text. IICRC
        section numbers wait for a licensed copy.
      </Notice>
      <Card title="Standards catalogue" subtitle="Edition, status date and licence for each reference; mappings are versioned." flush>
        {std.isPending ? (
          <div className="space-y-2 p-5">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : std.error ? (
          <div className="p-5">
            <ErrorBox error={std.error} />
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {std.data.map((s) => (
              <details key={s.id} className="group px-5 py-3">
                <summary className="flex cursor-pointer flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="font-medium text-slate-900">{s.title}</span>
                  <span className="text-[12.5px] text-slate-500">{s.edition}</span>
                  <Pill tone={s.license_status === "public_guidance" ? "green" : "amber"}>{LICENCE[s.license_status ?? ""] ?? s.license_status}</Pill>
                  <span className="text-[12px] text-slate-400">
                    checked {s.status_date} · mappings {s.mapping_version}
                  </span>
                </summary>
                <p className="mt-2 text-[13px] text-slate-600">{s.status_note}</p>
                <div className="mt-2 overflow-x-auto">
                  <table className="tbl">
                    <thead>
                      <tr>
                        <th>Check</th>
                        <th>Reference (topic)</th>
                        <th>Intent</th>
                        <th>Limits</th>
                        <th>Version</th>
                      </tr>
                    </thead>
                    <tbody>
                      {s.mappings.map((m) => (
                        <tr key={m.id}>
                          <td className="font-mono text-[12px]">{m.check_id}</td>
                          <td>{m.section_ref}</td>
                          <td>{m.intent}</td>
                          <td className="text-slate-500">{m.limitations}</td>
                          <td>
                            {m.version}
                            {!m.approved_by && <span className="block text-[11px] text-amber-600">expert approval pending</span>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            ))}
          </div>
        )}
      </Card>

      <Card title="Jurisdiction registry" subtitle="Authority having jurisdiction, code family in force, and labour taxability." flush>
        {jur.error ? (
          <div className="p-5">
            <ErrorBox error={jur.error} />
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {(jur.data ?? []).map((j) => (
              <div key={j.id} className="space-y-2 px-5 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-slate-900">{j.name}</span>
                  <Pill tone={j.verified ? "green" : "amber"}>{j.verified ? `Verified ${j.verified_at}` : "Code reference not verified"}</Pill>
                  {j.labor_taxable && <Pill tone="slate">Repair labour taxable: {j.labor_taxable}</Pill>}
                </div>
                {j.note && <p className="text-[13px] text-slate-600">{j.note}</p>}
                {(j.codes ?? []).length > 0 && (
                  <ul className="space-y-1 text-[13px] text-slate-600">
                    {(j.codes ?? []).map((c) => (
                      <li key={c.code}>
                        <b className="font-medium text-slate-800">{c.discipline}:</b> {c.code} · {c.edition}
                        {c.source_url && (
                          <>
                            {" "}
                            <a className="text-indigo-600 hover:underline" href={c.source_url} target="_blank" rel="noreferrer">
                              source
                            </a>
                          </>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
                {j.tax_note && <p className="text-[12.5px] text-slate-500">{j.tax_note}</p>}
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card
        title="Labour wage benchmarks"
        subtitle={wages.data ? `${wages.data.source}, ${wages.data.reference_period} · ${wages.data.area_name}` : "BLS OEWS"}
        flush
      >
        {wages.error ? (
          <div className="p-5">
            <ErrorBox error={wages.error} />
          </div>
        ) : wages.data && wages.data.rows.length === 0 ? (
          <Empty title="Benchmark unavailable">
            The BLS figures are not loaded yet{wages.data.status_note ? `: ${wages.data.status_note}` : "."} Labour lines show "Benchmark unavailable" until
            they are.
          </Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="tbl">
              <thead>
                <tr>
                  <th>Occupation</th>
                  <th>SOC</th>
                  <th>Mean</th>
                  <th>Median</th>
                  <th>75th</th>
                  <th>90th</th>
                  <th>Period</th>
                  <th>Retrieved</th>
                </tr>
              </thead>
              <tbody>
                {(wages.data?.rows ?? []).map((w) => (
                  <tr key={w.id}>
                    <td>{w.occupation}</td>
                    <td className="font-mono text-[12px]">{w.soc_code}</td>
                    <td>{usd(w.hourly_mean)}</td>
                    <td>{usd(w.hourly_median)}</td>
                    <td>{usd(w.hourly_p75)}</td>
                    <td>{usd(w.hourly_p90)}</td>
                    <td>{w.reference_period}</td>
                    <td>{w.retrieved_at?.slice(0, 10)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {wages.data && (
          <p className="border-t border-slate-100 px-5 py-3 text-[12.5px] text-slate-500">
            {wages.data.basis} A line is flagged only above the 90th percentile by {wages.data.outlier_margin_pct}%.
          </p>
        )}
      </Card>
    </div>
  );
}
