import type { DocT, FieldT, SovSummaryT } from "../lib/types";
import { copyText, short, sovChecks, sovTiles } from "./intake";

const doc = (p: Partial<DocT>) => p as unknown as DocT;
const sov = (p: Partial<SovSummaryT> = {}): SovSummaryT => ({
  sheet: "SOV",
  header_row: 3,
  columns: ["tiv", "building_value", "contents_value"],
  unmapped_columns: 0,
  locations: 1200,
  totals_row: null,
  totals: {},
  sums: { tiv: "12500000", building_value: "10000000" },
  subtotal_rows: 0,
  values: { method: "sum", rows_adding_up: 10, rows: 10 },
  ...p,
});
const field = (name: string, value: string, status = "verified") => ({ name, value, check: { status } }) as unknown as FieldT;

describe("copyText", () => {
  it("names how each kind is read", () => {
    expect(copyText(doc({ kind: "email" }))).toBe("Reading copy of the email");
    expect(copyText(doc({ kind: "sheet" }))).toBe("Reading copy of the sheet");
    expect(copyText(doc({ kind: "docx", meta: { docx: { renderer: "word" } } as DocT["meta"] }))).toBe("Reading copy, converted by Word");
    expect(copyText(doc({ kind: "docx" }))).toBe("Text-only reading copy");
    expect(copyText(doc({ kind: "pdf" }))).toBe("Reading copy");
  });
});

describe("short", () => {
  it("prints a compact amount or a dash", () => {
    expect(short("12500000")).toBe("$12.5M");
    expect(short(null)).toBe("—");
    expect(short("n/a")).toBe("—");
  });
});

describe("sovTiles", () => {
  it("starts with the location count and adds the totals the columns give", () => {
    const t = sovTiles(sov(), []);
    expect(t.map((x) => x.key)).toEqual(["locations", "total_tiv", "total_building", "total_contents"]);
    expect(t[0].value).toBe("1,200");
    expect(t[1].value).toBe("$12.5M");
  });
  it("takes a totals-row field over the column sum and carries its check", () => {
    const t = sovTiles(sov(), [field("total_tiv", "13000000", "conflict")]);
    expect(t[1].value).toBe("$13M");
    expect(t[1].status).toBe("conflict");
  });
});

describe("sovChecks", () => {
  it("says the columns add up on every row", () => {
    const c = sovChecks(sov(), []);
    expect(c[0]).toEqual({ tone: "ok", text: "Building + contents equals the TIV on every row that has one (10)" });
    expect(c[1].text).toBe("The sheet has no totals row, so the totals are added up from the cited rows");
    expect(c[2].text).toBe("3 columns read from the header on row 3");
  });
  it("warns when only some rows add up, or the totals row differs", () => {
    const c = sovChecks(sov({ totals_row: 40, values: { method: "sum", rows_adding_up: 8, rows: 10 } }), [field("total_tiv", "1", "conflict")]);
    expect(c[0].tone).toBe("warn");
    expect(c[0].text).toContain("on 8 of the 10 rows");
    expect(c[1]).toEqual({ tone: "warn", text: "The totals row (R40) differs from the sum of the rows. A reviewer decides which is right." });
  });
  it("falls back to the column names", () => {
    const c = sovChecks(sov({ values: { method: "names" }, subtotal_rows: 2, unmapped_columns: 1 }), []);
    expect(c[0].tone).toBe("info");
    expect(c.at(-1)?.text).toBe("3 columns read from the header on row 3, 2 subtotal rows skipped · 1 other column not used");
  });
});
