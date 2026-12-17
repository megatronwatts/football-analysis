"""Read the two team codes on the scoreboard ("PSG 1 | 0 MCI") with the same crop and glyph cutting as the score digits.

No AI model, nothing heavy: scoreboard_ocr.cut() cuts every white letter out of the name panel (the same
connected-component logic that already reads the score), each letter is matched against small templates, and the
letters are then snapped to the closest code in teams.py.

    from team_ocr import TeamReader, TeamTracker
    reader, tracker = TeamReader(), TeamTracker()
    reading = reader.read(frame)             # full frame, any size; {"visible": True, "home": {...}, "away": {...}}
    tracker.update(reading)                  # smooths across frames so one bad read never flips a name
    tracker.state()                          # {"home": {"code": "PSG", "name": "Paris Saint-Germain", ...}, "away": {...}}

Letter templates (models/letter_templates.npz) come from two places:
  * "r" real glyphs cut from the game's own HUD, learned from footage where the two codes are known
        python team_ocr.py enroll VIDEO_OR_FOLDER HOME AWAY     (e.g. ... live.mp4 PSG MCI; run once per new team)
  * "s" synthetic glyphs rendered from a plain sans font, so a team never seen before can still be matched
        python team_ocr.py synth FOLDER_OF_PNGS                 (one white-on-black PNG per letter, named A.png ...)
Real letters always win; a synthetic letter gets a small bonus so codes made of unseen letters are not
out-voted by codes made of known ones (the bonus is measured on the letters that have both kinds).
"""
import glob
import os
import sys
from collections import Counter, deque

import cv2
import numpy as np

import scoreboard_ocr as so
from teams import TEAMS

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "models", "letter_templates.npz")

# Team-name panels in the 1280x720 frame (x1, y1, x2, y2). Same y band as the score digits, so the existing
# crop logic (hud_visible gate, white-on-blue ink, edge-touching blobs dropped) applies unchanged.
HOME_NAME_BOX = (180, 38, 228, 62)    # left of the score, "PSG"
AWAY_NAME_BOX = (311, 38, 369, 62)    # right of the score, "MCI"

MIN_SCORE = 0.80       # a team code must reach this mean letter correlation to be accepted outright
FUZZY_MIN = 0.60       # ...or this, if it also beats the runner-up by FUZZY_MARGIN (codes made of letters we only
FUZZY_MARGIN = 0.03    # know from the synthetic font score lower, but the right one still stands clear of the rest)
RAW_MIN = 0.93         # every letter this close to a real template: trust the letters even if the code is not in teams.py


BLUR = 1.2      # letters of other fonts only line up after a light blur; measured 9/24 -> 20/24 on unseen-font letters


def _unit(g):
    v = cv2.GaussianBlur(g.astype(np.float32), (0, 0), BLUR).reshape(-1)
    v = v - v.mean()
    return v / (np.linalg.norm(v) + 1e-6)


class Bank:
    """Letter templates: label -> unit vectors, real and synthetic kept apart."""

    def __init__(self, path=TEMPLATES):
        self.real, self.synth, self.bonus = {}, {}, 0.07
        if os.path.exists(path):
            d = np.load(path)
            for g, lab, kind in zip(d["glyphs"], d["labels"], d["kinds"]):
                (self.real if kind == "r" else self.synth).setdefault(str(lab), []).append(_unit(g))
            if "bonus" in d.files:
                self.bonus = float(d["bonus"])
            for store in (self.real, self.synth):
                for k in store:
                    store[k] = np.array(store[k])

    def letters(self):
        return sorted(set(self.real) | set(self.synth))

    def sims(self, glyph):
        """Best correlation of one glyph against every letter: {label: score}. Synthetic scores get the bonus
        only for letters that have no real template."""
        v = _unit(glyph)
        out = {}
        for lab, vecs in self.synth.items():
            out[lab] = float((vecs @ v).max()) + self.bonus
        for lab, vecs in self.real.items():
            out[lab] = float((vecs @ v).max())
        return out

    def real_only(self, glyph):
        v = _unit(glyph)
        return {lab: float((vecs @ v).max()) for lab, vecs in self.real.items()}



