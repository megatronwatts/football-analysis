"""Give minimap markers stable IDs and velocities across frames.

Per team, up to 11 tracks. Each update predicts every track forward, matches detections to tracks with the
Hungarian algorithm (gated by distance), and lets a track coast through short gaps (markers hidden under
another marker or under a see-through cutscene). Positions are pitch metres (x along the length).
"""
import numpy as np
from scipy.optimize import linear_sum_assignment

from screen_config import PITCH_LENGTH_M, PITCH_WIDTH_M

MAX_SPEED = 10.0        # m/s; measured: 95% of markers move < 1.4 m per 0.2 s (~7 m/s)
GATE_M = 3.0            # base matching distance, plus MAX_SPEED * time since the track was last seen
COAST_S = 6.0           # keep a lost track this long (predicted briefly, then frozen) so it can be re-found
MAX_GATE_M = 12.0       # never re-attach a track to a detection further away than this
RESET_AFTER_HIDDEN_S = 3.0   # minimap gone this long (replay, cutscene): positions are stale, start over
CONFIRM_HITS = 2        # detections needed before a new track is reported


def to_m(p):
    return np.array([p[0] * PITCH_LENGTH_M, p[1] * PITCH_WIDTH_M], np.float32)


class _Track:
    __slots__ = ("id", "pos", "vel", "last", "hits", "dist", "smooth")

    def __init__(self, tid, pos, t):
        self.id, self.pos, self.vel, self.last, self.hits, self.dist = tid, pos, np.zeros(2, np.float32), t, 1, 0.0
        self.smooth = pos.copy()       # low-pass position: marker jitter (~0.5 m) would inflate distance


class TeamTracker:
    def __init__(self, team, max_tracks=11):
        self.team, self.max_tracks = team, max_tracks
        self.tracks, self._next, self._t = [], 1, None
        self.dist_total = 0.0       # metres covered by all of this team's markers (survives track churn)

    def update(self, t, points_m):
        dt = 0.0 if self._t is None else max(t - self._t, 1e-3)
        self._t = t
        pred = [tr.pos + tr.vel * min(t - tr.last, 0.5) for tr in self.tracks]   # don't extrapolate far
        dets = [np.asarray(p, np.float32) for p in points_m]
        matched_t, matched_d = set(), set()
        if self.tracks and dets:
            cost = np.array([[np.linalg.norm(p - d) for d in dets] for p in pred])
            rows, cols = linear_sum_assignment(cost)
            for r, c in zip(rows, cols):
                gate = min(GATE_M + MAX_SPEED * max(t - self.tracks[r].last, dt), MAX_GATE_M)
                if cost[r, c] <= gate:
                    tr, d = self.tracks[r], dets[c]
                    step = t - tr.last
                    if step > 0:
                        v = (d - tr.pos) / step
                        tr.vel = 0.5 * tr.vel + 0.5 * v if tr.hits > 1 else v * 0.5
                        if float(np.linalg.norm(d - tr.pos)) <= MAX_SPEED * step + 0.5:   # re-found jumps don't count
                            new_smooth = 0.7 * tr.smooth + 0.3 * d
                            moved = float(np.linalg.norm(new_smooth - tr.smooth))
                            tr.smooth = new_smooth
                            tr.dist += moved
                            self.dist_total += moved
                        else:
                            tr.smooth = d.copy()
                    tr.pos, tr.last = d, t
                    tr.hits += 1
                    matched_t.add(r)
                    matched_d.add(c)
        # drop tracks lost too long
        self.tracks = [tr for i, tr in enumerate(self.tracks) if i in matched_t or t - tr.last <= COAST_S]
        # new tracks for unmatched detections (replace the stalest coasting track if the team is full)
        for c, d in enumerate(dets):
            if c in matched_d:
                continue
            if len(self.tracks) >= self.max_tracks:
                stale = [tr for tr in self.tracks if tr.last < t]
                if not stale:
                    continue
                self.tracks.remove(min(stale, key=lambda tr: tr.last))
            self.tracks.append(_Track(self._next, d, t))
            self._next += 1
        return self.players(t)

    def players(self, t):
        """Confirmed tracks: id, pos (m), vel (m/s), seen (False = coasting), dist (m covered)."""
        out = []
        for tr in self.tracks:
            if tr.hits < CONFIRM_HITS:
                continue
            seen = tr.last == t
            pos = tr.pos if seen else tr.pos + tr.vel * min(t - tr.last, 0.5)
            out.append({"id": tr.id, "pos": pos, "vel": tr.vel, "seen": seen, "dist": tr.dist})
        return out


class BallTracker:
    """Smoothed ball position and velocity; holds the last position briefly when the cross is hidden."""

    def __init__(self, hold_s=1.0):
        self.pos, self.vel, self.last, self.hold_s = None, np.zeros(2, np.float32), None, hold_s

    def update(self, t, p):
        if p is not None:
            p = to_m(p)
            if self.pos is not None and self.last is not None and t > self.last:
                v = (p - self.pos) / (t - self.last)
                if np.linalg.norm(v) < 60:          # ignore teleports (misdetections)
                    self.vel = 0.5 * self.vel + 0.5 * v
            self.pos, self.last = p, t
        elif self.last is not None and t - self.last > self.hold_s:
            self.pos = None
        return self.pos


class MinimapTracker:
    def __init__(self):
        self.home, self.away, self.ball = TeamTracker("home"), TeamTracker("away"), BallTracker()
        self._seen_at = None
        self._dist_before = {"home": 0.0, "away": 0.0}   # distance from track sets before a reset

    def reset(self):
        kept = {k: self._dist_before[k] + getattr(self, k).dist_total for k in ("home", "away")}
        self.__init__()
        self._dist_before = kept

    def distance_m(self, team):
        return self._dist_before[team] + getattr(self, team).dist_total

    def update(self, t, mm):
        """mm: minimap.read_minimap() result. Returns {"home": [...], "away": [...], "ball": xy_m | None, "ball_vel"}."""
        if not mm.get("visible"):
            return None
        if self._seen_at is not None and t - self._seen_at > RESET_AFTER_HIDDEN_S:
            self.reset()
        self._seen_at = t
        h = self.home.update(t, [to_m(p) for p in mm["home"]])
        a = self.away.update(t, [to_m(p) for p in mm["away"]])
        b = self.ball.update(t, mm["ball"])
        return {"home": h, "away": a, "ball": b, "ball_vel": self.ball.vel if b is not None else None}
