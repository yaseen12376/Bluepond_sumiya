"""rooms-v1 photo reader and "what to check" lines (plan A3 step 5), with stub models: no GPU, no Ollama.

- the reader: an image-only, neutral prompt (the same for every photo); two reads, the second mirrored; point-then-count
  with the count used only when both reads agree; the heavier condition; the narrower view;
- the reads, kept apart by source: each estimate and adjuster-report photo stored once as a `room_photo` output with
  its parent page, placed in the room its caption names, a conflicting room guess left out of the photo paths;
- shadow mode: notes on the room cards, never a flag;
- the photo paths' decisions (D2 counts, D1/D4 condition) as pure functions;
- the advice lines: the model's line shows only when it passes its checks; the template stands otherwise;
- a "llamacpp:<name>" model setting routes to llama.cpp."""
from __future__ import annotations

from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import AIOutput, Claim, Finding, Job
from app.services import jobs
from app.services.rooms import brief, photo_room
from app.services.rules import run_all
from app.vision import providers
from app.vision.tasks import room_photo as rp
from seed import generate_rooms as gr
from tests.test_api_contract import client  # noqa: F401  (module-scoped app fixture: the database and its users)

MODEL = "qwen3-vl:4b-instruct"  # box format [x, y] / xyxy on 0-1000
CAPTIONS = ["Bedroom 2 - carpet, light staining", "Bedroom 2 - ceiling light (partial view)",
            "Utility Room - water heater", "Living Room - recessed light", "Utility Room - overview"]
NONE = {"visible": "no", "condition": "cannot_tell", "damage_types": [], "affected_share": "cannot_tell", "boxes": []}


def _surface(cond: str, box=None, types=("water_staining",), share="lt10") -> dict:
    return {"visible": "yes", "condition": cond, "damage_types": list(types) if cond != "none" else [],
            "affected_share": share, "boxes": [box] if box else []}


# what each photo shows, by caption (CAPTIONS order)
SPECS = [
    {"view": "part_of_room", "room_type": "bedroom", "items": {},
     "surfaces": {"carpet": _surface("light", [300, 600, 450, 700])}},
    {"view": "part_of_room", "room_type": "bedroom", "items": {"light": [[500, 80]]}, "items_b": {"light": [[500, 80], [700, 90]]},
     "surfaces": {"ceiling": _surface("none")}},
    {"view": "close_up", "room_type": "laundry_utility", "items": {"water_heater": [[400, 500]]},
     "surfaces": {"hard_floor": _surface("moderate", [200, 800, 600, 950], share="10_50")},
     "surfaces_b": {"hard_floor": _surface("light", [200, 800, 600, 950])}},
    {"view": "close_up", "room_type": "living_area", "items": {"recessed_light": [[500, 300]]}, "surfaces": {}},
    {"view": "whole_room", "room_type": "bathroom", "view_b": "part_of_room", "items": {"water_heater": [[250, 450]]},
     "surfaces": {"wall": _surface("none")}},
]


def _answer(spec: dict, mirrored: bool) -> dict:
    items = spec.get("items_b", spec["items"]) if mirrored else spec["items"]
    surfaces = spec.get("surfaces_b", spec["surfaces"]) if mirrored else spec["surfaces"]

    def flip_pt(p):
        return [1000 - p[0], p[1]] if mirrored else p

    def flip_box(s):
        if not mirrored:
            return s
        return {**s, "boxes": [[1000 - b[2], b[1], 1000 - b[0], b[3]] for b in s["boxes"]]}

    return {"view": spec.get("view_b", spec["view"]) if mirrored else spec["view"], "room_type": spec["room_type"],
            "items": {k: [flip_pt(p) for p in items.get(k, [])] for k in rp.ITEMS},
            "surfaces": {s: flip_box(surfaces.get(s, NONE)) for s in rp.SURFACES},
            "quality": {"blur": False, "dark": False, "cropped": False}}


