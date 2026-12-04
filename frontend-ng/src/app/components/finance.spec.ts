import { describe, expect, it } from "vitest";
import { flagDecided, isNumText, shownText, signedText } from "./finance";

describe("finance helpers", () => {
  it("signs amounts", () => {
    expect(signedText(null)).toBe("—");
    expect(signedText("")).toBe("—");
    expect(signedText("0.00")).toBe("$0.00");
    expect(signedText("1200")).toBe("+$1,200.00");
    expect(signedText("-788")).toBe("−$788.00");
  });
  it("shows bridge cells", () => {
    expect(isNumText("12.5")).toBe(true);
    expect(isNumText("Not stated")).toBe(false);
    expect(shownText(null)).toBe("—");
    expect(shownText("Not stated")).toBe("Not stated");
    expect(shownText("10")).toBe("$10.00");
  });
  it("words a decided flag", () => {
    expect(flagDecided(undefined)).toBeNull();
    expect(flagDecided("open")).toBeNull();
    expect(flagDecided("under_review")).toBeNull();
    expect(flagDecided("rejected")).toBeTruthy();
  });
});
