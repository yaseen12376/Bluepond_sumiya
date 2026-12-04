import { uploadKind, uploadProblem } from "./Dropzone";

const file = (name: string, type = "", size = 10) => ({ name, type, size });

describe("uploadKind", () => {
  it("reads the extension first", () => {
    expect(uploadKind(file("estimate.PDF"))).toBe("pdf");
    expect(uploadKind(file("sov.csv", "application/vnd.ms-excel"))).toBe("sheet");
    expect(uploadKind(file("IMG_0001.heic"))).toBe("image");
  });
  it("falls back on the type, and reads a file without an extension as an email", () => {
    expect(uploadKind(file("scan", "application/pdf"))).toBe("pdf");
    expect(uploadKind(file("message"))).toBe("email");
  });
  it("refuses older Office files", () => {
    expect(uploadKind(file("letter.doc"))).toBeNull();
  });
});

describe("uploadProblem", () => {
  it("names why a file is left out", () => {
    expect(uploadProblem(file("a.pdf", "", 0))).toBe("the file is empty");
    expect(uploadProblem(file("a.pdf", "", 61 * 1024 * 1024))).toBe("larger than 60 MB");
    expect(uploadProblem(file("mail.msg"))).toContain("save the email as .eml");
    expect(uploadProblem(file("notes.txt"))).toContain("not a PDF");
    expect(uploadProblem(file("photo.jpg"))).toBeNull();
  });
});
