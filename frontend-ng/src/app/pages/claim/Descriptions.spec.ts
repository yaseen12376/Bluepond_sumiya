import { describe, expect, it } from "vitest";
import type { DescCardT, DescStatementT } from "../../lib/types";
import { diffLines, rowsOf } from "./Descriptions";

const st = (extra: Partial<DescStatementT> = {}) =>
  ({
    document_id: "d1",
    document: "report.pdf",
    doc_type: "adjuster_report",
    doc_type_label: "Adjuster report",
    kind: "narrative",
    says: "Water stain on the ceiling",
    label: null,
    present: true,
    damage: ["stain"],
    extent: null,
    severity: null,
    quantity: null,
    action: null,
    photos: [],
    photo_results: [],
    refs: [{ document_id: "d1", page: 2 }],
    ...extra,
  }) as unknown as DescStatementT;

const card = (statements: DescStatementT[], differences: DescCardT["differences"] = []) =>
  ({ key: "k", title: "Kitchen ceiling", documents: 2, statements, differences, result: differences.length ? "differs" : "consistent" }) as unknown as DescCardT;

describe("rowsOf", () => {
  it("merges the statements of one sentence into one row with every damage word", () => {
    const rows = rowsOf(card([st({ damage: ["stain"] }), st({ damage: ["mould"], extent: "large" })]));
    expect(rows).toHaveLength(1);
    expect(rows[0].chips.map((c) => c.label)).toEqual(["stain", "mould"]);
    expect(rows[0].s.extent).toBe("large");
  });
  it("keeps sentences of different documents apart", () => {
    expect(rowsOf(card([st(), st({ document_id: "d2" })]))).toHaveLength(2);
  });
  it("marks the columns a difference is about, on both statements", () => {
    const rows = rowsOf(card([st({ extent: "small" }), st({ document_id: "d2", extent: "large" })], [{ kind: "extent", a: 0, b: 1, a_says: "small", b_says: "large" }]));
    expect(rows.map((r) => [...r.cols])).toEqual([["extent"], ["extent"]]);
    expect(rows[0].kinds.has("Extent")).toBe(true);
  });
  it("puts the photo results that doubt the text first", () => {
    const res = (output_id: string, verdict: string) => ({ photo: "p", output_id, attribute: null, says: "", verdict, observed: null, doubtful: false });
    const rows = rowsOf(card([st({ photo_results: [res("a", "supported"), res("b", "not_supported"), res("c", "cannot_tell")] as unknown as DescStatementT["photo_results"] })]));
    expect(rows[0].results.map((r) => r.output_id)).toEqual(["b", "c", "a"]);
  });
});

describe("diffLines", () => {
  it("names who says what and counts the same difference once", () => {
    const d = { kind: "severity", a: 0, b: 1, a_says: "minor", b_says: "severe" } as const;
    const lines = diffLines(card([st(), st({ document_id: "d2", doc_type_label: "FNOL" })], [d, { ...d }]));
    expect(lines).toHaveLength(1);
    expect(lines[0]).toMatchObject({ label: "Severity", n: 2, whoA: "Adjuster report", whoB: "FNOL" });
  });
  it("labels a photo difference with what it is about", () => {
    const res = { photo: "p", output_id: "o1", attribute: "extent", says: "", verdict: "not_supported", observed: null, doubtful: true };
    const lines = diffLines(card([st({ photo_results: [res] as unknown as DescStatementT["photo_results"] })], [{ kind: "photo", output_id: "o1", a_says: "large", b_says: "small", verdict: "not_supported" }]));
    expect(lines[0].label).toBe("Photo · Extent");
  });
});
