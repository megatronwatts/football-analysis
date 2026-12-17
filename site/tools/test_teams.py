"""Checks for the scoreboard team-name reader (team_ocr.py). Run from the repo root:  python site/tools/test_teams.py

Needs only numpy + opencv. The crop test uses input_videos/reference/sb_full when it is on disk and is skipped otherwise.
"""
import glob
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import team_ocr as T  # noqa: E402


def rd(h, a, hs=0.99, as_=0.99):
    return {"visible": True, "home": {"code": h, "name": h, "score": hs}, "away": {"code": a, "name": a, "score": as_}}


def test_tracker():
    t = T.TeamTracker()
    for r in [rd("PSG", "MCI")] * 3:
        t.update(r)
    assert (t.state()["home"]["code"], t.state()["away"]["code"]) == ("PSG", "MCI")
    for r in [rd("PSV", "MCI")] * 2 + [rd(None, "MCI", 0.3)] * 4 + [rd("PSG", "MAI", 0.99, 0.62)] * 3:
        t.update(r)
    assert t.state()["home"]["code"] == "PSG" and t.state()["away"]["code"] == "MCI", "noise flipped a locked name"
    for r in [rd("ARS", "CHE")] * 7:
        t.update(r)
    assert t.state()["home"]["code"] == "PSG", "switched before the required run of agreeing reads"
    t.update(rd("ARS", "CHE"))
    assert t.state()["home"]["code"] == "ARS" and t.state()["away"]["code"] == "CHE"
    print("tracker ok")


def test_crops():
    files = sorted(glob.glob("input_videos/reference/sb_full/*.jpg"))[::8]
    if not files:
        print("crop test skipped (no input_videos/reference/sb_full)")
        return
    r = T.TeamReader()
    seen = 0
    for fn in files:
        im = cv2.imread(fn)
        f = np.zeros((720, 1280, 3), np.uint8)
        f[:im.shape[0], :im.shape[1]] = im
        out = r.read(f)
        if not out["visible"]:
            continue
        seen += 1
        for side, want in (("home", "PSG"), ("away", "MCI")):
            assert out[side]["code"] in (want, None), f"{os.path.basename(fn)} {side}: read {out[side]['code']}, want {want}"
    assert seen > 20
    print(f"crops ok ({seen} scoreboards, no wrong names)")


if __name__ == "__main__":
    test_tracker()
    test_crops()