class TeamReader:
    def __init__(self, templates=TEMPLATES, teams=None):
        self.bank = Bank(templates)
        self.teams = teams or TEAMS

    # ---- one name box -----------------------------------------------------------------------------------
    def _match(self, glyphs):
        """-> dict(code, name, score, margin, raw) for the letters cut from one name box (None code if no fit)."""
        n = len(glyphs)
        if n < 2 or n > 4 or not self.bank.letters():
            return {"code": None, "name": None, "score": 0.0, "margin": 0.0, "raw": ""}
        # 1) every letter matches a real (in-game font) template closely: the letters are known, trust them. The
        #    name comes from the list if that code is there, otherwise the code is reported without a full name.
        real = [self.bank.real_only(g) for g in glyphs]
        if all(r and max(r.values()) >= RAW_MIN for r in real):
            code = "".join(max(r, key=r.get) for r in real)
            return {"code": code, "name": self.teams.get(code), "score": round(float(np.mean([max(r.values()) for r in real])), 3),
                    "margin": 1.0, "raw": code}
        # 2) some letters were never seen in the game's font: score every code of the same length in the list,
        #    using synthetic letters where no real one exists, and take the clear winner
        per = [self.bank.sims(g) for g in glyphs]
        raw = "".join(max(p, key=p.get) for p in per)
        scored = []
        for code in self.teams:
            if len(code) != n:
                continue
            ls = [p.get(ch) for p, ch in zip(per, code)]
            if any(x is None for x in ls):
                continue
            scored.append((float(np.mean(ls)), code))
        scored.sort(reverse=True)
        best = scored[0] if scored else (0.0, None)
        margin = best[0] - (scored[1][0] if len(scored) > 1 else 0.0)
        if best[1] and (best[0] >= MIN_SCORE or (best[0] >= FUZZY_MIN and margin >= FUZZY_MARGIN)):
            return {"code": best[1], "name": self.teams[best[1]], "score": round(best[0], 3),
                    "margin": round(margin, 3), "raw": raw}
        return {"code": None, "name": None, "score": round(best[0], 3), "margin": 0.0, "raw": raw}

    def read(self, frame):
        frame = so._resize_base(frame)
        if not so.hud_visible(frame):                       # same gate as the score: scoreboard fully on screen
            return {"visible": False}
        return {"visible": True,
                "home": self._match(so.cut(frame, HOME_NAME_BOX, False)),
                "away": self._match(so.cut(frame, AWAY_NAME_BOX, False))}


class TeamTracker:
    """Smooths readings over time. A side locks to a code after `lock_after` agreeing confident reads, and only
    changes to a different code after `switch_after` consecutive confident reads of it, so a blurred frame or a
    goal-celebration overlay never flips the names."""

    def __init__(self, lock_after=3, switch_after=8, min_score=FUZZY_MIN):
        self.cfg = (lock_after, switch_after, min_score)
        self.side = {s: {"locked": None, "info": None, "cand": None, "run": 0, "recent": deque(maxlen=lock_after)}
                     for s in ("home", "away")}

    def update(self, reading):
        if not reading or not reading.get("visible"):
            return
        lock_after, switch_after, min_score = self.cfg
        for s in ("home", "away"):
            r, st = reading[s], self.side[s]
            code = r["code"] if r["code"] and r["score"] >= min_score else None
            if code is None:
                continue                                    # a bad read counts for nothing, for or against
            if st["locked"] is None:
                st["recent"].append(code)
                if len(st["recent"]) == lock_after and len(set(st["recent"])) == 1:
                    st["locked"], st["info"] = code, r
            elif code == st["locked"]:
                st["cand"], st["run"], st["info"] = None, 0, r
            else:
                st["run"] = st["run"] + 1 if st["cand"] == code else 1
                st["cand"] = code
                if st["run"] >= switch_after:
                    st["locked"], st["info"], st["cand"], st["run"] = code, r, None, 0

    def state(self):
        out = {}
        for s in ("home", "away"):
            st = self.side[s]
            info = st["info"] or {}
            out[s] = {"code": st["locked"], "name": (info.get("name") if st["locked"] else None),
                      "score": info.get("score"), "locked": st["locked"] is not None}
        return out


# ---- building / testing the templates ---------------------------------------------------------------------------

def _frames(src, every_s=2.0):
    """Frames of a video (one per `every_s`) or of a folder of crops/images, as 1280x720 BGR."""
    if os.path.isdir(src):
        for fn in sorted(glob.glob(os.path.join(src, "*.jpg")) + glob.glob(os.path.join(src, "*.png"))):
            im = cv2.imread(fn)
            if im is None:
                continue
            if im.shape[:2] != (720, 1280):                 # a top-left crop of the HUD, as in sb_full
                f = np.zeros((720, 1280, 3), np.uint8)
                f[:im.shape[0], :im.shape[1]] = im
                im = f
            yield im
        return
    cap = cv2.VideoCapture(src)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    step, i = max(1, int(round(fps * every_s))), 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if i % step == 0:
            ok, f = cap.retrieve()
            if ok:
                yield f
        i += 1