class Stub:
    """The photo model: answers each photo's two reads from `specs`, in call order, and records every prompt."""

    def __init__(self, specs=SPECS):
        self.specs, self.calls = specs, []

    def __call__(self, *, model, system, prompt, schema, images, task, num_predict, **kw):
        mirrored = list(schema["properties"]["items"]["properties"])[0] != list(rp.ITEMS)[0]
        spec = self.specs[len(self.calls) // 2]
        self.calls.append({"model": model, "system": system, "prompt": prompt, "mirrored": mirrored,
                           "images": len(images or [])})
        return _answer(spec, mirrored), {"latency_s": 1.0, "server": "ollama", "model": model}


@pytest.fixture(scope="module")
def showcase(client, tmp_path_factory):  # noqa: F811
    """The rooms showcase claim, filed with ROOMS on (as test_rooms_showcase files it), then read in shadow mode."""
    out = tmp_path_factory.mktemp("room_photo")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "rooms", True)
        mp.setattr(settings, "room_photo", "shadow")
        mp.setattr(settings, "model_room_photo", MODEL)
        with SessionLocal() as db:
            for cid in gr.CLAIMS:
                gr.seed(db, cid, out)
                db.commit()
            before = sorted(f.code for f in db.scalars(select(Finding).where(Finding.claim_id == gr.SHOWCASE)))
            order = [p["source"]["caption"].split(": ", 1)[-1]
                     for p in photo_room.photo_list(db, photo_room._ledger(db, db.get(Claim, gr.SHOWCASE)))]
            assert sorted(order) == sorted(CAPTIONS)
            stub = Stub([SPECS[CAPTIONS.index(c)] for c in order])  # each photo gets its own answers
            got = photo_room.read_missing(db, gr.SHOWCASE, MODEL, call=stub)
            again = photo_room.read_missing(db, gr.SHOWCASE, MODEL, call=Stub())
            run_all(db, gr.SHOWCASE)
            db.commit()
            after = sorted(f.code for f in db.scalars(select(Finding).where(Finding.claim_id == gr.SHOWCASE)))
        yield {"stub": stub, "got": got, "again": again, "before": before, "after": after, "mp": mp}


def _view():
    from app.api import rooms as api_rooms

    with SessionLocal() as db:
        return api_rooms.view(db, db.get(Claim, gr.SHOWCASE))


# ---------------------------------------------------------------- the reader
def test_the_prompt_is_image_only_and_neutral(showcase):
    calls = showcase["stub"].calls
    fmt = {"order": "xyxy", "scale": 1000}
    assert len(calls) == 10 and all(c["images"] == 1 for c in calls)  # five photos, read twice, one image each
    assert {c["prompt"] for c in calls} == {rp.prompt(fmt, 1), rp.prompt(fmt, -1)}  # the same words for every photo
    assert [c["mirrored"] for c in calls] == [False, True] * 5
    text = " ".join({c["prompt"] for c in calls} | {calls[0]["system"]}).lower()
    for word in ("bedroom", "utility room", "living room", "estimate", "adjuster", "report", "replace", "staining"):
        assert word not in text, word  # no document's words, no room, no leading claim
    for word in ("cause", "coverage", "safety"):
        assert word in calls[0]["system"].lower()  # only to rule them out


def test_two_reads_merge_counts_conditions_and_views():
    stub = Stub([SPECS[1]])
    c, meta = rp.read(_png(), MODEL, call=stub)
    light = next(x for x in c["items"] if x["item"] == "light")
    assert (light["count"], light["reads"], light["reads_agree"]) == (None, [1, 2], False)  # the reads disagree
    assert "light_count" in c["cannot_judge"]
    stub = Stub([SPECS[2]])
    c, meta = rp.read(_png(), MODEL, call=stub)
    heater = next(x for x in c["items"] if x["item"] == "water_heater")
    assert (heater["count"], heater["reads_agree"]) == (1, True)
    assert heater["points"] == [[0.4, 0.5]]  # 0-1000 to a share of the frame; the mirrored read mirrored back agrees
    floor = next(s for s in c["surfaces"] if s["surface"] == "hard_floor")
    assert (floor["condition"], floor["reads"], floor["reads_agree"]) == ("moderate", ["moderate", "light"], False)
    assert floor["boxes"] and floor["boxes"][0]["bbox"] == [0.2, 0.8, 0.6, 0.95]
    carpet = next(s for s in c["surfaces"] if s["surface"] == "carpet")
    assert (carpet["visible"], carpet["condition"]) == ("no", "cannot_tell")  # out of the photo: never graded
    c, _ = rp.read(_png(), MODEL, call=Stub([SPECS[4]]))
    assert (c["view"], c["view_reads"]) == ("part_of_room", ["whole_room", "part_of_room"])  # the narrower view
    assert meta["prompt_sha"] == rp.prompt_sha(MODEL) and len(meta["calls"]) == 2


