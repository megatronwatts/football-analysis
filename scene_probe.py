"""Run the image model over the reference frames and save what it says, for a quick accuracy check.
Run this ON THE GPU POD (it loads the VLM):
    python scene_probe.py --frames input_videos/reference/frames --model Qwen/Qwen2.5-VL-7B-Instruct
HUD frames  -> scoreboard reading   (score, clock, status)
no-HUD frames -> scene reading       (lineups / replay / half_time / stats ... + teams, players, scorer, stats)
Then open output_videos/scene_probe.json next to the frames and mark what is wrong.
"""
import argparse
import glob
import json
import os

import cv2

from match_events import ask_json, crop, load_model, read_scoreboard
from minimap import OUTLINE_MIN, outline_score
from phase import SCENE_PROMPT
from screen_config import SCOREBOARD

ap = argparse.ArgumentParser()
ap.add_argument("--frames", default="input_videos/reference/frames")
ap.add_argument("--model", default="Qwen/Qwen2.5-VL-7B-Instruct")
ap.add_argument("--out", default="output_videos/scene_probe.json")
ap.add_argument("--every", type=int, default=1, help="use every Nth frame")
args = ap.parse_args()

model, processor = load_model(args.model)
x1, y1, x2, y2 = SCOREBOARD
rows = []
for fn in sorted(glob.glob(os.path.join(args.frames, "*.jpg")))[::args.every]:
    frame = cv2.imread(fn)
    hud = outline_score(frame) >= OUTLINE_MIN
    if hud:
        reading = read_scoreboard(model, processor, crop(frame, (x1, y1, x2 - x1, y2 - y1)))
        rows.append({"frame": os.path.basename(fn), "hud": True, "scoreboard": reading})
    else:
        scene = ask_json(model, processor, crop(frame, (0, 0, frame.shape[1], frame.shape[0]), scale=1), SCENE_PROMPT, 300)
        rows.append({"frame": os.path.basename(fn), "hud": False, "scene": scene})
    print(rows[-1], flush=True)
with open(args.out, "w") as f:
    json.dump(rows, f, indent=1)
print("saved", args.out)
