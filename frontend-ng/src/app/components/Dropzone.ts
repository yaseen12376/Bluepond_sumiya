import {
  booleanAttribute,
  Component,
  computed,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  Injector,
  input,
  output,
  signal,
  TemplateRef,
  untracked,
  viewChild,
  ViewContainerRef,
  type Signal,
} from "@angular/core";
import type { OverlayRef } from "@angular/cdk/overlay";
import { LucideCloudUpload } from "@lucide/angular";
import { openLayer } from "../core/overlay";
import { toast } from "../core/toast";
import { Button } from "../ui/button";
import { cx } from "../ui/cx";

/* frontend/src/components/Dropzone.tsx */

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
export const ACCEPT = [...BY_EXT.keys(), ...BY_TYPE.keys()].join(",");

const extOf = (name: string) => {
  const i = name.lastIndexOf(".");
  return i > 0 ? name.slice(i).toLowerCase() : "";
};

/** pdf | image | email | docx | sheet, or null for a file intake cannot read. */
export function uploadKind(f: Pick<File, "name" | "type">): UploadKind | null {
  const ext = extOf(f.name);
  if (OLD_OFFICE.has(ext)) return null;
  return BY_EXT.get(ext) ?? BY_TYPE.get(f.type) ?? (ext ? null : "email"); // no extension: read as an email if it has email headers
}

/** Why intake cannot take this file, or null when it can. */
export function uploadProblem(f: Pick<File, "name" | "type" | "size">): string | null {
  if (!f.size) return "the file is empty";
  if (f.size > MAX_BYTES) return "larger than 60 MB";
  const old = OLD_OFFICE.get(extOf(f.name));
  if (old) return old;
  return uploadKind(f) ? null : "not a PDF, image, email (.eml), Word file (.docx) or spreadsheet (.xlsx, .csv)";
}

/** Passes on the files intake can read; says which were left out and why. */
export function takeFiles(files: File[], onFiles: (files: File[]) => void) {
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

/** The files a file input picked, cleared so the same file can be picked again. */
function picked(e: Event): File[] {
  const el = e.target as HTMLInputElement;
  const f = Array.from(el.files ?? []);
  el.value = "";
  return f;
}

/** A drop zone that is also a button (click, Enter or Space opens the file picker).
 * <ui-dropzone [compact]="true" (files)="up.mutate($event)" /> */
@Component({
  selector: "ui-dropzone",
  imports: [LucideCloudUpload],
  host: {
    role: "button",
    tabindex: "0",
    "[attr.aria-disabled]": "disabled() || null",
    "[class]": "cls()",
    "(click)": "pick()",
    "(keydown)": "key($event)",
    "(dragover)": "$event.preventDefault(); over.set(true)",
    "(dragleave)": "over.set(false)",
    "(drop)": "dropped($event)",
  },
  template: `
    <svg lucideCloudUpload class="size-7 text-fg-2" aria-hidden="true"></svg>
    <div class="mt-2 text-sm font-medium text-fg">Drop files here or <span class="text-accent underline underline-offset-2">browse</span></div>
    <div class="mt-1 text-xs text-fg-3">PDF, images, emails (.eml), Word (.docx) or spreadsheets (.xlsx, .csv) · up to 60 MB each</div>
    <input #input type="file" multiple hidden [accept]="accept" (change)="chosen($event)" (click)="$event.stopPropagation()" />
  `,
})
export class Dropzone {
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly compact = input(false, { transform: booleanAttribute });
  readonly files = output<File[]>();
  protected readonly accept = ACCEPT;
  protected readonly over = signal(false);
  private readonly input = viewChild.required<ElementRef<HTMLInputElement>>("input");
  protected readonly cls = computed(() =>
    cx(
      "flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 text-center transition",
      this.compact() ? "py-5" : "py-9",
      this.over() ? "border-accent bg-accent-soft" : "border-line-2 bg-surface-2/60 hover:border-accent/60 hover:bg-accent-soft/40",
      this.disabled() && "pointer-events-none opacity-60",
    ),
  );
  protected pick() {
    if (!this.disabled()) this.input().nativeElement.click();
  }
  protected key(e: KeyboardEvent) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      this.pick();
    }
  }
  protected dropped(e: DragEvent) {
    e.preventDefault();
    this.over.set(false);
    if (!this.disabled()) takeFiles(Array.from(e.dataTransfer?.files ?? []), (f) => this.files.emit(f));
  }
  protected chosen(e: Event) {
    const f = picked(e);
    if (f.length) takeFiles(f, (x) => this.files.emit(x));
  }
}

/** "Add files": the system file picker, with the same checks as a drop. The projected content is the label (default
 * "Add files"). The host takes no room (React rendered a fragment: the button and its hidden input).
 * <ui-add-files [loading]="up.isPending()" title="…" (files)="up.mutate($event)">Upload</ui-add-files> */
