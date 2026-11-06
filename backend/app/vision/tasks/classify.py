"""Document classification: fast local VLM + a keyword prior from the page title area as a cheap
second signal. Agreement -> high confidence; disagreement -> needs review."""
from __future__ import annotations

import re

from app.config import settings
from app.vision.document import DocContent, image_for_model
from app.vision.grounding import MODEL_CONF
from app.vision.providers.ollama import provider
from app.vision.schemas import CLASSIFY_SCHEMA, DOC_LABELS, DOC_TYPES

PROMPT_VERSION = "classify-v1"
RULES = [  # (pattern on the first lines, class) - first match wins
    (r"first notice of loss|\bfnol\b|notice of loss", "fnol"),
    (r"\binvoice\b", "invoice"),
    (r"\bestimate\b", "estimate"),
    (r"adjuster|field inspection report|inspection report", "adjuster_report"),
    (r"engineer", "engineering_report"),
    (r"declarations|policy (form|jacket)|coverage form|commercial property policy", "policy"),
    (r"payment advice|remittance|\bdear\b|re:", "correspondence"),
]
SYSTEM = "You sort documents received for a property insurance claim. Answer with the single best class."


def keyword_prior(doc: DocContent) -> str | None:
    head = " ".join(l.text for l in doc.pages[0].lines[:15]).lower() if doc.pages else ""
    for pat, cls in RULES:
        if re.search(pat, head):
            return cls
    return None


def classify(doc: DocContent, model: str | None = None) -> dict:
    model = model or settings.model_fast
    p1 = doc.pages[0]
    prior = keyword_prior(doc)
    if doc.kind == "image" and len(p1.lines) < 6:
        prior = prior or "photo"
    text = doc.text(pages=[1], max_chars=2500) or "(no text found on this page)"
    classes = "\n".join(f"- {k}: {v}" for k, v in DOC_LABELS.items())
    prompt = (f"Classes:\n{classes}\n\nThe first page image is attached. Its text (may be empty for photographs):\n{text}\n\n"
              "Return doc_type, confidence, a short title for the document and a one-line reason.")
    img = image_for_model(p1.image, 896)[0]
    out, meta = provider.chat_json(model=model, system=SYSTEM, prompt=prompt, schema=CLASSIFY_SCHEMA, images=[img])
    dt = out.get("doc_type") if out.get("doc_type") in DOC_TYPES else "other"
    conf = MODEL_CONF.get(out.get("confidence"), 0.6)
    if prior and prior == dt:
        conf = max(conf, 0.95)
    elif prior and prior != dt:
        conf = min(conf, 0.6)
    meta["prompt_version"] = PROMPT_VERSION
    return {"doc_type": dt, "confidence": round(conf, 3), "model_confidence": out.get("confidence"), "keyword_prior": prior,
            "title": out.get("title", ""), "reason": out.get("reason", ""), "review": conf < 0.8, "meta": meta}
