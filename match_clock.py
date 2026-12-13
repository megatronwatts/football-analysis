"""Match state from the scoreboard OCR + minimap only (no AI image model).

Signals per tick:
  hud      - minimap visible (minimap.read_minimap): live play on screen
  reading  - scoreboard_ocr.ScoreboardReader.read(frame) or None when not read this tick

How the game's HUD behaves (checked on the 41-min reference video):
  * the score changes on the scoreboard the moment a goal goes in, before the celebration hides the HUD;
  * at 45:00 / 90:00 / 105:00 / 120:00 the main clock freezes and an added-time bar appears ("+3 | 2:46");
  * a new period starts at the boundary and the clock then runs past it (45:01, 90:01 ...).

Events (dicts with "event" and "time" = the caller's clock in seconds):
  match_start, goal, score_correction, period_end, period_start, full_time
"""
from scoreboard_ocr import clock_seconds

BOUNDARIES = [45 * 60, 90 * 60, 105 * 60, 120 * 60]
PERIOD_NAMES = {1: "first_half", 2: "second_half", 3: "extra_time_first_half", 4: "extra_time_second_half"}
END_NAMES = {1: "half_time", 2: "end_of_normal_time", 3: "extra_time_half_time", 4: "end_of_extra_time"}


def period_of(secs):
    """Period for a clock value. A clock showing exactly 45:00 / 90:00 / ... is counted in the period that
    is ending (it shows that during added time, and the bar can lag); the next period counts from 45:01."""
    for i, b in enumerate(BOUNDARIES):
        if secs <= b:
            return i + 1
    return len(BOUNDARIES)


def minute_label(clock, added_clock=None):
    """'90:00' + '2:46' -> "90+3'"; '22:38' -> "23'" (football minutes round up)."""
    s = clock_seconds(clock)
    if s is None:
        return None
    if added_clock:
        a = clock_seconds(added_clock)
        return f"{s // 60}+{a // 60 + 1}'"
    return f"{s // 60 + 1}'"


