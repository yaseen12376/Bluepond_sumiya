"""scope-v1 item box (1 Dec 2026): find one item in a photo and give its box, or none.

The whole-item check (services/scope_photo.py) needs the item's outline to measure how much of it the damage covers:
repair against replace is judged per part from the damaged share of it (USPTO 11710158; Mallios et al., IEEE Access
2023), and vision-language models are weakest at in-between severity and at "how much" questions, so the share comes
from box geometry, never from asking the model. The read is blind: the prompt names the item only ("find the door"),
never what the file says about it, so the text cannot steer the box. Whether the whole item is in frame is geometry
too (its box clear of the photo's edges).

Each answer is stored as an `item_box` ai_outputs row (the box as its source ref, the model and prompt version) and
reused for the same photo, item and prompt version. The read runs in the gpu lane (services/scope_photo.read_missing).
"""
from __future__ import annotations

from app.config import settings
from app.vision.document import image_for_model
from app.vision.providers.ollama import provider
from app.vision.tasks.photo import FORMAT_TEXT, SYSTEM, _to_norm, box_format

PROMPT_VERSION = "item-box-v1"
SIDE = 1024  # long side of the image sent
EDGE = 0.02  # a box within 2% of an edge runs out of the frame: the whole item is not shown
PREDICT = 160
# the item a component stands for, in the prompt's words (photo_claims.COMPONENT_WORDS keys)
ITEM_WORDS = {"door": "door", "window": "window", "cabinet_counter": "cabinet, counter top or vanity",
              "fixture": "light fixture", "equipment": "appliance or piece of equipment", "appliance": "appliance",
              "plumbing": "plumbing fixture (a sink, toilet, tub or water heater)", "shelving": "shelving unit",
              "signage": "sign"}
SCHEMA = {"type": "object", "properties": {
    "present": {"type": "string", "enum": ["yes", "no", "unclear"]},
    "box_2d": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}},
    "required": ["present"]}


def prompt(item: str, fmt: dict) -> str:
    what = ITEM_WORDS.get(item, item.replace("_", " "))
    box = f"{FORMAT_TEXT[fmt['order']]} {'in pixels' if fmt['scale'] == 'pixels' else 'normalised to 0-1000'}"
    return (f"Find the {what} in this photo. present: is a {what} visible (yes, no or unclear)? If yes, box_2d = one "
            f"box around the whole {what} as far as it is visible, as {box}. If several are visible, box the one "
            "nearest the camera. Describe nothing else.")


def clear_of_edges(box: list[float] | None, edge: float = EDGE) -> bool:
    return bool(box) and box[0] > edge and box[1] > edge and box[2] < 1 - edge and box[3] < 1 - edge


def read(image: bytes, item: str, model: str | None = None) -> tuple[dict, dict]:
    """{item, present, box, whole, version} for one photo; `whole`: the box is clear of the photo's edges."""
    model = model or settings.model_photo
    fmt = box_format(model)
    data, w, h = image_for_model(image, SIDE)
    out, meta = provider.chat_json(model=model, system=SYSTEM, prompt=prompt(item, fmt), schema=SCHEMA, images=[data],
                                   task="item_box", num_predict=PREDICT)
    present = out.get("present") if out.get("present") in ("yes", "no", "unclear") else "unclear"
    box = _to_norm(out.get("box_2d"), fmt, w, h) if present == "yes" else None
    meta.update({"prompt_version": PROMPT_VERSION, "step": "item_box", "box_raw": out.get("box_2d")})
    return {"item": item, "present": present, "box": box, "whole": clear_of_edges(box), "version": PROMPT_VERSION}, meta
