"""Run the minimap analytics over a clip and write per-sample JSON lines plus a summary.

    python analyze_clip.py input_videos/reference/first_8min.mp4 --step 0.5 --out output_videos/first_8min.jsonl
"""
import argparse
import json

import cv2

from analytics import AttackDirection, possession, pressure, shot_likelihood
from minimap import read_minimap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--step", type=float, default=0.5, help="seconds between samples")
    ap.add_argument("--out", default="output_videos/analysis.jsonl")
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 60
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    direction = AttackDirection()
    rows, t = [], 0.0
    while t * fps < total:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ok, frame = cap.read()
        if not ok:
            break
        r = read_minimap(frame)
        direction.update(r)
        team, carrier = possession(r)
        rows.append({"t": round(t, 2), "state": "playing" if r["visible"] else "stopped",
                     "home": len(r["home"]), "away": len(r["away"]), "ball": r["ball"],
                     "possession": team, "pressure": pressure(r, team, carrier),
                     "shot_likelihood": shot_likelihood(carrier, r, team, direction.attacks_right(team) if team else None)})
        t += args.step
    with open(args.out, "w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    playing = [x for x in rows if x["state"] == "playing"]
    poss = [x["possession"] for x in playing if x["possession"]]
    print(f"{len(rows)} samples, {len(playing)} playing ({100 * len(playing) / max(len(rows), 1):.0f}%)")
    if poss:
        print(f"possession: home {100 * poss.count('home') / len(poss):.0f}% / away {100 * poss.count('away') / len(poss):.0f}%"
              f" (ball controlled in {100 * len(poss) / max(len(playing), 1):.0f}% of playing samples)")
    print("home attacks right:", direction.attacks_right("home"), "votes", direction.votes)


if __name__ == "__main__":
    main()
