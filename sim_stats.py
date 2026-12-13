"""Replay a match through OCR match state + minimap tracking + tactical stats, from cached signals.

    python sim_match.py videoplayback.mp4         # makes output_videos/sim_signals.jsonl (OCR, 2 Hz)
    python output_videos/mm_work/collect_mm.py    # makes output_videos/mm_signals.jsonl (minimap, 5 Hz)
    python sim_stats.py                           # -> output_videos/sim_stats.json + timing

Stats only run while the match tracker says play is live (same gating as the GPU worker).
"""
import json
import sys
import time

import numpy as np

from analytics import AttackDirection
from match_clock import MatchTracker
from match_stats import MatchStats
from minimap_tracker import MinimapTracker
from screen_config import MINIMAP, PITCH_LENGTH_M, PITCH_WIDTH_M

RENDER = set()          # whole seconds to draw (--render 300,612,...)
panels = []


def render(t, tr, snap, har, match):
    """Minimap screenshot (input_videos/reference/mm_full, 1 per second) with tracks and live numbers."""
    import cv2
    img = cv2.imread(f"input_videos/reference/mm_full/m_{t + 1:05d}.png")
    if img is None:
        return None
    S = 4
    img = cv2.resize(img, None, fx=S, fy=S, interpolation=cv2.INTER_CUBIC)
    x1, y1, x2, y2 = MINIMAP
    ox, oy = x1 - 540, y1 - 567                      # crop origin used by the extraction

    def px(p):
        return (int((ox + p[0] / PITCH_LENGTH_M * (x2 - x1)) * S), int((oy + p[1] / PITCH_WIDTH_M * (y2 - y1)) * S))

    carrier = snap.get("carrier_id")
    for team, col in (("home", (0, 0, 255)), ("away", (255, 0, 255))):
        for p in tr[team]:
            c = px(p["pos"])
            thick = 3 if (team == snap["possession"] and p["id"] == carrier) else 1
            cv2.circle(img, c, 16 if thick == 3 else 13, col if p["seen"] else (160, 160, 160), thick)
            cv2.putText(img, str(p["id"]), (c[0] + 12, c[1] - 10), 0, 0.45, col, 1)
            v = p["vel"]
            cv2.line(img, c, (int(c[0] + v[0] * 4), int(c[1] + v[1] * 4)), col, 1)
    if tr["ball"] is not None:
        cv2.circle(img, px(tr["ball"]), 20, (0, 255, 255), 2)
    sh = snap["shape"]
    lines = [f"t={t}s clock={match.clock} P{match.period}  home attacks {'->' if har else '<-' if har is False else '?'}",
             f"poss={snap['possession']} carrier={carrier} zone={snap['ball_zone']} pressure={snap['pressure_on_ball']}"
             f" nearest_def={snap['nearest_defender_m']} shot={snap['shot_likelihood']}",
             f"momentum={snap['momentum']:+.2f} tracked H{snap['players_tracked']['home']} A{snap['players_tracked']['away']}",
             f"home line={sh['home'] and sh['home'].get('line_height')} len={sh['home'] and sh['home']['length']} "
             f"wid={sh['home'] and sh['home']['width']} | away line={sh['away'] and sh['away'].get('line_height')} "
             f"len={sh['away'] and sh['away']['length']} wid={sh['away'] and sh['away']['width']}"]
    bar = np.zeros((22 * len(lines) + 8, img.shape[1], 3), np.uint8)
    for i, l in enumerate(lines):
        cv2.putText(bar, l, (6, 20 + 22 * i), 0, 0.5, (255, 255, 255), 1)
    return np.vstack([img, bar])


def main():
    if "--render" in sys.argv:
        i = sys.argv.index("--render")
        RENDER.update(int(x) for x in sys.argv[i + 1].split(","))
        del sys.argv[i:i + 2]
    ocr = [json.loads(line) for line in open("output_videos/sim_signals.jsonl")]
    src = sys.argv[1] if len(sys.argv) > 1 else "output_videos/mm_signals.jsonl"
    mms = [json.loads(line) for line in open(src) if line.rstrip().endswith("}")]
    match, track, stats, direction = MatchTracker(), MinimapTracker(), MatchStats(), AttackDirection()
    oi, timeline, ms_track, ms_stats = 0, [], [], []
    events = []
    for s in mms:
        t = s["t"]
        while oi < len(ocr) and ocr[oi]["t"] <= t:
            for e in match.update(ocr[oi]["t"], ocr[oi]["hud"], ocr[oi]["r"]):
                events.append(e)
                if e["event"] == "period_start":
                    direction.reset()
                    track.reset()
            oi += 1
        mm = s["mm"]
        if mm["visible"]:
            mm = {**mm, "home": [tuple(p) for p in mm["home"]], "away": [tuple(p) for p in mm["away"]],
                  "ball": tuple(mm["ball"]) if mm["ball"] else None}
            direction.update(mm)
        if not (match.analysis_active and mm["visible"]):
            continue
        t0 = time.perf_counter()
        tr = track.update(t, mm)
        t1 = time.perf_counter()
        ev = stats.update(t, tr, direction.attacks_right("home"))
        t2 = time.perf_counter()
        ms_track.append((t1 - t0) * 1000)
        ms_stats.append((t2 - t1) * 1000)
        events += [e for e in ev if e["event"] != "pass"]
        snap = stats.snapshot
        if RENDER and abs(t - round(t)) < 1e-6 and int(t) in RENDER:
            panels.append(render(int(t), tr, snap, direction.attacks_right("home"), match))
        timeline.append({"t": t, "period": match.period, "possession": snap["possession"],
                         "pressure": snap["pressure_on_ball"], "momentum": snap["momentum"],
                         "zone": snap["ball_zone"], "tracked": snap["players_tracked"],
                         "detected": {"home": len(mm["home"]), "away": len(mm["away"])},
                         "home_attacks_right": direction.attacks_right("home"),
                         "shape": snap["shape"]})
    if panels:
        import cv2
        ok = [p for p in panels if p is not None]
        for k in range(0, len(ok), 4):
            group = ok[k:k + 4]
            group += [np.zeros_like(group[0])] * (len(group) % 2)
            cv2.imwrite(f"output_videos/mm_work/render_{k // 4}.png",
                        np.vstack([np.hstack(group[j:j + 2]) for j in range(0, len(group), 2)]))
        print(f"rendered {len(ok)} panels -> output_videos/mm_work/render_*.png")
    summ = stats.summary(track)
    with open("output_videos/sim_stats.json", "w") as f:
        json.dump({"summary": summ, "events": events, "timeline": timeline}, f, indent=1, default=float)
    print(json.dumps(summ, indent=1, default=float))
    det = np.array([[x["detected"]["home"], x["detected"]["away"]] for x in timeline])
    trk = np.array([[x["tracked"]["home"], x["tracked"]["away"]] for x in timeline])
    print("live samples", len(timeline))
    print("raw detections  11v11 %.1f%%  mean %s" % (100 * np.mean((det == 11).all(1)), det.mean(0).round(2)))
    print("tracked players 11v11 %.1f%%  mean %s" % (100 * np.mean((trk == 11).all(1)), trk.mean(0).round(2)))
    for name, ms in (("tracker", ms_track), ("stats", ms_stats)):
        ms.sort()
        print(f"{name}: median {ms[len(ms) // 2]:.3f} ms  p99 {ms[int(len(ms) * .99)]:.3f} ms")


if __name__ == "__main__":
    main()
