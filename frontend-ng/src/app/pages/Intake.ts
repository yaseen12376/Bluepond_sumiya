import { Component, computed, effect, inject, input, output, signal, untracked } from "@angular/core";
import { Router } from "@angular/router";
import { QueryClient } from "@tanstack/angular-query";
import {
  LucideChevronDown,
  LucideCircleCheck,
  LucideCircleX,
  LucideCloudUpload,
  LucideDynamicIcon,
  LucideLayers,
  LucideLoaderCircle,
  LucideScanSearch,
  LucideScanText,
  LucideSparkles,
  LucideWebhook,
  LucideX,
} from "@lucide/angular";
import { toast } from "../core/toast";
import { api } from "../lib/api";
import { fileSize } from "../lib/format";
import type { DocT } from "../lib/types";
import { CheckConfirm, fileNote, FillField, injectAutoFill, ReadingPill, SourceView, type PrefillFiled } from "../components/AutoFill";
import { Dropzone, uploadKind, type UploadKind } from "../components/Dropzone";
import { BulkPanel, EmailPanel, KindIcon } from "../components/intake";
import { cx } from "../ui/cx";
import { UI } from "../ui/index";

/* frontend/src/pages/Intake.tsx.
 *
 * Claim Intake: bulk upload, the email queue, Create New Claim (with the dropped documents filling the form) and the
 * API note. */

export const LOSS_TYPES = ["Water Damage", "Fire", "Wind / Hail", "Theft / Vandalism", "Mold", "Other"];
export const PROPERTY_TYPES = ["Commercial", "Residential", "Mixed use", "Industrial"];
const KIND_LABEL: Record<UploadKind, string> = { pdf: "PDF", image: "Photo", email: "Email", docx: "Word", sheet: "Spreadsheet" };

export type Form = {
  id: string;
  policy_number: string;
  insured_name: string;
  property_address: string;
  loss_date: string;
  loss_type: string;
  cause_of_loss: string;
  reported_date: string;
  reported_amount: string;
  property_type: string;
  carrier: string;
  priority: "low" | "normal" | "high";
  description: string;
  contact_name: string;
  contact_phone: string;
  contact_email: string;
};

export const localToday = () => {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 10);
};
export const cleanAmount = (s: string) => s.replace(/[$,\s]/g, "");

/** The fields the dropped documents may fill (services/prefill.py), in form order; priority stays the person's. */
const FILL_KEYS = [
  "policy_number",
  "insured_name",
  "property_address",
  "loss_date",
  "loss_type",
  "cause_of_loss",
  "reported_date",
  "reported_amount",
  "property_type",
  "carrier",
  "id",
  "contact_name",
  "contact_phone",
  "contact_email",
  "description",
] as const;
/** Inside the "More details" fold. */
const MORE_KEYS: readonly string[] = ["property_type", "carrier", "id", "contact_name", "contact_phone", "contact_email", "description"];
const FIELD_LABEL: Record<string, string> = {
  policy_number: "Policy Number",
  insured_name: "Insured Name",
  property_address: "Property Address",
  loss_date: "Date of Loss",
  loss_type: "Loss Type",
  cause_of_loss: "Cause of Loss",
  reported_date: "Reported Date",
  reported_amount: "Reported Amount",
  property_type: "Property Type",
  carrier: "Carrier",
  id: "Claim Number",
  contact_name: "Contact Name",
  contact_phone: "Contact Phone",
  contact_email: "Contact Email",
  description: "Description",
};

const EMPTY: Form = {
  id: "",
  policy_number: "",
  insured_name: "",
  property_address: "",
  loss_date: "",
  loss_type: "",
  cause_of_loss: "",
  reported_date: localToday(),
  reported_amount: "",
  property_type: "Commercial",
  carrier: "",
  priority: "normal",
  description: "",
  contact_name: "",
  contact_phone: "",
  contact_email: "",
};

