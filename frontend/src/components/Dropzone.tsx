import { useRef, useState } from "react";
import { CloudUpload } from "lucide-react";
import { cx, toast } from "./ui";

/** What intake reads, as the backend decides it (app/services/intake.sniff). The backend checks every file of an upload
 * before it files any, so one file it cannot read would stop the whole upload: such files are left out here, with the
 * reason. The extension decides first, because Windows often gives a file no type, or Excel's type for a .csv. */
export type UploadKind = "pdf" | "image" | "email" | "docx" | "sheet";
const MAX_BYTES = 60 * 1024 * 1024;
const BY_EXT = new Map<string, UploadKind>([
  [".pdf", "pdf"],
  ...[".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".heic", ".heif", ".bmp"].map((e) => [e, "image"] as [string, UploadKind]),
  [".eml", "email"],
  [".docx", "docx"],
  ...[".xlsx", ".xlsm", ".csv", ".tsv"].map((e) => [e, "sheet"] as [string, UploadKind]),
]);
const BY_TYPE = new Map<string, UploadKind>([
  ["application/pdf", "pdf"],
  ...["jpeg", "png", "webp", "tiff", "heic", "heif", "bmp"].map((t) => [`image/${t}`, "image"] as [string, UploadKind]),
  ["message/rfc822", "email"],
  ["application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"],
  ["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "sheet"],
  ["application/vnd.ms-excel.sheet.macroEnabled.12", "sheet"],
  ["text/csv", "sheet"],
  ["text/tab-separated-values", "sheet"],
]);
/** Older Office files: the same advice the backend gives (intake.OLE_HINT). */
const OLD_OFFICE = new Map([
  [".msg", "Outlook .msg files can't be read, so save the email as .eml and upload that"],
  [".doc", "older Word files can't be read, so save it as .docx or PDF"],
  [".xls", "older Excel files can't be read, so save it as .xlsx or .csv"],
]);
const ACCEPT = [...BY_EXT.keys(), ...BY_TYPE.keys()].join(",");

const extOf = (name: string) => {
  const i = name.lastIndexOf(".");
  return i > 0 ? name.slice(i).toLowerCase() : "";
};

/** pdf | image | email | docx | sheet, or null for a file intake cannot read. */
export function uploadKind(f: File): UploadKind | null {
  const ext = extOf(f.name);
  if (OLD_OFFICE.has(ext)) return null;
  return BY_EXT.get(ext) ?? BY_TYPE.get(f.type) ?? (ext ? null : "email"); // no extension: read as an email if it has email headers
}

/** Why intake cannot take this file, or null when it can. */
export function uploadProblem(f: File): string | null {
  if (!f.size) return "the file is empty";
  if (f.size > MAX_BYTES) return "larger than 60 MB";
  const old = OLD_OFFICE.get(extOf(f.name));
  if (old) return old;
  return uploadKind(f) ? null : "not a PDF, image, email (.eml), Word file (.docx) or spreadsheet (.xlsx, .csv)";
}

/** Passes on the files intake can read; says which were left out and why. */
function take(files: File[], onFiles: (files: File[]) => void) {
  const skipped = new Map<string, string[]>();
  const ok: File[] = [];
  for (const f of files) {
    const why = uploadProblem(f);
    if (why) skipped.set(why, [...(skipped.get(why) ?? []), f.name]);
    else ok.push(f);
  }
  if (skipped.size) toast([...skipped].map(([why, names]) => `Skipped ${names.join(", ")}: ${why}`).join(". "), "error");
  if (ok.length) onFiles(ok);
}

export function Dropzone({ onFiles, disabled, compact }: { onFiles: (files: File[]) => void; disabled?: boolean; compact?: boolean }) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const pick = () => !disabled && input.current?.click();
  return (
    <div
      role="button"
      tabIndex={0}
      aria-disabled={disabled}
      onClick={pick}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), pick())}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        if (!disabled) take(Array.from(e.dataTransfer.files), onFiles);
      }}
      className={cx(
        "flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 text-center transition",
        compact ? "py-5" : "py-9",
        over ? "border-brand-500 bg-brand-50" : "border-slate-300 bg-slate-50/60 hover:border-brand-400 hover:bg-brand-50/40",
        disabled && "pointer-events-none opacity-60",
      )}
    >
      <CloudUpload className="size-8 text-brand-600" />
      <div className="mt-2 text-sm font-medium text-slate-700">
        Drag and drop files here or <span className="text-brand-600 underline">browse</span>
      </div>
      <div className="mt-1 text-xs text-slate-500">
        PDF, images, emails (.eml), Word (.docx) or spreadsheets (.xlsx, .csv) · up to 60 MB each
      </div>
      <input
        ref={input}
        type="file"
        multiple
        hidden
        accept={ACCEPT}
        onChange={(e) => {
          const f = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (f.length) take(f, onFiles);
        }}
      />
    </div>
  );
}
