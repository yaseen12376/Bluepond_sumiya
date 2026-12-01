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
  ["sov", "Statement of Values"],
  ["endorsement", "Endorsement"],
  ["statement_of_loss", "Statement of Loss"],
  ["settlement_letter", "Settlement Letter"],
  ["supporting_report", "Supporting / Peril Report"],
  ["other", "Other document"],
];

/** doc_type of a file the AI split into the documents it holds (backend models.PACKET); not a choosable type. */
export const PACKET = "packet";

export { DOC_STAGE } from "./stages";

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
