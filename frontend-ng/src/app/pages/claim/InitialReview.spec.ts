import { fmtDate, pagesText } from "./InitialReview";

describe("pagesText", () => {
  it("names one page or a range", () => {
    expect(pagesText([2, 2])).toBe("p.2");
    expect(pagesText([2, 5])).toBe("pp.2–5");
  });
});

describe("fmtDate", () => {
  it("prints a date, or hands back what it cannot read", () => {
    expect(fmtDate(null)).toBeNull();
    expect(fmtDate("2026-03-05")).toBe("Mar 5, 2026");
    expect(fmtDate("soon")).toBe("soon");
  });
});
