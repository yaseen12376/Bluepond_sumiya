import { describe, expect, it } from "vitest";
import { clip, docShort, howText, sameValue, splitHighlight, type FillSource } from "./AutoFill";

const src = (o: Partial<FillSource>): FillSource => ({
  file: "f",
  name: "n.pdf",
  doc_type: null,
  doc_label: null,
  page: 1,
  lines: [],
  bbox: null,
  value_box: null,
  text: null,
  label: null,
  how: null,
  ocr: false,
  conf: null,
  origin: null,
  printed: null,
  ...o,
});

describe("AutoFill helpers", () => {
  it("compares amounts as numbers and emails in any case", () => {
    expect(sameValue("reported_amount", "$1,200.00", "1200")).toBe(true);
    expect(sameValue("reported_amount", "", "")).toBe(false);
    expect(sameValue("contact_email", "A@B.com", "a@b.COM ")).toBe(true);
    expect(sameValue("insured_name", " Ann ", "Ann")).toBe(true);
    expect(sameValue("insured_name", "Ann", "Anne")).toBe(false);
  });
  it("names a document in a word or two", () => {
    expect(docShort({ doc_type: "fnol" })).toBe("Notice");
    expect(docShort({ doc_type: "other", doc_label: "Memo" })).toBe("Document");
    expect(docShort({ doc_type: "survey", doc_label: "Survey" })).toBe("Survey");
  });
  it("clips long text", () => {
    expect(clip("abcdef", 4)).toBe("abc…");
    expect(clip("abc", 4)).toBe("abc");
  });
  it("says how a value was read", () => {
    expect(howText(src({ origin: "letterhead" }))).toContain("letterhead");
    expect(howText(src({ ocr: true, conf: 0.9 }))).toBe("Read by OCR from a scanned page (90% sure)");
    expect(howText(src({}))).toBe("Read from the PDF's text layer");
  });
  it("splits a printed line around the value", () => {
    expect(splitHighlight("Claim No: 4471 filed", "4471")).toEqual({ before: "Claim No: ", mid: "4471", after: " filed" });
    expect(splitHighlight("Claim No: 4471", "claim no")?.mid).toBe("Claim No");
    expect(splitHighlight("abc", "x")).toBeNull();
    expect(splitHighlight("abc", null)).toBeNull();
  });
});