export function validate(f: Form, full: boolean): Partial<Record<keyof Form, string>> {
  const e: Partial<Record<keyof Form, string>> = {};
  if (full) {
    if (!f.policy_number.trim()) e.policy_number = "Enter the policy number";
    if (!f.insured_name.trim()) e.insured_name = "Enter the insured's name";
    if (!f.property_address.trim()) e.property_address = "Enter the property address";
    if (!f.loss_date) e.loss_date = "Enter the date of loss";
    if (!f.loss_type) e.loss_type = "Choose a loss type";
  }
  if (f.loss_date && f.loss_date > localToday()) e.loss_date = "The date of loss cannot be in the future";
  if (f.reported_date && f.loss_date && f.reported_date < f.loss_date) e.reported_date = "Reported before the date of loss";
  if (f.reported_amount.trim() && !/^\d{1,12}(\.\d{1,2})?$/.test(cleanAmount(f.reported_amount)))
    e.reported_amount = "Use a number such as 185000 or 185,000.00";
  if (f.contact_email.trim() && !/^\S+@\S+\.\S+$/.test(f.contact_email.trim())) e.contact_email = "Check the email address";
  return e;
}

type StepState = "todo" | "doing" | "done" | "error";
type Step = { key: string; label: string; state: StepState };
type Tab = "create" | "email" | "api" | "bulk";

const PIPELINE = [
  { icon: LucideScanText, title: "Read every page", detail: "Text layer for digital PDFs, OCR for scans, with line positions." },
  { icon: LucideLayers, title: "Classify each document", detail: "FNOL, policy, estimate, invoice, photo and more." },
  { icon: LucideSparkles, title: "Extract fields with sources", detail: "Every value cites the lines it came from." },
  { icon: LucideScanSearch, title: "Analyze damage photos", detail: "Visible damage only, with boxes and severity." },
  { icon: LucideCircleCheck, title: "You review what is uncertain", detail: "Low-confidence values wait for a person." },
];

const API_TEXT = `POST /api/claims                  { "policy_number": "PN-456721", "insured_name": "…", "loss_date": "2026-03-05" }
POST /api/claims/{id}/documents   multipart form, field "files" (PDF, image, .eml, .docx, .xlsx or .csv, 60 MB each); each file is queued for the local read
POST /api/claims/{id}/submit      moves the claim into intake processing (needs at least one document)`;

/** A file waiting to be uploaded, with how far its reading is.
 * <li uiStagedFile [file]="f" [state]="s" [note]="n" [removable]="true" (remove)="…"></li> */
@Component({
  selector: "li[uiStagedFile]",
  imports: [KindIcon, LucideLoaderCircle, LucideCircleCheck, LucideCircleX, LucideX],
  host: { class: "anim-pop flex items-center gap-3 rounded-lg bg-white px-3 py-2 ring-1 ring-slate-200" },
  template: `
    <span [class]="iconBoxCls()"><ui-kind-icon [kind]="kind()" iconClass="size-4" /></span>
    <div class="min-w-0 flex-1">
      <div class="truncate text-sm font-medium text-slate-800">{{ file().name }}</div>
      <div class="truncate text-xs text-slate-500" [attr.title]="note() ?? null">
        {{ KIND_LABEL[kind()] }} · {{ fileSize(file().size) }}
        @if (note()) {
          <span [class]="state() === 'done' ? 'text-fg-2' : 'text-slate-500'"> · {{ note() }}</span>
        }
      </div>
    </div>
    @switch (state()) {
      @case ("doing") {<svg lucideLoaderCircle class="size-4 animate-spin text-brand-600"></svg>}
      @case ("done") {<svg lucideCircleCheck class="size-5 text-emerald-500"></svg>}
      @case ("error") {<svg lucideCircleX class="size-5 text-red-500"></svg>}
      @default {<svg lucideCircleCheck class="size-5 text-emerald-500/70" aria-label="Ready to upload"></svg>}
    }
    @if (removable()) {
      <button type="button" (click)="remove.emit()" [attr.aria-label]="'Remove ' + file().name" class="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700">
        <svg lucideX class="size-4"></svg>
      </button>
    }
  `,
})
export class StagedFile {
  readonly file = input.required<File>();
  readonly state = input<StepState>();
  readonly note = input<string>();
  /** React passed `onRemove` only while the file could still be taken out */
  readonly removable = input(false);
  readonly remove = output<void>();
  protected readonly KIND_LABEL = KIND_LABEL;
  protected readonly fileSize = fileSize;
  protected readonly kind = computed<UploadKind>(() => uploadKind(this.file()) ?? "pdf");
  protected readonly iconBoxCls = computed(() =>
    cx("grid size-8 shrink-0 place-items-center rounded-md", this.kind() === "image" ? "bg-violet-50 text-violet-600" : "bg-brand-50 text-brand-600"),
  );
}

