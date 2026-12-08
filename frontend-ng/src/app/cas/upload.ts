import { Component, inject, input, output, signal } from "@angular/core";
import { QueryClient } from "@tanstack/angular-query";
import { Router } from "@angular/router";
import { api } from "../lib/api";
import { CasIcon } from "./icons";
import { CasModal, errText, Toasts } from "./ui";

/* The prototype's New Claim / Upload Documents modal on POST /api/intake/bulk: the claim number is the only thing
 * typed; every file is classified and read after it is filed. A new number makes a provisional claim whose details come
 * from its documents; an existing one gets the files added. */

const OK = /\.(pdf|docx?|xlsx?|jpe?g|png|tiff?|zip)$/i;
interface BulkT {
  claim_id: string;
  claim_created: boolean;
  counts: Record<string, number>;
  files: { filename: string; outcome: string; message: string }[];
}

@Component({
  selector: "cas-upload",
  imports: [CasModal, CasIcon],
  host: { class: "contents" },
  template: `
    <cas-modal [title]="claimNo() ? 'Upload Documents — ' + claimNo() : 'New Claim – Upload Documents'" label="Upload documents" (close)="closed.emit()">
      <label style="font-weight:600" for="mcl">Claim Number <span style="color:var(--red)">*</span></label>
      <input #cl class="inp" id="mcl" placeholder="Enter Claim Number" [value]="claimNo() || ''" [readOnly]="!!claimNo()" style="margin-top:6px" />
      <div
        class="drop"
        id="drop"
        [class.over]="over()"
        (dragenter)="$event.preventDefault(); over.set(true)"
        (dragover)="$event.preventDefault(); over.set(true)"
        (dragleave)="$event.preventDefault(); over.set(false)"
        (drop)="$event.preventDefault(); over.set(false); add($event.dataTransfer?.files)"
      >
        <svg width="54" height="44" viewBox="0 0 24 20" fill="none" stroke="#4f2bd6" stroke-width="1.6" aria-hidden="true">
          <path d="M7 16H5a4 4 0 0 1-.5-8A6 6 0 0 1 16 6a4.5 4.5 0 0 1 2.5 9H17" />
          <path d="M12 18v-8m-3 3 3-3 3 3" />
        </svg>
        <div style="font-size:18px;font-weight:700;margin:8px 0 4px">Drag and drop your documents here</div>
        <div class="demo">or</div>
        <button class="btn o" type="button" style="margin:10px 0" (click)="fi.click()">Browse Files</button
        ><input #fi type="file" id="fi" multiple hidden accept=".pdf,.doc,.docx,.xls,.xlsx,.jpg,.jpeg,.png,.tif,.tiff,.zip" (change)="add(fi.files); fi.value = ''" />
        <div class="demo" style="font-size:13px">Supported file types: PDF, DOC, DOCX, XLS, XLSX, JPG, JPEG, PNG, TIFF, ZIP</div>
        @if (files().length) {
          <ul class="flist">
            @for (f of files(); track $index; let i = $index) {
              <li>
                <span
                  >{{ isZip(f) ? "🗜 " : "" }}{{ f.name }} <span class="demo">{{ kb(f) }} KB</span></span
                ><button class="ic bare" type="button" aria-label="Remove" (click)="remove(i)"><cas-i n="x" /></button>
              </li>
            }
          </ul>
        }
      </div>
      <div id="merr" style="color:var(--red);font-size:13px;min-height:18px">{{ err() }}</div>
      <div style="display:flex;justify-content:flex-end;gap:12px">
        <button class="btn o" type="button" style="min-width:120px;justify-content:center" (click)="closed.emit()">Cancel</button>
        <button class="btn" type="button" style="min-width:120px;justify-content:center" [disabled]="busy()" (click)="upload(cl.value)">Upload</button>
      </div>
    </cas-modal>
  `,
})
export class CasUpload {
  /** set: Upload Documents for this claim (number fixed); unset: New Claim */
  readonly claimNo = input<string | null>(null);
  readonly closed = output<void>();
  private readonly toasts = inject(Toasts);
  private readonly qc = inject(QueryClient);
  private readonly router = inject(Router);
  protected readonly files = signal<File[]>([]);
  protected readonly over = signal(false);
  protected readonly err = signal("");
  protected readonly busy = signal(false);

  protected isZip = (f: File) => /\.zip$/i.test(f.name);
  protected kb = (f: File) => (f.size / 1024).toFixed(0);

  protected add(list: FileList | null | undefined) {
    if (!list) return;
    const keep: File[] = [];
    const bad: string[] = [];
    [...list].forEach((f) => (OK.test(f.name) ? keep.push(f) : bad.push(f.name)));
    this.files.update((x) => [...x, ...keep]);
    this.err.set(bad.length ? "Unsupported file type skipped: " + bad.join(", ") : "");
  }
  protected remove(i: number) {
    this.files.update((x) => x.filter((_, j) => j !== i));
  }

  protected async upload(raw: string) {
    const no = raw.trim();
    if (!no) return this.err.set("Claim Number is required.");
    const files = this.files();
    if (!files.length) return this.err.set("Add at least one document.");
    const fd = new FormData();
    fd.append("claim_number", no);
    files.forEach((f) => fd.append("files", f));
    this.busy.set(true);
    try {
      const r = await api.post<BulkT>("/api/intake/bulk", fd);
      const n = r.counts?.["filed"] ?? r.files.filter((f) => f.outcome === "filed").length;
      const zips = files.filter((f) => this.isZip(f)).length;
      if (!this.claimNo() && r.claim_created) this.toasts.show(`${r.claim_id} created — classifying ${n} document(s)${zips ? " incl. ZIP contents" : ""}`);
      else this.toasts.show(`${n} document(s) queued for classification and extraction`);
      const missed = r.files.filter((f) => f.outcome !== "filed");
      if (missed.length) setTimeout(() => this.toasts.show(`Not filed: ${missed.map((f) => `${f.filename} (${f.message || f.outcome})`).join(", ")}`), 400);
      void this.qc.invalidateQueries({ queryKey: ["workbench"] });
      void this.qc.invalidateQueries({ queryKey: ["claim", r.claim_id] });
      this.closed.emit();
      if (!this.claimNo() && !r.claim_created) void this.router.navigateByUrl(`/claims/${r.claim_id}`);
    } catch (e) {
      this.err.set(errText(e));
      this.busy.set(false);
    }
  }
}
