"""Read player and ball positions from the in-game minimap.

Circles are the home team, triangles the away team, the yellow cross is the ball.
Positions are normalised to the pitch rectangle: x in [0, 1] left to right, y in [0, 1] top to bottom.
"""
import os

import cv2
import numpy as np

from screen_config import FRAME_SIZE, MINIMAP, PITCH_LENGTH_M, PITCH_WIDTH_M, crop

HOME_H_MIN = 70  # circle centres are slightly bluer than the pitch
HOME_V_MAX = 82  # ... and darker (pitch ~85, centres ~65-76); tuned by a threshold sweep
MARGIN = 8  # px around the pitch rectangle
SCALE = 2  # upscale factor for detection; markers are only ~7 px wide natively (14 px at 2x)


def _centroids(mask, min_area, max_area):
    n, _, stats, cen = cv2.connectedComponentsWithStats(mask)
    return [(cen[i], stats[i, cv2.CC_STAT_AREA]) for i in range(1, n)
            if min_area <= stats[i, cv2.CC_STAT_AREA] <= max_area]


OUTLINE_MIN = 48  # real minimaps score 56+, replays/cutscenes at most ~40


def outline_score(frame):
    """How strongly the minimap's border and halfway line stand out (grass or crowds cannot fake this)."""
    x1, y1, x2, y2 = MINIMAP
    v = cv2.cvtColor(frame[y1 - 3:y2 + 3, x1 - 3:x2 + 3], cv2.COLOR_BGR2HSV)[..., 2].astype(float)
    ox, oy = 3, 3  # offset of the pitch rectangle inside this crop
    w, h = x2 - x1, y2 - y1

    def row(y):
        return v[oy + y - 1:oy + y + 2, ox + 5:ox + w - 5].max(axis=0).mean()

    def col(x):
        return v[oy + 5:oy + h - 5, ox + x - 1:ox + x + 2].max(axis=1).mean()

    edge = np.mean([row(0), row(h), col(0), col(w), col(w // 2)])
    inner = np.mean([v[oy + 10:oy + 12, ox + 10:ox + w - 10].mean(), v[oy + h - 12:oy + h - 10, ox + 10:ox + w - 10].mean()])
    return float(edge - inner)


def _best(blobs, limit=11, min_gap=12):
    """Largest blobs first, drop near-duplicates (same marker caught twice) and cap at one team's size."""
    kept = []
    for c, area in sorted(blobs, key=lambda b: -b[1]):
        if all(np.hypot(*(c - k)) >= min_gap for k in kept):
            kept.append(c)
        if len(kept) == limit:
            break
    return kept


MATCH_SCALE = SCALE
_TEMPLATES = None
_BACKGROUND = None
MATCH_MIN = {"home": 0.55, "away": 0.55}   # normalised correlation needed for a marker
MIN_CONTRAST = 9.0                          # grey levels of marker-vs-empty-pitch difference needed
# The minimap is see-through: game players, pitch lines and wipes behind it show up as big blobs in
# (frame - empty pitch). Markers are drawn on top and stay crisp, so inside such blobs a much closer match
# is required instead of dropping the area.
OCCLUDER_DIFF = 22                          # grey-level difference from the empty pitch
OCCLUDER_SIZE = 40                          # native px: blobs at least this wide/tall are not marker clusters
OCCLUDER_AREA = 350
MATCH_MIN_OCCLUDED = 0.78
PEAK_GAP = 3.5                              # native px: two markers closer than this are one


def _templates():
    """Ring (home) and filled triangle (away) templates, averaged from real markers at 4x scale."""
    global _TEMPLATES
    if _TEMPLATES is None:
        d = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "minimap_markers.npz"))
        k = MATCH_SCALE / 4.0
        _TEMPLATES = {}
        for team in ("home", "away"):
            t = d[team].astype(np.float32)
            if k != 1:
                t = cv2.resize(t, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            c = t.shape[0] // 2
            r = int(round(5 * MATCH_SCALE))           # 5 native px half-size: marker + a ring of grass
            _TEMPLATES[team] = t[c - r:c + r + 1, c - r:c + r + 1]
    return _TEMPLATES


def _background():
    """Empty minimap (pitch + lines, no markers): per-pixel median of many live frames, MARGIN included."""
    global _BACKGROUND
    if _BACKGROUND is None:
        bg = cv2.imread(os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "minimap_background.png"))
        _BACKGROUND = None if bg is None else cv2.resize(cv2.cvtColor(bg, cv2.COLOR_BGR2GRAY).astype(np.float32),
                                                          None, fx=MATCH_SCALE, fy=MATCH_SCALE, interpolation=cv2.INTER_CUBIC)
    return _BACKGROUND


def _occluder_mask(diff_native):
    """Native-resolution mask of big see-through blobs (not marker-sized)."""
    m = (np.abs(diff_native) > OCCLUDER_DIFF).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    big = [k for k in range(1, n) if max(st[k, 2], st[k, 3]) >= OCCLUDER_SIZE or st[k, 4] >= OCCLUDER_AREA]
    if not big:
        return None
    mask = np.isin(lab, big).astype(np.uint8)
    return cv2.dilate(mask, np.ones((5, 5), np.uint8))


def _match_markers(gray, ignore=None):
    """Template-match both marker shapes on (frame - empty pitch), so pitch lines cannot look like markers.
    ignore: mask of pixels to blank (the yellow ball cross, which otherwise looks like a light triangle).
    gray is the minimap (with MARGIN) at MATCH_SCALE. Returns (home, away, occluded fraction); centres in
    MATCH_SCALE px."""
    t = _templates()
    g = gray.astype(np.float32)
    bg = _background()
    occ = None
    if bg is not None and bg.shape == g.shape:
        g = g - bg
        small = cv2.resize(g, None, fx=1 / MATCH_SCALE, fy=1 / MATCH_SCALE, interpolation=cv2.INTER_AREA)
        occ = _occluder_mask(small)
    if ignore is not None:
        g[ignore > 0] = 0.0 if bg is not None and bg.shape == g.shape else float(np.median(g))
    maps = {k: cv2.matchTemplate(g, v, cv2.TM_CCOEFF_NORMED) for k, v in t.items()}
    off = t["home"].shape[0] // 2
    # contrast of each template-sized window: flat grass (or a faint ghost) has none
    size = t["home"].shape[0]
    mean = cv2.boxFilter(g, -1, (size, size), normalize=True)
    sq = cv2.boxFilter(g * g, -1, (size, size), normalize=True)
    std = np.sqrt(np.maximum(sq - mean * mean, 0))[off:off + maps["home"].shape[0], off:off + maps["home"].shape[1]]
    gap = int(round(PEAK_GAP * MATCH_SCALE))
    kernel = np.ones((2 * gap + 1, 2 * gap + 1), np.uint8)       # square window: fast, exact NMS below
    cands = []
    for team, m in maps.items():
        other = maps["away" if team == "home" else "home"]
        need = np.full(m.shape, MATCH_MIN[team], np.float32)
        if occ is not None:
            big = cv2.resize(occ, (g.shape[1], g.shape[0]), interpolation=cv2.INTER_NEAREST)
            need[big[off:off + m.shape[0], off:off + m.shape[1]] > 0] = MATCH_MIN_OCCLUDED
        peak = (m == cv2.dilate(m, kernel)) & (m >= need) & (m > other) & (std >= MIN_CONTRAST)
        for y, x in zip(*np.nonzero(peak)):
            cands.append((float(m[y, x]), team, x + off, y + off))
    # strongest first; a weaker candidate too close to a kept one (either team) is the same marker
    cands.sort(reverse=True)
    kept = {"home": [], "away": []}
    taken = []
    for s, team, x, y in cands:
        if all((x - a) ** 2 + (y - b) ** 2 >= gap ** 2 for a, b in taken) and len(kept[team]) < 11:
            kept[team].append(np.array([x, y], np.float32))
            taken.append((x, y))
    return kept["home"], kept["away"], (float(occ.mean()) if occ is not None else 0.0)


def read_minimap(frame):
    """Return {"visible", "home", "away", "ball"}; home/away are lists of (x, y), ball is (x, y) or None."""
    empty = {"visible": False, "home": [], "away": [], "ball": None}
    if frame.shape[:2] != (FRAME_SIZE[1], FRAME_SIZE[0]):
        frame = cv2.resize(frame, FRAME_SIZE)
    if outline_score(frame) < OUTLINE_MIN:
        return empty
    mx1, my1, mx2, my2 = MINIMAP
    # extra margin so a ball sitting on or just past the touchline is still seen
    img = frame[my1 - MARGIN:my2 + MARGIN, mx1 - MARGIN:mx2 + MARGIN]
    if img.size == 0:
        return empty
    big = cv2.resize(img, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)
    h, w = big.shape[:2]
    pad = MARGIN * SCALE
    pw, ph = w - 2 * pad, h - 2 * pad
    hsv = cv2.cvtColor(big, cv2.COLOR_BGR2HSV)

    # the minimap is a dark green pitch; anything else (close-ups, replays) means it is hidden
    inner = hsv[pad:pad + ph, pad:pad + pw]
    green = (inner[..., 0] > 40) & (inner[..., 0] < 85) & (inner[..., 1] > 40)
    if green.mean() < 0.6:
        return empty

    # ball = yellow cross
    yellow = ((hsv[..., 0] > 15) & (hsv[..., 0] < 35) & (hsv[..., 1] > 120) & (hsv[..., 2] > 150)).astype(np.uint8) * 255
    k2 = (SCALE / 5.0) ** 2                                    # areas were tuned at 5x
    balls = _centroids(yellow, max(3, int(20 * k2)), int(800 * k2))
    ball = max(balls, key=lambda t: t[1])[0] if balls else None

    cross = cv2.dilate(yellow, np.ones((2 * SCALE + 1, 2 * SCALE + 1), np.uint8)) if balls else None
    home, away, occluded = _match_markers(cv2.cvtColor(big, cv2.COLOR_BGR2GRAY), cross)

    def norm(p):
        return ((float(p[0]) - pad) / pw, (float(p[1]) - pad) / ph)

    def on_pitch(p, tol=0.03):
        return -tol <= p[0] <= 1 + tol and -tol <= p[1] <= 1 + tol

    # players are always on the pitch; the grass behind the minimap margin can look like a marker
    return {"visible": True, "home": [q for q in map(norm, home) if on_pitch(q)],
            "away": [q for q in map(norm, away) if on_pitch(q)],
            "ball": norm(ball) if ball is not None else None, "occluded": round(occluded, 3)}


def to_meters(p):
    """Normalised minimap point -> pitch metres (x along length, y along width)."""
    return p[0] * PITCH_LENGTH_M, p[1] * PITCH_WIDTH_M


def draw_debug(frame, result):
    """Overlay detections on a copy of the full frame, for checking by eye."""
    x1, y1, x2, y2 = MINIMAP
    out = frame.copy()
    for key, color in (("home", (0, 0, 255)), ("away", (255, 128, 0))):
        for px, py in result[key]:
            cv2.circle(out, (int(x1 + px * (x2 - x1)), int(y1 + py * (y2 - y1))), 5, color, 1)
    if result["ball"]:
        bx, by = result["ball"]
        cv2.circle(out, (int(x1 + bx * (x2 - x1)), int(y1 + by * (y2 - y1))), 6, (0, 255, 255), 1)
    return out
