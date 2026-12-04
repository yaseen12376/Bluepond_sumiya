import { describe, expect, it } from "vitest";
import { fitOf, focusOf, limitsOf, MAX_S, pos, union, zoomOf } from "./Lens";

describe("Lens geometry", () => {
  it("unions boxes", () => {
    expect(union([[0.1, 0.2, 0.3, 0.4], [0.2, 0.1, 0.5, 0.3]])).toEqual([0.1, 0.1, 0.5, 0.4]);
  });
  it("turns a box into percentages", () => {
    const p = pos([0.1, 0.2, 0.6, 0.7]);
    expect(p.left).toBe("10%");
    expect(p.top).toBe("20%");
    expect(parseFloat(p.width)).toBeCloseTo(50);
    expect(parseFloat(p.height)).toBeCloseTo(50);
  });
  it("fits an image into the box, centred, with a small margin", () => {
    const v = fitOf({ w: 1000, h: 500 }, { w: 500, h: 500 });
    expect(v.s).toBeCloseTo(0.49);
    expect(v.x).toBeCloseTo((500 - 1000 * 0.49) / 2);
    expect(fitOf({ w: 0, h: 0 }, { w: 500, h: 500 })).toEqual({ s: 1, x: 0, y: 0 });
  });
  it("focuses a box without zooming past 4x or below the fit", () => {
    const nat = { w: 1000, h: 1000 };
    const size = { w: 800, h: 600 };
    const tiny = focusOf([0.5, 0.5, 0.501, 0.501], nat, size);
    expect(tiny.s).toBe(4);
    const whole = focusOf([0, 0, 1, 1], nat, size);
    expect(whole.s).toBeCloseTo(fitOf(nat, size).s);
  });
  it("zooms about a point and clamps", () => {
    const v = zoomOf({ s: 1, x: 0, y: 0 }, 2, 100, 50);
    expect(v).toEqual({ s: 2, x: -100, y: -50 });
    expect(zoomOf({ s: 10, x: 0, y: 0 }, 100, 0, 0).s).toBe(MAX_S);
  });
  it("adds a quality note to the limitations", () => {
    expect(limitsOf(["A."], "blurry")).toHaveLength(2);
    expect(limitsOf(undefined, "good")).toEqual([]);
  });
});
