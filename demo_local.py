"""Render a demo video of everything that does NOT need the GPU pod / image model:
YOLO player+ball tracking, minimap positions, possession, pressure, scoring likelihood, attack direction and
match phase (live play vs replay/cutscene).  Runs on CPU.

    python demo_local.py input_videos/reference/test_100s.mp4 --out output_videos/demo.mp4 --fps 6
"""
import argparse

import cv2
import numpy as np

from analytics import AttackDirection, possession, pressure, shot_likelihood, to_m
from minimap import read_minimap
from phase import PhaseTracker
from screen_config import PITCH_LENGTH_M, PITCH_WIDTH_M
from trackers import Tracker

RADAR_W, RADAR_H = 420, 272
HOME, AWAY, BALL = (60, 60, 230), (230, 160, 40), (0, 255, 255)   # BGR


def radar(result, team, carrier):
    img = np.full((RADAR_H, RADAR_W, 3), (46, 110, 52), np.uint8)
    m = 14
    pw, ph = RADAR_W - 2 * m, RADAR_H - 2 * m
    line = (200, 230, 200)
    cv2.rectangle(img, (m, m), (m + pw, m + ph), line, 1)
    cv2.line(img, (m + pw // 2, m), (m + pw // 2, m + ph), line, 1)
    cv2.circle(img, (m + pw // 2, m + ph // 2), int(9.15 / PITCH_LENGTH_M * pw), line, 1)
    for x0, sgn in ((m, 1), (m + pw, -1)):                      # penalty + goal areas
        cv2.rectangle(img, (x0, m + int(ph * 0.2)), (x0 + sgn * int(pw * 0.157), m + int(ph * 0.8)), line, 1)
        cv2.rectangle(img, (x0, m + int(ph * 0.37)), (x0 + sgn * int(pw * 0.052), m + int(ph * 0.63)), line, 1)

    def px(p):
        return int(m + p[0] * pw), int(m + p[1] * ph)

    if team and carrier and result["visible"]:                   # pressure radius around the ball carrier
        cv2.circle(img, px(carrier), int(8.0 / PITCH_LENGTH_M * pw), (255, 255, 255), 1)
    for key, col in (("home", HOME), ("away", AWAY)):
        for p in result[key]:
            cv2.circle(img, px(p), 6, col, -1)
            cv2.circle(img, px(p), 6, (255, 255, 255), 1)
    if result["ball"]:
        cv2.circle(img, px(result["ball"]), 5, BALL, -1)
        cv2.circle(img, px(result["ball"]), 5, (0, 0, 0), 1)
    return img


def put(img, text, org, color=(255, 255, 255), scale=0.55, bold=1):
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), bold + 2, cv2.LINE_AA)
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, bold, cv2.LINE_AA)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--out", default="output_videos/demo.mp4")
    ap.add_argument("--fps", type=float, default=6)
    ap.add_argument("--model", default="best.pt")
    ap.add_argument("--conf", type=float, default=0.3)
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.video)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 60
    skip = max(int(round(src_fps / args.fps)) - 1, 0)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    tracker = Tracker(args.model, device="cpu", conf=args.conf)
    phase, direction = PhaseTracker(), AttackDirection()
    raw_path = args.out.replace(".mp4", "_raw.mp4")
    writer, t, n = None, 0.0, 0
    poss_count = {"home": 0, "away": 0}

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        for _ in range(skip):
            cap.grab()
        t = n / args.fps
        n += 1
        mm = read_minimap(frame)
        events = phase.update(t, mm["visible"])
        if any(e["event"] == "half_time" for e in events):
            direction.reset()
        active = phase.analysis_active
        team = carrier = None
        out = frame
        if active:
            direction.update(mm)
            out = tracker.draw_frame(frame, tracker.track_frame(frame))
            team, carrier = possession(mm)
            if team:
                poss_count[team] += 1
        else:
            out = cv2.convertScaleAbs(frame, alpha=0.55, beta=0)        # dim while analysis is paused
        right = direction.attacks_right(team) if team else None

        # panel: radar + numbers (top-right)
        px0 = out.shape[1] - RADAR_W - 12
        panel = radar(mm if active else {"visible": False, "home": [], "away": [], "ball": None}, team, carrier)
        out[12:12 + RADAR_H, px0:px0 + RADAR_W] = panel
        y = 12 + RADAR_H + 22
        label = {"playing": "LIVE PLAY - analysis ON", "pre_match": "PRE-MATCH - analysis OFF",
                 "stoppage": "REPLAY / CUTSCENE - analysis paused", "half_time": "HALF-TIME - analysis OFF",
                 "full_time": "FULL-TIME - analysis OFF"}[phase.phase]
        put(out, label, (px0, y), (80, 255, 80) if active else (80, 180, 255), 0.6, 2)
        if active:
            tot = max(sum(poss_count.values()), 1)
            put(out, f"possession now: {team or 'loose'}   running: H {100 * poss_count['home'] // tot}% / A {100 * poss_count['away'] // tot}%", (px0, y + 24))
            put(out, f"pressure on carrier: {pressure(mm, team, carrier):.2f}", (px0, y + 46))
            sl = shot_likelihood(carrier, mm, team, right)
            put(out, f"scoring likelihood: {'-' if sl is None else f'{sl:.3f}'}", (px0, y + 68))
            put(out, f"home attacks: {'right' if direction.attacks_right('home') else 'left' if direction.attacks_right('home') is False else '?'}", (px0, y + 90))
        for i, e in enumerate([e for e in events if e["event"] != "phase"]):
            put(out, f"EVENT: {e['event']}", (20, 120 + 30 * i), (0, 255, 255), 0.8, 2)

        if writer is None:
            writer = cv2.VideoWriter(raw_path, cv2.VideoWriter_fourcc(*"mp4v"), args.fps, (out.shape[1], out.shape[0]))
        writer.write(out)
        if n % 30 == 0:
            print(f"{t:6.1f}s  phase={phase.phase}", flush=True)
    writer.release()
    print("wrote", raw_path)


if __name__ == "__main__":
    main()
