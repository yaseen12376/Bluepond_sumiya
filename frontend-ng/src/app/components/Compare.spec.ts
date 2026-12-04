import { describe, expect, it } from "vitest";
import type { CmpStepT } from "../lib/types";
import { opSign, opWord, qty, stepValue } from "./Compare";

const step = (extra: Partial<CmpStepT>) => ({ label: "x", value: "3", unit: null, qty: false, op: null, printed: null, result: false, ...extra }) as CmpStepT;

describe("Compare helpers", () => {
  it("formats quantities", () => {
    expect(qty(null)).toBe("—");
    expect(qty("1234.567")).toBe("1,234.57");
  });
  it("shows a step as quantity or money", () => {
    expect(stepValue(step({ qty: true, unit: "EA" }))).toBe("3 EA");
    expect(stepValue(step({ value: "199.05" }))).toBe("$199.05");
  });
  it("names operators", () => {
    expect(opSign("-")).toBe("−");
    expect(opWord("×")).toBe("times");
    expect(opSign("?")).toBe("?");
  });
});
