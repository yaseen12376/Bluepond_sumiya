"""Panel detector: find the separate photos inside one image (a collage). Numpy + PIL only, deterministic.

Why (30 Nov 2026, CLM-90011 p.4): the image is two photos side by side. Read as one picture, its damage boxes land on
the wrong half (a "burn char" box on a blue unit in the left photo, the charring being in the right one). Reading each
photo on its own needs the rects of the photos first.

find_panels(image) -> [(x0, y0, x1, y1), ...]: normalised 0-1 rects of the photos inside a composite image, gutters
trimmed, in reading order (rows top to bottom, each left to right); [] for a single photo, and whenever in doubt:
PRECISION FIRST, a single photo is never split (each half would be read out of context).

A line between two photos is looked for along each axis (at most 4 panels: the first line splits the image, one more
round inside each half finds a 3-up strip or a 2x2 grid), from two kinds of evidence that must BOTH hold:
1. a line exists:
   - gutter: a band 1-40 px wide (original scale) of near-uniform columns (rows), >= 97% of the extent within a few grey
     levels of the same grey, with textured photo content on both sides; or
   - seam (no gutter): the intensity step between two columns is the largest of its neighbours on at least 60% of the
     extent and stands out from the steps around it; at full resolution it is dead straight (a horizon, a roof line
     or a floor edge wanders by more than a pixel); and it is not a thin line (a door gap, a pole's edge has a partner
     edge a few px away after which the picture is back at the grey it had before the step);
2. the two sides are strangers: the pixel columns just left of the line and just right of it do not correlate (on the
   vertical profile) the way two columns of one scene correlate at the same spacing inside each side. A wall corner, a
   doorframe, a window mullion or a pole keeps the scene's shading and lines across it; two different photos do not.
   A flat or noisy picture, whose columns do not correlate even in one scene, can not prove this and is never split.
The line must lie between 25% and 75% of the side, and each panel must be at least 20% of the side and 200 px along
the split (so a tiny image is never split). When one half of a first split holds a line and the other half has none,
a line in the other half at the same place (an aligned 2x2 grid) is accepted on weaker proof.

The tests that decide are statistical, so the detector says "no" when unsure: two unrelated photos that share a
brightness trend by chance are left whole. Measured (30 Nov 2026, CPU): 0 of 49 dev photos split (seed/photos_triage,
seed/photos_src); 0 of 735 stress negatives (a gain step with shared shading, a wall corner, a pole, a door gap, on
the same photos) split; about half of synthetic collages found (see tests/test_panels.py for the fixtures).

The gutter test runs on the image at (nearly) full resolution on a subsample of its rows, the seam and stranger tests
on a copy downscaled to about 512 px. No model, no GPU, no disk."""
from __future__ import annotations

import io

import numpy as np
from PIL import Image

Rect = tuple[float, float, float, float]

WORK_SIDE = 512            # the seam and stranger tests run on a copy whose long side is about this
MAX_FULL = 2048            # the gutter test runs on the image at this long side at most
DRAFT_FROM = 2400         # a JPEG at least this long is decoded at half size (the decoder does it for free)
MAX_PANELS = 4
MIN_SIDE_FRAC = 0.20       # each panel: this share of the full side along the split ...
MIN_SIDE_PX = 200          # ... and at least this many px
WIN_LO, WIN_HI = 0.25, 0.75  # a line lies between these shares of the (panel's) side

# gutter
GUT_MIN_PX, GUT_MAX_PX = 1, 40
GUT_TOL = 10               # grey levels from the column's median
GUT_FRAC = 0.97            # share of the extent that must be within the tolerance
GUT_SAME = 14              # grey levels: the whole band is one grey
GUT_CONTENT = 0.75         # share of the columns on each side that must be textured (not gutter-like)