/** A feature that is not built yet: an icon, a title and what it will do. Slot icon, projected content is the text.
 * <ui-planned title="API intake"><svg slot="icon" lucideWebhook class="size-6"></svg><p>…</p></ui-planned> */
@Component({
  selector: "ui-planned",
  imports: [UI],
  host: { class: "contents", "[attr.title]": "null" },
  template: `
    <section uiCard>
      <div class="flex flex-col gap-6 md:flex-row">
        <div class="grid size-14 shrink-0 place-items-center rounded-2xl bg-brand-50 text-brand-600 ring-1 ring-brand-100"><ng-content select="[slot=icon]" /></div>
        <div class="min-w-0 flex-1">
          <div class="flex flex-wrap items-center gap-2">
            <h2 class="font-display text-xl font-semibold text-ink">{{ title() }}</h2>
            <span uiPill tone="slate">Planned after 10 Nov</span>
          </div>
          <div class="mt-2 space-y-3 text-sm leading-relaxed text-slate-600"><ng-content /></div>
        </div>
      </div>
    </section>
  `,
})
export class Planned {
  readonly title = input.required<string>();
}

@Component({
  selector: "app-intake",
  imports: [
    UI,
    BulkPanel,
    CheckConfirm,
    Dropzone,
    EmailPanel,
    FillField,
    Planned,
    ReadingPill,
    SourceView,
    StagedFile,
    LucideChevronDown,
    LucideCircleCheck,
    LucideCircleX,
    LucideCloudUpload,
    LucideDynamicIcon,
    LucideLoaderCircle,
    LucideWebhook,
  ],
  // the dialogs float in overlays; they come first so the last visible child is the page's own (space-y leaves it no margin)
  host: { class: "block space-y-5" },
  template: `
    <ui-modal
      [open]="!!steps()"
      (close)="!running() && steps.set(null)"
      [title]="failure() ? 'Something went wrong' : running() ? 'Creating the claim' : 'Done'"
      width="max-w-md"
    >
      <ol class="space-y-3">
        @for (s of steps(); track s.key) {
          <li class="flex items-center gap-3 text-sm">
            <span class="grid size-7 shrink-0 place-items-center">
              @switch (s.state) {
                @case ("doing") {<svg lucideLoaderCircle class="size-5 animate-spin text-brand-600"></svg>}
                @case ("done") {<svg lucideCircleCheck class="anim-pop size-5 text-emerald-500"></svg>}
                @case ("error") {<svg lucideCircleX class="size-5 text-red-500"></svg>}
                @default {<span class="size-2 rounded-full bg-slate-300"></span>}
              }
            </span>
            <span [class]="stepCls(s)">{{ s.label }}</span>
          </li>
        }
      </ol>
      @if (failure(); as f) {
        <ui-error-box [error]="f.error" class="mt-4" />
      }
      @if (failure()?.id) {
        <p class="mt-2 text-xs text-slate-500">The claim record was created. You can open it and add documents there.</p>
      }
      @if (failure(); as f) {
        <ng-container slot="footer">
          @if (f.id) {
            <button uiButton variant="secondary" (click)="open(f.id)">Open {{ f.id }}</button>
          }
          <button uiButton (click)="steps.set(null)">Close</button>
        </ng-container>
      }
    </ui-modal>

    <ui-source-view [af]="af" />
    <ui-check-confirm [fields]="askFields()" [draft]="!ask()?.submit" (close)="ask.set(null)" (go)="goToFirst()" (create)="createAnyway()" />

    <ui-page-header title="Claim Intake" sub="Enter a claim number and drop the documents, or let the mailbox bring them in. Only exceptions need you." />
    <div uiTabs variant="underline" [value]="tab()" (valueChange)="setTab($event)" [tabs]="TABS"></div>

    @if (tab() === "create") {
      <!-- grid-cols-1 (minmax(0, 1fr)): a long file name in the upload list ellipsizes instead of widening the page -->
      <div class="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <section uiCard title="Claim Details" [subtitle]="detailsSubtitle()">
          @for (n of af.notes; track n.kind) {
            <div class="anim-fade mb-4 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg bg-warn-soft px-3 py-2.5 text-[13px] text-warn">
              <span class="min-w-0 flex-1">{{ n.text }} Open it to add these documents there, or create a new claim here.</span>
              @if (n.claim_id) {
                <button uiButton size="sm" variant="secondary" (click)="open(n.claim_id)">Open {{ n.claim_id }}</button>
              }
            </div>
          }
          <form class="grid gap-4 sm:grid-cols-2" (submit)="$event.preventDefault(); run(true)">
            <ui-fill-field name="policy_number" [af]="af" label="Policy Number" required [error]="errors().policy_number">
              <input id="f-policy_number" class="input" [value]="form().policy_number" [attr.aria-invalid]="inv('policy_number')" (input)="on('policy_number', $event)" placeholder="PN-456721" autocomplete="off" />
            </ui-fill-field>
            <ui-fill-field name="insured_name" [af]="af" label="Insured Name" required [error]="errors().insured_name">
              <input id="f-insured_name" class="input" [value]="form().insured_name" [attr.aria-invalid]="inv('insured_name')" (input)="on('insured_name', $event)" placeholder="Riverside Retail LLC" />
            </ui-fill-field>
            <ui-fill-field name="property_address" [af]="af" label="Property Address" required [error]="errors().property_address" class="sm:col-span-2">
              <input id="f-property_address" class="input" [value]="form().property_address" [attr.aria-invalid]="inv('property_address')" (input)="on('property_address', $event)" placeholder="123 Lakeview Ave, Chicago, IL" />
            </ui-fill-field>
            <ui-fill-field name="loss_date" [af]="af" label="Date of Loss" required [error]="errors().loss_date">
              <input id="f-loss_date" class="input" [value]="form().loss_date" [attr.aria-invalid]="inv('loss_date')" (input)="on('loss_date', $event)" type="date" [max]="today" />
            </ui-fill-field>
            <ui-fill-field name="loss_type" [af]="af" label="Loss Type" required [error]="errors().loss_type">
              <select id="f-loss_type" class="input" [attr.aria-invalid]="inv('loss_type')" (change)="on('loss_type', $event)">
                <option value="" [selected]="!form().loss_type">Choose…</option>
                @for (t of LOSS_TYPES; track t) {
                  <option [value]="t" [selected]="form().loss_type === t">{{ t }}</option>
                }
              </select>
            </ui-fill-field>
            <ui-fill-field name="cause_of_loss" [af]="af" label="Cause of Loss" class="sm:col-span-2">
              <input id="f-cause_of_loss" class="input" [value]="form().cause_of_loss" [attr.aria-invalid]="inv('cause_of_loss')" (input)="on('cause_of_loss', $event)" placeholder="Pipe burst in utility room" />
            </ui-fill-field>
            <ui-fill-field name="reported_date" [af]="af" label="Reported Date" [error]="errors().reported_date">
              <input id="f-reported_date" class="input" [value]="form().reported_date" [attr.aria-invalid]="inv('reported_date')" (input)="on('reported_date', $event)" type="date" />
            </ui-fill-field>
            <ui-fill-field name="reported_amount" [af]="af" label="Reported Amount (USD)" [error]="errors().reported_amount" hint="Optional. Kept exactly as entered.">
              <input id="f-reported_amount" class="input" [value]="form().reported_amount" [attr.aria-invalid]="inv('reported_amount')" (input)="on('reported_amount', $event)" inputmode="decimal" placeholder="185,000.00" />
            </ui-fill-field>
            <div class="sm:col-span-2">
              <span class="label">Priority</span>
              <div class="inline-flex rounded-lg bg-slate-100 p-1 ring-1 ring-slate-200/60" role="radiogroup" aria-label="Priority">
                @for (p of PRIORITIES; track p) {
                  <button type="button" role="radio" [attr.aria-checked]="form().priority === p" (click)="upd('priority', p)" [class]="priorityCls(p)">{{ p }}</button>
                }
              </div>
            </div>

            <button
              type="button"
              (click)="more.set(!more())"
              [attr.aria-expanded]="more()"
              class="flex items-center gap-1.5 text-left text-sm font-medium text-brand-700 hover:text-brand-800 sm:col-span-2"
            >
              <svg lucideChevronDown [class]="chevCls()"></svg>
              {{ more() ? "Fewer details" : "More details: property, carrier, contact, description" }}
              @if (moreCount().filled > 0) {
                <span class="font-normal text-fg-3">
                  · {{ moreCount().filled }} filled
                  @if (moreCount().check > 0) {
                    <span class="text-warn"> · {{ moreCount().check }} to check</span>
                  }
                </span>
              }
            </button>
            @if (more()) {
              <div class="anim-fade grid gap-4 sm:col-span-2 sm:grid-cols-2">
                <ui-fill-field name="property_type" [af]="af" label="Property Type">
                  <select id="f-property_type" class="input" [attr.aria-invalid]="inv('property_type')" (change)="on('property_type', $event)">
                    @for (t of PROPERTY_TYPES; track t) {
                      <option [value]="t" [selected]="form().property_type === t">{{ t }}</option>
                    }
                  </select>
                </ui-fill-field>
                <ui-fill-field name="carrier" [af]="af" label="Carrier">
                  <input id="f-carrier" class="input" [value]="form().carrier" [attr.aria-invalid]="inv('carrier')" (input)="on('carrier', $event)" placeholder="Great Lakes Mutual Insurance Co." />
                </ui-fill-field>
                <ui-fill-field name="id" [af]="af" label="Claim Number" hint="Leave empty to generate one">
                  <input id="f-id" class="input" [value]="form().id" [attr.aria-invalid]="inv('id')" (input)="on('id', $event)" placeholder="CLM-…" autocomplete="off" />
                </ui-fill-field>
                <ui-fill-field name="contact_name" [af]="af" label="Contact Name">
                  <input id="f-contact_name" class="input" [value]="form().contact_name" [attr.aria-invalid]="inv('contact_name')" (input)="on('contact_name', $event)" />
                </ui-fill-field>
                <ui-fill-field name="contact_phone" [af]="af" label="Contact Phone">
                  <input id="f-contact_phone" class="input" [value]="form().contact_phone" [attr.aria-invalid]="inv('contact_phone')" (input)="on('contact_phone', $event)" type="tel" />
                </ui-fill-field>
                <ui-fill-field name="contact_email" [af]="af" label="Contact Email" [error]="errors().contact_email">
                  <input id="f-contact_email" class="input" [value]="form().contact_email" [attr.aria-invalid]="inv('contact_email')" (input)="on('contact_email', $event)" type="email" />
                </ui-fill-field>
                <ui-fill-field name="description" [af]="af" label="Description" class="sm:col-span-2">
                  <textarea id="f-description" class="input" [value]="form().description" [attr.aria-invalid]="inv('description')" (input)="on('description', $event)" rows="4" placeholder="What happened, in the reporter's words"></textarea>
                </ui-fill-field>
              </div>
            }
            <button type="submit" hidden></button>
          </form>
        </section>

        <div class="space-y-5">
          <section uiCard title="Upload Documents" subtitle="FNOL, policy, adjuster report, estimates, invoices and damage photos">
            @if (af.reading) {
              <ui-reading-pill slot="actions" [af]="af" />
            } @else if (files().length > 0) {
              <span slot="actions" uiPill tone="blue">{{ files().length }} ready</span>
            }
            <ui-dropzone (files)="addFiles($event)" [disabled]="running()" [compact]="files().length > 0" />
            @if (files().length > 0) {
              <ul class="mt-3 max-h-72 space-y-2 overflow-y-auto pr-1 scroll-thin">
                @for (it of files(); track it.id) {
                  @let n = noteOf(it);
                  <li
                    uiStagedFile
                    [file]="it.file"
                    [state]="steps() ? (it.state === 'staged' ? createState() : uploadState()) : n.state"
                    [note]="n.text"
                    [removable]="!running() && !steps()"
                    (remove)="af.remove(it.id)"
                  ></li>
                }
              </ul>
            }
            @if (af.unavailable) {
              <p class="mt-2 text-xs text-fg-3">Auto-fill is not available on this server yet. The documents are read after the claim is created.</p>
            }
          </section>
          <section uiCard title="What happens after you create the claim">
            <ol class="relative space-y-4">
              <span aria-hidden="true" class="absolute top-2 bottom-2 left-[15px] w-px bg-slate-200"></span>
              @for (p of PIPELINE; track p.title; let i = $index) {
                <li class="reveal relative flex gap-3" [style.--i]="i">
                  <span class="relative grid size-8 shrink-0 place-items-center rounded-full bg-white text-brand-600 ring-1 ring-slate-200">
                    <svg [lucideIcon]="p.icon" class="size-4"></svg>
                  </span>
                  <div class="pt-0.5">
                    <div class="text-sm font-medium text-slate-800">{{ p.title }}</div>
                    <div class="text-xs text-slate-500">{{ p.detail }}</div>
                  </div>
                </li>
              }
            </ol>
          </section>
        </div>
      </div>
    }

    @if (tab() === "email") {
      <ui-email-panel />
    }
    @if (tab() === "api") {
      <ui-planned title="API intake">
        <svg slot="icon" lucideWebhook class="size-6"></svg>
        <p>
          These endpoints already work with a signed-in session. Service tokens for other systems are planned, so an integration can call them without a person's login.
        </p>
        <pre class="overflow-x-auto rounded-xl bg-navy-950 p-4 font-mono text-xs leading-relaxed text-slate-200">{{ API_TEXT }}</pre>
      </ui-planned>
    }
    @if (tab() === "bulk") {
      <ui-bulk-panel />
    }

    @if (tab() === "create") {
      <ui-action-bar>
        <span slot="hint" class="text-xs text-fg-3">
          @if (af.reading) {
            <!-- on a phone the upload list is below the form: the bar says the reading is on -->
            <span class="inline-flex items-center gap-1.5 text-accent">
              <svg lucideLoaderCircle class="size-3.5 animate-spin" aria-hidden="true"></svg>
              {{ af.scanning && af.view?.status === "done" ? "Checking the scanned pages…" : "Reading " + files().length + " document" + (files().length === 1 ? "" : "s") + " to fill the form…" }}
            </span>
          } @else if (af.view?.counts?.filled) {
            {{ filledText() }}
            @if (checkLeft() > 0) {
              <span class="font-medium text-warn"> · {{ checkLeft() }} to check</span>
            } @else {
              <span class="text-ok"> · all checked</span>
            }
          } @else if (files().length) {
            {{ files().length }} document{{ files().length === 1 ? "" : "s" }} will be added
          } @else {
            You can add documents now or later
          }
        </span>
        <button uiButton variant="secondary" [disabled]="running()" (click)="run(false)">Save as Draft</button>
        <button uiButton [disabled]="running()" (click)="run(true)"><svg lucideCloudUpload class="size-4"></svg> Create Claim</button>
      </ui-action-bar>
    }
  `,
})
export class Intake {
  private readonly router = inject(Router);
  private readonly qc = inject(QueryClient);

