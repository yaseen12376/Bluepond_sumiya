/** Mirrors backend app/vision/schemas.py ALL_TYPES / TYPE_LABELS (model classes plus types found by rules, e.g. sov). */
export const DOC_TYPES: [string, string][] = [
  ["fnol", "FNOL (first notice of loss)"],
  ["policy", "Insurance policy"],
  ["adjuster_report", "Adjuster report"],
  ["estimate", "Repair estimate"],
  ["invoice", "Invoice"],
  ["photo", "Damage photograph"],
  ["engineering_report", "Engineering report"],
  ["correspondence", "Correspondence / payment record"],
  ["sov", "Statement of values (SOV)"],
  ["other", "Other document"],
];

/** doc_type of a file the AI split into the documents it holds (backend models.PACKET); not a choosable type. */
export const PACKET = "packet";

/** Which stage reviews each document type (backend STAGE_TYPES, inverted). */
export const DOC_STAGE: Record<string, string> = {
  fnol: "initial_review",
  policy: "coverage",
  sov: "coverage",
  adjuster_report: "adjuster",
  engineering_report: "adjuster",
  estimate: "estimate",
  invoice: "financials",
  correspondence: "financials",
};

/** AI output types as people would say them. */
export const OUTPUT_LABEL: Record<string, string> = {
  extraction: "extracted fields",
  line_item: "table rows",
  comparison: "comparisons",
  suggestion: "suggestions",
  classification: "document types",
  image_observation: "photo analyses",
  summary: "summaries",
};
