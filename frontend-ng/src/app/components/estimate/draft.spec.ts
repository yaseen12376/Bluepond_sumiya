import type { EstDraft, EstLineT } from "../../lib/types/estimate";
import { applyEdit, applyToggle, draftCount, EMPTY, EstDraftApi, viewOf } from "./draft";

const line = (id: string, extra: Partial<EstLineT> = {}) =>
  ({ output_id: id, qty: "2", total: "10.00", description: "Paint", excluded: false, ...extra }) as unknown as EstLineT;

describe("applyEdit", () => {
  it("stages a changed cell, trimmed, and keeps the line's other cells", () => {
    const d = applyEdit(EMPTY, line("a"), { qty: " 3 " });
    expect(d.edits).toEqual({ a: { qty: "3" } });
    expect(applyEdit(d, line("a"), { total: "12.00" }).edits).toEqual({ a: { qty: "3", total: "12.00" } });
  });
  it("drops a cell set back to the extracted value, and the line when none is left", () => {
    const d = applyEdit(EMPTY, line("a"), { qty: "3" });
    expect(applyEdit(d, line("a"), { qty: "2" }).edits).toEqual({});
  });
  it("does not touch the draft it was given", () => {
    applyEdit(EMPTY, line("a"), { qty: "3" });
    expect(EMPTY.edits).toEqual({});
  });
});

describe("applyToggle", () => {
  it("stages a set-aside and takes it back on the second press", () => {
    const d = applyToggle(EMPTY, line("a"));
    expect(d.excluded).toEqual({ a: true });
    expect(applyToggle(d, line("a")).excluded).toEqual({});
  });
  it("puts back a line the server has set aside, and undoes that too", () => {
    const l = line("a", { excluded: true });
    const d = applyToggle(EMPTY, l);
    expect(d.excluded).toEqual({ a: false });
    expect(applyToggle(d, l).excluded).toEqual({});
  });
});

describe("draftCount and viewOf", () => {
  it("counts cells, set-asides and findings", () => {
    const d: EstDraft = { edits: { a: { qty: "3", total: "1" } }, excluded: { b: true }, findings: [{ title: "t", detail: "", severity: "low", output_id: null }] };
    expect(draftCount(d)).toBe(4);
  });
  it("shows the staged values over the server's", () => {
    const d = applyToggle(applyEdit(EMPTY, line("a"), { qty: "3" }), line("a"));
    const v = viewOf(d, line("a"));
    expect([v.qty, v.excluded, v.staged, v.stagedExcluded]).toEqual(["3", true, ["qty"], true]);
  });
});

describe("EstDraftApi", () => {
  it("stages, counts, finds by id and clears", () => {
    const lines = [line("a"), line("b")];
    const api = new EstDraftApi(() => lines);
    api.setEdit(lines[0], { qty: "9" });
    api.toggleExclude(lines[1]);
    api.addFinding({ title: "x", detail: "", severity: "info", output_id: "a" });
    expect(api.count()).toBe(3);
    expect(api.byId().get("b")).toBe(lines[1]);
    api.dropFinding(0);
    expect(api.count()).toBe(2);
    api.clear();
    expect(api.count()).toBe(0);
  });
});
