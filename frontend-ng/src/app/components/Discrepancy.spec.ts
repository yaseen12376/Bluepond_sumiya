import { describe, expect, it } from "vitest";
import type { DiscPhotoT, DiscViewT } from "../lib/types/discrepancies";
import { discAnswer, photoFacts, share } from "./Discrepancy";

const photo = (extra: Partial<DiscPhotoT>) => ({ document_id: "d", box: null, severity: null, item_box: null, share: null, whole: null, item: null, ...extra }) as DiscPhotoT;
const view = (counts: Partial<DiscViewT["counts"]>) =>
  ({ counts: { photo_text: 0, text_text: 0, open: 0, decided: 0, open_findings: 0, decided_findings: 0, ...counts } }) as DiscViewT;

describe("Discrepancy helpers", () => {
  it("words a share", () => {
    expect(share(0.004)).toBe("under 1%");
    expect(share(0.042)).toBe("about 4%");
  });
  it("lists a photo's facts", () => {
    expect(photoFacts(photo({}))).toEqual([]);
    expect(photoFacts(photo({ severity: "minor", share: 0.04, whole: true, item: "door" }))).toEqual(["Minor damage", "about 4% of the door", "whole door in frame"]);
    expect(photoFacts(photo({ whole: false }))).toEqual(["only part of the item in frame"]);
  });
  it("answers in one line", () => {
    expect(discAnswer(view({ photo_text: 1, text_text: 2, open_findings: 3, decided_findings: 0 }))).toBe("1 photo differs from the file · 2 differences between documents · 0 of 3 decided");
    expect(discAnswer(view({ photo_text: 2, open_findings: 1, decided_findings: 1 }))).toBe("2 photos differ from the file · 1 of 2 decided");
  });
});
