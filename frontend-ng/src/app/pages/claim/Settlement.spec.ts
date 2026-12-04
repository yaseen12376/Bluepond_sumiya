import { describe, expect, it } from "vitest";
import { less, nextStep, type V } from "./Settlement";

const base = {
  locked: false,
  calculation: null,
  payments: [],
  closure: { checklist: [] },
  can: { recommend: true, approve: false, request_payment: false, record_payment: false, close: false, reopen: false, close_without_payment: false, override: false },
  me: { id: "u1" },
};
const view = (o: object) => ({ ...base, ...o }) as unknown as V;

describe("settlement helpers", () => {
  it("shows deductions in brackets", () => {
    expect(less(null)).toBe("—");
    expect(less("0.00")).toBe("$0.00");
    expect(less("125")).toBe("($125.00)");
  });
  it("picks the next step", () => {
    expect(nextStep(view({ locked: true }))).toBeNull();
    expect(nextStep(view({}))).toBe("calculate");
    expect(nextStep(view({ calculation: { status: "draft", stale: false, approvals: [] } }))).toBe("submit");
    expect(nextStep(view({ can: { ...base.can, recommend: false } }))).toBeNull();
  });
});
