"""Adjuster photo references (P-01 ...) are found on photos printed in a file (their "Photo N" caption), not only in the
file names of uploaded photos (ADJ-03, AC-034)."""
from __future__ import annotations

from app.db import SessionLocal, new_id
from app.models import Claim, Document
from app.services.rules import adjuster as A
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _row


def test_photo_key_spellings():
    assert {A.photo_key("P", "01"), A.photo_key("", "1"), A.photo_key("PH", "001"), A.photo_key("img", "1")} == {"P1"}
    assert A.photo_key("DSC", "12") == "DSC12" and A.photo_key("P", "12") != A.photo_key("P", "1")


def _figure(db, cid, parent, page, k, caption):
    d = Document(id=new_id("DOC"), claim_id=cid, filename=f"report p{page} photo {k}.jpg", sha256=new_id("SHA"), size=1,
                 kind="image", storage_path="x", page_count=1, doc_type="photo", doc_type_confidence=0.95, status="processed",
                 parent_id=parent.id, source={"channel": "figure", "parent_id": parent.id, "page": page, "k": k, "of": 1,
                                              "caption": caption})
    db.add(d)
    return d


def test_captioned_photos_in_a_file_carry_the_adjusters_references(client):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-PREF", "insured_name": "Photo Refs LLC", "loss_date": "2026-03-05"}).json()["id"]
    with SessionLocal() as db:
        ad = _doc(db, cid, "adjuster_report", "adjuster.pdf")
        db.flush()
        _figure(db, cid, ad, 3, 1, "Photo 1: Sales floor, east wall")
        _figure(db, cid, ad, 3, 2, "PHOTO NO. 2 - baseboards along the perimeter")
        _figure(db, cid, ad, 4, 1, "Overall view of the stockroom")  # no reference printed: matches nothing
        db.add(Document(id=new_id("DOC"), claim_id=cid, filename="P3_stockroom.jpg", sha256=new_id("SHA"), size=1, kind="image",
                        storage_path="x", page_count=1, doc_type="photo", doc_type_confidence=0.9, status="processed"))
        for n, (iid, comp, refs) in enumerate([("DMG-01", "Drywall", "P-01, P-02"), ("DMG-02", "Ceiling tiles", "P-03"),
                                               ("DMG-03", "LVP flooring", "P-04")], 1):
            _row(db, ad, "adjuster", "damage_items", n, {"id": iid, "component": comp, "photo_refs": refs})
        db.commit()
        assert A.held_photo_keys(db, cid) == {"P1", "P2", "P3"}
        claim = db.get(Claim, cid)
        b = A.build(db, claim)
        inv = {i["item_id"]: i for i in b["inventory"]}
        assert inv["DMG-01"]["photo_ids_in_file"] == ["P-01", "P-02"]  # both captions
        assert inv["DMG-02"]["photo_ids_in_file"] == ["P-03"]  # "P3_..." names the same photo as P-03
        assert inv["DMG-03"]["photo_ids_in_file"] == []
        gap = next(g for g in b["gaps"] if g["code"] == "photo_refs_missing")
        assert "P-04" in gap["detail"] and "P-01" not in gap["detail"] and "P-03" not in gap["detail"]