def test_marks_off_the_photo_or_twice_are_dropped():
    spec = {"view": "whole_room", "room_type": "kitchen", "items": {"light": [[100, 100], [105, 104], [1500, 20], [600, 90]]},
            "surfaces": {}}
    c, _ = rp.read(_png(), MODEL, call=Stub([spec]))
    light = next(x for x in c["items"] if x["item"] == "light")
    assert light["count"] == 2 and light["points"] == [[0.1, 0.1], [0.6, 0.09]]
    # one fixture named twice: a can light is not also a light fixture; a fan with a light kit is a fan only
    spec = {"view": "whole_room", "room_type": "living_area", "surfaces": {},
            "items": {"light": [[500, 500], [300, 120], [800, 300]], "recessed_light": [[505, 510]], "fan": [[790, 310]]}}
    c, _ = rp.read(_png(), MODEL, call=Stub([spec]))
    got = {x["item"]: x["count"] for x in c["items"]}
    assert (got["light"], got["recessed_light"], got["fan"]) == (1, 1, 1)


# ---------------------------------------------------------------- the reads, by source and room
def test_each_photo_is_read_once_with_its_source_and_room(showcase):
    assert showcase["got"] == (5, 5) and showcase["again"] == (0, 0)  # read once; the second job finds nothing to do
    with SessionLocal() as db:
        rows = db.scalars(select(AIOutput).where(AIOutput.claim_id == gr.SHOWCASE, AIOutput.output_type == "room_photo",
                                                 AIOutput.review_status != "superseded")).all()
        assert len(rows) == 5
        by_caption = {o.content["source"]["caption"].split(": ", 1)[-1]: o for o in rows}
        assert sorted(by_caption) == sorted(CAPTIONS)
        for cap, o in by_caption.items():
            src, room = o.content["source"], o.content["room"]
            assert src["parent_type"] == ("estimate" if cap == "Utility Room - overview" else "adjuster_report")
            assert src["parent_id"] and src["page"] and src["bbox"]
            assert (room["label"], room["how"]) == (cap.split(" - ")[0], "caption")
            assert any(r["document_id"] == src["parent_id"] and r["page"] == src["page"] for r in o.source_refs)
            assert o.content["model"]["name"] == MODEL and o.content["version"] == rp.VERSION
        # the documents say Utility Room; the photo looks like a bathroom: a conflict, left out of the photo paths
        over = by_caption["Utility Room - overview"].content["room"]
        assert (over["doc_type"], over["seen"], over["conflict"]) == ("laundry_utility", "bathroom", True)
        assert by_caption["Utility Room - water heater"].content["room"]["conflict"] is False


def test_shadow_mode_shows_notes_and_never_flags(showcase):
    assert showcase["after"] == showcase["before"]  # the reads changed no finding
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "rooms", True)
        mp.setattr(settings, "room_photo", "shadow")
        mp.setattr(settings, "model_room_photo", MODEL)
        v = _view()
    assert v["photos"]["state"] == "shadow" and v["photos"]["read"] == 5 and v["photos"]["unplaced"] == []
    cards = {c["name"].label: c for c in v["rooms"]}
    assert [n["source"]["caption"].split(": ", 1)[-1] for n in cards["Bedroom 2"]["photos"]] == CAPTIONS[:2]
    assert len(cards["Utility Room"]["photos"]) == 2 and len(cards["Living Room"]["photos"]) == 1
    texts = {n["source"]["caption"].split(": ", 1)[-1]: n["text"] for c in v["rooms"] for n in c["photos"]}
    assert texts["Bedroom 2 - carpet, light staining"] == "Carpet: light marks."
    assert texts["Bedroom 2 - ceiling light (partial view)"] ==         "The number of light fixtures is unclear. Ceiling: no visible damage."
    assert texts["Living Room - recessed light"] == "Seems to show 1 recessed light."
    assert texts["Utility Room - water heater"] == "Seems to show 1 water heater. Floor: clear damage on part of it."
    assert v["stats"]["open_flags"] == 3  # the same three room flags as without photos


def test_off_means_no_reads_queued_and_no_notes(showcase):
    with SessionLocal() as db:
        claim = db.get(Claim, gr.SHOWCASE)
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(settings, "rooms", True)
            mp.setattr(settings, "room_photo", "off")
            assert photo_room.mode() == "off" and photo_room.missing(db, claim) == []
            assert photo_room.queue_reads(db, gr.SHOWCASE) is False
            v = _view()
            assert v["photos"]["read"] == 0 and all(c["photos"] == [] for c in v["rooms"])
            mp.setattr(settings, "rooms", False)
            mp.setattr(settings, "room_photo", "shadow")
            assert photo_room.mode() == "off"  # photos need ROOMS


