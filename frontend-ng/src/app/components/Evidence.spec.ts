import type { Ref } from "../lib/types";
import { boxStyle, cellLabel } from "./Evidence";

const ref = (page: number, cell?: string) => ({ page, cell }) as unknown as Ref;

describe("cellLabel", () => {
  it("names one spreadsheet citation by its cells", () => {
    expect(cellLabel([ref(1, "SOV!A5:K5")])).toBe("SOV!A5:K5");
    expect(cellLabel([ref(1, "SOV!A5:K5"), ref(1, "SOV!A5:K5")])).toBe("SOV!A5:K5");
  });
  it("leaves a long sheet name to the drawer", () => {
    expect(cellLabel([ref(1, "Statement of Values!A5:K5")])).toBe("A5:K5");
  });
  it("is null for pages, mixed cells or nothing", () => {
    expect(cellLabel([ref(3)])).toBeNull();
    expect(cellLabel([ref(1, "A1"), ref(1, "B2")])).toBeNull();
    expect(cellLabel(null)).toBeNull();
  });
});

describe("boxStyle", () => {
  it("turns a fractional box into percentages, padded", () => {
    expect(boxStyle([0.1, 0.2, 0.5, 0.6])).toEqual({ left: "10%", top: "20%", width: "40%", height: "40%" });
    const s = boxStyle([0.1, 0.2, 0.5, 0.6], 0.05);
    expect(parseFloat(s["left"])).toBeCloseTo(5);
    expect(parseFloat(s["width"])).toBeCloseTo(50);
  });
});