def _save(real, synth, bonus):
    glyphs, labels, kinds = [], [], []
    for kind, store in (("r", real), ("s", synth)):
        for lab, gl in store.items():
            for g in gl:
                glyphs.append(g); labels.append(lab); kinds.append(kind)
    os.makedirs(os.path.dirname(TEMPLATES), exist_ok=True)
    np.savez_compressed(TEMPLATES, glyphs=np.array(glyphs, np.float32), labels=np.array(labels), kinds=np.array(kinds),
                        bonus=np.float32(bonus))


def _load_raw():
    real, synth, bonus = {}, {}, 0.07
    if os.path.exists(TEMPLATES):
        d = np.load(TEMPLATES)
        for g, lab, kind in zip(d["glyphs"], d["labels"], d["kinds"]):
            (real if kind == "r" else synth).setdefault(str(lab), []).append(g)
        if "bonus" in d.files:
            bonus = float(d["bonus"])
    return real, synth, bonus


def enroll(src, home, away, every_s=2.0, keep=24):
    """Learn real letters from footage where the codes are known. Only frames whose glyph count matches the code
    length are used (a half-faded or blurred scoreboard is skipped), and at most `keep` spread-out examples per letter."""
    real, synth, bonus = _load_raw()
    got = {}
    used = 0
    for f in _frames(src, every_s):
        f = so._resize_base(f)
        if not so.hud_visible(f):
            continue
        h, a = so.cut(f, HOME_NAME_BOX, False), so.cut(f, AWAY_NAME_BOX, False)
        if len(h) != len(home) or len(a) != len(away):
            continue
        used += 1
        for ch, g in list(zip(home, h)) + list(zip(away, a)):
            got.setdefault(ch, []).append(g)
    for ch, gl in got.items():
        pick = np.unique(np.linspace(0, len(gl) - 1, min(len(gl), keep)).astype(int))
        old = real.get(ch, [])
        real[ch] = (old + [gl[i] for i in pick])[-keep * 2:]
    _save(real, synth, bonus)
    print(f"enrolled {home} / {away} from {used} frames; real letters now: {''.join(sorted(real))}")


def synth(folder):
    """Add synthetic letters from white-on-black PNGs named after the letter (A.png ... Z.png)."""
    real, synth_, _ = _load_raw()
    for fn in sorted(glob.glob(os.path.join(folder, "*.png"))):
        lab = os.path.splitext(os.path.basename(fn))[0].upper()
        if len(lab) != 1 or not lab.isalpha():
            continue
        im = cv2.imread(fn, cv2.IMREAD_GRAYSCALE)
        _, m = cv2.threshold(im, 100, 255, cv2.THRESH_BINARY)
        ys, xs = np.where(m > 0)
        if not len(ys):
            continue
        box = (int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1))
        synth_[lab] = [so.normalize(cv2.GaussianBlur(im, (0, 0), 1.5), box)]
    # measure the real-vs-synthetic gap on letters that have both, so the bonus is calibrated, not guessed
    gaps = []
    for lab in set(real) & set(synth_):
        sv = np.array([_unit(g) for g in synth_[lab]])
        for g in real[lab]:
            gaps.append(1.0 - float((sv @ _unit(g)).max()))
    bonus = float(np.clip(np.median(gaps), 0.0, 0.2)) if gaps else 0.07
    # real letters score ~0.97 against their own kind; a synthetic one scores (1 - gap), so lift it by ~gap/2
    bonus = round(bonus * 0.5, 3)
    _save(real, synth_, bonus)
    print(f"synthetic letters: {''.join(sorted(synth_))}; real: {''.join(sorted(real))}; synthetic bonus {bonus}")


def run(video, every_s=5.0, limit=None):
    """Read teams over a video and print what the tracker settled on."""
    reader, tracker = TeamReader(), TeamTracker()
    seen = {"home": Counter(), "away": Counter()}
    n = vis = 0
    for f in _frames(video, every_s):
        n += 1
        r = reader.read(f)
        if r["visible"]:
            vis += 1
            for s in ("home", "away"):
                seen[s][r[s]["code"] or "?"] += 1
        tracker.update(r)
        if limit and n >= limit:
            break
    print(f"{n} frames, scoreboard visible in {vis}")
    for s in ("home", "away"):
        print(f"  {s}: raw reads {dict(seen[s])}")
    print("  settled:", tracker.state())
    return tracker.state()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "enroll" and len(sys.argv) >= 5:
        enroll(sys.argv[2], sys.argv[3].upper(), sys.argv[4].upper())
    elif cmd == "synth" and len(sys.argv) >= 3:
        synth(sys.argv[2])
    elif cmd == "run" and len(sys.argv) >= 3:
        run(sys.argv[2])
    else:
        print(__doc__)
