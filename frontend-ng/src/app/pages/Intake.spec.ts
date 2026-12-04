import { cleanAmount, localToday, validate, type Form } from "./Intake";

const blank = (p: Partial<Form> = {}): Form => ({
  id: "",
  policy_number: "",
  insured_name: "",
  property_address: "",
  loss_date: "",
  loss_type: "",
  cause_of_loss: "",
  reported_date: "",
  reported_amount: "",
  property_type: "Commercial",
  carrier: "",
  priority: "normal",
  description: "",
  contact_name: "",
  contact_phone: "",
  contact_email: "",
  ...p,
});

describe("cleanAmount", () => {
  it("drops dollar signs, commas and spaces", () => {
    expect(cleanAmount("$185,000.00")).toBe("185000.00");
    expect(cleanAmount(" 1 200 ")).toBe("1200");
  });
});

describe("validate", () => {
  it("asks for the five required fields when creating, none for a draft", () => {
    expect(Object.keys(validate(blank(), true)).sort()).toEqual(["insured_name", "loss_date", "loss_type", "policy_number", "property_address"]);
    expect(validate(blank(), false)).toEqual({});
  });
  it("refuses a date of loss in the future and a report before the loss", () => {
    expect(validate(blank({ loss_date: "2999-01-01" }), false).loss_date).toBe("The date of loss cannot be in the future");
    expect(validate(blank({ loss_date: "2026-03-05", reported_date: "2026-03-01" }), false).reported_date).toBe("Reported before the date of loss");
    expect(validate(blank({ loss_date: "2026-03-05", reported_date: localToday() }), false)).toEqual({});
  });
  it("checks the amount and the email", () => {
    expect(validate(blank({ reported_amount: "185,000.00" }), false)).toEqual({});
    expect(validate(blank({ reported_amount: "about 5" }), false).reported_amount).toBe("Use a number such as 185000 or 185,000.00");
    expect(validate(blank({ contact_email: "nope" }), false).contact_email).toBe("Check the email address");
    expect(validate(blank({ contact_email: "a@b.co" }), false)).toEqual({});
  });
});
