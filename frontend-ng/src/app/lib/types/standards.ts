/** Standards catalogue, jurisdictions and wage benchmarks (PRD v2.1 §18-§19). */
export interface StandardMappingT {
  id: string;
  version: string;
  check_id: string;
  section_ref: string | null;
  intent: string;
  required_evidence: string[] | null;
  output_type: string;
  limitations: string | null;
  active: boolean;
  approved_by: string | null;
}
export interface StandardT {
  id: string;
  title: string;
  edition: string | null;
  status_date: string | null;
  status_note: string | null;
  source_url: string | null;
  license_status: string | null;
  applies_to: string[] | null;
  mapping_version: string | null;
  mappings: StandardMappingT[];
}
export interface JurisdictionCode {
  discipline: string;
  code: string;
  edition: string;
  effective_from: string | null;
  amendments: string | null;
  source_url: string | null;
}
export interface JurisdictionT {
  id: string;
  name: string;
  state: string | null;
  city: string | null;
  codes: JurisdictionCode[] | null;
  verified: boolean;
  verified_at: string | null;
  note: string | null;
  labor_taxable: string | null;
  tax_note: string | null;
  bls_area: string | null;
}
export interface WageRow {
  id: string;
  area_name: string | null;
  soc_code: string;
  occupation: string;
  reference_period: string;
  hourly_mean: string | null;
  hourly_median: string | null;
  hourly_p75: string | null;
  hourly_p90: string | null;
  source: string;
  retrieved_at: string | null;
}
export interface WagesT {
  rows: WageRow[];
  status: string;
  status_note: string | null;
  reference_period: string | null;
  area_name: string | null;
  retrieved_at: string | null;
  source: string;
  outlier_margin_pct: string;
  basis: string;
}
export interface TechRefT {
  check_id: string;
  mapping: string;
  standard_id: string;
  standard: string;
  edition: string | null;
  section_ref: string | null;
  intent: string;
  limitations: string | null;
  licence: string | null;
}