# seam
SEAM_STEP_MIN = 4.0        # grey levels: a smaller step is no step
SEAM_LOCAL = 2             # the step is the largest within +- this many columns
SEAM_FRAC = 0.60           # share of the rows where it is (a horizon in a dev photo reaches 0.75, so see SEAM_STRAIGHT)
SEAM_STRAIGHT = 0.90       # share of the plain-step rows where the full-resolution step sits at one column (+-1 px)
STRAIGHT_PLAIN = 16        # grey levels: a step this big is plainly there
SEAM_RATIO = 2.0           # mean step at the seam over the mean step around it
SEAM_CAND = 6              # best candidates examined per axis
LINE_BACK = 0.5            # share of rows where the picture comes back within 40 px: a line (door gap, pole), not a seam
LINE_TOL = 0.6             # "back at the grey it had before the step": within this share of the step
LINE_REACH_PX = 40

# strangers
CROSS_PAIRS = 3            # column pairs compared across the line (spacing grows by 2 columns each)
STRANGER_SEAM = -0.5       # (correlation across the line) - (correlation at the same spacing inside the sides) <= this
STRANGER_BAND = -0.5       # a pure white or black band (a collage tool's gutter)
STRANGER_BAND_GREY = -0.8  # any other grey: a bright pole, a dark door gap look like a gutter too, so ask for more
PURE_BLACK, PURE_WHITE = 6, 249
TWIN_PX, TWIN_FRAC = 8, 0.02  # an aligned grid: the line in the second half lies this close to the first half's ...
TWIN_BAR = -0.2            # ... and needs only this proof (the pixel-straight line, the content test still apply)
BASE_MIN = 0.3             # the sides' own correlation must be at least this to prove anything
MARGIN = 1                 # columns skipped next to the line (a block of the downscale may hold the line itself)


_TRANSPOSE = {2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180, 4: Image.Transpose.FLIP_TOP_BOTTOM,
              5: Image.Transpose.TRANSPOSE, 6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
              8: Image.Transpose.ROTATE_90}