  protected readonly tab = signal<Tab>("bulk");
  protected readonly form = signal<Form>(EMPTY);
  protected readonly errors = signal<Partial<Record<keyof Form, string>>>({});
  protected readonly more = signal(false);
  protected readonly steps = signal<Step[] | null>(null);
  protected readonly failure = signal<{ error: unknown; id: string | null } | null>(null);
  protected readonly ask = signal<{ submit: boolean; keys: string[] } | null>(null);

  // the dropped documents fill the empty fields (never one the person typed); a filled field drops its error
  private readonly apply = (patch: Record<string, string>) => {
    this.form.update((f) => ({ ...f, ...(patch as Partial<Form>) }));
    this.errors.update((e) => {
      const n = { ...e };
      for (const k of Object.keys(patch)) delete n[k as keyof Form];
      return n;
    });
  };
  protected readonly af = injectAutoFill({ form: () => this.form(), apply: this.apply, defaults: EMPTY, keys: FILL_KEYS });
  protected readonly files = computed(() => this.af.items);
  protected readonly moreCount = computed(() => this.af.count(MORE_KEYS));
  protected readonly checkLeft = computed(() => this.af.toCheck().length);

  protected readonly running = computed(() => !!this.steps()?.some((s) => s.state === "doing"));
  protected readonly createState = computed<StepState | undefined>(() => this.steps()?.find((s) => s.key === "create")?.state);
  protected readonly uploadState = computed<StepState | undefined>(() => this.steps()?.find((s) => s.key === "upload")?.state);
  protected readonly askFields = computed(() => {
    const a = this.ask();
    return a ? a.keys.map((k) => ({ key: k, label: FIELD_LABEL[k] ?? k })) : null;
  });