def test_a_new_model_or_prompt_reads_again(showcase):
    with SessionLocal() as db:
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(settings, "rooms", True)
            mp.setattr(settings, "room_photo", "shadow")
            mp.setattr(settings, "model_room_photo", "llamacpp:qwen3.6-35b-a3b")
            claim = db.get(Claim, gr.SHOWCASE)
            assert len(photo_room.missing(db, claim)) == 5  # reads by another model are not this model's
            assert photo_room.queue_reads(db, gr.SHOWCASE) is True
            job = db.scalars(select(Job).where(Job.claim_id == gr.SHOWCASE, Job.kind == "room_photo")).first()
            assert (job.model, job.lane, (job.payload or {}).get("setup")) == ("llamacpp:qwen3.6-35b-a3b", "gpu", "vision")
            assert photo_room.queue_reads(db, gr.SHOWCASE) is False  # one job at a time
            db.delete(job)
            db.commit()


# ---------------------------------------------------------------- the photo paths' decisions
def _read(view="whole_room", counts=None, agree=True, conflict=False, surfaces=None, key="utility"):
    return {"view": view, "room": {"key": key, "conflict": conflict},
            "items": [{"item": k, "count": n if agree else None, "reads_agree": agree} for k, n in (counts or {}).items()],
            "surfaces": [{"surface": s, "condition": c} for s, c in (surfaces or {}).items()]}


def test_count_path_fits_extra_and_unseen():
    one = _read(counts={"light": 1})
    assert photo_room.count_verdict(D(1), [one], "light")[0] == "consistent"  # fits
    assert photo_room.count_verdict(D(2), [one], "light")[0] == "count_differs"  # extra
    assert photo_room.count_verdict(D(2), [_read(view="part_of_room", counts={"light": 1})], "light")[0] == "cannot_tell"
    assert photo_room.count_verdict(D(2), [_read(view="close_up", counts={"light": 1})], "light")[0] == "cannot_tell"
    assert photo_room.count_verdict(D(2), [_read(counts={"light": 1}, agree=False)], "light")[0] == "cannot_tell"
    assert photo_room.count_verdict(D(2), [_read(counts={"light": 0})], "light")[0] == "cannot_tell"  # none in view
    assert photo_room.count_verdict(D(2), [_read(counts={"light": 1}, conflict=True)], "light")[0] == "cannot_tell"
    assert photo_room.count_verdict(D(2), [_read(counts={"recessed_light": 1})], "recessed_light")[0] == "cannot_tell"
    # the highest count over the room's whole-room photos
    v, r = photo_room.count_verdict(D(2), [one, _read(counts={"light": 2})], "light")
    assert v == "consistent" and r["items"][0]["count"] == 2


def test_condition_path_takes_the_heaviest_grade():
    reads = [_read(surfaces={"carpet": "light"}), _read(surfaces={"carpet": "moderate"}),
             _read(surfaces={"carpet": "cannot_tell"}), _read(surfaces={"carpet": "heavy"}, conflict=True)]
    grade, by = photo_room.condition_of(reads, "carpet")
    assert grade == "moderate" and len(by) == 1  # cannot tell and the conflicting photo left out
    assert photo_room.condition_of(reads, "wood_floor") == (None, [])
    assert photo_room.condition_of([_read(surfaces={"hard_floor": "light"})], "vinyl_floor")[0] == "light"
    # a photo whose view the two reads could not name alike grades nothing
    for view in ("cannot_tell", "other"):
        assert photo_room.condition_of([_read(view=view, surfaces={"carpet": "light"})], "carpet") == (None, [])
    assert photo_room.condition_of([_read(view="close_up", surfaces={"carpet": "light"})], "carpet")[0] == "light"


def test_room_kinds_and_conflicts():
    from app.services.rooms import align

    assert photo_room.room_type(align.name_of("Bedroom 2")) == "bedroom"
    assert photo_room.room_type(align.name_of("Utility Room")) == "laundry_utility"
    assert photo_room.room_type(align.name_of("Family Room")) == "living_area"
    assert photo_room.conflict("kitchen", "bathroom") and not photo_room.conflict("living_area", "dining")
    assert not photo_room.conflict("garage", "laundry_utility") and not photo_room.conflict("kitchen", "cannot_tell")
    assert photo_room.photo_number("Photo 12: Kitchen - ceiling") == 12 and photo_room.photo_number("Kitchen") is None