def _gray(image: bytes | Image.Image) -> Image.Image:
    im = Image.open(io.BytesIO(image)) if isinstance(image, (bytes, bytearray)) else image
    try:
        orient = int(im.getexif().get(0x0112, 1) or 1)
    except Exception:
        orient = 1
    w, h = im.size
    if im.format == "JPEG" and max(w, h) >= DRAFT_FROM:
        im.draft("L", (w // 2, h // 2))  # the decoder halves it for free
    g = im.convert("L")
    if orient in _TRANSPOSE:
        g = g.transpose(_TRANSPOSE[orient])
    if max(g.size) > MAX_FULL:
        k = max(g.size) / MAX_FULL
        g = g.resize((max(1, round(g.width / k)), max(1, round(g.height / k))), Image.Resampling.BOX)
    return g


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) of each run of True."""
    if not mask.any():
        return []
    d = np.diff(np.concatenate(([0], mask.view(np.int8), [0])))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()))


# ---------------------------------------------------------------------------------------------------------------
# evidence 2: are the two sides strangers?

def _detrend(small: np.ndarray) -> np.ndarray:
    """Each column minus its best parabola along the rows: the brightness trend two unrelated photos often share
    (light sky, dark ground) would otherwise pass for a sign of one scene."""
    t = np.linspace(-1.0, 1.0, small.shape[0])
    v = np.vander(t, 3)
    coef, *_ = np.linalg.lstsq(v, small, rcond=None)
    return small - v @ coef


def _highpass(small: np.ndarray) -> np.ndarray:
    """Each column minus its moving average over a third of the rows."""
    h = small.shape[0]
    k = max(3, h // 3)
    pad = np.pad(small, ((k // 2, k - 1 - k // 2), (0, 0)), mode="edge")
    c = np.cumsum(np.vstack([np.zeros((1, small.shape[1])), pad]), axis=0)
    return small - (c[k:] - c[:-k]) / k


def strangers(small: np.ndarray, a: int, b: int) -> dict:
    """small: (rows, columns) float gray; a = last column left of the line, b = first column right of it. `d` = the
    correlation of the vertical profiles of column pairs (a-o, b+o) across the line, minus the correlation at the
    same spacings inside each side (not within 6 columns of the line), as the mean of the raw profiles and the
    detrended ones: one scene gives about 0 (its shading and lines run across), two photos a large negative. `base`
    = the inside value of the raw profiles: a picture whose own columns do not correlate (flat, noisy) can not prove
    strangers."""
    parts = [_cross_minus_inside(x, a, b) for x in (small, _detrend(small), _highpass(small))]
    if any(p is None for p in parts):
        return {"d": None, "base": None}
    return {"d": float(np.mean([p[0] for p in parts])), "base": parts[0][1]}


def _cross_minus_inside(small: np.ndarray, a: int, b: int) -> tuple[float, float] | None:
    h, w = small.shape
    c = small - small.mean(axis=0)
    s = np.sqrt((c * c).sum(axis=0))
    ok = s > 1.0 * np.sqrt(h)  # a column whose spread is under one grey level says nothing
    z = c / np.where(ok, s, 1.0)
    cross: list[float] = []
    base: list[float] = []
    for o in range(CROSS_PAIRS):
        i, j = a - o, b + o
        if i < 0 or j >= w:
            break
        if ok[i] and ok[j]:
            cross.append(float((z[:, i] * z[:, j]).sum()))
        sp = j - i
        cc = (z[:, :-sp] * z[:, sp:]).sum(axis=0)
        p = np.arange(w - sp)
        keep = ok[:-sp] & ok[sp:] & ((p + sp <= a - 6) | (p >= b + 6))
        if keep.any():
            base.append(float(np.median(cc[keep])))
    if not cross or not base:
        return None
    cr, ba = float(np.mean(cross)), float(np.mean(base))
    return cr - ba, ba


def _thin_line(small: np.ndarray, j: int, px: float) -> float:
    """Is the step between columns j and j+1 one edge of a thin line (a door gap, a pole, a crack, a frame)? Then
    its other edge, within LINE_REACH_PX (px = original px per work column), steps back: on the rows where this step
    is plain (>= 8 grey levels), the share of rows where, k columns on, the picture is back at the grey it had before
    the step (within 40% of the step). Two photos side by side never come back: the second photo goes on. Returns the
    best share found over k and both directions, 0 to 1."""
    w = small.shape[1]
    if j < 3 or j + 4 >= w:
        return 0.0
    reach = max(2, int(round(LINE_REACH_PX / px)))
    best = 0.0
    # this edge is the line's first (it runs on to the right of j) or its last (it runs on to the left). The edge may
    # be a ramp over two or three columns (blur, the downscale), so the grey outside is taken two columns clear of it
    # and the depth of the line from the two columns just inside.
    for outside, inside, far_of in ((j - 2, (j + 1, j + 2), lambda k: j + 2 + k), (j + 3, (j, j - 1), lambda k: j - 1 - k)):
        depth = np.maximum(np.abs(small[:, inside[0]] - small[:, outside]), np.abs(small[:, inside[1]] - small[:, outside]))
        plain = depth >= 12.0
        if plain.sum() < 8:
            continue
        for k in range(1, reach + 1):
            far = far_of(k)
            if 0 <= far < w:
                back = np.abs(small[plain, far] - small[plain, outside]) <= LINE_TOL * depth[plain]
                best = max(best, float(back.mean()))
    return best



# ---------------------------------------------------------------------------------------------------------------
# evidence 1: a line. `full` is the region at (nearly) full resolution, `small` its work-scale copy; both arranged
# so that the split runs along axis 1 (columns).

def _gutter_candidates(full: np.ndarray, lo: int, hi: int, px: float) -> list[dict]:
    """full: (rows sampled, columns) uint8. Bands of uniform columns; px = original px per full-array column."""
    length = full.shape[1]
    a = full.astype(np.int16)
    med = np.median(a, axis=0)
    frac = (np.abs(a - med) <= GUT_TOL).mean(axis=0)
    uni = frac >= GUT_FRAC
    out: list[dict] = []
    for s, e in _runs(uni):
        jumps = np.flatnonzero(np.abs(np.diff(med[s:e])) > GUT_SAME) + s + 1 if e - s > 1 else np.array([], int)
        cuts = [s, *jumps.tolist(), e]
        for u, v in zip(cuts[:-1], cuts[1:]):
            if np.ptp(med[u:v]) > GUT_SAME:
                continue
            w = (v - u) * px
            if w < GUT_MIN_PX or w > GUT_MAX_PX or u == 0 or v == length or not lo <= (u + v) / 2 <= hi:
                continue
            band = float(np.median(med[u:v]))  # grow over the same grey, looser (JPEG ringing at the band's edges)
            for _ in range(int(3 / px) + 3):
                if u > 1 and (np.abs(a[:, u - 1] - band) <= 3 * GUT_TOL).mean() >= 0.9:
                    u -= 1
                else:
                    break
            for _ in range(int(3 / px) + 3):
                if v < length - 1 and (np.abs(a[:, v] - band) <= 3 * GUT_TOL).mean() >= 0.9:
                    v += 1
                else:
                    break
            if (~uni[:u]).mean() >= GUT_CONTENT and (~uni[v:]).mean() >= GUT_CONTENT:
                out.append({"kind": "gutter", "u": u, "v": v, "grey": band, "score": 2.0 + float(frac[u:v].mean())})
    return out


def _seam_candidates(small: np.ndarray, lo: int, hi: int) -> list[dict]:
    """small: (rows, columns) float32. A step through column c, measured over three columns |g[c+1] - g[c-1]| (a seam
    that falls inside a block of the downscale is spread over two columns; a crisp one gives the same step at the two
    columns beside it, so the adjacent columns are not compared), that is the largest of the columns 2 and 3 away on
    each side; lo..hi: the range of c."""
    h, w = small.shape
    if w < 24 or h < 16:
        return []
    d = np.abs(small[:, 2:] - small[:, :-2])  # column i here = the step through column i+1
    n = d.shape[1]
    k = SEAM_LOCAL
    pad = np.pad(d, ((0, 0), (k + 1, k + 1)), mode="edge")
    nb = np.max([pad[:, i:i + n] for i in range(2 * k + 3) if abs(i - (k + 1)) >= 2], axis=0)
    frac = ((d >= nb) & (d >= SEAM_STEP_MIN)).mean(axis=0)
    mean = d.mean(axis=0)
    cs = np.concatenate(([0.0], np.cumsum(mean)))
    mean1 = np.abs(np.diff(small, axis=1)).mean(axis=0)
    ring = 12
    out = []
    for j in range(max(1, lo - 1), min(n - 1, hi)):
        if frac[j] < SEAM_FRAC:
            continue
        l0, l1, r0, r1 = max(0, j - ring), max(0, j - 3), min(n, j + 4), min(n, j + ring + 1)
        cnt = (l1 - l0) + (r1 - r0)
        if cnt <= 0:
            continue
        ratio = mean[j] / ((cs[l1] - cs[l0] + cs[r1] - cs[r0]) / cnt + 1.0)
        if ratio >= SEAM_RATIO:
            out.append({"kind": "seam", "j": j + 1, "step": j + int(mean1[j + 1] > mean1[j]), "frac": float(frac[j]),
                        "ratio": float(ratio), "score": float(frac[j]) * min(float(ratio), 10.0) / 10.0})
    out.sort(key=lambda t: -t["score"])
    kept: list[dict] = []
    for t in out:
        if all(abs(t["j"] - o["j"]) > 3 for o in kept):
            kept.append(t)
        if len(kept) >= SEAM_CAND:
            break
    return kept


def _straight(full: np.ndarray, col: float, reach: int) -> tuple[float, int]:
    """How pixel-straight is the step near full-resolution column `col` (+- reach columns)? full: (rows sampled, L)
    uint8. The best column is the one with the largest mean step; of the rows where the step within 3 columns of it is
    plain (>= STRAIGHT_PLAIN grey levels), the share whose strongest step lies within 1 column of it. A seam pasted
    between two photos is dead straight (0.9 and over); a horizon, a roof line or a floor edge wanders (under 0.75).
    Returns (share, the best column)."""
    length = full.shape[1]
    lo, hi = max(3, int(col) - reach - 3), min(length - 4, int(col) + reach + 4)
    if hi <= lo:
        return 0.0, int(col)
    d = np.abs(np.diff(full.astype(np.int16), axis=1))
    best = lo + int(np.argmax(d[:, lo:hi].mean(axis=0)))
    w = d[:, best - 3:best + 4]
    plain = w.max(axis=1) >= STRAIGHT_PLAIN
    if plain.sum() < 8:
        return 0.0, best
    return float((np.abs(np.argmax(w[plain], axis=1) - 3) <= 1).mean()), best


def _split_axis(full: np.ndarray, small: np.ndarray, full_len: int, side: int, debug: list | None = None,
                near: float | None = None):
    """Best split of a region along axis 1. full: (rows sampled, L) uint8, small: (h, w) float32, the same region at
    work scale; full_len: its length along the split in original px; side: the whole image's side along this axis;
    near: where the neighbouring panel of an aligned grid was cut (px of this region): a line within TWIN_PX of it
    needs only the TWIN_* proof. Returns ((cut_lo, cut_hi), candidate) in original px of the region (the band to
    drop; equal for a seam), or None."""
    length, ws = full.shape[1], small.shape[1]
    px, sp = full_len / length, full_len / ws
    min_px = max(MIN_SIDE_PX, MIN_SIDE_FRAC * side)
    lo_px, hi_px = max(min_px, WIN_LO * full_len), min(full_len - min_px, WIN_HI * full_len)
    if hi_px < lo_px:
        return None
    cands = _gutter_candidates(full, int(lo_px / px), int(hi_px / px), px)
    cands += _seam_candidates(small, int(lo_px / sp), int(hi_px / sp))
    cands.sort(key=lambda t: -t["score"])
    for t in cands:
        if t["kind"] == "gutter":
            a = int(np.floor(t["u"] / length * ws)) - MARGIN
            b = int(np.ceil(t["v"] / length * ws)) + MARGIN
            pure = t["grey"] <= PURE_BLACK or t["grey"] >= PURE_WHITE  # what a collage tool leaves; a pole or a gap never is
            cut, bar = (t["u"] * px, t["v"] * px), STRANGER_BAND if pure else STRANGER_BAND_GREY
        else:
            a, b = t["j"] - 1 - MARGIN, t["j"] + 1 + MARGIN   # t["j"]: the column the step runs through
            t["straight"], col = _straight(full, (t["j"] + 0.5) * sp / px, int(sp / px) + 2)
            cut, bar = ((col + 1) * px, (col + 1) * px), STRANGER_SEAM  # the boundary after the best full-res column
            t["line"] = _thin_line(small, t["step"], sp)
            if t["line"] >= LINE_BACK or t["straight"] < SEAM_STRAIGHT:
                t["why"] = "thin line" if t["line"] >= LINE_BACK else "wanders"
                if debug is not None:
                    debug.append(dict(t))
                continue
        if near is not None and abs((cut[0] + cut[1]) / 2 - near) <= max(TWIN_PX, TWIN_FRAC * side):
            bar = max(bar, TWIN_BAR)
            t["twin"] = True
        t.update(strangers(small, a, b))
        ok = t["d"] is not None and t["base"] >= BASE_MIN and t["d"] <= bar
        t["accepted"] = bool(ok and cut[0] >= min_px * 0.999 and full_len - cut[1] >= min_px * 0.999)
        if debug is not None:
            debug.append(dict(t))
        if t["accepted"]:
            return cut, t
    return None


def _region_arrays(G: np.ndarray, g: np.ndarray, W: int, H: int, box: tuple[float, float, float, float], axis: int):
    """Arrays of the region `box` (original px, x0 y0 x1 y1) arranged so a split runs along axis 1."""
    x0, y0, x1, y1 = box
    sx, sy = g.shape[1] / W, g.shape[0] / H
    gx0, gy0 = int(round(x0 * sx)), int(round(y0 * sy))
    small = g[gy0:max(int(round(y1 * sy)), gy0 + 1), gx0:max(int(round(x1 * sx)), gx0 + 1)]
    fx, fy = G.shape[1] / W, G.shape[0] / H
    reg = G[int(round(y0 * fy)):int(round(y1 * fy)), int(round(x0 * fx)):int(round(x1 * fx))]
    if axis == 0:   # a split along x: columns
        return reg[::max(1, reg.shape[0] // 400), :], small
    return np.ascontiguousarray(reg[:, ::max(1, reg.shape[1] // 400)].T), small.T


def _find(image, debug: list | None = None) -> list[Rect]:
    gi = _gray(image)
    W, H = gi.size
    if max(W, H) < 2 * MIN_SIDE_PX or min(W, H) < 32:
        return []
    G = np.asarray(gi)
    k = max(W, H) / WORK_SIDE
    sm = gi.resize((max(1, round(W / k)), max(1, round(H / k))), Image.Resampling.BOX) if k > 1 else gi
    g = np.asarray(sm, dtype=np.float32)

    def split(box, tag, hint=None):
        """(the two rects, axis, the cut's coordinate in the full image) or None. hint = (axis, coordinate): a line
        found in the neighbouring panel; one here at the same place (an aligned grid) needs less proof."""
        x0, y0, x1, y1 = box
        best = None
        for axis in (0, 1):
            if hint is not None and axis != hint[0]:
                continue
            ext = (x1 - x0) if axis == 0 else (y1 - y0)
            full, small = _region_arrays(G, g, W, H, box, axis)
            dbg = [] if debug is not None else None
            near = None if hint is None else hint[1] - (x0 if axis == 0 else y0)
            res = _split_axis(full, small, ext, W if axis == 0 else H, dbg, near)
            if debug is not None:
                debug.append({"tag": tag, "axis": axis, "cands": dbg, "hit": bool(res)})
            if res and (best is None or res[1]["score"] > best[1][1]["score"]):
                best = (axis, res)
        if best is None:
            return None
        axis, ((c0, c1), _) = best
        if axis == 0:
            return [(x0, y0, x0 + c0, y1), (x0 + c1, y0, x1, y1)], axis, x0 + (c0 + c1) / 2
        return [(x0, y0, x1, y0 + c0), (x0, y0 + c1, x1, y1)], axis, y0 + (c0 + c1) / 2

    top = split((0, 0, W, H), "top")
    if not top:
        return []
    first = top[0]
    subs = [split(p, "sub") for p in first]
    if sum(s is not None for s in subs) == 1:  # one half holds a line: look for its twin in the other (a 2x2 grid)
        i = 0 if subs[0] is None else 1
        found = subs[1 - i]
        subs[i] = split(first[i], "twin", hint=(found[1], found[2]))
    panels: list[tuple[float, float, float, float]] = []
    for p, s in zip(first, subs):
        panels.extend(s[0] if s else [p])
    return [(r[0] / W, r[1] / H, r[2] / W, r[3] / H) for r in _reading_order(panels[:MAX_PANELS])]


def _reading_order(rects: list) -> list:
    """Rows first (rects that overlap vertically by half the smaller one share a row), each row left to right."""
    rows: list[list] = []
    for r in sorted(rects, key=lambda t: (t[1], t[0])):
        for row in rows:
            if any(min(r[3], q[3]) - max(r[1], q[1]) > 0.5 * min(r[3] - r[1], q[3] - q[1]) for q in row):
                row.append(r)
                break
        else:
            rows.append([r])
    return [r for row in rows for r in sorted(row, key=lambda t: t[0])]


def find_panels(image: bytes | Image.Image) -> list[Rect]:
    """The photos inside a composite image: normalised (x0, y0, x1, y1), gutters trimmed, ordered left-to-right then
    top-to-bottom, 2 to 4 of them; [] for a single photo (or anything unclear)."""
    try:
        return _find(image)
    except Exception:
        return []
