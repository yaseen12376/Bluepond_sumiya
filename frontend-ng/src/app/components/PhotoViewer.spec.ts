import { describe, expect, it } from "vitest";
import type { Observation, PhotoT } from "../lib/types";
import { boxWords, countedBoxes, focusZoom, panelsOf, panelWords, seamsOf, shownGroup, shortName, verdictBody, worstSeverity } from "./PhotoViewer";

const obs = (severity: string, extra: Partial<Observation> = {}) => ({ component: "Wall", damage_type: "stain", severity, bbox: null, ...extra }) as unknown as Observation;
const photo = (extra: Partial<PhotoT> & { observations?: Observation[] } = {}) => {
  const { observations, ...rest } = extra;
  return {
    status: "processed",
    review_status: "unreviewed",
    dismissed: [],
    group: null,
    analysis: { observations: observations ?? [obs("minor"), obs("severe")] },
    ...rest,
  } as unknown as PhotoT;
};

describe("counted boxes and severity", () => {
  it("counts every box of an unreviewed photo and finds the worst severity", () => {
    expect(countedBoxes(photo()).map(([i]) => i)).toEqual([0, 1]);
    expect(worstSeverity(photo())).toBe("severe");
  });
  it("leaves out set-aside boxes and, until accepted, boxes the close-up check could not confirm", () => {
    expect(countedBoxes(photo({ dismissed: [1] })).map(([i]) => i)).toEqual([0]);
    const unsure = photo({ observations: [obs("minor"), obs("severe", { check: "unsure" })] });
    expect(countedBoxes(unsure).map(([i]) => i)).toEqual([0]);
    expect(countedBoxes({ ...unsure, review_status: "accepted" } as PhotoT).map(([i]) => i)).toEqual([0, 1]);
  });
  it("counts nothing on a photo a reviewer said shows no damage", () => {
    expect(countedBoxes(photo({ review_status: "rejected" }))).toEqual([]);
    expect(worstSeverity(photo({ review_status: "rejected" }))).toBeNull();
  });
});

describe("shownGroup", () => {
  it("is reading or failed without an analysis", () => {
    expect(shownGroup({ analysis: null, status: "processing" } as unknown as PhotoT)).toBe("reading");
    expect(shownGroup({ analysis: null, status: "failed" } as unknown as PhotoT)).toBe("failed");
  });
  it("derives the group from the boxes when the API gave none, then applies the reviewer's decision", () => {
    expect(shownGroup(photo())).toBe("damage");
    expect(shownGroup(photo({ observations: [] }))).toBe("context");
    expect(shownGroup(photo({ review_status: "rejected" }))).toBe("context");
    expect(shownGroup(photo({ group: "look" }))).toBe("look");
    expect(shownGroup(photo({ group: "look", review_status: "accepted" }))).toBe("damage");
    expect(shownGroup(photo({ group: "damage", dismissed: [0, 1] }))).toBe("context");
  });
});

describe("words", () => {
  it("drops the group word a pill already says", () => {
    expect(verdictBody("Visible damage: peeling on the ceiling.")).toBe("Peeling on the ceiling.");
    expect(verdictBody("Needs a look: the checks disagree.")).toBe("The checks disagree.");
    expect(verdictBody("No damage visible.")).toBe("No damage visible.");
  });
  it("shortens a long file name in the middle", () => {
    expect(shortName("short.jpg")).toBe("short.jpg");
    const n = shortName("a_very_long_file_name_for_a_photo_of_a_ceiling.jpeg");
    expect(n).toBe("a_very_long_file_nam…ing.jpeg");
  });
  it("says how a box was checked", () => {
    expect(boxWords(obs("minor", { check: "unsure" }))).toBe("Not confirmed close up");
    expect(boxWords(obs("minor", { check: "kept", checked_by: "second" }))).toBe("Confirmed by a second model");
    expect(boxWords(obs("minor", { check: "kept" }))).toBe("Confirmed close up");
    expect(boxWords(obs("minor"))).toBeNull();
  });
  it("words a collage photo's tag", () => {
    expect(panelWords(1, null)).toBe("1 area");
    expect(panelWords(2, null)).toBe("2 areas");
    expect(panelWords(0, "look")).toBe("needs a look");
    expect(panelWords(0, "context")).toBe("no damage seen");
  });
});

describe("focusZoom", () => {
  it("does not zoom without a box", () => {
    expect(focusZoom(null)).toEqual({ s: 1, tx: 0, ty: 0 });
  });
  it("zooms to a small box, never past 4x, and keeps the frame covered", () => {
    const z = focusZoom([0.4, 0.4, 0.41, 0.41]);
    expect(z.s).toBe(4);
    expect(z.tx).toBeLessThanOrEqual(0);
    expect(z.tx).toBeGreaterThanOrEqual(1 - z.s);
    expect(focusZoom([0, 0, 1, 1]).s).toBe(1.25);
  });
});

describe("collage panels and seams", () => {
  const rect = (a: number, b: number, c: number, d: number) => [a, b, c, d];
  it("lists the split's photos in reading order, naming them", () => {
    const a = { observations: [], panels: [{ rect: rect(0, 0, 0.5, 1), group: "damage", name: "left photo" }, { rect: rect(0.5, 0, 1, 1), group: "context", name: "right photo" }] };
    const p = panelsOf(a as unknown as PhotoT["analysis"]);
    expect(p.map((x) => [x.k, x.name])).toEqual([[1, "Left photo"], [2, "Right photo"]]);
  });
  it("rebuilds the list from the boxes of an older reading, and is empty for a single photo", () => {
    const a = {
      observations: [
        { panel: 2, panel_rect: rect(0.5, 0, 1, 1) },
        { panel: 1, panel_rect: rect(0, 0, 0.5, 1) },
      ],
    };
    expect(panelsOf(a as unknown as PhotoT["analysis"]).map((x) => [x.k, x.name])).toEqual([[1, "Photo 1"], [2, "Photo 2"]]);
    expect(panelsOf({ observations: [{ panel: 1, panel_rect: rect(0, 0, 1, 1) }] } as unknown as PhotoT["analysis"])).toEqual([]);
    expect(panelsOf(null)).toEqual([]);
  });
  it("draws one line down the middle of each gutter", () => {
    const panels = [
      { k: 1, rect: rect(0, 0, 0.49, 1), name: "Left", group: null },
      { k: 2, rect: rect(0.51, 0, 1, 1), name: "Right", group: null },
    ];
    const s = seamsOf(panels);
    expect(s.h).toEqual([]);
    expect(s.v).toHaveLength(1);
    expect(s.v[0].at).toBeCloseTo(0.5);
    expect(s.v[0]).toMatchObject({ from: 0, to: 1 });
  });
});
