"""Every job a local model does, the model that does it and whether it runs today (Admin > System, 5 Dec 2026).

The page used to list four fixed roles, so a model doing a newer job (the room photos' second reader, gemma4:e4b) did
not show anywhere. Each entry names the job in plain words; `on` follows the same switches the jobs themselves read."""
from __future__ import annotations

import os

from app.config import settings


def roles() -> list[dict]:
    s = settings
    v5 = s.photo_pipeline == "v5"
    claims = s.photo_check == "v5" and v5  # services/claims_check.enabled
    rooms = s.rooms and s.room_photo in ("on", "shadow")
    shadow = " (shadow: stored, not shown)" if s.room_photo == "shadow" else ""
    out: list[dict] = []

    def add(key: str, job: str, model: str | None, on: bool, note: str | None = None) -> None:
        out.append({"key": key, "job": job, "model": model or None, "on": bool(on and model), "note": note})

    if s.model_text == s.model_vision:
        add("extract", "Read documents", s.model_text, True)
    else:
        add("text", "Read documents: text pages", s.model_text, True)
        add("vision", "Read documents: scans and images", s.model_vision, True)
    add("fast", "Sort documents and quick reads", s.model_fast, True)
    add("photo", "Describe damage photos", s.model_photo, True)
    if s.photo_quick_model and s.photo_quick_model != s.model_photo:
        add("photo_quick", "Damage photos: first look", s.photo_quick_model, v5)
    add("photo_second", "Damage photos: second opinion", s.photo_second_model, v5 and bool(s.photo_second_model))
    add("claims", "Check what documents say against the photos", s.model_claims, claims)
    add("claims_second", "Text vs photo: second model agrees on each flag", s.model_claims_second, claims)
    add("room_photo", "Room photos: first reader", s.model_room_photo, rooms, shadow or None)
    add("room_photo_second", "Room photos: second reader", s.model_room_photo_second, rooms and bool(s.model_room_photo_second),
        shadow or None)
    add("brief", "Claim brief (Bottom line)", s.model_brief, True)
    add("second", "Second opinion on document readings", s.model_second, s.second_opinion)
    add("embed", "Match charges to estimate lines by meaning", s.model_embed,
        os.environ.get("SCOPE_EMBED", "on").strip().lower() != "off")  # rules/semantic.mode
    return out
