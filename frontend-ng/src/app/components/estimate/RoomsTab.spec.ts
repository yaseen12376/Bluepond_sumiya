import { describe, expect, it } from "vitest";
import type { RoomCardT, RoomCellT, RoomFlagT, RoomLineT, RoomPhotoNoteT } from "../../lib/types/rooms";
import { itemLabel, lineLabel, photoWhere, roomRight, unsureCells } from "./RoomsTab";

const line = (over: Partial<RoomLineT>) => ({ i: 2, code: null, row: null, ...over }) as RoomLineT;
const cell = (item: string, verdict: RoomCellT["verdict"], codes: string[], by: string | null = null) =>
  ({ item, name: item, verdict, why: null, checks: codes.map((code) => ({ code, by, key: null })) }) as unknown as RoomCellT;
const flag = (open: boolean) => ({ key: open ? "a" : "b", open }) as RoomFlagT;
const card = (over: Partial<RoomCardT>) =>
  ({ cells: [], flags: [], matched: [], not_described: [], at_stake: "0", state: "checked", ...over }) as unknown as RoomCardT;
const photo = (over: Partial<RoomPhotoNoteT>, source: Partial<RoomPhotoNoteT["source"]>) =>
  ({ side: "estimate", view_label: "", ...over, source: { page: null, caption: null, ...source } }) as RoomPhotoNoteT;

describe("itemLabel / lineLabel", () => {
  it("names an item in title case, and 'Item' when it has no name", () => {
    expect(itemLabel("ceiling_fan")).toBe("Ceiling Fan");
    expect(itemLabel(null)).toBe("Item");
    expect(itemLabel(" _ ")).toBe("Item");
  });
  it("cites a line by its code, else its row, else its place in the list", () => {
    expect(lineLabel(line({ code: "DRY12" }))).toBe("Line DRY12");
    expect(lineLabel(line({ row: 7 }))).toBe("Row 7");
    expect(lineLabel(line({}))).toBe("Line 3");
  });
});

describe("photoWhere", () => {
  it("joins the caption, the document and page, and the view", () => {
    expect(photoWhere(photo({ view_label: "Whole room" }, { caption: "Kitchen", page: 4 }))).toBe("Kitchen · Estimate, page 4 · Whole room");
  });
  it("says 'Photo' without a caption and leaves out a missing page and view", () => {
    expect(photoWhere(photo({ side: "report" }, {}))).toBe("Photo · Adjuster report");
  });
});

describe("unsureCells", () => {
  const notDescribed = cell("vanity", "cannot_tell", ["ROOM.not_described"]);
  const unsure = cell("tile", "cannot_tell", ["ROOM.scope"]);
  it("leaves out, in a matched room, an item the report never describes (it has its own line)", () => {
    const c = card({ cells: [notDescribed, unsure, cell("paint", "consistent", [])], matched: [{ estimate: "e", report: "r", report_name: null }], not_described: ["vanity"] });
    expect(unsureCells(c).map((x) => x.item)).toEqual(["tile"]);
  });
  it("keeps it in a room the report does not pair, where no such line shows", () => {
    const c = card({ cells: [notDescribed, unsure], not_described: ["vanity"] });
    expect(unsureCells(c).map((x) => x.item)).toEqual(["vanity", "tile"]);
  });
});

describe("roomRight", () => {
  it("counts open flags and what is at stake first", () => {
    expect(roomRight(card({ flags: [flag(true), flag(true), flag(false)], at_stake: "1250.5", state: "open" }))).toBe("2 flags · $1,250.50 at stake");
  });
  it("names the items another check raises, then the pair prompt, then decided flags, then checked items", () => {
    const by = cell("vanity", "cannot_tell", ["ROOM.scope"], "EST.duplicate");
    expect(roomRight(card({ state: "elsewhere", cells: [by, cell("tile", "consistent", [])] }))).toBe("Vanity");
    expect(roomRight(card({ state: "pair" }))).toBe("Pair to compare");
    expect(roomRight(card({ state: "decided", flags: [flag(false)] }))).toBe("1 flag decided");
    expect(roomRight(card({ cells: [cell("a", "consistent", []), cell("b", "consistent", [])] }))).toBe("2 items checked");
  });
});
