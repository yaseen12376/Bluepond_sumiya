import { describe, expect, it } from "vitest";
import { dur } from "./Reports";

describe("dur", () => {
  it("shows hours as a short duration", () => {
    expect(dur(null)).toBe("—");
    expect(dur(undefined)).toBe("—");
    expect(dur(0)).toBe("under 1 min");
    expect(dur(0.5)).toBe("30 min");
    expect(dur(5)).toBe("5.0 h");
    expect(dur(47.9)).toBe("47.9 h");
    expect(dur(72)).toBe("3.0 days");
  });
});
