import type { DocDetail, FieldT } from "../../lib/types";
import { boxesFor, clamp, findMatches, ownRefs, statusLine } from "./DocumentView";

type Pg = DocDetail["page_list"][number];
const line = (id: string, text: string, bbox = [0.1, 0.1, 0.2, 0.2]) => ({ id, page: 1, text, bbox, conf: null });
const page = (number: number, lines: ReturnType<typeof line>[]): Pg => ({ number, width: 100, height: 100, source: "pdf", image: "", lines });
const field = (refs: FieldT["refs"]) => ({ refs }) as unknown as FieldT;

describe("clamp", () => {
  it("keeps a page number inside the file", () => {
    expect(clamp(0, 1, 4)).toBe(1);
    expect(clamp(9, 1, 4)).toBe(4);
    expect(clamp(3, 1, 4)).toBe(3);
  });
});

describe("findMatches", () => {
  const pages = [page(1, [line("l1", "Policy number PN-1"), line("l2", "Insured")]), page(2, [line("l3", "policy period")])];
  it("needs two letters and ignores case", () => {
    expect(findMatches(pages, "p")).toEqual([]);
    expect(findMatches(pages, " POLICY ").map((m) => [m.page, m.line.id])).toEqual([
      [1, "l1"],
      [2, "l3"],
    ]);
  });
});

describe("boxesFor", () => {
  const pg = page(1, [line("l1", "a", [0, 0, 0.5, 0.1]), line("l2", "b", [0, 0.2, 0.5, 0.3])]);
  it("boxes the cited lines on this page, or the cited box", () => {
    expect(boxesFor(field([{ document_id: "d", page: 1, lines: ["l2"] }]), pg, 1, "d")).toEqual([[0, 0.2, 0.5, 0.3]]);
    expect(boxesFor(field([{ document_id: "d", page: 1, bbox: [0.1, 0.1, 0.2, 0.2] }]), pg, 1, "d")).toEqual([[0.1, 0.1, 0.2, 0.2]]);
    expect(boxesFor(field([{ document_id: "d", page: 2, lines: ["l1"] }]), pg, 1, "d")).toEqual([]);
    expect(boxesFor(null, pg, 1, "d")).toEqual([]);
  });
  it("leaves out refs into other documents", () => {
    const f = field([{ document_id: "other", page: 1, lines: ["l1"] }, { document_id: "d", page: 1, lines: ["l2"] }]);
    expect(ownRefs(f, "d")).toHaveLength(1);
    expect(boxesFor(f, pg, 1, "d")).toHaveLength(1);
  });
});

describe("statusLine", () => {
  it("joins the page count and the reading state", () => {
    expect(statusLine({ pages: 1, status: "processed" } as DocDetail)).toBe("1 page");
    expect(statusLine({ pages: 3, status: "processing" } as DocDetail)).toBe("3 pages · Being read");
    expect(statusLine({ pages: 3, status: "weird_state" } as DocDetail)).toBe("3 pages · Weird State");
    expect(statusLine({ is_segment: true, page_from: 2, page_to: 4, pages: 3, status: "processed" } as DocDetail)).toBe("pp. 2–4 of the file");
  });
});
