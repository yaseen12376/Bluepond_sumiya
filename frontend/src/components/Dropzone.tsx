import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { CloudUpload } from "lucide-react";
import { Button, cx, toast } from "./ui";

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
        over ? "border-accent bg-accent-soft" : "border-line-2 bg-surface-2/60 hover:border-accent/60 hover:bg-accent-soft/40",
        disabled && "pointer-events-none opacity-60",
      )}
    >
      <CloudUpload className="size-7 text-fg-2" aria-hidden />
      <div className="mt-2 text-sm font-medium text-fg">
        Drop files here or <span className="text-accent underline underline-offset-2">browse</span>
      </div>
      <div className="mt-1 text-xs text-fg-3">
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

/** "Add files": the system file picker, with the same checks as a drop. */
export function AddFiles({
  onFiles,
  disabled,
  loading,
  children,
  title,
}: {
  onFiles: (files: File[]) => void;
  disabled?: boolean;
  loading?: boolean;
  children?: ReactNode;
  title?: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <Button variant="secondary" disabled={disabled} loading={loading} title={title} onClick={() => input.current?.click()}>
        {!loading && <CloudUpload className="size-4" aria-hidden />}
        {children ?? "Add files"}
      </Button>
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
    </>
  );
}

const carriesFiles = (e: DragEvent) => !!e.dataTransfer && Array.from(e.dataTransfer.types).includes("Files");

/** Files dragged anywhere over the window: true while they hover; on drop, onFiles gets the files intake can read.
 *  A drop that a drop zone on the page already took (it calls preventDefault first) is left alone. */
export function useDropAnywhere(onFiles: (files: File[]) => void, enabled: boolean) {
  const [over, setOver] = useState(false);
  const latest = useRef(onFiles);
  useEffect(() => {
    latest.current = onFiles;
  });
  useEffect(() => {
    if (!enabled) return;
    let depth = 0; // dragenter and dragleave fire for every element crossed; the overlay hides when the count is back to 0
    const enter = (e: DragEvent) => {
      if (!carriesFiles(e)) return;
      e.preventDefault();
      depth += 1;
      setOver(true);
    };
    const move = (e: DragEvent) => {
      if (!carriesFiles(e)) return;
      e.preventDefault(); // allows the drop
      if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
    };
    const leave = (e: DragEvent) => {
      if (!carriesFiles(e)) return;
      depth = Math.max(0, depth - 1);
      if (!depth) setOver(false);
    };
    const reset = () => {
      depth = 0;
      setOver(false);
    };
    const drop = (e: DragEvent) => {
      reset();
      if (e.defaultPrevented || !carriesFiles(e)) return;
      e.preventDefault(); // the browser would otherwise open the file in this tab
      const files = Array.from(e.dataTransfer?.files ?? []);
      if (files.length) take(files, latest.current);
    };
    window.addEventListener("dragenter", enter);
    window.addEventListener("dragover", move);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    window.addEventListener("dragend", reset);
    return () => {
      window.removeEventListener("dragenter", enter);
      window.removeEventListener("dragover", move);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
      window.removeEventListener("dragend", reset);
    };
  }, [enabled]);
  return over && enabled;
}

/** What the window shows while files hover over it. */
export function DropOverlay({ show, title, hint }: { show: boolean; title: string; hint?: string }) {
  if (!show) return null;
  return createPortal(
    <div className="anim-fade fixed inset-0 z-[80] bg-[rgb(8_11_17/0.3)] p-4 backdrop-blur-[2px]" role="status" aria-live="polite">
      <div className="pointer-events-none grid size-full place-items-center rounded-2xl border-2 border-dashed border-accent/60 bg-surface/90">
        <div className="text-center">
          <CloudUpload className="mx-auto size-8 text-fg-2" aria-hidden />
          <div className="mt-3 text-[15px] font-semibold text-fg">{title}</div>
          {hint && <div className="mt-1 text-[13px] text-fg-2">{hint}</div>}
        </div>
      </div>
    </div>,
    document.body,
  );
}
