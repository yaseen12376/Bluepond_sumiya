import type { EtaT, JobT } from "../lib/types";
import { etaText, foldRulePasses, isActive } from "./jobs";

const eta = (seconds: number, extra: Partial<EtaT> = {}) => ({ seconds, steps: 3, unknown: 0, rates: {}, ...extra }) as unknown as EtaT;
const job = (id: number, kind: string, status: string) => ({ id, kind, status }) as unknown as JobT;

describe("etaText", () => {
  it("says nothing without an estimate", () => {
    expect(etaText(undefined)).toBeNull();
    expect(etaText(eta(0, { steps: 0 }))).toBeNull();
    expect(etaText(eta(0, { unknown: 2 }))).toBeNull();
  });
  it("words short, minute and hour estimates", () => {
    expect(etaText(eta(30))).toBe("under a minute left");
    expect(etaText(eta(12 * 60))).toBe("about 12 min left");
    expect(etaText(eta(119 * 60))).toBe("about 2 h left");
    expect(etaText(eta(100 * 60))).toBe("about 1 h 40 min left");
  });
  it("reads as work, not a countdown, while paused", () => {
    expect(etaText(eta(12 * 60), true)).toBe("about 12 min of work");
  });
});

describe("foldRulePasses", () => {
  it("folds back-to-back finished rule passes", () => {
    const rows = foldRulePasses([job(5, "crosscheck", "done"), job(4, "crosscheck", "done"), job(3, "extract", "done"), job(2, "crosscheck", "done")]);
    expect(rows.map((r) => [r.job.id, r.runs])).toEqual([
      [5, 2],
      [3, 1],
      [2, 1],
    ]);
  });
  it("keeps an active pass apart", () => {
    const rows = foldRulePasses([job(2, "crosscheck", "done"), job(1, "crosscheck", "running")]);
    expect(rows).toHaveLength(2);
    expect(isActive(rows[1].job)).toBe(true);
  });
});
