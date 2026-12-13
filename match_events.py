"""Detect kickoff, goals and full time by reading the scoreboard with a local VLM.

Usage (on the GPU machine):
    pip install transformers accelerate opencv-python pillow torch
    # 1. find the scoreboard crop
    python match_events.py --video input_videos/video.mp4 --preview 5 --roi 0,0,640,120
    # 2. run
    python match_events.py --video input_videos/video.mp4 --roi 0,0,640,120
"""
import argparse
import json
import re

import cv2
from PIL import Image

PROMPT = (
    "This is the scoreboard from a football broadcast. Reply with JSON only: "
    '{"visible": true/false, "home_score": int or null, "away_score": int or null, '
    '"clock": "MM:SS" or null, "status": "live" | "half_time" | "full_time" | "unknown"}. '
    "Read the digits carefully. If there is no scoreboard, set visible to false."
)


def parse_roi(text, frame_shape):
    if not text:
        return 0, 0, frame_shape[1], frame_shape[0]
    x, y, w, h = (int(v) for v in text.split(","))
    return x, y, w, h


def crop(frame, roi, scale=3):
    x, y, w, h = roi
    img = frame[y:y + h, x:x + w]
    img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    return Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))


def load_model(name):
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    model = AutoModelForImageTextToText.from_pretrained(
        name, torch_dtype=torch.bfloat16, device_map="auto"
    )
    processor = AutoProcessor.from_pretrained(name)
    return model, processor


def ask_json(model, processor, image, prompt, max_new_tokens=80):
    messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
    text = processor.apply_chat_template(messages, add_generation_prompt=True)
    inputs = processor(text=[text], images=[image], return_tensors="pt").to(model.device)
    out = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
    reply = processor.batch_decode(out[:, inputs.input_ids.shape[1]:], skip_special_tokens=True)[0]
    match = re.search(r"\{.*\}", reply, re.S)
    try:
        return json.loads(match.group(0)) if match else None
    except json.JSONDecodeError:
        return None


def read_scoreboard(model, processor, image):
    return ask_json(model, processor, image, PROMPT)


def clock_seconds(clock):
    m = re.fullmatch(r"(\d{1,3}):(\d{2})", clock or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def fmt(t):
    return f"{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{int(t % 60):02d}"


class EventDetector:
    """Incremental version: call update(t, reading) per sample, get back new events.
    A change counts only once it has been read identically `stable` times in a row,
    and goals must be exactly +1 on the confirmed score."""

    def __init__(self, stable=4, lookback=5.0):
        self.stable, self.lookback = stable, lookback
        self.score = None
        self.kicked_off = False
        self.ended = False
        self.run, self.run_key, self.run_start = 0, None, None

    def update(self, t, r):
        events = []
        if not r or not r.get("visible"):
            self.run, self.run_key = 0, None
            return events
        key = (r.get("home_score"), r.get("away_score"), r.get("status"))
        if key == self.run_key:
            self.run += 1
        else:
            self.run_key, self.run, self.run_start = key, 1, t
        if self.run != self.stable:
            return events

        home, away, status = key
        secs = clock_seconds(r.get("clock"))
        when = max(self.run_start - self.lookback, 0)

        if not self.kicked_off and status == "live" and secs is not None and secs < 120:
            self.kicked_off = True
            events.append({"time": when, "event": "kickoff", "clock": r.get("clock")})
        if home is not None and away is not None:
            if self.score is None:
                self.score = (home, away)
            elif (home, away) != self.score:
                if home + away == sum(self.score) + 1 and home >= self.score[0] and away >= self.score[1]:
                    events.append({
                        "time": when, "event": "goal",
                        "score": f"{home}-{away}", "clock": r.get("clock"),
                        "team": "home" if home > self.score[0] else "away",
                    })
                self.score = (home, away)  # also resyncs after VAR / misreads
        if status == "full_time" and not self.ended:
            self.ended = True
            events.append({"time": self.run_start, "event": "full_time", "score": f"{home}-{away}"})
        for e in events:
            e["timestamp"] = fmt(e["time"])
        return events


def detect_events(readings, stable=4, lookback=5.0):
    detector = EventDetector(stable, lookback)
    events = []
    for t, r in readings:
        events += detector.update(t, r)
    return events


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--roi", help="scoreboard crop x,y,w,h in pixels (default: full frame)")
    ap.add_argument("--step", type=float, default=2.0, help="seconds between samples")
    ap.add_argument("--model", default="HuggingFaceTB/SmolVLM-500M-Instruct")
    ap.add_argument("--out", default="output_videos/match_events.json")
    ap.add_argument("--preview", type=float, help="save crop at this time (s) to preview.jpg and exit")
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    ok, first = cap.read()
    if not ok:
        raise SystemExit(f"cannot read {args.video}")
    roi = parse_roi(args.roi, first.shape)

    if args.preview is not None:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(args.preview * fps))
        _, frame = cap.read()
        cv2.imwrite("preview_full.jpg", frame)
        crop(frame, roi, 1).save("preview.jpg")
        print("wrote preview_full.jpg and preview.jpg - adjust --roi until preview.jpg shows the scoreboard")
        return

    model, processor = load_model(args.model)
    readings = []
    t = 0.0
    while t * fps < total:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ok, frame = cap.read()
        if not ok:
            break
        readings.append((t, read_scoreboard(model, processor, crop(frame, roi))))
        t += args.step

    events = detect_events(readings)
    for e in events:
        print(e)
    with open(args.out, "w") as f:
        json.dump({"events": events, "readings": [{"t": t, **(r or {})} for t, r in readings]}, f, indent=2)
    print(f"saved {args.out}")


if __name__ == "__main__":
    main()
