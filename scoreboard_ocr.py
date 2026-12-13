"""Read the in-game scoreboard ("17:25 PSG 2 | 0 MCI") without any AI model.

The HUD font is fixed, so each digit is cut out of the frame (threshold + connected components)
and matched against small digit templates stored in models/digit_templates.npz.

    from scoreboard_ocr import ScoreboardReader
    reader = ScoreboardReader()
    reading = reader.read(frame)   # full 1280x720 BGR frame
    # {"visible": True, "clock": "17:25", "home_score": 2, "away_score": 0, "conf": 0.93}

Build or refresh the templates with  python ocr_tools.py  (see that file).
"""
import os

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "models", "digit_templates.npz")

# Regions in a 1280x720 frame (x1, y1, x2, y2). Scaled for other frame sizes.
BASE = (1280, 720)
CLOCK_BOX = (91, 36, 172, 64)      # dark digits on the white panel (room for "120:00")
HOME_BOX = (232, 36, 270, 64)      # white digits on blue, left of the divider
AWAY_BOX = (271, 36, 309, 64)      # white digits on blue, right of the divider
WHITE_PANEL = (62, 38, 95, 60)     # white area holding the competition logo
BLUE_PANEL = (180, 38, 225, 60)    # blue area behind the home team name
# Added-time bar under the scoreboard ("+3 | 2:46"), shown while the main clock is frozen at 45:00/90:00/...
ADDED_PLUS_BOX = (66, 64, 101, 90)   # "+3": white on blue (the '+' is too short to count as a glyph)
ADDED_TIME_BOX = (103, 64, 162, 90)  # "2:46": dark on white, time played into added time
ADDED_WHITE = (106, 66, 156, 70)     # white strip above the added-time digits
ADDED_BLUE = (69, 66, 98, 70)        # blue strip above the "+3"

GLYPH_W, GLYPH_H = 18, 26


def _scale(box, shape):
    sx, sy = shape[1] / BASE[0], shape[0] / BASE[1]
    x1, y1, x2, y2 = box
    return int(round(x1 * sx)), int(round(y1 * sy)), int(round(x2 * sx)), int(round(y2 * sy))


def _crop(frame, box):
    x1, y1, x2, y2 = _scale(box, frame.shape)
    return frame[y1:y2, x1:x2]


def _resize_base(frame):
    """Work in 1280x720 coordinates whatever the capture size."""
    if frame.shape[1] != BASE[0] or frame.shape[0] != BASE[1]:
        frame = cv2.resize(frame, BASE, interpolation=cv2.INTER_AREA)
    return frame


def _panels_ok(frame, white_box, blue_box):
    """A bright grey-neutral panel and a saturated blue panel at the expected places."""
    w = _crop(frame, white_box).reshape(-1, 3).astype(np.float32)
    b = _crop(frame, blue_box).reshape(-1, 3).astype(np.float32)
    # thresholds leave room for dark / limited-range (16-235) capture cards
    wmin = np.median(w.min(1))
    w_ok = wmin > 120 and np.median(w.max(1) - w.min(1)) < 40
    bb, bg, br = np.median(b[:, 0]), np.median(b[:, 1]), np.median(b[:, 2])
    b_ok = bb > 55 and bb > br + 28 and bb > bg + 12
    return bool(w_ok and b_ok)


def hud_visible(frame):
    """Scoreboard fully on screen (not mid slide/fade animation)."""
    return _panels_ok(frame, WHITE_PANEL, BLUE_PANEL)


def added_visible(frame):
    return _panels_ok(frame, ADDED_WHITE, ADDED_BLUE)


def ink(region, dark_text):
    """Ink intensity (high = text). Clock: dark text on white. Score: white text on blue (low R/G)."""
    if dark_text:
        return 255 - cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
    return region.min(axis=2)


def text_mask(region, dark_text):
    """Binary mask (255 = ink) of a small HUD region."""
    g = ink(region, dark_text)
    g = cv2.GaussianBlur(g, (3, 3), 0) if min(g.shape) > 6 else g
    _, m = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # Otsu on a region with no text picks noise; require real contrast
    if g.max() - g.min() < 60:
        return np.zeros_like(m)
    return m


def glyphs(mask, min_h_frac=0.45, right_open=False):
    """Split a mask into character boxes, left to right. Returns [(x, y, w, h), ...].
    Two digits that touch (e.g. "44") come out as one wide blob; it is cut at its thinnest column."""
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    H, W = mask.shape
    boxes = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        touches_edge = y == 0 or y + h >= H or x == 0 or (x + w >= W and not (right_open and w >= 0.45 * h))
        if h < H * min_h_frac or area < 12 or touches_edge:
            continue
        pieces = max(1, int(round(w / (0.72 * h))))
        if pieces == 1:
            boxes.append((int(x), int(y), int(w), int(h)))
            continue
        cols = (mask[y:y + h, x:x + w] > 0).sum(0)
        cuts, start = [], 0
        for k in range(1, pieces):
            c = int(round(w * k / pieces))
            lo, hi = max(c - 3, start + 2), min(c + 4, w - 2)
            cuts.append(lo + int(np.argmin(cols[lo:hi])) if hi > lo else c)
            start = cuts[-1]
        edges = [0] + cuts + [w]
        for a, b in zip(edges[:-1], edges[1:]):
            sub = mask[y:y + h, x + a:x + b]
            rows = np.where(sub.any(1))[0]
            if len(rows) and b - a >= 2:
                boxes.append((int(x + a), int(y + rows[0]), int(b - a), int(rows[-1] - rows[0] + 1)))
    boxes.sort()
    # merge pieces that overlap horizontally (broken strokes)
    merged = []
    for b in boxes:
        if merged and b[0] < merged[-1][0] + merged[-1][2] - 1:
            x, y, w, h = merged[-1]
            x2, y2 = max(x + w, b[0] + b[2]), max(y + h, b[1] + b[3])
            x, y = min(x, b[0]), min(y, b[1])
            merged[-1] = (x, y, x2 - x, y2 - y)
        else:
            merged.append(b)
    return merged