  protected readonly TABS = [
    { key: "bulk", label: "Bulk Upload" },
    { key: "email", label: "Email Intake" },
    { key: "create", label: "Create New Claim" },
    { key: "api", label: "API Intake" },
  ];
  protected readonly LOSS_TYPES = LOSS_TYPES;
  protected readonly PROPERTY_TYPES = PROPERTY_TYPES;
  protected readonly PRIORITIES = ["low", "normal", "high"] as const;
  protected readonly PIPELINE = PIPELINE;
  protected readonly API_TEXT = API_TEXT;
  protected readonly today = localToday();

  protected readonly detailsSubtitle = computed(() =>
    this.af.view?.counts.filled
      ? "Filled from the documents where empty. Tap a source tag to see the printed line. Nothing is saved until you create the claim."
      : "Fields marked * are needed to create the claim. Drafts can be saved with less. Drop documents to fill it.",
  );
  protected readonly filledText = computed(() => {
    const c = this.af.view?.counts;
    return c ? `${c.filled} field${c.filled === 1 ? "" : "s"} filled from ${c.read} document${c.read === 1 ? "" : "s"}` : "";
  });
  protected readonly chevCls = computed(() => cx("size-4 shrink-0 transition-transform duration-200", this.more() && "rotate-180"));

  constructor() {
    // the first value the documents put in the fold opens it, once
    let foldOpened = false;
    effect(() => {
      if (this.moreCount().filled > 0 && !foldOpened) {
        foldOpened = true;
        untracked(() => this.more.set(true));
      }
    });
  }