@Component({
  selector: "ui-add-files",
  imports: [Button, LucideCloudUpload],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <button uiButton variant="secondary" [disabled]="disabled()" [loading]="loading()" [attr.title]="title() ?? null" (click)="input.click()">
      @if (!loading()) {<svg lucideCloudUpload class="size-4" aria-hidden="true"></svg>}
      <ng-content>Add files</ng-content>
    </button>
    <input #input type="file" multiple hidden [accept]="accept" (change)="chosen($event)" />
  `,
})
export class AddFiles {
  readonly disabled = input(false, { transform: booleanAttribute });
  readonly loading = input(false, { transform: booleanAttribute });
  readonly title = input<string>();
  readonly files = output<File[]>();
  protected readonly accept = ACCEPT;
  protected chosen(e: Event) {
    const f = picked(e);
    if (f.length) takeFiles(f, (x) => this.files.emit(x));
  }
}

const carriesFiles = (e: DragEvent) => !!e.dataTransfer && Array.from(e.dataTransfer.types).includes("Files");

/** React useDropAnywhere: files dragged anywhere over the window. True while they hover; on drop, `onFiles` gets the files
 * intake can read. A drop that a drop zone on the page already took (it calls preventDefault first) is left alone.
 * Call it in a field initializer. */
export function injectDropAnywhere(onFiles: (files: File[]) => void, enabled: () => boolean): Signal<boolean> {
  const over = signal(false);
  effect((onCleanup) => {
    if (!enabled()) return;
    let depth = 0; // dragenter and dragleave fire for every element crossed; the overlay hides when the count is back to 0
    const enter = (e: DragEvent) => {
      if (!carriesFiles(e)) return;
      e.preventDefault();
      depth += 1;
      over.set(true);
    };
    const move = (e: DragEvent) => {
      if (!carriesFiles(e)) return;
      e.preventDefault(); // allows the drop
      if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
    };
    const leave = (e: DragEvent) => {
      if (!carriesFiles(e)) return;
      depth = Math.max(0, depth - 1);
      if (!depth) over.set(false);
    };
    const reset = () => {
      depth = 0;
      over.set(false);
    };
    const drop = (e: DragEvent) => {
      reset();
      if (e.defaultPrevented || !carriesFiles(e)) return;
      e.preventDefault(); // the browser would otherwise open the file in this tab
      const files = Array.from(e.dataTransfer?.files ?? []);
      if (files.length) untracked(() => takeFiles(files, onFiles));
    };
    window.addEventListener("dragenter", enter);
    window.addEventListener("dragover", move);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    window.addEventListener("dragend", reset);
    onCleanup(() => {
      window.removeEventListener("dragenter", enter);
      window.removeEventListener("dragover", move);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
      window.removeEventListener("dragend", reset);
    });
  });
  return computed(() => over() && enabled());
}

/** What the window shows while files hover over it (React portalled it to <body> at z-[80]; here a CDK overlay layer).
 * <ui-drop-overlay [show]="dropping()" title="Drop to add to CLM-1" hint="…" /> */
@Component({
  selector: "ui-drop-overlay",
  imports: [LucideCloudUpload],
  host: { class: "hidden", "[attr.title]": "null" },
  template: `
    <ng-template #tpl>
      <div class="anim-fade fixed inset-0 z-[80] bg-[rgb(8_11_17/0.3)] p-4 backdrop-blur-[2px]" role="status" aria-live="polite">
        <div class="pointer-events-none grid size-full place-items-center rounded-2xl border-2 border-dashed border-accent/60 bg-surface/90">
          <div class="text-center">
            <svg lucideCloudUpload class="mx-auto size-8 text-fg-2" aria-hidden="true"></svg>
            <div class="mt-3 text-[15px] font-semibold text-fg">{{ title() }}</div>
            @if (hint()) {<div class="mt-1 text-[13px] text-fg-2">{{ hint() }}</div>}
          </div>
        </div>
      </div>
    </ng-template>
  `,
})
export class DropOverlay {
  readonly show = input(false, { transform: booleanAttribute });
  readonly title = input.required<string>();
  readonly hint = input<string>();
  private readonly tpl = viewChild.required<TemplateRef<unknown>>("tpl");

  constructor() {
    const injector = inject(Injector);
    const vcr = inject(ViewContainerRef);
    let ref: OverlayRef | null = null;
    effect(() => {
      const on = this.show();
      const t = this.tpl();
      untracked(() => {
        if (on && !ref) ref = openLayer(injector, vcr, t, 80);
        else if (!on && ref) {
          ref.dispose();
          ref = null;
        }
      });
    });
    inject(DestroyRef).onDestroy(() => ref?.dispose());
  }
}
