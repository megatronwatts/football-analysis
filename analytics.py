"""Possession, pressure and a rule-based scoring-likelihood from minimap positions (pitch metres)."""
import math

from screen_config import PITCH_LENGTH_M, PITCH_WIDTH_M

GOAL_WIDTH_M = 7.32
POSSESSION_RADIUS_M = 6.0  # minimap markers are ~7 px (~4 m) wide, so tighter radii never fire
AMBIGUOUS_M = 1.0          # both teams this equally close -> contested, no possession
PRESSURE_RADIUS_M = 8.0


def to_m(p):
    return p[0] * PITCH_LENGTH_M, p[1] * PITCH_WIDTH_M


def nearest(ball_m, players):
    best = None
    for p in players:
        d = math.dist(ball_m, to_m(p))
        if best is None or d < best[0]:
            best = (d, p)
    return best


def possession(result):
    """-> ("home" | "away" | None, carrier_xy_normalised | None). None when the ball is loose or unseen."""
    if not result["visible"] or result["ball"] is None:
        return None, None
    ball_m = to_m(result["ball"])
    h, a = nearest(ball_m, result["home"]), nearest(ball_m, result["away"])
    cands = [(d, team, p) for team, hit in (("home", h), ("away", a)) if hit for d, p in [hit]]
    if not cands:
        return None, None
    cands.sort(key=lambda c: c[0])
    d, team, p = cands[0]
    if len(cands) > 1 and cands[1][0] - d < AMBIGUOUS_M:
        return None, None
    return (team, p) if d <= POSSESSION_RADIUS_M else (None, None)


def pressure(result, team, carrier):
    """0 = free; grows with each opponent close to the ball carrier (linear falloff to PRESSURE_RADIUS_M)."""
    if team is None or carrier is None:
        return 0.0
    foes = result["away" if team == "home" else "home"]
    c = to_m(carrier)
    return round(sum(max(0.0, 1 - math.dist(c, to_m(f)) / PRESSURE_RADIUS_M) for f in foes), 2)


class AttackDirection:
    """Which end each team defends, inferred from where its goalkeeper (the most extreme player) stands.
    The sides swap at half-time, so call reset() then."""

    def __init__(self):
        self.votes = {"home": 0, "away": 0}  # >0: team defends the left goal (attacks right)

    def reset(self):
        self.votes = {"home": 0, "away": 0}

    def update(self, result):
        if not result["visible"]:
            return
        for team in ("home", "away"):
            xs = [p[0] for p in result[team]]
            if not xs:
                continue
            if min(xs) < 0.06:
                self.votes[team] += 1
            if max(xs) > 0.94:
                self.votes[team] -= 1
        # the two teams must defend opposite ends
        # (cheap consistency: fold the weaker team's evidence into the stronger one)

    def attacks_right(self, team):
        other = "away" if team == "home" else "home"
        score = self.votes[team] - self.votes[other]
        return None if score == 0 else score > 0


def shot_likelihood(carrier, result, team, attacks_right):
    """Rule-based 0-1 estimate: closer, more central, fewer defenders in the shooting lane -> higher.
    Not trained on shot data; use it to rank moments, not as a calibrated probability."""
    if carrier is None or attacks_right is None:
        return None
    x, y = to_m(carrier)
    gx = PITCH_LENGTH_M if attacks_right else 0.0
    gy = PITCH_WIDTH_M / 2
    dist = math.hypot(gx - x, gy - y)
    # angle subtended by the goal mouth
    a = math.atan2(gy + GOAL_WIDTH_M / 2 - y, abs(gx - x)) - math.atan2(gy - GOAL_WIDTH_M / 2 - y, abs(gx - x))
    angle = abs(a)
    logit = -1.4 - 0.11 * max(dist - 6, 0) + 3.2 * angle
    # defenders roughly between the ball and the goal mouth
    foes = result["away" if team == "home" else "home"]
    blockers = 0
    for f in foes:
        fx, fy = to_m(f)
        if (gx - fx) * (gx - x) > 0 and abs(gx - fx) < abs(gx - x):  # fx lies between the carrier and the goal line
            t = abs(fx - x) / max(abs(gx - x), 1e-6)
            lane_y = y + (gy - y) * t
            if abs(fy - lane_y) < 3.0:
                blockers += 1
    logit -= 0.45 * blockers
    return round(1 / (1 + math.exp(-logit)), 3)
