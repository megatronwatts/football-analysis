"""Run the corner / offside detector over a recorded match, exactly as the worker does live.

    python set_piece_probe.py videoplayback.mp4 --dry     # no API calls: list the stoppages and what would be asked
    python set_piece_probe.py videoplayback.mp4           # uses the OpenAI key; prints the events and the tokens used

The first run reads the scoreboard and minimap of the whole video (some minutes) and caches that next to
output_videos/. For the reference match the result is also compared with what a person saw in it (REFERENCE).
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import cv2

from analytics import AttackDirection
from gpu.set_pieces import SetPieces
from match_clock import MatchTracker
from minimap import read_minimap
from scoreboard_ocr import ScoreboardReader

REFERENCE_VIDEO = "videoplayback.mp4"
# (start of the stoppage in seconds, event, team), checked by eye: every corner and offside of the reference match, and the
# throw-ins and free kicks that stop the clock. (One quick throw-in at 636 s, home, leaves no trace: it is known to be missed.)
REFERENCE = [(317, "corner", "away"), (335, "corner", "away"), (446, "corner", "home"), (656, "corner", "home"),
             (975, "corner", "away"), (1390, "corner", "away"), (1877, "corner", "away"), (2098, "corner", "away"),
             (2134, "corner", "away"), (2201, "offside", "home"), (2323, "corner", "home"),
             (197, "throw_in", "home"), (292, "throw_in", "away"), (630, "throw_in", "home"),
             (751, "free_kick", "home"), (1286, "free_kick", "away"), (2089, "free_kick", "away")]


def signals(video, hz=5):
    """[{"t", "mm", "r" (every 0.5 s)}] for the video, cached."""
    cache = Path("output_videos") / f"set_piece_signals_{Path(video).stem}.jsonl"
    if cache.exists():
        return [json.loads(x) for x in open(cache)]
    cache.parent.mkdir(exist_ok=True)
    cap, reader, rows = cv2.VideoCapture(video), ScoreboardReader(), []
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    step, n, next_read = max(1, round(fps / hz)), 0, 0.0
    while cap.grab():
        if n % step == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            t = n / fps
            mm = read_minimap(frame)
            row = {"t": round(t, 2), "mm": {k: mm[k] for k in ("visible", "home", "away", "ball")}}
            if t >= next_read:
                row["r"], next_read = reader.read(frame), next_read + 0.5
            rows.append(row)
        n += 1
    tmp = cache.with_suffix(".tmp")
    tmp.write_text("\n".join(json.dumps(r, default=float) for r in rows))
    tmp.replace(cache)
    return rows


def replay(rows, sp, grab=None):
    """Feed the signals through the match tracker and the detector. Returns every stoppage found."""
    match, direction, stops = MatchTracker(), AttackDirection(), []
    for row in rows:
        t, mm = row["t"], row["mm"]
        if mm["visible"]:
            direction.update(mm)
            if mm["ball"]:
                sp.ball(t, mm["ball"], mm)
        if "r" not in row:
            continue
        new = match.update(t, mm["visible"], row["r"])
        if any(e["event"] == "period_start" for e in new):
            direction.reset()
        stopped = sp.finder._stop is not None
        s = sp.update(t, row["r"], match.snapshot(), grab(t) if grab and stopped else None,
                      skip=any(e["event"] in ("period_end", "period_start", "full_time") for e in new),
                      home_attacks_right=direction.attacks_right("home"))
        if s:
            stops.append(s)
    return stops


def compare(events):
    """A team of None means "not certain" (bets are refunded) and is not wrong."""
    left, wrong = list(REFERENCE), []
    for e in events:
        if e["event"] == "set_piece_unknown":
            continue
        hit = next((r for r in left if r[1] == e["event"] and abs(r[0] - e["time"]) < 6), None)
        if hit:
            left.remove(hit)
            if e["team"] and e["team"] != hit[2]:
                wrong.append(f"{e['minute']} {e['event']}: team {e['team']}, should be {hit[2]}")
        else:
            wrong.append(f"{e['minute']} {e['event']} at {e['time']:.0f}s did not happen")
    return len(REFERENCE) - len(left), left, wrong


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--dry", action="store_true", help="no API calls")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    events = []
    if a.dry:
        sp = SetPieces(None, events.append)
    else:
        sp = SetPieces.from_env(events.append)
        if not sp.vision:
            sys.exit("No OpenAI key (gpu/openai_key.py or OPENAI_API_KEY). Use --dry to run without one.")
    print("reading the video (cached after the first run)...", flush=True)
    rows = signals(a.video)
    cap = cv2.VideoCapture(a.video)

    def grab(t):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, f = cap.read()
        return f if ok else None

    def slow_grab(t):                      # the replay is faster than the API: do not overrun its queue
        while sp._q.qsize() > 10:
            time.sleep(0.5)
        return grab(t)

    stops = replay(rows, sp, None if a.dry else slow_grab)
    if sp.vision:
        sp.wait()
    for s in stops:
        if s["triage"] != "ignore":
            print(f"  {s['start']:7.1f}s  {s['minute']:>7}  {s['duration']:4.0f}s  {s['triage']}")
    print(f"{len(stops)} stoppages, {sum(s['triage'] == 'ask' for s in stops)} for the image model")
    for e in sorted(events, key=lambda e: e["time"]):
        print("EVENT", json.dumps(e))
    if sp.vision:
        v = sp.vision
        print(f"{v.calls} requests to {v.model}: {v.tokens_in} tokens in, {v.tokens_out} out, {sp.errors} failed")
    if Path(a.video).name == REFERENCE_VIDEO:
        found, missed, wrong = compare(events)
        print(f"reference match: {found}/{len(REFERENCE)} found; missed {missed}; wrong {wrong}")


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    main()
