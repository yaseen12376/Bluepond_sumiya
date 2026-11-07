import { useRef, useState } from "react";
import { CloudUpload } from "lucide-react";
import { cx } from "./ui";

/** What intake reads (backend app/services/intake.sniff). */
const ACCEPT = [
  "application/pdf",
  "image/*",
  ".eml",
  "message/rfc822",
  ".docx",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  ".xlsx",
  ".xlsm",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  ".csv",
  "text/csv",
].join(",");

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
        if (!disabled) onFiles(Array.from(e.dataTransfer.files));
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
          if (f.length) onFiles(f);
        }}
      />
    </div>
  );
}
