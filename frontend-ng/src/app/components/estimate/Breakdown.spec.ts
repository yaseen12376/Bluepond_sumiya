import type { EstLineT } from "../../lib/types/estimate";
import { isUnsure, unsureWhy } from "./Breakdown";

const line = (x: Partial<EstLineT>) => ({ output_id: "a", excluded: false, arith_ok: null, ...x }) as unknown as EstLineT;

describe("unsureWhy", () => {
  it("says nothing for a line that adds up", () => {
    expect(unsureWhy(line({}))).toEqual([]);
  });
  it("names the arithmetic and the amounts not printed where the line points", () => {
    const why = unsureWhy(line({ arith_ok: false, printed: { qty: false, total: false, unit_price: true } }));
    expect(why).toEqual(["quantity × unit price does not give the total", "the quantity and total are not printed where the line points"]);
  });
  it("falls back to the reader's own doubt only when nothing else explains it", () => {
    expect(unsureWhy(line({ needs_review: true }))).toEqual(["the reader was not sure of this row"]);
    expect(unsureWhy(line({ needs_review: true, arith_ok: false }))).toHaveLength(1);
  });
});

describe("isUnsure", () => {
  it("leaves out a line that is set aside", () => {
    expect(isUnsure(line({ arith_ok: false }))).toBe(true);
    expect(isUnsure(line({ arith_ok: false, excluded: true }))).toBe(false);
  });
});
