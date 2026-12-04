import { pagesLabel } from "./AllLines";

describe("pagesLabel", () => {
  it("words one page and a run of pages", () => {
    expect(pagesLabel([34])).toBe("Page 34");
    expect(pagesLabel([29, 30, 31, 32, 33, 34])).toBe("Pages 29–34");
  });
  it("splits runs, sorts and drops repeats", () => {
    expect(pagesLabel([10, 5, 9, 5])).toBe("Pages 5, 9–10");
  });
});
