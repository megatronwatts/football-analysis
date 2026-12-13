"""Match phase detection: when to run analysis and when to stop.

Cheap local signal (every frame): is the in-game minimap visible?  -> live play.
Image-model signal (only while the HUD is hidden): what screen is this? lineups, replay, celebration,
half-time, full-time, stats ... plus any extra data visible on it (club names, lineup, scorer, stats).
"""
import json
import re

SCENE_PROMPT = (
    "This is a frame from a football video game broadcast where the live match HUD is NOT showing. "
    "Reply with JSON only: "
    '{"scene": one of ["intro","lineups","team_news","replay","goal_celebration","half_time",'
    '"full_time","stats","substitution","injury","manager_cutscene","crowd","menu","other"], '
    '"home_team": string or null, "away_team": string or null, '
    '"players": list of player names shown (lineups / banners) or [], '
    '"scorer": name on a goal banner or null, '
    '"score": "H-A" if a score is shown else null, "clock": "MM:SS" if shown else null, '
    '"stats": object of any statistic rows shown (e.g. {"possession":"55-45","shots":"7-3"}) or {}, '
    '"text": short list of any other readable on-screen text}. '
    "Use null/[]/{} when something is not visible. Do not guess."
)

# scene label -> coarse phase while the HUD is hidden
_SCENE_PHASE = {
    "intro": "pre_match", "lineups": "pre_match", "team_news": "pre_match", "menu": "pre_match",
    "replay": "stoppage", "goal_celebration": "stoppage", "substitution": "stoppage", "injury": "stoppage",
    "manager_cutscene": "stoppage", "crowd": "stoppage", "other": "stoppage",
    "half_time": "half_time", "full_time": "full_time", "stats": "stats",
}


def parse_scene(reply):
    m = re.search(r"\{.*\}", reply or "", re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


class PhaseTracker:
    """Debounced state machine.  phase in: pre_match | playing | stoppage | half_time | full_time.

    analysis_active is True only while the ball is in play, so tracking/analytics can pause for
    replays and cutscenes and stop at full time.  update() returns new events on phase changes.
    """

    def __init__(self, enter_playing_s=1.5, leave_playing_s=3.0, scene_s=4.0):
        self.enter_playing_s, self.leave_playing_s, self.scene_s = enter_playing_s, leave_playing_s, scene_s
        self.phase = "pre_match"
        self.half = 1
        self.kicked_off = False
        self.extras = {}                 # latest non-null data seen per kind (teams, lineup, stats, scorer ...)
        self._since = {}                 # candidate -> time it first appeared
        self._last_scene = None
        self._last_scene_t = -1e9
        self.playing_s = 0.0             # live play seen so far; half-time is not believed before ~90 s of it
        self._prev_t = None

    @property
    def analysis_active(self):
        return self.phase == "playing"

    def _remember(self, scene):
        for key in ("home_team", "away_team", "scorer", "score", "clock"):
            if scene.get(key):
                self.extras[key] = scene[key]
        if scene.get("players"):
            self.extras["players"] = scene["players"]
        if scene.get("stats"):
            self.extras["stats"] = scene["stats"]
        if scene.get("text"):
            self.extras["text"] = scene["text"]

    def _clock_secs(self, *sources):
        for src in sources:
            m = re.fullmatch(r"(\d{1,3}):(\d{2})", (src or {}).get("clock") or "")
            if m:
                return int(m.group(1)) * 60 + int(m.group(2))
        return None

    def update(self, t, hud_visible, scoreboard=None, scene=None):
        """t: seconds (monotonic).  hud_visible: minimap found.  scoreboard/scene: latest model readings or None."""
        if self.phase == "playing" and self._prev_t is not None:
            self.playing_s += t - self._prev_t
        self._prev_t = t
        if self.phase == "full_time":             # terminal: nothing after the final whistle restarts analysis
            return []
        if scene:
            self._last_scene, self._last_scene_t = scene.get("scene"), t
            self._remember(scene)
        scene_label = self._last_scene if t - self._last_scene_t <= self.scene_s * 3 else None

        if hud_visible:
            status = (scoreboard or {}).get("status")
            cand = "half_time" if status == "half_time" else "full_time" if status == "full_time" else "playing"
        else:
            cand = _SCENE_PHASE.get(scene_label, "stoppage" if self.kicked_off else "pre_match")
            if cand == "stats":                       # stats screens appear at half-time and full-time
                cand = "full_time" if self.half >= 2 else "half_time"
            # a replay/cutscene right after the match began is a stoppage, not the intro
            if cand == "pre_match" and self.kicked_off:
                cand = "stoppage"

        if cand == "half_time":
            clock = self._clock_secs(scoreboard, {"clock": self.extras.get("clock")})
            believable = self.half == 1 and self.kicked_off and (self.playing_s >= 90 or (clock or 0) >= 40 * 60)
            if not believable:
                cand = "stoppage"
        elif cand == "full_time" and not self.kicked_off:
            cand = "pre_match"

        # debounce: a candidate must persist before it becomes the phase
        self._since = {c: s for c, s in self._since.items() if c == cand}
        self._since.setdefault(cand, t)
        held = t - self._since[cand]
        need = self.enter_playing_s if cand == "playing" else self.leave_playing_s if self.phase == "playing" else 0.5
        if cand == self.phase or held < need:
            return []
        return self._switch(t, cand)

    def _switch(self, t, new):
        old, self.phase = self.phase, new
        events = [{"event": "phase", "from": old, "to": new, "time": round(t, 1)}]
        if new == "playing":
            if not self.kicked_off:
                self.kicked_off = True
                events.append({"event": "match_start", "time": round(t, 1), **self._teams()})
            elif old == "half_time":
                self.half = 2
                events.append({"event": "second_half_start", "time": round(t, 1)})
        elif new == "half_time" and old != "half_time":
            events.append({"event": "half_time", "time": round(t, 1)})
        elif new == "full_time" and old != "full_time":
            events.append({"event": "full_time_screen", "time": round(t, 1)})
        return events

    def _teams(self):
        return {k: self.extras[k] for k in ("home_team", "away_team") if k in self.extras}

    def snapshot(self):
        return {"phase": self.phase, "half": self.half, "analysis_active": self.analysis_active,
                "kicked_off": self.kicked_off, "extras": self.extras}
