"""A2's OWLv2 counting rule (app/eval/damage_tools.py): no model is loaded."""
from __future__ import annotations

from app.eval import damage_tools as dt

Q = {it: dt.ITEM_OF.index(it) for it in dt.QUERIES}  # the first query of each item
TAU = {it: 0.2 for it in dt.QUERIES}


def _b(x0, y0, x1, y1, score, item):
    return [x0, y0, x1, y1, score, Q[item]]


def test_one_box_per_place_and_the_threshold():
    boxes = [_b(0, 0, 10, 10, 0.9, "light"), _b(1, 1, 11, 11, 0.5, "light"),  # one fixture, two boxes
             _b(50, 50, 60, 60, 0.3, "light"), _b(80, 80, 90, 90, 0.1, "light")]  # under the threshold
    assert dt.counts(boxes, TAU)["light"] == 2
    assert dt.counts(boxes, {**TAU, "light": 0.05})["light"] == 3


def test_a_light_box_on_a_fan_or_a_can_light_is_that_fixture():
    boxes = [_b(0, 0, 40, 40, 0.6, "fan"), _b(10, 10, 30, 30, 0.5, "light"),
             _b(100, 0, 110, 10, 0.4, "recessed_light"), _b(100, 0, 110, 10, 0.45, "light"),
             _b(200, 200, 230, 230, 0.7, "light")]
    assert dt.counts(boxes, TAU) == {"light": 1, "recessed_light": 1, "fan": 1, "toilet": 0, "water_heater": 0}
