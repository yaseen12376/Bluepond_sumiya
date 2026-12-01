"""Panel detector (app/vision/panels.py): find the separate photos inside one image (a collage). Synthetic textured
images only (soft shading, boxes of every size, lines, noise: no files on disk, no models). A collage is found with
the right rects; a single photo is never split, whatever it holds: a two-tone wall, a door gap, a pole, black borders.

The collage tests use fixed seeds that the detector finds (it is a statistical test: two unrelated photos can share a
brightness trend by chance and are then left alone, which costs recall, never precision); the many-seeds test at the
end bounds the recall on random collages and demands that no single photo is ever split."""
from __future__ import annotations

import io
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from app.vision import panels as P

SIDE_TOL = 0.02


def _field(rng, w: int, h: int, cell: int) -> np.ndarray:
    """Smooth random field in 0..1 (blobs about `cell` px)."""
    small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.Resampling.BICUBIC)
    return np.asarray(im, dtype=np.float32) / 255.0


def photo(w: int, h: int, seed: int) -> Image.Image:
    """A textured picture the way rooms and streets are: soft shading and a brightness trend, boxes of every size
    (doors, windows, furniture, panels) in several greys, a few long lines, a little noise."""
    rng = np.random.default_rng(seed)
    v = 0.45 + 0.35 * _field(rng, w, h, 90) + 0.12 * _field(rng, w, h, 30) + rng.uniform(-0.2, 0.2) * np.linspace(0, 1, h, dtype=np.float32)[:, None]
    v = np.clip(v, 0, 1)
    im = Image.fromarray((40 + 180 * v).astype(np.uint8)).convert("RGB")
    d = ImageDraw.Draw(im)
    for _ in range(int(rng.integers(26, 40))):
        bw, bh = int(rng.integers(w // 14, w // 3)), int(rng.integers(h // 14, h // 3))
        x0, y0 = int(rng.integers(-bw // 2, w - bw // 2)), int(rng.integers(-bh // 2, h - bh // 2))
        grey = int(rng.integers(25, 235))
        d.rectangle((x0, y0, x0 + bw, y0 + bh), fill=(grey, int(grey * rng.uniform(0.8, 1.1)) % 256, int(grey * rng.uniform(0.8, 1.1)) % 256))
    for _ in range(5):
        y = int(rng.integers(0, h))
        slant = int(rng.integers(3, 12)) * int(rng.choice([-1, 1]))  # a level line in a photo is never dead straight
        d.line((0, y, w, y + slant), fill=tuple(int(c) for c in rng.integers(0, 255, 3)), width=int(rng.integers(1, 3)))
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) + rng.normal(0, 1.5, (h, w, 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _jpeg(im: Image.Image, q: int = 90) -> bytes:
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return b.getvalue()


def row(widths: list[int], h: int, gutter: int, color: tuple, seed: int = 1) -> tuple[Image.Image, list]:
    """Photos side by side; returns the image and the true normalised rects."""
    W = sum(widths) + gutter * (len(widths) - 1)
    canvas = Image.new("RGB", (W, h), color)
    rects, x = [], 0
    for i, w in enumerate(widths):
        canvas.paste(photo(w, h, seed + i), (x, 0))
        rects.append((x / W, 0.0, (x + w) / W, 1.0))
        x += w + gutter
    return canvas, rects


def column(heights: list[int], w: int, gutter: int, color: tuple, seed: int = 1) -> tuple[Image.Image, list]:
    H = sum(heights) + gutter * (len(heights) - 1)
    canvas = Image.new("RGB", (w, H), color)
    rects, y = [], 0
    for i, h in enumerate(heights):
        canvas.paste(photo(w, h, seed + i), (0, y))
        rects.append((0.0, y / H, 1.0, (y + h) / H))
        y += h + gutter
    return canvas, rects


def grid(cw: int, ch: int, gutter: int, color: tuple, seed: int = 1) -> tuple[Image.Image, list]:
    W, H = 2 * cw + gutter, 2 * ch + gutter
    canvas = Image.new("RGB", (W, H), color)
    rects = []
    for i in range(4):
        x, y = (i % 2) * (cw + gutter), (i // 2) * (ch + gutter)
        canvas.paste(photo(cw, ch, seed + i), (x, y))
        rects.append((x / W, y / H, (x + cw) / W, (y + ch) / H))
    return canvas, rects


def assert_rects(found, truth):
    assert len(found) == len(truth), (found, truth)
    for f, t in zip(found, truth):
        assert max(abs(a - b) for a, b in zip(f, t)) <= SIDE_TOL, (f, t)


def matches(found, truth) -> bool:
    return len(found) == len(truth) and all(max(abs(a - b) for a, b in zip(f, t)) <= SIDE_TOL for f, t in zip(found, truth))


# ---------------------------------------------------------------------------------------------------------------
# collages are found

# (gutter px, gutter colour, seed): no gutter, 4 px white, 12 px black, 4 px black, 12 px white
GUTTERS = [(0, (0, 0, 0), 1), (4, (255, 255, 255), 1), (12, (0, 0, 0), 2), (4, (0, 0, 0), 1), (12, (255, 255, 255), 2)]


def test_side_by_side_equal():
    for g, color, seed in GUTTERS:
        im, truth = row([480, 480], 600, g, color, seed=seed)
        assert_rects(P.find_panels(_jpeg(im)), truth)


def test_side_by_side_unequal():
    for g, color, _ in GUTTERS:
        im, truth = row([420, 640], 560, g, color, seed=1)
        assert_rects(P.find_panels(_jpeg(im)), truth)
        im, truth = row([700, 380], 560, g, color, seed=1)
        assert_rects(P.find_panels(_jpeg(im)), truth)


def test_stacked():
    for g, color, _ in GUTTERS:
        im, truth = column([420, 420], 640, g, color, seed=1)
        assert_rects(P.find_panels(_jpeg(im)), truth)
        im, truth = column([300, 520], 640, g, color, seed=1)
        assert_rects(P.find_panels(_jpeg(im)), truth)


def test_grid_2x2_in_reading_order():
    for g, color, _ in GUTTERS:
        im, truth = grid(420, 320, g, color, seed=1)
        assert_rects(P.find_panels(_jpeg(im)), truth)  # top-left, top-right, bottom-left, bottom-right


def test_three_up_strip():
    im, truth = row([360, 360, 360], 520, 8, (255, 255, 255), seed=1)
    assert_rects(P.find_panels(_jpeg(im)), truth)
    im, truth = row([360, 360, 360], 520, 12, (0, 0, 0), seed=1)
    assert_rects(P.find_panels(_jpeg(im)), truth)


def test_big_image_is_found_fast():
    im, truth = row([1000, 1000], 1400, 6, (255, 255, 255), seed=4)
    data = _jpeg(im)
    P.find_panels(data)
    times = []
    for _ in range(5):
        t = time.perf_counter()
        found = P.find_panels(data)
        times.append(time.perf_counter() - t)
    assert_rects(found, truth)
    assert sorted(times)[2] < 0.25, times  # target 0.1 s: the bar leaves room for a slow machine


def test_deterministic_and_bytes_equal_image():
    im, truth = row([480, 480], 600, 4, (255, 255, 255), seed=1)
    png = io.BytesIO()
    im.save(png, "PNG")
    a = P.find_panels(im)
    assert a == P.find_panels(im) == P.find_panels(png.getvalue())  # lossless bytes: the same pixels, the same answer
    assert_rects(a, truth)


# ---------------------------------------------------------------------------------------------------------------
# a single photo is never split

def _scene(w: int = 900, h: int = 600, seed: int = 5) -> Image.Image:
    """One scene whose shading and lines run all the way across."""
    return photo(w, h, seed)


def test_single_photo_is_not_split():
    for seed in range(1, 9):
        assert P.find_panels(_scene(seed=seed)) == []
        assert P.find_panels(_jpeg(_scene(seed=seed))) == []


def test_two_tone_wall_with_shared_shading_is_not_split():
    base = np.asarray(_scene(900, 600, 11), dtype=np.float32)
    for gain, offset in [(0.6, 0), (0.75, -25), (1.4, 0), (0.5, 20)]:
        a = base.copy()
        a[:, 450:] = np.clip(a[:, 450:] * gain + offset, 0, 255)  # exactly vertical edge, shading shared
        im = Image.fromarray(a.astype(np.uint8))
        assert P.find_panels(im) == [], (gain, offset)
        assert P.find_panels(_jpeg(im)) == [], (gain, offset)


def test_dark_door_gap_over_most_of_the_height_is_not_split():
    base = _scene(900, 600, 12)
    for width in (3, 6):
        im = base.copy()
        ImageDraw.Draw(im).rectangle((450 - width // 2, 60, 450 + width // 2, 60 + 480), fill=(14, 14, 14))
        assert P.find_panels(im) == []
        assert P.find_panels(_jpeg(im)) == []


def test_door_gap_over_the_whole_height_is_not_split():
    base = _scene(900, 600, 13)
    im = base.copy()
    ImageDraw.Draw(im).rectangle((448, 0, 452, 600), fill=(14, 14, 14))
    assert P.find_panels(_jpeg(im)) == []


def test_bright_pole_is_not_split():
    base = _scene(900, 600, 14)
    for x, width in ((450, 14), (380, 24), (520, 8)):
        im = base.copy()
        ImageDraw.Draw(im).rectangle((x, 0, x + width, 600), fill=(238, 238, 232))
        assert P.find_panels(im) == [], (x, width)
        assert P.find_panels(_jpeg(im)) == [], (x, width)


def test_photo_with_black_letterbox_borders_is_not_split():
    inner = photo(700, 420, 15)
    for pad_x, pad_y in ((100, 90), (200, 40), (60, 0)):
        im = Image.new("RGB", (700 + 2 * pad_x, 420 + 2 * pad_y), (0, 0, 0))
        im.paste(inner, (pad_x, pad_y))
        assert P.find_panels(im) == []
        assert P.find_panels(_jpeg(im)) == []


def test_tiny_and_flat_images_are_not_split():
    tiny, _ = row([150, 150], 120, 4, (255, 255, 255), seed=6)
    assert P.find_panels(tiny) == []
    small, _ = row([190, 190], 160, 4, (255, 255, 255), seed=6)  # panels under 200 px
    assert P.find_panels(small) == []
    assert P.find_panels(Image.new("RGB", (900, 600), (128, 128, 128))) == []
    half = Image.new("RGB", (900, 600), (30, 30, 30))
    ImageDraw.Draw(half).rectangle((450, 0, 900, 600), fill=(220, 220, 220))
    assert P.find_panels(half) == []  # two flat colours prove nothing
    assert P.find_panels(b"not an image") == []


def test_line_outside_the_middle_half_is_not_a_split():
    # a collage whose seam would lie at 15% of the width: not a 2-up, never split
    im, _ = row([135, 765], 600, 4, (255, 255, 255), seed=7)
    assert P.find_panels(im) == []


# ---------------------------------------------------------------------------------------------------------------
# many seeds: recall is bounded below, precision is exact

def test_many_random_collages_are_found_and_no_single_photo_is_split():
    found = total = 0
    for seed in range(100, 136):
        g, color, _ = GUTTERS[seed % len(GUTTERS)]
        kind = seed % 3
        if kind == 0:
            im, truth = row([480, 560], 600, g, color, seed=seed)
        elif kind == 1:
            im, truth = column([400, 440], 640, g, color, seed=seed)
        else:
            im, truth = grid(400, 300, g, color, seed=seed)
        total += 1
        found += matches(P.find_panels(_jpeg(im)), truth)
    assert found / total >= 0.6, (found, total)

    split = []
    for seed in range(200, 230):
        base = photo(900, 600, seed)
        arr = np.asarray(base, dtype=np.float32)
        two_tone = arr.copy()
        two_tone[:, 450:] = np.clip(two_tone[:, 450:] * 0.7 - 10, 0, 255)
        gap = base.copy()
        ImageDraw.Draw(gap).rectangle((447, 40, 452, 560), fill=(14, 14, 14))
        pole = base.copy()
        ImageDraw.Draw(pole).rectangle((430, 0, 450, 600), fill=(238, 238, 232))
        boxed = Image.new("RGB", (1100, 700), (0, 0, 0))
        boxed.paste(base, (100, 50))
        for name, im in (("plain", base), ("two-tone", Image.fromarray(two_tone.astype(np.uint8))), ("gap", gap), ("pole", pole), ("boxed", boxed)):
            if P.find_panels(_jpeg(im)):
                split.append((seed, name))
    assert split == [], split