def normalize(inkmap, box):
    """Cut one glyph (greyscale ink, 1 px margin) and put it on a fixed canvas keeping its aspect ratio."""
    x, y, w, h = box
    H, W = inkmap.shape
    x1, y1, x2, y2 = max(x - 1, 0), max(y - 1, 0), min(x + w + 1, W), min(y + h + 1, H)
    g = inkmap[y1:y2, x1:x2].astype(np.float32)
    lo, hi = np.percentile(g, 5), g.max()
    g = np.clip((g - lo) / max(hi - lo, 1.0), 0, 1)
    gh, gw = g.shape
    nw = max(1, min(GLYPH_W, int(round(gw * GLYPH_H / gh))))
    g = cv2.resize(g, (nw, GLYPH_H), interpolation=cv2.INTER_AREA)
    out = np.zeros((GLYPH_H, GLYPH_W), np.float32)
    off = (GLYPH_W - nw) // 2
    out[:, off:off + nw] = g
    return out


def panel_right_edge(region):
    """x (within the clock box) where the white clock panel ends; its dark edge can touch the last digit."""
    band = cv2.cvtColor(region[3:6], cv2.COLOR_BGR2GRAY).min(0)    # strip above the digits
    bright = np.where(band > 150)[0]
    return int(bright.max()) + 1 if len(bright) else region.shape[1]


def cut(frame, box, dark_text):
    """All normalized glyphs in one HUD box, left to right."""
    region = _crop(frame, box)
    m = text_mask(region, dark_text)
    if dark_text:                         # stop at the white panel's edge, which can touch the last digit
        e = panel_right_edge(region)
        region, m = region[:, :e], m[:, :e]
    inkmap = ink(region, dark_text)
    return [normalize(inkmap, b) for b in glyphs(m, right_open=dark_text)]


class ScoreboardReader:
    def __init__(self, templates=TEMPLATES):
        self.sets = {}                         # kind ("c" clock / "s" score) -> (labels, unit vectors)
        if os.path.exists(templates):
            d = np.load(templates)
            for kind in ("c", "s"):
                sel = d["kinds"] == kind
                labels = [str(x) for x in d["labels"][sel]]
                v = d["glyphs"][sel].reshape(len(labels), -1).astype(np.float32)
                v -= v.mean(1, keepdims=True)
                self.sets[kind] = (labels, v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-6))

    def classify(self, glyph, kind):
        """Best template label and its correlation (-1..1)."""
        labels, vecs = self.sets[kind]
        v = glyph.reshape(-1) - glyph.mean()
        v = v / (np.linalg.norm(v) + 1e-6)
        sims = vecs @ v
        i = int(sims.argmax())
        return labels[i], float(sims[i])

    def _read_digits(self, frame, box, dark_text):
        kind = "c" if dark_text else "s"
        out, confs = "", []
        for g in cut(frame, box, dark_text):
            lab, c = self.classify(g, kind)
            out += lab
            confs.append(c)
        return out, confs

    def read(self, frame):
        frame = _resize_base(frame)
        if len(self.sets) < 2 or not hud_visible(frame):
            return {"visible": False}
        clock_s, c1 = self._read_digits(frame, CLOCK_BOX, True)
        home_s, c2 = self._read_digits(frame, HOME_BOX, False)
        away_s, c3 = self._read_digits(frame, AWAY_BOX, False)
        confs = c1 + c2 + c3
        home = int(home_s) if home_s.isdigit() and len(home_s) <= 2 else None
        away = int(away_s) if away_s.isdigit() and len(away_s) <= 2 else None
        out = {"visible": True, "clock": parse_clock(clock_s, (4, 5)), "home_score": home, "away_score": away,
               "added": None, "added_clock": None}
        if added_visible(frame):
            plus_s, c4 = self._read_digits(frame, ADDED_PLUS_BOX, False)
            atime_s, c5 = self._read_digits(frame, ADDED_TIME_BOX, True)
            out["added"] = int(plus_s) if plus_s.isdigit() and len(plus_s) <= 2 else None
            out["added_clock"] = parse_clock(atime_s, (3, 4))
            confs += c4 + c5
        out["conf"] = round(min(confs), 3) if confs else 0.0
        return out


def parse_clock(digits, lengths):
    """'1725' -> '17:25'; None unless the digit count fits and the seconds are valid."""
    if not digits.isdigit() or len(digits) not in lengths or int(digits[-2:]) >= 60:
        return None
    return f"{int(digits[:-2]):02d}:{digits[-2:]}"


def clock_seconds(clock):
    if not clock:
        return None
    m, s = clock.split(":")
    return int(m) * 60 + int(s)
