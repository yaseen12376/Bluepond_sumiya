import type { DocT, JobT } from "../../lib/types";
import { emailOf, facts, groupEntries, metaText, noteKind, partPages, progressOf, readingOf } from "./Documents";

const doc = (p: Partial<DocT>) =>
  ({ id: "d1", filename: "a.pdf", kind: "pdf", pages: 2, status: "processed", doc_type: "invoice", doc_type_label: "Invoice", size: 2048, uploaded_at: "2026-11-01T10:00:00", ...p }) as unknown as DocT;

describe("partPages", () => {
  it("names a part's pages", () => {
    expect(partPages({ page_from: null, page_to: null })).toBe("");
    expect(partPages({ page_from: 4, page_to: 4 })).toBe("p. 4");
    expect(partPages({ page_from: 12, page_to: 30 })).toBe("pp. 12–30");
  });
});

describe("metaText", () => {
  it("says the type and the page count", () => {
    expect(metaText(doc({}))).toBe("Invoice · 2 pages");
    expect(metaText(doc({ pages: 1 }), undefined, false)).toBe("Invoice");
  });
  it("names a part's pages in its packet", () => {
    const part = doc({ is_segment: true, page_from: 3, page_to: 5 });
    expect(metaText(part, doc({ filename: "packet.pdf" }))).toBe("Invoice · pp. 3–5 of packet.pdf");
  });
});

describe("progressOf and noteKind", () => {
  it("shows the step a queued or running file is at", () => {
    const p = progressOf(doc({ status: "processing" }), { label: "Reading text", step: 2, running: true }, undefined);
    expect(p).toEqual({ value: 0.5, running: true, text: "Reading text · step 2 of 3" });
    expect(progressOf(doc({ status: "uploaded" }), undefined, undefined)?.text).toBe("Queued · step 1 of 3");
  });
  it("shows the photos read so far", () => {
    expect(progressOf(doc({}), undefined, { n: 4, busy: 1, href: "" })).toEqual({ value: 0.75, running: true, text: "Reading its photos · 3 of 4 done" });
    expect(progressOf(doc({}), undefined, undefined)).toBeNull();
  });
  it("picks the one note a file needs", () => {
    expect(noteKind(doc({}), null)).toBeNull();
    expect(noteKind(doc({ status: "failed" }), null)).toBe("failed");
    expect(noteKind(doc({ status: "duplicate" }), null)).toBe("duplicate");
    expect(noteKind(doc({ classification_needs_review: true }), null)).toBe("check");
    expect(noteKind(doc({ classification_needs_review: true }), { value: 0.2, running: true, text: "x" })).toBe("progress");
  });
});

describe("readingOf", () => {
  it("lets a running step win over a queued one", () => {
    const j = (id: number, kind: string, status: string) => ({ id, kind, status, document_id: "d1" }) as unknown as JobT;
    const m = readingOf([j(1, "classify", "queued"), j(2, "ingest", "running"), j(3, "extract", "queued")]);
    expect(m.get("d1")).toMatchObject({ step: 1, running: true });
  });
});

describe("facts", () => {
  it("lists how the file was read and when it arrived", () => {
    const t = facts(doc({ machine_doc_type: "invoice", doc_type_confidence: 0.912, ocr_used: true }));
    expect(t).toContain("AI read it as Invoice, 91%");
    expect(t).toContain("Text read by OCR");
    expect(t).toContain("2 KB, uploaded");
  });
});

describe("emailOf and groupEntries", () => {
  const email = doc({ id: "e1", filename: "mail.eml", kind: "email", doc_type_label: "Email" });
  const a = doc({ id: "a1", filename: "estimate.pdf", parent_id: "e1" });
  const b = doc({ id: "b1", filename: "photo.jpg", parent_id: "e1", doc_type_label: "Photo" });
  const solo = doc({ id: "s1", filename: "policy.pdf", doc_type_label: "Policy" });
  const all = [email, a, b, solo];
  const byId = new Map(all.map((d) => [d.id, d]));

  it("finds the email above an attachment", () => {
    expect(emailOf(a, byId)?.id).toBe("e1");
    expect(emailOf(solo, byId)).toBeNull();
  });
  it("keeps an email with the files that came with it", () => {
    const e = groupEntries(all, byId, "", "");
    expect(e).toHaveLength(2);
    expect(e[0]).toMatchObject({ kind: "email", total: 3 });
    expect(e[1]).toMatchObject({ kind: "doc" });
  });
  it("filters each file by type and by search", () => {
    const byType = groupEntries(all, byId, "Photo", "");
    expect(byType).toHaveLength(1);
    expect(byType[0]).toMatchObject({ kind: "email", items: [b], total: 3 });
    expect(groupEntries(all, byId, "", "policy")).toHaveLength(1);
    expect(groupEntries(all, byId, "", "nothing")).toHaveLength(0);
  });
});