# ---------------------------------------------------------------- the "what to check" lines
GOOD = "Check the photos and the adjuster's notes for Bedroom 2 to see whether the carpet needs replacing or cleaning."
NEW_NUMBER = "Check whether 3 light fixtures in Bedroom 2 were damaged."
OTHER_ROOM = "Compare the Living Room walls with the Kitchen walls before accepting the extra coat."


def test_the_model_line_shows_only_when_it_passes(showcase, monkeypatch):
    answers = {"ROOM.scope": GOOD, "ROOM.count": NEW_NUMBER, "ROOM.paint": OTHER_ROOM}
    asked = []

    def stub(*, model, system, prompt, schema, **kw):
        code = next(c for c, _ in (("ROOM.scope", "additional"), ("ROOM.count", "count"), ("ROOM.paint", "paint"))
                    if _ in prompt.lower().split('"question"')[1][:80])
        asked.append((model, code))
        return {"line": answers[code]}, {"server": "ollama", "model": model, "latency_s": 0.5}

    monkeypatch.setattr(settings, "rooms", True)
    monkeypatch.setattr(settings, "model_brief", "qwen3.5:4b")
    monkeypatch.setattr(providers, "chat_json", stub)
    with SessionLocal() as db:
        assert brief.queue(db, gr.SHOWCASE) is True
        db.commit()
        job = db.scalars(select(Job).where(Job.claim_id == gr.SHOWCASE, Job.kind == "room_check")).first()
        assert (job.model, job.lane) == ("qwen3.5:4b", "gpu")
        jobs.HANDLERS["room_check"](db, job)
        db.commit()
        assert sorted(c for _, c in asked) == ["ROOM.count", "ROOM.paint", "ROOM.scope"]
        assert brief.queue(db, gr.SHOWCASE) is False  # every open flag has a line for its facts: never asked again
        db.delete(job)
        db.commit()
    v = _view()
    lines = {f["code"]: f["check_line"] for c in v["rooms"] for f in c["flags"]}
    assert lines["ROOM.scope"]["source"] == "ai" and lines["ROOM.scope"]["text"] == GOOD
    for code in ("ROOM.count", "ROOM.paint"):  # a new number; another room: the template stands
        assert lines[code]["source"] == "template" and lines[code]["text"]
    with SessionLocal() as db:
        kept = {o.content["text"]: o.content["check"] for o in db.scalars(
            select(AIOutput).where(AIOutput.claim_id == gr.SHOWCASE, AIOutput.output_type == "room_check"))}
    assert kept[NEW_NUMBER]["unknown_numbers"] == ["3"] and kept[OTHER_ROOM]["other_rooms"] == ["Kitchen"]


def test_the_advice_check_refuses_accusations_and_savings():
    f = {"room": "Living Room", "item": "wall", "advice": "A primer and 2 coats is usual.", "estimate_lines": []}
    assert brief.check("Check whether a colour change or new drywall needs the extra coat in Living Room.", f)["ok"]
    assert not brief.check("The third coat in Living Room is excessive and should be removed.", f)["ok"]
    assert not brief.check("Removing the third coat would be a saving for the Living Room.", f)["ok"]
    assert not brief.check("Check it.", f)["ok"]  # too short to say what to check


# ---------------------------------------------------------------- llama.cpp routing
def test_a_llamacpp_setting_routes_to_llamacpp(monkeypatch):
    from app.vision.providers import llamacpp

    seen = {}

    def fake(**kw):
        seen.update(kw)
        return {"ok": True}, {"model": kw["model"]}

    monkeypatch.setattr(llamacpp, "chat_json", fake)
    data, meta = providers.chat_json(model="llamacpp:qwen3.6-35b-a3b", system="s", prompt="p", schema={}, task="t")
    assert (data, meta["server"], seen["model"]) == ({"ok": True}, "llamacpp", "qwen3.6-35b-a3b")
    stopped = []
    monkeypatch.setattr(llamacpp.server, "stop", lambda: stopped.append(1))
    providers.release("qwen3-vl:4b-instruct")
    providers.release("llamacpp:qwen3.6-35b-a3b")
    assert stopped == [1]  # only a llama.cpp model's server is stopped after a batch


def _png() -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (400, 300), (180, 170, 160)).save(buf, "PNG")
    return buf.getvalue()
