import { describe, expect, it } from "vitest";
import { less, norm, sharedFor } from "./Financials";

describe("Financials helpers", () => {
  it("shows a deduction in brackets", () => {
    expect(less(null)).toBe("—");
    expect(less("0.00")).toBe("$0.00");
    expect(less("25000")).toBe("($25,000.00)");
  });
  it("normalises a typed amount", () => {
    expect(norm("$1,200.50")).toBe("1200.5");
    expect(norm("0012.00")).toBe("12");
    expect(norm("12.")).toBe("12");
  });
  it("says what a group is checked against", () => {
    expect(sharedFor("price", "E-1")).toBe("Each charge against the estimate E-1");
    expect(sharedFor("price", null)).toBe("Each charge against the estimate");
    expect(sharedFor("nothing", null)).toBeUndefined();
  });
});
