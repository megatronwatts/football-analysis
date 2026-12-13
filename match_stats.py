"""Live tactical numbers from tracked minimap positions (pitch metres; x along the length, 0 = left goal).

Per update (only call while play is live):
  possession (debounced), ball carrier, pressure on the ball, each team's pressing, team shape
  (defensive-line height, length, width, compactness), ball zone, shot likelihood, momentum.
Events: pass, turnover, dangerous_attack.
Match totals (summary()): possession %, passes / completion, turnovers, field tilt, pressing (PPDA),
average shape, distance covered, dangerous attacks, best shooting moments.

All of this comes from the minimap, whose markers are ~4 m wide: treat numbers as estimates, good for
trends and comparisons between the two teams, not for exact player metrics.
"""
import math

import numpy as np

from analytics import shot_likelihood
from screen_config import PITCH_LENGTH_M, PITCH_WIDTH_M

L, W = PITCH_LENGTH_M, PITCH_WIDTH_M
CARRY_M = 6.0               # nearest player within this of the ball has it (marker size ~4 m)
CONTEST_M = 1.0             # both teams this equally close -> contested
POSSESSION_HOLD_S = 0.6     # a new team must keep the ball this long before possession switches
PRESSURE_RADIUS_M = 8.0
PRESS_RADIUS_M = 15.0
PASS_MIN_M = 5.0            # ball travel for a carrier change to count as a pass
MOMENTUM_TAU_S = 90.0       # memory of the momentum gauge
OTHER = {"home": "away", "away": "home"}


def _xy(p):
    return np.asarray(p["pos"], np.float32)


