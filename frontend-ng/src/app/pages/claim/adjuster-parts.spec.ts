import { describe, expect, it } from "vitest";
import type { FindingT } from "../../lib/types";
import type { RowFlag } from "../../lib/types/adjuster";
import { flagTone, grouped, signed, signedPct } from "./adjuster-parts";

const flag = (severity: string) => ({ finding_id: "f", status: "open", severity, title: "", detail: "" }) as RowFlag;
const finding = (category: string | null) => ({ id: category ?? "x", category }) as unknown as FindingT;

describe("signed / signedPct", () => {
  it("shows a real minus sign for a negative amount and a plus for the rest", () => {
    expect(signed("-1500.00")).toBe("−$1,500");
    expect(signed("250")).toBe("+$250");
  });
  it("shows a dash when there is no percentage", () => {
    expect(signedPct(null)).toBe("—");
    expect(signedPct("-4.5")).toBe("−4.5%");
    expect(signedPct("12")).toBe("+12%");
  });
});

describe("flagTone", () => {
  it("is red for high and blocker, amber for the rest, slate with no flag", () => {
    expect(flagTone(flag("high"))).toBe("red");
    expect(flagTone(flag("blocker"))).toBe("red");
    expect(flagTone(flag("medium"))).toBe("amber");
    expect(flagTone(null)).toBe("slate");
  });
});

describe("grouped", () => {
  it("keeps the known groups in order, puts the rest under Other and drops empty groups", () => {
    const g = grouped([finding("reserve"), finding("scope"), finding(null), finding("mystery")]);
    expect(g.map((x) => x.key)).toEqual(["scope", "reserve", "other"]);
    expect(g[2].items).toHaveLength(2);
  });
});
