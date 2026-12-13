"""Replay a recorded match through the OCR + minimap match tracker (what the GPU worker does live).

    python sim_match.py videoplayback.mp4            # decode at --hz, cache signals, print events
    python sim_match.py videoplayback.mp4 --cached   # re-run the tracker on the cached signals only

Writes output_videos/sim_signals.jsonl (per-sample minimap/OCR) and output_videos/sim_events.json.
"""
import argparse
import json
import os
import time

import cv2

from match_clock import MatchTracker
from minimap import read_minimap
from scoreboard_ocr import ScoreboardReader

SIGNALS = "output_videos/sim_signals.jsonl"


def collect(video, hz):
    cap = cv2.VideoCapture(video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    step = max(1, int(round(fps / hz)))
    reader = ScoreboardReader()
    n, t0 = 0, time.time()
    with open(SIGNALS, "w") as f:
        while True:
            ok = cap.grab()
            if not ok:
                break
            if n % step == 0:
                ok, frame = cap.retrieve()
                if not ok:
                    break
                tt = time.perf_counter()
                r = reader.read(frame)
                ocr_ms = (time.perf_counter() - tt) * 1000
                hud = bool(read_minimap(frame)["visible"])
                f.write(json.dumps({"t": round(n / fps, 2), "hud": hud, "r": r, "ocr_ms": round(ocr_ms, 2)}) + "\n")
            n += 1
            if n % (int(fps) * 300) == 0:
                print(f"  {n / fps / 60:.0f} min decoded ({time.time() - t0:.0f}s)", flush=True)


def replay():
    tracker = MatchTracker()
    events, phases, prev = [], [], None
    ms = []
    for line in open(SIGNALS):
        s = json.loads(line)
        ms.append(s.get("ocr_ms", 0))
        for e in tracker.update(s["t"], s["hud"], s["r"]):
            events.append(e)
            print(f"{s['t'] / 60:6.2f} min  {json.dumps(e)}")
        if tracker.phase != prev:
            phases.append((s["t"], tracker.phase))
            prev = tracker.phase
    ms.sort()
    print(f"OCR time per frame: median {ms[len(ms) // 2]:.2f} ms, p99 {ms[int(len(ms) * 0.99)]:.2f} ms")
    with open("output_videos/sim_events.json", "w") as f:
        json.dump({"events": events, "phases": phases, "final": tracker.snapshot()}, f, indent=1)
    print("final:", tracker.snapshot())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--hz", type=float, default=2.0)
    ap.add_argument("--cached", action="store_true")
    a = ap.parse_args()
    os.makedirs("output_videos", exist_ok=True)
    if not a.cached:
        collect(a.video, a.hz)
    replay()