class MatchStats:
    def __init__(self):
        self.t = None
        self.team = None                 # team in possession (debounced)
        self.carrier = None              # (team, track id)
        self._cand, self._cand_since = None, None
        self._pass_from = None           # (team, id, ball xy) of the last carrier
        self.momentum = 0.0              # -1 (away on top) .. +1 (home on top)
        self.events = []
        z = {"home": 0.0, "away": 0.0}
        self.tot = {"live_s": 0.0, "poss_s": dict(z), "final_third_s": dict(z), "passes": dict(z),
                    "passes_ok": dict(z), "turnovers": dict(z), "won_high": dict(z), "danger": dict(z),
                    "press_sum": dict(z), "press_n": dict(z), "opp_passes_in_press_zone": dict(z),
                    "line_sum": dict(z), "len_sum": dict(z), "wid_sum": dict(z), "comp_sum": dict(z),
                    "shape_n": dict(z), "best_shots": []}
        self._in_final = {"home": False, "away": False}
        self.snapshot = {}

    # ---- geometry helpers ----------------------------------------------------------------------
    @staticmethod
    def own_goal_x(team, home_attacks_right):
        if home_attacks_right is None:
            return None
        right = home_attacks_right if team == "home" else not home_attacks_right
        return 0.0 if right else L       # attacking right means defending the left goal

    def _from_own_goal(self, x, team, har):
        g = self.own_goal_x(team, har)
        return None if g is None else float(abs(float(x) - g))     # plain float: events go out as JSON

    def shape(self, players, team, har):
        """Outfield shape: defensive-line height (mean of the 4 deepest, m from own goal), length, width,
        compactness (mean distance to the team centroid)."""
        if len(players) < 6:
            return None
        pts = np.array([_xy(p) for p in players])
        g = self.own_goal_x(team, har)
        if g is not None:                                   # drop the goalkeeper (closest to own goal)
            pts = np.delete(pts, int(np.argmin(np.abs(pts[:, 0] - g))), axis=0)
        depth = np.abs(pts[:, 0] - g) if g is not None else None
        out = {"length": float(np.ptp(pts[:, 0])), "width": float(np.ptp(pts[:, 1])),
               "compactness": float(np.mean(np.linalg.norm(pts - pts.mean(0), axis=1)))}
        if depth is not None:
            out["line_height"] = float(np.sort(depth)[:4].mean())
            out["block_height"] = float(depth.mean())
        return {k: round(v, 1) for k, v in out.items()}

    # ---- main ----------------------------------------------------------------------------------
    def update(self, t, tr, home_attacks_right=None):
        """t: seconds. tr: MinimapTracker.update() output. Returns new events."""
        dt = 0.0 if self.t is None else min(max(t - self.t, 0.0), 1.0)
        self.t = t
        ev = []
        if tr is None:
            return ev
        har = home_attacks_right
        ball = tr["ball"]
        self.tot["live_s"] += dt

        # possession: nearest marker to the ball, debounced so a ball passing a player does not flip it
        near = None
        if ball is not None:
            best = []
            for team in ("home", "away"):
                ds = [(float(np.linalg.norm(_xy(p) - ball)), p["id"]) for p in tr[team]]
                if ds:
                    d, pid = min(ds)
                    best.append((d, team, pid))
            best.sort()
            if best and best[0][0] <= CARRY_M and not (len(best) > 1 and best[1][0] - best[0][0] < CONTEST_M):
                near = (best[0][1], best[0][2])
        if near:
            if self._cand is None or self._cand[0] != near[0]:
                self._cand, self._cand_since = near, t
            else:
                self._cand = near
            if near[0] == self.team or t - self._cand_since >= POSSESSION_HOLD_S:
                if self.team is not None and near[0] != self.team:
                    ev.append({"event": "turnover", "lost_by": self.team, "won_by": near[0],
                               "x_from_own_goal": self._round(self._from_own_goal(ball[0], near[0], har))})
                    self.tot["turnovers"][self.team] += 1
                    fg = self._from_own_goal(ball[0], near[0], har)
                    if fg is not None and fg > L * 0.6:       # won the ball in the opponent's 40%: high press
                        self.tot["won_high"][near[0]] += 1
                self.team = near[0]
                # pass: same team, different player, ball moved
                if self._pass_from and self._pass_from[0] == near[0] and self._pass_from[1] != near[1]:
                    if float(np.linalg.norm(ball - self._pass_from[2])) >= PASS_MIN_M:
                        self.tot["passes"][near[0]] += 1
                        self.tot["passes_ok"][near[0]] += 1
                        ev.append({"event": "pass", "team": near[0]})
                        fg = self._from_own_goal(ball[0], near[0], har)
                        if fg is not None and fg < L * 0.6:   # pass in their own 60%: what the opponent presses
                            self.tot["opp_passes_in_press_zone"][OTHER[near[0]]] += 1
                elif self._pass_from and self._pass_from[0] != near[0]:
                    # possession lost after a release: count the failed pass attempt
                    if float(np.linalg.norm(ball - self._pass_from[2])) >= PASS_MIN_M:
                        self.tot["passes"][self._pass_from[0]] += 1
                self._pass_from = (near[0], near[1], ball.copy())
                self.carrier = near
        team = self.team
        if team:
            self.tot["poss_s"][team] += dt

        # carrier position, pressure on the ball, pressing by the defending team
        carrier_xy, pressure, nearest_def, press = None, 0.0, None, {}
        if team and self.carrier:
            cp = [p for p in tr[team] if p["id"] == self.carrier[1]]
            carrier_xy = _xy(cp[0]) if cp else ball
        ref = carrier_xy if carrier_xy is not None else ball
        if ref is not None:
            for t2 in ("home", "away"):
                d = sorted(float(np.linalg.norm(_xy(p) - ref)) for p in tr[t2])
                press[t2] = {"within_15m": sum(x <= PRESS_RADIUS_M for x in d),
                             "nearest3_m": round(float(np.mean(d[:3])), 1) if len(d) >= 3 else None}
            if team:
                foes = [float(np.linalg.norm(_xy(p) - ref)) for p in tr[OTHER[team]]]
                pressure = round(sum(max(0.0, 1 - d / PRESSURE_RADIUS_M) for d in foes), 2)
                nearest_def = round(min(foes), 1) if foes else None
                self.tot["press_sum"][OTHER[team]] += pressure * dt
                self.tot["press_n"][OTHER[team]] += dt

        # shapes
        shapes = {t2: self.shape(tr[t2], t2, har) for t2 in ("home", "away")}
        for t2, s in shapes.items():
            if s and "line_height" in s:
                k = self.tot
                k["line_sum"][t2] += s["line_height"] * dt
                k["len_sum"][t2] += s["length"] * dt
                k["wid_sum"][t2] += s["width"] * dt
                k["comp_sum"][t2] += s["compactness"] * dt
                k["shape_n"][t2] += dt

        # ball zone for the team in possession; field tilt; dangerous attacks
        zone = None
        if team and ball is not None:
            fg = self._from_own_goal(ball[0], team, har)
            if fg is not None:
                zone = "defensive_third" if fg < L / 3 else "middle_third" if fg < 2 * L / 3 else "final_third"
                inside = zone == "final_third"
                if inside:
                    self.tot["final_third_s"][team] += dt
                if inside and not self._in_final[team]:
                    self.tot["danger"][team] += 1
                    ev.append({"event": "dangerous_attack", "team": team})
                self._in_final = {team: inside, OTHER[team]: False}

        # shot likelihood (rule model) for the carrier
        shot = None
        if team and carrier_xy is not None and har is not None:
            right = har if team == "home" else not har
            norm = lambda p: (float(p[0]) / L, float(p[1]) / W)   # noqa: E731
            res = {"home": [norm(_xy(p)) for p in tr["home"]], "away": [norm(_xy(p)) for p in tr["away"]]}
            shot = shot_likelihood(norm(carrier_xy), res, team, right)
            if shot is not None and shot >= 0.08:
                bs = self.tot["best_shots"]
                same = [b for b in bs if abs(b["t"] - t) < 10]           # one entry per chance (10 s window)
                if not same:
                    bs.append({"t": round(t, 1), "team": team, "likelihood": shot})
                elif shot > same[0]["likelihood"]:
                    same[0].update(t=round(t, 1), team=team, likelihood=shot)
                bs.sort(key=lambda s: -s["likelihood"])
                del bs[10:]

        # momentum: +home / -away; threat = possession weighted by how far up the pitch, plus shot chances
        if dt > 0:
            threat = 0.0
            if team and zone:
                threat = {"defensive_third": 0.1, "middle_third": 0.35, "final_third": 1.0}[zone] + 3 * (shot or 0)
                threat *= 1 if team == "home" else -1
            a = dt / MOMENTUM_TAU_S
            self.momentum = float(np.clip((1 - a) * self.momentum + a * threat * 2, -1, 1))

        for e in ev:
            e["time"] = round(t, 1)
        self.events += ev
        self.snapshot = {
            "possession": team, "carrier_id": self.carrier[1] if self.carrier and team else None,
            "ball_zone": zone, "pressure_on_ball": pressure if team else 0.0, "nearest_defender_m": nearest_def,
            "pressing": press, "shape": shapes, "shot_likelihood": shot, "momentum": round(self.momentum, 3),
            "players_tracked": {"home": len(tr["home"]), "away": len(tr["away"])},
        }
        return ev

    @staticmethod
    def _round(v, n=1):
        return None if v is None else round(v, n)

    def summary(self, tracker=None):
        k = self.tot
        held = k["poss_s"]["home"] + k["poss_s"]["away"]
        live = max(k["live_s"], 1e-6)
        ft = k["final_third_s"]["home"] + k["final_third_s"]["away"]

        def avg(name, team):
            return round(k[name][team] / k["shape_n"][team], 1) if k["shape_n"][team] else None

        out = {"live_seconds": round(k["live_s"], 1),
               "possession_pct": {t: round(100 * k["poss_s"][t] / held, 1) for t in ("home", "away")} if held else None,
               "field_tilt_pct": {t: round(100 * k["final_third_s"][t] / ft, 1) for t in ("home", "away")} if ft else None,
               "dangerous_attacks": dict(k["danger"]), "turnovers": dict(k["turnovers"]),
               "balls_won_high": dict(k["won_high"]), "best_shots": k["best_shots"]}
        out["passes"] = {t: {"attempted": int(k["passes"][t]), "completed": int(k["passes_ok"][t]),
                             "completion_pct": round(100 * k["passes_ok"][t] / k["passes"][t], 1) if k["passes"][t] else None}
                         for t in ("home", "away")}
        # PPDA-style: opponent passes allowed in their own 60% per ball won by pressing (lower = more pressing)
        out["ppda"] = {t: round(k["opp_passes_in_press_zone"][t] / max(k["turnovers"][OTHER[t]], 1), 1) for t in ("home", "away")}
        out["avg_pressure_applied"] = {t: round(k["press_sum"][t] / k["press_n"][t], 2) if k["press_n"][t] else None
                                       for t in ("home", "away")}
        out["avg_shape"] = {t: {"line_height_m": avg("line_sum", t), "length_m": avg("len_sum", t),
                                "width_m": avg("wid_sum", t), "compactness_m": avg("comp_sum", t)} for t in ("home", "away")}
        if tracker is not None:
            out["distance_km_minimap"] = {t: round(tracker.distance_m(t) / 1000, 2) for t in ("home", "away")}
        out["per_minute_note"] = f"{live / 60:.1f} live minutes analysed"
        return out