  protected setTab(v: string) {
    this.tab.set(v as Tab);
  }
  protected inv(k: keyof Form) {
    return this.errors()[k] ? true : null;
  }
  protected on(k: keyof Form, e: Event) {
    this.upd(k, (e.target as HTMLInputElement).value as Form[typeof k]);
  }
  protected upd<K extends keyof Form>(k: K, v: Form[K]) {
    this.form.update((f) => ({ ...f, [k]: v }));
    this.af.typed(k, v);
    if (this.errors()[k]) this.errors.update((e) => ({ ...e, [k]: undefined }));
  }
  protected addFiles(incoming: File[]) {
    // the Dropzone has already left out, with the reason, any file intake cannot read
    const seen = new Set(this.af.snapshot().map((x) => `${x.file.name}:${x.file.size}`));
    this.af.stage(incoming.filter((f) => !seen.has(`${f.name}:${f.size}`)));
  }
  protected noteOf(it: Parameters<typeof fileNote>[1]) {
    return fileNote(this.af, it);
  }
  protected open(id: string) {
    void this.router.navigateByUrl(`/claims/${id}`);
  }

  protected stepCls(s: Step) {
    return cx(s.state === "todo" ? "text-slate-400" : "text-slate-800", s.state === "doing" && "font-medium");
  }
  protected priorityCls(p: Form["priority"]) {
    const on = this.form().priority === p;
    return cx(
      "press rounded-md px-4 py-1.5 text-sm font-medium capitalize",
      on ? (p === "high" ? "bg-white text-red-700 shadow-sm ring-1 ring-red-200" : "bg-white text-brand-700 shadow-sm ring-1 ring-slate-200") : "text-slate-500 hover:text-slate-800",
    );
  }

