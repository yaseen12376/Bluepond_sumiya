import { useState, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import {
  ChevronDown,
  CircleCheck,
  CircleX,
  CloudUpload,
  FileImage,
  FileText,
  Inbox,
  Layers,
  LoaderCircle,
  Mail,
  ScanSearch,
  ScanText,
  Sparkles,
  Webhook,
  X,
} from "lucide-react";
import { api } from "../api";
import type { DocT } from "../types";
import { fileSize } from "../format";
import { Dropzone } from "../components/Dropzone";
import { vars } from "../components/motion";
import { ActionBar, Button, Card, cx, ErrorBox, Field, Modal, PageHeader, Pill, Tabs, toast } from "../components/ui";

const LOSS_TYPES = ["Water Damage", "Fire", "Wind / Hail", "Theft / Vandalism", "Mold", "Other"];
const PROPERTY_TYPES = ["Commercial", "Residential", "Mixed use", "Industrial"];
const MAX_BYTES = 60 * 1024 * 1024;
const OK_TYPE = /^(application\/pdf|image\/(jpeg|png|tiff|webp|heic|heif))$/;

type Form = {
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

const localToday = () => {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 10);
};
const cleanAmount = (s: string) => s.replace(/[$,\s]/g, "");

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

function validate(f: Form, full: boolean): Partial<Record<keyof Form, string>> {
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

const PIPELINE = [
  { icon: ScanText, title: "Read every page", detail: "Text layer for digital PDFs, OCR for scans, with line positions." },
  { icon: Layers, title: "Classify each document", detail: "FNOL, policy, estimate, invoice, photo and more." },
  { icon: Sparkles, title: "Extract fields with sources", detail: "Every value cites the lines it came from." },
  { icon: ScanSearch, title: "Analyze damage photos", detail: "Visible damage only, with boxes and severity." },
  { icon: CircleCheck, title: "You review what is uncertain", detail: "Low-confidence values wait for a person." },
];

function StagedFile({ file, state, onRemove }: { file: File; state?: StepState; onRemove?: () => void }) {
  const img = file.type.startsWith("image/");
  const Icon = img ? FileImage : FileText;
  return (
    <li className="anim-pop flex items-center gap-3 rounded-lg bg-white px-3 py-2 ring-1 ring-slate-200">
      <span className={cx("grid size-8 shrink-0 place-items-center rounded-md", img ? "bg-violet-50 text-violet-600" : "bg-brand-50 text-brand-600")}>
        <Icon className="size-4" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-medium text-slate-800">{file.name}</div>
        <div className="text-xs text-slate-500">
          {img ? "Photo" : "PDF"} · {fileSize(file.size)}
        </div>
      </div>
      {state === "doing" ? (
        <LoaderCircle className="size-4 animate-spin text-brand-600" />
      ) : state === "done" ? (
        <CircleCheck className="size-5 text-emerald-500" />
      ) : state === "error" ? (
        <CircleX className="size-5 text-red-500" />
      ) : (
        <CircleCheck className="size-5 text-emerald-500/70" aria-label="Ready to upload" />
      )}
      {onRemove && (
        <button type="button" onClick={onRemove} aria-label={`Remove ${file.name}`} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700">
          <X className="size-4" />
        </button>
      )}
    </li>
  );
}

function Planned({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <Card>
      <div className="flex flex-col gap-6 md:flex-row">
        <div className="grid size-14 shrink-0 place-items-center rounded-2xl bg-brand-50 text-brand-600 ring-1 ring-brand-100">{icon}</div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-display text-xl font-semibold text-ink">{title}</h2>
            <Pill tone="slate">Planned after 10 Nov</Pill>
          </div>
          <div className="mt-2 space-y-3 text-sm leading-relaxed text-slate-600">{children}</div>
        </div>
      </div>
    </Card>
  );
}

export default function Intake() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const [tab, setTab] = useState<"create" | "email" | "api" | "bulk">("create");
  const [form, setForm] = useState<Form>(EMPTY);
  const [errors, setErrors] = useState<Partial<Record<keyof Form, string>>>({});
  const [files, setFiles] = useState<File[]>([]);
  const [more, setMore] = useState(false);
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [failure, setFailure] = useState<{ error: unknown; id: string | null } | null>(null);

  const upd = <K extends keyof Form>(k: K, v: Form[K]) => {
    setForm((f) => ({ ...f, [k]: v }));
    if (errors[k]) setErrors((e) => ({ ...e, [k]: undefined }));
  };
  const addFiles = (incoming: File[]) => {
    const bad = incoming.filter((f) => !OK_TYPE.test(f.type) || f.size > MAX_BYTES);
    if (bad.length) toast(`Skipped ${bad.map((f) => f.name).join(", ")}: PDF or image files up to 60 MB only`, "error");
    setFiles((cur) => {
      const seen = new Set(cur.map((f) => `${f.name}:${f.size}`));
      return [...cur, ...incoming.filter((f) => OK_TYPE.test(f.type) && f.size <= MAX_BYTES && !seen.has(`${f.name}:${f.size}`))];
    });
  };

  const running = !!steps && steps.some((s) => s.state === "doing");
  const uploadState: StepState | undefined = steps?.find((s) => s.key === "upload")?.state;

  const run = async (submit: boolean) => {
    const errs = validate(form, submit);
    setErrors(errs);
    const first = Object.keys(errs)[0];
    if (first) {
      document.getElementById(`f-${first}`)?.focus();
      toast("Check the highlighted fields", "error");
      return;
    }
    setFailure(null);
    const plan: Step[] = [
      { key: "create", label: "Creating the claim record", state: "doing" },
      ...(files.length ? [{ key: "upload", label: `Uploading ${files.length} document${files.length === 1 ? "" : "s"}`, state: "todo" as const }] : []),
      ...(submit && files.length ? [{ key: "submit", label: "Starting local AI processing", state: "todo" as const }] : []),
    ];
    setSteps(plan);
    const mark = (key: string, state: StepState) => setSteps((s) => s?.map((x) => (x.key === key ? { ...x, state } : x)) ?? null);
    let id: string | null = null;
    try {
      const contact =
        form.contact_name || form.contact_phone || form.contact_email
          ? { name: form.contact_name.trim(), phone: form.contact_phone.trim(), email: form.contact_email.trim() }
          : null;
      const r = await api.post<{ id: string }>("/api/claims", {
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
      });
      id = r.id;
      mark("create", "done");
      if (files.length) {
        mark("upload", "doing");
        await api.upload<DocT[]>(`/api/claims/${id}/documents`, files);
        mark("upload", "done");
      }
      if (submit && files.length) {
        mark("submit", "doing");
        await api.post(`/api/claims/${id}/submit`);
        mark("submit", "done");
      }
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
      void qc.invalidateQueries({ queryKey: ["claims"] });
      toast(
        !submit
          ? `${id} saved as a draft`
          : files.length
            ? `${id} created. The local AI is reading the documents.`
            : `${id} created. Add documents to start the AI read.`,
      );
      const dest = id;
      window.setTimeout(() => nav(`/claims/${dest}`), 500);
    } catch (e) {
      setSteps((s) => s?.map((x) => (x.state === "doing" ? { ...x, state: "error" } : x)) ?? null);
      setFailure({ error: e, id });
    }
  };

  const input = (k: keyof Form, props: Record<string, unknown> = {}) => ({
    id: `f-${k}`,
    className: "input",
    value: form[k] as string,
    "aria-invalid": errors[k] ? true : undefined,
    onChange: (e: { target: { value: string } }) => upd(k, e.target.value as Form[typeof k]),
    ...props,
  });

  return (
    <div className="space-y-5">
      <PageHeader title="Claim Intake" sub="Create a claim, attach its documents, and let the local models do the first read." />
      <Tabs
        variant="underline"
        value={tab}
        onChange={setTab}
        tabs={[
          { key: "create", label: "Create New Claim" },
          { key: "email", label: "Email Intake" },
          { key: "api", label: "API Intake" },
          { key: "bulk", label: "Bulk Upload" },
        ]}
      />

      {tab === "create" && (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
          <Card title="Claim Details" subtitle="Fields marked * are needed to create the claim. Drafts can be saved with less.">
            <form
              className="grid gap-4 sm:grid-cols-2"
              onSubmit={(e) => {
                e.preventDefault();
                void run(true);
              }}
            >
              <Field label="Policy Number" required error={errors.policy_number}>
                <input {...input("policy_number", { placeholder: "PN-456721", autoComplete: "off" })} />
              </Field>
              <Field label="Insured Name" required error={errors.insured_name}>
                <input {...input("insured_name", { placeholder: "Riverside Retail LLC" })} />
              </Field>
              <Field label="Property Address" required error={errors.property_address} className="sm:col-span-2">
                <input {...input("property_address", { placeholder: "123 Lakeview Ave, Chicago, IL" })} />
              </Field>
              <Field label="Date of Loss" required error={errors.loss_date}>
                <input {...input("loss_date", { type: "date", max: localToday() })} />
              </Field>
              <Field label="Loss Type" required error={errors.loss_type}>
                <select {...input("loss_type")}>
                  <option value="">Choose…</option>
                  {LOSS_TYPES.map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </Field>
              <Field label="Cause of Loss" className="sm:col-span-2">
                <input {...input("cause_of_loss", { placeholder: "Pipe burst in utility room" })} />
              </Field>
              <Field label="Reported Date" error={errors.reported_date}>
                <input {...input("reported_date", { type: "date" })} />
              </Field>
              <Field label="Reported Amount (USD)" error={errors.reported_amount} hint="Optional. Kept exactly as entered.">
                <input {...input("reported_amount", { inputMode: "decimal", placeholder: "185,000.00" })} />
              </Field>
              <div className="sm:col-span-2">
                <span className="label">Priority</span>
                <div className="inline-flex rounded-lg bg-slate-100 p-1 ring-1 ring-slate-200/60" role="radiogroup" aria-label="Priority">
                  {(["low", "normal", "high"] as const).map((p) => (
                    <button
                      key={p}
                      type="button"
                      role="radio"
                      aria-checked={form.priority === p}
                      onClick={() => upd("priority", p)}
                      className={cx(
                        "press rounded-md px-4 py-1.5 text-sm font-medium capitalize",
                        form.priority === p
                          ? p === "high"
                            ? "bg-white text-red-700 shadow-sm ring-1 ring-red-200"
                            : "bg-white text-brand-700 shadow-sm ring-1 ring-slate-200"
                          : "text-slate-500 hover:text-slate-800",
                      )}
                    >
                      {p}
                    </button>
                  ))}
                </div>
              </div>

              <button
                type="button"
                onClick={() => setMore((m) => !m)}
                aria-expanded={more}
                className="flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:text-brand-800 sm:col-span-2"
              >
                <ChevronDown className={cx("size-4 transition-transform duration-200", more && "rotate-180")} />
                {more ? "Fewer details" : "More details: property, carrier, contact, description"}
              </button>
              {more && (
                <div className="anim-fade grid gap-4 sm:col-span-2 sm:grid-cols-2">
                  <Field label="Property Type">
                    <select {...input("property_type")}>
                      {PROPERTY_TYPES.map((t) => (
                        <option key={t}>{t}</option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Carrier">
                    <input {...input("carrier", { placeholder: "Great Lakes Mutual Insurance Co." })} />
                  </Field>
                  <Field label="Claim Number" hint="Leave empty to generate one">
                    <input {...input("id", { placeholder: "CLM-…", autoComplete: "off" })} />
                  </Field>
                  <Field label="Contact Name">
                    <input {...input("contact_name")} />
                  </Field>
                  <Field label="Contact Phone">
                    <input {...input("contact_phone", { type: "tel" })} />
                  </Field>
                  <Field label="Contact Email" error={errors.contact_email}>
                    <input {...input("contact_email", { type: "email" })} />
                  </Field>
                  <Field label="Description" className="sm:col-span-2">
                    <textarea {...input("description", { rows: 3, placeholder: "What happened, in the reporter's words" })} />
                  </Field>
                </div>
              )}
              <button type="submit" hidden />
            </form>
          </Card>

          <div className="space-y-5">
            <Card
              title="Upload Documents"
              subtitle="FNOL, policy, adjuster report, estimates, invoices and damage photos"
              actions={files.length > 0 && <Pill tone="blue">{files.length} ready</Pill>}
            >
              <Dropzone onFiles={addFiles} disabled={running} compact={files.length > 0} />
              {files.length > 0 && (
                <ul className="mt-3 max-h-72 space-y-2 overflow-y-auto pr-1 scroll-thin">
                  {files.map((f, i) => (
                    <StagedFile
                      key={`${f.name}:${f.size}`}
                      file={f}
                      state={uploadState}
                      onRemove={running || uploadState === "done" ? undefined : () => setFiles((x) => x.filter((_, j) => j !== i))}
                    />
                  ))}
                </ul>
              )}
            </Card>
            <Card title="What happens after you create the claim">
              <ol className="relative space-y-4">
                <span aria-hidden className="absolute top-2 bottom-2 left-[15px] w-px bg-slate-200" />
                {PIPELINE.map((p, i) => (
                  <li key={p.title} className="reveal relative flex gap-3" style={vars({ "--i": i })}>
                    <span className="relative grid size-8 shrink-0 place-items-center rounded-full bg-white text-brand-600 ring-1 ring-slate-200">
                      <p.icon className="size-4" />
                    </span>
                    <div className="pt-0.5">
                      <div className="text-sm font-medium text-slate-800">{p.title}</div>
                      <div className="text-xs text-slate-500">{p.detail}</div>
                    </div>
                  </li>
                ))}
              </ol>
            </Card>
          </div>
        </div>
      )}

      {tab === "email" && (
        <Planned icon={<Mail className="size-6" />} title="Email intake">
          <p>
            Forward a first-notice email with its attachments to a claims inbox. The app will create a draft claim, attach every file, and
            start the same local read as a manual upload.
          </p>
          <p>Until then, save the attachments and drop them on the Create New Claim tab.</p>
        </Planned>
      )}
      {tab === "api" && (
        <Planned icon={<Webhook className="size-6" />} title="API intake">
          <p>
            These endpoints already work with a signed-in session. Service tokens for other systems are planned, so an integration can call
            them without a person's login.
          </p>
          <pre className="overflow-x-auto rounded-xl bg-navy-950 p-4 font-mono text-xs leading-relaxed text-slate-200">
            {`POST /api/claims                  { "policy_number": "PN-456721", "insured_name": "…", "loss_date": "2026-03-05" }
POST /api/claims/{id}/documents   multipart form, field "files" (PDF or images, 60 MB each); each file is queued for the local read
POST /api/claims/{id}/submit      moves the claim into intake processing (needs at least one document)`}
          </pre>
        </Planned>
      )}
      {tab === "bulk" && (
        <Planned icon={<Inbox className="size-6" />} title="Bulk upload">
          <p>Create many claims at once from a spreadsheet and a folder of documents, with a check step before anything is created.</p>
          <p>Today you can drop all of one claim's documents at once on the Create New Claim tab.</p>
        </Planned>
      )}

      {tab === "create" && (
        <ActionBar>
          <span className="mr-auto hidden text-xs text-slate-500 sm:block">
            {files.length ? `${files.length} document${files.length === 1 ? "" : "s"} will be uploaded` : "You can add documents now or later"}
          </span>
          <Button variant="secondary" disabled={running} onClick={() => void run(false)}>
            Save as Draft
          </Button>
          <Button disabled={running} onClick={() => void run(true)}>
            <CloudUpload className="size-4" /> Create Claim
          </Button>
        </ActionBar>
      )}

      <Modal
        open={!!steps}
        onClose={() => !running && setSteps(null)}
        title={failure ? "Something went wrong" : running ? "Creating the claim" : "Done"}
        width="max-w-md"
        footer={
          failure ? (
            <>
              {failure.id && (
                <Button variant="secondary" onClick={() => nav(`/claims/${failure.id}`)}>
                  Open {failure.id}
                </Button>
              )}
              <Button onClick={() => setSteps(null)}>Close</Button>
            </>
          ) : undefined
        }
      >
        <ol className="space-y-3">
          {steps?.map((s) => (
            <li key={s.key} className="flex items-center gap-3 text-sm">
              <span className="grid size-7 shrink-0 place-items-center">
                {s.state === "doing" ? (
                  <LoaderCircle className="size-5 animate-spin text-brand-600" />
                ) : s.state === "done" ? (
                  <CircleCheck className="anim-pop size-5 text-emerald-500" />
                ) : s.state === "error" ? (
                  <CircleX className="size-5 text-red-500" />
                ) : (
                  <span className="size-2 rounded-full bg-slate-300" />
                )}
              </span>
              <span className={cx(s.state === "todo" ? "text-slate-400" : "text-slate-800", s.state === "doing" && "font-medium")}>{s.label}</span>
            </li>
          ))}
        </ol>
        {failure && <ErrorBox error={failure.error} className="mt-4" />}
        {failure?.id && <p className="mt-2 text-xs text-slate-500">The claim record was created. You can open it and add documents there.</p>}
      </Modal>
    </div>
  );
}
