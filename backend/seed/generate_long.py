"""Long synthetic files for the splitting eval (seed/out/LONG), and the documents each one holds.

Packets are made of the seed claim's own documents (seed/out/CLM-78452) plus generated pages: policy forms with
"Page x of y" footers, photo sheets and email printouts. Everything here is fictional.

    python -m seed.generate_long          (run seed.generate_docs first)
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import fitz

HERE = Path(__file__).resolve().parent
SRC = HERE / "out" / "CLM-78452"
OUT = HERE / "out" / "LONG"
PHOTOS = sorted((HERE / "photos").glob("*.jpg"))

FORMS = [("CP 00 90 07 88", "COMMERCIAL PROPERTY CONDITIONS"), ("CP 10 30 06 07", "CAUSES OF LOSS - SPECIAL FORM"),
         ("IL 00 17 11 98", "COMMON POLICY CONDITIONS"), ("CP 00 10 10 12", "BUILDING AND PERSONAL PROPERTY COVERAGE FORM"),
         ("IL 02 70 09 12", "STATE CHANGES - CANCELLATION AND NONRENEWAL")]
POLICY_SENTENCES = [
    "This policy is subject to the policy conditions and to the limits of insurance shown in the Declarations.",
    "We will pay for direct physical loss of or damage to Covered Property at the premises described in the Declarations.",
    "Exclusions: we will not pay for loss or damage caused directly or indirectly by any of the following.",
    "The named insured shown in the Declarations is authorized to make changes in the terms of this policy.",
    "Insuring agreement: coverage applies only to loss that occurs during the policy period shown in the Declarations.",
    "This endorsement modifies insurance provided under the coverage form; all other terms remain unchanged.",
    "Limits of insurance: the most we will pay for loss in any one occurrence is the applicable limit of insurance.",
    "Duties in the event of loss or damage: you must give us prompt notice and a description of how the loss occurred.",
    "Appraisal: if we and you disagree on the value of the property, either may make written demand for an appraisal.",
    "Concealment, misrepresentation or fraud: this coverage form is void in any case of fraud by you at any time.",
]
CAPTIONS = ["North wall, water line at 14 in.", "Sales floor, wet carpet tiles", "Utility room, failed supply fitting",
            "Ceiling, stained tiles above aisle 3", "Stockroom, damaged shelving bases", "East wall, drywall cut to 2 ft"]


def _page(doc: fitz.Document, lines: list[str], footer: str | None = None, header: str | None = None, size: int = 10) -> None:
    pg = doc.new_page(width=612, height=792)
    if header:
        pg.insert_text((54, 38), header, fontsize=8)
    y = 64
    for ln in lines:
        pg.insert_text((54, y), ln, fontsize=size)
        y += size + 5
        if y > 740:
            break
    if footer:
        pg.insert_text((54, 772), footer, fontsize=8)


def _wrap(s: str, n: int = 92) -> list[str]:
    out, cur = [], ""
    for w in s.split():
        if len(cur) + len(w) + 1 > n:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return out + ([cur] if cur else [])


def policy_forms(doc: fitz.Document, rng: random.Random, n: int = 5) -> int:
    pages = 0
    for code, title in FORMS[:n]:
        k = rng.randint(4, 7)
        for i in range(1, k + 1):
            lines = [title, ""] if i == 1 else []
            while len(lines) < 42:
                lines += _wrap(rng.choice(POLICY_SENTENCES)) + [""]
            _page(doc, lines, footer=f"Form {code}        Page {i} of {k}")
            pages += 1
    return pages


def photo_pages(doc: fitz.Document, rng: random.Random, n: int, start: int = 1) -> int:
    for i in range(n):
        pg = doc.new_page(width=612, height=792)
        pg.insert_image(fitz.Rect(36, 70, 576, 640), filename=str(PHOTOS[(start + i) % len(PHOTOS)]), keep_proportion=False)
        pg.insert_text((54, 668), f"Photo {start + i}: {rng.choice(CAPTIONS)}", fontsize=10)
    return n


def email_page(doc: fitz.Document, subject: str, body: list[str]) -> None:
    _page(doc, ["From: Dana Whitfield <dana.whitfield@lakeview-restoration.example>",
                "Sent: Monday, March 9, 2026 10:14 AM", "To: claims@greatlakes-mutual.example",
                "Cc: field.adjuster@lakeshore-adjusting.example", f"Subject: {subject}", "", *body,
                "", "Regards,", "Dana Whitfield", "Project Manager, Lakeview Restoration & Builders Inc."], size=11)


def build() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)
    files = []

    def add(name: str, spec: list) -> None:
        """spec: (source pdf | callable(doc) -> pages, doc_type, truth source or None, duplicate_of part index)"""
        doc, parts, at = fitz.open(), [], 1
        for src, doc_type, truth, dup in spec:
            if callable(src):
                n = src(doc)
            else:
                s = fitz.open(SRC / src)
                doc.insert_pdf(s)
                n = s.page_count
            if doc_type is None:  # pages that belong to the part before them (appendix, photo sheet)
                parts[-1]["pages"][1] = at + n - 1
            else:
                parts.append({"pages": [at, at + n - 1], "doc_type": doc_type, "source": truth, "duplicate_of": dup})
            at += n
        doc.save(OUT / name)
        files.append({"file": name, "pages": at - 1, "parts": parts})

    add("packet_mixed.pdf", [("fnol.pdf", "fnol", "fnol.pdf", None), ("policy.pdf", "policy", "policy.pdf", None),
                             ("adjuster_report.pdf", "adjuster_report", "adjuster_report.pdf", None),
                             ("estimate_v1.pdf", "estimate", "estimate_v1.pdf", None),
                             ("estimate_v2.pdf", "estimate", "estimate_v2.pdf", None),
                             ("invoice_aquadry_INV-M-1045.pdf", "invoice", "invoice_aquadry_INV-M-1045.pdf", None),
                             ("invoice_lakeview_INV-C-2210.pdf", "invoice", "invoice_lakeview_INV-C-2210.pdf", None),
                             ("invoice_lakeview_INV-C-2216.pdf", "invoice", "invoice_lakeview_INV-C-2216.pdf", None),
                             ("payment_advice.pdf", "correspondence", "payment_advice.pdf", None)])
    # one policy: declarations then five forms, each restarting "Page 1 of N" - must stay one document
    add("policy_long.pdf", [("policy.pdf", "policy", "policy.pdf", None), (lambda d: policy_forms(d, rng), None, None, None)])
    # an estimate followed by its photo sheet - one document
    add("estimate_photos.pdf", [("estimate_v1.pdf", "estimate", "estimate_v1.pdf", None),
                                (lambda d: photo_pages(d, rng, 10), None, None, None)])
    add("email_packet.pdf", [
        (lambda d: (email_page(d, "CLM-78452 - mitigation invoice and revised estimate",
                               _wrap("Hello, please find attached our mitigation invoice and the revised repair estimate for "
                                     "the water loss at 123 Lakeview Ave. Photos of the affected areas follow the estimate.")), 1)[1],
         "correspondence", None, None),
        ("invoice_aquadry_INV-M-1045.pdf", "invoice", "invoice_aquadry_INV-M-1045.pdf", None),
        ("estimate_v2.pdf", "estimate", "estimate_v2.pdf", None),
        (lambda d: photo_pages(d, rng, 3, start=20), None, None, None),
        (lambda d: (email_page(d, "RE: CLM-78452 - payment",
                               _wrap("Thank you. The payment advice from the carrier is attached for your records.")), 1)[1],
         "correspondence", None, None),
        ("payment_advice.pdf", "correspondence", "payment_advice.pdf", None)])
    add("scanned_packet.pdf", [("fnol_scanned.pdf", "fnol", "fnol_scanned.pdf", None), ("policy.pdf", "policy", "policy.pdf", None),
                               ("invoice_midwest_INV-S-88231_photo.pdf", "invoice", "invoice_midwest_INV-S-88231_photo.pdf", None),
                               ("payment_advice.pdf", "correspondence", "payment_advice.pdf", None),
                               ("adjuster_report.pdf", "adjuster_report", "adjuster_report.pdf", None)])
    # the same invoice filed twice, apart: the second copy is a repeat of the first
    add("repeats.pdf", [("invoice_aquadry_INV-M-1045.pdf", "invoice", "invoice_aquadry_INV-M-1045.pdf", None),
                        ("invoice_lakeview_INV-C-2210.pdf", "invoice", "invoice_lakeview_INV-C-2210.pdf", None),
                        ("adjuster_report.pdf", "adjuster_report", "adjuster_report.pdf", None),
                        ("invoice_lakeview_INV-C-2210.pdf", "invoice", "invoice_lakeview_INV-C-2210.pdf", 1),
                        ("invoice_lakeview_INV-C-2216.pdf", "invoice", "invoice_lakeview_INV-C-2216.pdf", None),
                        ("payment_advice.pdf", "correspondence", "payment_advice.pdf", None)])
    truth = {"source_claim": "CLM-78452", "files": files}
    (OUT / "ground_truth_long.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    return truth


def main() -> None:
    t = build()
    for f in t["files"]:
        print(f"{f['file']:22s} {f['pages']:3d} pages, {len(f['parts'])} document(s)")


if __name__ == "__main__":
    main()