class MatchTracker:
    def __init__(self, stable=3, min_conf=0.7, break_hidden_s=20.0, celebration_s=12.0, draw_wait_s=240.0):
        self.stable, self.min_conf = stable, min_conf
        self.break_hidden_s = break_hidden_s    # HUD hidden this long after a period's added time = period over
        self.celebration_s = celebration_s      # a goal this recent means the hidden HUD is a celebration
        self.draw_wait_s = draw_wait_s          # level at 90/120 and no restart for this long = match over
        self.phase = "pre_match"                # pre_match | playing | stoppage | break | full_time
        self.period = 0
        self.score = None                       # confirmed (home, away)
        self.clock = None                       # last confirmed clock "MM:SS"
        self.added = None                       # (added minutes, added clock) while the bar is up
        self.started = False
        self._cand, self._cand_n, self._cand_first = None, 0, None
        self._hidden_since = None
        self._last_goal_t = -1e9
        self._ended_period = 0                  # last period whose end was announced
        self._max_added = {}                    # period -> latest (added minutes, elapsed s) seen

    @property
    def analysis_active(self):
        return self.phase == "playing"

    # ---- helpers -------------------------------------------------------------------------------------
    def _accept(self, r):
        return (r and r.get("visible") and r.get("clock") and r.get("home_score") is not None
                and r.get("away_score") is not None and r.get("conf", 0) >= self.min_conf)

    def _final_boundary_reached(self):
        """True if the period that just ended can be the last one."""
        p = self._ended_period
        level = self.score is not None and self.score[0] == self.score[1]
        return p == 4 or (p == 2 and not level)

    def snapshot(self):
        return {"phase": self.phase, "period": self.period, "period_name": PERIOD_NAMES.get(self.period),
                "score": list(self.score) if self.score else None, "clock": self.clock,
                "added": {"minutes": self.added[0], "clock": self.added[1]} if self.added else None,
                "minute": minute_label(self.clock, self.added[1] if self.added else None) if self.clock else None,
                "analysis_active": self.analysis_active}

    # ---- main ----------------------------------------------------------------------------------------
    def update(self, t, hud, reading=None):
        ev = []
        if self.phase == "full_time":
            return ev
        ok = self._accept(reading)

        if ok:
            key = (reading["clock"], reading["home_score"], reading["away_score"], reading.get("added_clock"))
            # consecutive identical (score) readings confirm a reading; the clock may tick between them
            skey = (reading["home_score"], reading["away_score"])
            if self._cand is not None and self._cand[1:3] == skey:
                self._cand_n += 1
            else:
                self._cand, self._cand_n, self._cand_first = key, 1, reading
            self._cand = key
            if self._cand_n >= self.stable:
                ev += self._confirmed(t, reading, self._cand_first)

        # visibility / phase
        # scoreboard counts as shown only with a readable clock (half-faded / look-alike frames give none);
        # between OCR reads (reading is None) the last answer is kept
        if reading is not None:
            self._sb_visible = bool(reading.get("visible") and reading.get("clock"))
        visible = getattr(self, "_sb_visible", False)
        if hud or visible:
            self._hidden_since = None
            if self.started and self.phase != "playing" and hud:
                self.phase = "playing"
        else:
            if self._hidden_since is None:
                self._hidden_since = t
            if self.phase == "playing":
                self.phase = "stoppage"
            ev += self._check_period_end(t)
        for e in ev:
            e.setdefault("time", round(t, 1))
        return ev

    def _confirmed(self, t, r, first):
        ev = []
        secs = clock_seconds(r["clock"])
        frozen = r.get("added_clock") is not None
        per = period_of(secs)
        home, away = r["home_score"], r["away_score"]

        if not self.started:
            self.started, self.period, self.phase = True, per, "playing"
            self._ended_period = per - 1
            ev.append({"event": "match_start", "clock": r["clock"], "period": per,
                       "joined_late": secs > 5 * 60 and per == 1 or per > 1, "score": f"{home}-{away}"})
        elif per > self.period:
            # the clock has run past a boundary: the previous period is over and a new one started
            if self._ended_period < self.period:
                ev.append(self._end_event(t, self.period))
            self.period = per
            self.phase = "playing"
            ev.append({"event": "period_start", "period": per, "name": PERIOD_NAMES[per], "clock": r["clock"]})

        # goals: compare with the confirmed score; use the first reading of the new score for clock/minute
        if self.score is None:
            self.score = (home, away)
        elif (home, away) != self.score:
            dh, da = home - self.score[0], away - self.score[1]
            if dh >= 0 and da >= 0 and dh + da >= 1:
                # more than one goal at once = the stream missed them (dropout / joined late): order and
                # minutes are unknown, so only the running score and team are reported
                unseen = dh + da > 1
                h, a = self.score
                for team, d in (("home", dh), ("away", da)):
                    for _ in range(d):
                        h, a = (h + 1, a) if team == "home" else (h, a + 1)
                        ev.append({"event": "goal", "team": team, "score": f"{h}-{a}" if not unseen else None,
                                   "clock": None if unseen else first["clock"],
                                   "added_clock": None if unseen else first.get("added_clock"),
                                   "minute": None if unseen else minute_label(first["clock"], first.get("added_clock")),
                                   "period": per, "unseen": unseen})
                if unseen:
                    ev[-1]["score"] = f"{home}-{away}"
                self._last_goal_t = t
            else:
                ev.append({"event": "score_correction", "from": f"{self.score[0]}-{self.score[1]}",
                           "to": f"{home}-{away}", "clock": r["clock"]})
            self.score = (home, away)

        self.clock = r["clock"]
        self.added = (r.get("added"), r["added_clock"]) if frozen else None
        if frozen:
            a = clock_seconds(r["added_clock"])
            self._max_added[per] = (r.get("added"), a)
        return ev

    def _end_event(self, t, period):
        self._ended_period = period
        return {"event": "period_end", "period": period, "name": END_NAMES[period],
                "score": f"{self.score[0]}-{self.score[1]}" if self.score else None}

    def _check_period_end(self, t):
        """HUD hidden: decide whether the current period has ended."""
        ev = []
        if not self.started or self._hidden_since is None:
            return ev
        hidden = t - self._hidden_since
        added = self._max_added.get(self.period)
        at_boundary = self.clock is not None and clock_seconds(self.clock) == BOUNDARIES[self.period - 1]
        if self._ended_period < self.period and at_boundary and added:
            minutes, elapsed = added
            played_out = minutes is None or elapsed >= minutes * 60 - 15
            celebrating = self._hidden_since - self._last_goal_t < self.celebration_s
            if played_out and not celebrating and hidden >= self.break_hidden_s:
                ev.append(self._end_event(t, self.period))
                self.phase = "break"
        if self._ended_period == self.period and self.phase != "full_time":
            final = self._final_boundary_reached()
            level = self.score is not None and self.score[0] == self.score[1]
            if (final and hidden >= self.break_hidden_s) or (self.period in (2, 4) and level and hidden >= self.draw_wait_s):
                self.phase = "full_time"
                ev.append({"event": "full_time", "score": f"{self.score[0]}-{self.score[1]}" if self.score else None,
                           "periods": self.period})
        return ev
