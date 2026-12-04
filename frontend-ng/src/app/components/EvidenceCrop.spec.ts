import { describe, expect, it } from "vitest";
import { cropOf } from "./EvidenceCrop";

describe("cropOf", () => {
  it("adds room around a box and stays inside the photo", () => {
    const [x0, y0, x1, y1] = cropOf([0.4, 0.4, 0.6, 0.6], 1.5, 0.35);
    expect(x0).toBeLessThan(0.4);
    expect(x1).toBeGreaterThan(0.6);
    expect(y0).toBeGreaterThanOrEqual(0);
    expect(y1).toBeLessThanOrEqual(1);
  });
  it("slides back inside at an edge instead of cutting the box", () => {
    const [x0, , x1] = cropOf([0, 0.4, 0.1, 0.6], 1, 0.35);
    expect(x0).toBe(0);
    expect(x1).toBeGreaterThan(0.1);
  });
  it("widens a sliver to at least 3:4 on screen", () => {
    const [x0, y0, x1, y1] = cropOf([0.5, 0.2, 0.52, 0.8], 1, 0);
    expect((x1 - x0) / (y1 - y0)).toBeGreaterThanOrEqual(0.74);
  });
  it("keeps a wide strip under 12:5", () => {
    const [x0, y0, x1, y1] = cropOf([0.1, 0.5, 0.9, 0.52], 1, 0);
    expect((x1 - x0) / (y1 - y0)).toBeLessThanOrEqual(2.41);
  });
});