  protected goToFirst() {
    const k = this.ask()?.keys[0];
    this.ask.set(null);
    if (!k) return;
    if (MORE_KEYS.includes(k)) this.more.set(true);
    window.setTimeout(() => {
      const el = document.getElementById(`f-${k}`);
      el?.scrollIntoView({ block: "center", behavior: "smooth" });
      el?.focus({ preventScroll: true });
    }, 60);
  }

  protected createAnyway() {
    const a = this.ask();
    if (!a) return;
    this.af.markAsked(a.keys);
    this.ask.set(null);
    void this.run(a.submit, true);
  }

  protected async run(submit: boolean, asked = false) {
    const form = this.form();
    const af = this.af;
    const errs = validate(form, submit);
    this.errors.set(errs);
    const first = Object.keys(errs)[0];
    if (first) {
      if (MORE_KEYS.includes(first)) this.more.set(true);
      document.getElementById(`f-${first}`)?.focus();
      toast("Check the highlighted fields", "error");
      return;
    }
    // values the reader was unsure of: asked once, and the choice is recorded on each value
    const pending = af.toCheck();
    if (pending.length && !asked) {
      this.ask.set({ submit, keys: pending });
      return;
    }
    this.failure.set(null);
    this.steps.set([{ key: "create", label: "Creating the claim record", state: "doing" }]);
    await af.settle(); // files still on their way to be read
    const all = af.snapshot();
    const prefill = af.payload();
    const staged = prefill ? all.filter((x) => x.state === "staged").length : 0;
    const docs = (n: number) => `${n} document${n === 1 ? "" : "s"}`;
    const plan: Step[] = [
      { key: "create", label: staged ? `Creating the claim and filing the ${docs(staged)} read here` : "Creating the claim record", state: "doing" },
      ...(all.length > staged ? [{ key: "upload", label: `Uploading ${docs(all.length - staged)}`, state: "todo" as const }] : []),
      ...(submit && all.length ? [{ key: "submit", label: "Starting local AI processing", state: "todo" as const }] : []),
    ];
    this.steps.set(plan);
    const mark = (key: string, state: StepState) => this.steps.update((s) => s?.map((x) => (x.key === key ? { ...x, state } : x)) ?? null);
    let id: string | null = null;
    try {
      const contact =
        form.contact_name || form.contact_phone || form.contact_email
          ? { name: form.contact_name.trim(), phone: form.contact_phone.trim(), email: form.contact_email.trim() }
          : null;
      const r = await api.post<{ id: string; prefill?: PrefillFiled }>("/api/claims", {
        id: form.id.trim() || null,
        policy_number: form.policy_number.trim() || null,
        insured_name: form.insured_name.trim() || null,
        property_address: form.property_address.trim() || null,
        property_type: form.property_type || null,
        carrier: form.carrier.trim() || null,
        loss_date: form.loss_date || null,
        reported_date: form.reported_date || null,
        loss_type: form.loss_type || null,
        cause_of_loss: form.cause_of_loss.trim() || null,
        description: form.description.trim() || null,
        reported_amount: form.reported_amount.trim() ? cleanAmount(form.reported_amount) : null,
        priority: form.priority,
        contact,
        prefill, // the reading's token and what was done with each value: stored as ai_outputs with their sources
      });
      id = r.id;
      if (prefill) af.finish(); // the server filed the staged copies and let the reading go
      mark("create", "done");
      // files the reading did not hold (or could not file) upload as before
      const up = af.leftToUpload(r.prefill, !!prefill);
      if (up.length) {
        this.steps.update((s) =>
          s && !s.some((x) => x.key === "upload")
            ? [s[0], { key: "upload", label: `Uploading ${docs(up.length)}`, state: "todo" }, ...s.slice(1)]
            : s,
        );
        mark("upload", "doing");
        await api.upload<DocT[]>(`/api/claims/${id}/documents`, up);
        mark("upload", "done");
      }
      if (submit && all.length) {
        mark("submit", "doing");
        await api.post(`/api/claims/${id}/submit`);
        mark("submit", "done");
      }
      void this.qc.invalidateQueries({ queryKey: ["dashboard"] });
      void this.qc.invalidateQueries({ queryKey: ["claims"] });
      toast(
        !submit
          ? `${id} saved as a draft`
          : all.length
            ? `${id} created. The local AI is reading the documents.`
            : `${id} created. Add documents to start the AI read.`,
      );
      const dest = id;
      window.setTimeout(() => this.open(dest), 500);
    } catch (e) {
      this.steps.update((s) => s?.map((x) => (x.state === "doing" ? { ...x, state: "error" as const } : x)) ?? null);
      this.failure.set({ error: e, id });
    }
  }
}
